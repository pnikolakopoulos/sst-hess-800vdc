"""Experiment #3 techno-economics (econ-modeler): 15-year TCO of the HESS (LFP BESS + supercapacitors).

Reads ONLY  results/exp3_tau_sweep_c1_c2.csv  and  results/exp3_ac_vs_dc_physics.csv  (simulation outputs) and
src/config.py (every price / life / efficiency / duty value / solver range).  No physics is re-run.
Status: PROVISIONAL until physics-auditor returns PASS.

Outputs (every header carries its unit; money = real 2026 EUR):
    results/exp3_tco_tau_sweep.csv        TCO breakdown, C1 / C2 x 15 tau x 3 duty scenarios (Base costs)
    results/exp3_dc_vs_ac_tco.csv         DC-coupled (800 V) vs AC-coupled (20 kV), decomposition, GB200 benchmark
    results/exp3_tornado_sensitivity.csv  one-at-a-time sensitivity around the Base case (+ 2 bounding sensitivities)
    results/exp3_breakeven.csv            switching values (bisection, tau re-selected in every evaluation)
    results/exp3_c2_vs_c1_component_delta.csv  per-component dTCO C2-C1 (SC-price investigation, 3 sensitivity cases)
    results/exp3_econ_assumptions.csv     conventions + every price input with its source row

HEADER UNIT CONVENTION (one convention everywhere)
    Columns of fixed unit end with the unit: _eur, _meur, _eur_per_kw_it, _eur_per_kwh, _eur_per_kw, _s, _y / _years,
    _mwh, _kwh, _mw, _frac (dimensionless fraction), _pct, _flag (0/1), _cycles_per_yr, _count.
    Long-format files whose rows carry different units (tornado, breakeven, assumptions) use  <name>_in_unit  columns
    together with a  param_unit  column that names the unit of that row.  Metric columns are always _eur_per_kw_it.
    'low' / 'high' are VALUE conventions (lower / higher numeric value of the parameter), NOT favourability.

CONVENTIONS (all binding, see also assumptions CSV)
---------------------------------------------------
 1. Time: t = 0 is COD 2029; all initial CAPEX at t = 0; annual flows (losses OPEX, fixed O&M) at t = 1..15;
    every cash flow x (1 + WACC)^(-t)  (config.discount_factor).  Horizon 15 y (config.HORIZON_YEARS).
 2. Annualisation of the 300 s stress test:
        annual quantity = run quantity x (8760 x 3600 / profile_duration_s) x duty stress factor
    (config.annualise_throughput_mwh).  Duty stress factor of a scenario = sum_mode time_share x mode_stress
    (config.DUTY_*; High = 1.00 x LOAD_FACTOR = 0.75, Base = 0.4275, Low = 0.155).  It scales BESS / SC
    throughput (-> EFC_yr, SC cycles/yr) AND the storage-path loss energy.  The per-mode factors are Low-Estimate.
    EXCEPTION (system basis only): the SST pass on the IT load is annualised with LOAD_FACTOR (IT energy), not with the
    stress factor (the stress factor describes storage cycling, not how much IT energy flows through the SST).
 3. LFP: EFC_yr = E_thru_yr / (2 E_nom);  life L = min(calendar, EFC_limit / EFC_yr)  (config.lfp_life_years).
    Replacement of cells/modules at augmentation price (EUR/kWh x E_rated) at t = L, 2L, ... with t STRICTLY < 15
    (a unit bought at t = 15 would only serve beyond the horizon, so it is not bought; the last unit's unused life
    is credited as residual).  Event times are continuous (not rounded to whole years); discounting at the exact t.
    Augmentation price C(t) = C_2029 x (1 + learning)^min(t, LEARN_LAST - LEARN_FIRST): learning (negative) applies
    over the config window 2029-2039 (t = 10 y) and the price is HELD FLAT afterwards (flagged decision: config states
    the learning window ends 2039; extrapolating a -4 %/y decline to 2044 is not supported by any input).
 4. Residual value at t = 15 (credit, discounted with DF(15), reported separately, negative sign in the TCO).
    BASE CASE: NO RESIDUAL CREDIT (Chief Engineer decision, config.RESIDUAL_CREDIT_IN_BASE_FLAG = 0; pv_residual_credit_eur = 0).
    The rule below is kept only as the optional bounding sensitivity 'with_residual_credit' (residual_scale_frac = 1):
        residual = (remaining life of the last installed unit / its life) x purchase price of that unit
    (linear, straight-line; initial LFP unit = rack EUR/kWh x E, replacement unit = augmentation price at its date).
    Same rule for supercapacitors (price constant, real, no learning curve).  Power electronics: life = 15 y,
    no replacement, no residual.  Bounding sensitivity: residual_scale_frac = 1 adds the credit (LFP and SC).
 5. SC life = min(SC calendar life, 1e6 / SC cycles_yr), SC cycles_yr = EFC_SC = annual SC throughput / (2 E_SC_rated)
    (annual = run x 8760x3600/duration x duty stress factor; throughput = charge + discharge).  NOTE: this
    counts shallow, high-frequency SC throughput as EQUIVALENT FULL cycles against a full-depth limit (conservative /
    model-driven).  Bounding sensitivity: sc_cycle_limit_cycles = inf gives SC life = calendar life only.
 6. Loss OPEX = annual loss energy x electricity price, PV over t = 1..15.  Task 1 / tornado a,b: HESS loss
    e_loss_adj_hess_kwh (equal-end-state basis, "hess" basis).  DC vs AC comparison ("system" basis): HESS/storage-path
    loss (duty-annualised) + SST pass e_sst_out x (1/ETA_SST - 1) annualised with LOAD_FACTOR.  Absolute "system"
    TCO values are a COMPARISON BASIS ONLY (they include the common SST pass on the IT load), not HESS TCO.
 7. Fixed O&M = fraction x initial CAPEX per year (BESS cells+racks 2.5 %, SC cells 1.0 %, power electronics 2.0 %,
    config.OM_*), PV over t = 1..15 (no O&M on replacement CAPEX).
 8. CAPEX BESS = LFP rack EUR/kWh x E_rated + DC/DC BESS EUR/kW x P_rated;  CAPEX SC = SC EUR/kWh x E_sc + DC/DC SC
    EUR/kW x P_sc_rated.  AC-coupled: power conversion = AC total EUR/kW (PCS + MV trafo + switchgear) x
    (P_bess_rated + P_sc_rated) of the AC node design.
 9. Money reported in M EUR (project, 20 MW IT) and EUR/kW IT (divided by P_IT in kW).
10. tau grid = config.TAU_SWEEP_FINE_S (15 points, 1..240 s).  TCO still falls to the grid edge, so two selections are
    reported: global_min (grid argmin = edge) and decision_rule_2pct = smallest tau within 2 % of the grid minimum.
    The decision-rule tau is NOT an optimum: BESS of 0.1-0.2 MWh results from the 300 s profile only (no N-1 / long events).
11. AC-COUPLED RESULTS ARE A LOWER BOUND: they exclude the cost of an SST with <= 2 ms lag and ~250 MW/s dP/dt, the only
    condition under which the AC case (ii) design is FEASIBLE (exp3_ac_vs_dc_physics.csv).
12. ETA_SST is varied post-hoc in the tornado (SST-pass loss rescaled on the simulated SST output energy; dynamics are
    not re-simulated; the SST share of the storage discharge path is neglected).

HAND CHECK (one Base row; _hand_check() asserts it): C2, tau = 5 s, Base duty (factor 0.4275), HESS basis
    E_bess = 1.728740718 MWh, P_bess = 3.457481436 MW, E_sc = 11.49767486 kWh, P_sc = 5.868124322 MW
    capex_bess_cells = 135 x 1728.740718       = 233 380 EUR      capex_bess_dcdc = 85 x 3457.481436  = 293 886 EUR
    capex_sc_cells   = 11000 x 11.49767486     = 126 474 EUR      capex_sc_dcdc   = 110 x 5868.124322 = 645 494 EUR
    annual factor = 31 536 000 / 300.001 x 0.4275 = 44 937.7;  BESS thr = 46.22799218 kWh x 44 937.7 = 2 077.4 MWh/yr
    EFC_yr = 2077.4 / (2 x 1.728740718) = 600.8 ;  L_lfp = min(15, 6000/600.8 = 9.99) = 9.99 y -> 1 augmentation (t = 9.99)
    annuity(5 %, 15 y) = 10.3797;  loss OPEX = 3.678180139 kWh x 44 937.7 x 0.135 x 10.3797 = 231.6 kEUR
    (numbers rounded here; the assertion in _hand_check recomputes them with full precision).
"""
from __future__ import annotations

import copy
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import results_io  # noqa: E402
from run_experiment import read_csv_rows  # noqa: E402

# ----------------------------------------------------------------------------- module constants (no physics values)
P_IT_KW = C.P_IT_MW * C.KW_PER_MW
HORIZON_Y = float(C.HORIZON_YEARS)
LEARN_YEARS = float(C.LFP_LEARNING_LAST_YEAR - C.LFP_LEARNING_FIRST_YEAR)   # learning window [y]
TOL_TIME_Y = 1e-9                  # numerical slack for 't < horizon' tests
TOL_SUM_EUR = 1e-6                 # assertion tolerance, tco_total == sum of components [EUR]
RULE_DECISION = "decision_rule_2pct"
RULE_GLOBAL = "global_min"
RULES = (RULE_DECISION, RULE_GLOBAL)
BISECT_ITER = 70
SCAN_POINTS = 400                  # grid points for tau-shift scans
SST_GAP_ABS_EUR_PER_KW_IT = abs(C.SST_GAP_EXACT_EUR_PER_KW_IT)
ANNUITY_REF_5PCT_15Y = 10.3797     # check value (Static baseline / task statement), 5 %, 15 y
ANNUITY_REF_TOL = 5e-5
AC_LOWER_BOUND_NOTE = "lower bound: excludes cost of SST with <=2 ms lag and ~250 MW/s dP/dt"
AC_FEASIBLE_NOTE = ("AC-coupled storage is only FEASIBLE (V_dc in 760-840 V, no chopper) with SST lag <= 2 ms and "
                    "~250-262 MW/s SST dP/dt (DC case: 0.5 MW/s ramp); " + AC_LOWER_BOUND_NOTE)
