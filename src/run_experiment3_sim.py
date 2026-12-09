"""Experiment #3 simulations (physics only, no economics).

(a) Fine LPF-tau sweep for BOTH controllers C1 (LPF) and C2 (Smart) on the audited 300 s profile,
    each point auto-sized with the Exp #2 procedure (`smart_controller.size_hess`, +10 % margin).
    -> results/exp3_tau_sweep_c1_c2.csv
(b) AC-coupled vs DC-coupled physics check. -> results/exp3_ac_vs_dc_physics.csv

AC-coupled model (storage at the 20 kV node, upstream of the SST)
------------------------------------------------------------------
    grid (ramp-limited) ----+---- 20 kV AC node ---- SST (lag, eff.) ---- 800 V bus (C_dc) ---- load
                            |
                  MV trafo - AC PCS - cells        (BESS and SC, each its own PCS chain)

Assumptions (all numbers from config.py):
  * The storage reaches the 800 V bus ONLY through the SST. The bus equation is unchanged
        d(1/2 C_dc V_dc^2)/dt = P_SST,out - P_load - P_chopper          (CLAUDE.md rule 2, no storage term)
  * Node balance (no energy stored at the node):  P_SST,in = P_grid + P_BESS,node + P_SC,node
  * SST: P_SST,out = ETA_SST * P_SST,in.  Reference = P_load + Kv*(V_ref - V_dc)  (the SST is the only
    V_dc regulator, as in Scenario A), through a first-order lag tau_SST (exact exponential discretisation).
        case (i)  : SST output keeps its SST_RAMP_MW_PER_S ramp limit before the lag.
        case (ii) : SST ramp limit relaxed (no rate limiter): the SST carries the full load transient.
  * Grid: P_grid follows (P_load / ETA_SST + BESS SoC recovery) with the SAME ramp limit
    SST_RAMP_MW_PER_S (grid-side limit is kept in both cases); P_grid >= 0 (no export).
  * Storage dispatch = C1-equivalent LPF split of the node deficit  dP_ac = P_SST,in,des - P_grid
    (chosen on purpose: the C1 split has no SC-rating-dependent feedback, so the AC vs DC loss and size
    difference is the physical effect of the chain and not of a controller redesign):
        P_BESS,ref = LPF_tau(dP_ac) + (E_SC,target - E_SC)/T_rec,SC      (BESS refills SC, as DC C1)
        P_BESS follows through the BESS converter lag; P_SC = dP_ac - P_BESS (the SC closes the node
        balance instantly: the AC node has no capacitance, so the SC converter lag is not modelled).
    If a storage is clipped (2C, SC power, SoC window) the SST input is whatever the node can really supply,
    P_SST,in = P_grid + P_stor, and the shortfall appears on the bus.
  * Loss chain, each stage one-way, in node -> cell order: MV trafo x AC PCS x cell
    (BESS cell eta = BESS_ETA_CELL, SC cell eta = SC_ETA_CELL, PCS/trafo/SST from config, Base case).
    Charging from the node does not pass the SST.
  * Sizing: BESS_MWh = margin * max(P_peak/2C, dE/half SoC window); SC_kWh = margin * dE_sc/0.4;
    SC power = margin * P_peak (same rule as Exp #2), all at the AC node, verified on the limited run.
  * DC-coupled reference rows: the dynamics are the audited Exp #2 runs (no SST efficiency inside);
    the SST loss is added post-hoc as  e_sst_out * (1/ETA_SST - 1)  without feedback on the dynamics.
  * Loss comparison: e_loss_system = SST loss + storage-path losses; e_loss_system_adj adds the first-order
    equal-end-state correction of Exp #2 (storage chain eta, SST excluded).

Internal units SI (W, J, V, s, F); conversion to MW / MWh / kWh only at the I/O boundary.
"""
from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass, replace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import results_io  # noqa: E402
import smart_controller as smc  # noqa: E402
from ai_load_profile import LoadProfileConfig, duration_s, generate  # noqa: E402
from hess_sim import feasibility  # noqa: E402
from run_experiment import read_csv_rows  # noqa: E402
from run_experiment2 import _ctrl_row  # noqa: E402
from smart_controller import _restoration_loss_kwh  # noqa: E402

ETA_SST_BASE_FRAC = C.ETA_SST_FRAC["base"]
STATUS_NOT_CONVERGED = "INFEASIBLE (sizing did not converge)"
STATUS_FAILED = "INFEASIBLE (DC link collapse)"
NOT_APPLICABLE = ""


# ============================================================================ (b) AC-coupled simulator
@dataclass
class AcConfig:
    sst_ramp_limited: bool = True       # case (i) True / case (ii) False
    lpf_tau_s: float = C.LPF_TAU_S
    # DC link / SST
    c_dc_f: float = C.C_DC_F
    v_ref_v: float = C.V_DC_NOM_V
    v_min_v: float = C.V_DC_MIN_V
    v_max_v: float = C.V_DC_MAX_V
    v_load_uv_v: float = C.V_UVLO_V
    sst_p_max_mw: float = C.SST_P_MAX_MW
    sst_p_min_mw: float = C.SST_P_MIN_MW
    sst_ramp_mw_per_s: float = C.SST_RAMP_MW_PER_S       # SST ramp limit (used only if sst_ramp_limited)
    grid_ramp_mw_per_s: float = C.SST_RAMP_MW_PER_S      # grid-side ramp limit (always active)
    sst_tau_s: float = C.SST_TAU_S
    sst_kv_kw_per_v: float = C.SST_KV_KW_PER_V
    sst_eta_frac: float = ETA_SST_BASE_FRAC
    # storage (node-side ratings)
    storage_on: bool = True
    bess_e_mwh: float = C.BESS_E_SEED_MWH
    bess_max_c_rate: float = C.BESS_C_RATE_MAX
    bess_tau_s: float = C.BESS_TAU_S
    bess_eta_cell_frac: float = C.BESS_ETA_CELL
    bess_soc0_frac: float = C.BESS_SOC_REST
    bess_soc_min_frac: float = C.BESS_SOC_MIN
    bess_soc_max_frac: float = C.BESS_SOC_MAX
    bess_rec_time_s: float = C.BESS_REC_TIME_S
    sc_e_kwh: float = C.SC_E_SEED_KWH
    sc_p_max_mw: float = C.SC_P_SEED_MW
    sc_eta_cell_frac: float = C.SC_ETA_CELL
    sc_soc0_frac: float = C.SC_SOC_REST
    sc_soc_min_frac: float = C.SC_SOC_MIN
    sc_soc_max_frac: float = C.SC_SOC_MAX
    sc_rec_time_s: float = C.SC_REC_TIME_S
    pcs_eta_frac: float = C.ETA_AC_PCS_FRAC
    trafo_eta_frac: float = C.ETA_MV_TRAFO_FRAC
    sizing_margin_ratio: float = C.SIZING_MARGIN
    chopper_v_clamp_v: float = C.V_CHOPPER_CLAMP_V
    chopper_p_max_mw: float = C.CHOPPER_P_MAX_MW
    sizing: bool = False                # sizing probe: no 2C clip, no SoC window, no SC power limit


def _chain(p_node_w: float, etas_frac: tuple):
    """Node-side power -> (internal power, per-stage losses). etas ordered node -> cell.
    Discharge (P>0): each stage draws p/eta.  Charge (P<0): each stage passes p*eta.  Loss = p_next - p >= 0."""
    p_w, losses_w = p_node_w, []
    for eta_frac in etas_frac:
        p_next_w = p_w / eta_frac if p_w >= 0 else p_w * eta_frac
        losses_w.append(p_next_w - p_w)
        p_w = p_next_w
    return p_w, losses_w


def _soc_limit_w(p_w, e_j, e_rated_j, soc_min_frac, soc_max_frac, eta_frac, dt_s):
    return smc._soc_limit(p_w, e_j, e_rated_j, soc_min_frac, soc_max_frac, eta_frac, dt_s)


