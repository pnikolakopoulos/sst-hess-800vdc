"""Experiment #4 techno-economics (econ-modeler): ramp-rate sweep (4A), workloads (4B), N+1 SC capex (4C), Dual-Use co-optimisation (4D).

Reads ONLY results/exp4_*.csv, results/exp3_tau_sweep_*.csv / exp3_tco_tau_sweep*.csv (audited, check only) and src/config.py.
No physics is re-run. The Exp #3 engine (run_experiment3_econ.py) is imported and reused unchanged: Design, tco(), annuity, replacement
logic, duty factors, pick_index (RULE_DECISION = smallest tau within TAU_DECISION_TOL_FRAC of the grid minimum).
Status: PROVISIONAL until physics-auditor returns PASS.

Outputs (units in headers; money = real 2026 EUR, t = 0 at COD 2029, annual flows t = 1..15, DF = (1+WACC)^-t):
    results/exp4_ramp_workload_tco.csv      4A (ramp x ctrl x tau x case) + 4B (profile) + 4B_mix (Exp #3 Base duty mix), HESS basis
    results/exp4_dual_use_coopt.csv         4D Zero-Capex and Co-Optimized BESS sweep
    results/exp4_resilience_nplus1_capex.csv  4C optional: CAPEX of the extra SC fraction of the N+1 designs

CONVENTIONS
 1. 4A: sens_case = base | duty_low | duty_high (Exp #3 duty stress factors 0.4275 / 0.155 / 0.75, Base prices) and cost_low | cost_high
    (Base duty; LFP rack, augmentation, learning, SC modules, DC/DC BESS and SC all at their low / high price case; lives unchanged).
 2. 4B: every profile is priced AS IF IT RAN 100 % OF THE YEAR (duty factor 1.0: annual quantity = period quantity x 8760 x 3600 / 300 s).
    Sens cases base | cost_low | cost_high. 4B_mix reconstructs the Exp #3 duty mix with the SIMULATED profiles:
    weight = time share x mode stress (config.DUTY_*), sync_training -> sync_training_baseline, async_finetuning -> async_4x5mw,
    inference -> inference, idle -> 0. One design per (controller, tau) must serve every workload: ratings = max over the three
    profiles; INFEASIBLE if any profile is INFEASIBLE at that (controller, tau). Because the Exp #3 stress factors were proxies for
    'smoother workloads' and are applied here on top of really simulated (smoother) profiles, the mix is a reconstruction, not a replacement.
 3. INFEASIBLE rows are carried with tco = 'n/a' and the status reason; they never enter the tau* selection and are never priced.
 4. tau* = RULE_DECISION on the FEASIBLE taus of the 10-point Exp #4 grid, per (ramp | profile, controller, sens_case); the
    grid minimum is flagged too. 0.1 / 0.5 MW/s rows re-use the audited Exp #3 periodic sweeps (source column of the Exp #4 CSVs).
 5. 4D Dual-Use: see the block comment above run_dual_use().
"""
from __future__ import annotations

import copy
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import results_io  # noqa: E402
import run_experiment3_econ as E3  # noqa: E402
from run_experiment import read_csv_rows  # noqa: E402

RES = results_io.RESULTS
NA = "n/a"
CTRLS = ("C1", "C2")
FEAS = "FEASIBLE"
TOL_CHECK = 1e-9
PROFILE_ORDER = ("sync_training_baseline", "async_4x5mw", "inference")
MIX_MAP = {"sync_training": "sync_training_baseline", "async_finetuning": "async_4x5mw", "inference": "inference"}
BASE_CASES_COST = {k: "base" for k in ("rack", "aug", "lr", "sc", "dcdc_b", "dcdc_s")}


def f(x):
    return float(x)


# ============================================================================ parameter sets
def params_for(sens_case: str, duty_frac_override: float | None = None) -> dict:
    """Base_params of Exp #3 with the 4A / 4B sensitivity applied."""
    if sens_case in ("cost_low", "cost_high"):
        lvl = sens_case.split("_")[1]
        P = E3.base_params({k: lvl for k in BASE_CASES_COST})
    else:
        P = E3.base_params()
    if sens_case in ("duty_low", "duty_high"):
        P = E3.duty_params(sens_case.split("_")[1], P)
    if duty_frac_override is not None:
        P = E3.with_param(P, "duty_frac", duty_frac_override)
    return P


def row_costs(t: dict, d: E3.Design) -> dict:
    """Flatten tco() output: CAPEX split energy (cells, EUR/kWh) vs power (DC/DC, EUR/kW), BESS vs SC, O&M, losses."""
    kw = E3.P_IT_KW
    cap_e = t["capex_bess_cells_eur"] + t["capex_sc_cells_eur"]
    cap_p = t["capex_bess_dcdc_eur"] + t["capex_sc_dcdc_eur"]
    o = dict(
        capex_eur=cap_e + cap_p, capex_energy_part_eur=cap_e, capex_power_part_eur=cap_p,
        capex_bess_energy_eur=t["capex_bess_cells_eur"], capex_bess_power_eur=t["capex_bess_dcdc_eur"],
        capex_sc_energy_eur=t["capex_sc_cells_eur"], capex_sc_power_eur=t["capex_sc_dcdc_eur"],
        pv_lfp_augmentation_eur=t["pv_lfp_augmentation_eur"], pv_sc_replacement_eur=t["pv_sc_replacement_eur"],
        pv_residual_credit_eur=t["pv_residual_credit_eur"], pv_fixed_om_eur=t["pv_fixed_om_eur"],
        pv_losses_opex_eur=t["pv_losses_opex_eur"], tco_eur=t["tco_total_eur"],
        tco_eur_per_kw_it=t["tco_total_eur"] / kw, capex_eur_per_kw_it=(cap_e + cap_p) / kw,
        efc_per_yr=t["efc_per_yr"], lfp_life_years=t["lfp_life_years"], n_lfp_augmentations_count=t["n_lfp_augmentations_count"],
        sc_cycles_per_yr=t["sc_cycles_per_yr"], sc_life_years=t["sc_life_years"], n_sc_replacements_count=t["n_sc_replacements_count"],
        e_loss_year_mwh=t["loss_year_mwh"], e_bess_throughput_year_mwh=t["thr_b_year_mwh"],
        bess_e_rated_mwh=d.e_b_mwh, bess_p_rated_mw=d.p_b_kw / C.KW_PER_MW, sc_e_rated_kwh=d.e_sc_kwh,
        sc_p_rated_mw=d.p_sc_kw / C.KW_PER_MW)
    return o