DECISION_RULE_NOTE = ("decision rule tau (smallest tau within 2 % of grid min), not an optimum; BESS 0.1-0.2 MWh from the "
                      "300 s profile only, no N-1 / long events")
AC_SINGLE_PERIOD_NOTE = ("AC designs single-period sized (AC loss / throughput = the existing single-period AC run quantities "
                         "annualised with profile_duration_s); for the LPF split the periodic re-sizing at tau = 5 s is 0.00 % in "
                         "Regime 1 (C1), so the headline like-for-like comparison is unaffected. AC loss basis = single-period "
                         "equal-end-state run, DC = converged steady-state period; basis difference ~ +/-0.2 EUR/kW IT on the "
                         "headline (< 1 %). tau = 5 s reproduces Exp #2 exactly only for C1; C2 SC power is +0.5 % under periodic sizing")
ABSOLUTE_BASIS_NOTE = ("absolute TCO columns = comparison basis only (include the common SST pass on the IT load, "
                       "annualised with LOAD_FACTOR), not HESS TCO")
TORNADO_NOTE = ("low/high = lower/higher numeric parameter value, not favourability; tau_star columns = C2 selection on "
                "the 15-point grid (rule in tau_rule); *_c1_* = C1 selection; ETA_SST varied post-hoc (SST-pass loss "
                "rescaled, no re-simulation); AC design fixed at the only FEASIBLE tau (5 s, SST 2 ms)")
AC_PRIMARY_ID = "AC-ii-tau5-sst2ms-x1"      # first FEASIBLE AC case (ii) design = headline AC design
AC_PRIMARY_TAU_S = 5.0
ROLE_HEADLINE = "headline_coupling_effect"
ROLE_LIKE = "coupling_effect_like_for_like_variant"
ROLE_CTRL = "coupling_plus_controller_not_attributable_to_coupling_alone"
ROLE_CTRL_TAU = "coupling_plus_controller_plus_tau_not_attributable_to_coupling_alone"
RES = results_io.RESULTS
SWEEP_CSV = os.path.join(RES, "exp3_tau_sweep_c1_c2.csv")
PHYS_CSV = os.path.join(RES, "exp3_ac_vs_dc_physics.csv")
SENS_CASES = {   # bounding sensitivities (parameter overrides on the Base parameter set)
    "base": {},
    "sc_calendar_life_only": {"sc_cycle_limit_cycles": float("inf")},
    "with_residual_credit": {"residual_scale_frac": 1.0},
}


# ============================================================================ inputs
def to_float(x) -> float:
    return float(x)


class Design:
    """One sized HESS design with the run quantities of the 300 s profile (units in the names)."""

    def __init__(self, ident, coupling, ctrl, tau_s, row, status="FEASIBLE", sst_tau_s=C.SST_TAU_S):
        self.ident, self.coupling, self.ctrl, self.tau_s = ident, coupling, ctrl, tau_s
        self.status, self.sst_tau_s = status, sst_tau_s
        self.sst_dur_s = to_float(row["profile_duration_s"])      # duration of the single-period SST-energy quantity
        self.dur_s = self.sst_dur_s                                # annualisation duration of throughput / loss quantities
        self.e_b_mwh = to_float(row["bess_e_rated_mwh"])
        self.p_b_kw = to_float(row["bess_p_rated_mw"]) * C.KW_PER_MW
        self.e_sc_kwh = to_float(row["sc_e_rated_kwh"])
        self.p_sc_kw = to_float(row["sc_p_rated_mw"]) * C.KW_PER_MW
        # Regime 2 (periodic sizing) rows carry converged steady-state columns (*_ss): use them (delta_e_stored_ss ~ 0,
        # so no equal-end-state correction is needed); Regime 1 rows use the single-period columns.
        self.periodic_sizing = "e_bess_throughput_ss_kwh" in row
        if self.periodic_sizing:                                   # steady-state columns refer to one converged period
            self.dur_s = to_float(row["period_duration_ss_s"])
        sfx = "_ss" if self.periodic_sizing else ""
        self.thr_b_run_mwh = to_float(row[f"e_bess_throughput{sfx}_kwh"]) / C.KWH_PER_MWH
        self.thr_sc_run_kwh = to_float(row[f"e_sc_throughput{sfx}_kwh"])
        self.periods_to_converge_count = to_float(row["periods_to_converge"] or "nan") if "periods_to_converge" in row else float("nan")
        nan = float("nan")
        self.bess_share_frac = to_float(row["bess_throughput_share_frac"]) if "bess_throughput_share_frac" in row else nan
        self.sc_share_frac = to_float(row["sc_throughput_share_frac"]) if "sc_throughput_share_frac" in row else nan
        if coupling == "DC":     # DC rows come from the sweep CSV: storage-path loss = HESS loss (equal-end-state)
            self.loss_path_run_kwh = to_float(row["e_loss_hess_ss_kwh"] if self.periodic_sizing else row["e_loss_adj_hess_kwh"])
            self.e_sst_run_kwh = to_float(row["e_sst_kwh"])
        else:                    # AC rows: system loss minus the SST pass (re-added with ETA_SST in tco())
            self.e_sst_run_kwh = to_float(row["e_sst_out_kwh"])
            self.loss_path_run_kwh = to_float(row["e_loss_system_adj_kwh"]) - to_float(row["e_loss_sst_kwh"])
        self.sc_soc_final_pct = to_float(row["sc_soc_final_pct"]) if "sc_soc_final_pct" in row else nan
        self.delta_e_stored_kwh = to_float(row["delta_e_stored_kwh"]) if "delta_e_stored_kwh" in row else nan
        self.eta_bess_path_frac = to_float(row.get("eta_bess_to_bus_oneway_frac", "nan") or "nan")
        self.eta_sc_path_frac = to_float(row.get("eta_sc_to_bus_oneway_frac", "nan") or "nan")


def load_designs(sweep_csv=SWEEP_CSV, allow_infeasible=False):
    sweep = {}
    for r in read_csv_rows(sweep_csv):
        assert allow_infeasible or r["status"] == "FEASIBLE", r["controller"] + r["tau_s"]
        sweep[(r["controller"], to_float(r["tau_s"]))] = Design(
            f'{r["controller"]}-tau{r["tau_s"]}', "DC", r["controller"], to_float(r["tau_s"]), r, status=r["status"])
    ac = {}
    for r in read_csv_rows(PHYS_CSV):
        if r["coupling"] == "AC" and r["case"] == "AC-ii":
            ac[r["case_id"]] = Design(r["case_id"], "AC", "LPF(C1-equiv)", to_float(r["lpf_tau_s"]), r,
                                      status=r["status"], sst_tau_s=to_float(r["sst_tau_s"]))
    taus_s = sorted({k[1] for k in sweep})
    assert tuple(taus_s) == tuple(sorted(C.TAU_SWEEP_FINE_S)), "tau grid differs from config"
    return sweep, ac, taus_s


# ============================================================================ parameters
def base_params(case_of: dict | None = None) -> dict:
    """Parameter dict (all keys carry their unit). 'case_of' maps a selector to 'low'/'base'/'high' of the config cases."""
    cs = {k: "base" for k in ("rack", "aug", "lr", "sc", "dcdc_b", "dcdc_s", "ac", "sc_cal", "efc", "lfp_cal", "eta")}
    cs.update(case_of or {})
    return dict(
        rack_eur_per_kwh=C.LFP_RACK_EUR_PER_KWH[cs["rack"]], aug_eur_per_kwh=C.LFP_AUGMENTATION_EUR_PER_KWH[cs["aug"]],
        learn_frac_per_yr=C.LFP_LEARNING_FRAC_PER_YR[cs["lr"]], sc_eur_per_kwh=C.SC_MODULE_EUR_PER_KWH[cs["sc"]],
        dcdc_b_eur_per_kw=C.DCDC_BESS_EUR_PER_KW[cs["dcdc_b"]], dcdc_s_eur_per_kw=C.DCDC_SC_EUR_PER_KW[cs["dcdc_s"]],
        ac_eur_per_kw=C.AC_COUPLED_TOTAL_EUR_PER_KW[cs["ac"]], sc_cal_y=C.SC_CALENDAR_LIFE_YEARS_CASES[cs["sc_cal"]],
        efc_limit_efc=C.LFP_EFC_LIMIT_CASES[cs["efc"]], lfp_cal_y=C.LFP_CALENDAR_LIFE_YEARS_CASES[cs["lfp_cal"]],
        duty_frac=duty_factor("base"), wacc_frac=C.WACC, price_eur_per_kwh=C.ELECTRICITY_EUR_PER_KWH,
        eta_sst_frac=C.ETA_SST_FRAC[cs["eta"]], overhead_frac=C.GB200_SMOOTHING_ENERGY_OVERHEAD_FRAC,
        training_share_frac=training_share("base"),
        sc_cycle_limit_cycles=C.SC_CYCLE_LIFE_CYCLES, residual_scale_frac=float(C.RESIDUAL_CREDIT_IN_BASE_FLAG))


def with_param(P, key, value):
    Q = copy.deepcopy(P)
    Q[key] = value
    return Q


def duty_params(duty_case: str, P: dict | None = None) -> dict:
    Q = copy.deepcopy(P) if P else base_params()
    Q["duty_frac"], Q["training_share_frac"] = duty_factor(duty_case), training_share(duty_case)
    return Q


def duty_factor(case: str) -> float:
    mix = C.DUTY_TIME_MIX_FRAC[case]
    assert abs(sum(mix.values()) - 1.0) < 1e-12, "duty time mix must sum to 1"
    return sum(mix[m] * C.DUTY_STRESS_FRAC_PER_MODE[m] for m in C.DUTY_MODES)


def training_share(case: str) -> float:
    return sum(C.DUTY_TIME_MIX_FRAC[case][m] for m in C.DUTY_TRAINING_MODES)


def annuity_years(wacc_frac: float) -> float:
    """sum_{t=1..15} (1 + WACC)^(-t)  [years of annual cash flow]."""
    return sum(C.discount_factor(t, wacc_frac) for t in range(1, C.HORIZON_YEARS + 1))