def simulate_ac(t_s: np.ndarray, p_load_mw: np.ndarray, cfg: AcConfig) -> dict:
    n = len(t_s)
    dt_s = float(t_s[1] - t_s[0])
    assert dt_s <= C.DT_MAX_S, "CLAUDE.md: dt must be <= 0.1 s"
    on = cfg.storage_on
    c_dc_f, v_ref_v = cfg.c_dc_f, cfg.v_ref_v
    e_cap_j = e_cap0_j = 0.5 * c_dc_f * v_ref_v ** 2
    e_clamp_j = 0.5 * c_dc_f * cfg.chopper_v_clamp_v ** 2
    a_sst_frac = 1 - math.exp(-dt_s / cfg.sst_tau_s)
    a_bess_frac = 1 - math.exp(-dt_s / cfg.bess_tau_s)
    a_lpf_frac = 1 - math.exp(-dt_s / cfg.lpf_tau_s)
    sst_ramp_w = cfg.sst_ramp_mw_per_s * C.W_PER_MW * dt_s
    grid_ramp_w = cfg.grid_ramp_mw_per_s * C.W_PER_MW * dt_s
    sst_max_w, sst_min_w = cfg.sst_p_max_mw * C.W_PER_MW, cfg.sst_p_min_mw * C.W_PER_MW
    kv_sst_w_per_v = cfg.sst_kv_kw_per_v * C.W_PER_KW
    eta_sst = cfg.sst_eta_frac
    chain_b = (cfg.trafo_eta_frac, cfg.pcs_eta_frac, cfg.bess_eta_cell_frac)   # node -> cell
    chain_s = (cfg.trafo_eta_frac, cfg.pcs_eta_frac, cfg.sc_eta_cell_frac)
    eta_b_frac, eta_s_frac = math.prod(chain_b), math.prod(chain_s)

    e_bess_rated_j = cfg.bess_e_mwh * C.J_PER_MWH if on else 0.0
    e_sc_rated_j = cfg.sc_e_kwh * C.J_PER_KWH if on else 0.0
    p_bess_max_w = C.UNLIMITED_POWER_W if cfg.sizing else cfg.bess_max_c_rate * cfg.bess_e_mwh * C.W_PER_MW
    p_sc_max_w = C.UNLIMITED_POWER_W if cfg.sizing else cfg.sc_p_max_mw * C.W_PER_MW
    e_bess_j = e_bess_target_j = cfg.bess_soc0_frac * e_bess_rated_j
    e_sc_j = e_sc_target_j = cfg.sc_soc0_frac * e_sc_rated_j

    p_dem_in_w = np.asarray(p_load_mw, dtype=float) * C.W_PER_MW
    p_sst_cmd_w = p_sst_w = float(p_dem_in_w[0])
    p_grid_w = float(p_dem_in_w[0]) / eta_sst
    p_bess_w = p_sc_w = p_lpf_w = p_bess_state_w = 0.0
    v_dc_v = v_ref_v

    keys = ("v_dc_v", "p_grid_w", "p_sst_in_w", "p_sst_w", "p_bess_w", "p_sc_w", "p_load_dem_w", "p_load_w",
            "p_chop_w", "e_bess_j", "e_sc_j", "p_loss_sst_w", "p_loss_bess_trafo_w", "p_loss_bess_pcs_w",
            "p_loss_bess_cell_w", "p_loss_sc_trafo_w", "p_loss_sc_pcs_w", "p_loss_sc_cell_w")
    O = {k: np.empty(n) for k in keys}

    for k in range(n):
        p_dem_w = float(p_dem_in_w[k])
        p_load_w = p_dem_w if v_dc_v >= cfg.v_load_uv_v else p_dem_w * (v_dc_v / cfg.v_load_uv_v) ** 2
        err_v = v_ref_v - v_dc_v

        # SST: reference -> (ramp limiter in case (i) only) -> first-order lag
        p_sst_ref_w = min(sst_max_w, max(sst_min_w, p_dem_w + kv_sst_w_per_v * err_v))
        if cfg.sst_ramp_limited:
            p_sst_cmd_w += min(sst_ramp_w, max(-sst_ramp_w, p_sst_ref_w - p_sst_cmd_w))
        else:
            p_sst_cmd_w = p_sst_ref_w
        p_sst_w += a_sst_frac * (p_sst_cmd_w - p_sst_w)

        # grid: ramp-limited, follows demand (at the SST input) + BESS SoC recovery
        p_rest_b_w = (e_bess_target_j - e_bess_j) / cfg.bess_rec_time_s if on else 0.0
        p_grid_ref_w = min(sst_max_w, max(0.0, p_dem_w / eta_sst + p_rest_b_w))
        p_grid_w += min(grid_ramp_w, max(-grid_ramp_w, p_grid_ref_w - p_grid_w))

        dp_ac_w = p_sst_w / eta_sst - p_grid_w          # node deficit the storage must cover
        p_bess_w = p_sc_w = 0.0
        if on:
            p_lpf_w += a_lpf_frac * (dp_ac_w - p_lpf_w)
            p_bess_ref_w = p_lpf_w + (e_sc_target_j - e_sc_j) / cfg.sc_rec_time_s
            p_bess_ref_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_ref_w))
            p_bess_w = p_bess_state_w + a_bess_frac * (p_bess_ref_w - p_bess_state_w)   # converter lag
            p_bess_w = min(p_bess_max_w, max(-p_bess_max_w, p_bess_w))
            if not cfg.sizing:
                p_bess_w = _soc_limit_w(p_bess_w, e_bess_j, e_bess_rated_j, cfg.bess_soc_min_frac,
                                        cfg.bess_soc_max_frac, eta_b_frac, dt_s)
            p_sc_w = min(p_sc_max_w, max(-p_sc_max_w, dp_ac_w - p_bess_w))
            if not cfg.sizing:
                p_sc_w = _soc_limit_w(p_sc_w, e_sc_j, e_sc_rated_j, cfg.sc_soc_min_frac, cfg.sc_soc_max_frac,
                                      eta_s_frac, dt_s)
        p_bess_state_w = p_bess_w
        p_sst_in_w = p_grid_w + p_bess_w + p_sc_w        # node balance
        p_sst_out_w = eta_sst * p_sst_in_w
        p_int_b_w, (lb_tr_w, lb_pcs_w, lb_cell_w) = _chain(p_bess_w, chain_b)
        p_int_s_w, (ls_tr_w, ls_pcs_w, ls_cell_w) = _chain(p_sc_w, chain_s)

        e_pre_j = e_cap_j + (p_sst_out_w - p_load_w) * dt_s
        p_chop_w = (min(cfg.chopper_p_max_mw * C.W_PER_MW, (e_pre_j - e_clamp_j) / dt_s)
                    if e_pre_j > e_clamp_j else 0.0)

        O["v_dc_v"][k], O["p_grid_w"][k], O["p_sst_in_w"][k], O["p_sst_w"][k] = v_dc_v, p_grid_w, p_sst_in_w, p_sst_out_w
        O["p_bess_w"][k], O["p_sc_w"][k] = p_bess_w, p_sc_w
        O["p_load_dem_w"][k], O["p_load_w"][k], O["p_chop_w"][k] = p_dem_w, p_load_w, p_chop_w
        O["e_bess_j"][k], O["e_sc_j"][k] = e_bess_j, e_sc_j
        O["p_loss_sst_w"][k] = p_sst_in_w - p_sst_out_w
        O["p_loss_bess_trafo_w"][k], O["p_loss_bess_pcs_w"][k], O["p_loss_bess_cell_w"][k] = lb_tr_w, lb_pcs_w, lb_cell_w
        O["p_loss_sc_trafo_w"][k], O["p_loss_sc_pcs_w"][k], O["p_loss_sc_cell_w"][k] = ls_tr_w, ls_pcs_w, ls_cell_w

        e_cap_j = e_pre_j - p_chop_w * dt_s
        e_bess_j -= p_int_b_w * dt_s
        e_sc_j -= p_int_s_w * dt_s
        if e_cap_j <= 0:
            raise RuntimeError(f"DC link fully discharged at t={t_s[k]:.3f} s")
        v_dc_v = math.sqrt(2 * e_cap_j / c_dc_f)

    r = {"t_s": np.asarray(t_s), "dt_s": dt_s, "cfg": cfg, "e_cap0_j": e_cap0_j, "e_cap_end_j": e_cap_j,
         "e_bess_end_j": e_bess_j, "e_sc_end_j": e_sc_j, "e_bess_rated_j": e_bess_rated_j,
         "e_sc_rated_j": e_sc_rated_j, "eta_bess_path_frac": eta_b_frac, "eta_sc_path_frac": eta_s_frac}
    r.update(O)
    r["energy_balance"] = energy_balance_ac(r)
    r["metrics"] = metrics_ac(r)
    return r


