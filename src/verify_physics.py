"""Physics verification for the SST/HESS sandbox (CLAUDE.md rules).

Run:  python3 src/verify_physics.py      (no dependencies beyond numpy)
      python3 -m pytest src/verify_physics.py   (also works if pytest is installed)

Independent checks (nothing below reuses a logged loss column or a logged energy-balance result):
  * config consistency: every dataclass default equals the config.py value; no contract literals
    (640/760/800/835/840, 1.10, 3.6e6, 1e3, 1e6 ...) in numerical code outside config.py
  * load profile: peak (incl. jitter) <= P_IT_MW
  * per-step bus identity from the logged V_dc series: d(1/2 C V^2) = sum(P) dt
  * system balance: int P_SST - int P_load - int P_chop - E_losses = dE_Cdc + dE_BESS + dE_SC
    (< TOL_ENERGY_REL of total throughput), losses recomputed from the logged TERMINAL power
  * logged losses == recomputed losses; internal storage energy reconstructed by integrating
    recomputed internal power from the initial state == logged internal energy (series and final)
  * SoC min/max including the final sample; dE_stored reported per storage and in total
  * V_dc window / chopper unused for accepted designs; scenario status computed (B infeasible)
  * |P_BESS| <= 2C; sizing margin >= 1.10 on the verification run (BESS, SC energy, SC power)
  * dt <= 0.1 s; SST ramp; C2 restoration limit; C1 reproduces hess_sim scenario C
  * C2 vs C1: cross-charging reduction and gains on raw AND equal-end-state basis
  * Exp #3 helper: lfp_life_years = min(15, 6000 / EFC_yr)
  * Exp #3 config: Low/Base/High ordering, ETA_SST derivation, generalised life helpers
  * Exp #3 tau sweep (C1 and C2, 10 tau points) and AC-vs-DC runs: independent bus identity, system energy
    balance (< TOL_ENERGY_REL), recomputed losses, internal-energy reconstruction, SoC incl. final,
    |P_BESS| <= 2C, margin >= 1.10, V window / chopper for FEASIBLE designs, tau = 5 s reproduces Exp #2,
    AC case (i) behaves like Scenario A for every storage size
"""
from __future__ import annotations

import io
import os
import re
import sys
import tokenize
from dataclasses import replace
from functools import lru_cache

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
from ai_load_profile import LoadProfileConfig, duration_s, generate  # noqa: E402
from hess_sim import SimConfig, feasibility, run_comparison  # noqa: E402
import hess_sim  # noqa: E402
import smart_controller as smc  # noqa: E402
import run_experiment3_sim as ex3  # noqa: E402

SRC = os.path.dirname(os.path.abspath(__file__))
CROSS_REDUCTION_MIN = 0.90
TOL_MARGIN_CHECK = C.TOL_MARGIN
SOC_SLACK_PCT = 1e-7


@lru_cache(maxsize=1)
def _profile():
    return generate(LoadProfileConfig())


@lru_cache(maxsize=1)
def _runs():
    t_s, p_mw = _profile()
    cmp = run_comparison(t_s, p_mw, SimConfig())
    return {"A": cmp["A"], "B": cmp["B"]["run"], "C": cmp["C"]["run"]}, cmp


@lru_cache(maxsize=1)
def _runs2():
    t_s, p_mw = _profile()
    res = smc.run_experiment2(t_s, p_mw, smc.HessConfig())
    return {n: res[n]["run"] for n in res}, res


# ---------------------------------------------------------------- independent loss model
def _single_stage(p_w, eta_frac):
    """Exp #1 loss model: (p_int, loss)."""
    p_int_w = np.where(p_w >= 0, p_w / eta_frac, p_w * eta_frac)
    return p_int_w, p_int_w - p_w


def _two_stage(p_w, eta_conv_frac, eta_cell_frac):
    """Exp #2 loss model: (p_int, loss_conv, loss_cell)."""
    p_term_w = np.where(p_w >= 0, p_w / eta_conv_frac, p_w * eta_conv_frac)
    p_int_w = np.where(p_w >= 0, p_term_w / eta_cell_frac, p_term_w * eta_cell_frac)
    return p_int_w, p_term_w - p_w, p_int_w - p_term_w


def _recomputed(r):
    """Independent storage model from the logged terminal power. Returns dict with
    p_int_b, p_int_s, loss_logged_total_w, loss_recomputed_total_w (series)."""
    cfg = r["cfg"]
    if isinstance(cfg, SimConfig):
        pib_w, lb_w = _single_stage(r["p_bess_w"], cfg.bess_eta_frac)
        pis_w, ls_w = _single_stage(r["p_sc_w"], cfg.sc_eta_frac)
        loss_logged_w = r["p_loss_bess_w"] + r["p_loss_sc_w"]
        loss_rec_w = lb_w + ls_w
    else:
        pib_w, lbc_w, lbk_w = _two_stage(r["p_bess_w"], cfg.bess_eta_conv_frac, cfg.bess_eta_cell_frac)
        pis_w, lsc_w, lsk_w = _two_stage(r["p_sc_w"], cfg.sc_eta_conv_frac, cfg.sc_eta_cell_frac)
        loss_logged_w = (r["p_loss_bess_conv_w"] + r["p_loss_bess_cell_w"]
                  + r["p_loss_sc_conv_w"] + r["p_loss_sc_cell_w"])
        loss_rec_w = lbc_w + lbk_w + lsc_w + lsk_w
    return {"p_int_bess_w": pib_w, "p_int_sc_w": pis_w, "loss_logged_w": loss_logged_w, "loss_rec_w": loss_rec_w}


@lru_cache(maxsize=1)
def _tau_sweep_runs():
    """The exact sized designs that feed results/exp1_tau_sweep.csv."""
    t_s, p_mw = _profile()
    return {tau_s: hess_sim.size_storage(t_s, p_mw, replace(SimConfig(), scenario="C", lpf_tau_s=tau_s))
            for tau_s in C.TAU_SWEEP_S}


def _all_runs():
    r1, _ = _runs()
    r2, _ = _runs2()
    return {**{f"exp1_{k}": v for k, v in r1.items()}, **{f"exp2_{k}": v for k, v in r2.items()}}


# ---------------------------------------------------------------- tests
def _number_tokens(path):
    with open(path) as f:
        src = f.read()
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.NUMBER:
            yield tok.start[0], tok.string


def test_config_consistency():
    s, h, lp = SimConfig(), smc.HessConfig(), LoadProfileConfig()
    for name, cfg in (("SimConfig", s), ("HessConfig", h)):
        assert cfg.c_dc_f == C.C_DC_F and cfg.v_ref_v == C.V_DC_NOM_V, name
        assert cfg.v_min_v == C.V_DC_MIN_V and cfg.v_max_v == C.V_DC_MAX_V, name
        assert cfg.v_load_uv_v == C.V_UVLO_V == 640.0, name
        assert cfg.chopper_v_clamp_v == C.V_CHOPPER_CLAMP_V, name
        assert cfg.chopper_p_max_mw == C.CHOPPER_P_MAX_MW, name
        assert cfg.bess_max_c_rate == C.BESS_C_RATE_MAX, name
        assert cfg.sizing_margin_ratio == C.SIZING_MARGIN, name
        assert (cfg.bess_soc_min_frac, cfg.bess_soc0_frac, cfg.bess_soc_max_frac) == (
            C.BESS_SOC_MIN, C.BESS_SOC_REST, C.BESS_SOC_MAX), name
        assert (cfg.sc_soc_min_frac, cfg.sc_soc0_frac, cfg.sc_soc_max_frac) == (
            C.SC_SOC_MIN, C.SC_SOC_REST, C.SC_SOC_MAX), name
        assert cfg.sst_ramp_mw_per_s == C.SST_RAMP_MW_PER_S and cfg.sst_tau_s == C.SST_TAU_S, name
        assert cfg.lpf_tau_s == C.LPF_TAU_S, name
    assert (lp.dt_s, lp.seed, lp.p_it_mw) == (C.DT_S, C.SEED, C.P_IT_MW)
    assert C.V_DC_NOM_V == 800.0 and (C.V_DC_MIN_V, C.V_DC_MAX_V) == (760.0, 840.0)
    assert C.SIZING_MARGIN == 1.10 and C.BESS_C_RATE_MAX == 2.0 and C.DT_S <= C.DT_MAX_S == 0.1
    # no contract literals in numerical code outside config.py / verify_physics.py
    banned = {"640", "640.0", "760", "760.0", "800", "800.0", "835", "835.0", "840", "840.0",
              "1.10", "1.1", "3.6e6", "3.6e9", "1e6", "1e3", "1000", "1000000", "10e3", "42"}
    bad = []
    for fn in ("ai_load_profile.py", "hess_sim.py", "smart_controller.py", "run_experiment.py",
               "run_experiment2.py", "results_io.py", "run_experiment3_sim.py", "run_experiment3_econ.py"):
        for line, tok in _number_tokens(os.path.join(SRC, fn)):
            if tok in banned:
                bad.append(f"{fn}:{line} {tok}")
    assert not bad, f"hard-coded contract literals: {bad}"


def test_load_profile_vs_it_contract():
    t_s, p_mw = _profile()
    assert t_s[1] - t_s[0] <= C.DT_MAX_S
    assert p_mw.max() <= C.P_IT_MW + 1e-12, f"peak {p_mw.max():.3f} MW > P_IT {C.P_IT_MW} MW"
    p0_mw = generate(LoadProfileConfig(jitter_pct=0.0))[1]
    assert np.isclose(np.median(p0_mw), C.LOAD_BASE_FRAC * C.P_IT_MW)
    assert np.isclose(p0_mw.max(), (C.LOAD_BASE_FRAC + C.LOAD_STEP_UP_FRAC) * C.P_IT_MW)
    assert np.isclose(p0_mw.min(), (C.LOAD_BASE_FRAC - C.LOAD_CHECKPOINT_DROP_FRAC) * C.P_IT_MW)
    # fixed seed -> reproducible
    assert np.array_equal(p_mw, generate(LoadProfileConfig())[1])


def test_dt():
    for name, r in _all_runs().items():
        assert r["dt_s"] <= C.DT_MAX_S, name


def test_bus_identity_per_step():
    """Logged V_dc series must satisfy d(1/2 C V^2) = (P_SST+P_BESS+P_SC-P_load-P_chop) dt each step."""
    for name, r in _all_runs().items():
        c_dc_f = r["cfg"].c_dc_f
        e_cap_j = 0.5 * c_dc_f * r["v_dc_v"] ** 2
        p_net_w = (r["p_sst_w"] + r["p_bess_w"] + r["p_sc_w"] - r["p_load_w"] - r["p_chop_w"])[:-1]
        err_rel = np.abs(np.diff(e_cap_j) - p_net_w * r["dt_s"]).max() / (np.abs(p_net_w).max() * r["dt_s"])
        assert err_rel < C.TOL_ENERGY_REL, f"{name}: per-step bus identity err {err_rel:.2e}"


def test_system_energy_balance_independent():
    for name, r in _all_runs().items():
        dt_s = r["dt_s"]
        rec_dict = _recomputed(r)
        e_loss_j = rec_dict["loss_rec_w"].sum() * dt_s
        d_cdc_j = r["e_cap_end_j"] - 0.5 * r["cfg"].c_dc_f * r["v_dc_v"][0] ** 2
        d_b_j = r["e_bess_end_j"] - r["e_bess_j"][0]
        d_s_j = r["e_sc_end_j"] - r["e_sc_j"][0]
        lhs_j = (r["p_sst_w"].sum() - r["p_load_w"].sum() - r["p_chop_w"].sum()) * dt_s - e_loss_j
        thr_j = (np.abs(r["p_sst_w"]) + np.abs(r["p_bess_w"]) + np.abs(r["p_sc_w"])
               + r["p_load_w"] + r["p_chop_w"]).sum() * dt_s
        err_rel = abs(lhs_j - (d_cdc_j + d_b_j + d_s_j)) / thr_j
        assert err_rel < C.TOL_ENERGY_REL, f"{name}: system balance rel err {err_rel:.2e}"


def test_losses_recomputed_match_logged():
    for name, r in _all_runs().items():
        rec_dict = _recomputed(r)
        assert rec_dict["loss_rec_w"].min() >= -1e-9, f"{name}: negative loss"
        err_rel = np.abs(rec_dict["loss_rec_w"] - rec_dict["loss_logged_w"]).max() / max(np.abs(rec_dict["loss_rec_w"]).max(), 1.0)
        assert err_rel < 1e-12, f"{name}: recomputed vs loss_logged_w losses differ ({err_rel:.2e})"
        e_rec_j = rec_dict["loss_rec_w"].sum() * r["dt_s"]
        e_log_j = rec_dict["loss_logged_w"].sum() * r["dt_s"]
        assert abs(e_rec_j - e_log_j) <= C.TOL_ENERGY_REL * max(e_log_j, 1.0)