NA_KEYS = ("capex_eur", "capex_energy_part_eur", "capex_power_part_eur", "capex_bess_energy_eur", "capex_bess_power_eur",
           "capex_sc_energy_eur", "capex_sc_power_eur", "pv_lfp_augmentation_eur", "pv_sc_replacement_eur", "pv_residual_credit_eur",
           "pv_fixed_om_eur", "pv_losses_opex_eur", "tco_eur", "tco_eur_per_kw_it", "capex_eur_per_kw_it", "efc_per_yr",
           "lfp_life_years", "n_lfp_augmentations_count", "sc_cycles_per_yr", "sc_life_years", "n_sc_replacements_count",
           "e_loss_year_mwh", "e_bess_throughput_year_mwh")
RATING_KEYS = ("bess_e_rated_mwh", "bess_p_rated_mw", "sc_e_rated_kwh", "sc_p_rated_mw")


# ============================================================================ loading
def load_rows(csv_name: str) -> list:
    return read_csv_rows(os.path.join(RES, csv_name))


def make_design(r: dict) -> E3.Design:
    return E3.Design(f'{r["controller"]}-tau{r["tau_s"]}', "DC", r["controller"], f(r["tau_s"]), r, status=r["status"])


def is_feasible(r: dict) -> bool:
    return str(r["status"]).strip() == FEAS


def reason_of(r: dict) -> str:
    s = str(r.get("status_reasons", "") or "").strip()
    return s if s else str(r["status"])


# ============================================================================ tau selection + row assembly
def tau_flags(taus_s, tco_vals):
    """taus_s ascending (FEASIBLE only). Returns idx of decision rule and global min."""
    return E3.pick_index(tco_vals, E3.RULE_DECISION), E3.pick_index(tco_vals, E3.RULE_GLOBAL)


def build_group_rows(experiment, group_key, group_cols, rows_by_ctrl_tau, sens_cases, price_fn, note_fn, design_fn=None):
    """rows_by_ctrl_tau[(ctrl, tau)] = raw CSV row (or prebuilt dict {'design':..., 'status':..., 'reason':...}).
    For every sens_case and controller: price all FEASIBLE taus, select tau*, emit rows (INFEASIBLE carried with n/a)."""
    out = []
    taus_all = sorted({k[1] for k in rows_by_ctrl_tau})
    for sc in sens_cases:
        P = price_fn(sc)
        for ctrl in CTRLS:
            feas = [t for t in taus_all if rows_by_ctrl_tau[(ctrl, t)]["feasible"]]
            tc = {t: E3.tco(rows_by_ctrl_tau[(ctrl, t)]["design"], P, "hess") for t in feas}
            vals = [tc[t]["tco_total_eur"] for t in feas]
            i_dec, i_min = tau_flags(feas, vals) if feas else (None, None)
            vmin = vals[i_min] if feas else None
            for t in taus_all:
                rec = rows_by_ctrl_tau[(ctrl, t)]
                row = dict(experiment=experiment, **group_cols, controller=ctrl, tau_s=t, sens_case=sc,
                           duty_frac_ref=P["duty_frac"], status=rec["status"], status_reason=rec["reason"])
                if not rec["feasible"]:
                    row.update({k: NA for k in NA_KEYS})
                    d = rec.get("design")
                    row.update({k: (rec["ratings"][k] if rec.get("ratings") else NA) for k in RATING_KEYS})
                    row.update(is_tau_star_decision_flag=0, is_tau_global_min_flag=0, tco_above_min_pct=NA,
                               note=note_fn(sc, False))
                    out.append(row)
                    continue
                k = feas.index(t)
                row.update(row_costs(tc[t], rec["design"]))
                row.update(is_tau_star_decision_flag=int(k == i_dec), is_tau_global_min_flag=int(k == i_min),
                           tco_above_min_pct=(vals[k] / vmin - 1.0) * C.PCT, note=note_fn(sc, k == i_dec))
                out.append(row)
    return out


def simple_rec(r):
    if is_feasible(r):
        return dict(feasible=True, status=FEAS, reason="", design=make_design(r))
    return dict(feasible=False, status=str(r["status"]), reason=reason_of(r), design=None,
                ratings={"bess_e_rated_mwh": f(r["bess_e_rated_mwh"]), "bess_p_rated_mw": f(r["bess_p_rated_mw"]),
                         "sc_e_rated_kwh": f(r["sc_e_rated_kwh"]), "sc_p_rated_mw": f(r["sc_p_rated_mw"])})


# ============================================================================ 4A
def run_4a(rows):
    out = []
    ramps = sorted({f(r["ramp_mw_per_s"]) for r in rows})
    assert tuple(ramps) == tuple(sorted(C.RAMP_SWEEP_MW_PER_S))
    for ramp in ramps:
        rbc = {}
        for r in rows:
            if f(r["ramp_mw_per_s"]) == ramp:
                rbc[(r["controller"], f(r["tau_s"]))] = simple_rec(r)
        assert len(rbc) == 2 * len(C.TAU_SWEEP_EXP4_S)
        out += build_group_rows(
            "4A_ramp", ramp, dict(group_id=f"ramp_{ramp:g}_mw_per_s", ramp_mw_per_s=ramp, profile=NA), rbc,
            ("base", "duty_low", "duty_high", "cost_low", "cost_high"), params_for,
            lambda sc, star: ("tau* = decision rule (smallest tau within 2 % of grid min), not an optimum; " if star else "")
            + "periodic sizing +10 %, Base duty mix factor unless sens_case says otherwise; HESS basis (storage-path losses only)")
    return out