def loss_total_w(r: dict) -> np.ndarray:
    """All conversion losses (SST + storage chains) as a power series [W]."""
    return (r["p_loss_sst_w"] + r["p_loss_bess_trafo_w"] + r["p_loss_bess_pcs_w"] + r["p_loss_bess_cell_w"]
            + r["p_loss_sc_trafo_w"] + r["p_loss_sc_pcs_w"] + r["p_loss_sc_cell_w"])


def energy_balance_ac(r: dict) -> dict:
    """CLAUDE.md rule 5.
    bus    : dE_Cdc = int(P_SST,out - P_load - P_chop) dt
    node   : int(P_grid + P_BESS + P_SC - P_SST,in) dt = 0
    system : int P_grid - int P_load - int P_chop - E_losses = dE_Cdc + dE_BESS + dE_SC"""
    dt_s = r["dt_s"]
    d_ecap_j = r["e_cap_end_j"] - r["e_cap0_j"]
    thr_j = (np.abs(r["p_grid_w"]) + np.abs(r["p_sst_w"]) + np.abs(r["p_bess_w"]) + np.abs(r["p_sc_w"])
             + r["p_load_w"] + r["p_chop_w"]).sum() * dt_s
    bus_j = abs(d_ecap_j - (r["p_sst_w"] - r["p_load_w"] - r["p_chop_w"]).sum() * dt_s)
    node_j = abs((r["p_grid_w"] + r["p_bess_w"] + r["p_sc_w"] - r["p_sst_in_w"]).sum() * dt_s)
    d_es_j = (r["e_bess_end_j"] - r["e_bess_j"][0]) + (r["e_sc_end_j"] - r["e_sc_j"][0])
    sys_j = abs(d_ecap_j + d_es_j - ((r["p_grid_w"] - r["p_load_w"] - r["p_chop_w"] - loss_total_w(r)).sum() * dt_s))
    min_loss_w = min(r[k].min() for k in r if k.startswith("p_loss_"))
    return {"bus_rel_err": bus_j / thr_j, "node_rel_err": node_j / thr_j, "system_rel_err": sys_j / thr_j,
            "min_loss_w": float(min_loss_w), "max_rel_err": max(bus_j, node_j, sys_j) / thr_j}


def metrics_ac(r: dict) -> dict:
    cfg, dt_s = r["cfg"], r["dt_s"]
    v_dc_v = r["v_dc_v"]
    kwh = lambda x_w: float(np.sum(x_w) * dt_s / C.J_PER_KWH)  # noqa: E731
    m = {
        "v_dc_min_v": float(v_dc_v.min()), "v_dc_max_v": float(v_dc_v.max()),
        "t_outside_window_s": float(((v_dc_v < cfg.v_min_v) | (v_dc_v > cfg.v_max_v)).sum() * dt_s),
        "t_below_uvlo_s": float((v_dc_v < cfg.v_load_uv_v).sum() * dt_s),
        "e_chopper_kwh": kwh(r["p_chop_w"]),
        "e_unserved_kwh": kwh(r["p_load_dem_w"] - r["p_load_w"]),
        "e_sst_kwh": kwh(r["p_sst_w"]), "e_grid_kwh": kwh(r["p_grid_w"]),
        "e_load_served_kwh": kwh(r["p_load_w"]),
        "p_bess_peak_mw": float(np.abs(r["p_bess_w"]).max() / C.W_PER_MW),
        "p_sc_peak_mw": float(np.abs(r["p_sc_w"]).max() / C.W_PER_MW),
        "p_sst_peak_mw": float(r["p_sst_w"].max() / C.W_PER_MW),
        "p_grid_peak_mw": float(r["p_grid_w"].max() / C.W_PER_MW),
        "sst_ramp_max_mw_per_s": float(np.abs(np.diff(r["p_sst_w"])).max() / dt_s / C.W_PER_MW),
        "grid_ramp_max_mw_per_s": float(np.abs(np.diff(r["p_grid_w"])).max() / dt_s / C.W_PER_MW),
        "e_loss_sst_kwh": kwh(r["p_loss_sst_w"]),
        "e_loss_bess_path_kwh": kwh(r["p_loss_bess_trafo_w"] + r["p_loss_bess_pcs_w"] + r["p_loss_bess_cell_w"]),
        "e_loss_sc_path_kwh": kwh(r["p_loss_sc_trafo_w"] + r["p_loss_sc_pcs_w"] + r["p_loss_sc_cell_w"]),
        "e_loss_trafo_kwh": kwh(r["p_loss_bess_trafo_w"] + r["p_loss_sc_trafo_w"]),
        "e_loss_pcs_kwh": kwh(r["p_loss_bess_pcs_w"] + r["p_loss_sc_pcs_w"]),
        "e_loss_cell_kwh": kwh(r["p_loss_bess_cell_w"] + r["p_loss_sc_cell_w"]),
        "e_bess_throughput_kwh": kwh(np.abs(r["p_bess_w"])), "e_sc_throughput_kwh": kwh(np.abs(r["p_sc_w"])),
        "e_cross_kwh": smc.cross_charging_j(r["p_bess_w"], r["p_sc_w"], dt_s) / C.J_PER_KWH,
    }
    m["e_loss_storage_path_kwh"] = m["e_loss_bess_path_kwh"] + m["e_loss_sc_path_kwh"]
    e_b_j = np.append(r["e_bess_j"], r["e_bess_end_j"])
    e_s_j = np.append(r["e_sc_j"], r["e_sc_end_j"])
    m["e_bess_dev_kwh"] = float(np.abs(e_b_j - e_b_j[0]).max() / C.J_PER_KWH)
    m["e_sc_dev_kwh"] = float(np.abs(e_s_j - e_s_j[0]).max() / C.J_PER_KWH)
    m["delta_e_bess_stored_kwh"] = float((e_b_j[-1] - e_b_j[0]) / C.J_PER_KWH)
    m["delta_e_sc_stored_kwh"] = float((e_s_j[-1] - e_s_j[0]) / C.J_PER_KWH)
    m["delta_e_stored_kwh"] = m["delta_e_bess_stored_kwh"] + m["delta_e_sc_stored_kwh"]
    m["e_loss_system_kwh"] = m["e_loss_sst_kwh"] + m["e_loss_storage_path_kwh"]
    m["e_loss_system_adj_kwh"] = m["e_loss_system_kwh"] + _restoration_loss_kwh(
        m["delta_e_bess_stored_kwh"], r["eta_bess_path_frac"]) + _restoration_loss_kwh(
        m["delta_e_sc_stored_kwh"], r["eta_sc_path_frac"])
    if r["e_bess_rated_j"] > 0:
        m["bess_peak_c_rate"] = m["p_bess_peak_mw"] / cfg.bess_e_mwh
        sb = e_b_j / r["e_bess_rated_j"] * C.PCT
        ss = e_s_j / r["e_sc_rated_j"] * C.PCT
        m.update(bess_soc_min_pct=float(sb.min()), bess_soc_max_pct=float(sb.max()), bess_soc_final_pct=float(sb[-1]),
                 sc_soc_min_pct=float(ss.min()), sc_soc_max_pct=float(ss.max()), sc_soc_final_pct=float(ss[-1]))
    return m


def margins_ac(run: dict) -> dict:
    cfg, m = run["cfg"], run["metrics"]
    half_b = min(cfg.bess_soc0_frac - cfg.bess_soc_min_frac, cfg.bess_soc_max_frac - cfg.bess_soc0_frac)
    win_s = min(cfg.sc_soc0_frac - cfg.sc_soc_min_frac, cfg.sc_soc_max_frac - cfg.sc_soc0_frac)
    need_mwh = max(m["p_bess_peak_mw"] / cfg.bess_max_c_rate, m["e_bess_dev_kwh"] / C.KWH_PER_MWH / half_b)
    return {"bess": cfg.bess_e_mwh / need_mwh, "sc_energy": cfg.sc_e_kwh / (m["e_sc_dev_kwh"] / win_s),
            "sc_power": cfg.sc_p_max_mw / m["p_sc_peak_mw"]}