# ============================================================================ TCO engine
def replacement_times_y(life_y: float) -> list:
    """t = L, 2L, ... strictly inside the horizon (t < 15)."""
    out, k = [], 1
    while k * life_y < HORIZON_Y - TOL_TIME_Y:
        out.append(k * life_y)
        k += 1
    return out


def _unit_stream(life_y, initial_cost_eur, price_at_eur, wacc_frac):
    """PV of replacement purchases and PV of the (unscaled) residual credit of the last installed unit.
    price_at_eur(t_y) = purchase cost [EUR] of a replacement unit bought at time t_y."""
    times_y = replacement_times_y(life_y)
    pv_repl_eur = sum(price_at_eur(t) * C.discount_factor(t, wacc_frac) for t in times_y)
    t_last_y = times_y[-1] if times_y else 0.0
    cost_last_eur = price_at_eur(t_last_y) if times_y else initial_cost_eur
    remaining_y = max(0.0, t_last_y + life_y - HORIZON_Y)
    resid_eur = remaining_y / life_y * cost_last_eur
    return pv_repl_eur, resid_eur * C.discount_factor(HORIZON_Y, wacc_frac), len(times_y)


def tco(d: Design, P: dict, basis: str = "hess") -> dict:
    """Full TCO of a design [EUR]. basis: 'hess' (storage-path loss only) or 'system' (+ SST pass on the IT load)."""
    out = {}
    out["capex_bess_cells_eur"] = P["rack_eur_per_kwh"] * d.e_b_mwh * C.KWH_PER_MWH
    out["capex_sc_cells_eur"] = P["sc_eur_per_kwh"] * d.e_sc_kwh
    if d.coupling == "DC":
        out["capex_bess_dcdc_eur"] = P["dcdc_b_eur_per_kw"] * d.p_b_kw
        out["capex_sc_dcdc_eur"] = P["dcdc_s_eur_per_kw"] * d.p_sc_kw
    else:
        out["capex_bess_dcdc_eur"] = P["ac_eur_per_kw"] * d.p_b_kw     # AC chain (PCS + MV trafo + switchgear) on BESS power
        out["capex_sc_dcdc_eur"] = P["ac_eur_per_kw"] * d.p_sc_kw      # same on SC power
    annual_factor_1 = C.annualise_throughput_mwh(1.0, d.dur_s, P["duty_frac"])   # 8760*3600/duration * duty (dimensionless)
    thr_b_year_mwh = d.thr_b_run_mwh * annual_factor_1
    efc_per_yr = C.efc_per_year(thr_b_year_mwh, d.e_b_mwh)
    life_lfp_y = C.lfp_life_years(efc_per_yr, P["lfp_cal_y"], P["efc_limit_efc"])
    sc_cycles_per_yr = d.thr_sc_run_kwh * annual_factor_1 / (2.0 * d.e_sc_kwh)
    life_sc_y = C.sc_life_years(sc_cycles_per_yr, P["sc_cal_y"], P["sc_cycle_limit_cycles"])
    e_b_kwh = d.e_b_mwh * C.KWH_PER_MWH

    def aug_price_eur(t_y):
        return P["aug_eur_per_kwh"] * e_b_kwh * (1.0 + P["learn_frac_per_yr"]) ** min(t_y, LEARN_YEARS)

    pv_aug_eur, pv_res_lfp_eur, n_aug = _unit_stream(life_lfp_y, out["capex_bess_cells_eur"], aug_price_eur, P["wacc_frac"])
    sc_unit_eur = P["sc_eur_per_kwh"] * d.e_sc_kwh
    pv_scr_eur, pv_res_sc_eur, n_scr = _unit_stream(life_sc_y, sc_unit_eur, lambda t_y: sc_unit_eur, P["wacc_frac"])
    out["pv_lfp_augmentation_eur"] = pv_aug_eur
    out["pv_sc_replacement_eur"] = pv_scr_eur
    out["pv_residual_credit_eur"] = -P["residual_scale_frac"] * (pv_res_lfp_eur + pv_res_sc_eur)
    annuity_y = annuity_years(P["wacc_frac"])
    loss_storage_year_kwh = d.loss_path_run_kwh * annual_factor_1
    loss_sst_year_kwh = 0.0
    if basis == "system":
        sst_factor_1 = C.annualise_throughput_mwh(1.0, d.sst_dur_s, C.LOAD_FACTOR)  # IT-load energy: LOAD_FACTOR, not stress
        loss_sst_year_kwh = d.e_sst_run_kwh * (1.0 / P["eta_sst_frac"] - 1.0) * sst_factor_1
    loss_year_kwh = loss_storage_year_kwh + loss_sst_year_kwh
    out["pv_losses_opex_eur"] = loss_year_kwh * P["price_eur_per_kwh"] * annuity_y
    capex_pe_eur = out["capex_bess_dcdc_eur"] + out["capex_sc_dcdc_eur"]
    om_year_eur = (C.OM_BESS_FRAC_PER_YR * out["capex_bess_cells_eur"] + C.OM_SC_FRAC_PER_YR * out["capex_sc_cells_eur"]
                   + C.OM_POWER_ELECTRONICS_FRAC_PER_YR * capex_pe_eur)
    out["pv_fixed_om_eur"] = om_year_eur * annuity_y
    comps = ("capex_bess_cells_eur", "capex_bess_dcdc_eur", "capex_sc_cells_eur", "capex_sc_dcdc_eur",
             "pv_lfp_augmentation_eur", "pv_sc_replacement_eur", "pv_residual_credit_eur", "pv_losses_opex_eur",
             "pv_fixed_om_eur")
    out["tco_total_eur"] = sum(out[k] for k in comps)
    out["_comps"] = comps
    out.update(lfp_life_years=life_lfp_y, n_lfp_augmentations_count=n_aug, efc_per_yr=efc_per_yr,
               sc_life_years=life_sc_y, n_sc_replacements_count=n_scr, sc_cycles_per_yr=sc_cycles_per_yr,
               loss_year_mwh=loss_year_kwh / C.KWH_PER_MWH, thr_b_year_mwh=thr_b_year_mwh)
    return out


def per_kw_it(eur: float) -> float:
    return eur / P_IT_KW


def gb200_pv_eur(P: dict) -> float:
    """PV of the GB200 software power-smoothing energy overhead (arXiv 2508.14318: 10.5 % extra energy) on the
    training share of the IT energy: P_IT x 8760 x LOAD_FACTOR x training share x overhead x price, PV 15 y."""
    e_year_kwh = P_IT_KW * C.HOURS_PER_YEAR * C.LOAD_FACTOR * P["training_share_frac"] * P["overhead_frac"]
    return e_year_kwh * P["price_eur_per_kwh"] * annuity_years(P["wacc_frac"])


# ============================================================================ tau selection
def pick_index(tco_vals_eur, rule):
    """global_min: grid argmin.  decision_rule_2pct: smallest tau (grid ascending) within TAU_DECISION_TOL_FRAC of the min."""
    i_min = min(range(len(tco_vals_eur)), key=lambda k: tco_vals_eur[k])
    if rule == RULE_GLOBAL:
        return i_min
    return next(k for k in range(len(tco_vals_eur)) if tco_vals_eur[k] <= tco_vals_eur[i_min] * (1.0 + C.TAU_DECISION_TOL_FRAC))


def tau_select(sweep, taus_s, ctrl, P, basis="hess", rule=RULE_GLOBAL):
    tco_vals_eur = [tco(sweep[(ctrl, t)], P, basis)["tco_total_eur"] for t in taus_s]
    return pick_index(tco_vals_eur, rule), tco_vals_eur


def refine_tau_s(taus_s, tco_vals_eur, i):
    """Parabolic vertex in ln(tau) through the 3 points around the grid minimum (INFO only); None at grid edge."""
    if i == 0 or i == len(taus_s) - 1:
        return None
    x = [math.log(taus_s[i + k]) for k in (-1, 0, 1)]
    y = [tco_vals_eur[i + k] for k in (-1, 0, 1)]
    d1, d2 = (y[1] - y[0]) / (x[1] - x[0]), (y[2] - y[1]) / (x[2] - x[1])
    a = (d2 - d1) / (x[2] - x[0])
    if a <= 0:
        return None
    b = d1 - a * (x[0] + x[1])
    return math.exp(-b / (2.0 * a))


def evaluate(P, sweep, ac, taus_s, rule=RULE_DECISION):
    """All decision metrics [EUR/kW IT] for one parameter set (tau re-selected for C1 and C2 on the HESS-loss basis)."""
    r = {}
    for ctrl in ("C1", "C2"):
        i, vals = tau_select(sweep, taus_s, ctrl, P, rule=rule)
        r[f"idx_{ctrl.lower()}"], r[f"tau_{ctrl.lower()}_s"], r[f"tco_{ctrl.lower()}_eur_per_kw_it"] = i, taus_s[i], per_kw_it(vals[i])
    r["d_c2_c1_eur_per_kw_it"] = r["tco_c2_eur_per_kw_it"] - r["tco_c1_eur_per_kw_it"]
    t_ac = per_kw_it(tco(ac[AC_PRIMARY_ID], P, "system")["tco_total_eur"])
    dc_c1_5 = per_kw_it(tco(sweep[("C1", AC_PRIMARY_TAU_S)], P, "system")["tco_total_eur"])
    dc_c2_sel = per_kw_it(tco(sweep[("C2", r["tau_c2_s"])], P, "system")["tco_total_eur"])
    r["d_ac_dc_c1_eur_per_kw_it"] = t_ac - dc_c1_5
    r["d_ac_dc_c2_eur_per_kw_it"] = t_ac - dc_c2_sel
    r["gb200_eur_per_kw_it"] = per_kw_it(gb200_pv_eur(P))
    return r


