"""Experiment #4F closure audit, economics part 1 (econ-modeler).

    python3 src/run_experiment4f_audit.py            # 4F-A1 and 4F-DOE (default)
    python3 src/run_experiment4f_audit.py --a1       # only the Dual-Use audit sensitivity
    python3 src/run_experiment4f_audit.py --doe      # only the DOE supercapacitor cost check
    python3 src/run_experiment4f_audit.py --c2b      # C2b TCO step (needs the sim-engineer CSV; NOT implemented yet)

Reads ONLY audited results CSVs (results/exp3_*, exp4_*, exp4e_*) and src/config.py. No physics is re-run. The Exp #3 / #4 economic
engines (run_experiment3_econ, run_experiment4_econ) are imported and reused unchanged; nothing in them or in config above the
'Exp #4F econ' block is modified. Status: PROVISIONAL until physics-auditor returns PASS.

Economic basis (unchanged): 20 MW IT, 15 y, WACC 5 % real, real 2026 EUR, t = 0 at COD 2029, annual flows t = 1..15 with DF = (1+WACC)^-t,
residual credit 0 (RESIDUAL_CREDIT_IN_BASE_FLAG), electricity 0.135 EUR/kWh.

4F-A1  Dual-Use audit sensitivity on R1 (0.5 MW/s, C2 @ tau* decision rule = 90 s, strict reserved band, 4D rules otherwise).
   The Exp #4D point model (run_experiment4_econ.dual_use_point / best_split) is called as is; the audit inputs enter through
   (i) the FCR LER (config.FCR_LER_ENERGY_H_PER_DIRECTION, temporarily set inside a context manager and restored),
   (ii) the peak-shaving realisation (config.PEAK_SHAVE_REALISATION_FRAC, same mechanism), (iii) demand charge and peak duration
   (overrides in the case-parameter dict). Realisation = expected fraction of the annual demand-charge saving captured; it scales ONLY
   the peak-shaving revenue (the duty throughput, ageing and losses of the shaving events are still paid).
   Scenario case (pessimistic / base / optimistic) keeps the 4D mapping for FCR price, FCR throughput, events/yr and depth cap; the
   demand charge and the peak duration are the audit sweep and replace the case values.
   Every row: credited_to_like_for_like_gap_flag = 0 (CE rule); the like-for-like gap of Exp #4E is a reference column only.

4F-DOE SC module price at the DOE TSA 2023 block cost, same engine (E3.tco) with sc_eur_per_kwh overridden; tau* = decision rule
   (smallest tau within 2 % of the grid minimum) on the audited 15-point R1 grid; ranking = sign of TCO(C2 @ tau*_C2) - TCO(C1 @ tau*_C1).
   Variants: base15_res0 (frozen Base), high20_res0 / high16_res0 (High SC calendar life, frozen 20 y vs CE cap 16 y, residual 0 as
   Base), high20_res1 / high16_res1 (same with the year-15 residual-value credit switched on, informational: the only case where a
   calendar life above 15 y can change the TCO).
"""
from __future__ import annotations

import argparse
import contextlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import results_io  # noqa: E402
import run_experiment3_econ as E3  # noqa: E402
import run_experiment4_econ as E4  # noqa: E402

RES = results_io.RESULTS
NA = ""
TOL = C.E4F_TOL_REL
MODES_A1 = ("fcr_only", "ps_only", "stacked")
DUTIES = C.DUTY_CASES
DOE_PRICES = (("base_11000", None), ("doe_block", C.E4F_SC_MODULE_DOE_EUR_PER_KWH))   # None -> Base config value


def f(x):
    return float(x)


# ============================================================================ 4F-A1
@contextlib.contextmanager
def patched_dual_use(ler_h, realisation_frac):
    """Temporarily set the two config globals read by the Exp #4D point model; always restored."""
    old = (C.FCR_LER_ENERGY_H_PER_DIRECTION, C.PEAK_SHAVE_REALISATION_FRAC)
    C.FCR_LER_ENERGY_H_PER_DIRECTION, C.PEAK_SHAVE_REALISATION_FRAC = ler_h, realisation_frac
    try:
        yield
    finally:
        C.FCR_LER_ENERGY_H_PER_DIRECTION, C.PEAK_SHAVE_REALISATION_FRAC = old