def size_ac(t_s, p_load_mw, base: AcConfig, max_iter: int = 40, rtol_frac: float = 1e-9, max_verify: int = 40) -> dict:
    """Same sizing rule and verification loop as smart_controller.size_hess, at the AC node."""
    mg = base.sizing_margin_ratio
    half_b = min(base.bess_soc0_frac - base.bess_soc_min_frac, base.bess_soc_max_frac - base.bess_soc0_frac)
    win_s = min(base.sc_soc0_frac - base.sc_soc_min_frac, base.sc_soc_max_frac - base.sc_soc0_frac)
    cfg = replace(base, sizing=True)
    for _ in range(max_iter):
        probe = simulate_ac(t_s, p_load_mw, cfg)
        pm = probe["metrics"]
        bess_mwh = mg * max(pm["p_bess_peak_mw"] / base.bess_max_c_rate, pm["e_bess_dev_kwh"] / C.KWH_PER_MWH / half_b)
        sc_kwh = mg * pm["e_sc_dev_kwh"] / win_s
        done = (abs(sc_kwh - cfg.sc_e_kwh) <= rtol_frac * sc_kwh and abs(bess_mwh - cfg.bess_e_mwh) <= rtol_frac * bess_mwh)
        cfg = replace(cfg, bess_e_mwh=bess_mwh, sc_e_kwh=sc_kwh)
        if done:
            break
    sized = replace(base, bess_e_mwh=bess_mwh, sc_e_kwh=sc_kwh, sc_p_max_mw=mg * pm["p_sc_peak_mw"])
    for n_verify in range(1, max_verify + 1):
        run = simulate_ac(t_s, p_load_mw, sized)
        mgs = margins_ac(run)
        if all(v >= mg for v in mgs.values()):
            break
        sized = replace(sized,
                        bess_e_mwh=sized.bess_e_mwh * max(1.0, mg * C.SIZING_SLACK / mgs["bess"]),
                        sc_e_kwh=sized.sc_e_kwh * max(1.0, mg * C.SIZING_SLACK / mgs["sc_energy"]),
                        sc_p_max_mw=sized.sc_p_max_mw * max(1.0, mg * C.SIZING_SLACK / mgs["sc_power"]))
    return {"run": run, "probe": probe, "margins": mgs, "verify_iterations": n_verify,
            "bess_mwh": sized.bess_e_mwh, "sc_kwh": sized.sc_e_kwh, "sc_p_rating_mw": sized.sc_p_max_mw}


# ============================================================================ (a) tau sweep
def _profile():
    return generate(LoadProfileConfig())


def _blank_row(ctrl: str, tau_s: float, status: str, reasons: str, dur_s: float) -> dict:
    return {"controller": ctrl, "tau_s": tau_s, "status": status, "status_reasons": reasons,
            "profile_duration_s": dur_s}


def sweep_point(t_s, p_mw, ctrl: str, tau_s: float, sst_ramp_mw_per_s: float = C.SST_RAMP_MW_PER_S) -> dict:
    """One sized design. Never hides a failure: returns {'result': None, 'status': ...} if sizing fails."""
    base = replace(smc.HessConfig(), controller=ctrl, lpf_tau_s=tau_s, sst_ramp_mw_per_s=sst_ramp_mw_per_s)
    try:
        res = smc.size_hess(t_s, p_mw, base)
    except RuntimeError as exc:
        return {"result": None, "status": STATUS_FAILED, "reasons": str(exc)}
    converged = all(v >= C.SIZING_MARGIN - C.TOL_MARGIN for v in res["margins"].values())
    status, reasons = feasibility(res["run"]["metrics"])
    if not converged:
        status, reasons = STATUS_NOT_CONVERGED, f"{reasons}; margins {res['margins']}".strip("; ")
    return {"result": res, "status": status, "reasons": reasons}


def compute_tau_sweep(t_s=None, p_mw=None, sst_ramp_mw_per_s: float = C.SST_RAMP_MW_PER_S) -> dict:
    """{(ctrl, tau_s): sweep_point dict} for C1 and C2 over C.TAU_SWEEP_FINE_S (Regime 1: base ramp)."""
    if t_s is None:
        t_s, p_mw = _profile()
    return {(c, tau_s): sweep_point(t_s, p_mw, c, tau_s, sst_ramp_mw_per_s) for c in smc.CONTROLLERS for tau_s in C.TAU_SWEEP_FINE_S}


def sweep_row(ctrl: str, tau_s: float, pt: dict, dur_s: float) -> dict:
    if pt["result"] is None:
        return _blank_row(ctrl, tau_s, pt["status"], pt["reasons"], dur_s)
    res = {ctrl: pt["result"]}
    row = _ctrl_row(res, ctrl, dur_s)
    m, cfg = pt["result"]["run"]["metrics"], pt["result"]["run"]["cfg"]
    out = {"controller": ctrl, "tau_s": tau_s, **{k: v for k, v in row.items() if k not in ("controller", "lpf_tau_s")}}
    out["status"], out["status_reasons"] = pt["status"], pt["reasons"]
    out["sc_cycles_equiv"] = m["e_sc_throughput_kwh"] / (2.0 * cfg.sc_e_kwh)
    thr_kwh = m["e_sc_throughput_kwh"] + m["e_bess_throughput_kwh"]
    out["sc_throughput_share_frac"] = m["e_sc_throughput_kwh"] / thr_kwh      # SC vs BESS share of the storage throughput
    out["bess_throughput_share_frac"] = m["e_bess_throughput_kwh"] / thr_kwh
    out["bess_efc_run"] = m["e_bess_throughput_kwh"] / C.KWH_PER_MWH / (2.0 * cfg.bess_e_mwh)
    return out


def assert_reproduces_exp2(rows: list[dict]) -> None:
    """Rows at TAU_SWEEP_CHECK_S must equal Exp #2 C1/C2 exactly (same formatted CSV strings)."""
    ref = {r["controller"]: r for r in read_csv_rows("exp2_c1_vs_c2.csv")}
    for ctrl in smc.CONTROLLERS:
        row = next(r for r in rows if r["controller"] == ctrl and r["tau_s"] == C.TAU_SWEEP_CHECK_S)
        for col, v in ref[ctrl].items():
            if col == "lpf_tau_s":
                col_new = "tau_s"
            else:
                col_new = col
            assert col_new in row, f"{ctrl}: column {col_new} missing"
            got = results_io._fmt(row[col_new])
            assert str(got) == str(results_io._fmt(v)), f"{ctrl} tau=5 s {col}: sweep {got} != Exp#2 {v}"


# ============================================================================ (b) rows
def _eta_cols(kind: str) -> dict:
    if kind == "DC":
        return {"eta_bess_path_oneway_frac": C.BESS_ETA_CONV * C.BESS_ETA_CELL,
                "eta_sc_path_oneway_frac": C.SC_ETA_CONV * C.SC_ETA_CELL,
                "eta_bess_cell_frac": C.BESS_ETA_CELL, "eta_sc_cell_frac": C.SC_ETA_CELL,
                "eta_dcdc_bess_frac": C.BESS_ETA_CONV, "eta_dcdc_sc_frac": C.SC_ETA_CONV,
                "eta_ac_pcs_frac": NOT_APPLICABLE, "eta_mv_trafo_frac": NOT_APPLICABLE,
                "eta_sst_frac": ETA_SST_BASE_FRAC,
                "eta_bess_to_bus_oneway_frac": C.BESS_ETA_CONV * C.BESS_ETA_CELL,
                "eta_sc_to_bus_oneway_frac": C.SC_ETA_CONV * C.SC_ETA_CELL}
    pb = C.BESS_ETA_CELL * C.ETA_AC_PCS_FRAC * C.ETA_MV_TRAFO_FRAC
    ps = C.SC_ETA_CELL * C.ETA_AC_PCS_FRAC * C.ETA_MV_TRAFO_FRAC
    return {"eta_bess_path_oneway_frac": pb, "eta_sc_path_oneway_frac": ps,
            "eta_bess_cell_frac": C.BESS_ETA_CELL, "eta_sc_cell_frac": C.SC_ETA_CELL,
            "eta_dcdc_bess_frac": NOT_APPLICABLE, "eta_dcdc_sc_frac": NOT_APPLICABLE,
            "eta_ac_pcs_frac": C.ETA_AC_PCS_FRAC, "eta_mv_trafo_frac": C.ETA_MV_TRAFO_FRAC,
            "eta_sst_frac": ETA_SST_BASE_FRAC,
            "eta_bess_to_bus_oneway_frac": pb * ETA_SST_BASE_FRAC, "eta_sc_to_bus_oneway_frac": ps * ETA_SST_BASE_FRAC}