# ============================================================================ output 1: tau sweep
REGIMES = {   # regime id -> (grid / SST ramp limit [MW/s], notes carried into the CSV)
    "R1_0p5mws": (C.SST_RAMP_MW_PER_S,
                  "REGIME 1 (periodic sizing, converged limit cycle): steady-state *_ss throughput / loss columns, annualised with "
                  "period_duration_ss_s; delta_e_stored_ss ~ 0 so no equal-end-state correction"),
    "R2_0p1mws": (C.SST_RAMP_REGIME2_MW_PER_S,
                  "REGIME 2 (periodic sizing, converged limit cycle, one clean sim run): annual throughput from "
                  "e_bess/e_sc_throughput_ss_kwh (annualised with period_duration_ss_s) and loss OPEX from e_loss_hess_ss_kwh of a converged period "
                  "(delta_e_stored_ss ~ 0, so NO equal-end-state correction is needed); ratings from the CSV. C2's SST-driven "
                  "SC restoration is throttled by the 0.1 MW/s limiter, which forces a much larger SC for periodic operation "
                  "at large tau and makes tau >= 180 s INFEASIBLE (repeated operation: UVLO / SoC drift; excluded from tau "
                  "selection, TCO blank). C2 tau = 60-120 s are the weakest-supported feasible points (largest residual "
                  "drift, 16-33 periods to converge)"),
}


def run_tau_sweep(sweep, taus_s, regime="R1_0p5mws"):
    ramp_mw_per_s, regime_note = REGIMES[regime]
    rows = []
    for duty_case in C.DUTY_CASES:
        P = duty_params(duty_case)
        for ctrl in ("C1", "C2"):
            feas_s = [t for t in taus_s if sweep[(ctrl, t)].status == "FEASIBLE"]   # INFEASIBLE points excluded from selection
            i_min, vals = tau_select(sweep, feas_s, ctrl, P)
            i_dec = pick_index(vals, RULE_DECISION)
            tau_ref_s = refine_tau_s(feas_s, vals, i_min)
            vmin_eur = vals[i_min]
            plateau_s = [feas_s[k] for k in range(len(feas_s)) if vals[k] <= vmin_eur * (1.0 + C.TAU_PLATEAU_TOL_FRAC)]
            if 0 < i_min < len(feas_s) - 1:
                min_status = "interior"
            else:
                min_status = "grid_edge" if feas_s[i_min] in (taus_s[0], taus_s[-1]) else "edge_of_feasible_range"
            for tau_s in taus_s:
                d = sweep[(ctrl, tau_s)]
                if d.status != "FEASIBLE":
                    rows.append(dict(regime=regime, sst_ramp_mw_per_s=ramp_mw_per_s, controller=ctrl, tau_s=tau_s,
                                     duty_case=duty_case, duty_stress_frac=P["duty_frac"], status=d.status,
                                     periodic_sizing_flag=int(d.periodic_sizing),
                                     bess_e_rated_mwh=d.e_b_mwh, bess_p_rated_mw=d.p_b_kw / C.KW_PER_MW,
                                     sc_e_rated_kwh=d.e_sc_kwh, sc_p_rated_mw=d.p_sc_kw / C.KW_PER_MW,
                                     periods_to_converge_count=d.periods_to_converge_count,
                                     note="INFEASIBLE: excluded from tau selection, TCO blank; " + regime_note))
                    continue
                k = feas_s.index(tau_s)
                t = tco(d, P, "hess")
                row = dict(regime=regime, sst_ramp_mw_per_s=ramp_mw_per_s, controller=ctrl, tau_s=tau_s, duty_case=duty_case,
                           duty_stress_frac=P["duty_frac"], status=d.status, periodic_sizing_flag=int(d.periodic_sizing),
                           periods_to_converge_count=d.periods_to_converge_count,
                           tau_global_min_status=min_status if k == i_min else "",
                           is_tau_global_min_flag=int(k == i_min),
                           is_tau_decision_rule_2pct_flag=int(k == i_dec),
                           in_plateau_1pct_flag=int(vals[k] <= vmin_eur * (1.0 + C.TAU_PLATEAU_TOL_FRAC)),
                           tco_above_min_pct=(vals[k] / vmin_eur - 1.0) * C.PCT,
                           plateau_1pct_tau_range_s=(f"{plateau_s[0]:g}-{plateau_s[-1]:g}" if k == i_min else ""),
                           tau_global_min_at_grid_edge_flag=int(k == i_min and min_status != "interior"),
                           tau_parabolic_info_s=(tau_ref_s if (k == i_min and tau_ref_s and min_status == "interior") else ""),
                           sc_soc_final_pct=d.sc_soc_final_pct, delta_e_stored_kwh=d.delta_e_stored_kwh,
                           bess_throughput_share_frac=d.bess_share_frac, sc_throughput_share_frac=d.sc_share_frac,
                           bess_e_rated_mwh=d.e_b_mwh, bess_p_rated_mw=d.p_b_kw / C.KW_PER_MW,
                           sc_e_rated_kwh=d.e_sc_kwh, sc_p_rated_mw=d.p_sc_kw / C.KW_PER_MW)
                for key in t["_comps"] + ("tco_total_eur",):
                    stem = key[:-4]
                    row[f"{stem}_meur"] = t[key] / C.EUR_PER_MEUR
                    row[f"{stem}_eur_per_kw_it"] = per_kw_it(t[key])
                row.update(lfp_life_years=t["lfp_life_years"], n_lfp_augmentations_count=t["n_lfp_augmentations_count"],
                           efc_per_yr=t["efc_per_yr"], sc_life_years=t["sc_life_years"],
                           n_sc_replacements_count=t["n_sc_replacements_count"], sc_cycles_per_yr=t["sc_cycles_per_yr"],
                           e_loss_adj_hess_year_mwh=t["loss_year_mwh"], e_bess_throughput_year_mwh=t["thr_b_year_mwh"],
                           note="; ".join(x for x in (DECISION_RULE_NOTE if k == i_dec else "", regime_note) if x))
                rows.append(row)
    return rows


# ============================================================================ output 2: DC vs AC (+ decomposition, GB200)
DVA_COLS = ("record_type", "comparison_role", "duty_case", "duty_stress_frac", "ac_case_id", "ac_status", "ac_feasible_flag",
            "ac_lpf_tau_s", "ac_sst_tau_s", "dc_reference", "dc_tau_s", "decomposition_step",
            "comparison_basis_tco_ac_eur_per_kw_it", "comparison_basis_tco_dc_eur_per_kw_it",
            "saving_dc_vs_ac_eur_per_kw_it", "saving_dc_vs_ac_meur", "sst_gap_coverage_pct",
            "capex_ac_power_conv_eur_per_kw_it", "capex_dc_power_conv_eur_per_kw_it",
            "delta_capex_cells_ac_minus_dc_eur_per_kw_it", "delta_pv_losses_ac_minus_dc_eur_per_kw_it",
            "delta_pv_om_repl_resid_ac_minus_dc_eur_per_kw_it", "ac_chain_stages_bess", "dc_chain_stages_bess",
            "eta_bess_path_ac_oneway_frac", "eta_bess_path_dc_oneway_frac", "eta_sc_path_ac_oneway_frac",
            "eta_sc_path_dc_oneway_frac", "e_loss_system_adj_ac_year_mwh", "e_loss_system_adj_dc_year_mwh",
            "gb200_pv_eur_per_kw_it", "hess_tco_dc_eur_per_kw_it", "note")


def _dva(**kw):
    row = {c: "" for c in DVA_COLS}
    row.update(kw)
    assert set(row) == set(DVA_COLS), set(row) ^ set(DVA_COLS)
    return row


