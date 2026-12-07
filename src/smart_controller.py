"""Experiment #2 — HESS energy-management controllers C1 (LPF) vs C2 (Smart).

Both controllers run on *the same plant*: identical AI load profile, DC link,
ramp-limited SST (0.5 MW/s), converter lags, two-stage loss model and sizing
procedure. Only the energy-management logic differs.

Bus equation (CLAUDE.md rule 2), energy form:
    d(½ C_dc V_dc²)/dt = P_SST + P_BESS + P_SC - P_load - P_chopper

C1 — existing scenario C of `hess_sim.py` (simple LPF split, τ = 5 s)
    P_SST_ref = P_load + (E_BESS,target - E_BESS) / T_rec,BESS
    P_BESS_ref = LPF_τ(ΔP) + (E_SC,target - E_SC) / T_rec,SC     (BESS refills the SC)
    P_SC_ref  = ΔP - P_BESS + Kv·(V_ref - V_dc)

C2 — Smart controller (rule-based + SST-driven SC SoC restoration)
    R3  P_SST_ref = P_load + P_rest,SC + P_rest,BESS,
        P_rest,SC = clip(k_soc·(SoC_target - SoC_SC), ±0.35 MW)   (SST refills the SC
        directly from the grid; the whole reference is ramp-limited to 0.5 MW/s)
    R2  BESS deadband: the dynamic deficit seen by the BESS
        ΔP_dyn = P_load + P_rest - P_SST  (SST tracking error) is zeroed when
        |ΔP_dyn| < 0.25 MW -> noise goes to the SC only
    R1  No-opposition clamp: P_BESS_ref is confined between 0 and ΔP = P_load - P_SST
        (same sign as ΔP and never larger than ΔP), so the BESS never pushes
        against ΔP and never charges/discharges the SC. The clamp acts on the
        *reference*; the BESS power follows it through its physical converter lag.
        The LPF state is back-calculated on the clamp (anti-windup).
    SC  P_SC_ref = ΔP - P_BESS + Kv·(V_ref - V_dc)  (unchanged: SC regulates V_dc)

Loss model (both controllers, both directions)
    bus <-> [DC/DC converter η_conv] <-> cell terminal <-> [cells η_cell] <-> internal energy
    BESS: η_conv = 97.5 %, η_cell = 98 %     SC: η_conv = 98 %, η_cell = 99 %
    Discharge  (P>0): P_int = P / (η_conv·η_cell)
    Charge     (P<0): P_int = P · η_conv·η_cell
    Converter and cell losses are logged separately; all losses are >= 0.

Internal units SI (W, J, V, s, F); MW / MWh / kWh only at the I/O boundary.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

import config as C

CONTROLLERS = ("C1", "C2")
REVERSAL_THRESHOLD_W = 10.0 * C.W_PER_KW   # BESS reversals counted outside +-10 kW


@dataclass
class HessConfig:
    controller: str = "C1"              # "C1" (LPF) or "C2" (Smart)
    # DC link
    c_dc_f: float = C.C_DC_F
    v_ref_v: float = C.V_DC_NOM_V
    v_min_v: float = C.V_DC_MIN_V
    v_max_v: float = C.V_DC_MAX_V
    v_load_uv_v: float = C.V_UVLO_V
    # SST
    sst_p_max_mw: float = C.SST_P_MAX_MW
    sst_p_min_mw: float = C.SST_P_MIN_MW
    sst_ramp_mw_per_s: float = C.SST_RAMP_MW_PER_S
    sst_tau_s: float = C.SST_TAU_S
    # LFP BESS
    bess_e_mwh: float = C.BESS_E_SEED_MWH
    bess_max_c_rate: float = C.BESS_C_RATE_MAX
    bess_tau_s: float = C.BESS_TAU_S
    bess_eta_conv_frac: float = C.BESS_ETA_CONV      # bidirectional DC/DC converter
    bess_eta_cell_frac: float = C.BESS_ETA_CELL      # LFP cells, one-way
    bess_soc0_frac: float = C.BESS_SOC_REST
    bess_soc_min_frac: float = C.BESS_SOC_MIN
    bess_soc_max_frac: float = C.BESS_SOC_MAX
    bess_rec_time_s: float = C.BESS_REC_TIME_S  # BESS SoC recovery via SST (both controllers)
    # Supercapacitors
    sc_e_kwh: float = C.SC_E_SEED_KWH
    sc_p_max_mw: float = C.SC_P_SEED_MW
    sc_tau_s: float = C.SC_TAU_S
    sc_eta_conv_frac: float = C.SC_ETA_CONV
    sc_eta_cell_frac: float = C.SC_ETA_CELL
    sc_soc0_frac: float = C.SC_SOC_REST
    sc_soc_min_frac: float = C.SC_SOC_MIN
    sc_soc_max_frac: float = C.SC_SOC_MAX
    sc_kv_kw_per_v: float = C.SC_KV_KW_PER_V
    # C1
    lpf_tau_s: float = C.LPF_TAU_S
    sc_rec_time_s: float = C.SC_REC_TIME_S      # C1: SC SoC recovery via BESS
    # C2
    bess_deadband_mw: float = C.C2_BESS_DEADBAND_MW
    sst_soc_gain_mw_per_frac: float = C.C2_SST_SOC_GAIN_MW_PER_PU
    sst_soc_limit_mw: float = C.C2_SST_SOC_LIMIT_MW
    # Sizing
    sizing_margin_ratio: float = C.SIZING_MARGIN
    # Braking chopper (safety valve)
    chopper_v_clamp_v: float = C.V_CHOPPER_CLAMP_V
    chopper_p_max_mw: float = C.CHOPPER_P_MAX_MW
    # Sizing mode: no 2C clip, no SoC windows, no SC power limit
    # (SoC is still referred to the given ratings, which C2 needs for R3)
    sizing: bool = False


def _soc_limit(p_w, e_j, e_rated_j, soc_min_frac, soc_max_frac, eta_frac, dt_s):
    """Terminal-power limit keeping the storage inside its SoC window this step."""
    if p_w > 0:
        return min(p_w, max(0.0, e_j - soc_min_frac * e_rated_j) * eta_frac / dt_s)
    if p_w < 0:
        return max(p_w, -max(0.0, soc_max_frac * e_rated_j - e_j) / (eta_frac * dt_s))
    return 0.0


def two_stage(p_w, eta_conv_frac, eta_cell_frac):
    """Bus-side power -> (internal power, converter loss, cell loss) [W]."""
    if p_w >= 0:
        p_term_w = p_w / eta_conv_frac
        p_int_w = p_term_w / eta_cell_frac
    else:
        p_term_w = p_w * eta_conv_frac
        p_int_w = p_term_w * eta_cell_frac
    return p_int_w, p_term_w - p_w, p_int_w - p_term_w


def simulate(t_s: np.ndarray, p_load_mw: np.ndarray, cfg: HessConfig) -> dict:
    assert cfg.controller in CONTROLLERS
    smart = cfg.controller == "C2"
    n = len(t_s)
    dt_s = float(t_s[1] - t_s[0])
    assert dt_s <= C.DT_MAX_S, "CLAUDE.md: dt must be <= 0.1 s"

    c_dc_f, v_ref_v = cfg.c_dc_f, cfg.v_ref_v
    e_cap_j = 0.5 * c_dc_f * v_ref_v ** 2
    e_cap0_j = e_cap_j
    e_clamp_j = 0.5 * c_dc_f * cfg.chopper_v_clamp_v ** 2

    a_sst_frac = 1 - math.exp(-dt_s / cfg.sst_tau_s)
    a_bess_frac = 1 - math.exp(-dt_s / cfg.bess_tau_s)
    a_sc_frac = 1 - math.exp(-dt_s / cfg.sc_tau_s)
    a_lpf_frac = 1 - math.exp(-dt_s / cfg.lpf_tau_s)

    ramp_w = cfg.sst_ramp_mw_per_s * C.W_PER_MW * dt_s
    sst_max_w, sst_min_w = cfg.sst_p_max_mw * C.W_PER_MW, cfg.sst_p_min_mw * C.W_PER_MW
    kv_sc_w_per_v = cfg.sc_kv_kw_per_v * C.W_PER_KW
    db_w = cfg.bess_deadband_mw * C.W_PER_MW
    k_soc_w = cfg.sst_soc_gain_mw_per_frac * C.W_PER_MW
    rest_lim_w = cfg.sst_soc_limit_mw * C.W_PER_MW

    eta_bess_frac = cfg.bess_eta_conv_frac * cfg.bess_eta_cell_frac
    eta_sc_frac = cfg.sc_eta_conv_frac * cfg.sc_eta_cell_frac

    e_bess_rated_j = cfg.bess_e_mwh * C.J_PER_MWH
    e_sc_rated_j = cfg.sc_e_kwh * C.J_PER_KWH
    p_bess_max_w = C.UNLIMITED_POWER_W if cfg.sizing else cfg.bess_max_c_rate * cfg.bess_e_mwh * C.W_PER_MW
    p_sc_max_w = C.UNLIMITED_POWER_W if cfg.sizing else cfg.sc_p_max_mw * C.W_PER_MW
    e_bess_j = e_bess_target_j = cfg.bess_soc0_frac * e_bess_rated_j
    e_sc_j = e_sc_target_j = cfg.sc_soc0_frac * e_sc_rated_j

    p_load_dem_in_w = np.asarray(p_load_mw, dtype=float) * C.W_PER_MW
    p_sst_cmd_w = p_sst_w = float(p_load_dem_in_w[0])
    p_bess_w = p_sc_w = p_lpf_w = 0.0
    v_dc_v = v_ref_v

    keys = ("v_dc_v", "p_sst_w", "p_sst_ref_w", "p_rest_sc_w", "p_bess_w", "p_bess_ref_w", "p_sc_w",
            "p_load_dem_w", "p_load_w", "p_chop_w", "e_bess_j", "e_sc_j",
            "p_loss_bess_conv_w", "p_loss_bess_cell_w", "p_loss_sc_conv_w", "p_loss_sc_cell_w")
    O = {k: np.empty(n) for k in keys}

    for k in range(n):
        p_dem_w = float(p_load_dem_in_w[k])
        p_load_w = p_dem_w if v_dc_v >= cfg.v_load_uv_v else p_dem_w * (v_dc_v / cfg.v_load_uv_v) ** 2
        err_v = v_ref_v - v_dc_v

        # ---------------- SST reference (ramp-rate limited) ----------------
        p_rest_b_w = (e_bess_target_j - e_bess_j) / cfg.bess_rec_time_s
        p_rest_sc_w = 0.0
        if smart:  # R3: SST-driven SC SoC restoration
            p_rest_sc_w = k_soc_w * (cfg.sc_soc0_frac - e_sc_j / e_sc_rated_j)
            p_rest_sc_w = min(rest_lim_w, max(-rest_lim_w, p_rest_sc_w))
        p_sst_ref_w = min(sst_max_w, max(sst_min_w, p_dem_w + p_rest_b_w + p_rest_sc_w))
        p_sst_cmd_w += min(ramp_w, max(-ramp_w, p_sst_ref_w - p_sst_cmd_w))
        p_sst_w += a_sst_frac * (p_sst_cmd_w - p_sst_w)

        dp_w = p_dem_w - p_sst_w  # deficit the storage must cover

        # ---------------- BESS ----------------
        if smart:
            dp_dyn_w = p_dem_w + p_rest_b_w + p_rest_sc_w - p_sst_w   # SST tracking error
            x_w = dp_dyn_w if abs(dp_dyn_w) >= db_w else 0.0           # R2: deadband
            p_lpf_w += a_lpf_frac * (x_w - p_lpf_w)
            p_bess_ref_w = p_lpf_w - p_rest_b_w
            lo_w, hi_w = (0.0, dp_w) if dp_w >= 0 else (dp_w, 0.0)     # R1: no-opposition clamp
            if p_bess_ref_w > hi_w or p_bess_ref_w < lo_w:
                p_bess_ref_w = min(hi_w, max(lo_w, p_bess_ref_w))
                p_lpf_w = p_bess_ref_w + p_rest_b_w                    # anti-windup
        else:
            p_lpf_w += a_lpf_frac * (dp_w - p_lpf_w)
            p_bess_ref_w = p_lpf_w + (e_sc_target_j - e_sc_j) / cfg.sc_rec_time_s
        p_bess_ref_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_ref_w))
        p_bess_w += a_bess_frac * (p_bess_ref_w - p_bess_w)                    # converter lag
        p_bess_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_w))
        if not cfg.sizing:
            p_bess_w = _soc_limit(p_bess_w, e_bess_j, e_bess_rated_j, cfg.bess_soc_min_frac,
                                  cfg.bess_soc_max_frac, eta_bess_frac, dt_s)

        # ---------------- Supercapacitors ----------------
        p_sc_ref_w = min(p_sc_max_w, max(-p_sc_max_w, dp_w - p_bess_w + kv_sc_w_per_v * err_v))
        p_sc_w += a_sc_frac * (p_sc_ref_w - p_sc_w)
        if not cfg.sizing:
            p_sc_w = _soc_limit(p_sc_w, e_sc_j, e_sc_rated_j, cfg.sc_soc_min_frac, cfg.sc_soc_max_frac,
                                eta_sc_frac, dt_s)

        p_bess_int_w, lb_conv_w, lb_cell_w = two_stage(p_bess_w, cfg.bess_eta_conv_frac, cfg.bess_eta_cell_frac)
        p_sc_int_w, ls_conv_w, ls_cell_w = two_stage(p_sc_w, cfg.sc_eta_conv_frac, cfg.sc_eta_cell_frac)

        # ---------------- DC link + chopper ----------------
        e_pre_j = e_cap_j + (p_sst_w + p_bess_w + p_sc_w - p_load_w) * dt_s
        p_chop_w = (min(cfg.chopper_p_max_mw * C.W_PER_MW, (e_pre_j - e_clamp_j) / dt_s)
                    if e_pre_j > e_clamp_j else 0.0)

        O["v_dc_v"][k] = v_dc_v
        O["p_sst_w"][k] = p_sst_w
        O["p_sst_ref_w"][k] = p_sst_ref_w
        O["p_rest_sc_w"][k] = p_rest_sc_w
        O["p_bess_w"][k] = p_bess_w
        O["p_bess_ref_w"][k] = p_bess_ref_w
        O["p_sc_w"][k] = p_sc_w
        O["p_load_dem_w"][k] = p_dem_w
        O["p_load_w"][k] = p_load_w
        O["p_chop_w"][k] = p_chop_w
        O["e_bess_j"][k] = e_bess_j
        O["e_sc_j"][k] = e_sc_j
        O["p_loss_bess_conv_w"][k] = lb_conv_w
        O["p_loss_bess_cell_w"][k] = lb_cell_w
        O["p_loss_sc_conv_w"][k] = ls_conv_w
        O["p_loss_sc_cell_w"][k] = ls_cell_w

        e_cap_j = e_pre_j - p_chop_w * dt_s
        e_bess_j -= p_bess_int_w * dt_s
        e_sc_j -= p_sc_int_w * dt_s
        if e_cap_j <= 0:
            raise RuntimeError(f"DC link fully discharged at t={t_s[k]:.3f} s")
        v_dc_v = math.sqrt(2 * e_cap_j / c_dc_f)

    r = {"t_s": np.asarray(t_s), "dt_s": dt_s, "cfg": cfg, "e_cap0_j": e_cap0_j,
         "e_cap_end_j": e_cap_j, "e_bess_end_j": e_bess_j, "e_sc_end_j": e_sc_j,
         "e_bess_rated_j": e_bess_rated_j, "e_sc_rated_j": e_sc_rated_j}
    r.update(O)
    r["energy_balance"] = energy_balance(r)
    r["metrics"] = metrics(r)
    return r


# --------------------------------------------------------------------------
def energy_balance(r: dict) -> dict:
    """CLAUDE.md rule 5 (in-loop check; independent re-computation in verify_physics.py).

    bus      : dE_Cdc = int(P_SST + P_BESS + P_SC - P_load - P_chop) dt
    system   : dE_Cdc + dE_BESS + dE_SC = int(P_SST - P_load - P_chop) dt - E_losses
    """
    dt_s = r["dt_s"]
    d_ecap_j = r["e_cap_end_j"] - r["e_cap0_j"]
    net_bus_j = (r["p_sst_w"] + r["p_bess_w"] + r["p_sc_w"] - r["p_load_w"] - r["p_chop_w"]).sum() * dt_s
    thr_bus_j = (np.abs(r["p_sst_w"]) + np.abs(r["p_bess_w"]) + np.abs(r["p_sc_w"])
                 + r["p_load_w"] + r["p_chop_w"]).sum() * dt_s
    bus_rel_err = abs(d_ecap_j - net_bus_j) / thr_bus_j
    d_eb_j = r["e_bess_end_j"] - r["e_bess_j"][0]
    d_es_j = r["e_sc_end_j"] - r["e_sc_j"][0]
    losses_j = (r["p_loss_bess_conv_w"] + r["p_loss_bess_cell_w"] + r["p_loss_sc_conv_w"]
                + r["p_loss_sc_cell_w"]).sum() * dt_s
    rhs_sys_j = (r["p_sst_w"] - r["p_load_w"] - r["p_chop_w"]).sum() * dt_s - losses_j
    sys_rel_err = abs(d_ecap_j + d_eb_j + d_es_j - rhs_sys_j) / thr_bus_j
    min_loss_w = min(r[k].min() for k in ("p_loss_bess_conv_w", "p_loss_bess_cell_w",
                                          "p_loss_sc_conv_w", "p_loss_sc_cell_w"))
    return {"bus_rel_err": bus_rel_err, "system_rel_err": sys_rel_err, "min_loss_w": float(min_loss_w),
            "max_rel_err": max(bus_rel_err, sys_rel_err)}


def cross_charging_j(p_bess_w: np.ndarray, p_sc_w: np.ndarray, dt_s: float) -> float:
    """Energy circulating between BESS and SC: int min(|P_BESS|, |P_SC|) dt where the
    two terminal powers have opposite sign (one storage feeds the other through the bus)."""
    opp = (p_bess_w * p_sc_w) < 0
    return float(np.minimum(np.abs(p_bess_w), np.abs(p_sc_w))[opp].sum() * dt_s)


def metrics(r: dict) -> dict:
    cfg, dt_s = r["cfg"], r["dt_s"]
    v_dc_v = r["v_dc_v"]
    lb_j = (r["p_loss_bess_conv_w"].sum() + r["p_loss_bess_cell_w"].sum()) * dt_s
    ls_j = (r["p_loss_sc_conv_w"].sum() + r["p_loss_sc_cell_w"].sum()) * dt_s
    dp_sst_w_per_s = np.abs(np.diff(r["p_sst_w"])) / dt_s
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
        "sst_ramp_max_mw_per_s": float(dp_sst_w_per_s.max() / C.W_PER_MW),
        "e_cross_kwh": cross_charging_j(r["p_bess_w"], r["p_sc_w"], dt_s) / C.J_PER_KWH,
        "e_loss_bess_conv_kwh": float(r["p_loss_bess_conv_w"].sum() * dt_s / C.J_PER_KWH),
        "e_loss_bess_cell_kwh": float(r["p_loss_bess_cell_w"].sum() * dt_s / C.J_PER_KWH),
        "e_loss_sc_conv_kwh": float(r["p_loss_sc_conv_w"].sum() * dt_s / C.J_PER_KWH),
        "e_loss_sc_cell_kwh": float(r["p_loss_sc_cell_w"].sum() * dt_s / C.J_PER_KWH),
        "e_loss_bess_kwh": float(lb_j / C.J_PER_KWH), "e_loss_sc_kwh": float(ls_j / C.J_PER_KWH),
        "e_loss_hess_kwh": float((lb_j + ls_j) / C.J_PER_KWH),
        "e_bess_throughput_kwh": float(np.abs(r["p_bess_w"]).sum() * dt_s / C.J_PER_KWH),
        "e_sc_throughput_kwh": float(np.abs(r["p_sc_w"]).sum() * dt_s / C.J_PER_KWH),
        "p_rest_sc_max_mw": float(np.abs(r["p_rest_sc_w"]).max() / C.W_PER_MW),
        "bess_sign_reversals_count": int(_reversals(r["p_bess_w"], REVERSAL_THRESHOLD_W)),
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
    # Loss adjusted to an equal end state (= initial resting state, dE_stored = 0), first order:
    #   a storage that ends with dE_int > 0 (excess) would lose dE_int * (1 - eta) to discharge back
    #   to rest; one that ends with dE_int < 0 (deficit) would lose |dE_int| * (1/eta - 1) to be
    #   recharged to rest.  eta = eta_conv * eta_cell (one way).  loss_adj = loss_raw + both terms.
    m["e_loss_adj_hess_kwh"] = m["e_loss_hess_kwh"] + _restoration_loss_kwh(
        m["delta_e_bess_stored_kwh"], cfg.bess_eta_conv_frac * cfg.bess_eta_cell_frac) + _restoration_loss_kwh(
        m["delta_e_sc_stored_kwh"], cfg.sc_eta_conv_frac * cfg.sc_eta_cell_frac)
    m["bess_peak_c_rate"] = m["p_bess_peak_mw"] / cfg.bess_e_mwh
    soc_bess_pct = e_bess_all_j / r["e_bess_rated_j"] * C.PCT
    soc_sc_pct = e_sc_all_j / r["e_sc_rated_j"] * C.PCT
    m.update(bess_soc_min_pct=float(soc_bess_pct.min()), bess_soc_max_pct=float(soc_bess_pct.max()),
             bess_soc_final_pct=float(soc_bess_pct[-1]),
             sc_soc_min_pct=float(soc_sc_pct.min()), sc_soc_max_pct=float(soc_sc_pct.max()),
             sc_soc_final_pct=float(soc_sc_pct[-1]), sc_soc_mean_pct=float(soc_sc_pct.mean()))
    return m


def _restoration_loss_kwh(delta_e_int_kwh: float, eta_oneway_frac: float) -> float:
    if delta_e_int_kwh >= 0:
        return delta_e_int_kwh * (1.0 - eta_oneway_frac)
    return -delta_e_int_kwh * (1.0 / eta_oneway_frac - 1.0)


def _reversals(p_w, thr_w):
    s = np.sign(p_w[np.abs(p_w) > thr_w])
    return np.count_nonzero(np.diff(s) != 0) if s.size else 0


# --------------------------------------------------------------------------
def margins(run: dict) -> dict:
    """Sizing margins achieved by a (verification) run: rating / need, need from this very run."""
    cfg, m = run["cfg"], run["metrics"]
    half_window_bess_frac = min(cfg.bess_soc0_frac - cfg.bess_soc_min_frac, cfg.bess_soc_max_frac - cfg.bess_soc0_frac)
    window_sc_frac = min(cfg.sc_soc0_frac - cfg.sc_soc_min_frac, cfg.sc_soc_max_frac - cfg.sc_soc0_frac)
    need_mwh = max(m["p_bess_peak_mw"] / cfg.bess_max_c_rate,
                   m["e_bess_dev_kwh"] / C.KWH_PER_MWH / half_window_bess_frac)
    return {"bess": cfg.bess_e_mwh / need_mwh,
            "sc_energy": cfg.sc_e_kwh / (m["e_sc_dev_kwh"] / window_sc_frac),
            "sc_power": cfg.sc_p_max_mw / m["p_sc_peak_mw"]}


def size_hess(t_s, p_load_mw, base: HessConfig, max_iter: int = 40, rtol_frac: float = 1e-9,
              max_verify: int = 40) -> dict:
    """Minimum BESS [MWh] and SC [kWh] for a controller (same rule as hess_sim.size_storage).

    BESS_MWh = margin * max(P_peak / C_max, dE_BESS / half SoC window)
    SC_kWh   = margin * dE_SC / (SoC0 - SoC_min)          (+-40 % around 60 %)
    SC converter rating = margin * P_SC,peak

    C2's SST restoration acts on SoC = E/E_rated, so its dynamics depend on the SC
    rating -> fixed-point iteration of sizing runs, then a verification loop on the run with every
    limit active: ratings are raised until the margin measured ON THAT RUN is >= SIZING_MARGIN.
    """
    margin_ratio = base.sizing_margin_ratio
    half_window_bess_frac = min(base.bess_soc0_frac - base.bess_soc_min_frac, base.bess_soc_max_frac - base.bess_soc0_frac)
    window_sc_frac = min(base.sc_soc0_frac - base.sc_soc_min_frac, base.sc_soc_max_frac - base.sc_soc0_frac)
    cfg = replace(base, sizing=True)
    history = []
    for _ in range(max_iter):
        probe = simulate(t_s, p_load_mw, cfg)
        pm = probe["metrics"]
        bess_mwh = margin_ratio * max(pm["p_bess_peak_mw"] / base.bess_max_c_rate,
                                pm["e_bess_dev_kwh"] / C.KWH_PER_MWH / half_window_bess_frac)
        sc_kwh = margin_ratio * pm["e_sc_dev_kwh"] / window_sc_frac
        history.append((bess_mwh, sc_kwh))
        done = (abs(sc_kwh - cfg.sc_e_kwh) <= rtol_frac * sc_kwh
                and abs(bess_mwh - cfg.bess_e_mwh) <= rtol_frac * bess_mwh)
        cfg = replace(cfg, bess_e_mwh=bess_mwh, sc_e_kwh=sc_kwh)
        if done:
            break
    sized = replace(base, bess_e_mwh=bess_mwh, sc_e_kwh=sc_kwh,
                    sc_p_max_mw=margin_ratio * pm["p_sc_peak_mw"])
    slack_ratio = C.SIZING_SLACK
    n_verify = 0
    for n_verify in range(1, max_verify + 1):
        run = simulate(t_s, p_load_mw, sized)
        margins_ratio = margins(run)
        if all(mg_ratio >= margin_ratio for mg_ratio in margins_ratio.values()):
            break
        sized = replace(
            sized,
            bess_e_mwh=sized.bess_e_mwh * max(1.0, margin_ratio * slack_ratio / margins_ratio["bess"]),
            sc_e_kwh=sized.sc_e_kwh * max(1.0, margin_ratio * slack_ratio / margins_ratio["sc_energy"]),
            sc_p_max_mw=sized.sc_p_max_mw * max(1.0, margin_ratio * slack_ratio / margins_ratio["sc_power"]))
    return {"probe": probe, "run": run, "bess_mwh": sized.bess_e_mwh, "sc_kwh": sized.sc_e_kwh,
            "sc_p_rating_mw": sized.sc_p_max_mw, "iterations": len(history),
            "verify_iterations": n_verify, "history": history, "margins": margins_ratio}


def run_experiment2(t_s, p_load_mw, base: HessConfig | None = None) -> dict:
    """C1 and C2, each sized with the same rule and verified with all limits on."""
    base = base or HessConfig()
    return {name: size_hess(t_s, p_load_mw, replace(base, controller=name))
            for name in CONTROLLERS}