def _common(meta: dict, m: dict, dur_s: float, dt_s: float, c_dc_f: float, status: str, reasons: str) -> dict:
    row = dict(meta)
    row.update({"status": status, "status_reasons": reasons, "dt_s": dt_s, "seed": C.SEED, "c_dc_f": c_dc_f,
                "p_it_mw": C.P_IT_MW, "profile_duration_s": dur_s})
    row.update({k: m[k] for k in ("v_dc_min_v", "v_dc_max_v", "t_outside_window_s", "t_below_uvlo_s",
                                  "e_unserved_kwh", "e_chopper_kwh")})
    return row


def dc_reference_row(ctrl: str, tau_s: float, pt: dict, dur_s: float) -> dict:
    res = pt["result"]
    run = res["run"]
    m, cfg = run["metrics"], run["cfg"]
    eta_sst = ETA_SST_BASE_FRAC
    e_sst_loss_kwh = m["e_sst_kwh"] * (1.0 / eta_sst - 1.0)          # post-hoc, no feedback on dynamics
    eta_b, eta_s = C.BESS_ETA_CONV * C.BESS_ETA_CELL, C.SC_ETA_CONV * C.SC_ETA_CELL
    sys_kwh = e_sst_loss_kwh + m["e_loss_hess_kwh"]
    adj_kwh = sys_kwh + _restoration_loss_kwh(m["delta_e_bess_stored_kwh"], eta_b) \
        + _restoration_loss_kwh(m["delta_e_sc_stored_kwh"], eta_s)
    meta = {"case_id": f"DC-{ctrl}-tau{tau_s:g}", "coupling": "DC", "case": f"DC-{ctrl}", "split": ctrl,
            "lpf_tau_s": tau_s, "sst_tau_s": cfg.sst_tau_s, "sst_ramp_limited": 1,
            "sst_ramp_limit_mw_per_s": cfg.sst_ramp_mw_per_s, "grid_ramp_limit_mw_per_s": cfg.sst_ramp_mw_per_s,
            "storage_scale_frac": 1.0}
    row = _common(meta, m, dur_s, run["dt_s"], cfg.c_dc_f, pt["status"], pt["reasons"])
    row.update(_eta_cols("DC"))
    row.update({
        "sst_p_peak_mw": float(run["p_sst_w"].max() / C.W_PER_MW), "sst_ramp_max_mw_per_s": m["sst_ramp_max_mw_per_s"],
        "grid_p_peak_mw": float(run["p_sst_w"].max() / C.W_PER_MW) / eta_sst,
        "grid_ramp_max_mw_per_s": m["sst_ramp_max_mw_per_s"] / eta_sst,
        "bess_e_rated_mwh": cfg.bess_e_mwh, "bess_p_rated_mw": cfg.bess_max_c_rate * cfg.bess_e_mwh,
        "p_bess_peak_mw": m["p_bess_peak_mw"], "bess_peak_c_rate": m["bess_peak_c_rate"],
        "sc_e_rated_kwh": cfg.sc_e_kwh, "sc_p_rated_mw": cfg.sc_p_max_mw, "p_sc_peak_mw": m["p_sc_peak_mw"],
        "sizing_margin_bess": res["margins"]["bess"], "sizing_margin_sc_energy": res["margins"]["sc_energy"],
        "sizing_margin_sc_power": res["margins"]["sc_power"], "sizing_margin_required": C.SIZING_MARGIN,
        "bess_soc_min_pct": m["bess_soc_min_pct"], "bess_soc_max_pct": m["bess_soc_max_pct"],
        "bess_soc_final_pct": m["bess_soc_final_pct"], "sc_soc_min_pct": m["sc_soc_min_pct"],
        "sc_soc_max_pct": m["sc_soc_max_pct"], "sc_soc_final_pct": m["sc_soc_final_pct"],
        "e_load_served_kwh": m["e_load_served_kwh"], "e_sst_out_kwh": m["e_sst_kwh"],
        "e_grid_kwh": m["e_sst_kwh"] / eta_sst, "e_loss_sst_kwh": e_sst_loss_kwh,
        "e_loss_storage_path_kwh": m["e_loss_hess_kwh"], "e_loss_system_kwh": sys_kwh,
        "e_loss_system_adj_kwh": adj_kwh,
        "delta_e_stored_kwh": m["delta_e_stored_kwh"],
        "e_bess_throughput_kwh": m["e_bess_throughput_kwh"], "e_sc_throughput_kwh": m["e_sc_throughput_kwh"],
        "energy_balance_rel_err": run["energy_balance"]["max_rel_err"]})
    return row


def ac_row(case: str, scale_frac: float, tau_s: float, run: dict, margins_d: dict | None, status: str,
           reasons: str, dur_s: float) -> dict:
    cfg, m = run["cfg"], run["metrics"]
    meta = {"case_id": f"AC-{case}-tau{tau_s:g}-sst{cfg.sst_tau_s * C.MS_PER_S:g}ms-x{scale_frac:g}",
            "coupling": "AC", "case": f"AC-{case}", "split": "LPF", "lpf_tau_s": tau_s,
            "sst_tau_s": cfg.sst_tau_s, "sst_ramp_limited": int(cfg.sst_ramp_limited),
            "sst_ramp_limit_mw_per_s": cfg.sst_ramp_mw_per_s if cfg.sst_ramp_limited else NOT_APPLICABLE,
            "grid_ramp_limit_mw_per_s": cfg.grid_ramp_mw_per_s, "storage_scale_frac": scale_frac}
    row = _common(meta, m, dur_s, run["dt_s"], cfg.c_dc_f, status, reasons)
    row.update(_eta_cols("AC"))
    on = cfg.storage_on
    row.update({
        "sst_p_peak_mw": m["p_sst_peak_mw"], "sst_ramp_max_mw_per_s": m["sst_ramp_max_mw_per_s"],
        "grid_p_peak_mw": m["p_grid_peak_mw"], "grid_ramp_max_mw_per_s": m["grid_ramp_max_mw_per_s"],
        "bess_e_rated_mwh": cfg.bess_e_mwh if on else 0.0,
        "bess_p_rated_mw": cfg.bess_max_c_rate * cfg.bess_e_mwh if on else 0.0,
        "p_bess_peak_mw": m["p_bess_peak_mw"], "bess_peak_c_rate": m.get("bess_peak_c_rate", NOT_APPLICABLE),
        "sc_e_rated_kwh": cfg.sc_e_kwh if on else 0.0, "sc_p_rated_mw": cfg.sc_p_max_mw if on else 0.0,
        "p_sc_peak_mw": m["p_sc_peak_mw"],
        "sizing_margin_bess": margins_d["bess"] if margins_d else NOT_APPLICABLE,
        "sizing_margin_sc_energy": margins_d["sc_energy"] if margins_d else NOT_APPLICABLE,
        "sizing_margin_sc_power": margins_d["sc_power"] if margins_d else NOT_APPLICABLE,
        "sizing_margin_required": C.SIZING_MARGIN,
        "bess_soc_min_pct": m.get("bess_soc_min_pct", NOT_APPLICABLE),
        "bess_soc_max_pct": m.get("bess_soc_max_pct", NOT_APPLICABLE),
        "bess_soc_final_pct": m.get("bess_soc_final_pct", NOT_APPLICABLE),
        "sc_soc_min_pct": m.get("sc_soc_min_pct", NOT_APPLICABLE),
        "sc_soc_max_pct": m.get("sc_soc_max_pct", NOT_APPLICABLE),
        "sc_soc_final_pct": m.get("sc_soc_final_pct", NOT_APPLICABLE),
        "e_load_served_kwh": m["e_load_served_kwh"], "e_sst_out_kwh": m["e_sst_kwh"], "e_grid_kwh": m["e_grid_kwh"],
        "e_loss_sst_kwh": m["e_loss_sst_kwh"], "e_loss_storage_path_kwh": m["e_loss_storage_path_kwh"],
        "e_loss_system_kwh": m["e_loss_system_kwh"], "e_loss_system_adj_kwh": m["e_loss_system_adj_kwh"],
        "delta_e_stored_kwh": m["delta_e_stored_kwh"],
        "e_bess_throughput_kwh": m["e_bess_throughput_kwh"], "e_sc_throughput_kwh": m["e_sc_throughput_kwh"],
        "energy_balance_rel_err": run["energy_balance"]["max_rel_err"]})
    return row