def run_dc_vs_ac(sweep, ac, taus_s):
    rows = []
    for duty_case in C.DUTY_CASES:
        P = duty_params(duty_case)
        _, vals2 = tau_select(sweep, taus_s, "C2", P)
        tau_glob_s = taus_s[pick_index(vals2, RULE_GLOBAL)]
        tau_dec_s = taus_s[pick_index(vals2, RULE_DECISION)]
        hess_c2_dec = tco(sweep[("C2", tau_dec_s)], P, "hess")
        gb_eur = gb200_pv_eur(P)
        for aid, ad in ac.items():
            t_ac = tco(ad, P, "system")
            refs = [("DC-C1@same_tau", sweep[("C1", ad.tau_s)], ROLE_HEADLINE if aid == AC_PRIMARY_ID else ROLE_LIKE),
                    ("DC-C2@same_tau", sweep[("C2", ad.tau_s)], ROLE_CTRL),
                    ("DC-C2@tau_decision_rule_2pct", sweep[("C2", tau_dec_s)], ROLE_CTRL_TAU),
                    ("DC-C2@tau_global_min", sweep[("C2", tau_glob_s)], ROLE_CTRL_TAU)]
            for ref_name, dd, role in refs:
                t_dc = tco(dd, P, "system")
                saving_eur = t_ac["tco_total_eur"] - t_dc["tco_total_eur"]
                note = ("" if ad.status == "FEASIBLE" else "INFEASIBLE design costed for reference only; ")
                note += AC_FEASIBLE_NOTE + "; " + AC_SINGLE_PERIOD_NOTE + "; " + ABSOLUTE_BASIS_NOTE
                if role == ROLE_HEADLINE:
                    note += "; like-for-like (same LPF split, same tau): the ONE quoted against the -230.825 EUR/kW IT SST gap"
                if role in (ROLE_CTRL, ROLE_CTRL_TAU):
                    note += "; also contains controller (C1->C2) and tau effects, not attributable to coupling alone"
                if "decision_rule" in ref_name:
                    note += "; " + DECISION_RULE_NOTE
                rows.append(_dva(
                    record_type="dc_vs_ac", comparison_role=role, duty_case=duty_case, duty_stress_frac=P["duty_frac"],
                    ac_case_id=aid, ac_status=ad.status, ac_feasible_flag=int(ad.status == "FEASIBLE"),
                    ac_lpf_tau_s=ad.tau_s, ac_sst_tau_s=ad.sst_tau_s, dc_reference=ref_name, dc_tau_s=dd.tau_s,
                    comparison_basis_tco_ac_eur_per_kw_it=per_kw_it(t_ac["tco_total_eur"]),
                    comparison_basis_tco_dc_eur_per_kw_it=per_kw_it(t_dc["tco_total_eur"]),
                    saving_dc_vs_ac_eur_per_kw_it=per_kw_it(saving_eur), saving_dc_vs_ac_meur=saving_eur / C.EUR_PER_MEUR,
                    sst_gap_coverage_pct=per_kw_it(saving_eur) / SST_GAP_ABS_EUR_PER_KW_IT * C.PCT,
                    capex_ac_power_conv_eur_per_kw_it=per_kw_it(t_ac["capex_bess_dcdc_eur"] + t_ac["capex_sc_dcdc_eur"]),
                    capex_dc_power_conv_eur_per_kw_it=per_kw_it(t_dc["capex_bess_dcdc_eur"] + t_dc["capex_sc_dcdc_eur"]),
                    delta_capex_cells_ac_minus_dc_eur_per_kw_it=per_kw_it(
                        t_ac["capex_bess_cells_eur"] + t_ac["capex_sc_cells_eur"]
                        - t_dc["capex_bess_cells_eur"] - t_dc["capex_sc_cells_eur"]),
                    delta_pv_losses_ac_minus_dc_eur_per_kw_it=per_kw_it(t_ac["pv_losses_opex_eur"] - t_dc["pv_losses_opex_eur"]),
                    delta_pv_om_repl_resid_ac_minus_dc_eur_per_kw_it=per_kw_it(
                        (t_ac["pv_fixed_om_eur"] + t_ac["pv_lfp_augmentation_eur"] + t_ac["pv_sc_replacement_eur"]
                         + t_ac["pv_residual_credit_eur"])
                        - (t_dc["pv_fixed_om_eur"] + t_dc["pv_lfp_augmentation_eur"] + t_dc["pv_sc_replacement_eur"]
                           + t_dc["pv_residual_credit_eur"])),
                    ac_chain_stages_bess="cell>AC PCS>MV trafo>20 kV node>SST>800 V (3 stages + SST on discharge)",
                    dc_chain_stages_bess="cell>DC/DC>800 V bus (1 stage, SST not in the storage path)",
                    eta_bess_path_ac_oneway_frac=ad.eta_bess_path_frac, eta_bess_path_dc_oneway_frac=dd.eta_bess_path_frac,
                    eta_sc_path_ac_oneway_frac=ad.eta_sc_path_frac, eta_sc_path_dc_oneway_frac=dd.eta_sc_path_frac,
                    e_loss_system_adj_ac_year_mwh=t_ac["loss_year_mwh"], e_loss_system_adj_dc_year_mwh=t_dc["loss_year_mwh"],
                    hess_tco_dc_eur_per_kw_it=per_kw_it(tco(dd, P, "hess")["tco_total_eur"]), note=note))
        # decomposition of the AC -> DC-C2 difference (headline AC design), additive by construction
        t_ac = tco(ac[AC_PRIMARY_ID], P, "system")["tco_total_eur"]
        t_c1_5 = tco(sweep[("C1", AC_PRIMARY_TAU_S)], P, "system")["tco_total_eur"]
        t_c2_5 = tco(sweep[("C2", AC_PRIMARY_TAU_S)], P, "system")["tco_total_eur"]
        for tgt_name, tgt_s in (("decision_rule_2pct", tau_dec_s), ("global_min", tau_glob_s)):
            t_c2_t = tco(sweep[("C2", tgt_s)], P, "system")["tco_total_eur"]
            steps = [("1_coupling_effect (AC-ii@5 s -> DC-C1@5 s)", t_ac - t_c1_5, ROLE_HEADLINE),
                     ("2_controller_effect (DC-C1@5 s -> DC-C2@5 s)", t_c1_5 - t_c2_5, "controller_effect"),
                     (f"3_tau_effect (DC-C2@5 s -> DC-C2@{tgt_s:g} s, {tgt_name})", t_c2_5 - t_c2_t, "tau_effect"),
                     ("total (AC-ii@5 s -> DC-C2@" + f"{tgt_s:g} s)", t_ac - t_c2_t, "total")]
            assert abs(sum(s[1] for s in steps[:3]) - steps[3][1]) < TOL_SUM_EUR
            for name, delta_eur, role in steps:
                rows.append(_dva(
                    record_type="decomposition", comparison_role=role, duty_case=duty_case, duty_stress_frac=P["duty_frac"],
                    ac_case_id=AC_PRIMARY_ID, ac_status="FEASIBLE", ac_feasible_flag=1, ac_lpf_tau_s=AC_PRIMARY_TAU_S,
                    dc_reference=f"DC-C2@tau_{tgt_name}", dc_tau_s=tgt_s, decomposition_step=name,
                    saving_dc_vs_ac_eur_per_kw_it=per_kw_it(delta_eur), saving_dc_vs_ac_meur=delta_eur / C.EUR_PER_MEUR,
                    sst_gap_coverage_pct=per_kw_it(delta_eur) / SST_GAP_ABS_EUR_PER_KW_IT * C.PCT,
                    note="steps 1+2+3 = total (asserted); only step 1 is attributable to the coupling; "
                         + AC_LOWER_BOUND_NOTE + "; " + AC_SINGLE_PERIOD_NOTE + "; " + DECISION_RULE_NOTE))
        # GB200 software power-smoothing benchmark (alternative to storage), HESS basis (no SST pass)
        rows.append(_dva(
            record_type="gb200_benchmark", comparison_role="alternative_to_storage", duty_case=duty_case,
            duty_stress_frac=P["duty_frac"], dc_reference="DC-C2@tau_decision_rule_2pct", dc_tau_s=tau_dec_s,
            hess_tco_dc_eur_per_kw_it=per_kw_it(hess_c2_dec["tco_total_eur"]),
            saving_dc_vs_ac_eur_per_kw_it=per_kw_it(gb_eur - hess_c2_dec["tco_total_eur"]),
            saving_dc_vs_ac_meur=(gb_eur - hess_c2_dec["tco_total_eur"]) / C.EUR_PER_MEUR,
            gb200_pv_eur_per_kw_it=per_kw_it(gb_eur),
            note=f"saving column = GB200 smoothing PV minus HESS-basis TCO of C2 at the decision-rule tau; training share "
                 f"{P['training_share_frac']:.3f}; basis P_IT x 8760 x LOAD_FACTOR x training share x {P['overhead_frac']} x "
                 "price, PV 15 y; software smoothing is GPU-side with different scope (no bus-voltage / ramp guarantee); "
                 + DECISION_RULE_NOTE))
    return rows


# ============================================================================ output 3: tornado
TORNADO = [  # key (P key), label, unit, low value, high value  (low / high = lower / higher numeric value)
    ("rack_eur_per_kwh", "LFP racks installed", "EUR/kWh", C.LFP_RACK_EUR_PER_KWH["low"], C.LFP_RACK_EUR_PER_KWH["high"]),
    ("aug_eur_per_kwh", "LFP augmentation cells", "EUR/kWh", C.LFP_AUGMENTATION_EUR_PER_KWH["low"], C.LFP_AUGMENTATION_EUR_PER_KWH["high"]),
    ("learn_frac_per_yr", "LFP real learning rate", "1/yr", C.LFP_LEARNING_FRAC_PER_YR["low"], C.LFP_LEARNING_FRAC_PER_YR["high"]),
    ("sc_eur_per_kwh", "SC modules installed", "EUR/kWh", C.SC_MODULE_EUR_PER_KWH["low"], C.SC_MODULE_EUR_PER_KWH["high"]),
    ("dcdc_b_eur_per_kw", "DC/DC 800 V BESS", "EUR/kW", C.DCDC_BESS_EUR_PER_KW["low"], C.DCDC_BESS_EUR_PER_KW["high"]),
    ("dcdc_s_eur_per_kw", "DC/DC 800 V SC", "EUR/kW", C.DCDC_SC_EUR_PER_KW["low"], C.DCDC_SC_EUR_PER_KW["high"]),
    ("ac_eur_per_kw", "AC-coupled total (PCS+MV trafo+switchgear)", "EUR/kW", C.AC_COUPLED_TOTAL_EUR_PER_KW["low"], C.AC_COUPLED_TOTAL_EUR_PER_KW["high"]),
    ("sc_cal_y", "SC calendar life", "y", C.SC_CALENDAR_LIFE_YEARS_CASES["low"], C.SC_CALENDAR_LIFE_YEARS_CASES["high"]),
    ("efc_limit_efc", "LFP EFC limit", "EFC", C.LFP_EFC_LIMIT_CASES["low"], C.LFP_EFC_LIMIT_CASES["high"]),
    ("lfp_cal_y", "LFP calendar life", "y", C.LFP_CALENDAR_LIFE_YEARS_CASES["low"], C.LFP_CALENDAR_LIFE_YEARS_CASES["high"]),
    ("duty_frac", "Duty stress factor (Low-Stress / High-Stress scenario)", "1", duty_factor("low"), duty_factor("high")),
    ("wacc_frac", "WACC (real)", "1", C.WACC_RANGE[0], C.WACC_RANGE[1]),
    ("price_eur_per_kwh", "Electricity price", "EUR/kWh", C.ELECTRICITY_RANGE_EUR_PER_KWH[0], C.ELECTRICITY_RANGE_EUR_PER_KWH[1]),
    ("eta_sst_frac", "ETA_SST (derived from the static baseline; post-hoc)", "1", C.ETA_SST_FRAC["low"], C.ETA_SST_FRAC["high"]),
    # bounding sensitivities (low = base value / removed, high = see note)
    ("sc_cycle_limit_cycles", "BOUNDING (a): SC cycle limit off, life = calendar only (low = Base 1e6 cycles, high = inf)",
     "cycles", C.SC_CYCLE_LIFE_CYCLES, float("inf")),
    ("residual_scale_frac", "BOUNDING (b): with residual credit for LFP and SC (low = Base 0 = no credit, high = credit 1)",
     "1", 0.0, 1.0),
]
METRICS = [("tco_c2_eur_per_kw_it", "tco_dc_c2_at_selected_tau_eur_per_kw_it"),
           ("d_c2_c1_eur_per_kw_it", "delta_tco_c2_minus_c1_each_at_selected_tau_eur_per_kw_it"),
           ("d_ac_dc_c1_eur_per_kw_it", "delta_tco_ac_minus_dc_c1_tau5_eur_per_kw_it"),
           ("d_ac_dc_c2_eur_per_kw_it", "delta_tco_ac_minus_dc_c2_at_selected_tau_eur_per_kw_it")]