def build_base():
    """Base design context of 4D (same preamble as run_experiment4_econ.run_dual_use): C2 @ tau* (decision rule) of the 15-point R1 grid."""
    sweep, _ac, taus_s = E3.load_designs()
    raw3 = {(r["controller"], f(r["tau_s"])): r for r in E4.load_rows(C.TAU_SWEEP_REGIME1_CSV)}
    rows_4a = E4.load_rows(C.EXP4_RAMP_CSV)
    P = E3.duty_params("base")
    i_dec, _vals = E3.tau_select(sweep, taus_s, "C2", P, rule=E3.RULE_DECISION)
    tau_star_s = taus_s[i_dec]
    d0 = sweep[("C2", tau_star_s)]
    raw = raw3[("C2", tau_star_s)]
    soc_lo = f(raw.get("repeat_bess_soc_min_worst_pct", raw["bess_soc_min_pct"]) or raw["bess_soc_min_pct"])
    soc_hi = f(raw.get("repeat_bess_soc_max_worst_pct", raw["bess_soc_max_pct"]) or raw["bess_soc_max_pct"])
    dev_pct = max(C.BESS_SOC_REST * C.PCT - soc_lo, soc_hi - C.BESS_SOC_REST * C.PCT)
    h_mwh = C.SIZING_MARGIN * dev_pct / C.PCT * d0.e_b_mwh
    p_load_min_mw = min(f(r["p_load_min_mw"]) for r in rows_4a if f(r["ramp_mw_per_s"]) == C.DUAL_USE_RAMP_MW_PER_S)
    thr_duty = d0.thr_b_run_mwh * C.annualise_throughput_mwh(1.0, d0.dur_s, P["duty_frac"])
    cost0 = E4.lfp_pack_cost(d0.e_b_mwh, d0.p_b_kw, thr_duty, P)
    base = dict(e0_mwh=d0.e_b_mwh, p0_kw=d0.p_b_kw, h_mwh=h_mwh, thr_duty_year_mwh=thr_duty, p_load_min_mw=p_load_min_mw, cost0=cost0)
    return dict(base=base, P=P, tau_star_s=tau_star_s, d0=d0, p_band_mw=d0.p_b_kw / C.KW_PER_MW)


def lfl_gap_reference_eur_per_kw_it():
    """Like-for-like SST gap of Exp #4E, Base case (reference column only)."""
    rows = [r for r in E4.load_rows(C.E4F_LFL_GAP_CSV) if r["item"] == C.E4F_LFL_GAP_ITEM and r["case"] == "base"]
    assert len(rows) == 1
    return f(rows[0]["pv_added_eur_per_kw_it"])


def sweep_case(ctx, cp, mode, ler_h, realisation_frac):
    """Co-optimisation sweep of the extra BESS energy for one case (same grid as 4D). Returns (zero-capex point, optimum point, all points)."""
    base, P = ctx["base"], ctx["P"]
    n_pts = int(round(C.DUAL_USE_EXTRA_BESS_MAX_MWH / C.DUAL_USE_EXTRA_BESS_STEP_MWH))
    pts = []
    with patched_dual_use(ler_h, realisation_frac):
        for j in range(n_pts + 1):
            ex = j * C.DUAL_USE_EXTRA_BESS_STEP_MWH
            pt = E4.best_split(base, ex, cp, P, mode) if ex > 0 else E4.dual_use_point(base, 0.0, cp, P, 0.0) | {"split_fcr_frac": 0.0}
            pts.append(pt)
    i_opt = max(range(len(pts)), key=lambda k: (pts[k]["net"], -k))
    return pts[0], pts[i_opt], pts


def a1_cases():
    """(scenario, mode, ler label, demand-charge label, peak duration h, realisation) grid. Irrelevant axes of single-service modes are collapsed."""
    out = []
    for scen in C.E4F_DUAL_USE_SCENARIOS:
        for ler in C.E4F_FCR_LER_H_CASES:
            out.append((scen, "fcr_only", ler, None, None, None))
        for dcl in C.E4F_DEMAND_CHARGE_CASES:
            for dur in C.E4F_PEAK_DURATION_H_SWEEP:
                for real in C.E4F_PS_REALISATION_FRAC_SWEEP:
                    out.append((scen, "ps_only", None, dcl, dur, real))
        for ler in C.E4F_FCR_LER_H_CASES:
            for dcl in C.E4F_DEMAND_CHARGE_CASES:
                for dur in C.E4F_PEAK_DURATION_H_SWEEP:
                    for real in C.E4F_PS_REALISATION_FRAC_SWEEP:
                        out.append((scen, "stacked", ler, dcl, dur, real))
    return out


def case_params(scen, dcl, dur_h):
    cp = E4.dual_use_case_params(scen)
    if dcl is not None:
        cp = dict(cp, dc_eur_per_kw_yr=C.E4F_DEMAND_CHARGE_CASES[dcl])
    if dur_h is not None:
        cp = dict(cp, ps_h_per_mw=dur_h)
    return cp


def d4_reference():
    """Exp #4D optimum net [EUR/kW IT] and its design per (scenario, mode) from the audited exp4_dual_use_coopt.csv."""
    ref = {}
    for r in E4.load_rows("exp4_dual_use_coopt.csv"):
        if int(f(r["is_case_optimum_flag"])) == 1:
            ref[(r["scenario_case"], r["service_mode"])] = r
    assert len(ref) == 9
    return ref