# ============================================================================ 4B
def run_4b(rows):
    out = []
    profiles = [p for p in PROFILE_ORDER if any(r["profile"] == p for r in rows)]
    assert tuple(profiles) == PROFILE_ORDER
    byp = {}
    for p in profiles:
        byp[p] = {(r["controller"], f(r["tau_s"])): simple_rec(r) for r in rows if r["profile"] == p}
        assert all(f(r["ramp_mw_per_s"]) == 0.5 for r in rows if r["profile"] == p)
        out += build_group_rows(
            "4B_profile", p, dict(group_id=p, ramp_mw_per_s=0.5, profile=p), byp[p], ("base", "cost_low", "cost_high"),
            lambda sc: params_for(sc, duty_frac_override=1.0),
            lambda sc, star: ("tau* = decision rule; " if star else "") + "PRICED AS IF THE PROFILE RAN 100 % OF THE YEAR (duty factor 1.0); "
            "profile-specific load statistics in exp4_workloads.csv; HESS basis")
    # ---- mix (Exp #3 duty mix reconstructed with the simulated profiles)
    for duty_case in C.DUTY_CASES:
        mixrec = {}
        mix = C.DUTY_TIME_MIX_FRAC[duty_case]
        wts = {pn: mix[m] * C.DUTY_STRESS_FRAC_PER_MODE[m] for m, pn in MIX_MAP.items()}
        for key in byp[PROFILE_ORDER[0]]:
            recs = {p: byp[p][key] for p in PROFILE_ORDER}
            if not all(rc["feasible"] for rc in recs.values()):
                bad = [f"{p}: {rc['reason']}" for p, rc in recs.items() if not rc["feasible"]]
                mixrec[key] = dict(feasible=False, status="INFEASIBLE (mix: " + "; ".join(p.split(":")[0] for p in bad) + ")",
                                   reason=" | ".join(bad), design=None, ratings=None)
                continue
            mixrec[key] = dict(feasible=True, status=FEAS, reason="", design=mix_design(recs, wts))
        out += build_group_rows(
            "4B_mix", f"mix_{duty_case}", dict(group_id=f"exp3_duty_mix_{duty_case}", ramp_mw_per_s=0.5, profile="mix:" + duty_case),
            mixrec, ("base",),
            lambda sc, dc=duty_case: params_for("base", duty_frac_override=1.0),
            lambda sc, star, dc=duty_case: ("tau* = decision rule; " if star else "")
            + f"Exp #3 {dc} duty mix reconstructed with simulated profiles: weights = share x stress "
            + "(sync->sync_training_baseline, async_finetuning->async_4x5mw, inference->inference, idle 0); ratings = max over profiles; "
            "duty_frac_ref 1.0 because the weights are inside the run quantities; HESS basis")
    return out


def mix_design(recs, wts):
    """One design serving all workloads: ratings = max, annual quantities = sum_w weight x (profile quantity per second) x 300 s."""
    ds = {p: rc["design"] for p, rc in recs.items()}
    ref = copy.copy(ds[PROFILE_ORDER[0]])
    ref.e_b_mwh = max(d.e_b_mwh for d in ds.values())
    ref.p_b_kw = max(d.p_b_kw for d in ds.values())
    ref.e_sc_kwh = max(d.e_sc_kwh for d in ds.values())
    ref.p_sc_kw = max(d.p_sc_kw for d in ds.values())
    ref.dur_s = ds[PROFILE_ORDER[0]].dur_s
    ref.thr_b_run_mwh = sum(wts[p] * d.thr_b_run_mwh * ref.dur_s / d.dur_s for p, d in ds.items())
    ref.thr_sc_run_kwh = sum(wts[p] * d.thr_sc_run_kwh * ref.dur_s / d.dur_s for p, d in ds.items())
    ref.loss_path_run_kwh = sum(wts[p] * d.loss_path_run_kwh * ref.dur_s / d.dur_s for p, d in ds.items())
    ref.ident = "mix-" + ref.ident
    return ref


# ============================================================================ 4C optional: capex of the N+1 extra SC fraction
def run_4c_capex(rows):
    out, seen = [], set()
    for r in rows:
        key = (r["design_id"], r["hardware_state"])
        if key in seen or f(r["sc_extra_installed_frac"]) <= 0.0:
            continue
        seen.add(key)
        for lvl in C.CASES:
            sc_eur = C.SC_MODULE_EUR_PER_KWH[lvl] * f(r["sc_extra_installed_kwh"])
            pe_eur = C.DCDC_SC_EUR_PER_KW[lvl] * f(r["sc_extra_installed_mw"]) * C.KW_PER_MW
            pv_om = (C.OM_SC_FRAC_PER_YR * sc_eur + C.OM_POWER_ELECTRONICS_FRAC_PER_YR * pe_eur) * E3.annuity_years(C.WACC)
            out.append(dict(
                design_id=r["design_id"], hardware_state=r["hardware_state"], cost_case=lvl,
                sc_extra_installed_frac=f(r["sc_extra_installed_frac"]), sc_extra_installed_kwh=f(r["sc_extra_installed_kwh"]),
                sc_extra_installed_mw=f(r["sc_extra_installed_mw"]), capex_sc_energy_part_eur=sc_eur, capex_sc_power_part_eur=pe_eur,
                capex_eur=sc_eur + pe_eur, pv_fixed_om_eur=pv_om, capex_plus_pv_om_eur=sc_eur + pe_eur + pv_om,
                capex_eur_per_kw_it=(sc_eur + pe_eur) / E3.P_IT_KW, capex_plus_pv_om_eur_per_kw_it=(sc_eur + pe_eur + pv_om) / E3.P_IT_KW,
                note="CAPEX of the extra SC string(s) (energy EUR/kWh + DC/DC EUR/kW) + PV of fixed O&M 15 y; no replacement / no residual "
                     "(first-order, SC calendar life 15 y Base); extra SC is installed physics-only capacity of exp4_resilience_n1.csv"))
    return out