def run_tornado(sweep, ac, taus_s, rule=RULE_DECISION):
    P0 = base_params()
    b = evaluate(P0, sweep, ac, taus_s, rule)
    rows = []
    for key, label, unit, lo, hi in TORNADO:
        rl = evaluate(with_param(P0, key, lo), sweep, ac, taus_s, rule)
        rh = evaluate(with_param(P0, key, hi), sweep, ac, taus_s, rule)
        for mk, mname in METRICS:
            note = TORNADO_NOTE + ("; " + DECISION_RULE_NOTE if rule == RULE_DECISION else "")
            if mk.startswith("d_ac"):
                note += "; " + AC_LOWER_BOUND_NOTE
            rows.append(dict(parameter=label, param_unit=unit, param_low_value_in_unit=lo, param_high_value_in_unit=hi,
                             metric=mname, tau_rule=rule,
                             metric_base_eur_per_kw_it=b[mk], metric_at_low_eur_per_kw_it=rl[mk],
                             metric_at_high_eur_per_kw_it=rh[mk],
                             delta_low_eur_per_kw_it=rl[mk] - b[mk], delta_high_eur_per_kw_it=rh[mk] - b[mk],
                             swing_eur_per_kw_it=abs(rh[mk] - rl[mk]),
                             tau_c2_base_s=b["tau_c2_s"], tau_c2_at_low_s=rl["tau_c2_s"], tau_c2_at_high_s=rh["tau_c2_s"],
                             tau_c1_base_s=b["tau_c1_s"], tau_c1_at_low_s=rl["tau_c1_s"], tau_c1_at_high_s=rh["tau_c1_s"],
                             tau_moves_flag=int(rl["idx_c2"] != b["idx_c2"] or rh["idx_c2"] != b["idx_c2"]
                                                or rl["idx_c1"] != b["idx_c1"] or rh["idx_c1"] != b["idx_c1"]),
                             note=note))
    order = {m[1]: i for i, m in enumerate(METRICS)}
    rows.sort(key=lambda r: (order[r["metric"]], -r["swing_eur_per_kw_it"]))
    return rows


# ============================================================================ investigation: why C2 beats C1 at huge SC prices
SC_INVESTIGATION_NOTE = ("C2<C1 at high SC price rests on (i) shallow, high-frequency SC throughput counted as FULL equivalent "
                         "cycles against the 1e6 full-depth limit (C1 cycles more -> more SC replacements) and (ii) the linear "
                         "residual credit (NOT in the Base case since the Chief Engineer decision; bounding case "
                         "with_residual_credit adds it); sc_calendar_life_only removes (i)")


def run_sc_investigation(sweep, taus_s):
    """Per-component dTCO C2 - C1 (HESS basis, Base duty) at SC 11 000 and 100 000 EUR/kWh, at equal tau and at each
    controller's decision-rule tau, for the Base model and the two bounding sensitivities.  Also verifies SC cycles/yr =
    throughput x annualisation / (2 E_sc) against the simulator's own sc_cycles_equiv column."""
    rows = []
    sim = {(r["controller"], to_float(r["tau_s"])): r for r in read_csv_rows(SWEEP_CSV)}
    for case_name, overrides in SENS_CASES.items():
        for sc_price_eur_per_kwh in (C.SC_MODULE_EUR_PER_KWH["base"], 1.0e5):
            P = copy.deepcopy(base_params())
            P.update(overrides)
            P["sc_eur_per_kwh"] = sc_price_eur_per_kwh
            pairs = [(t, t) for t in (5.0, 45.0, 120.0)]
            pairs.append((taus_s[pick_index(tau_select(sweep, taus_s, "C1", P)[1], RULE_DECISION)],
                          taus_s[pick_index(tau_select(sweep, taus_s, "C2", P)[1], RULE_DECISION)]))
            for pair_i, (t1_s, t2_s) in enumerate(pairs):
                a, b = tco(sweep[("C1", t1_s)], P), tco(sweep[("C2", t2_s)], P)
                # independent check: EFC_SC = SC_throughput_ss / (2 E_SC_rated), annualised with the period duration and duty
                chk = 0.0
                for c, tt, sc_cyc in (("C1", t1_s, a["sc_cycles_per_yr"]), ("C2", t2_s, b["sc_cycles_per_yr"])):
                    rw = sim[(c, tt)]
                    ref = (to_float(rw["e_sc_throughput_ss_kwh"]) / (2.0 * to_float(rw["sc_e_rated_kwh"]))
                           * C.HOURS_PER_YEAR * C.S_PER_H / to_float(rw["period_duration_ss_s"]) * P["duty_frac"])
                    chk = max(chk, abs(sc_cyc - ref) / ref)
                assert chk < 1e-6
                row = dict(sensitivity_case=case_name, sc_eur_per_kwh=sc_price_eur_per_kwh, tau_c1_s=t1_s, tau_c2_s=t2_s,
                           tau_pair_is_decision_rule_flag=int(pair_i == len(pairs) - 1),
                           sc_e_c1_kwh=sweep[("C1", t1_s)].e_sc_kwh, sc_e_c2_kwh=sweep[("C2", t2_s)].e_sc_kwh,
                           sc_cycles_per_yr_c1=a["sc_cycles_per_yr"], sc_cycles_per_yr_c2=b["sc_cycles_per_yr"],
                           sc_cycles_per_yr_check_rel_err_frac=chk,
                           sc_life_years_c1=a["sc_life_years"], sc_life_years_c2=b["sc_life_years"],
                           n_sc_replacements_c1_count=a["n_sc_replacements_count"],
                           n_sc_replacements_c2_count=b["n_sc_replacements_count"])
                for k in a["_comps"] + ("tco_total_eur",):
                    row[f"delta_{k[:-4]}_c2_minus_c1_eur_per_kw_it"] = per_kw_it(b[k] - a[k])
                row["note"] = SC_INVESTIGATION_NOTE
                rows.append(row)
    return rows


# ============================================================================ output 4: breakeven
def bisect(fn, lo, hi):
    f_lo, f_hi = fn(lo), fn(hi)              # metric values at the range ends (reported)
    fa, a, b = f_lo, lo, hi
    if fa == 0:
        return a, f_lo, f_hi
    if fa * f_hi > 0:
        return None, f_lo, f_hi
    for _ in range(BISECT_ITER):
        m = 0.5 * (a + b)
        fm = fn(m)
        if fa * fm <= 0:
            b = m
        else:
            a, fa = m, fm
    return 0.5 * (a + b), f_lo, f_hi