def a1_row(ctx, scen, mode, ler_lab, dcl, dur, real, pt, kind, d4, gap_ref):
    base = ctx["base"]
    cp = case_params(scen, dcl, dur)
    d4r = d4[(scen, mode)]
    ler_h = C.E4F_FCR_LER_H_CASES[ler_lab] if ler_lab else NA
    net_kw = pt["net"] / E3.P_IT_KW
    row = dict(
        case_type=kind, service_mode=mode, scenario_case=scen, base_design=f'DC-coupled 800 V, C2, tau* = {ctx["tau_star_s"]:g} s (Regime 1, {C.DUAL_USE_RAMP_MW_PER_S:g} MW/s)',
        tau_star_s=ctx["tau_star_s"],
        fcr_ler_label=ler_lab or NA, fcr_ler_h_per_direction=ler_h,
        demand_charge_label=dcl or NA, demand_charge_eur_per_kw_yr=C.E4F_DEMAND_CHARGE_CASES[dcl] if dcl else NA,
        peak_duration_h_per_mw=dur if dur is not None else NA, ps_realisation_frac=real if real is not None else NA,
        fcr_price_eur_per_kw_yr=cp["fcr_eur_per_kw_yr"], fcr_throughput_mwh_per_mw_yr=cp["fcr_thr_mwh_per_mw_yr"],
        peak_shave_events_per_yr=cp["ps_events_per_yr"], peak_shave_cap_mw=cp["ps_cap_mw"],
        reserved_band_power_mw=ctx["p_band_mw"], reserved_band_energy_each_dir_mwh=base["h_mwh"],
        extra_bess_energy_mwh=pt["ex_mwh"], extra_bess_pcs_power_mw=pt["p_x_kw"] / C.KW_PER_MW, bess_total_energy_mwh=pt["e_tot_mwh"],
        free_energy_each_dir_mwh=pt["a_each_dir_mwh"], split_fcr_frac=pt["split_fcr_frac"],
        fcr_offered_mw=pt["fcr_mw"], peak_shave_mw=pt["ps_mw"], market_throughput_year_mwh=pt["thr_mkt_mwh"],
        efc_per_yr=pt["efc"], lfp_life_years=pt["life"], n_lfp_augmentations_count=pt["n_aug"],
        pv_revenue_fcr_eur=pt["pv_rev_fcr"], pv_revenue_peak_shaving_eur=pt["pv_rev_ps"], pv_revenue_eur=pt["pv_rev"],
        extra_capex_energy_eur=pt["extra_capex_energy"], extra_capex_power_eur=pt["extra_capex_power"],
        pv_extra_aging_augmentation_eur=pt["extra_aging"], pv_extra_fixed_om_eur=pt["extra_om"],
        pv_market_conversion_losses_eur=pt["pv_loss"],
        net_npv_eur=pt["net"], net_npv_eur_per_kw_it=net_kw,
        exp4d_equivalent_net_npv_eur_per_kw_it=f(d4r["net_npv_eur_per_kw_it"]),
        exp4d_equivalent_extra_bess_energy_mwh=f(d4r["extra_bess_energy_mwh"]),
        delta_vs_exp4d_eur_per_kw_it=net_kw - f(d4r["net_npv_eur_per_kw_it"]),
        sst_gap_like_for_like_ref_eur_per_kw_it=gap_ref,
        credited_to_like_for_like_gap_flag=0,
        no_export_ok_flag=int(pt["fcr_mw"] + pt["ps_mw"] <= base["p_load_min_mw"] + 1e-12),
        energy_limited_scale_frac=pt["scale_energy_limited"],
        optimum_at_sweep_edge_flag=int(kind == "b_case_optimum" and pt["ex_mwh"] >= C.DUAL_USE_EXTRA_BESS_MAX_MWH - 1e-9),
        note=("optimum of the extra-BESS sweep (net NPV maximised; ties -> smaller extra energy; 0 = Zero-Capex optimal)" if kind == "b_case_optimum"
              else "Zero-Capex: existing tau* BESS only, whole 2C power is the reserved duty band -> nothing offered, net 0")
        + "; NOT credited to the like-for-like SST gap (CE rule); realisation scales only the peak-shaving revenue; "
          "exp4d_equivalent = Exp #4D optimum of the same scenario_case/service_mode (LER 0.25 h, demand charge 166.4, case duration, realisation 1)")
    return row


def run_a1(verbose=True):
    ctx = build_base()
    d4 = d4_reference()
    gap_ref = lfl_gap_reference_eur_per_kw_it()
    rows, zero_done = [], set()
    cases = a1_cases()
    for n, (scen, mode, ler_lab, dcl, dur, real) in enumerate(cases):
        ler_h = C.E4F_FCR_LER_H_CASES[ler_lab] if ler_lab else C.FCR_LER_ENERGY_H_PER_DIRECTION
        cp = case_params(scen, dcl, dur)
        z, opt, _ = sweep_case(ctx, cp, mode, ler_h, real if real is not None else C.PEAK_SHAVE_REALISATION_FRAC)
        if (scen, mode) not in zero_done:
            rows.append(a1_row(ctx, scen, mode, None, None, None, None, z, "a_zero_capex", d4, gap_ref))
            zero_done.add((scen, mode))
        rows.append(a1_row(ctx, scen, mode, ler_lab, dcl, dur, real, opt, "b_case_optimum", d4, gap_ref))
        if verbose and n % 20 == 0:
            print(f"  [a1] {n + 1}/{len(cases)}", flush=True)
    return ctx, rows, d4