def test_internal_energy_reconstruction():
    for name, r in _all_runs().items():
        rec_dict = _recomputed(r)
        dt_s = r["dt_s"]
        for tag, p_int_w, e_log_j, e_end_j in (("bess", rec_dict["p_int_bess_w"], r["e_bess_j"], r["e_bess_end_j"]),
                                         ("sc", rec_dict["p_int_sc_w"], r["e_sc_j"], r["e_sc_end_j"])):
            e_rec_j = e_log_j[0] - np.concatenate(([0.0], np.cumsum(p_int_w))) * dt_s   # starts at the loss_logged_w initial
            scale_j = max(np.abs(e_log_j).max(), 1.0)
            err_series_rel = np.abs(e_rec_j[:-1] - e_log_j).max() / scale_j
            err_end_rel = abs(e_rec_j[-1] - e_end_j) / scale_j
            assert err_series_rel < C.TOL_ENERGY_REL and err_end_rel < C.TOL_ENERGY_REL, (
                f"{name}/{tag}: reconstruction err series {err_series_rel:.2e}, final {err_end_rel:.2e}")


def test_soc_windows_including_final():
    for name, r in _all_runs().items():
        cfg = r["cfg"]
        if r["e_bess_rated_j"] > 0:
            soc_pct = np.append(r["e_bess_j"], r["e_bess_end_j"]) / r["e_bess_rated_j"] * C.PCT
            assert soc_pct.min() >= cfg.bess_soc_min_frac * C.PCT - SOC_SLACK_PCT, f"{name}: BESS SoC min {soc_pct.min():.4f}"
            assert soc_pct.max() <= cfg.bess_soc_max_frac * C.PCT + SOC_SLACK_PCT, f"{name}: BESS SoC max {soc_pct.max():.4f}"
            assert np.isclose(soc_pct[0], C.BESS_SOC_REST * C.PCT), f"{name}: BESS not starting at rest"
            assert np.isclose(r["metrics"]["bess_soc_final_pct"], soc_pct[-1])
        if r["e_sc_rated_j"] > 0:
            soc_pct = np.append(r["e_sc_j"], r["e_sc_end_j"]) / r["e_sc_rated_j"] * C.PCT
            assert soc_pct.min() >= cfg.sc_soc_min_frac * C.PCT - SOC_SLACK_PCT, f"{name}: SC SoC min {soc_pct.min():.4f}"
            assert soc_pct.max() <= cfg.sc_soc_max_frac * C.PCT + SOC_SLACK_PCT, f"{name}: SC SoC max {soc_pct.max():.4f}"
            assert np.isclose(soc_pct[0], C.SC_SOC_REST * C.PCT), f"{name}: SC not starting at {C.SC_SOC_REST * C.PCT:.0f} %"
            assert np.isclose(r["metrics"]["sc_soc_final_pct"], soc_pct[-1])


def test_delta_e_stored_reported():
    for name, r in _all_runs().items():
        m = r["metrics"]
        d_b_kwh = (r["e_bess_end_j"] - r["e_bess_j"][0]) / C.J_PER_KWH
        d_s_kwh = (r["e_sc_end_j"] - r["e_sc_j"][0]) / C.J_PER_KWH
        assert np.isclose(m["delta_e_bess_stored_kwh"], d_b_kwh) and np.isclose(m["delta_e_sc_stored_kwh"], d_s_kwh)
        assert np.isclose(m["delta_e_stored_kwh"], d_b_kwh + d_s_kwh)


def test_dc_bus_window_accepted_designs():
    r1, _ = _runs()
    r2, _ = _runs2()
    for name, r in (("exp1_C", r1["C"]), ("C1", r2["C1"]), ("C2", r2["C2"])):
        v_dc_v = r["v_dc_v"]
        assert v_dc_v.min() >= C.V_DC_MIN_V and v_dc_v.max() <= C.V_DC_MAX_V, (
            f"{name}: {v_dc_v.min():.1f}-{v_dc_v.max():.1f} V")
        assert r["metrics"]["t_below_uvlo_s"] == 0.0 and r["metrics"]["e_unserved_kwh"] <= C.TOL_STATUS_KWH
        assert r["metrics"]["e_chopper_kwh"] <= C.TOL_STATUS_KWH, f"{name}: chopper used in normal operation"
        assert feasibility(r["metrics"])[0] == "FEASIBLE", name
    for name, r in {**{f"exp1_{k}": v for k, v in r1.items()}}.items():
        assert r["v_dc_v"].max() <= C.V_DC_MAX_V + 1e-9, f"{name}: overvoltage"


def test_scenario_status_computed():
    r1, _ = _runs()
    st = {k: feasibility(r["metrics"])[0] for k, r in r1.items()}
    assert st["C"] == "FEASIBLE"
    for k in ("A", "B"):
        m = r1[k]["metrics"]
        violated = (m["v_dc_min_v"] < C.V_UVLO_V or m["e_unserved_kwh"] > C.TOL_STATUS_KWH
                    or m["t_outside_window_s"] > 0 or m["e_chopper_kwh"] > C.TOL_STATUS_KWH)
        assert (st[k] != "FEASIBLE") == violated, f"{k}: status {st[k]} inconsistent with metrics"
    assert st["B"] == "INFEASIBLE (UVP Trip < 640 V)", st["B"]


def test_bess_c_rate():
    for name, r in _all_runs().items():
        if r["e_bess_rated_j"] == 0:
            continue
        c_rate_peak_c_rate = np.abs(r["p_bess_w"]).max() / C.W_PER_MW / r["cfg"].bess_e_mwh
        assert c_rate_peak_c_rate <= C.BESS_C_RATE_MAX + 1e-9, f"{name}: peak {c_rate_peak_c_rate:.3f}C > 2C"


def test_sizing_margin_exact():
    r1, cmp = _runs()
    r2, res = _runs2()
    cases = [("exp1_B", hess_sim.margins(r1["B"])), ("exp1_C", hess_sim.margins(r1["C"])),
             ("C1", smc.margins(r2["C1"])), ("C2", smc.margins(r2["C2"]))]
    for name, margins_ratio in cases:
        for k, margin_k_ratio in margins_ratio.items():
            assert margin_k_ratio >= C.SIZING_MARGIN - TOL_MARGIN_CHECK, f"{name}: margin {k} = {margin_k_ratio:.9f} < {C.SIZING_MARGIN}"
    # independent recomputation of the BESS margin for C2 from the raw arrays
    r = r2["C2"]
    half_frac = min(C.BESS_SOC_REST - C.BESS_SOC_MIN, C.BESS_SOC_MAX - C.BESS_SOC_REST)
    e_bess_j = np.append(r["e_bess_j"], r["e_bess_end_j"])
    need_mwh = max(np.abs(r["p_bess_w"]).max() / C.W_PER_MW / C.BESS_C_RATE_MAX,
                   np.abs(e_bess_j - e_bess_j[0]).max() / C.J_PER_MWH / half_frac)
    assert r["cfg"].bess_e_mwh / need_mwh >= C.SIZING_MARGIN - TOL_MARGIN_CHECK


def test_tau_sweep_designs():
    for tau_s, s in _tau_sweep_runs().items():
        r, m = s["run"], s["run"]["metrics"]
        tag = f"tau={tau_s:g}s"
        assert m["v_dc_min_v"] >= C.V_DC_MIN_V and m["v_dc_max_v"] <= C.V_DC_MAX_V, f"{tag}: V window"
        assert m["e_chopper_kwh"] <= C.TOL_STATUS_KWH, f"{tag}: chopper used"
        assert feasibility(m)[0] == "FEASIBLE", f"{tag}: {feasibility(m)[0]}"
        for k, margin_k_ratio in hess_sim.margins(r).items():
            assert margin_k_ratio >= C.SIZING_MARGIN - TOL_MARGIN_CHECK, f"{tag}: margin {k} = {margin_k_ratio:.9f}"
        assert np.abs(r["p_bess_w"]).max() / C.W_PER_MW / r["cfg"].bess_e_mwh <= C.BESS_C_RATE_MAX + 1e-9


def test_exp2_sst_ramp_and_restoration_limit():
    for name, r in _runs2()[0].items():
        cfg = r["cfg"]
        ramp_mw_per_s = np.abs(np.diff(r["p_sst_w"])).max() / r["dt_s"] / C.W_PER_MW
        assert ramp_mw_per_s <= cfg.sst_ramp_mw_per_s * (1 + 1e-9), f"{name}: SST ramp {ramp_mw_per_s:.4f} MW/s"
        rest_mw = np.abs(r["p_rest_sc_w"]).max() / C.W_PER_MW
        assert rest_mw <= cfg.sst_soc_limit_mw + 1e-12, f"{name}: SoC restoration {rest_mw:.3f} MW"


def test_exp2_c1_vs_c2_gains_equal_end_state():
    r2, _ = _runs2()
    c1, c2 = (r2[n]["metrics"] for n in ("C1", "C2"))
    red_frac = 1 - c2["e_cross_kwh"] / c1["e_cross_kwh"]
    assert red_frac >= CROSS_REDUCTION_MIN, (f"cross-charging only -{C.PCT * red_frac:.1f} % "
                                        f"({c1['e_cross_kwh']:.2f} -> {c2['e_cross_kwh']:.2f} kWh)")
    # raw gain and equal-end-state gain are both reported and both positive
    assert c2["e_loss_hess_kwh"] < c1["e_loss_hess_kwh"], "C2 raw HESS losses not lower than C1"
    assert c2["e_loss_adj_hess_kwh"] < c1["e_loss_adj_hess_kwh"], "C2 adjusted losses not lower than C1"
    # independent recomputation of the adjustment
    for n in ("C1", "C2"):
        r, m = r2[n], r2[n]["metrics"]
        adj_kwh = m["e_loss_hess_kwh"]
        for d_kwh, eta_frac in ((m["delta_e_bess_stored_kwh"], r["cfg"].bess_eta_conv_frac * r["cfg"].bess_eta_cell_frac),
                       (m["delta_e_sc_stored_kwh"], r["cfg"].sc_eta_conv_frac * r["cfg"].sc_eta_cell_frac)):
            adj_kwh += d_kwh * (1 - eta_frac) if d_kwh >= 0 else -d_kwh * (1 / eta_frac - 1)
        assert np.isclose(adj_kwh, m["e_loss_adj_hess_kwh"], rtol=1e-9)


def test_exp2_c1_matches_hess_sim():
    """C1 in smart_controller is the same controller as scenario C in hess_sim."""
    rc = _runs()[0]["C"]
    cc = rc["cfg"]
    t_s, p_mw = _profile()
    cfg = smc.HessConfig(controller="C1", bess_e_mwh=cc.bess_e_mwh, sc_e_kwh=cc.sc_e_kwh,
                         sc_p_max_mw=cc.sc_p_max_mw, bess_eta_conv_frac=cc.bess_eta_frac, bess_eta_cell_frac=1.0,
                         sc_eta_conv_frac=cc.sc_eta_frac, sc_eta_cell_frac=1.0)
    r1 = smc.simulate(t_s, p_mw, cfg)
    for k in ("v_dc_v", "p_sst_w", "p_bess_w", "p_sc_w"):
        err_rel = np.abs(r1[k] - rc[k]).max() / max(np.abs(rc[k]).max(), 1.0)
        assert err_rel < 1e-9, f"C1 vs hess_sim C mismatch on {k}: {err_rel:.2e}"


def test_exp3_lfp_life_rule():
    assert np.isclose(C.efc_per_year(1000.0, 2.0), 250.0)           # throughput / (2 E_nom)
    assert C.lfp_life_years(100.0) == C.LFP_CALENDAR_LIFE_YEARS     # 6000/100 = 60 -> capped at 15
    assert np.isclose(C.lfp_life_years(1000.0), C.LFP_EFC_LIMIT / 1000.0)
    assert C.LFP_EFC_LIMIT == 6000.0 and C.LFP_CALENDAR_LIFE_YEARS == 15.0
    for n, r in _runs2()[0].items():
        m = r["metrics"]
        thr_mwh = m["e_bess_throughput_kwh"] / C.KWH_PER_MWH
        efc_cycles = C.efc_per_year(C.annualise_throughput_mwh(thr_mwh, duration_s(_profile()[0]), C.LOAD_FACTOR), r["cfg"].bess_e_mwh)
        assert C.lfp_life_years(efc_cycles) == min(15.0, 6000.0 / efc_cycles)