def run_breakeven(sweep, ac, taus_s, rule=RULE_DECISION, case_name="base"):
    """Switching values. For case_name != 'base' (bounding sensitivities) only BE1 is repeated."""
    P0 = base_params()
    P0.update(SENS_CASES[case_name])
    R = C.BREAKEVEN_RANGES

    def ev(Q):
        return evaluate(Q, sweep, ac, taus_s, rule)
    b = ev(P0)
    rows = []

    def add(bid, desc, param, unit, lo, hi, base_value, metric, root, f_lo, f_hi, tau_before_s, tau_after_s, note=""):
        if bid.startswith(("BE4", "BE5", "BE6")):
            note = (note + "; " if note else "") + AC_LOWER_BOUND_NOTE
        if rule == RULE_DECISION:
            note = (note + "; " if note else "") + DECISION_RULE_NOTE
        rows.append(dict(
            breakeven_id=bid, sensitivity_case=case_name, tau_rule=rule, description=desc, parameter=param, param_unit=unit,
            range_low_in_unit=lo, range_high_in_unit=hi, base_value_in_unit=base_value, metric=metric,
            switch_value_in_unit=("" if root is None else root),
            status=("SWITCH" if root is not None else f"no switch within [{lo:.6g}, {hi:.6g}] {unit}"),
            metric_at_range_low_eur_per_kw_it=f_lo, metric_at_range_high_eur_per_kw_it=f_hi,
            tau_c2_before_s=tau_before_s, tau_c2_after_s=tau_after_s, note=note))

    def root_of(key, rng, metric_key, bid, desc, param, unit, setter=None, note=""):
        lo, hi = rng

        def fn(x):
            return ev(setter(P0, x) if setter else with_param(P0, key, x))[metric_key]
        root, fl, fh = bisect(fn, lo, hi)
        tau_after_s = ""
        if root is not None:
            tau_after_s = ev(setter(P0, root) if setter else with_param(P0, key, root))["tau_c2_s"]
        add(bid, desc, param, unit, lo, hi, P0[key], metric_key, root, fl, fh, b["tau_c2_s"], tau_after_s, note)

    # BE1 (also under both bounding sensitivities)
    root_of("sc_eur_per_kwh", R["sc_eur_per_kwh"], "d_c2_c1_eur_per_kw_it", "BE1",
            "SC EUR/kWh at which C2 stops beating C1 (dTCO C2-C1 = 0, both at the selected tau)", "SC modules installed",
            "EUR/kWh", note=("metric = TCO(C2) - TCO(C1); negative = C2 better; base SC 11000, High case 20000; CAVEAT: "
                             "result at high SC price rests on (i) shallow SC throughput counted as full equivalent cycles "
                             "vs the 1e6 limit and (ii) the linear residual credit (excluded in Base; see sensitivity_case with_residual_credit)"))
    if case_name != "base":
        return rows

    def duty_setter(P, x):
        return with_param(P, "duty_frac", x)

    root_of("duty_frac", R["duty_stress_frac"], "d_c2_c1_eur_per_kw_it", "BE2",
            "Duty stress factor at which C2 stops beating C1", "duty stress factor", "1", setter=duty_setter,
            note="base factor 0.4275; High 0.75; factor 1.0 = 100 % of the stress profile, year-round")
    root_of("price_eur_per_kwh", R["electricity_eur_per_kwh"], "d_c2_c1_eur_per_kw_it", "BE3",
            "Electricity price at which C2 stops beating C1", "electricity price", "EUR/kWh")
    for mk, tag in (("d_ac_dc_c1_eur_per_kw_it", "DC-C1@5 s"), ("d_ac_dc_c2_eur_per_kw_it", "DC-C2@selected tau")):
        n = "a" if mk == "d_ac_dc_c1_eur_per_kw_it" else "b"
        root_of("price_eur_per_kwh", R["electricity_eur_per_kwh"], mk, f"BE4{n}",
                f"Electricity price at which DC stops beating AC (vs {tag})", "electricity price", "EUR/kWh",
                note="metric = TCO(AC) - TCO(DC) (comparison basis); positive = DC cheaper")
        root_of("duty_frac", R["duty_stress_frac"], mk, f"BE5{n}",
                f"Duty stress factor at which DC stops beating AC (vs {tag})", "duty stress factor", "1",
                setter=duty_setter, note="metric = TCO(AC) - TCO(DC) (comparison basis)")
        root_of("ac_eur_per_kw", R["ac_total_eur_per_kw"], mk, f"BE6{n}",
                f"AC-coupled total EUR/kW at which DC stops beating AC (vs {tag})", "AC-coupled total", "EUR/kW",
                note="metric = TCO(AC) - TCO(DC) (comparison basis); AC must be cheaper than this to win")

    # BE7: GB200 energy overhead at which software smoothing equals the HESS C2 TCO
    def gb_fn(x):
        return ev(with_param(P0, "overhead_frac", x))["gb200_eur_per_kw_it"] - b["tco_c2_eur_per_kw_it"]
    root, fl, fh = bisect(gb_fn, *R["gb200_overhead_frac"])
    add("BE7", "GB200 smoothing energy overhead at which software smoothing PV = HESS C2 TCO (Base duty, HESS basis)",
        "GB200 energy overhead", "1", R["gb200_overhead_frac"][0], R["gb200_overhead_frac"][1],
        C.GB200_SMOOTHING_ENERGY_OVERHEAD_FRAC, "gb200_minus_tco_c2", root, fl, fh, b["tau_c2_s"], b["tau_c2_s"],
        "paper value is the upper end of the range scanned")

    # BE8+: tau-selection shifts (C2 and C1)
    def tau_shift(key, rng, ctrl, bid, desc, param, unit, setter=None):
        lo, hi = rng
        ikey = f"idx_{ctrl.lower()}"
        base_i = b[ikey]

        def val(x):
            return ev(setter(P0, x) if setter else with_param(P0, key, x))[ikey]
        x0 = P0[key]
        found = None
        for side_hi in (lo, hi):          # scan outwards in both directions
            xs = [x0 + (side_hi - x0) * k / SCAN_POINTS for k in range(SCAN_POINTS + 1)]
            prev = xs[0]
            for xv in xs[1:]:
                if val(xv) != base_i:
                    a_, b_ = prev, xv
                    for _ in range(BISECT_ITER):
                        m = 0.5 * (a_ + b_)
                        if val(m) != base_i:
                            b_ = m
                        else:
                            a_ = m
                    cand = 0.5 * (a_ + b_)
                    if found is None or abs(cand - x0) < abs(found - x0):
                        found = cand
                    break
                prev = xv
        tau_after_s = ""
        if found is not None:
            tau_after_s = taus_s[val(found)]
        add(bid, desc, param, unit, lo, hi, x0, f"tau_{ctrl.lower()}_grid_index", found, "", "",
            taus_s[base_i], tau_after_s,
            note=f"nearest parameter value at which the {ctrl} tau selection leaves {taus_s[base_i]} s "
                 f"(tau columns refer to the {ctrl} selection)")
    tau_shift("rack_eur_per_kwh", R["lfp_rack_eur_per_kwh_shift_scan"], "C2", "BE8",
              "LFP racks EUR/kWh at which C2 tau selection shifts", "LFP racks installed", "EUR/kWh")
    tau_shift("rack_eur_per_kwh", R["lfp_rack_eur_per_kwh_shift_scan"], "C1", "BE9",
              "LFP racks EUR/kWh at which C1 tau selection shifts", "LFP racks installed", "EUR/kWh")
    tau_shift("sc_eur_per_kwh", R["sc_eur_per_kwh_shift_scan"], "C2", "BE10",
              "SC EUR/kWh at which C2 tau selection shifts", "SC modules installed", "EUR/kWh")
    tau_shift("duty_frac", R["duty_stress_frac"], "C2", "BE11", "Duty stress factor at which C2 tau selection shifts",
              "duty stress factor", "1", setter=duty_setter)
    tau_shift("efc_limit_efc", R["lfp_efc_limit_shift_scan"], "C2", "BE12", "LFP EFC limit at which C2 tau selection shifts",
              "LFP EFC limit", "EFC")
    tau_shift("price_eur_per_kwh", R["electricity_eur_per_kwh_shift_scan"], "C2", "BE13",
              "Electricity price at which C2 tau selection shifts", "electricity price", "EUR/kWh")
    return rows


# ============================================================================ assumptions CSV
def assumptions_rows():
    reg = "docs/assumptions_register.md"
    rows = []

    def add(item, low, base, high, unit, source, confidence):
        rows.append(dict(item=item, low_in_unit=low, base_in_unit=base, high_in_unit=high, param_unit=unit,
                         source_row=source, confidence=confidence))

    add("lfp_rack_eur_per_kwh", *(C.LFP_RACK_EUR_PER_KWH[k] for k in C.CASES), "EUR/kWh",
        f"{reg} s2 row 'LFP racks, 2C, installed, excl. PCS' (CE decision 2026-12-08; BNEF 2025 177 USD/kWh anchor)", "Medium")
    add("lfp_augmentation_eur_per_kwh", *(C.LFP_AUGMENTATION_EUR_PER_KWH[k] for k in C.CASES), "EUR/kWh",
        f"{reg} s2 row 'LFP augmentation cells / modules' (CE decision)", "Medium")
    add("lfp_learning_frac_per_yr", *(C.LFP_LEARNING_FRAC_PER_YR[k] for k in C.CASES), "1/yr",
        f"{reg} s2 row 'LFP real learning 2029 to 2039' (CE decision); applied to augmentation price, capped at 2039", "Low-Estimate")
    add("sc_module_eur_per_kwh", *(C.SC_MODULE_EUR_PER_KWH[k] for k in C.CASES), "EUR/kWh",
        f"{reg} s2 row 'Supercapacitor EDLC modules, installed' (CE decision; Thunder Said Energy, Skeleton)", "Low-Estimate")
    add("dcdc_bess_eur_per_kw", *(C.DCDC_BESS_EUR_PER_KW[k] for k in C.CASES), "EUR/kW",
        f"{reg} s2 row 'DC/DC 800 V PCS, BESS branch' (CE decision, no vendor quote)", "Low-Estimate")
    add("dcdc_sc_eur_per_kw", *(C.DCDC_SC_EUR_PER_KW[k] for k in C.CASES), "EUR/kW",
        f"{reg} s2 row 'DC/DC 800 V PCS, SC branch' (CE decision, no vendor quote)", "Low-Estimate")
    add("ac_coupled_total_eur_per_kw", *(C.AC_COUPLED_TOTAL_EUR_PER_KW[k] for k in C.CASES), "EUR/kW",
        f"{reg} s2 row 'AC-coupled 20 kV total (PCS + MV trafo + switchgear)' (CE decision, no vendor quote); "
        + AC_LOWER_BOUND_NOTE, "Low-Estimate")
    add("om_bess_frac_per_yr", "", C.OM_BESS_FRAC_PER_YR, "", "1/yr", f"{reg} s3 row BESS (Chief Engineer)", "Medium")
    add("om_sc_frac_per_yr", "", C.OM_SC_FRAC_PER_YR, "", "1/yr", f"{reg} s3 row Supercapacitors (Chief Engineer)", "Low-Estimate")
    add("om_power_electronics_frac_per_yr", "", C.OM_POWER_ELECTRONICS_FRAC_PER_YR, "", "1/yr",
        f"{reg} s3 row Power electronics (Chief Engineer)", "Low-Estimate")
    add("lfp_efc_limit", *(C.LFP_EFC_LIMIT_CASES[k] for k in C.CASES), "EFC", f"{reg} s5 row 'LFP cycle life'", "Medium")
    add("lfp_calendar_life_years", *(C.LFP_CALENDAR_LIFE_YEARS_CASES[k] for k in C.CASES), "y", f"{reg} s5 row 'LFP calendar life'", "Medium")
    add("sc_cycle_life_cycles", "", C.SC_CYCLE_LIFE_CYCLES, "", "cycles", f"{reg} s5 row 'SC cycle life' (Skeleton datasheet)", "High")
    add("sc_calendar_life_years", *(C.SC_CALENDAR_LIFE_YEARS_CASES[k] for k in C.CASES), "y", f"{reg} s5 row 'SC calendar life'", "Medium")
    add("eta_sst_frac", *(C.ETA_SST_FRAC[k] for k in C.CASES), "1", f"{reg} s4 row ETA_SST (DERIVED from the static baseline)", "Medium (derived)")
    add("wacc_frac", C.WACC_RANGE[0], C.WACC, C.WACC_RANGE[1], "1", f"{reg} s1 row WACC (Static baseline)", "High")
    add("electricity_eur_per_kwh", C.ELECTRICITY_RANGE_EUR_PER_KWH[0], C.ELECTRICITY_EUR_PER_KWH,
        C.ELECTRICITY_RANGE_EUR_PER_KWH[1], "EUR/kWh", f"{reg} s1 row Electricity price (Static baseline)", "High")
    add("gb200_energy_overhead_frac", "", C.GB200_SMOOTHING_ENERGY_OVERHEAD_FRAC, "", "1",
        f"{reg} s6 row GB200 (arXiv:2508.14318 Sec. IV-B)", "Medium")
    add("sst_gap_eur_per_kw_it", "", C.SST_GAP_EXACT_EUR_PER_KW_IT, "", "EUR/kW IT", f"{reg} s1 row SST gap (Static baseline static_sst_baseline.npv)", "High")
    for m in C.DUTY_MODES:
        add(f"duty_stress_frac_{m}", "", C.DUTY_STRESS_FRAC_PER_MODE[m], "", "1",
            "config.py 'Exp #3 duty-cycle assumptions (Low-Estimate)'; no source, arXiv 2508.14318 qualitative support only",
            "Low-Estimate")
    for m in C.DUTY_MODES:
        add(f"duty_time_share_{m}", C.DUTY_TIME_MIX_FRAC["low"][m], C.DUTY_TIME_MIX_FRAC["base"][m],
            C.DUTY_TIME_MIX_FRAC["high"][m], "1", "config.py duty-cycle block (Low-Estimate); columns are Low-Stress / Base / High-Stress scenario",
            "Low-Estimate")
    add("duty_stress_factor_total", duty_factor("low"), duty_factor("base"), duty_factor("high"), "1",
        "derived: sum(time share x mode stress)", "Low-Estimate")
    add("training_share_of_it_energy", training_share("low"), training_share("base"), training_share("high"), "1",
        "derived: sync + async time share (GB200 benchmark basis)", "Low-Estimate")
    add("tau_decision_tol_frac", "", C.TAU_DECISION_TOL_FRAC, "", "1", "config.py (econ decision rule)", "n/a")
    add("tau_plateau_tol_frac", "", C.TAU_PLATEAU_TOL_FRAC, "", "1", "config.py (econ decision rule)", "n/a")
    conv = [("convention_t0", "t = 0 at COD 2029; CAPEX at t = 0; annual flows t = 1..15; DF = (1+WACC)^(-t)"),
            ("convention_annualisation", "annual = run x (8760 x 3600 / 300.001 s) x duty stress factor (storage throughput and storage-path losses); SST pass on IT load x LOAD_FACTOR"),
            ("convention_replacement", "replacement at t = k x life with t strictly < 15 y (continuous t); learning capped at 2039 (t = 10 y)"),
            ("convention_residual", "BASE: NO residual credit at t = 15 (Chief Engineer decision, config.RESIDUAL_CREDIT_IN_BASE_FLAG = 0); optional bounding sensitivity with_residual_credit = linear residual (remaining life of the last unit x its purchase price, discounted, negative in TCO)"),
            ("convention_sc_cycle_ageing", "SC cycle ageing: EFC_SC = SC_throughput_yr / (2 * E_SC_rated), throughput = charge + discharge, annual = run x 8760x3600/duration x duty factor; SC life = min(calendar, 1e6 / EFC_SC); shallow cycles counted as full equivalent cycles (conservative)"),
            ("convention_regime2", "Regime 2 (exp3_tco_tau_sweep_0p1mws.csv): grid/SST ramp 0.1 MW/s, Base costs, residual 0, periodic (converged limit-cycle) sizing, periodic_sizing_flag = 1; throughput from e_*_throughput_ss_kwh and loss OPEX from e_loss_hess_ss_kwh (converged period, delta_e_stored_ss ~ 0: no equal-end-state correction); INFEASIBLE points (C2 tau 180, 240 s) excluded from tau selection; C2's SST-driven SC restoration is throttled by the 0.1 MW/s limiter -> much larger SC for periodic operation at large tau; C2 tau 60-120 s weakest-supported feasible points (16-33 periods to converge); edge status is relative to the FEASIBLE range"),
            ("convention_sc", "SC life = min(calendar, 1e6 / cycles_yr), cycles = throughput/(2 E_sc) as FULL equivalent cycles (conservative); bounding sensitivity: calendar only; price constant real; power electronics 15 y no replacement"),
            ("convention_losses", "Task1/tornado a,b: e_loss_adj_hess_kwh (hess basis); DC vs AC: storage-path loss + SST pass (comparison basis only, not HESS TCO)"),
            ("convention_tau_rules", f"global_min = grid argmin (edge, profile artefact); {RULE_DECISION} = smallest tau within {C.TAU_DECISION_TOL_FRAC*C.PCT:g} % of min; plateau = within {C.TAU_PLATEAU_TOL_FRAC*C.PCT:g} %; tornado/breakeven run for both (tau_rule column). {DECISION_RULE_NOTE}"),
            ("convention_learning_flag", "LFP learning held FLAT after 2039 (t=10 y): decision flagged, not source-based"),
            ("convention_headers", "fixed-unit columns carry unit suffix; long-format files use *_in_unit + param_unit; low/high = lower/higher numeric value, not favourability"),
            ("caveat_ac_single_period", AC_SINGLE_PERIOD_NOTE),
            ("note_physics_csv_dc_reference_rows", "DC reference rows in exp3_ac_vs_dc_physics.csv are 'single-period reference' rows and are NOT used by the econ model (DC designs come from exp3_tau_sweep_c1_c2.csv, periodic sizing)"),
            ("decision_periodic_sizing", "Chief Engineer decision 2026-12-08: Exp #3 Regime 1 and Regime 2 designs use periodic (limit-cycle) sizing with +10 % margin in steady-state repeated operation; exp3_tau_sweep_c1_c2.csv regenerated accordingly. Exp #1/#2 committed designs remain single-period sized (their margin erodes to >= 1.086 in steady-state repetition, no limit breached)"),
            ("decision_residual_credit_base", "Chief Engineer decision: Base residual credit = 0 (config.RESIDUAL_CREDIT_IN_BASE_FLAG); credit only as bounding sensitivity with_residual_credit"),
            ("convention_steady_state_basis", "BOTH regimes: DC designs use the converged-period columns e_bess/e_sc_throughput_ss_kwh and e_loss_hess_ss_kwh, annualised with period_duration_ss_s (not profile_duration_s); SST-pass energy (system basis) uses e_sst_kwh of the single-period run with profile_duration_s; ratings from the CSVs"),
            ("caveat_ac_lower_bound", "ALL AC TCO, AC-minus-DC deltas and BE4/BE5/BE6 switch values are a " + AC_LOWER_BOUND_NOTE),
            ("convention_ac_design", f"AC cost on case (ii) sizing; headline design {AC_PRIMARY_ID} (only FEASIBLE; SST<=2 ms, ~250 MW/s); headline coupling effect = AC-ii@5 s vs DC-C1@5 s (like-for-like)")]
    for k, v in conv:
        add(k, "", v, "", "text", "run_experiment3_econ.py module docstring", "n/a")
    return rows


