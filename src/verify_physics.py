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
               "run_experiment2.py", "results_io.py"):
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
    return lines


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