def compute_ac_vs_dc(t_s, p_mw, sweep: dict) -> dict:
    """Returns {'rows': [...], 'ac_runs': {label: (run, margins, status)}, 'dc_points': {...}}."""
    dur_s = duration_s(t_s)
    rows, ac_runs, dc_points = [], {}, {}
    for ctrl in smc.CONTROLLERS:
        for tau_s in C.AC_LPF_TAU_CANDIDATES_S:
            pt = sweep[(ctrl, tau_s)]
            dc_points[(ctrl, tau_s)] = pt
            rows.append(dc_reference_row(ctrl, tau_s, pt, dur_s))

    def run_case_ii(tau_s: float, sst_tau_s: float):
        base = AcConfig(sst_ramp_limited=False, lpf_tau_s=tau_s, sst_tau_s=sst_tau_s)
        sz = size_ac(t_s, p_mw, base)
        run = sz["run"]
        status, reasons = feasibility(run["metrics"])
        if not all(v >= C.SIZING_MARGIN - C.TOL_MARGIN for v in sz["margins"].values()):
            status, reasons = STATUS_NOT_CONVERGED, reasons
        ac_runs[("ii", tau_s, sst_tau_s, 1.0)] = (run, sz["margins"], status)
        rows.append(ac_row("ii", 1.0, tau_s, run, sz["margins"], status, reasons, dur_s))
        return sz

    # case (ii): SST ramp limit relaxed; LPF split at the DC tau* candidates, base SST lag
    designs = {}
    for tau_s in C.AC_LPF_TAU_CANDIDATES_S:
        designs[tau_s] = run_case_ii(tau_s, C.SST_TAU_S)
    # case (ii): faster SST lag variants at the reference tau
    for sst_tau_s in C.AC_SST_TAU_VARIANTS_S:
        run_case_ii(C.LPF_TAU_S, sst_tau_s)
    # case (i): SST keeps the ramp limit; storage = scale x case-(ii) design at the reference tau
    ref = designs[C.LPF_TAU_S]["run"]["cfg"]
    for scale_frac in C.AC_CASE_I_STORAGE_SCALE_FRAC:
        cfg = AcConfig(sst_ramp_limited=True, lpf_tau_s=C.LPF_TAU_S, storage_on=scale_frac > 0,
                       bess_e_mwh=ref.bess_e_mwh * scale_frac, sc_e_kwh=ref.sc_e_kwh * scale_frac,
                       sc_p_max_mw=ref.sc_p_max_mw * scale_frac)
        run = simulate_ac(t_s, p_mw, cfg)
        status, reasons = feasibility(run["metrics"])
        mg = margins_ac(run) if cfg.storage_on and run["metrics"]["p_sc_peak_mw"] > 0 else None
        ac_runs[("i", C.LPF_TAU_S, C.SST_TAU_S, scale_frac)] = (run, mg, status)
        rows.append(ac_row("i", scale_frac, C.LPF_TAU_S, run, mg, status, reasons, dur_s))

    # extra system losses vs the DC reference at the same tau (equal-end-state basis, post-hoc SST loss on DC)
    dc_adj = {(r["split"], r["lpf_tau_s"]): r["e_loss_system_adj_kwh"] for r in rows if r["coupling"] == "DC"}
    dc_raw = {(r["split"], r["lpf_tau_s"]): r["e_loss_system_kwh"] for r in rows if r["coupling"] == "DC"}
    for r in rows:
        for ctrl in smc.CONTROLLERS:
            key = (ctrl, r["lpf_tau_s"])
            r[f"e_loss_extra_vs_dc_{ctrl.lower()}_kwh"] = r["e_loss_system_kwh"] - dc_raw[key]
            r[f"e_loss_adj_extra_vs_dc_{ctrl.lower()}_kwh"] = r["e_loss_system_adj_kwh"] - dc_adj[key]
    return {"rows": rows, "ac_runs": ac_runs, "dc_points": dc_points}


# ============================================================================ main
def sweep_rows(sweep: dict, dur_s: float) -> list[dict]:
    rows = [sweep_row(c, tau_s, sweep[(c, tau_s)], dur_s) for c in smc.CONTROLLERS for tau_s in C.TAU_SWEEP_FINE_S]
    keys = next(r for r in rows if "v_dc_min_v" in r).keys()
    return [{k: r.get(k, NOT_APPLICABLE) for k in keys} for r in rows]


# ---------------------------------------------------------------- periodic (back-to-back) feasibility
def tile_profile(t_s, p_mw, n_periods: int):
    """Repeat the profile back-to-back (the 300001-sample profile is closed; its last sample is dropped)."""
    n_per = len(t_s) - 1
    dt_s = float(t_s[1] - t_s[0])
    return np.arange(n_per * n_periods) * dt_s, np.tile(np.asarray(p_mw)[:n_per], n_periods)


def period_energy_kwh(run: dict, n_periods: int):
    """Stored internal energy [kWh] of BESS and SC at the start (k = 0) and at the end of every period."""
    n_per = len(run["v_dc_v"]) // n_periods
    idx = [k * n_per for k in range(n_periods + 1)]
    e_b_j = np.append(run["e_bess_j"], run["e_bess_end_j"])[idx]
    e_s_j = np.append(run["e_sc_j"], run["e_sc_end_j"])[idx]
    return e_b_j / C.J_PER_KWH, e_s_j / C.J_PER_KWH


def period_series(run: dict, n_periods: int) -> dict:
    """Per-period series of a back-to-back run: stored energy at period ends [kWh] and the per-period sizing needs
    (same definitions as smart_controller.margins, but one value per period; deviations are w.r.t. the initial rest)."""
    cfg = run["cfg"]
    n_per = len(run["v_dc_v"]) // n_periods
    e_b_j = np.append(run["e_bess_j"], run["e_bess_end_j"])
    e_s_j = np.append(run["e_sc_j"], run["e_sc_end_j"])
    sl = lambda k: slice(k * n_per, (k + 1) * n_per + 1)  # noqa: E731
    dev_b_kwh = np.array([np.abs(e_b_j[sl(k)] - e_b_j[0]).max() for k in range(n_periods)]) / C.J_PER_KWH
    dev_s_kwh = np.array([np.abs(e_s_j[sl(k)] - e_s_j[0]).max() for k in range(n_periods)]) / C.J_PER_KWH
    p_b_mw = np.abs(run["p_bess_w"]).reshape(n_periods, n_per).max(axis=1) / C.W_PER_MW
    p_s_mw = np.abs(run["p_sc_w"]).reshape(n_periods, n_per).max(axis=1) / C.W_PER_MW
    half_b = min(cfg.bess_soc0_frac - cfg.bess_soc_min_frac, cfg.bess_soc_max_frac - cfg.bess_soc0_frac)
    win_s = min(cfg.sc_soc0_frac - cfg.sc_soc_min_frac, cfg.sc_soc_max_frac - cfg.sc_soc0_frac)
    return {"n_per": n_per, "e_bess_kwh": e_b_j[::n_per] / C.J_PER_KWH, "e_sc_kwh": e_s_j[::n_per] / C.J_PER_KWH,
            "need": {"bess": np.maximum(p_b_mw / cfg.bess_max_c_rate, dev_b_kwh / C.KWH_PER_MWH / half_b),   # MWh
                     "sc_energy": dev_s_kwh / win_s, "sc_power": p_s_mw}}                                     # kWh, MW