# ---------------------------------------------------------------- Exp #3 / #4 config
def test_exp3_config_inputs():
    for name in ("LFP_RACK_EUR_PER_KWH", "LFP_AUGMENTATION_EUR_PER_KWH", "SC_MODULE_EUR_PER_KWH",
                 "DCDC_BESS_EUR_PER_KW", "DCDC_SC_EUR_PER_KW", "AC_COUPLED_TOTAL_EUR_PER_KW",
                 "FCR_NET_REVENUE_EUR_PER_KW_YR", "DEMAND_CHARGE_EUR_PER_KW_YR", "ETA_SST_FRAC",
                 "LFP_EFC_LIMIT_CASES", "LFP_CALENDAR_LIFE_YEARS_CASES", "SC_CALENDAR_LIFE_YEARS_CASES"):
        d = getattr(C, name)
        assert tuple(d) == C.CASES, name
        assert d["low"] <= d["base"] <= d["high"], f"{name} not ordered low <= base <= high"
    lr = C.LFP_LEARNING_FRAC_PER_YR            # low-cost case = fastest decline
    assert lr["low"] < lr["base"] < lr["high"] < 0
    assert C.LFP_RACK_EUR_PER_KWH == {"low": 90.0, "base": 135.0, "high": 190.0}
    assert C.SC_MODULE_EUR_PER_KWH["base"] == 11000.0
    assert C.ETA_SST_FRAC == {"low": 0.981, "base": 0.9885, "high": 0.991}
    assert (C.ETA_AC_PCS_FRAC, C.ETA_MV_TRAFO_FRAC) == (0.985, 0.990)
    assert C.SST_GAP_EUR_PER_KW_IT == -231.0 and abs(C.SST_GAP_EXACT_EUR_PER_KW_IT + 230.825) < 1e-9
    assert (C.WACC, C.ELECTRICITY_EUR_PER_KWH, C.LOAD_FACTOR, C.HORIZON_YEARS, C.COD_YEAR) == (0.05, 0.135, 0.75, 15, 2029)
    assert C.LFP_EFC_LIMIT == C.LFP_EFC_LIMIT_CASES["base"] == 6000.0
    assert C.LFP_CALENDAR_LIFE_YEARS == C.LFP_CALENDAR_LIFE_YEARS_CASES["base"] == 15.0
    assert C.RAMP_SWEEP_MW_PER_S == (0.1, 0.2, 0.5, 1.0, 2.0)
    assert C.GB200_SMOOTHING_ENERGY_OVERHEAD_FRAC == 0.105
    assert C.TAU_SWEEP_FINE_S == (1.0, 2.0, 3.0, 5.0, 7.5, 10.0, 15.0, 20.0, 30.0, 45.0,
                                   60.0, 90.0, 120.0, 180.0, 240.0)
    assert C.TAU_SWEEP_CHECK_S in C.TAU_SWEEP_FINE_S and C.LPF_TAU_S == C.TAU_SWEEP_CHECK_S
    assert set(C.AC_LPF_TAU_CANDIDATES_S) <= set(C.TAU_SWEEP_FINE_S)
    assert abs(C.discount_factor(15) - 1.05 ** -15) < 1e-15


def test_exp3_life_helpers_generalised():
    # defaults unchanged (Base)
    assert C.lfp_life_years(1000.0) == 6.0 and C.lfp_life_years(100.0) == 15.0 and C.lfp_life_years(0.0) == 15.0
    for case in C.CASES:
        cal, lim = C.LFP_CALENDAR_LIFE_YEARS_CASES[case], C.LFP_EFC_LIMIT_CASES[case]
        for efc_yr in (0.0, 100.0, 500.0, 1000.0, 3000.0):
            got = C.lfp_life_years(efc_yr, cal, lim)
            assert got == (cal if efc_yr <= 0 else min(cal, lim / efc_yr)), (case, efc_yr)
    assert C.sc_life_years(1.0e5) == min(C.SC_CALENDAR_LIFE_YEARS_CASES["base"], C.SC_CYCLE_LIFE_CYCLES / 1.0e5)
    assert C.sc_life_years(0.0, 12.0) == 12.0


# ---------------------------------------------------------------- Exp #3 simulations
@lru_cache(maxsize=1)
def _exp3():
    t_s, p_mw = _profile()
    sweep = ex3.compute_tau_sweep(t_s, p_mw)
    return sweep, ex3.compute_ac_vs_dc(t_s, p_mw, sweep)


def _dc_independent_checks(tag, r, margins_d):
    """Independent re-computation for a DC-coupled two-stage run (smart_controller model)."""
    cfg, dt_s = r["cfg"], r["dt_s"]
    # bus identity per step from the logged V_dc series
    e_cap_j = 0.5 * cfg.c_dc_f * np.append(r["v_dc_v"], np.sqrt(2 * r["e_cap_end_j"] / cfg.c_dc_f)) ** 2
    net_w = r["p_sst_w"] + r["p_bess_w"] + r["p_sc_w"] - r["p_load_w"] - r["p_chop_w"]
    thr_j = (np.abs(r["p_sst_w"]) + np.abs(r["p_bess_w"]) + np.abs(r["p_sc_w"]) + r["p_load_w"] + r["p_chop_w"]).sum() * dt_s
    assert abs(np.diff(e_cap_j) - net_w * dt_s).max() / thr_j < C.TOL_ENERGY_REL, f"{tag}: bus identity"
    # losses and internal energy recomputed from terminal power
    pib_w, lbc_w, lbl_w = _two_stage(r["p_bess_w"], cfg.bess_eta_conv_frac, cfg.bess_eta_cell_frac)
    pis_w, lsc_w, lsl_w = _two_stage(r["p_sc_w"], cfg.sc_eta_conv_frac, cfg.sc_eta_cell_frac)
    losses_j = (lbc_w + lbl_w + lsc_w + lsl_w).sum() * dt_s
    d_est_j = (r["e_bess_end_j"] - r["e_bess_j"][0]) + (r["e_sc_end_j"] - r["e_sc_j"][0])
    d_est_rec_j = -(pib_w.sum() + pis_w.sum()) * dt_s
    d_ecap_j = r["e_cap_end_j"] - r["e_cap0_j"]
    sys_err = abs(d_ecap_j + d_est_j - ((r["p_sst_w"] - r["p_load_w"] - r["p_chop_w"]).sum() * dt_s - losses_j))
    assert sys_err / thr_j < C.TOL_ENERGY_REL, f"{tag}: system balance {sys_err / thr_j:.2e}"
    assert abs(d_est_j - d_est_rec_j) / thr_j < C.TOL_ENERGY_REL, f"{tag}: internal energy reconstruction"
    assert r["energy_balance"]["max_rel_err"] < C.TOL_ENERGY_REL
    assert abs(losses_j / C.J_PER_KWH - r["metrics"]["e_loss_hess_kwh"]) < 1e-9 * max(1.0, losses_j), f"{tag}: logged losses"
    # 2C, SoC incl. final sample, margin
    assert np.abs(r["p_bess_w"]).max() <= cfg.bess_max_c_rate * cfg.bess_e_mwh * C.W_PER_MW * (1 + 1e-9), f"{tag}: 2C"
    eb_j = np.append(r["e_bess_j"], r["e_bess_end_j"]) / r["e_bess_rated_j"]
    es_j = np.append(r["e_sc_j"], r["e_sc_end_j"]) / r["e_sc_rated_j"]
    assert eb_j.min() >= C.BESS_SOC_MIN - SOC_SLACK_PCT and eb_j.max() <= C.BESS_SOC_MAX + SOC_SLACK_PCT, f"{tag}: BESS SoC"
    assert es_j.min() >= C.SC_SOC_MIN - SOC_SLACK_PCT and es_j.max() <= C.SC_SOC_MAX + SOC_SLACK_PCT, f"{tag}: SC SoC"
    assert min(margins_d.values()) >= C.SIZING_MARGIN - TOL_MARGIN_CHECK, f"{tag}: margin {margins_d}"


def test_exp3_tau_sweep_designs():
    sweep, _ = _exp3()
    assert len(sweep) == 2 * len(C.TAU_SWEEP_FINE_S)
    n_ok = 0
    for (ctrl, tau_s), pt in sweep.items():
        tag = f"{ctrl} tau={tau_s}"
        if pt["result"] is None:                      # reported, never hidden
            assert pt["status"].startswith("INFEASIBLE"), tag
            continue
        run = pt["result"]["run"]
        assert run["cfg"].lpf_tau_s == tau_s and run["cfg"].controller == ctrl
        _dc_independent_checks(tag, run, pt["result"]["margins"])
        m = run["metrics"]
        assert pt["status"] == feasibility(m)[0] or pt["status"] == ex3.STATUS_NOT_CONVERGED
        if pt["status"] == "FEASIBLE":
            n_ok += 1
            assert m["t_outside_window_s"] == 0 and m["e_chopper_kwh"] <= C.TOL_STATUS_KWH
            assert m["v_dc_min_v"] >= C.V_DC_MIN_V and m["v_dc_max_v"] <= C.V_DC_MAX_V
            assert m["e_unserved_kwh"] <= C.TOL_STATUS_KWH
    assert n_ok > 0


def _cfg_from_row(row):
    """Design (ratings as written to CSV) -> smart_controller config with every limit active."""
    return replace(smc.HessConfig(), controller=row["controller"], lpf_tau_s=float(row["tau_s"]),
                   sst_ramp_mw_per_s=float(row["sst_ramp_mw_per_s"]), bess_e_mwh=float(row["bess_e_rated_mwh"]),
                   sc_e_kwh=float(row["sc_e_rated_kwh"]), sc_p_max_mw=float(row["sc_p_rated_mw"]))


@lru_cache(maxsize=4)
def _repeat_run(csv_name, ctrl, tau_s, n_periods):
    row = next(r for r in ex3.read_csv_rows(csv_name) if r["controller"] == ctrl and float(r["tau_s"]) == tau_s)
    t_s, p_mw = _profile()
    tt_s, pp_mw = ex3.tile_profile(t_s, p_mw, n_periods)
    return row, smc.simulate(tt_s, pp_mw, _cfg_from_row(row))


def _assert_converged(tag, run, n_periods):
    """Limit cycle (geometric-extrapolation criterion): drift contracting (r < 1) and extrapolated remaining offset
    < PERIODIC_DRIFT_TOL_FRAC x usable window for BESS and SC; sizing needs settled; tail-adjusted margin >= 1.10."""
    conv = ex3.convergence(run, n_periods)
    assert conv["converged"], f"{tag}: not converged: {conv['reason']}"
    for key in ("bess", "sc"):
        r = conv[f"r_{key}"]
        assert r < 1.0, f"{tag}: {key} decay ratio {r}"
        assert abs(conv[f"tail_{key}_kwh"]) < conv[f"tol_{key}_kwh"], f"{tag}: {key} extrapolated offset"
    assert conv["r_need"] < 1.0, f"{tag}: need decay ratio {conv['r_need']}"
    assert min(conv["margins_eff"].values()) >= C.SIZING_MARGIN - TOL_MARGIN_CHECK, f"{tag}: tail-adjusted margin {conv['margins_eff']}"
    return conv


def _check_periodic_csv(csv_name, ramp_mw_per_s):
    """Every row of a periodic sweep CSV, re-simulated from the CSV ratings over n_repeat_periods back-to-back periods."""
    rows = ex3.read_csv_rows(csv_name)
    assert len(rows) == 2 * len(C.TAU_SWEEP_FINE_S)
    n_ok = 0
    for row in rows:
        ctrl, tau_s = row["controller"], float(row["tau_s"])
        tag = f"{csv_name} {ctrl} tau={tau_s}"
        assert float(row["sst_ramp_mw_per_s"]) == ramp_mw_per_s, tag
        if row["bess_e_rated_mwh"] == "":
            assert row["status"].startswith("INFEASIBLE"), tag
            continue
        n = int(row["n_repeat_periods"])
        _, run = _repeat_run(csv_name, ctrl, tau_s, n)
        st_n, _ = ex3.repeat_status(run["metrics"])
        if row["status"] != "FEASIBLE":
            assert row["status"].startswith("INFEASIBLE") and "repeated operation" in row["status"], tag
            assert st_n != "FEASIBLE" or not ex3.convergence(run, n)["converged"], f"{tag}: CSV infeasible but run is periodic"
            continue
        n_ok += 1
        assert st_n == "FEASIBLE", f"{tag}: not repeat-feasible"
        _dc_independent_checks(tag, run, smc.margins(run))             # balance, 2C, SoC incl. final, margin >= 1.10
        ramp_run = np.abs(np.diff(run["p_sst_w"])).max() / run["dt_s"] / C.W_PER_MW
        assert ramp_run <= ramp_mw_per_s * (1 + 1e-9), f"{tag}: ramp {ramp_run}"
        _assert_converged(tag, run, n)
        rm = ex3.repeat_metrics(run, n)
        for k in ("repeat_v_dc_min_worst_v", "repeat_sc_soc_min_worst_pct", "repeat_sc_soc_max_worst_pct", "repeat_e_chopper_kwh",
                  "periodic_drift_kwh_per_period", "e_bess_throughput_ss_kwh", "e_sc_throughput_ss_kwh",
                  "e_loss_hess_ss_kwh", "e_cross_ss_kwh", "delta_e_stored_ss_kwh", "period_duration_ss_s"):
            assert abs(rm[k] - float(row[k])) <= 1e-6 * max(1.0, abs(rm[k])), f"{tag}: CSV {k}"
        assert abs(float(row["period_duration_ss_s"]) - run["dt_s"] * len(run["v_dc_v"]) / n) < 1e-9, tag
        m = run["metrics"]
        assert m["t_outside_window_s"] == 0 and m["e_chopper_kwh"] <= C.TOL_STATUS_KWH, tag
        assert m["v_dc_min_v"] >= C.V_DC_MIN_V and m["v_dc_max_v"] <= C.V_DC_MAX_V, tag
        assert m["e_unserved_kwh"] <= C.TOL_STATUS_KWH, tag
    assert n_ok > 0


