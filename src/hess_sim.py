"""Time-domain simulator: SST + DC-coupled HESS on an 800 V DC bus.

Bus equation (CLAUDE.md rule 2), integrated in energy form so it is exactly
conservative under discretisation:

    d(½ C_dc V_dc²)/dt = P_SST + P_BESS + P_SC - P_load - P_chopper

Scenarios
---------
A : SST only. SST regulates V_dc (feed-forward + P-droop) but is ramp-rate limited.
B : SST + BESS. BESS covers the whole residual (P_load - P_SST) and regulates V_dc.
C : SST + HESS. Residual split by a low-pass filter (time constant tau):
      BESS <- LPF_tau(residual)            (slow, energy)
      SC   <- residual - P_BESS + Kv*(V_ref - V_dc)   (fast, power, regulates V_dc)

Every converter is a first-order lag (exact exponential discretisation).
All internal quantities are SI (W, J, V, s, F); results expose MW / MWh / kWh.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

import config as C

UNLIMITED_FACTOR = C.SIZING_UNLIMITED_FACTOR
UNLIMITED_POWER_W = C.UNLIMITED_POWER_W
TOL_STATUS_KWH = C.TOL_STATUS_KWH


@dataclass
class SimConfig:
    scenario: str = "C"                 # "A", "B" or "C"
    # DC link
    c_dc_f: float = C.C_DC_F            # aggregate DC-link capacitance [F]
    v_ref_v: float = C.V_DC_NOM_V
    v_min_v: float = C.V_DC_MIN_V       # acceptable window 760-840 V
    v_max_v: float = C.V_DC_MAX_V
    v_load_uv_v: float = C.V_UVLO_V     # below: load leaves constant-power mode (unserved)
    # SST
    sst_p_max_mw: float = C.SST_P_MAX_MW
    sst_p_min_mw: float = C.SST_P_MIN_MW
    sst_ramp_mw_per_s: float = C.SST_RAMP_MW_PER_S
    sst_tau_s: float = C.SST_TAU_S
    sst_kv_kw_per_v: float = C.SST_KV_KW_PER_V
    # LFP BESS
    bess_e_mwh: float = C.BESS_E_SEED_MWH
    bess_max_c_rate: float = C.BESS_C_RATE_MAX
    bess_tau_s: float = C.BESS_TAU_S
    bess_eta_frac: float = C.EXP1_BESS_ETA   # one-way efficiency
    bess_soc0_frac: float = C.BESS_SOC_REST
    bess_soc_min_frac: float = C.BESS_SOC_MIN
    bess_soc_max_frac: float = C.BESS_SOC_MAX
    bess_kv_kw_per_v: float = C.BESS_KV_KW_PER_V
    bess_rec_time_s: float = C.BESS_REC_TIME_S
    bess_unlimited: bool = False        # sizing mode: no 2C clip, no SoC limits
    # Supercapacitors
    sc_e_kwh: float = C.SC_E_SEED_KWH
    sc_p_max_mw: float = C.SC_P_SEED_MW
    sc_tau_s: float = C.SC_TAU_S
    sc_eta_frac: float = C.EXP1_SC_ETA
    sc_soc0_frac: float = C.SC_SOC_REST      # resting SoC: symmetric headroom / footroom
    sc_soc_min_frac: float = C.SC_SOC_MIN
    sc_soc_max_frac: float = C.SC_SOC_MAX
    sc_kv_kw_per_v: float = C.SC_KV_KW_PER_V
    sc_rec_time_s: float = C.SC_REC_TIME_S
    sc_unlimited: bool = False
    # Frequency split
    lpf_tau_s: float = C.LPF_TAU_S
    # Sizing
    sizing_margin_ratio: float = C.SIZING_MARGIN
    # Braking chopper (safety valve)
    chopper_v_clamp_v: float = C.V_CHOPPER_CLAMP_V
    chopper_p_max_mw: float = C.CHOPPER_P_MAX_MW


def _soc_limit(p_w, e_j, e_rated_j, soc_min_frac, soc_max_frac, eta_frac, dt_s):
    """Limit terminal power so that the storage stays inside its SoC window this step."""
    if p_w > 0:   # discharging: internal draw p/eta
        avail_j = max(0.0, e_j - soc_min_frac * e_rated_j)
        return min(p_w, avail_j * eta_frac / dt_s)
    if p_w < 0:   # charging: internal gain |p|*eta
        room_j = max(0.0, soc_max_frac * e_rated_j - e_j)
        return max(p_w, -room_j / (eta_frac * dt_s))
    return 0.0


def simulate(t_s: np.ndarray, p_load_mw: np.ndarray, cfg: SimConfig) -> dict:
    sc_on = cfg.scenario == "C"
    bess_on = cfg.scenario in ("B", "C")
    n = len(t_s)
    dt_s = float(t_s[1] - t_s[0])
    assert dt_s <= C.DT_MAX_S, "CLAUDE.md: dt must be <= 0.1 s"

    c_dc_f = cfg.c_dc_f
    v_ref_v = cfg.v_ref_v
    e_cap_j = 0.5 * c_dc_f * v_ref_v ** 2
    e_cap0_j = e_cap_j
    e_clamp_j = 0.5 * c_dc_f * cfg.chopper_v_clamp_v ** 2

    a_sst_frac = 1 - math.exp(-dt_s / cfg.sst_tau_s)
    a_bess_frac = 1 - math.exp(-dt_s / cfg.bess_tau_s)
    a_sc_frac = 1 - math.exp(-dt_s / cfg.sc_tau_s)
    a_lpf_frac = 1 - math.exp(-dt_s / cfg.lpf_tau_s)

    ramp_w = cfg.sst_ramp_mw_per_s * C.W_PER_MW * dt_s
    sst_max_w, sst_min_w = cfg.sst_p_max_mw * C.W_PER_MW, cfg.sst_p_min_mw * C.W_PER_MW
    kv_sst_w_per_v = cfg.sst_kv_kw_per_v * C.W_PER_KW
    kv_b_w_per_v = cfg.bess_kv_kw_per_v * C.W_PER_KW
    kv_sc_w_per_v = cfg.sc_kv_kw_per_v * C.W_PER_KW

    e_bess_rated_j = cfg.bess_e_mwh * C.J_PER_MWH if bess_on else 0.0
    if cfg.bess_unlimited:
        e_bess_soc_ref_j = UNLIMITED_FACTOR * C.J_PER_MWH   # effectively infinite reservoir
        p_bess_max_w = UNLIMITED_POWER_W
    else:
        e_bess_soc_ref_j = e_bess_rated_j
        p_bess_max_w = cfg.bess_max_c_rate * cfg.bess_e_mwh * C.W_PER_MW
    e_bess_j = cfg.bess_soc0_frac * e_bess_soc_ref_j
    e_bess_target_j = e_bess_j

    e_sc_rated_j = cfg.sc_e_kwh * C.J_PER_KWH if sc_on else 0.0
    e_sc_soc_ref_j = UNLIMITED_FACTOR * C.J_PER_KWH if cfg.sc_unlimited else e_sc_rated_j
    e_sc_j = cfg.sc_soc0_frac * e_sc_soc_ref_j
    e_sc_target_j = e_sc_j
    p_sc_max_w = UNLIMITED_POWER_W if cfg.sc_unlimited else cfg.sc_p_max_mw * C.W_PER_MW

    p_load_dem_in_w = np.asarray(p_load_mw, dtype=float) * C.W_PER_MW
    p_sst_cmd_w = p_sst_w = float(p_load_dem_in_w[0])
    p_bess_w = p_sc_w = 0.0
    p_lpf_w = 0.0

    out = {k: np.empty(n) for k in (
        "v_dc_v", "p_sst_w", "p_bess_w", "p_sc_w", "p_load_dem_w", "p_load_w", "p_chop_w",
        "e_bess_j", "e_sc_j", "p_loss_bess_w", "p_loss_sc_w")}
    v_dc_v = v_ref_v
    for k in range(n):
        p_dem_w = float(p_load_dem_in_w[k])
        # Load: constant power above UV threshold, constant impedance below.
        p_load_w = p_dem_w if v_dc_v >= cfg.v_load_uv_v else p_dem_w * (v_dc_v / cfg.v_load_uv_v) ** 2
        err_v = v_ref_v - v_dc_v

        # ---- SST reference (ramp-rate limited) ----
        if cfg.scenario == "A":
            p_sst_ref_w = p_dem_w + kv_sst_w_per_v * err_v
        else:
            p_sst_ref_w = p_dem_w + (e_bess_target_j - e_bess_j) / cfg.bess_rec_time_s  # slow BESS SoC recovery
        p_sst_ref_w = min(sst_max_w, max(sst_min_w, p_sst_ref_w))
        p_sst_cmd_w += min(ramp_w, max(-ramp_w, p_sst_ref_w - p_sst_cmd_w))
        p_sst_w += a_sst_frac * (p_sst_cmd_w - p_sst_w)

        p_res_w = p_dem_w - p_sst_w  # power the storage must provide

        # ---- BESS ----
        if bess_on:
            if cfg.scenario == "B":
                p_bess_ref_w = p_res_w + kv_b_w_per_v * err_v
            else:
                p_lpf_w += a_lpf_frac * (p_res_w - p_lpf_w)
                p_bess_ref_w = p_lpf_w + (e_sc_target_j - e_sc_j) / cfg.sc_rec_time_s  # recharges SC slowly
            p_bess_ref_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_ref_w))
            p_bess_w += a_bess_frac * (p_bess_ref_w - p_bess_w)
            p_bess_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_w))
            if not cfg.bess_unlimited:
                p_bess_w = _soc_limit(p_bess_w, e_bess_j, e_bess_soc_ref_j, cfg.bess_soc_min_frac,
                                      cfg.bess_soc_max_frac, cfg.bess_eta_frac, dt_s)
        # ---- Supercapacitors ----
        if sc_on:
            p_sc_ref_w = p_res_w - p_bess_w + kv_sc_w_per_v * err_v
            p_sc_ref_w = min(p_sc_max_w, max(-p_sc_max_w, p_sc_ref_w))
            p_sc_w += a_sc_frac * (p_sc_ref_w - p_sc_w)
            if not cfg.sc_unlimited:
                p_sc_w = _soc_limit(p_sc_w, e_sc_j, e_sc_soc_ref_j, cfg.sc_soc_min_frac,
                                    cfg.sc_soc_max_frac, cfg.sc_eta_frac, dt_s)

        # ---- Internal storage power & losses ----
        p_bess_int_w = p_bess_w / cfg.bess_eta_frac if p_bess_w >= 0 else p_bess_w * cfg.bess_eta_frac
        p_sc_int_w = p_sc_w / cfg.sc_eta_frac if p_sc_w >= 0 else p_sc_w * cfg.sc_eta_frac

        # ---- DC link (energy form) + chopper clamp ----
        e_pre_j = e_cap_j + (p_sst_w + p_bess_w + p_sc_w - p_load_w) * dt_s
        p_chop_w = 0.0
        if e_pre_j > e_clamp_j:
            p_chop_w = min(cfg.chopper_p_max_mw * C.W_PER_MW, (e_pre_j - e_clamp_j) / dt_s)

        out["v_dc_v"][k] = v_dc_v
        out["p_sst_w"][k] = p_sst_w
        out["p_bess_w"][k] = p_bess_w
        out["p_sc_w"][k] = p_sc_w
        out["p_load_dem_w"][k] = p_dem_w
        out["p_load_w"][k] = p_load_w
        out["p_chop_w"][k] = p_chop_w
        out["e_bess_j"][k] = e_bess_j
        out["e_sc_j"][k] = e_sc_j
        out["p_loss_bess_w"][k] = p_bess_int_w - p_bess_w
        out["p_loss_sc_w"][k] = p_sc_int_w - p_sc_w

        e_cap_j = e_pre_j - p_chop_w * dt_s
        e_bess_j -= p_bess_int_w * dt_s
        e_sc_j -= p_sc_int_w * dt_s
        if e_cap_j <= 0:
            raise RuntimeError(f"DC link fully discharged at t={t_s[k]:.3f} s")
        v_dc_v = math.sqrt(2 * e_cap_j / c_dc_f)

    res = {"t_s": np.asarray(t_s), "dt_s": dt_s, "cfg": cfg,
           "e_cap0_j": e_cap0_j, "e_cap_end_j": e_cap_j,
           "e_bess_end_j": e_bess_j, "e_sc_end_j": e_sc_j,
           "e_bess_rated_j": e_bess_rated_j, "e_sc_rated_j": e_sc_rated_j}
    res.update(out)
    res["metrics"] = metrics(res)
    res["energy_balance"] = energy_balance(res)
    return res


# --------------------------------------------------------------------------
def energy_balance(r: dict) -> dict:
    """CLAUDE.md rule 5: bus and storage energy balance (relative errors, in-loop check).
    The independent re-computation lives in verify_physics.py."""
    dt_s = r["dt_s"]
    d_ecap_j = r["e_cap_end_j"] - r["e_cap0_j"]
    net_j = (r["p_sst_w"] + r["p_bess_w"] + r["p_sc_w"] - r["p_load_w"] - r["p_chop_w"]).sum() * dt_s
    throughput_j = (np.abs(r["p_sst_w"]) + np.abs(r["p_bess_w"]) + np.abs(r["p_sc_w"])
                    + r["p_load_w"] + r["p_chop_w"]).sum() * dt_s
    bus_rel_err = abs(d_ecap_j - net_j) / throughput_j

    d_eb_j = r["e_bess_end_j"] - r["e_bess_j"][0]
    d_es_j = r["e_sc_end_j"] - r["e_sc_j"][0]
    losses_j = (r["p_loss_bess_w"].sum() + r["p_loss_sc_w"].sum()) * dt_s
    sys_rhs_j = (r["p_sst_w"] - r["p_load_w"] - r["p_chop_w"]).sum() * dt_s - losses_j
    sys_rel_err = abs(d_ecap_j + d_eb_j + d_es_j - sys_rhs_j) / throughput_j
    return {"bus_rel_err": bus_rel_err, "system_rel_err": sys_rel_err,
            "max_rel_err": max(bus_rel_err, sys_rel_err)}


def metrics(r: dict) -> dict:
    cfg, dt_s = r["cfg"], r["dt_s"]
    v_dc_v = r["v_dc_v"]
    m = {
        "v_dc_min_v": float(v_dc_v.min()), "v_dc_max_v": float(v_dc_v.max()),
        "t_outside_window_s": float(((v_dc_v < cfg.v_min_v) | (v_dc_v > cfg.v_max_v)).sum() * dt_s),
        "t_below_uvlo_s": float((v_dc_v < cfg.v_load_uv_v).sum() * dt_s),
        "e_chopper_kwh": float(r["p_chop_w"].sum() * dt_s / C.J_PER_KWH),
        "e_unserved_kwh": float((r["p_load_dem_w"] - r["p_load_w"]).sum() * dt_s / C.J_PER_KWH),
        "e_sst_kwh": float(r["p_sst_w"].sum() * dt_s / C.J_PER_KWH),
        "e_load_served_kwh": float(r["p_load_w"].sum() * dt_s / C.J_PER_KWH),
        "p_bess_peak_mw": float(np.abs(r["p_bess_w"]).max() / C.W_PER_MW),
        "p_sc_peak_mw": float(np.abs(r["p_sc_w"]).max() / C.W_PER_MW),
        "p_sst_max_mw": float(r["p_sst_w"].max() / C.W_PER_MW),
        "e_loss_kwh": float((r["p_loss_bess_w"].sum() + r["p_loss_sc_w"].sum()) * dt_s / C.J_PER_KWH),
        "e_bess_throughput_mwh": float(np.abs(r["p_bess_w"]).sum() * dt_s / C.J_PER_MWH),
    }
    # internal-energy series INCLUDING the final state (series are logged at step start)
    e_bess_all_j = np.append(r["e_bess_j"], r["e_bess_end_j"])
    e_sc_all_j = np.append(r["e_sc_j"], r["e_sc_end_j"])
    m["e_bess_dev_kwh"] = float(np.abs(e_bess_all_j - e_bess_all_j[0]).max() / C.J_PER_KWH)
    m["e_sc_dev_kwh"] = float(np.abs(e_sc_all_j - e_sc_all_j[0]).max() / C.J_PER_KWH)
    m["e_bess_stored_initial_kwh"] = float(e_bess_all_j[0] / C.J_PER_KWH)
    m["e_bess_stored_final_kwh"] = float(e_bess_all_j[-1] / C.J_PER_KWH)
    m["e_sc_stored_initial_kwh"] = float(e_sc_all_j[0] / C.J_PER_KWH)
    m["e_sc_stored_final_kwh"] = float(e_sc_all_j[-1] / C.J_PER_KWH)
    m["delta_e_bess_stored_kwh"] = m["e_bess_stored_final_kwh"] - m["e_bess_stored_initial_kwh"]
    m["delta_e_sc_stored_kwh"] = m["e_sc_stored_final_kwh"] - m["e_sc_stored_initial_kwh"]
    m["delta_e_stored_kwh"] = m["delta_e_bess_stored_kwh"] + m["delta_e_sc_stored_kwh"]
    if r["e_bess_rated_j"] > 0 and not cfg.bess_unlimited:
        m["bess_peak_c_rate"] = m["p_bess_peak_mw"] / cfg.bess_e_mwh
        soc_bess_pct = e_bess_all_j / r["e_bess_rated_j"] * C.PCT
        m["bess_soc_min_pct"], m["bess_soc_max_pct"] = float(soc_bess_pct.min()), float(soc_bess_pct.max())
        m["bess_soc_final_pct"] = float(soc_bess_pct[-1])
    if r["e_sc_rated_j"] > 0 and not cfg.sc_unlimited:
        soc_sc_pct = e_sc_all_j / r["e_sc_rated_j"] * C.PCT
        m["sc_soc_min_pct"], m["sc_soc_max_pct"] = float(soc_sc_pct.min()), float(soc_sc_pct.max())
        m["sc_soc_final_pct"] = float(soc_sc_pct[-1])
    return m


def feasibility(m: dict) -> tuple[str, str]:
    """(status, reasons) computed from the run metrics, never hard-coded.

    INFEASIBLE if V_dc_min < V_UVLO, unserved energy > 0, any time outside 760-840 V,
    or the braking chopper was used in normal operation."""
    reasons = []
    if m["v_dc_min_v"] < C.V_UVLO_V or m["e_unserved_kwh"] > TOL_STATUS_KWH:
        reasons.append(f"UVP Trip < {C.V_UVLO_V:.0f} V")
    if m["t_outside_window_s"] > 0:
        reasons.append(f"V_dc outside {C.V_DC_MIN_V:.0f}-{C.V_DC_MAX_V:.0f} V")
    if m["e_chopper_kwh"] > TOL_STATUS_KWH:
        reasons.append("chopper used in normal operation")
    if not reasons:
        return "FEASIBLE", ""
    return f"INFEASIBLE ({reasons[0]})", "; ".join(reasons)


# --------------------------------------------------------------------------
def margins(run: dict) -> dict:
    """Sizing margins achieved by the verification run (rating / need, need from this run)."""
    cfg, m = run["cfg"], run["metrics"]
    half_window_bess_frac = min(cfg.bess_soc0_frac - cfg.bess_soc_min_frac, cfg.bess_soc_max_frac - cfg.bess_soc0_frac)
    out = {}
    if run["e_bess_rated_j"] > 0:
        need_mwh = max(m["p_bess_peak_mw"] / cfg.bess_max_c_rate,
                       m["e_bess_dev_kwh"] / C.KWH_PER_MWH / half_window_bess_frac)
        out["bess"] = cfg.bess_e_mwh / need_mwh
    if run["e_sc_rated_j"] > 0:
        window_sc_frac = min(cfg.sc_soc0_frac - cfg.sc_soc_min_frac, cfg.sc_soc_max_frac - cfg.sc_soc0_frac)
        out["sc_energy"] = cfg.sc_e_kwh / (m["e_sc_dev_kwh"] / window_sc_frac)
        out["sc_power"] = cfg.sc_p_max_mw / m["p_sc_peak_mw"]
    return out


def size_storage(t_s, p_load_mw, base: SimConfig, max_iter: int = 30) -> dict:
    """Minimum BESS (and SC) rating for a scenario, margin verified on the verification run.

    1. sizing run with unconstrained storage -> peak power & energy excursion
    2. BESS_MWh = margin * max(P_peak / C_max, dE / half SoC window)
       SC_kWh   = margin * dE_sc / (SoC0 - SoC_min)     (symmetric +-40 % around 60 %)
       SC power = margin * P_sc_peak
    3. verification run with the sized ratings and all limits active; if the verification run
       needs more than the probe predicted (margin < SIZING_MARGIN), ratings are re-sized from the
       verification-run peaks/excursions until margin >= SIZING_MARGIN holds on that very run.
    """
    margin_ratio = base.sizing_margin_ratio
    probe = simulate(t_s, p_load_mw, replace(base, bess_unlimited=True, sc_unlimited=True))
    pm = probe["metrics"]
    half_window_bess_frac = min(base.bess_soc0_frac - base.bess_soc_min_frac, base.bess_soc_max_frac - base.bess_soc0_frac)
    e_power_limited_mwh = pm["p_bess_peak_mw"] / base.bess_max_c_rate
    e_energy_limited_mwh = pm["e_bess_dev_kwh"] / C.KWH_PER_MWH / half_window_bess_frac
    bess_mwh = margin_ratio * max(e_power_limited_mwh, e_energy_limited_mwh)
    sized = replace(base, bess_e_mwh=bess_mwh)
    if base.scenario == "C":
        sc_window_frac = min(base.sc_soc0_frac - base.sc_soc_min_frac, base.sc_soc_max_frac - base.sc_soc0_frac)
        sized = replace(sized, sc_e_kwh=margin_ratio * pm["e_sc_dev_kwh"] / sc_window_frac,
                        sc_p_max_mw=margin_ratio * pm["p_sc_peak_mw"])
    slack_ratio = C.SIZING_SLACK
    n_iter = 0
    for n_iter in range(1, max_iter + 1):
        run = simulate(t_s, p_load_mw, sized)
        margins_ratio = margins(run)
        if all(mg_ratio >= margin_ratio for mg_ratio in margins_ratio.values()):
            break
        m = run["metrics"]
        sized = replace(sized, bess_e_mwh=max(sized.bess_e_mwh, margin_ratio * slack_ratio * sized.bess_e_mwh / margins_ratio["bess"]))
        if base.scenario == "C":
            sized = replace(sized,
                            sc_e_kwh=max(sized.sc_e_kwh, margin_ratio * slack_ratio * sized.sc_e_kwh / margins_ratio["sc_energy"]),
                            sc_p_max_mw=max(sized.sc_p_max_mw, margin_ratio * slack_ratio * m["p_sc_peak_mw"]))
    return {"probe": probe, "run": run, "bess_mwh": sized.bess_e_mwh,
            "sc_kwh": sized.sc_e_kwh if base.scenario == "C" else 0.0,
            "sc_p_rating_mw": sized.sc_p_max_mw if base.scenario == "C" else 0.0,
            "margins": margins_ratio, "sizing_iterations": n_iter,
            "bess_mwh_power_limited": margin_ratio * e_power_limited_mwh,
            "bess_mwh_energy_limited": margin_ratio * e_energy_limited_mwh,
            "p_bess_peak_unconstrained_mw": pm["p_bess_peak_mw"]}


# --------------------------------------------------------------------------
def run_comparison(t_s, p_load_mw, base: SimConfig | None = None) -> dict:
    """Scenario A (SST only), B (SST+BESS, sized), C (SST+HESS, sized)."""
    base = base or SimConfig()
    a = simulate(t_s, p_load_mw, replace(base, scenario="A"))
    b = size_storage(t_s, p_load_mw, replace(base, scenario="B"))
    c = size_storage(t_s, p_load_mw, replace(base, scenario="C"))
    return {"A": a, "B": b, "C": c}