# ============================================================================ 4F-DOE
def load_audited_exp3():
    rows = [r for r in E4.load_rows("exp3_tco_tau_sweep.csv") if str(r["status"]) == E4.FEAS]
    tco = {(r["controller"], f(r["tau_s"]), r["duty_case"]): f(r["tco_total_eur_per_kw_it"]) for r in rows}
    star = {(r["controller"], r["duty_case"]): f(r["tau_s"]) for r in rows if int(f(r["is_tau_decision_rule_2pct_flag"] or 0)) == 1}
    return tco, star


def doe_params(duty, price_eur_per_kwh, cal_y, res_flag):
    P = E3.duty_params(duty)
    P = E3.with_param(P, "sc_eur_per_kwh", C.SC_MODULE_EUR_PER_KWH["base"] if price_eur_per_kwh is None else price_eur_per_kwh)
    P = E3.with_param(P, "sc_cal_y", cal_y)
    return E3.with_param(P, "residual_scale_frac", float(res_flag))


def doe_template():
    keys = ("record_type", "controller", "tau_s", "duty_case", "duty_stress_frac", "variant", "sc_price_label", "sc_module_eur_per_kwh",
            "sc_calendar_life_years", "residual_credit_flag", "tco_eur_per_kw_it", "tco_eur", "capex_sc_energy_eur_per_kw_it",
            "capex_sc_power_eur_per_kw_it", "pv_sc_replacement_eur_per_kw_it", "pv_residual_credit_eur_per_kw_it", "sc_life_years",
            "n_sc_replacements_count", "exp3_audited_tco_eur_per_kw_it", "delta_vs_exp3_audited_eur_per_kw_it",
            "tau_star_decision_s", "tau_global_min_s", "exp3_audited_tau_star_s", "tau_star_changed_flag",
            "c1_tau_star_s", "c2_tau_star_s", "c1_tco_at_tau_star_eur_per_kw_it", "c2_tco_at_tau_star_eur_per_kw_it",
            "c2_minus_c1_eur_per_kw_it", "winner", "exp3_audited_c2_minus_c1_eur_per_kw_it", "exp3_audited_winner",
            "ranking_changed_flag", "note")
    return {k: NA for k in keys}