def test_exp3_regime1_periodic_designs():
    """Regime 1 (0.5 MW/s): all 30 rows of exp3_tau_sweep_c1_c2.csv (limit-cycle sizing). Runtime ~5 min."""
    _check_periodic_csv(C.TAU_SWEEP_REGIME1_CSV, C.SST_RAMP_MW_PER_S)


def test_exp3_regime2_designs():
    """Regime 2 (0.1 MW/s): all 30 rows of exp3_tau_sweep_0p1mws.csv. Checks per FEASIBLE row: independent energy balance /
    bus identity, 2C, SoC incl. final, margin >= 1.10 on the whole converged run AND tail-adjusted, ramp <= limit,
    convergence (r < 1, extrapolated offset < tol), SS columns and period duration reproduced. Runtime ~10 min."""
    assert C.SST_RAMP_REGIME2_MW_PER_S < C.SST_RAMP_MW_PER_S
    _check_periodic_csv(C.TAU_SWEEP_REGIME2_CSV, C.SST_RAMP_REGIME2_MW_PER_S)


def test_exp3_periodic_recompute():
    """From-scratch recomputation of the periodic sizing (status and ratings must equal the CSV): Regime 1 C1 tau = 5 s
    and Regime 2 C2 tau = 30 s. Also: the single-period sizing (compute_tau_sweep) still reproduces Exp #2 at tau = 5 s
    exactly (test_exp3_tau5_reproduces_exp2). Runtime ~2 min."""
    t_s, p_mw = _profile()
    for csv_name, ramp, ctrl, tau_s in ((C.TAU_SWEEP_REGIME1_CSV, C.SST_RAMP_MW_PER_S, "C1", 5.0),
                                        (C.TAU_SWEEP_REGIME2_CSV, C.SST_RAMP_REGIME2_MW_PER_S, "C2", 30.0)):
        pt = ex3.periodic_point(t_s, p_mw, ctrl, tau_s, ramp)
        row = next(r for r in ex3.read_csv_rows(csv_name) if r["controller"] == ctrl and float(r["tau_s"]) == tau_s)
        assert pt["status"] == row["status"], f"{csv_name}: status {pt['status']} != CSV {row['status']}"
        assert abs(pt["result"]["sc_kwh"] / float(row["sc_e_rated_kwh"]) - 1) < 1e-8
        assert abs(pt["result"]["bess_mwh"] / float(row["bess_e_rated_mwh"]) - 1) < 1e-8


def test_exp3_tau5_reproduces_exp2():
    sweep, _ = _exp3()
    res2 = _runs2()[0]
    for ctrl in smc.CONTROLLERS:
        a, b = sweep[(ctrl, C.TAU_SWEEP_CHECK_S)]["result"]["run"], res2[ctrl]
        for k in ("v_dc_v", "p_sst_w", "p_bess_w", "p_sc_w", "e_bess_j", "e_sc_j"):
            assert np.array_equal(a[k], b[k]), f"{ctrl} {k} differs from Exp #2"
        assert a["cfg"].bess_e_mwh == b["cfg"].bess_e_mwh and a["cfg"].sc_e_kwh == b["cfg"].sc_e_kwh
    t_s, p_mw = _profile()
    rows = [ex3.sweep_row(c, tau_s, sweep[(c, tau_s)], duration_s(t_s)) for c in smc.CONTROLLERS for tau_s in C.TAU_SWEEP_FINE_S]
    ex3.assert_reproduces_exp2(rows)


def _ac_independent_checks(tag, r, margins_d, check_margin):
    cfg, dt_s = r["cfg"], r["dt_s"]
    e_cap_j = 0.5 * cfg.c_dc_f * np.append(r["v_dc_v"], np.sqrt(2 * r["e_cap_end_j"] / cfg.c_dc_f)) ** 2
    net_w = r["p_sst_w"] - r["p_load_w"] - r["p_chop_w"]                # bus has NO storage term
    thr_j = (np.abs(r["p_grid_w"]) + np.abs(r["p_sst_w"]) + np.abs(r["p_bess_w"]) + np.abs(r["p_sc_w"])
             + r["p_load_w"] + r["p_chop_w"]).sum() * dt_s
    assert abs(np.diff(e_cap_j) - net_w * dt_s).max() / thr_j < C.TOL_ENERGY_REL, f"{tag}: bus identity"
    # node balance and SST efficiency
    assert np.abs(r["p_grid_w"] + r["p_bess_w"] + r["p_sc_w"] - r["p_sst_in_w"]).max() < 1e-6 * C.W_PER_MW
    assert np.allclose(r["p_sst_w"], cfg.sst_eta_frac * r["p_sst_in_w"], rtol=1e-12, atol=0.0)
    # storage chains recomputed: node -> trafo -> PCS -> cell
    def chain(p_w, eta_cell_frac):
        p_int_w, loss_w = p_w.copy(), np.zeros_like(p_w)
        for eta_frac in (cfg.trafo_eta_frac, cfg.pcs_eta_frac, eta_cell_frac):
            nxt_w = np.where(p_int_w >= 0, p_int_w / eta_frac, p_int_w * eta_frac)
            loss_w += nxt_w - p_int_w
            p_int_w = nxt_w
        return p_int_w, loss_w
    pib_w, lb_w = chain(r["p_bess_w"], cfg.bess_eta_cell_frac)
    pis_w, ls_w = chain(r["p_sc_w"], cfg.sc_eta_cell_frac)
    assert min(lb_w.min(), ls_w.min()) >= 0 and r["p_loss_sst_w"].min() >= -1e-9
    losses_j = (lb_w + ls_w + r["p_loss_sst_w"]).sum() * dt_s
    d_est_j = (r["e_bess_end_j"] - r["e_bess_j"][0]) + (r["e_sc_end_j"] - r["e_sc_j"][0])
    assert abs(d_est_j + (pib_w.sum() + pis_w.sum()) * dt_s) / thr_j < C.TOL_ENERGY_REL, f"{tag}: internal energy"
    d_ecap_j = r["e_cap_end_j"] - r["e_cap0_j"]
    sys_err = abs(d_ecap_j + d_est_j - ((r["p_grid_w"] - r["p_load_w"] - r["p_chop_w"]).sum() * dt_s - losses_j))
    assert sys_err / thr_j < C.TOL_ENERGY_REL, f"{tag}: system balance {sys_err / thr_j:.2e}"
    assert r["energy_balance"]["max_rel_err"] < C.TOL_ENERGY_REL
    assert r["p_grid_w"].min() >= 0                                           # no export to the MV grid
    assert np.abs(np.diff(r["p_grid_w"])).max() / dt_s <= cfg.grid_ramp_mw_per_s * C.W_PER_MW * (1 + 1e-9), f"{tag}: grid ramp"
    if cfg.storage_on:
        assert np.abs(r["p_bess_w"]).max() <= cfg.bess_max_c_rate * cfg.bess_e_mwh * C.W_PER_MW * (1 + 1e-9), f"{tag}: 2C"
        eb = np.append(r["e_bess_j"], r["e_bess_end_j"]) / r["e_bess_rated_j"]
        es = np.append(r["e_sc_j"], r["e_sc_end_j"]) / r["e_sc_rated_j"]
        assert eb.min() >= C.BESS_SOC_MIN - SOC_SLACK_PCT and eb.max() <= C.BESS_SOC_MAX + SOC_SLACK_PCT, f"{tag}: BESS SoC"
        assert es.min() >= C.SC_SOC_MIN - SOC_SLACK_PCT and es.max() <= C.SC_SOC_MAX + SOC_SLACK_PCT, f"{tag}: SC SoC"
        if check_margin:
            assert min(margins_d.values()) >= C.SIZING_MARGIN - TOL_MARGIN_CHECK, f"{tag}: margin {margins_d}"
    else:
        assert not np.any(r["p_bess_w"]) and not np.any(r["p_sc_w"])


def test_exp3_ac_vs_dc_runs():
    sweep, ac = _exp3()
    n_case_i = n_case_ii = 0
    for key, (run, margins_d, status) in ac["ac_runs"].items():
        case, tau_s, sst_tau_s, scale_frac = key
        tag = f"AC-{case} tau={tau_s} sst_tau={sst_tau_s} x{scale_frac}"
        _ac_independent_checks(tag, run, margins_d, check_margin=(case == "ii"))
        m = run["metrics"]
        assert status == feasibility(m)[0] or status == ex3.STATUS_NOT_CONVERGED
        if status == "FEASIBLE":
            assert m["t_outside_window_s"] == 0 and m["e_chopper_kwh"] <= C.TOL_STATUS_KWH
            assert m["v_dc_min_v"] >= C.V_DC_MIN_V and m["v_dc_max_v"] <= C.V_DC_MAX_V
        if case == "i":
            n_case_i += 1
            # SST ramp limit kept: storage on the AC side cannot bypass it -> Scenario-A-like, for ANY size
            assert status != "FEASIBLE" and m["v_dc_min_v"] < C.V_UVLO_V and m["e_unserved_kwh"] > C.TOL_STATUS_KWH
            assert m["sst_ramp_max_mw_per_s"] <= run["cfg"].sst_ramp_mw_per_s * (1 + 1e-6)
        else:
            n_case_ii += 1
            assert m["sst_ramp_max_mw_per_s"] > run["cfg"].grid_ramp_mw_per_s   # SST carries the full transient
    assert n_case_i == len(C.AC_CASE_I_STORAGE_SCALE_FRAC)
    assert n_case_ii == len(C.AC_LPF_TAU_CANDIDATES_S) + len(C.AC_SST_TAU_VARIANTS_S)
    # case (i) behaves like Scenario A (same metrics within a few %, grid-side ramp differs by 1/ETA_SST)
    mA = _runs()[0]["A"]["metrics"]
    for key, (run, _, _) in ac["ac_runs"].items():
        if key[0] == "i":
            m = run["metrics"]
            assert abs(m["v_dc_min_v"] - mA["v_dc_min_v"]) < 0.02 * mA["v_dc_min_v"]
            assert abs(m["e_unserved_kwh"] - mA["e_unserved_kwh"]) < 0.10 * mA["e_unserved_kwh"]
    # DC reference rows exist for C1 and C2 at tau = 5 s and equal Exp #2 designs
    rows = {r["case_id"]: r for r in ac["rows"]}
    for ctrl in smc.CONTROLLERS:
        row = rows[f"DC-{ctrl}-tau{C.LPF_TAU_S:g}"]
        assert row["bess_e_rated_mwh"] == _runs2()[0][ctrl]["cfg"].bess_e_mwh
    for r in ac["rows"]:
        assert r["energy_balance_rel_err"] < C.TOL_ENERGY_REL, r["case_id"]
        if r["coupling"] == "AC" and r["case"] == "AC-ii":
            assert r["sizing_margin_bess"] >= C.SIZING_MARGIN - TOL_MARGIN_CHECK, r["case_id"]