def _geom_tail(x_signed: np.ndarray, floor: float):
    """(contracting_ok, ratio r, signed extrapolated remaining offset sum_{j>=1} x_n r^j) from the last increments.
    Increments below `floor` count as zero (converged); otherwise r = (|x_n|/|x_(n-w)|)^(1/w) must be < 1."""
    w = C.PERIODIC_RATIO_WINDOW
    if len(x_signed) <= w:
        return False, float("nan"), float("nan")
    x_n = abs(x_signed[-1])
    if x_n <= floor:
        return True, 0.0, 0.0
    x_0 = abs(x_signed[-1 - w])
    if x_0 <= floor:
        return False, float("inf"), float("nan")
    r = (x_n / x_0) ** (1.0 / w)
    if r >= 1.0:
        return False, r, float("nan")
    return True, r, float(x_signed[-1] * r / (1.0 - r))


def _criteria(S: dict, rating: dict, tol_kwh: dict, n: int) -> dict:
    """Convergence tests on the first n periods of the series S."""
    out = {"ok": True, "reason": []}
    for key, e_kwh in (("bess", S["e_bess_kwh"]), ("sc", S["e_sc_kwh"])):
        drift = np.diff(e_kwh[:n + 1])
        ok, r, tail = _geom_tail(drift, C.PERIODIC_FLOOR_FRAC * tol_kwh[key])
        ok = ok and abs(tail) < tol_kwh[key]
        out.update({f"r_{key}": r, f"tail_{key}_kwh": tail, f"drift_{key}_kwh": float(drift[-1])})
        if not ok:
            out["ok"] = False
            out["reason"].append(f"{key.upper()} drift {drift[-1]:.3g} kWh/period, r={r:.3g}, tail={tail:.3g} kWh")
    margins_eff, r_need = {}, 0.0
    for key, need in S["need"].items():
        need = need[:n]
        m_run = float(need.max())
        ok, r, tail = _geom_tail(np.diff(need), C.PERIODIC_FLOOR_FRAC * C.PERIODIC_PEAK_TOL_FRAC * m_run)
        need_inf = need[-1] + (tail if ok else 0.0)
        ok = ok and (max(m_run, need_inf) - m_run) <= C.PERIODIC_PEAK_TOL_FRAC * m_run
        need_eff = max(m_run, need[-1] + C.PERIODIC_TAIL_SAFETY * (tail if tail == tail else 0.0))
        margins_eff[key] = rating[key] / need_eff
        r_need = max(r_need, r if r == r else float("inf"))
        if not ok:
            out["ok"] = False
            out["reason"].append(f"need[{key}] r={r:.3g}")
    out.update(margins_eff=margins_eff, r_need=r_need)
    return out


def convergence(run: dict, n_periods: int) -> dict:
    """Limit-cycle test with geometric extrapolation. Converged iff (i) the per-period change of stored energy of BESS and
    SC is contracting (r < 1, r from the last PERIODIC_RATIO_WINDOW periods) and the extrapolated remaining offset
    |d_n r/(1-r)| < PERIODIC_DRIFT_TOL_FRAC x usable window, and (ii) the same for the per-period sizing needs (BESS MWh,
    SC kWh, SC MW): extrapolated remaining growth < PERIODIC_PEAK_TOL_FRAC x need. `margins_eff` = rating / (need +
    PERIODIC_TAIL_SAFETY x extrapolated growth) is the margin that holds for arbitrarily many further periods."""
    cfg = run["cfg"]
    S = period_series(run, n_periods)
    rating = {"bess": cfg.bess_e_mwh, "sc_energy": cfg.sc_e_kwh, "sc_power": cfg.sc_p_max_mw}
    tol = {"bess": C.PERIODIC_DRIFT_TOL_FRAC * (cfg.bess_soc_max_frac - cfg.bess_soc_min_frac) * cfg.bess_e_mwh * C.KWH_PER_MWH,
           "sc": C.PERIODIC_DRIFT_TOL_FRAC * (cfg.sc_soc_max_frac - cfg.sc_soc_min_frac) * cfg.sc_e_kwh}
    c = _criteria(S, rating, tol, n_periods)
    first = next((k for k in range(C.PERIODIC_RATIO_WINDOW + 2, n_periods + 1) if _criteria(S, rating, tol, k)["ok"]), None)
    return {"converged": bool(c["ok"]), "n_converge": first if c["ok"] else None, "reason": "; ".join(c["reason"]),
            "drift_bess_kwh": c["drift_bess_kwh"], "drift_sc_kwh": c["drift_sc_kwh"],
            "r_bess": c["r_bess"], "r_sc": c["r_sc"], "r_need": c["r_need"],
            "tail_bess_kwh": c["tail_bess_kwh"], "tail_sc_kwh": c["tail_sc_kwh"],
            "tol_bess_kwh": float(tol["bess"]), "tol_sc_kwh": float(tol["sc"]), "margins_eff": c["margins_eff"]}


def repeat_metrics(run: dict, n_periods: int) -> dict:
    """Per-period worst-case numbers and steady-state (last period) numbers of a back-to-back run."""
    dt_s = run["dt_s"]
    n_per = len(run["v_dc_v"]) // n_periods
    last = slice((n_periods - 1) * n_per, n_periods * n_per)
    e_b_kwh, e_s_kwh = period_energy_kwh(run, n_periods)
    e_s_all = np.append(run["e_sc_j"], run["e_sc_end_j"])
    e_b_all = np.append(run["e_bess_j"], run["e_bess_end_j"])
    soc_s = e_s_all / run["e_sc_rated_j"] * C.PCT
    soc_b = e_b_all / run["e_bess_rated_j"] * C.PCT
    kwh = lambda a_w: float(np.sum(a_w[last]) * dt_s / C.J_PER_KWH)  # noqa: E731
    loss_w = (run["p_loss_bess_conv_w"] + run["p_loss_bess_cell_w"] + run["p_loss_sc_conv_w"] + run["p_loss_sc_cell_w"])
    d_tot = float((e_b_kwh[-1] + e_s_kwh[-1]) - (e_b_kwh[-2] + e_s_kwh[-2])) if n_periods > 1 else 0.0
    return {"n_repeat_periods": n_periods,
            "repeat_v_dc_min_worst_v": float(run["v_dc_v"].min()), "repeat_v_dc_max_worst_v": float(run["v_dc_v"].max()),
            "repeat_sc_soc_min_worst_pct": float(soc_s.min()), "repeat_sc_soc_max_worst_pct": float(soc_s.max()),
            "repeat_bess_soc_min_worst_pct": float(soc_b.min()), "repeat_bess_soc_max_worst_pct": float(soc_b.max()),
            "repeat_e_chopper_kwh": float(run["p_chop_w"].sum() * dt_s / C.J_PER_KWH),
            "repeat_e_unserved_kwh": float((run["p_load_dem_w"] - run["p_load_w"]).sum() * dt_s / C.J_PER_KWH),
            "periodic_drift_kwh_per_period": d_tot,
            "periodic_sc_drift_kwh_per_period": float(e_s_kwh[-1] - e_s_kwh[-2]) if n_periods > 1 else 0.0,
            "periodic_bess_drift_kwh_per_period": float(e_b_kwh[-1] - e_b_kwh[-2]) if n_periods > 1 else 0.0,
            "e_bess_throughput_ss_kwh": kwh(np.abs(run["p_bess_w"])), "e_sc_throughput_ss_kwh": kwh(np.abs(run["p_sc_w"])),
            "e_loss_hess_ss_kwh": kwh(loss_w),
            "e_cross_ss_kwh": smc.cross_charging_j(run["p_bess_w"][last], run["p_sc_w"][last], dt_s) / C.J_PER_KWH,
            "delta_e_stored_ss_kwh": d_tot,
            "period_duration_ss_s": n_per * dt_s,        # n*dt of the period actually integrated (annualise SS columns with this)
            **{f"{k}_ss": v for k, v in results_io.efc_info(
                float(np.sum(np.abs(run["p_bess_w"][last])) * dt_s / C.J_PER_MWH), run["cfg"].bess_e_mwh, n_per * dt_s).items()}}