# ============================================================================ 4D Dual-Use
# RULES (strict reserved band; revenue only from capacity outside it)
#  Base design  = C2 @ tau* of Regime 1 (0.5 MW/s, decision rule on the audited 15-point Exp #3 grid, Base duty), DC-coupled 800 V.
#  Reserved band (never offered): power  P_band = P_rated0 (= sized duty peak x 1.1 margin = 2 x E0, the 2C limit of the base BESS);
#     SoC / energy  +-h around the 50 % resting SoC with h = 1.1 x max(50 % - SoC_min, SoC_max - 50 %) x E0 from the periodic worst-case SoC of
#     the audited run (this is the duty excursion incl. margin; the rest of the 10-90 % window is free energy, per direction).
#  Market capacity: the extra BESS Ex [MWh] (always at <= 2C, total |P| <= 2 E_tot) with extra PCS P_x = 1.1 x (F + S) (sizing margin on the
#     market rating, 'all sized ratings carry +10 %'), power constraint 1.1 (F + S) <= 2 Ex.  Zero-Capex: Ex = 0 -> F = S = 0 because the
#     base design's whole 2C power is the reserved band.
#  Peak-shave cap: S <= PEAK_SHAVE_MAX_FRAC_OF_IT x P_IT (NO SOURCE; flat AI load => only the top few % of the billing peak is shaveable).
#  Service modes: stacked (best FCR/PS split), fcr_only, ps_only (separate rows; fcr_only is the better-sourced revenue).
#  Energy constraints per direction (A = 0.4 E_tot - h):  down: 1.1 x LER x F <= A ;  up: 1.1 x (LER x F + h_ps x S) <= A.
#  Export: F + S <= minimum IT load of the profile (SST does not export; FCR-up / shaving only reduce draw).
#  SC is never used for market services. FCR and peak shaving cannot stack on the same MW (power split F + S, grid of fractions).
#  Throughput: thr_market = F x FCR_THR + S x events x 2 x h_ps  [MWh/yr]; EFC_year = (thr_duty + thr_market) / (2 E_tot) on the TOTAL pack;
#  life = min(calendar, EFC limit / EFC_year) ; whole pack replaced at the augmentation price (learning curve) at t = L, 2L, ... < 15.
#  Net NPV = PV revenue - [cost(total pack, total throughput) - cost(base pack, duty throughput)] - PV market conversion losses.
#     cost = cells CAPEX + PCS CAPEX + PV augmentation (+ residual per flag) + PV fixed O&M (BESS cells + PCS only, SC untouched).
#  Revenue flat real, years 1..15 (no cannibalisation). Duty throughput = Base duty factor (0.4275) of the 300 s profile.
def lfp_pack_cost(e_mwh, pcs_kw, thr_year_mwh, P):
    """Cost of a BESS pack [EUR] with the Exp #3 logic: cells + PCS capex, replacement stream, optional residual, fixed O&M."""
    e_kwh = e_mwh * C.KWH_PER_MWH
    cells = P["rack_eur_per_kwh"] * e_kwh
    pcs = P["dcdc_b_eur_per_kw"] * pcs_kw
    efc = C.efc_per_year(thr_year_mwh, e_mwh)
    life = C.lfp_life_years(efc, P["lfp_cal_y"], P["efc_limit_efc"])

    def aug_price(t_y):
        return P["aug_eur_per_kwh"] * e_kwh * (1.0 + P["learn_frac_per_yr"]) ** min(t_y, E3.LEARN_YEARS)
    pv_aug, pv_res, n_aug = E3._unit_stream(life, cells, aug_price, P["wacc_frac"])
    ann = E3.annuity_years(P["wacc_frac"])
    om = (C.OM_BESS_FRAC_PER_YR * cells + C.OM_POWER_ELECTRONICS_FRAC_PER_YR * pcs) * ann
    resid = -P["residual_scale_frac"] * pv_res
    return dict(cells=cells, pcs=pcs, pv_aug=pv_aug, pv_resid=resid, pv_om=om, total=cells + pcs + pv_aug + resid + om,
                efc=efc, life=life, n_aug=n_aug)


def dual_use_case_params(case):
    lvl = {"pessimistic": ("low", "high"), "base": ("base", "base"), "optimistic": ("high", "low")}[case]   # (revenue, throughput/duration)
    rev, thr = lvl
    return dict(fcr_eur_per_kw_yr=C.FCR_NET_REVENUE_EUR_PER_KW_YR[rev], dc_eur_per_kw_yr=C.DEMAND_CHARGE_EUR_PER_KW_YR[rev],
                ps_cap_mw=C.PEAK_SHAVE_MAX_FRAC_OF_IT[rev] * C.P_IT_MW,
                fcr_thr_mwh_per_mw_yr=C.FCR_THROUGHPUT_MWH_PER_MW_YR[thr], ps_h_per_mw=C.PEAK_SHAVE_ENERGY_H_PER_MW[thr],
                ps_events_per_yr=C.PEAK_SHAVE_EVENTS_PER_YR[thr])


def market_loss_frac():
    """Conversion + cell loss per unit of charge+discharge throughput: eta one-way = ETA_CONV x ETA_CELL (config), loss/thr = (1-eta^2)/(1+eta^2)."""
    eta2 = (C.BESS_ETA_CONV * C.BESS_ETA_CELL) ** 2
    return (1.0 - eta2) / (1.0 + eta2)