def test_exp3_econ_independent_recompute():
    """Independent re-implementation (no import of run_experiment3_econ) of two econ rows from config + sim CSVs:
    Base C2 @ decision-rule tau (HESS-basis TCO) and the headline DC-vs-AC row (AC-ii tau 5 s / SST 2 ms vs DC-C1 @ 5 s,
    system basis). Compared with the econ CSVs at relative tolerance 1e-9."""
    import csv

    def read(name):
        with open(os.path.join(SRC, "..", "results", name)) as fh:
            return list(csv.DictReader(fh))
    sweep = {(r["controller"], float(r["tau_s"])): r for r in read("exp3_tau_sweep_c1_c2.csv")}
    phys = {r["case_id"]: r for r in read("exp3_ac_vs_dc_physics.csv")}
    duty = sum(C.DUTY_TIME_MIX_FRAC["base"][m] * C.DUTY_STRESS_FRAC_PER_MODE[m] for m in C.DUTY_MODES)
    ann_y = sum((1.0 + C.WACC) ** (-t) for t in range(1, C.HORIZON_YEARS + 1))
    p_it_kw = C.P_IT_MW * C.KW_PER_MW

    def units(life_y, price_at, first_cost):
        times, k = [], 1
        while k * life_y < C.HORIZON_YEARS - 1e-9:
            times.append(k * life_y)
            k += 1
        repl = sum(price_at(t) * (1.0 + C.WACC) ** (-t) for t in times)
        t_last = times[-1] if times else 0.0
        last_cost = price_at(t_last) if times else first_cost
        resid = max(0.0, t_last + life_y - C.HORIZON_YEARS) / life_y * last_cost * (1.0 + C.WACC) ** (-C.HORIZON_YEARS)
        return repl, resid

    def tco_row(r, coupling, system, ss=False):
        dur = float(r["period_duration_ss_s"]) if ss else float(r["profile_duration_s"])   # steady-state period (periodic) vs single run
        k_year = C.HOURS_PER_YEAR * C.S_PER_H / dur
        k_sst = C.HOURS_PER_YEAR * C.S_PER_H / float(r["profile_duration_s"])             # SST-pass energy is a single-period quantity
        e_b_kwh, p_b_kw = float(r["bess_e_rated_mwh"]) * C.KWH_PER_MWH, float(r["bess_p_rated_mw"]) * C.KW_PER_MW
        e_sc, p_sc_kw = float(r["sc_e_rated_kwh"]), float(r["sc_p_rated_mw"]) * C.KW_PER_MW
        pc_b = (C.DCDC_BESS_EUR_PER_KW["base"] if coupling == "DC" else C.AC_COUPLED_TOTAL_EUR_PER_KW["base"]) * p_b_kw
        pc_s = (C.DCDC_SC_EUR_PER_KW["base"] if coupling == "DC" else C.AC_COUPLED_TOTAL_EUR_PER_KW["base"]) * p_sc_kw
        cap_b, cap_s = C.LFP_RACK_EUR_PER_KWH["base"] * e_b_kwh, C.SC_MODULE_EUR_PER_KWH["base"] * e_sc
        sfx = "_ss" if ss else ""   # Regime 2: converged steady-state throughput / loss columns
        efc = float(r[f"e_bess_throughput{sfx}_kwh"]) * k_year * duty / (2.0 * e_b_kwh)
        life_b = min(C.LFP_CALENDAR_LIFE_YEARS, C.LFP_EFC_LIMIT / efc)
        cyc = float(r[f"e_sc_throughput{sfx}_kwh"]) * k_year * duty / (2.0 * e_sc)
        life_s = min(C.SC_CALENDAR_LIFE_YEARS_CASES["base"], C.SC_CYCLE_LIFE_CYCLES / cyc)
        learn = lambda t: (1.0 + C.LFP_LEARNING_FRAC_PER_YR["base"]) ** min(t, C.LFP_LEARNING_LAST_YEAR - C.LFP_LEARNING_FIRST_YEAR)
        rep_b, res_b = units(life_b, lambda t: C.LFP_AUGMENTATION_EUR_PER_KWH["base"] * e_b_kwh * learn(t), cap_b)
        rep_s, res_s = units(life_s, lambda t: cap_s, cap_s)
        if coupling == "DC":
            loss_storage = float(r["e_loss_hess_ss_kwh" if ss else "e_loss_adj_hess_kwh"]) * k_year * duty
            sst_kwh = float(r["e_sst_kwh"])
        else:
            loss_storage = (float(r["e_loss_system_adj_kwh"]) - float(r["e_loss_sst_kwh"])) * k_year * duty
            sst_kwh = float(r["e_sst_out_kwh"])
        loss_kwh = loss_storage
        if system:
            loss_kwh += sst_kwh * (1.0 / C.ETA_SST_FRAC["base"] - 1.0) * k_sst * C.LOAD_FACTOR
        om = (C.OM_BESS_FRAC_PER_YR * cap_b + C.OM_SC_FRAC_PER_YR * cap_s
              + C.OM_POWER_ELECTRONICS_FRAC_PER_YR * (pc_b + pc_s)) * ann_y
        total = cap_b + cap_s + pc_b + pc_s + rep_b + rep_s - C.RESIDUAL_CREDIT_IN_BASE_FLAG * (res_b + res_s) + loss_kwh * C.ELECTRICITY_EUR_PER_KWH * ann_y + om
        return total / p_it_kw
    # (1) Base C2 at the decision-rule tau
    taus = sorted(t for (c, t) in sweep if c == "C2")
    vals = [tco_row(sweep[("C2", t)], "DC", False, ss=True) for t in taus]
    tau_dec = next(t for t, v in zip(taus, vals) if v <= min(vals) * (1.0 + C.TAU_DECISION_TOL_FRAC))
    row = [r for r in read("exp3_tco_tau_sweep.csv")
           if r["controller"] == "C2" and r["duty_case"] == "base" and int(r["is_tau_decision_rule_2pct_flag"]) == 1]
    assert len(row) == 1 and float(row[0]["tau_s"]) == tau_dec, "decision-rule tau differs"
    v_csv, v_ind = float(row[0]["tco_total_eur_per_kw_it"]), vals[taus.index(tau_dec)]
    assert abs(v_csv - v_ind) <= 1e-9 * abs(v_ind), (v_csv, v_ind)
    # (1b) Regime 2 (0.1 MW/s, periodic sizing, steady-state columns): Base C1 and C2 at the decision-rule tau,
    # INFEASIBLE points excluded from the selection
    r2 = {(r["controller"], float(r["tau_s"])): r for r in read(C.TAU_SWEEP_REGIME2_CSV)}
    for ctrl in ("C1", "C2"):
        t2 = sorted(t for (c, t), r in r2.items() if c == ctrl and r["status"] == "FEASIBLE")
        v2 = [tco_row(r2[(ctrl, t)], "DC", False, ss=True) for t in t2]
        tau2 = next(t for t, v in zip(t2, v2) if v <= min(v2) * (1.0 + C.TAU_DECISION_TOL_FRAC))
        row2 = [r for r in read("exp3_tco_tau_sweep_0p1mws.csv")
                if r["controller"] == ctrl and r["duty_case"] == "base" and r["is_tau_decision_rule_2pct_flag"] == "1"]
        assert len(row2) == 1 and float(row2[0]["tau_s"]) == tau2, ("R2 decision tau", ctrl)
        ref2 = v2[t2.index(tau2)]
        assert abs(float(row2[0]["tco_total_eur_per_kw_it"]) - ref2) <= 1e-9 * abs(ref2), ("R2", ctrl)
        assert all(r["tco_total_eur_per_kw_it"] == "" for r in read("exp3_tco_tau_sweep_0p1mws.csv")
                   if r["status"] != "FEASIBLE")
    # (2) headline DC-vs-AC row (system basis)
    t_ac = tco_row(phys["AC-ii-tau5-sst2ms-x1"], "AC", True)
    t_dc = tco_row(sweep[("C1", 5.0)], "DC", True, ss=True)
    hl = [r for r in read("exp3_dc_vs_ac_tco.csv")
          if r["record_type"] == "dc_vs_ac" and r["comparison_role"] == "headline_coupling_effect"
          and r["duty_case"] == "base"]
    assert len(hl) == 1
    for key, ind in (("comparison_basis_tco_ac_eur_per_kw_it", t_ac), ("comparison_basis_tco_dc_eur_per_kw_it", t_dc),
                     ("saving_dc_vs_ac_eur_per_kw_it", t_ac - t_dc)):
        assert abs(float(hl[0][key]) - ind) <= 1e-9 * abs(ind), (key, hl[0][key], ind)


# ---------------------------------------------------------------- Experiment #4 simulation tests (added; Exp #1-#3 tests above are untouched)
import ai_load_profile_exp4 as p4  # noqa: E402
import run_experiment4_sim as ex4  # noqa: E402


@lru_cache(maxsize=None)
def _p4_profile(name):
    return p4.PROFILES[name]()


def _csv4(name):
    return ex3.read_csv_rows(name)


def test_exp4_config_and_literals():
    assert C.RAMP_SWEEP_MW_PER_S == (0.1, 0.2, 0.5, 1.0, 2.0)
    assert set(C.TAU_SWEEP_EXP4_S) <= set(C.TAU_SWEEP_FINE_S)
    assert C.ETA_SST_FRAC["base"] == 0.9885 and C.P_IT_MW == 20.0 and C.DT_S == 1e-3
    assert C.SC_N1_FACTOR_FRAC == 0.75 and abs(C.SC_N1_FACTOR_FRAC * C.SC_N_PLUS1_FACTOR_FRAC - 1.0) < 1e-15
    assert abs(C.SC_N_PLUS1_FACTOR_FRAC - 4.0 / 3.0) < 1e-15
    assert C.ASYNC_N_CLUSTERS * (C.P_IT_MW / C.ASYNC_N_CLUSTERS) == C.P_IT_MW
    banned = {"640", "640.0", "760", "760.0", "800", "800.0", "835", "835.0", "840", "840.0",
              "1.10", "1.1", "3.6e6", "3.6e9", "1e6", "1e3", "1000", "1000000", "10e3", "42"}
    bad = [f"{fn}:{line} {tok}" for fn in ("ai_load_profile_exp4.py", "run_experiment4_sim.py")
           for line, tok in _number_tokens(os.path.join(SRC, fn)) if tok in banned]
    assert not bad, f"hard-coded contract literals: {bad}"
    for _, _, _, ramp, csv_name in C.RESILIENCE_DESIGNS:
        assert ramp in C.EXP4_REUSE_RAMP_CSV and C.EXP4_REUSE_RAMP_CSV[ramp] == csv_name


def test_exp4_profiles():
    base_mean_mw = p4.baseline_mean_mw()
    for name in p4.PROFILES:
        t_s, p_mw = _p4_profile(name)
        n_per = int(round(C.PROFILE_T_END_S / C.DT_S))
        assert len(t_s) == n_per + 1 and abs(t_s[1] - t_s[0] - C.DT_S) < 1e-12, name
        assert p_mw.max() <= C.P_IT_MW + 1e-12 and p_mw.min() > 0.0, name            # IT contract, closed profile
        if name != C.BASELINE_PROFILE_NAME:
            assert p_mw[0] == p_mw[-1], f"{name}: not closed"
            assert abs(np.diff(np.append(p_mw[:-1], p_mw[0])).max()) < C.P_IT_MW, name
            assert abs(p_mw[:-1].mean() / base_mean_mw - 1.0) < 1e-3, f"{name}: mean load differs from the baseline"
            again = p4.PROFILES[name]()[1]
            assert np.array_equal(again, p_mw), f"{name}: not reproducible (fixed seed)"
    off_s = p4.async_phase_offsets_s()
    d_s = np.abs(off_s[:, None] - off_s[None, :])
    d_s = np.minimum(d_s, C.PROFILE_T_END_S - d_s) + np.eye(len(off_s)) * C.PROFILE_T_END_S
    assert len(off_s) == C.ASYNC_N_CLUSTERS and d_s.min() >= C.ASYNC_MIN_PHASE_SEPARATION_S
    st_b, st_a, st_i = (p4.load_stats(*_p4_profile(n)) for n in p4.PROFILES)
    assert st_a["p_load_swing_mw"] < st_b["p_load_swing_mw"] and st_i["p_load_swing_mw"] < st_a["p_load_swing_mw"]
    assert st_i["p_load_ramp_1s_max_mw_per_s"] < st_b["p_load_ramp_1s_max_mw_per_s"]
    for kind in ("drops", "mixed"):
        t_s, p_mw = p4.b2b_profile(kind)
        assert p_mw.max() <= C.P_IT_MW and t_s[1] - t_s[0] <= C.DT_MAX_S


def _check_exp4_periodic_row(tag, row, profile_name):
    """Re-simulate one FEASIBLE periodic row from its CSV ratings over n_repeat_periods back-to-back periods."""
    t_s, p_mw = _p4_profile(profile_name)
    n = int(row["n_repeat_periods"])
    tt_s, pp_mw = ex3.tile_profile(t_s, p_mw, n)
    run = smc.simulate(tt_s, pp_mw, _cfg_from_row(row))
    assert ex3.repeat_status(run["metrics"])[0] == "FEASIBLE", f"{tag}: not repeat-feasible"
    _dc_independent_checks(tag, run, smc.margins(run))
    _assert_converged(tag, run, n)
    assert np.abs(np.diff(run["p_sst_w"])).max() / run["dt_s"] / C.W_PER_MW <= float(row["sst_ramp_mw_per_s"]) * (1 + 1e-9), tag
    rm = ex3.repeat_metrics(run, n)
    for k in ("e_bess_throughput_ss_kwh", "e_sc_throughput_ss_kwh", "e_loss_hess_ss_kwh", "repeat_v_dc_min_worst_v"):
        assert abs(rm[k] - float(row[k])) <= 1e-6 * max(1.0, abs(rm[k])), f"{tag}: CSV {k}"
    m = run["metrics"]
    assert m["t_outside_window_s"] == 0 and m["e_chopper_kwh"] <= C.TOL_STATUS_KWH and m["e_unserved_kwh"] <= C.TOL_STATUS_KWH, tag
    run_1 = smc.simulate(t_s, p_mw, _cfg_from_row(row))
    assert abs(np.abs(run_1["p_load_dem_w"] - run_1["p_sst_w"]).max() / C.W_PER_MW - float(row["peak_dp_mw"])) < 1e-9, f"{tag}: peak dP"