def run_doe(sweep, taus_s):
    tco_aud, star_aud = load_audited_exp3()
    out, ctx = [], {}
    for duty in DUTIES:
        for plab, price in DOE_PRICES:
            for vid, cal_y, res in C.E4F_DOE_CAL_RESIDUAL_VARIANTS:
                P = doe_params(duty, price, cal_y, res)
                sc_price = P["sc_eur_per_kwh"]
                base_row = dict(variant=vid, sc_price_label=plab, sc_module_eur_per_kwh=sc_price, sc_calendar_life_years=cal_y,
                                residual_credit_flag=res, duty_case=duty, duty_stress_frac=P["duty_frac"])
                sel = {}
                for ctrl in ("C1", "C2"):
                    tcs = [E3.tco(sweep[(ctrl, t)], P, "hess") for t in taus_s]
                    vals = [t["tco_total_eur"] for t in tcs]
                    i_dec, i_min = E3.pick_index(vals, E3.RULE_DECISION), E3.pick_index(vals, E3.RULE_GLOBAL)
                    sel[ctrl] = (taus_s[i_dec], vals[i_dec] / E3.P_IT_KW)
                    row = doe_template() | base_row | dict(
                        record_type="tau_rule", controller=ctrl, tau_s=taus_s[i_dec], tco_eur_per_kw_it=vals[i_dec] / E3.P_IT_KW,
                        tco_eur=vals[i_dec], tau_star_decision_s=taus_s[i_dec], tau_global_min_s=taus_s[i_min],
                        exp3_audited_tau_star_s=star_aud[(ctrl, duty)], tau_star_changed_flag=int(taus_s[i_dec] != star_aud[(ctrl, duty)]),
                        exp3_audited_tco_eur_per_kw_it=tco_aud[(ctrl, star_aud[(ctrl, duty)], duty)],
                        delta_vs_exp3_audited_eur_per_kw_it=vals[i_dec] / E3.P_IT_KW - tco_aud[(ctrl, star_aud[(ctrl, duty)], duty)],
                        sc_life_years=tcs[i_dec]["sc_life_years"], n_sc_replacements_count=tcs[i_dec]["n_sc_replacements_count"],
                        note="tau* = decision rule (smallest tau within 2 % of the 15-point R1 grid minimum); delta vs the audited Exp #3 tau* TCO "
                             "of the same controller and duty")
                    out.append(row)
                    ctx[("tau", ctrl, duty, plab, vid)] = (taus_s[i_dec], taus_s[i_min], vals[i_dec] / E3.P_IT_KW)
                # frozen designs
                for ctrl, tau in C.E4F_DOE_FROZEN_DESIGNS:
                    t = E3.tco(sweep[(ctrl, tau)], P, "hess")
                    kw = E3.P_IT_KW
                    aud = tco_aud[(ctrl, tau, duty)]
                    out.append(doe_template() | base_row | dict(
                        record_type="design", controller=ctrl, tau_s=tau, tco_eur_per_kw_it=t["tco_total_eur"] / kw, tco_eur=t["tco_total_eur"],
                        capex_sc_energy_eur_per_kw_it=t["capex_sc_cells_eur"] / kw, capex_sc_power_eur_per_kw_it=t["capex_sc_dcdc_eur"] / kw,
                        pv_sc_replacement_eur_per_kw_it=t["pv_sc_replacement_eur"] / kw, pv_residual_credit_eur_per_kw_it=t["pv_residual_credit_eur"] / kw,
                        sc_life_years=t["sc_life_years"], n_sc_replacements_count=t["n_sc_replacements_count"],
                        exp3_audited_tco_eur_per_kw_it=aud, delta_vs_exp3_audited_eur_per_kw_it=t["tco_total_eur"] / kw - aud,
                        note="frozen R1 (0.5 MW/s) decision-rule design, ratings and run quantities unchanged; only the SC module price / SC life / residual flag "
                             "differ from Exp #3 (Base: 11 000 EUR/kWh, 15 y, residual 0). Audited column = Exp #3 Base-case value of this design and duty"))
                (t1, tm1, v1), (t2, tm2, v2) = ctx[("tau", "C1", duty, plab, vid)], ctx[("tau", "C2", duty, plab, vid)]
                aud_d = tco_aud[("C2", star_aud[("C2", duty)], duty)] - tco_aud[("C1", star_aud[("C1", duty)], duty)]
                out.append(doe_template() | base_row | dict(
                    record_type="ranking", c1_tau_star_s=t1, c2_tau_star_s=t2, c1_tco_at_tau_star_eur_per_kw_it=v1,
                    c2_tco_at_tau_star_eur_per_kw_it=v2, c2_minus_c1_eur_per_kw_it=v2 - v1, winner="C2" if v2 < v1 else "C1",
                    exp3_audited_c2_minus_c1_eur_per_kw_it=aud_d, exp3_audited_winner="C2" if aud_d < 0 else "C1",
                    ranking_changed_flag=int((v2 < v1) != (aud_d < 0)),
                    note="C2 minus C1 TCO at each controller's own tau* (negative = C2 cheaper); C1 tau* of 180-240 s sits at the grid edge (a bound)"))
    return out, ctx


# ============================================================================ self-checks
def hand_check_a1(ctx, rows):
    """Independent recompute (plain arithmetic, no lfp_pack_cost / dual_use_point) of one stacked row: Base scenario, LER 0.415,
    demand charge 101.62, 2 h, realisation 50 %. Uses the row's own optimum (ex, F, S) and re-verifies the physical constraints."""
    r = next(x for x in rows if x["case_type"] == "b_case_optimum" and x["service_mode"] == "stacked" and x["scenario_case"] == "base"
             and x["fcr_ler_h_per_direction"] == 0.415 and x["demand_charge_eur_per_kw_yr"] == 101.62 and x["peak_duration_h_per_mw"] == 2.0
             and x["ps_realisation_frac"] == 0.5)
    base = ctx["base"]
    ex, F, S = r["extra_bess_energy_mwh"], r["fcr_offered_mw"], r["peak_shave_mw"]
    e0, p0, m = base["e0_mwh"], base["p0_kw"], 1.1
    ler, h_ps, ev, thr_fcr = 0.415, 2.0, 50.0, 1000.0
    a_dir = 0.4 * (e0 + ex) - base["h_mwh"]
    assert m * ler * F <= a_dir * (1 + 1e-9) + 1e-12 and m * (ler * F + h_ps * S) <= a_dir * (1 + 1e-9) + 1e-12, "energy constraint"
    assert m * (F + S) <= 2 * ex + 1e-9 and S <= 0.05 * 20.0 + 1e-12 and F + S <= base["p_load_min_mw"] + 1e-12
    px = m * (F + S) * 1e3
    thr = F * thr_fcr + S * ev * 2.0 * h_ps
    ann = sum(1.05 ** -t for t in range(1, 16))

    def pack(e_mwh, pcs_kw, thr_year):
        e_kwh = e_mwh * 1e3
        cells, pcs = 135.0 * e_kwh, 85.0 * pcs_kw
        life = min(15.0, 6000.0 / (thr_year / (2 * e_mwh)))
        aug, k = 0.0, 1
        while k * life < 15.0 - 1e-9:
            aug += 105.0 * e_kwh * 0.96 ** min(k * life, 10.0) * 1.05 ** -(k * life)
            k += 1
        return cells + pcs + aug + (0.025 * cells + 0.020 * pcs) * ann, life
    c1, life1 = pack(e0 + ex, p0 + px, base["thr_duty_year_mwh"] + thr)
    c0, _ = pack(e0, p0, base["thr_duty_year_mwh"])
    eta2 = (0.975 * 0.98) ** 2
    loss = thr * 1e3 * (1 - eta2) / (1 + eta2) * 0.135 * ann
    rev = (F * 1e3 * 32.0 + S * 1e3 * 101.62 * 0.5) * ann
    net = rev - (c1 - c0) - loss
    assert abs(net - r["net_npv_eur"]) <= TOL * max(1.0, abs(net)), (net, r["net_npv_eur"])
    assert abs(life1 - r["lfp_life_years"]) <= TOL * life1
    return net


