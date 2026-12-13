"""Experiment #4F-A3 -- controller C2b = C2 + guarded BESS-assisted SC SoC recovery.

C2b is C2 (smart_controller.py, frozen) *unchanged* inside the normal SC SoC band
[C2B_GUARD_SOC_LOW_FRAC, C2B_GUARD_SOC_HIGH_FRAC] (35 % .. 85 %): no-opposition clamp (R1), BESS deadband (R2),
SST-driven SC SoC restoration (R3). Outside the band, and only there, the BESS is additionally allowed to
move energy into / out of the SC (an explicit, bounded violation of R1):

    soc   = E_SC / E_SC,rated
    exc   = max(0, SOC_LOW - soc) - max(0, soc - SOC_HIGH)                  (pu, + below the band, - above it)
    P_g   = clip(K_g * exc, -P_g,max, +P_g,max) * taper                     (K_g = C2B_GUARD_GAIN_MW_PER_PU,
                                                                              P_g,max = C2B_GUARD_LIMIT_MW)
    taper = clip((SoC_BESS - SoC_BESS,min) / BAND, 0, 1)   if P_g > 0  (BESS discharging)
            clip((SoC_BESS,max - SoC_BESS) / BAND, 0, 1)   if P_g < 0  (BESS charging)
    P_BESS,ref = clamp_R1(P_lpf - P_rest,BESS) + P_g        then the unchanged 2C clip, converter lag and SoC limiter

P_g > 0: BESS discharges extra, the SC (which regulates V_dc, P_SC = dP - P_BESS + Kv (V_ref - V_dc)) absorbs it
and its SoC rises. The LPF state is NOT fed with P_g (anti-windup untouched), the guard is zero in the band, so
with the guard never triggered C2b is bit-identical to C2 (tested). The 2C limit and BESS SoC window stay hard
(clip after the guard, taper near the window edge). In sizing probes (no clip) the guard power enters the BESS
peak and therefore the BESS rating, so the guard cannot hide behind unlimited sizing runs.

`install()` makes `smart_controller.simulate` dispatch controller "C2B" to this module (C1 / C2 go to the frozen
original), so the audited sizing / periodic machinery (size_hess, periodic_point, ...) is reused unchanged.
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import smart_controller as smc  # noqa: E402

CTRL = C.EXP4F_CONTROLLER_C2B
_SIMULATE_ORIG = smc.simulate


def guard_power_w(soc_frac, e_bess_j, e_bess_rated_j, cfg, k_w_per_pu, lim_w, lo_frac, hi_frac, band_frac):
    """Guard power [W] added to the BESS reference (+ = BESS discharges, SC charges)."""
    exc_pu = max(0.0, lo_frac - soc_frac) - max(0.0, soc_frac - hi_frac)
    if exc_pu == 0.0:
        return 0.0
    p_g_w = min(lim_w, max(-lim_w, k_w_per_pu * exc_pu))
    soc_b_frac = e_bess_j / e_bess_rated_j
    edge_frac = (soc_b_frac - cfg.bess_soc_min_frac) if p_g_w > 0 else (cfg.bess_soc_max_frac - soc_b_frac)
    return p_g_w * min(1.0, max(0.0, edge_frac / band_frac))


def simulate(t_s: np.ndarray, p_load_mw: np.ndarray, cfg) -> dict:
    """Same loop as smart_controller.simulate for controller C2 plus the guard term (see module docstring).
    Guard parameters default to config and may be overridden by attributes of `cfg` (used by the tests)."""
    assert cfg.controller == CTRL
    n = len(t_s)
    dt_s = float(t_s[1] - t_s[0])
    assert dt_s <= C.DT_MAX_S, "CLAUDE.md: dt must be <= 0.1 s"
    lo_frac = getattr(cfg, "guard_soc_low_frac", C.C2B_GUARD_SOC_LOW_FRAC)
    hi_frac = getattr(cfg, "guard_soc_high_frac", C.C2B_GUARD_SOC_HIGH_FRAC)
    k_g_w = getattr(cfg, "guard_gain_mw_per_pu", C.C2B_GUARD_GAIN_MW_PER_PU) * C.W_PER_MW
    lim_g_w = getattr(cfg, "guard_limit_mw", C.C2B_GUARD_LIMIT_MW) * C.W_PER_MW
    band_frac = getattr(cfg, "guard_bess_soc_band_frac", C.C2B_GUARD_BESS_SOC_BAND_FRAC)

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
            "p_loss_bess_conv_w", "p_loss_bess_cell_w", "p_loss_sc_conv_w", "p_loss_sc_cell_w", "p_guard_w")
    O = {k: np.empty(n) for k in keys}

    for k in range(n):
        p_dem_w = float(p_load_dem_in_w[k])
        p_load_w = p_dem_w if v_dc_v >= cfg.v_load_uv_v else p_dem_w * (v_dc_v / cfg.v_load_uv_v) ** 2
        err_v = v_ref_v - v_dc_v

        # ---------------- SST reference (ramp-rate limited) : C2 R3, unchanged ----------------
        p_rest_b_w = (e_bess_target_j - e_bess_j) / cfg.bess_rec_time_s
        p_rest_sc_w = k_soc_w * (cfg.sc_soc0_frac - e_sc_j / e_sc_rated_j)
        p_rest_sc_w = min(rest_lim_w, max(-rest_lim_w, p_rest_sc_w))
        p_sst_ref_w = min(sst_max_w, max(sst_min_w, p_dem_w + p_rest_b_w + p_rest_sc_w))
        p_sst_cmd_w += min(ramp_w, max(-ramp_w, p_sst_ref_w - p_sst_cmd_w))
        p_sst_w += a_sst_frac * (p_sst_cmd_w - p_sst_w)

        dp_w = p_dem_w - p_sst_w  # deficit the storage must cover

        # ---------------- BESS : C2 R2 / R1 unchanged, then the guard ----------------
        dp_dyn_w = p_dem_w + p_rest_b_w + p_rest_sc_w - p_sst_w   # SST tracking error
        x_w = dp_dyn_w if abs(dp_dyn_w) >= db_w else 0.0           # R2: deadband
        p_lpf_w += a_lpf_frac * (x_w - p_lpf_w)
        p_bess_ref_w = p_lpf_w - p_rest_b_w
        lo_w, hi_w = (0.0, dp_w) if dp_w >= 0 else (dp_w, 0.0)     # R1: no-opposition clamp
        if p_bess_ref_w > hi_w or p_bess_ref_w < lo_w:
            p_bess_ref_w = min(hi_w, max(lo_w, p_bess_ref_w))
            p_lpf_w = p_bess_ref_w + p_rest_b_w                    # anti-windup
        p_guard_w = guard_power_w(e_sc_j / e_sc_rated_j, e_bess_j, e_bess_rated_j, cfg, k_g_w, lim_g_w,
                                  lo_frac, hi_frac, band_frac)
        p_bess_ref_w += p_guard_w                                  # guard: BESS-assisted SC recovery (outside the band only)
        p_bess_ref_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_ref_w))
        p_bess_w += a_bess_frac * (p_bess_ref_w - p_bess_w)                    # converter lag
        p_bess_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_w))
        if not cfg.sizing:
            p_bess_w = smc._soc_limit(p_bess_w, e_bess_j, e_bess_rated_j, cfg.bess_soc_min_frac,
                                      cfg.bess_soc_max_frac, eta_bess_frac, dt_s)

        # ---------------- Supercapacitors ----------------
        p_sc_ref_w = min(p_sc_max_w, max(-p_sc_max_w, dp_w - p_bess_w + kv_sc_w_per_v * err_v))
        p_sc_w += a_sc_frac * (p_sc_ref_w - p_sc_w)
        if not cfg.sizing:
            p_sc_w = smc._soc_limit(p_sc_w, e_sc_j, e_sc_rated_j, cfg.sc_soc_min_frac, cfg.sc_soc_max_frac,
                                    eta_sc_frac, dt_s)

        p_bess_int_w, lb_conv_w, lb_cell_w = smc.two_stage(p_bess_w, cfg.bess_eta_conv_frac, cfg.bess_eta_cell_frac)
        p_sc_int_w, ls_conv_w, ls_cell_w = smc.two_stage(p_sc_w, cfg.sc_eta_conv_frac, cfg.sc_eta_cell_frac)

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
        O["p_guard_w"][k] = p_guard_w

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
    r["energy_balance"] = smc.energy_balance(r)
    r["metrics"] = smc.metrics(r)
    r["metrics"].update(guard_metrics(O["p_guard_w"], dt_s))
    return r


def guard_metrics(p_guard_w: np.ndarray, dt_s: float) -> dict:
    """Guard activity: number of activations (rising edges of |P_g| > 0), time active, reference energy, peak."""
    act = np.abs(p_guard_w) > 0.0
    edges = int(np.count_nonzero(act[1:] & ~act[:-1]) + (1 if act[0] else 0))
    return {"guard_active_count": edges, "guard_time_s": float(act.sum() * dt_s),
            "guard_low_time_s": float((p_guard_w > 0.0).sum() * dt_s), "guard_high_time_s": float((p_guard_w < 0.0).sum() * dt_s),
            "guard_energy_kwh": float(np.abs(p_guard_w).sum() * dt_s / C.J_PER_KWH),
            "guard_peak_mw": float(np.abs(p_guard_w).max() / C.W_PER_MW)}


def dispatch(t_s, p_load_mw, cfg):
    """Drop-in for smart_controller.simulate: C2B -> this module, C1 / C2 -> the frozen original."""
    if cfg.controller == CTRL:
        return simulate(t_s, p_load_mw, cfg)
    return _SIMULATE_ORIG(t_s, p_load_mw, cfg)


def install() -> None:
    """Route smart_controller.simulate (and so size_hess / the periodic machinery) through `dispatch` (idempotent)."""
    smc.simulate = dispatch