# ============================================================================ checks
def _hand_check(sweep):
    """Recompute the Base C2 tau = 5 s row (HESS basis, steady-state columns) step by step and compare with tco()."""
    P = base_params()
    assert abs(P["duty_frac"] - 0.4275) < 1e-12
    d = sweep[("C2", 5.0)]
    t = tco(d, P, "hess")
    annuity_y = annuity_years(C.WACC)
    annual_factor_1 = C.HOURS_PER_YEAR * C.S_PER_H / d.dur_s * P["duty_frac"]
    efc = d.thr_b_run_mwh * annual_factor_1 / (2.0 * d.e_b_mwh)
    life_y = min(C.LFP_CALENDAR_LIFE_YEARS, C.LFP_EFC_LIMIT / efc)
    assert abs(t["capex_bess_cells_eur"] - C.LFP_RACK_EUR_PER_KWH["base"] * d.e_b_mwh * C.KWH_PER_MWH) < 1.0
    assert abs(t["capex_sc_dcdc_eur"] - C.DCDC_SC_EUR_PER_KW["base"] * d.p_sc_kw) < 1.0
    assert abs(t["lfp_life_years"] - life_y) < 1e-12 and t["n_lfp_augmentations_count"] == len(replacement_times_y(life_y))
    loss_eur = d.loss_path_run_kwh * annual_factor_1 * C.ELECTRICITY_EUR_PER_KWH * annuity_y
    assert abs(t["pv_losses_opex_eur"] - loss_eur) < 1e-6 * loss_eur
    assert t["pv_residual_credit_eur"] == 0.0 or C.RESIDUAL_CREDIT_IN_BASE_FLAG
    return t


def _internal_checks(sweep, ac, taus_s):
    assert abs(annuity_years(C.WACC) - ANNUITY_REF_5PCT_15Y) < ANNUITY_REF_TOL
    assert abs(duty_factor("high") - C.LOAD_FACTOR) < 1e-12
    assert abs(duty_factor("base") - 0.4275) < 1e-12
    P = base_params()
    for d in list(sweep.values()) + list(ac.values()):
        for basis in ("hess", "system"):
            t = tco(d, P, basis)
            assert abs(t["tco_total_eur"] - sum(t[k] for k in t["_comps"])) < TOL_SUM_EUR
    # AC rows: storage-path loss + SST pass at base ETA_SST, annualised identically, must reproduce the physics-CSV loss
    for r in read_csv_rows(PHYS_CSV):
        if r["coupling"] == "AC" and r["case"] == "AC-ii":
            d = ac[r["case_id"]]
            lsys_kwh = d.loss_path_run_kwh + d.e_sst_run_kwh * (1.0 / C.ETA_SST_FRAC["base"] - 1.0)
            assert abs(lsys_kwh - to_float(r["e_loss_system_adj_kwh"])) < 1e-3, (r["case_id"], lsys_kwh)
    _hand_check(sweep)


def main():
    sweep, ac, taus_s = load_designs()
    _internal_checks(sweep, ac, taus_s)
    results_io.write_csv("exp3_tco_tau_sweep.csv", run_tau_sweep(sweep, taus_s, "R1_0p5mws"))
    sweep_r2, _, taus_r2 = load_designs(os.path.join(RES, C.TAU_SWEEP_REGIME2_CSV), allow_infeasible=True)
    assert taus_r2 == taus_s
    results_io.write_csv("exp3_tco_tau_sweep_0p1mws.csv", run_tau_sweep(sweep_r2, taus_r2, "R2_0p1mws"))
    results_io.write_csv("exp3_dc_vs_ac_tco.csv", run_dc_vs_ac(sweep, ac, taus_s))
    results_io.write_csv("exp3_tornado_sensitivity.csv",
                         run_tornado(sweep, ac, taus_s, RULE_DECISION) + run_tornado(sweep, ac, taus_s, RULE_GLOBAL))
    be = []
    for rule in RULES:
        for case_name in SENS_CASES:
            be += run_breakeven(sweep, ac, taus_s, rule, case_name)
    results_io.write_csv("exp3_breakeven.csv", be)
    results_io.write_csv("exp3_c2_vs_c1_component_delta.csv", run_sc_investigation(sweep, taus_s))
    results_io.write_csv("exp3_econ_assumptions.csv", assumptions_rows())
    print("annuity(5 %, 15 y) =", annuity_years(C.WACC))
    print("duty factors:", {c: duty_factor(c) for c in C.DUTY_CASES}, {c: training_share(c) for c in C.DUTY_CASES})


if __name__ == "__main__":
    main()