def hand_check_doe(sweep):
    """Independent recompute of C2 @ 90 s, Base duty, DOE module price, straight from the audited exp3_tau_sweep_c1_c2.csv row."""
    r = next(x for x in E4.load_rows(C.TAU_SWEEP_REGIME1_CSV) if x["controller"] == "C2" and f(x["tau_s"]) == 90.0)
    e_b, p_b = f(r["bess_e_rated_mwh"]) * 1e3, f(r["bess_p_rated_mw"]) * 1e3
    e_sc, p_sc = f(r["sc_e_rated_kwh"]), f(r["sc_p_rated_mw"]) * 1e3
    dur = f(r["period_duration_ss_s"])
    duty = 0.45 * 0.75 + 0.15 * 0.35 + 0.25 * 0.15 + 0.15 * 0.0
    ann_f = 8760.0 * 3600.0 / dur * duty
    efc = f(r["e_bess_throughput_ss_kwh"]) * ann_f / (2.0 * e_b)
    life = min(15.0, 6000.0 / efc)
    a = sum(1.05 ** -t for t in range(1, 16))
    price = 19200.0 / 1.1193
    cells, pcs_b, sc_c, pcs_s = 135.0 * e_b, 85.0 * p_b, price * e_sc, 110.0 * p_sc
    pv_aug, k = 0.0, 1
    while k * life < 15.0 - 1e-9:
        pv_aug += 105.0 * e_b * 0.96 ** min(k * life, 10.0) * 1.05 ** -(k * life)
        k += 1
    sc_cyc = f(r["e_sc_throughput_ss_kwh"]) * ann_f / (2.0 * e_sc)
    sc_life = min(15.0, 1e6 / sc_cyc)
    pv_scr, k = 0.0, 1
    while k * sc_life < 15.0 - 1e-9:
        pv_scr += sc_c * 1.05 ** -(k * sc_life)
        k += 1
    loss = f(r["e_loss_hess_ss_kwh"]) * ann_f * 0.135 * a
    om = (0.025 * cells + 0.010 * sc_c + 0.020 * (pcs_b + pcs_s)) * a
    tco_hand = (cells + pcs_b + sc_c + pcs_s + pv_aug + pv_scr + loss + om) / (20.0 * 1e3)
    mine = E3.tco(sweep[("C2", 90.0)], doe_params("base", C.E4F_SC_MODULE_DOE_EUR_PER_KWH, 15.0, 0), "hess")["tco_total_eur"] / E3.P_IT_KW
    assert abs(tco_hand - mine) <= TOL * abs(mine), (tco_hand, mine)
    return tco_hand


def check_doe_reproduces_exp3(doe_rows):
    """The 11 000 EUR/kWh / Base-calendar / residual-0 rows must equal the audited Exp #3 values (rel 1e-9)."""
    n = 0
    for r in doe_rows:
        if r["sc_price_label"] == "base_11000" and r["variant"] == "base15_res0":
            if r["record_type"] == "design":
                assert abs(r["tco_eur_per_kw_it"] - r["exp3_audited_tco_eur_per_kw_it"]) <= TOL * r["exp3_audited_tco_eur_per_kw_it"], r
                n += 1
            elif r["record_type"] == "tau_rule":
                assert r["tau_star_changed_flag"] == 0 and abs(r["delta_vs_exp3_audited_eur_per_kw_it"]) <= TOL * r["exp3_audited_tco_eur_per_kw_it"], r
                n += 1
            else:
                assert r["ranking_changed_flag"] == 0
                n += 1
    return n


def check_a1_reproduces_4d(ctx, d4, scenario="base", modes=("fcr_only", "stacked", "ps_only")):
    """With the 4D inputs (LER 0.25, realisation 1, demand charge and duration of the 4D scenario) the audit sweep must equal the audited 4D optimum."""
    n = 0
    for mode in modes:
        cp = E4.dual_use_case_params(scenario)
        _z, opt, _p = sweep_case(ctx, cp, mode, C.FCR_LER_ENERGY_H_PER_DIRECTION, 1.0)
        ref = d4[(scenario, mode)]
        assert abs(opt["net"] - f(ref["net_npv_eur"])) <= TOL * max(1.0, abs(f(ref["net_npv_eur"]))), (mode, opt["net"], ref["net_npv_eur"])
        assert abs(opt["ex_mwh"] - f(ref["extra_bess_energy_mwh"])) <= 1e-9
        n += 1
    return n