def dual_use_point(base, ex_mwh, cp, P, split_frac):
    """One (extra BESS, split) point. base = dict(e0_mwh, p0_kw, h_mwh, thr_duty_year_mwh, p_load_min_mw, cost0)."""
    m, ler = C.SIZING_MARGIN, C.FCR_LER_ENERGY_H_PER_DIRECTION
    e_tot = base["e0_mwh"] + ex_mwh
    p_free = min(2.0 * ex_mwh / m, base["p_load_min_mw"])                      # MW offerable (margin + 2C + no-export)
    a_each_dir = (C.BESS_SOC_MAX - C.BESS_SOC_REST) * e_tot - base["h_mwh"]      # MWh free per direction outside the reserved band
    F, S = split_frac * p_free, min((1.0 - split_frac) * p_free, cp["ps_cap_mw"])
    need_dn, need_up = m * ler * F, m * (ler * F + cp["ps_h_per_mw"] * S)
    s = 1.0
    if need_dn > 0:
        s = min(s, a_each_dir / need_dn)
    if need_up > 0:
        s = min(s, a_each_dir / need_up)
    s = max(0.0, s)
    F, S = F * s, S * s
    p_x_kw = m * (F + S) * C.KW_PER_MW
    thr_mkt = F * cp["fcr_thr_mwh_per_mw_yr"] + S * cp["ps_events_per_yr"] * 2.0 * cp["ps_h_per_mw"]
    ann = E3.annuity_years(P["wacc_frac"])
    esc = C.DUAL_USE_PRICE_ESCALATION_FRAC_PER_YR
    pv_rev_fcr = sum(F * C.KW_PER_MW * cp["fcr_eur_per_kw_yr"] * (1 + esc) ** t * C.discount_factor(t, P["wacc_frac"])
                     for t in range(1, C.HORIZON_YEARS + 1))
    pv_rev_ps = sum(S * C.KW_PER_MW * cp["dc_eur_per_kw_yr"] * C.PEAK_SHAVE_REALISATION_FRAC * (1 + esc) ** t
                    * C.discount_factor(t, P["wacc_frac"]) for t in range(1, C.HORIZON_YEARS + 1))
    cost1 = lfp_pack_cost(e_tot, base["p0_kw"] + p_x_kw, base["thr_duty_year_mwh"] + thr_mkt, P)
    loss_kwh = thr_mkt * C.KWH_PER_MWH * market_loss_frac()
    pv_loss = loss_kwh * P["price_eur_per_kwh"] * ann
    c0 = base["cost0"]
    extra_capex = (cost1["cells"] - c0["cells"]) + (cost1["pcs"] - c0["pcs"])
    extra_aging = (cost1["pv_aug"] - c0["pv_aug"]) + (cost1["pv_resid"] - c0["pv_resid"])
    extra_om = cost1["pv_om"] - c0["pv_om"]
    net = pv_rev_fcr + pv_rev_ps - extra_capex - extra_aging - extra_om - pv_loss
    return dict(ex_mwh=ex_mwh, e_tot_mwh=e_tot, p_x_kw=p_x_kw, fcr_mw=F, ps_mw=S, thr_mkt_mwh=thr_mkt, efc=cost1["efc"], life=cost1["life"],
                n_aug=cost1["n_aug"], pv_rev=pv_rev_fcr + pv_rev_ps, pv_rev_fcr=pv_rev_fcr, pv_rev_ps=pv_rev_ps, extra_capex=extra_capex,
                extra_capex_energy=cost1["cells"] - c0["cells"], extra_capex_power=cost1["pcs"] - c0["pcs"],
                extra_aging=extra_aging, extra_om=extra_om, pv_loss=pv_loss, net=net, a_each_dir_mwh=a_each_dir, p_free_mw=p_free,
                scale_energy_limited=s)


MODES = {"stacked": None, "fcr_only": (n_ := C.DUAL_USE_SPLIT_STEPS), "ps_only": 0}   # fixed split index for the single-service modes


def best_split(base, ex_mwh, cp, P, mode="stacked"):
    n = C.DUAL_USE_SPLIT_STEPS
    best = None
    ks = range(n + 1) if MODES[mode] is None else (MODES[mode],)
    for k in ks:
        pt = dual_use_point(base, ex_mwh, cp, P, k / n)
        pt["split_fcr_frac"] = k / n
        if best is None or pt["net"] > best["net"] + 1e-12:
            best = pt
    return best


CE_RULE_NOTE = ("CE REPORTING RULE (2026-12-09): NOT credited to the like-for-like SST gap -230.825 EUR/kW IT (Static baseline, NPV C-B). Shown only as "
                "UPPER-BOUND ILLUSTRATION for a baseline chain that cannot do this service (passive 50 Hz transformer + rectifier without AFE). "
                "Econ-modeler remark: FCR and peak shaving need no export here (offered MW <= minimum IT load, BESS only modulates the DC-bus draw), "
                "and the revenue is available to ANY DC-side HESS incl. an AFE baseline, i.e. it is not SST-specific -> the credit is an upper bound")