def test_exp4_ramp_sweep_csv():
    rows = _csv4(C.EXP4_RAMP_CSV)
    assert len(rows) == len(C.RAMP_SWEEP_MW_PER_S) * len(smc.CONTROLLERS) * len(C.TAU_SWEEP_EXP4_S)
    for r in rows:
        assert float(r["sst_ramp_mw_per_s"]) == float(r["ramp_mw_per_s"]) and r["source"]
        assert r["status"] == "FEASIBLE" or (r["status"].startswith("INFEASIBLE") and r["status_reasons"]), r
        assert r["dt_s"] == C.DT_S and r["seed"] == C.SEED and r["p_it_mw"] == C.P_IT_MW
        if r["status"] == "FEASIBLE":
            assert r["energy_balance_rel_err"] < C.TOL_ENERGY_REL and r["bess_peak_c_rate"] <= C.BESS_C_RATE_MAX * (1 + 1e-9)
            assert r["periodic_converged"] == 1 and r["sizing_margin_tail_adjusted_min"] >= C.SIZING_MARGIN - TOL_MARGIN_CHECK
            assert r["repeat_e_chopper_kwh"] <= C.TOL_STATUS_KWH and r["repeat_v_dc_min_worst_v"] >= C.V_DC_MIN_V
            assert r["repeat_v_dc_max_worst_v"] <= C.V_DC_MAX_V
    for ramp, csv_name in C.EXP4_REUSE_RAMP_CSV.items():       # reused rows are the audited Exp #3 rows (ratings identical)
        old = {(r["controller"], r["tau_s"]): r for r in _csv4(csv_name)}
        for r in (x for x in rows if x["ramp_mw_per_s"] == ramp):
            o = old[(r["controller"], r["tau_s"])]
            assert r["source"] == csv_name
            for k in ("bess_e_rated_mwh", "sc_e_rated_kwh", "sc_p_rated_mw", "e_loss_hess_ss_kwh"):
                assert r[k] == o[k], (csv_name, k)
    new = [r for r in rows if r["source"] == "exp4_run" and r["status"] == "FEASIBLE"]
    assert new, "no new feasible rows"
    pick = [next(r for r in new if r["controller"] == "C1" and r["ramp_mw_per_s"] == 2.0 and r["tau_s"] == 10.0),
            next(r for r in new if r["controller"] == "C2" and r["ramp_mw_per_s"] == 0.2 and r["tau_s"] == 30.0)]
    for r in pick:
        _check_exp4_periodic_row(f"4A {r['controller']} {r['tau_s']} {r['ramp_mw_per_s']}", r, C.BASELINE_PROFILE_NAME)


def test_exp4_workloads_csv():
    rows = _csv4(C.EXP4_WORKLOAD_CSV)
    assert len(rows) == len(p4.PROFILES) * len(smc.CONTROLLERS) * len(C.TAU_SWEEP_EXP4_S)
    for r in rows:
        assert r["profile"] in p4.PROFILES and r["ramp_mw_per_s"] == C.SST_RAMP_MW_PER_S
        assert r["p_load_peak_mw"] <= C.P_IT_MW + 1e-9
        if r["status"] == "FEASIBLE":
            assert r["energy_balance_rel_err"] < C.TOL_ENERGY_REL and r["periodic_converged"] == 1
            assert r["repeat_e_chopper_kwh"] <= C.TOL_STATUS_KWH and r["bess_peak_c_rate"] <= C.BESS_C_RATE_MAX * (1 + 1e-9)
        else:
            assert r["status"].startswith("INFEASIBLE") and r["status_reasons"], r
    for prof in p4.PROFILES:
        stats = p4.load_stats(*_p4_profile(prof))
        for r in (x for x in rows if x["profile"] == prof):
            for k, v in stats.items():
                assert abs(r[k] - v) <= 1e-9 * max(1.0, abs(v)), (prof, k)
    for prof, ctrl, tau_s in (("async_4x5mw", "C2", 30.0), ("inference", "C1", 5.0)):
        r = next(x for x in rows if x["profile"] == prof and x["controller"] == ctrl and x["tau_s"] == tau_s)
        if r["status"] == "FEASIBLE":
            _check_exp4_periodic_row(f"4B {prof} {ctrl} {tau_s}", r, prof)


def test_exp4_resilience_csv():
    rows = _csv4(C.EXP4_RESILIENCE_CSV)
    cases = [r for r in rows if r["hardware_state"] and not str(r["hardware_state"]).startswith("bisection")]
    assert len(cases) >= 2 * 3 * 3
    for design in C.RESILIENCE_DESIGNS:
        d_id, ctrl, tau_s, ramp, csv_name = design
        orig = next(r for r in _csv4(csv_name) if r["controller"] == ctrl and r["tau_s"] == tau_s)
        for r in (x for x in cases if x["design_id"] == d_id):
            # fixed hardware: BESS rating unchanged, SC energy and power scaled by exactly the string factor
            assert r["bess_e_rated_mwh"] == orig["bess_e_rated_mwh"], r["case_id"]
            f = r["sc_string_factor_frac"]
            assert abs(r["sc_e_rated_kwh"] / orig["sc_e_rated_kwh"] - f) < 1e-9 and abs(r["sc_p_rated_mw"] / orig["sc_p_rated_mw"] - f) < 1e-9
            if r["status"] != "INFEASIBLE (DC link collapse)":
                assert r["energy_balance_rel_err"] < C.TOL_ENERGY_REL, r["case_id"]
                assert r["bess_peak_c_rate"] <= C.BESS_C_RATE_MAX * (1 + 1e-9), r["case_id"]
                assert r["uvlo_event"] == int(r["v_dc_min_v"] < C.V_UVLO_V), r["case_id"]
                ok = (r["e_chopper_kwh"] <= C.TOL_STATUS_KWH and r["t_chopper_on_s"] == 0 and r["t_outside_window_s"] == 0
                      and r["t_below_uvlo_s"] == 0 and r["e_unserved_kwh"] <= C.TOL_STATUS_KWH)
                assert r["survives"] == int(ok), r["case_id"]
                assert r["sc_soc_min_pct"] >= C.SC_SOC_MIN * C.PCT_PER_FRAC - 1e-6 and r["sc_soc_max_pct"] <= C.SC_SOC_MAX * C.PCT_PER_FRAC + 1e-6
                assert r["bess_soc_min_pct"] >= C.BESS_SOC_MIN * C.PCT_PER_FRAC - 1e-6 and r["bess_soc_max_pct"] <= C.BESS_SOC_MAX * C.PCT_PER_FRAC + 1e-6
        states = {r["hardware_state"] for r in cases if r["design_id"] == d_id}
        assert {"intact", "n1_one_string_lost", "n_plus1_spare_installed_one_string_lost"} <= states
        # spare installed (x4/3) then one string lost = original ratings exactly
        sp = next(r for r in cases if r["design_id"] == d_id and r["hardware_state"] == "n_plus1_spare_installed_one_string_lost")
        assert abs(sp["sc_e_rated_kwh"] / orig["sc_e_rated_kwh"] - 1.0) < 1e-9
        # independent re-simulation of the N-1 case with the worst scenario (+ time-series consistency)
        n1 = next(r for r in cases if r["design_id"] == d_id and r["hardware_state"] == "n1_one_string_lost" and r["scenario"] == "b2b_mixed")
        t_s, p_mw = p4.b2b_profile("mixed")
        run = smc.simulate(t_s, p_mw, replace(_cfg_from_row(orig), sc_e_kwh=orig["sc_e_rated_kwh"] * C.SC_N1_FACTOR_FRAC,
                                              sc_p_max_mw=orig["sc_p_rated_mw"] * C.SC_N1_FACTOR_FRAC))
        _dc_check_no_margin(f"4C {d_id} n1 mixed", run)
        assert abs(run["metrics"]["v_dc_min_v"] - n1["v_dc_min_v"]) < 1e-6 and abs(run["metrics"]["e_chopper_kwh"] - n1["e_chopper_kwh"]) < 1e-9
        assert abs(float((run["p_chop_w"] > 0).sum() * run["dt_s"]) - n1["t_chopper_on_s"]) < 1e-9
        ts = [r for r in _csv4(C.EXP4_RESILIENCE_TS_CSV) if r["case_id"] == n1["case_id"]]
        assert ts and abs(min(r["v_dc_min_window_v"] for r in ts) - n1["v_dc_min_v"]) < 1e-3
        assert abs(max(r["p_chopper_mw"] for r in ts) - n1["p_chopper_peak_mw"]) < 1e-5
        # bisection results: the stated minimum extra SC fraction survives, a value clearly below it does not
        for r in (x for x in rows if x["design_id"] == d_id and str(x["hardware_state"]).startswith("bisection")):
            if r["survives"] != 1 or r["sc_extra_installed_frac"] <= 0.0:
                continue
            members = r["scenario"].split("+")
            x_frac = r["sc_extra_installed_frac"]
            assert abs(r["sc_extra_installed_kwh"] - x_frac * orig["sc_e_rated_kwh"]) < 1e-6
            for scn, x_test, expect in (("worst", x_frac, True), ("worst", x_frac - 3 * C.N_PLUS1_BISECT_TOL_FRAC, False)):
                oks = []
                for s in members:
                    cfg = replace(_cfg_from_row(orig), sc_e_kwh=orig["sc_e_rated_kwh"] * (1 + x_test) * C.SC_N1_FACTOR_FRAC,
                                  sc_p_max_mw=orig["sc_p_rated_mw"] * (1 + x_test) * C.SC_N1_FACTOR_FRAC)
                    run_s, _ = ex4._simulate_case(cfg, s)
                    oks.append(run_s is not None and ex4._survives(run_s["metrics"], float((run_s["p_chop_w"] > 0).sum() * run_s["dt_s"])))
                assert all(oks) == expect, f"{d_id} {members} x={x_test}: survives {oks}, expected {expect}"


def _dc_check_no_margin(tag, r):
    """_dc_independent_checks without the 2C / SoC window being asserted as sizing: use it with a margin dict that passes."""
    _dc_independent_checks(tag, r, {"bess": C.SIZING_MARGIN, "sc_energy": C.SIZING_MARGIN, "sc_power": C.SIZING_MARGIN})


def _info():
    lines = []
    r1, _ = _runs()
    for name in ("A", "B"):
        m = r1[name]["metrics"]
        lines.append(f"  [info] scenario {name}: {feasibility(m)[0]}; V_dc {m['v_dc_min_v']:.1f}-"
                     f"{m['v_dc_max_v']:.1f} V, {m['t_outside_window_s']:.2f} s outside window")
    for name, r in _all_runs().items():
        m = r["metrics"]
        lines.append(f"  [info] {name}: dE_stored BESS {m['delta_e_bess_stored_kwh']:+.3f} kWh, "
                     f"SC {m['delta_e_sc_stored_kwh']:+.3f} kWh, total {m['delta_e_stored_kwh']:+.3f} kWh; "
                     f"in-loop balance err {r['energy_balance']['max_rel_err']:.1e}")
    m1, m2 = (_runs2()[0][n]["metrics"] for n in ("C1", "C2"))
    lines.append(f"  [info] C2 vs C1 HESS losses raw {m2['e_loss_hess_kwh']:.3f} vs {m1['e_loss_hess_kwh']:.3f} kWh, "
                 f"equal-end-state {m2['e_loss_adj_hess_kwh']:.3f} vs {m1['e_loss_adj_hess_kwh']:.3f} kWh")
    sweep, ac = _exp3()
    n_feas = sum(pt["status"] == "FEASIBLE" for pt in sweep.values())
    lines.append(f"  [info] Exp #3 tau sweep: {n_feas}/{len(sweep)} points FEASIBLE")
    r2 = ex3.read_csv_rows(C.TAU_SWEEP_REGIME2_CSV)
    lines.append(f"  [info] Exp #3 Regime 2 ({C.SST_RAMP_REGIME2_MW_PER_S} MW/s, limit-cycle sizing): "
                 f"{sum(r['status'] == 'FEASIBLE' for r in r2)}/{len(r2)} points FEASIBLE")
    r1 = ex3.read_csv_rows(C.TAU_SWEEP_REGIME1_CSV)
    lines.append(f"  [info] Exp #3 Regime 1 periodic sweep: {sum(r['status'] == 'FEASIBLE' for r in r1)}/{len(r1)} points FEASIBLE")
    e2 = {r["controller"]: r for r in ex3.read_csv_rows("exp2_c1_vs_c2.csv")}
    for r in r1:
        if r["tau_s"] == C.TAU_SWEEP_CHECK_S:
            d = {k: 100 * (r[k] / e2[r["controller"]][k] - 1) for k in ("bess_e_rated_mwh", "sc_e_rated_kwh", "sc_p_rated_mw")}
            lines.append(f"  [info] periodic R1 vs Exp #2 at tau = 5 s, {r['controller']}: " +
                         ", ".join(f"{k} {v:+.2f} %" for k, v in d.items()))
    for r in ac["rows"]:
        if r["coupling"] == "AC":
            lines.append(f"  [info] {r['case_id']}: {r['status']}; V_dc {r['v_dc_min_v']:.1f}-{r['v_dc_max_v']:.1f} V, "
                         f"unserved {r['e_unserved_kwh']:.2f} kWh, balance err {r['energy_balance_rel_err']:.1e}")
    return lines