# ============================================================================ main
def hand_tco_row_eur_per_kw_it(r, duty_frac):
    """Independent hand TCO (Base prices, residual 0) of one periodic sweep row (any controller)."""
    e_b, p_b = f(r["bess_e_rated_mwh"]) * 1e3, f(r["bess_p_rated_mw"]) * 1e3
    e_sc, p_sc = f(r["sc_e_rated_kwh"]), f(r["sc_p_rated_mw"]) * 1e3
    ann_f = 8760.0 * 3600.0 / f(r["period_duration_ss_s"]) * duty_frac
    life = min(15.0, 6000.0 / (f(r["e_bess_throughput_ss_kwh"]) * ann_f / (2.0 * e_b)))
    a = sum(1.05 ** -t for t in range(1, 16))
    cells, pcs_b, sc_c, pcs_s = 135.0 * e_b, 85.0 * p_b, 11000.0 * e_sc, 110.0 * p_sc
    pv_aug, k = 0.0, 1
    while k * life < 15.0 - 1e-9:
        pv_aug += 105.0 * e_b * 0.96 ** min(k * life, 10.0) * 1.05 ** -(k * life)
        k += 1
    sc_life = min(15.0, 1e6 / (f(r["e_sc_throughput_ss_kwh"]) * ann_f / (2.0 * e_sc)))
    pv_scr, k = 0.0, 1
    while k * sc_life < 15.0 - 1e-9:
        pv_scr += sc_c * 1.05 ** -(k * sc_life)
        k += 1
    loss = f(r["e_loss_hess_ss_kwh"]) * ann_f * 0.135 * a
    om = (0.025 * cells + 0.010 * sc_c + 0.020 * (pcs_b + pcs_s)) * a
    return (cells + pcs_b + sc_c + pcs_s + pv_aug + pv_scr + loss + om) / (20.0 * 1e3)


def run_c2b(verbose=True):
    """C2b TCO on the full 15-point Regime-2 (0.1 MW/s) grid, Low/Base/High duty, vs the audited C1 / C2 rows of exp3_tco_tau_sweep_0p1mws.csv."""
    c2b_sweep, _a, taus_s = E3.load_designs(os.path.join(RES, C.EXP4F_C2B_CSV))
    ref_rows = [r for r in E4.load_rows("exp3_tco_tau_sweep_0p1mws.csv") if str(r["status"]) == E4.FEAS]
    ref = {(r["controller"], f(r["tau_s"]), r["duty_case"]): f(r["tco_total_eur_per_kw_it"]) for r in ref_rows}
    ref_star = {(r["controller"], r["duty_case"]): f(r["tau_s"]) for r in ref_rows if int(f(r["is_tau_decision_rule_2pct_flag"] or 0)) == 1}
    ref_sweep, _a2, ref_taus = E3.load_designs(os.path.join(RES, C.TAU_SWEEP_REGIME2_CSV), allow_infeasible=True)
    assert list(ref_taus) == list(taus_s)
    out, summ = [], []
    for duty in DUTIES:
        P = E3.duty_params(duty)
        # references reproduce the audited CSV exactly
        for ctrl in ("C1", "C2"):
            for t in [t_ for t_ in taus_s if (ctrl, t_, duty) in ref]:
                mine = E3.tco(ref_sweep[(ctrl, t)], P, "hess")["tco_total_eur"] / E3.P_IT_KW
                assert abs(mine - ref[(ctrl, t, duty)]) <= TOL * ref[(ctrl, t, duty)], (ctrl, t, duty)
        tcs = [E3.tco(c2b_sweep[("C2B", t)], P, "hess") for t in taus_s]
        vals = [x["tco_total_eur"] for x in tcs]
        i_dec, i_min = E3.pick_index(vals, E3.RULE_DECISION), E3.pick_index(vals, E3.RULE_GLOBAL)
        for k, t in enumerate(taus_s):
            x, d = tcs[k], c2b_sweep[("C2B", t)]
            kw = E3.P_IT_KW
            out.append(dict(
                regime="R2_0p1mws", sst_ramp_mw_per_s=C.SST_RAMP_REGIME2_MW_PER_S, controller="C2B", tau_s=t, duty_case=duty,
                duty_stress_frac=P["duty_frac"], tco_eur_per_kw_it=x["tco_total_eur"] / kw, tco_eur=x["tco_total_eur"],
                capex_bess_energy_eur_per_kw_it=x["capex_bess_cells_eur"] / kw, capex_bess_power_eur_per_kw_it=x["capex_bess_dcdc_eur"] / kw,
                capex_sc_energy_eur_per_kw_it=x["capex_sc_cells_eur"] / kw, capex_sc_power_eur_per_kw_it=x["capex_sc_dcdc_eur"] / kw,
                pv_lfp_augmentation_eur_per_kw_it=x["pv_lfp_augmentation_eur"] / kw, pv_sc_replacement_eur_per_kw_it=x["pv_sc_replacement_eur"] / kw,
                pv_losses_opex_eur_per_kw_it=x["pv_losses_opex_eur"] / kw, pv_fixed_om_eur_per_kw_it=x["pv_fixed_om_eur"] / kw,
                efc_per_yr=x["efc_per_yr"], lfp_life_years=x["lfp_life_years"], sc_life_years=x["sc_life_years"],
                bess_e_rated_mwh=d.e_b_mwh, sc_e_rated_kwh=d.e_sc_kwh,
                is_tau_decision_rule_2pct_flag=int(k == i_dec), is_tau_global_min_flag=int(k == i_min),
                tau_global_min_at_grid_edge_flag=int(k == i_min and i_min in (0, len(taus_s) - 1)),
                c1_audited_tco_eur_per_kw_it=ref.get(("C1", t, duty), NA), c2_audited_tco_eur_per_kw_it=ref.get(("C2", t, duty), NA),
                c2b_minus_c1_same_tau_eur_per_kw_it=(x["tco_total_eur"] / kw - ref[("C1", t, duty)]) if ("C1", t, duty) in ref else NA,
                c2b_minus_c2_same_tau_eur_per_kw_it=(x["tco_total_eur"] / kw - ref[("C2", t, duty)]) if ("C2", t, duty) in ref else NA,
                note="C2b = C2 + BESS-assisted SC SoC guard (sim-engineer CSV); same E3.tco engine, Base prices, residual 0, HESS basis; "
                     "tau* = decision rule (smallest tau within 2 % of grid min)"))
        c2b_star, c2b_v = taus_s[i_dec], vals[i_dec] / E3.P_IT_KW
        c1_star, c2_star = ref_star[("C1", duty)], ref_star[("C2", duty)]
        summ.append(dict(duty=duty, c2b_tau=c2b_star, c2b=c2b_v, c2b_min_tau=taus_s[i_min], edge=int(i_min in (0, len(taus_s) - 1)),
                         c1_tau=c1_star, c1=ref[("C1", c1_star, duty)], c2_tau=c2_star, c2=ref[("C2", c2_star, duty)]))
    return out, summ, dict(sweep=c2b_sweep, taus=taus_s)