def run_dual_use(sweep, taus_s, rows_4a, raw_exp3):
    # --- base design: C2 @ tau* of Regime 1 on the audited 15-point grid, Base duty
    P = E3.duty_params("base")
    i_dec, vals = E3.tau_select(sweep, taus_s, "C2", P, rule=E3.RULE_DECISION)
    tau_star_s = taus_s[i_dec]
    d0 = sweep[("C2", tau_star_s)]
    raw = raw_exp3[("C2", tau_star_s)]
    soc_lo, soc_hi = f(raw.get("repeat_bess_soc_min_worst_pct", raw["bess_soc_min_pct"]) or raw["bess_soc_min_pct"]), \
        f(raw.get("repeat_bess_soc_max_worst_pct", raw["bess_soc_max_pct"]) or raw["bess_soc_max_pct"])
    dev_pct = max(C.BESS_SOC_REST * C.PCT - soc_lo, soc_hi - C.BESS_SOC_REST * C.PCT)
    h_mwh = C.SIZING_MARGIN * dev_pct / C.PCT * d0.e_b_mwh
    p_load_min_mw = min(f(r["p_load_min_mw"]) for r in rows_4a if f(r["ramp_mw_per_s"]) == C.DUAL_USE_RAMP_MW_PER_S)
    ann_factor = C.annualise_throughput_mwh(1.0, d0.dur_s, P["duty_frac"])
    thr_duty = d0.thr_b_run_mwh * ann_factor
    cost0 = lfp_pack_cost(d0.e_b_mwh, d0.p_b_kw, thr_duty, P)
    base = dict(e0_mwh=d0.e_b_mwh, p0_kw=d0.p_b_kw, h_mwh=h_mwh, thr_duty_year_mwh=thr_duty, p_load_min_mw=p_load_min_mw, cost0=cost0)
    # cross-check vs the Exp #3 engine for the base pack (cells + PCS + aug + om of the BESS part)
    t0 = E3.tco(d0, P, "hess")
    assert abs(cost0["total"] - (t0["capex_bess_cells_eur"] + t0["capex_bess_dcdc_eur"] + t0["pv_lfp_augmentation_eur"]
                                 + C.OM_BESS_FRAC_PER_YR * t0["capex_bess_cells_eur"] * E3.annuity_years(C.WACC)
                                 + C.OM_POWER_ELECTRONICS_FRAC_PER_YR * t0["capex_bess_dcdc_eur"] * E3.annuity_years(C.WACC))) < 1e-6
    assert abs(cost0["efc"] - t0["efc_per_yr"]) < 1e-9 * max(1.0, cost0["efc"]) and abs(cost0["life"] - t0["lfp_life_years"]) < 1e-12
    p_band_mw = d0.p_b_kw / C.KW_PER_MW
    assert abs(p_band_mw - C.BESS_C_RATE_MAX * d0.e_b_mwh) < 1e-6 * p_band_mw, "base BESS must be power(2C)-sized for the strict band"
    out, summary = [], []
    n_pts = int(round(C.DUAL_USE_EXTRA_BESS_MAX_MWH / C.DUAL_USE_EXTRA_BESS_STEP_MWH))
    for case, mode in [(c_, m_) for c_ in ("pessimistic", "base", "optimistic") for m_ in MODES]:
        cp = dual_use_case_params(case)
        pts = []
        for j in range(n_pts + 1):
            ex = j * C.DUAL_USE_EXTRA_BESS_STEP_MWH
            pt = best_split(base, ex, cp, P, mode) if ex > 0 else dual_use_point(base, 0.0, cp, P, 0.0) | {"split_fcr_frac": 0.0}
            pts.append(pt)
        i_opt = max(range(len(pts)), key=lambda k: (pts[k]["net"], -k))
        for j, pt in enumerate(pts):
            if j == 0:
                ctype, ctag = "a_zero_capex", "Zero-Capex: existing tau* BESS only; whole 2C power is the reserved duty band -> nothing offered"
            else:
                ctype = "b_coopt_sweep"
                ctag = "Co-Optimized: extra BESS energy + PCS on top of the tau* design"
            o = dict(
                case_type=ctype, service_mode=mode, scenario_case=case, base_design=f"DC-coupled 800 V, C2, tau* = {tau_star_s:g} s (Regime 1, {C.DUAL_USE_RAMP_MW_PER_S:g} MW/s)",
                tau_star_s=tau_star_s, extra_bess_energy_mwh=pt["ex_mwh"], extra_bess_pcs_power_mw=pt["p_x_kw"] / C.KW_PER_MW,
                bess_total_energy_mwh=pt["e_tot_mwh"], reserved_band_power_mw=p_band_mw, reserved_band_energy_each_dir_mwh=h_mwh,
                free_energy_each_dir_mwh=pt["a_each_dir_mwh"], offerable_power_mw=pt["p_free_mw"], split_fcr_frac=pt["split_fcr_frac"],
                fcr_offered_mw=pt["fcr_mw"], peak_shave_mw=pt["ps_mw"], market_throughput_year_mwh=pt["thr_mkt_mwh"],
                duty_throughput_year_mwh=thr_duty, efc_per_yr=pt["efc"], lfp_life_years=pt["life"], n_lfp_augmentations_count=pt["n_aug"],
                efc_per_yr_base_duty_only=cost0["efc"], lfp_life_years_base_duty_only=cost0["life"],
                fcr_price_eur_per_kw_yr=cp["fcr_eur_per_kw_yr"], demand_charge_eur_per_kw_yr=cp["dc_eur_per_kw_yr"],
                fcr_throughput_mwh_per_mw_yr=cp["fcr_thr_mwh_per_mw_yr"], peak_shave_energy_h_per_mw=cp["ps_h_per_mw"],
                peak_shave_events_per_yr=cp["ps_events_per_yr"], peak_shave_cap_mw=cp["ps_cap_mw"],
                pv_revenue_fcr_eur=pt["pv_rev_fcr"], pv_revenue_peak_shaving_eur=pt["pv_rev_ps"], pv_revenue_eur=pt["pv_rev"],
                extra_capex_energy_eur=pt["extra_capex_energy"], extra_capex_power_eur=pt["extra_capex_power"],
                pv_extra_aging_augmentation_eur=pt["extra_aging"], pv_extra_fixed_om_eur=pt["extra_om"],
                pv_market_conversion_losses_eur=pt["pv_loss"], extra_cost_total_eur=pt["extra_capex"] + pt["extra_aging"] + pt["extra_om"] + pt["pv_loss"],
                net_npv_eur=pt["net"], net_npv_eur_per_kw_it=pt["net"] / E3.P_IT_KW,
                sst_gap_like_for_like_eur_per_kw_it=C.SST_GAP_EXACT_EUR_PER_KW_IT,
                credited_to_like_for_like_gap_flag=0,
                upper_bound_gap_if_credited_eur_per_kw_it=C.SST_GAP_EXACT_EUR_PER_KW_IT + pt["net"] / E3.P_IT_KW,
                is_case_optimum_flag=int(j == i_opt), no_export_ok_flag=int(pt["fcr_mw"] + pt["ps_mw"] <= p_load_min_mw + 1e-12),
                energy_limited_scale_frac=pt["scale_energy_limited"],
                note=ctag + "; " + CE_RULE_NOTE)
            out.append(o)
        summary.append((case + "/" + mode, pts[0], pts[i_opt], pts[i_opt]["ex_mwh"]))
    return out, summary, dict(base=base, P=P, tau_star_s=tau_star_s, d0=d0)