# ============================================================================ Exp #4E tests (appended 2026-12-13)
def _e4e_rows(name):
    return ex3.read_csv_rows(name)


def _e4e_p1():
    sys.path.insert(0, os.path.expanduser("~/Desktop/sst-datacenter-800vdc/src"))
    import sst_model as p1m
    return p1m


def test_exp4e_gap_and_breakeven_independent():
    """Independent recompute of the base gap and of one break-even row from closed forms and Project 1 (read-only)."""
    p1m = _e4e_p1()
    p = p1m.Params()
    ann = sum((1 + C.WACC) ** -t for t in range(1, C.HORIZON_YEARS + 1))
    assert abs(p1m.npv(p) - C.SST_GAP_EXACT_EUR_PER_KW_IT) < 5e-4
    br = _e4e_rows("exp4e_systemic_bridge.csv")
    fin = {r["case"]: r["pv_added_eur_per_kw_it"] for r in br if r["item"] == "FINAL_like_for_like_gap"}
    foot = {k: C.E4E_FOOTPRINT_INCREMENT_M2_PER_MW[k] * C.P1_RED_C * C.E4E_ELECTRICAL_ROOM_EUR_PER_M2 / 1000.0 for k in C.E4E_CASES}
    lv = {k: C.E4E_LV_COPPER_EUR_PER_KW_IT[k] * C.P1_RED_B for k in C.E4E_CASES}
    # Base cooling by hand: d_heat = trafo 0.5 % - 0.5 pp = 0 -> 0
    assert abs(C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["base"] - C.P1_D_ETA_PP_BASE / C.PCT_PER_FRAC) < 1e-15
    assert abs(fin["base"] - (-230.825 + 0.0 + foot["base"] + lv["base"] + 0.0)) < 5e-4, fin["base"]
    # Low/High cooling by brute-force corners, independent of the script
    import itertools
    def cool(tr, cop, cx):
        d = tr - C.P1_D_ETA_PP_BASE / C.PCT_PER_FRAC
        return -d * (cx + C.HOURS_PER_YEAR * C.LOAD_FACTOR * C.ELECTRICITY_EUR_PER_KWH / cop * ann)
    vals = [cool(tr, cop, cx) for tr, cop, cx in itertools.product((0.004, 0.007), (3.0, 6.0), (300.0, 800.0))]
    assert abs(fin["low"] - (C.SST_GAP_EXACT_EUR_PER_KW_IT + foot["low"] + lv["low"] + min(vals))) < 5e-4
    assert abs(fin["high"] - (C.SST_GAP_EXACT_EUR_PER_KW_IT + foot["high"] + lv["high"] + max(vals))) < 5e-4
    assert fin["low"] < fin["base"] < fin["high"]
    # break-even row: base case, dAFE = 50 EUR/kW  ->  418.07 + (gamma3 + 50) / red_c
    be = [r for r in _e4e_rows("exp4e_afe_breakeven.csv") if r["gamma3_case"] == "base" and r["delta_capex_afe_eur_per_kw_it"] == 50.0][0]
    credit = foot["base"] + lv["base"] + 50.0   # dAFE in EUR/kW IT, added directly (no red_b)
    exp_be = p1m.break_even_sst_price(p) + credit / p.red_c
    assert abs(be["sst_capex_breakeven_eur_per_kw_installed"] - exp_be) < 1e-6
    # consistency: SST priced at that break-even gives NPV = gap + credit... NPV(C-B) at price be, with the credit, is zero
    q = replace(p, sst_cost=exp_be)
    assert abs(p1m.npv(q) + credit) < 1e-6, "NPV at the break-even price must cancel the credit"
    assert abs(be["sst_gap_eur_per_kw_it"] - (p1m.npv(p) + credit)) < 5e-5 and be["afe_sensitivity_only_flag"] == 1
    assert all(r["afe_sensitivity_only_flag"] == int(r["delta_capex_afe_eur_per_kw_it"] > 0) for r in _e4e_rows("exp4e_afe_breakeven.csv"))


def test_exp4e_no_double_count():
    br = _e4e_rows("exp4e_systemic_bridge.csv")
    p1m = _e4e_p1()
    p = p1m.Params()
    for r in br:
        if r["attribution"] == "already_in_project1_not_credited" and not r["item"].startswith("memo_"):
            assert r["pv_added_eur_per_kw_it"] == 0.0 and r["credited_to_like_for_like_gap_flag"] == 0, r["item"]
        if r["item"].startswith("memo_") or r["item"].startswith("Urban"):
            assert r["credited_to_like_for_like_gap_flag"] == 0, r["item"]
    assert {r["item"] for r in br if r["attribution"] == "already_in_project1_not_credited"} >= {
        "P1_space_1p0_m2_per_mw", "P1_efficiency_0p5pp_electricity", "P1_B_rectifier_SiC_AFE_capex"}
    sp = [r for r in br if r["item"] == "P1_space_1p0_m2_per_mw"][0]
    assert abs(sp["value_already_in_project1_eur_per_kw_it"] - p.space_value) < 1e-6
    # space increment uses only m2/MW ABOVE the credited 1.0 (not 1.0 + increment)
    for r in (x for x in br if x["item"].startswith("footprint_increment")):
        inc = C.E4E_FOOTPRINT_INCREMENT_M2_PER_MW[r["case"]]
        assert abs(r["pv_added_eur_per_kw_it"] - inc * p.red_c * p.building_cost / 1000.0) < 1e-6
    assert all(v == 0.0 for v in C.E4E_DELTA_CAPEX_AFE_EUR_PER_KW.values()), "dAFE_base must be 0 (B rectifier already an AFE)"
    assert abs(C.E4E_ELECTRICAL_ROOM_EUR_PER_M2 - p.building_cost) < 1e-6 and C.P1_SPACE_M2_PER_MW_CREDITED == p.space_m2_per_mw
    for case in C.E4E_CASES:   # the credited Gamma-3 rows contain no AFE term and the final gap adds exactly Gamma-3
        g = sum(r["pv_added_eur_per_kw_it"] for r in br if r["case"] == case and r["credited_to_like_for_like_gap_flag"] == 1
                and r["item"] in ("footprint_increment_above_1p0_m2_per_mw", "LV_AC_copper_B_only", "cooling_net_indoor"))
        f = [r for r in br if r["case"] == case and r["item"] == "FINAL_like_for_like_gap"][0]["pv_added_eur_per_kw_it"]
        assert abs(f - (C.SST_GAP_EXACT_EUR_PER_KW_IT + g)) < 1e-6


def test_exp4e_cooling_sign():
    br = [r for r in _e4e_rows("exp4e_systemic_bridge.csv") if r["item"] == "cooling_net_indoor"]
    assert len(br) == 3
    for r in br:
        d = r["d_heat_indoor_pct_of_load"]
        t = r["pv_added_eur_per_kw_it"]
        assert (d > 1e-9 and t < 0) or (d < -1e-9 and t > 0) or (abs(d) <= 1e-9 and abs(t) < 1e-9), (r["case"], d, t)
        assert abs(r["pv_cooling_opex_eur_per_kw_it"] + r["pv_cooling_capex_eur_per_kw_it"] - t) < 1e-9
    base = [r for r in br if r["case"] == "base"][0]
    # Base indoor heat: SST 1 - ETA_SST(base) vs B rectifier; the difference is derived, not forced
    assert abs((1.0 - C.ETA_SST_FRAC["base"]) - (C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC["base"] + C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["base"]
                                                 - C.P1_D_ETA_PP_BASE / C.PCT_PER_FRAC)) < 1e-9
    assert abs(base["d_heat_indoor_pct_of_load"] - (C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["base"] - C.P1_D_ETA_PP_BASE / C.PCT_PER_FRAC) * C.PCT_PER_FRAC) < 1e-9


def test_exp4e_breakeven_reference_exact():
    p1m = _e4e_p1()
    p = p1m.Params()
    q = replace(p, red_b=1.25, trafo_mult=80 * p1m.USD_PER_EUR / 15)
    be0, bel0 = p1m.break_even_sst_price(p), q.sst_cost + p1m.npv(q) / q.red_c
    assert abs(C.P1_BREAKEVEN_SST_PRICE_EUR_PER_KW - be0) < 1e-6 and abs(C.P1_BREAKEVEN_SST_PRICE_LFL_EUR_PER_KW - bel0) < 1e-6
    for r in _e4e_rows("exp4e_afe_breakeven.csv"):
        assert abs(r["p1_breakeven_base_ref_eur_per_kw"] - be0) < 1e-6 and abs(r["p1_breakeven_lfl_ref_eur_per_kw"] - bel0) < 1e-6
        assert abs(r["breakeven_shift_vs_p1_base_eur_per_kw"] - (r["sst_capex_breakeven_eur_per_kw_installed"] - be0)) < 1e-6
        assert abs(r["breakeven_shift_vs_p1_lfl_eur_per_kw"] - (r["sst_capex_breakeven_lfl_eur_per_kw_installed"] - bel0)) < 1e-6
    br = _e4e_rows("exp4e_systemic_bridge.csv")
    for r in br:
        if r["item"] in ("memo_cooling_config_ETA_SST_corner", "Urban_Space_Constrained_Upside", "memo_gap_incl_urban_upside"):
            assert r["attribution"] == "upside_or_memo_not_credited" and r["credited_to_like_for_like_gap_flag"] == 0


# ============================================================================ Exp #4F (sim-engineer, appended 2026-12-13)
import csv as _csv4f  # noqa: E402
import smart_controller_c2b as c2b  # noqa: E402

_EX4F_SHORT_S = 60.0


def _e4f_rows(name):
    return ex3.read_csv_rows(name)


def _e4f_short():
    t_s, p_mw = _profile()
    n = int(round(_EX4F_SHORT_S / C.DT_S)) + 1
    return t_s[:n], p_mw[:n]


def _e4f_energy_check(run):
    """Independent bus + system energy balance from the logged arrays (CLAUDE.md rule 5)."""
    dt = run["dt_s"]
    thr = (np.abs(run["p_sst_w"]) + np.abs(run["p_bess_w"]) + np.abs(run["p_sc_w"]) + run["p_load_w"] + run["p_chop_w"]).sum() * dt
    bus = (run["p_sst_w"] + run["p_bess_w"] + run["p_sc_w"] - run["p_load_w"] - run["p_chop_w"]).sum() * dt
    d_cap = run["e_cap_end_j"] - run["e_cap0_j"]
    assert abs(d_cap - bus) / thr < C.TOL_ENERGY_REL
    losses = (run["p_loss_bess_conv_w"] + run["p_loss_bess_cell_w"] + run["p_loss_sc_conv_w"] + run["p_loss_sc_cell_w"]).sum() * dt
    d_b = run["e_bess_end_j"] - run["e_bess_j"][0]
    d_s = run["e_sc_end_j"] - run["e_sc_j"][0]
    sys_rhs = (run["p_sst_w"] - run["p_load_w"] - run["p_chop_w"]).sum() * dt - losses
    assert abs(d_cap + d_b + d_s - sys_rhs) / thr < C.TOL_ENERGY_REL
    assert losses >= 0.0


def test_exp4f_sim_c2b_equals_c2_when_guard_inactive():
    t_s, p_mw = _e4f_short()
    base = replace(smc.HessConfig(), controller="C2", bess_e_mwh=3.0, sc_e_kwh=60.0, sc_p_max_mw=8.0,
                   sst_ramp_mw_per_s=C.SST_RAMP_REGIME2_MW_PER_S)
    ref = smc.simulate(t_s, p_mw, base)
    new = c2b.simulate(t_s, p_mw, replace(base, controller=C.EXP4F_CONTROLLER_C2B))
    assert new["metrics"]["guard_active_count"] == 0 and new["metrics"]["guard_time_s"] == 0.0
    assert ref["metrics"]["sc_soc_min_pct"] > C.C2B_GUARD_SOC_LOW_FRAC * C.PCT_PER_FRAC     # guard really inactive on this profile
    for k, v in ref.items():
        if isinstance(v, np.ndarray):
            assert np.array_equal(v, new[k]), f"C2b != C2 (bit-for-bit) in {k}"
    # dispatcher: C1 / C2 stay on the frozen original, C2B goes to the new module
    assert c2b.dispatch(t_s, p_mw, base)["metrics"]["e_loss_hess_kwh"] == ref["metrics"]["e_loss_hess_kwh"]
    assert "p_guard_w" in c2b.dispatch(t_s, p_mw, replace(base, controller=C.EXP4F_CONTROLLER_C2B))