def step_c2b():
    out, summ, ctx = run_c2b()
    raw = next(r for r in E4.load_rows(C.EXP4F_C2B_CSV) if f(r["tau_s"]) == 30.0)
    hand = hand_tco_row_eur_per_kw_it(raw, E3.duty_factor("base"))
    mine = next(o for o in out if o["tau_s"] == 30.0 and o["duty_case"] == "base")["tco_eur_per_kw_it"]
    assert abs(hand - mine) <= TOL * abs(mine), (hand, mine)
    results_io.write_csv(C.E4F_C2B_TCO_CSV, out)
    print(f"[check] C1/C2 references reproduce audited exp3_tco_tau_sweep_0p1mws.csv (rel {TOL:g}); hand C2B@30 s Base = {hand:.9f} EUR/kW IT")
    for s_ in summ:
        print("  ", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in s_.items()})
    print(f"[write] {C.E4F_C2B_TCO_CSV}: {len(out)} rows")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a1", action="store_true")
    ap.add_argument("--doe", action="store_true")
    ap.add_argument("--c2b", action="store_true")
    a = ap.parse_args()
    if a.c2b:
        step_c2b()
        return
    do_a1, do_doe = a.a1 or not (a.a1 or a.doe), a.doe or not (a.a1 or a.doe)
    assert abs(E3.annuity_years(C.WACC) - E3.ANNUITY_REF_5PCT_15Y) < E3.ANNUITY_REF_TOL
    if do_a1:
        ctx, rows, d4 = run_a1()
        assert all(int(r["credited_to_like_for_like_gap_flag"]) == 0 for r in rows)
        results_io.write_csv(C.E4F_DUAL_USE_CSV, rows)
        print(f"[check] A1 reproduces Exp #4D (base scenario, 3 modes) : {check_a1_reproduces_4d(ctx, d4)} optima exact")
        print(f"[check] A1 hand recompute net NPV: {hand_check_a1(ctx, rows):.6f} EUR")
        print(f"[write] {C.E4F_DUAL_USE_CSV}: {len(rows)} rows, tau* = {ctx['tau_star_s']:g} s, E0 = {ctx['base']['e0_mwh']:.4f} MWh")
    if do_doe:
        sweep, _ac, taus_s = E3.load_designs()
        rows, _ctx = run_doe(sweep, taus_s)
        n = check_doe_reproduces_exp3(rows)
        results_io.write_csv(C.E4F_DOE_CSV, rows)
        print(f"[check] DOE at 11 000 EUR/kWh reproduces audited Exp #3 ({n} rows, rel {TOL:g}); hand TCO DOE C2@90 = {hand_check_doe(sweep):.9f} EUR/kW IT")
        print(f"[write] {C.E4F_DOE_CSV}: {len(rows)} rows")


if __name__ == "__main__":
    main()