def repeat_status(m: dict) -> tuple[str, str]:
    """Feasibility of a back-to-back run, with the repeat-specific reason."""
    status, reasons = feasibility(m)
    if status == "FEASIBLE":
        return status, reasons
    chop = m["e_chopper_kwh"] > C.TOL_STATUS_KWH
    uvlo = m["v_dc_min_v"] < C.V_UVLO_V or m["e_unserved_kwh"] > C.TOL_STATUS_KWH or m["t_outside_window_s"] > 0
    why = []
    if uvlo:
        why.append("UVLO / SoC drift")
    if chop:
        why.append("chopper in normal operation")
    return f"INFEASIBLE (repeated operation: {' + '.join(why)})", f"repeated operation: {reasons}"


def converge_run(t_s, p_mw, cfg, n_start: int = C.N_PERIODIC_START):
    """Back-to-back run of a fixed design, doubling the number of periods until the limit cycle is reached (or the
    cap, or an infeasibility). Returns (run | None, n_periods, convergence dict | None, message)."""
    n = n_start
    while True:
        tt_s, pp_mw = tile_profile(t_s, p_mw, n)
        try:
            run = smc.simulate(tt_s, pp_mw, cfg)
        except RuntimeError as exc:
            return None, n, None, str(exc)
        conv = convergence(run, n)
        if repeat_status(run["metrics"])[0] != "FEASIBLE" or conv["converged"] or n >= C.N_PERIODIC_MAX:
            return run, n, conv, ""
        del run
        n = min(2 * n, C.N_PERIODIC_MAX)


def periodic_point(t_s, p_mw, ctrl: str, tau_s: float, sst_ramp_mw_per_s: float) -> dict:
    """Initial sizing on N_REPEAT_PERIODS back-to-back periods, then the margin rule (+10 %, same slack rule as
    size_hess) re-applied on the converged limit-cycle run (worst period over the whole run). Status:
    UVLO / chopper in repeated operation, or 'non-periodic SoC drift' if no limit cycle within N_PERIODIC_MAX periods."""
    single = sweep_point(t_s, p_mw, ctrl, tau_s, sst_ramp_mw_per_s)       # single-period sizing, for comparison only
    base = replace(smc.HessConfig(), controller=ctrl, lpf_tau_s=tau_s, sst_ramp_mw_per_s=sst_ramp_mw_per_s)
    tt_s, pp_mw = tile_profile(t_s, p_mw, C.N_REPEAT_PERIODS)
    try:
        res = smc.size_hess(tt_s, pp_mw, base)
    except RuntimeError as exc:
        return {"result": None, "status": STATUS_FAILED, "reasons": f"repeated operation: {exc}", "single": single}
    cfg, mg = res["run"]["cfg"], base.sizing_margin_ratio
    del res["run"], res["probe"]
    run, n, conv, msg, mgs = None, C.N_PERIODIC_START, None, "", None
    for _ in range(40):
        run, n, conv, msg = converge_run(t_s, p_mw, cfg, n)
        if run is None or repeat_status(run["metrics"])[0] != "FEASIBLE" or not conv["converged"]:
            break
        mgs = conv["margins_eff"]
        if all(v >= mg for v in mgs.values()):
            break
        cfg = replace(cfg, bess_e_mwh=cfg.bess_e_mwh * max(1.0, mg * C.SIZING_SLACK / mgs["bess"]),
                      sc_e_kwh=cfg.sc_e_kwh * max(1.0, mg * C.SIZING_SLACK / mgs["sc_energy"]),
                      sc_p_max_mw=cfg.sc_p_max_mw * max(1.0, mg * C.SIZING_SLACK / mgs["sc_power"]))
        del run
    rm: dict = {}
    if run is None:
        status, reasons = "INFEASIBLE (repeated operation: UVLO / SoC drift)", f"repeated operation: {msg}"
        mgs = res["margins"]
    else:
        status, reasons = repeat_status(run["metrics"])
        mgs = smc.margins(run)
        rm = repeat_metrics(run, n)
        rm.update(periods_to_converge=conv["n_converge"] if conv["n_converge"] is not None else NOT_APPLICABLE,
                  periodic_converged=int(conv["converged"]), periodic_drift_tol_bess_kwh=conv["tol_bess_kwh"],
                  periodic_drift_tol_sc_kwh=conv["tol_sc_kwh"], decay_ratio_bess_drift=conv["r_bess"],
                  decay_ratio_sc_drift=conv["r_sc"], decay_ratio_need_max=conv["r_need"],
                  periodic_tail_bess_kwh=conv["tail_bess_kwh"], periodic_tail_sc_kwh=conv["tail_sc_kwh"],
                  sizing_margin_tail_adjusted_min=min(conv["margins_eff"].values()))
        if status == "FEASIBLE" and not conv["converged"]:
            status = "INFEASIBLE (repeated operation: non-periodic SoC drift)"
            reasons = f"repeated operation: no limit cycle within {n} periods ({conv['reason']})"
    run_1 = smc.simulate(t_s, p_mw, cfg)                                   # single period from rest, same ratings
    if status == "FEASIBLE" and feasibility(run_1["metrics"])[0] != "FEASIBLE":
        status, reasons = feasibility(run_1["metrics"])
    if status == "FEASIBLE" and not all(v >= C.SIZING_MARGIN - C.TOL_MARGIN for v in mgs.values()):
        status, reasons = STATUS_NOT_CONVERGED, f"margins {mgs}"
    result = dict(res, run=run_1, margins=mgs, bess_mwh=cfg.bess_e_mwh, sc_kwh=cfg.sc_e_kwh, sc_p_rating_mw=cfg.sc_p_max_mw)
    sp = single["result"]
    rm["single_period_bess_e_mwh"] = sp["bess_mwh"] if sp else NOT_APPLICABLE
    rm["single_period_sc_e_kwh"] = sp["sc_kwh"] if sp else NOT_APPLICABLE
    rm["resized_vs_single_period"] = int(sp is None or abs(cfg.bess_e_mwh / sp["bess_mwh"] - 1) > 1e-6
                                         or abs(cfg.sc_e_kwh / sp["sc_kwh"] - 1) > 1e-6
                                         or abs(cfg.sc_p_max_mw / sp["sc_p_rating_mw"] - 1) > 1e-6)
    return {"result": result, "status": status, "reasons": reasons, "repeat": rm, "single": single}


def periodic_row(ctrl: str, tau_s: float, pt: dict, dur_s: float) -> dict:
    row = sweep_row(ctrl, tau_s, pt, dur_s)
    row.update(pt.get("repeat", {}))
    return row


def _write_periodic_sweep(csv_name: str, sst_ramp_mw_per_s: float):
    t_s, p_mw = _profile()
    dur_s = duration_s(t_s)
    rows = [periodic_row(c, tau_s, periodic_point(t_s, p_mw, c, tau_s, sst_ramp_mw_per_s), dur_s)
            for c in smc.CONTROLLERS for tau_s in C.TAU_SWEEP_FINE_S]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    rows = [{k: r.get(k, NOT_APPLICABLE) for k in keys} for r in rows]
    print(f"CSV: {results_io.write_csv(csv_name, rows)}")
    return rows


def main_regime1():
    """Regime 1 (base ramp) periodic sweep -> exp3_tau_sweep_c1_c2.csv (same method as Regime 2)."""
    return _write_periodic_sweep(C.TAU_SWEEP_REGIME1_CSV, C.SST_RAMP_MW_PER_S)


def main_regime2():
    """Regime 2 (slower ramp) periodic sweep -> exp3_tau_sweep_0p1mws.csv."""
    return _write_periodic_sweep(C.TAU_SWEEP_REGIME2_CSV, C.SST_RAMP_REGIME2_MW_PER_S)


def main():
    """AC-vs-DC physics check. Its DC reference rows use the SINGLE-period sizing (compute_tau_sweep), exactly as before;
    the periodic sweeps are written by --regime1 / --regime2."""
    t_s, p_mw = _profile()
    sweep = compute_tau_sweep(t_s, p_mw)
    ac = compute_ac_vs_dc(t_s, p_mw, sweep)
    print(f"CSV: {results_io.write_csv('exp3_ac_vs_dc_physics.csv', ac['rows'])}")
    return sweep, ac


if __name__ == "__main__":
    if "--regime1" in sys.argv:
        main_regime1()
    elif "--regime2" in sys.argv:
        main_regime2()
    else:
        main()