def test_exp4f_sim_c2b_guard_active_limits():
    """Force the guard on (band moved into the operating range) and check 2C, BESS window, guard cap, balance, direction."""
    t_s, p_mw = _e4f_short()
    cfg = replace(smc.HessConfig(), controller=C.EXP4F_CONTROLLER_C2B, bess_e_mwh=1.0, sc_e_kwh=60.0, sc_p_max_mw=8.0,
                  sst_ramp_mw_per_s=C.SST_RAMP_REGIME2_MW_PER_S)
    cfg.guard_soc_low_frac, cfg.guard_soc_high_frac = 0.75, 0.80          # SC rests at 60 % -> guard acts below the (raised) band
    run = c2b.simulate(t_s, p_mw, cfg)
    m = run["metrics"]
    assert m["guard_active_count"] >= 1 and m["guard_time_s"] > 0.0
    assert m["guard_peak_mw"] <= C.C2B_GUARD_LIMIT_MW * (1 + 1e-12)
    assert np.abs(run["p_bess_w"]).max() <= cfg.bess_max_c_rate * cfg.bess_e_mwh * C.W_PER_MW * (1 + 1e-9)     # 2C hard clip
    assert m["bess_soc_min_pct"] >= cfg.bess_soc_min_frac * C.PCT_PER_FRAC - SOC_SLACK_PCT
    assert m["bess_soc_max_pct"] <= cfg.bess_soc_max_frac * C.PCT_PER_FRAC + SOC_SLACK_PCT
    assert m["sc_soc_min_pct"] >= cfg.sc_soc_min_frac * C.PCT_PER_FRAC - SOC_SLACK_PCT
    assert (run["p_guard_w"] >= 0.0).all()                                # SC below the band -> BESS discharges into the SC
    ref = smc.simulate(t_s, p_mw, replace(cfg, controller="C2"))
    assert run["metrics"]["sc_soc_mean_pct"] > ref["metrics"]["sc_soc_mean_pct"]      # the guard does raise the SC SoC
    _e4f_energy_check(run)
    assert run["energy_balance"]["max_rel_err"] < C.TOL_ENERGY_REL


def test_exp4f_sim_c2b_csv_schema_and_resim():
    rows = _e4f_rows(C.EXP4F_C2B_CSV)
    ref_cols = set(_e4f_rows(C.TAU_SWEEP_REGIME2_CSV)[0].keys())
    assert len(rows) == len(C.TAU_SWEEP_FINE_S) and [r["tau_s"] for r in rows] == list(C.TAU_SWEEP_FINE_S)
    assert ref_cols <= set(rows[0].keys()), ref_cols - set(rows[0].keys())
    for col in ("guard_active_count", "guard_time_s", "guard_energy_kwh", "guard_peak_mw", "guard_active_count_ss", "guard_time_ss_s",
                "guard_soc_low_frac", "guard_soc_high_frac", "c2_ref_status"):
        assert col in rows[0], col
    assert all(r["controller"] == C.EXP4F_CONTROLLER_C2B and r["sst_ramp_mw_per_s"] == C.SST_RAMP_REGIME2_MW_PER_S for r in rows)
    assert all(r["guard_soc_low_frac"] == C.C2B_GUARD_SOC_LOW_FRAC and r["guard_soc_high_frac"] == C.C2B_GUARD_SOC_HIGH_FRAC for r in rows)
    for r in rows:
        assert r["status"] == "FEASIBLE" or r["status"].startswith("INFEASIBLE"), r["status"]
    feas = [r for r in rows if r["status"] == "FEASIBLE"]
    for r in feas:
        assert r["e_chopper_kwh"] == 0 and r["t_outside_window_s"] == 0 and r["e_unserved_kwh"] == 0
        assert C.V_DC_MIN_V <= r["repeat_v_dc_min_worst_v"] and r["repeat_v_dc_max_worst_v"] <= C.V_DC_MAX_V
        assert r["sizing_margin_bess"] >= C.SIZING_MARGIN - C.TOL_MARGIN and r["sizing_margin_sc_power"] >= C.SIZING_MARGIN - C.TOL_MARGIN
        assert r["bess_peak_c_rate"] <= C.BESS_C_RATE_MAX + 1e-9
        assert r["energy_balance_rel_err"] < C.TOL_ENERGY_REL
        assert r["repeat_bess_soc_min_worst_pct"] >= C.BESS_SOC_MIN * C.PCT_PER_FRAC - SOC_SLACK_PCT
        assert r["repeat_sc_soc_min_worst_pct"] >= C.SC_SOC_MIN * C.PCT_PER_FRAC - SOC_SLACK_PCT
    assert feas, "no FEASIBLE C2b row to re-simulate"
    r = max(feas, key=lambda x: x["tau_s"])                                  # independent re-simulation (single period, CSV ratings)
    cfg = replace(smc.HessConfig(), controller=C.EXP4F_CONTROLLER_C2B, lpf_tau_s=r["tau_s"], sst_ramp_mw_per_s=r["sst_ramp_mw_per_s"],
                  bess_e_mwh=r["bess_e_rated_mwh"], sc_e_kwh=r["sc_e_rated_kwh"], sc_p_max_mw=r["sc_p_rated_mw"])
    t_s, p_mw = _profile()
    run = c2b.simulate(t_s, p_mw, cfg)
    _e4f_energy_check(run)
    assert float(run["v_dc_v"].min()) >= C.V_DC_MIN_V and float(run["v_dc_v"].max()) <= C.V_DC_MAX_V
    assert float(run["p_chop_w"].sum()) == 0.0 and float((run["p_load_dem_w"] - run["p_load_w"]).sum()) == 0.0
    assert abs(float(run["v_dc_v"].min()) / r["v_dc_min_v"] - 1.0) < 1e-6
    assert abs(float(run["p_sc_w"].__abs__().max()) / C.W_PER_MW / r["p_sc_peak_mw"] - 1.0) < 1e-6
    assert abs(run["metrics"]["e_loss_hess_kwh"] / r["e_loss_hess_kwh"] - 1.0) < 1e-6
    assert run["metrics"]["guard_active_count"] == r["guard_active_count"]


def test_exp4f_sim_resilience_extended():
    rows = _e4f_rows(C.EXP4F_RESILIENCE_CSV)
    designs = tuple(C.RESILIENCE_DESIGNS) + tuple(C.EXP4F_EXTRA_DESIGNS)
    states = ("intact", "bess_n1_one_rack_lost", "sc_n1_one_string_lost")
    assert len(rows) == len(designs) * len(states) * len(ex4.SCENARIOS)
    assert abs(C.BESS_N1_FACTOR_FRAC - 0.75) < 1e-15 and C.BESS_N_RACKS == 4 and C.BESS_RACKS_LOST_N1 == 1
    for col in ("v_dc_min_v", "v_dc_max_v", "e_chopper_kwh", "e_unserved_kwh", "bess_peak_c_rate", "bess_soc_min_pct", "bess_soc_max_pct",
                "energy_balance_rel_err", "survives", "bess_p_rated_mw"):
        assert col in rows[0], col
    for d in designs:
        e3 = next(x for x in _e4f_rows(d[4]) if x["controller"] == d[1] and x["tau_s"] == d[2])
        for st, bf, sf in (("intact", 1.0, 1.0), ("bess_n1_one_rack_lost", C.BESS_N1_FACTOR_FRAC, 1.0),
                           ("sc_n1_one_string_lost", 1.0, C.SC_N1_FACTOR_FRAC)):
            sel = [x for x in rows if x["design_id"] == d[0] and x["hardware_state"] == st]
            assert [x["scenario"] for x in sel] == list(ex4.SCENARIOS)
            for x in sel:
                assert abs(x["bess_e_rated_mwh"] / (bf * e3["bess_e_rated_mwh"]) - 1.0) < 1e-9          # BESS N-1 = 0.75 x Exp #3 rating
                assert abs(x["sc_e_rated_kwh"] / (sf * e3["sc_e_rated_kwh"]) - 1.0) < 1e-9
                assert abs(x["sc_p_rated_mw"] / (sf * e3["sc_p_rated_mw"]) - 1.0) < 1e-9
                assert abs(x["bess_p_rated_mw"] / (C.BESS_C_RATE_MAX * x["bess_e_rated_mwh"]) - 1.0) < 1e-8   # 2C of the REMAINING racks
                assert x["p_bess_peak_mw"] <= x["bess_p_rated_mw"] * (1 + 1e-9), (x["case_id"], "2C on remaining racks")
                assert x["bess_peak_c_rate"] <= C.BESS_C_RATE_MAX + 1e-9
                assert x["energy_balance_rel_err"] < C.TOL_ENERGY_REL
                assert x["bess_soc_min_pct"] >= C.BESS_SOC_MIN * C.PCT_PER_FRAC - SOC_SLACK_PCT
                assert x["bess_soc_max_pct"] <= C.BESS_SOC_MAX * C.PCT_PER_FRAC + SOC_SLACK_PCT
                assert x["survives"] in (0, 1) and (x["survives"] == 1) == (x["status"] == "FEASIBLE")
    # independent re-simulation of one 4F-A4 row built directly from the audited Exp #3 CSV (BESS N-1 at 0.1 MW/s, b2b drops)
    d = C.RESILIENCE_DESIGNS[1]
    e3 = next(x for x in _e4f_rows(d[4]) if x["controller"] == d[1] and x["tau_s"] == d[2])
    cfg = replace(smc.HessConfig(), controller=d[1], lpf_tau_s=d[2], sst_ramp_mw_per_s=d[3],
                  bess_e_mwh=C.BESS_N1_FACTOR_FRAC * e3["bess_e_rated_mwh"], sc_e_kwh=e3["sc_e_rated_kwh"], sc_p_max_mw=e3["sc_p_rated_mw"])
    t_s, p_mw = p4.b2b_profile("drops")
    run = smc.simulate(t_s, p_mw, cfg)
    _e4f_energy_check(run)
    row = next(x for x in rows if x["case_id"] == f"{d[0]}|bess_n1_one_rack_lost|b2b_drops")
    assert abs(float(run["v_dc_v"].max()) / row["v_dc_max_v"] - 1.0) < 1e-9 and abs(float(run["v_dc_v"].min()) / row["v_dc_min_v"] - 1.0) < 1e-9
    assert abs(float(run["p_chop_w"].sum()) * run["dt_s"] / C.J_PER_KWH - row["e_chopper_kwh"]) <= 1e-9 * max(1.0, row["e_chopper_kwh"])
    assert float(np.abs(run["p_bess_w"]).max()) <= C.BESS_C_RATE_MAX * cfg.bess_e_mwh * C.W_PER_MW * (1 + 1e-9)


def _e4f_audit():
    import run_experiment4f_audit as A
    return A


def test_exp4f_econ_a1_hand_and_flags():
    """A1 CSV: every row flag 0, units in headers, hand recompute of one stacked row (1e-9), base-scenario optima reproduce Exp #4D."""
    import csv
    A = _e4f_audit()
    ctx, rows, d4 = A.run_a1(verbose=False)
    assert all(int(r["credited_to_like_for_like_gap_flag"]) == 0 for r in rows)
    A.hand_check_a1(ctx, rows)
    assert A.check_a1_reproduces_4d(ctx, d4) == 3
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results", C.E4F_DUAL_USE_CSV)
    with open(path, newline="") as fh:
        got = list(csv.DictReader(fh))
    assert len(got) == len(rows) and all(r["credited_to_like_for_like_gap_flag"] == "0" for r in got)
    assert {"net_npv_eur_per_kw_it", "extra_bess_energy_mwh", "efc_per_yr", "lfp_life_years"} <= set(got[0])


def test_exp4f_econ_doe_reproduces_exp3_and_hand():
    """DOE check at 11 000 EUR/kWh equals audited exp3_tco_tau_sweep.csv; independent hand TCO at the DOE price (1e-9)."""
    A = _e4f_audit()
    sweep, _ac, taus_s = A.E3.load_designs()
    rows, _ = A.run_doe(sweep, taus_s)
    assert A.check_doe_reproduces_exp3(rows) == 15
    A.hand_check_doe(sweep)
    assert abs(C.E4F_SC_MODULE_DOE_EUR_PER_KWH - 19200.0 / C.USD_PER_EUR) < 1e-9


def test_exp4f_econ_c2b_tco_hand_and_refs():
    """C2b TCO: hand recompute of one row (1e-9), C1/C2 references equal the audited 0.1 MW/s CSV, CSV written with 45 rows."""
    import csv
    A = _e4f_audit()
    out, summ, _ctx = A.run_c2b()
    raw = next(r for r in A.E4.load_rows(C.EXP4F_C2B_CSV) if float(r["tau_s"]) == 30.0)
    hand = A.hand_tco_row_eur_per_kw_it(raw, A.E3.duty_factor("base"))
    mine = next(o for o in out if o["tau_s"] == 30.0 and o["duty_case"] == "base")["tco_eur_per_kw_it"]
    assert abs(hand - mine) <= 1e-9 * abs(mine)
    assert len(out) == 3 * len(C.TAU_SWEEP_FINE_S) and len(summ) == 3
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results", C.E4F_C2B_TCO_CSV), newline="") as fh:
        assert len(list(csv.DictReader(fh))) == len(out)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  PASS  {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {fn.__name__}: {e}")
    print("\n".join(_info()))
    print(f"\n{len(tests) - failed}/{len(tests)} physics checks passed")
    sys.exit(1 if failed else 0)