# ============================================================================ self-checks
def check_exp3_reuse(out_4a):
    """4A rows at 0.5 / 0.1 MW/s must reproduce the audited exp3_tco_tau_sweep*.csv exactly (same engine, same inputs)."""
    n = 0
    for csv_name, ramp in (("exp3_tco_tau_sweep.csv", 0.5), ("exp3_tco_tau_sweep_0p1mws.csv", 0.1)):
        ref = {(r["controller"], f(r["tau_s"]), r["duty_case"]): r for r in load_rows(csv_name) if str(r["status"]) == FEAS}
        for o in out_4a:
            if o["ramp_mw_per_s"] != ramp or o["tco_eur"] == NA or o["sens_case"] not in ("base", "duty_low", "duty_high"):
                continue
            key = (o["controller"], o["tau_s"], {"base": "base", "duty_low": "low", "duty_high": "high"}[o["sens_case"]])
            if key not in ref:
                continue
            r = ref[key]
            for mine, theirs in ((o["tco_eur_per_kw_it"], f(r["tco_total_eur_per_kw_it"])), (o["tco_eur"], f(r["tco_total_meur"]) * C.EUR_PER_MEUR)):
                assert abs(mine - theirs) <= TOL_CHECK * abs(theirs), (csv_name, key, mine, theirs)
            n += 1
        # tau* flag: where the 15- and 10-point grids give the same decision tau, the flag must agree
    return n


def tau_star_vs_exp3(out_4a):
    res = []
    for csv_name, ramp in (("exp3_tco_tau_sweep.csv", 0.5), ("exp3_tco_tau_sweep_0p1mws.csv", 0.1)):
        for duty in ("low", "base", "high"):
            for ctrl in CTRLS:
                e3 = [f(r["tau_s"]) for r in load_rows(csv_name) if r["controller"] == ctrl and r["duty_case"] == duty
                      and f(r["is_tau_decision_rule_2pct_flag"] if r.get("is_tau_decision_rule_2pct_flag", "") != "" else 0) == 1]
                sc = {"low": "duty_low", "base": "base", "high": "duty_high"}[duty]
                e4 = [o["tau_s"] for o in out_4a if o["ramp_mw_per_s"] == ramp and o["controller"] == ctrl and o["sens_case"] == sc
                      and o["is_tau_star_decision_flag"] == 1]
                res.append((ramp, duty, ctrl, e3[0] if e3 else None, e4[0] if e4 else None))
    return res


def hand_check_tco(rows_4a):
    """Independent recompute of the 4A row (0.5 MW/s, C2, tau 90 s, base): no use of E3.tco, replacement logic written out."""
    r = next(x for x in rows_4a if f(x["ramp_mw_per_s"]) == 0.5 and x["controller"] == "C2" and f(x["tau_s"]) == 90.0)
    e_b, p_b = f(r["bess_e_rated_mwh"]) * 1e3, f(r["bess_p_rated_mw"]) * 1e3
    e_sc, p_sc = f(r["sc_e_rated_kwh"]), f(r["sc_p_rated_mw"]) * 1e3
    dur = f(r["period_duration_ss_s"])
    duty = 0.45 * 0.75 + 0.15 * 0.35 + 0.25 * 0.15 + 0.15 * 0.0
    ann = 8760.0 * 3600.0 / dur * duty
    thr_b_kwh = f(r["e_bess_throughput_ss_kwh"]) * ann
    efc = thr_b_kwh / (2.0 * e_b)
    life = min(15.0, 6000.0 / efc)
    a = sum(1.05 ** -t for t in range(1, 16))
    cells, pcs_b, sc_c, pcs_s = 135.0 * e_b, 85.0 * p_b, 11000.0 * e_sc, 110.0 * p_sc
    pv_aug, k = 0.0, 1
    while k * life < 15.0 - 1e-9:
        t = k * life
        pv_aug += 105.0 * e_b * (1 - 0.04) ** min(t, 10.0) * 1.05 ** -t
        k += 1
    sc_cyc = f(r["e_sc_throughput_ss_kwh"]) * ann / (2.0 * e_sc)
    sc_life = min(15.0, 1e6 / sc_cyc)
    pv_scr, k = 0.0, 1
    while k * sc_life < 15.0 - 1e-9:
        pv_scr += sc_c * 1.05 ** -(k * sc_life)
        k += 1
    loss = f(r["e_loss_hess_ss_kwh"]) * ann * 0.135 * a
    om = (0.025 * cells + 0.010 * sc_c + 0.020 * (pcs_b + pcs_s)) * a
    tco_hand = cells + pcs_b + sc_c + pcs_s + pv_aug + pv_scr + loss + om
    d = make_design(r)
    mine = E3.tco(d, E3.duty_params("base"), "hess")["tco_total_eur"]
    assert abs(tco_hand - mine) <= TOL_CHECK * abs(mine), (tco_hand, mine)
    return tco_hand / E3.P_IT_KW


def hand_check_dual_use(dctx):
    """Independent recompute of the base-case optimum of 4D with plain arithmetic (no lfp_pack_cost / dual_use_point)."""
    base, tau_star_s = dctx["base"], dctx["tau_star_s"]
    cp = dual_use_case_params("base")
    best = best_split(base, 1.0, cp, dctx["P"])         # one specific Ex = 1 MWh point, best split
    ex, F, S = 1.0, best["fcr_mw"], best["ps_mw"]
    e0, p0 = base["e0_mwh"], base["p0_kw"]
    m = 1.1
    assert m * (F + S) <= 2 * ex + 1e-12 and S <= 0.05 * 20.0 + 1e-12
    a_dir = 0.4 * (e0 + ex) - base["h_mwh"]
    assert m * 0.25 * F <= a_dir + 1e-12 and m * (0.25 * F + 1.0 * S) <= a_dir + 1e-12
    px = m * (F + S) * 1e3
    thr = F * 1000.0 + S * 50.0 * 2.0 * 1.0
    ann = sum(1.05 ** -t for t in range(1, 16))

    def pack(e_mwh, pcs_kw, thr_year):
        e_kwh = e_mwh * 1e3
        cells, pcs = 135.0 * e_kwh, 85.0 * pcs_kw
        life = min(15.0, 6000.0 / (thr_year / (2 * e_mwh)))
        aug, k = 0.0, 1
        while k * life < 15.0 - 1e-9:
            aug += 105.0 * e_kwh * 0.96 ** min(k * life, 10.0) * 1.05 ** -(k * life)
            k += 1
        return cells + pcs + aug + (0.025 * cells + 0.020 * pcs) * ann
    c1 = pack(e0 + ex, p0 + px, base["thr_duty_year_mwh"] + thr)
    c0 = pack(e0, p0, base["thr_duty_year_mwh"])
    eta2 = (0.975 * 0.98) ** 2
    loss = thr * 1e3 * (1 - eta2) / (1 + eta2) * 0.135 * ann
    rev = (F * 1e3 * 32.0 + S * 1e3 * 166.4) * ann
    net = rev - (c1 - c0) - loss
    assert abs(net - best["net"]) <= TOL_CHECK * max(1.0, abs(net)), (net, best["net"])
    return net


# ============================================================================ main
def main():
    rows_a = load_rows(C.EXP4_RAMP_CSV)
    rows_b = load_rows(C.EXP4_WORKLOAD_CSV)
    rows_c = load_rows(C.EXP4_RESILIENCE_CSV)
    assert abs(E3.annuity_years(C.WACC) - E3.ANNUITY_REF_5PCT_15Y) < E3.ANNUITY_REF_TOL
    out = run_4a(rows_a) + run_4b(rows_b)
    results_io.write_csv("exp4_ramp_workload_tco.csv", out)
    out_a = [o for o in out if o["experiment"] == "4A_ramp"]
    n_reuse = check_exp3_reuse(out_a)
    tauchk = tau_star_vs_exp3(out_a)
    print(f"[check] 4A rows reproducing audited Exp #3 TCO exactly (rel 1e-9): {n_reuse}")
    for t in tauchk:
        print("   tau* 10-pt (Exp4) vs 15-pt (Exp3) ramp/duty/ctrl:", t)
    print(f"[check] hand TCO row (0.5 MW/s C2 tau 90 base): {hand_check_tco(rows_a):.6f} EUR/kW IT")

    sweep, _ac, taus_s = E3.load_designs()
    raw3 = {(r["controller"], f(r["tau_s"])): r for r in load_rows(C.TAU_SWEEP_REGIME1_CSV)}
    du, summ, dctx = run_dual_use(sweep, taus_s, rows_a, raw3)
    results_io.write_csv("exp4_dual_use_coopt.csv", du)
    print(f"[check] hand dual-use net (Ex=1 MWh, base): {hand_check_dual_use(dctx):.3f} EUR")
    results_io.write_csv("exp4_resilience_nplus1_capex.csv", run_4c_capex(rows_c))

    # ---- console summary
    print("\n== 4A tau* (decision rule) and TCO, base case ==")
    for o in out_a:
        if o["sens_case"] == "base" and o["is_tau_star_decision_flag"] == 1:
            print(f'  ramp {o["ramp_mw_per_s"]:g} {o["controller"]} tau*={o["tau_s"]:g}  TCO={o["tco_eur_per_kw_it"]:.3f} EUR/kW IT  '
                  f'E_bess={o["bess_e_rated_mwh"]:.3f} MWh E_sc={o["sc_e_rated_kwh"]:.2f} kWh')
    print("\n== 4B tau* base ==")
    for o in out:
        if o["experiment"].startswith("4B") and o["sens_case"] == "base" and o["is_tau_star_decision_flag"] == 1:
            print(f'  {o["group_id"]} {o["controller"]} tau*={o["tau_s"]:g} TCO={o["tco_eur_per_kw_it"]:.3f} EUR/kW IT')
    print("\n== 4D ==")
    print("  tau* =", dctx["tau_star_s"], " base E0 =", dctx["base"]["e0_mwh"], "MWh h_band =", dctx["base"]["h_mwh"], "MWh p_load_min =",
          dctx["base"]["p_load_min_mw"])
    for case, z, o, ex in summ:
        print(f"  {case}: zero-capex net {z['net']/E3.P_IT_KW:.4f} EUR/kW IT; optimum Ex={ex:.2f} MWh F={o['fcr_mw']:.3f} S={o['ps_mw']:.3f} "
              f"EFC={o['efc']:.0f} life={o['life']:.2f} y net={o['net']/1e3:.1f} kEUR = {o['net']/E3.P_IT_KW:.3f} EUR/kW IT; "
              f"gap if credited {C.SST_GAP_EXACT_EUR_PER_KW_IT + o['net']/E3.P_IT_KW:.3f}")


if __name__ == "__main__":
    main()
