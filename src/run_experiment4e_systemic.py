"""Experiment #4E "Systemic SST Gap Closure" (econ-modeler): pure techno-economics, NO simulation.

Reads: src/config.py (inputs, '# Exp #4E' block), results/exp3_*.csv + exp4_*.csv through the frozen Exp #3 / #4 econ engines
(run_experiment3_econ.py, run_experiment4_econ.py, imported unchanged) and the static SST baseline model src/static_sst_baseline.py (imported read-only).
Writes: results/exp4e_systemic_bridge.csv, results/exp4e_afe_breakeven.csv.
Status: PROVISIONAL until physics-auditor returns PASS.

BASIS (as Exp #3 / #4): 20 MW IT, 15 y, WACC 5 % real, real 2026 EUR, COD 2029 = t 0, annual flows t = 1..15 discounted (1+WACC)^-t,
residual credit 0, electricity 0.135 EUR/kWh, load factor 0.75. Sign: positive EUR/kW IT moves the SST gap towards zero (favours SST).
Case convention in this experiment: Low = LEAST favourable to the SST, High = MOST favourable.

ANTI-DOUBLE-COUNTING (Static baseline NPV C - B = -230.825 EUR/kW IT already contains):
  * space 1.0 m2/MW x red_c x 4856.4 EUR/m2 = 6.07 EUR/kW IT        -> only the INCREMENT above 1.0 m2/MW is added
  * efficiency gap 0.5 pp valued as electricity (46.0 EUR/kW IT)     -> not added; cooling prices ONLY the electricity (heat/COP) and the
                                                                         cooling CAPEX of the NET INDOOR heat difference, never the heat again
  * B rectifier "800 V HVDC SiC" 334.85 EUR/kW (PF ~ 0.99, P1 G16)  -> already an active front end, Base dAFE = 0
  * LV AC copper between 50 Hz trafo and rectifier is NOT in the static baseline -> credited to the SST (x red_b: B installs red_b kW per kW IT)
Heat: SST indoor loss = (rectifier + trafo losses of B) - d_eta (P1 gap, 0.5 pp, same in every case because the gap is already valued at
0.5 pp); B indoor loss = rectifier only (the oil trafo sits outdoors). Hence d_heat_indoor = trafo_loss - d_eta; it may be + or -.
Cooling heat is sized/priced on the actual load (no redundancy multiplier on heat: redundant units share the load, heat is unchanged).
"""
from __future__ import annotations

import itertools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import results_io  # noqa: E402
import run_experiment3_econ as E3  # noqa: E402
import static_sst_baseline as P1  # noqa: E402
from dataclasses import replace  # noqa: E402

FLOAT_ZERO = 1e-12
CONF = {"afe_base": "Medium", "afe_sweep": "Low-Estimate", "footprint": "Low-Estimate", "lv": "Low-Estimate",
        "cooling": "Low-Estimate (COP Medium, Base 4.7)", "urban": "Low-Estimate"}
SRC = {
    "afe_base": "Static baseline workbook Parametri F15/G16 (Sina Finance 2025-09-01, 800 V HVDC SiC, PFC PF~0.99): B rectifier already an AFE",
    "afe_sweep": "NO SOURCE (engineering estimate): sensitivity 'if B 335 EUR/kW were a passive-rectifier price'",
    "footprint": "NO SOURCE (Static baseline tornado 1-4 m2/MW); room cost static baseline RSMeans 505 USD/ft2 = 4856.4 EUR/m2 (Medium), no premium",
    "lv": "NO SOURCE (about 24 kA at 480 V, 4-5 kA runs 20-40 m, 500-1500 EUR/m installed), x red_b",
    "cooling": "COP: Trane DC-WPR002A-EN; trafo outdoor loss, rectifier loss, cooling CAPEX: NO SOURCE (derived from the static baseline B total ~1.65 %)",
    "urban": "NO SOURCE (explicit engineering estimate, upside only, premium over room construction cost)",
    "p1_space": "Static baseline static_sst_baseline.Params.space_value = 1.0 m2/MW x red_c x building_cost/1000",
    "p1_eff": "Static baseline static_sst_baseline.value_per_pp x d_eta_pp 0.5",
    "p1_rect": "Static baseline Params.rect_cost = RMB 2500/kW / 7.466 (workbook F15; G16 PF 0.99)",
}


def p1():
    return P1.Params()


def credit_terms(case, afe_eur_per_kw, red_b=None, red_c=None, cool_inputs=None):
    """Gamma-3 terms [EUR/kW IT, 15-y PV, positive = favours SST] for one case."""
    red_b = C.P1_RED_B if red_b is None else red_b
    red_c = C.P1_RED_C if red_c is None else red_c
    ann = E3.annuity_years(C.WACC)
    foot = C.E4E_FOOTPRINT_INCREMENT_M2_PER_MW[case] * red_c * C.E4E_ELECTRICAL_ROOM_EUR_PER_M2 / C.KW_PER_MW
    lv = C.E4E_LV_COPPER_EUR_PER_KW_IT[case] * red_b
    afe = afe_eur_per_kw                      # EUR/kW IT as specified by the CE: added directly, NO red_b
    cool = cooling_pv(*(cool_inputs or cooling_case_inputs(case)))["pv_eur_per_kw_it"]
    return dict(footprint=foot, lv=lv, afe=afe, cooling=cool, gamma3=foot + lv + cool, total=foot + lv + cool + afe, ann=ann)


def cooling_pv(trafo_loss_frac, rect_loss_frac, cop, capex_eur_per_kw_th):
    """Net indoor heat difference SST - B (fraction of load) and its cooling cost (negative = SST is hotter). 15-y PV EUR/kW IT."""
    d_eta = C.P1_D_ETA_PP_BASE / C.PCT_PER_FRAC
    sst_loss = rect_loss_frac + trafo_loss_frac - d_eta                 # SST indoor losses
    d_heat = sst_loss - rect_loss_frac                                   # = trafo_loss - d_eta  [fraction of load]
    d_heat = 0.0 if abs(d_heat) < FLOAT_ZERO else d_heat                 # exact zero (Base: 0.5 % trafo = 0.5 pp gap)
    ann = E3.annuity_years(C.WACC)
    opex_per_kw_th = C.HOURS_PER_YEAR * C.LOAD_FACTOR * C.ELECTRICITY_EUR_PER_KWH / cop * ann   # PV electricity per kW_th of heat
    cost = d_heat * (capex_eur_per_kw_th + opex_per_kw_th)               # EUR per kW IT (heat fraction x kW_th per kW IT)
    return dict(d_heat_indoor_frac=d_heat, sst_indoor_loss_frac=sst_loss, b_indoor_loss_frac=rect_loss_frac, cop=cop,
                capex_eur_per_kw_th=capex_eur_per_kw_th, pv_cooling_opex_eur_per_kw_it=d_heat * opex_per_kw_th,
                pv_cooling_capex_eur_per_kw_it=d_heat * capex_eur_per_kw_th, pv_eur_per_kw_it=-cost + 0.0)


def cooling_case_inputs(case):
    """Base = Base inputs; Low / High = least / most favourable corner of (trafo loss, COP, cooling CAPEX), sign-agnostic."""
    if case == "base":
        return (C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["base"], C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC["base"], C.E4E_COOLING_COP["base"],
                C.E4E_COOLING_CAPEX_EUR_PER_KW_TH["base"])
    best = None
    for tr, cop, cx in itertools.product((C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["low"], C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["high"]),
                                         (C.E4E_COOLING_COP["low"], C.E4E_COOLING_COP["high"]),
                                         (C.E4E_COOLING_CAPEX_EUR_PER_KW_TH["low"], C.E4E_COOLING_CAPEX_EUR_PER_KW_TH["high"])):
        v = cooling_pv(tr, C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC["base"], cop, cx)["pv_eur_per_kw_it"]
        if best is None or (v < best[0] if case == "low" else v > best[0]):
            best = (v, (tr, C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC["base"], cop, cx))
    return best[1]


def p1_anchors():
    p = p1()
    q = replace(p, red_b=1.25, trafo_mult=80 * P1.USD_PER_EUR / 15)           # Static baseline like-for-like "both"
    return dict(p=p, q=q, gap=P1.npv(p), gap_lfl=P1.npv(q), be=P1.break_even_sst_price(p), be_lfl=q.sst_cost + P1.npv(q) / q.red_c,
                space=p.space_value, eff=p.d_eta_pp * P1.value_per_pp(p), rect=p.rect_cost)


# ============================================================================ 4E-1 bridge
def build_bridge():
    A = p1_anchors()
    assert abs(A["gap"] - C.SST_GAP_EXACT_EUR_PER_KW_IT) < 5e-4, "Static baseline gap differs from config.SST_GAP_EXACT_EUR_PER_KW_IT"
    assert abs(A["be"] - C.P1_BREAKEVEN_SST_PRICE_EUR_PER_KW) < 1e-6 and abs(A["be_lfl"] - C.P1_BREAKEVEN_SST_PRICE_LFL_EUR_PER_KW) < 1e-6
    assert abs(1.0 - C.ETA_SST_FRAC["base"] - cooling_pv(C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["base"], C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC["base"],
               C.E4E_COOLING_COP["base"], C.E4E_COOLING_CAPEX_EUR_PER_KW_TH["base"])["sst_indoor_loss_frac"]) < 1e-9, \
        "derived SST indoor loss (Base) must equal 1 - ETA_SST_FRAC['base']"
    rows = []

    def add(item, case, attribution, flag, p1_val, added, conf, source, unit="eur_per_kw_it", input_desc="", note="", **extra):
        for k_ in ("d_heat_indoor_pct_of_load", "pv_cooling_opex_eur_per_kw_it", "pv_cooling_capex_eur_per_kw_it"):
            extra.setdefault(k_, "")
        rows.append(dict(item=item, case=case, input_desc=input_desc, value_already_in_baseline_eur_per_kw_it=p1_val,
                         pv_added_eur_per_kw_it=added, attribution=attribution, credited_to_like_for_like_gap_flag=flag,
                         confidence=conf, source=source, note=note, **extra))

    A_ = "already_in_baseline_not_credited"
    X_ = "SST_exclusive_like_for_like"
    U_ = "upside_or_memo_not_credited"
    gam, fin = {}, {}
    for case in C.E4E_CASES:
        afe = C.E4E_DELTA_CAPEX_AFE_EUR_PER_KW[case]
        ct = credit_terms(case, afe)
        ci = cooling_case_inputs(case)
        cp = cooling_pv(*ci)
        gam[case], fin[case] = ct, C.SST_GAP_EXACT_EUR_PER_KW_IT + ct["total"]
        add("P1_space_1p0_m2_per_mw", case, A_, 0, A["space"], 0.0, "Medium", SRC["p1_space"],
            input_desc="1.0 m2/MW x red_c 1.25 x 4856.4 EUR/m2", note="already inside -230.825; nothing added")
        add("P1_efficiency_0p5pp_electricity", case, A_, 0, A["eff"], 0.0, "High", SRC["p1_eff"],
            input_desc="0.5 pp x 8760 h x LF 0.75 x 0.135 EUR/kWh x annuity", note="already inside -230.825; cooling prices only heat/COP + cooling CAPEX")
        add("P1_B_rectifier_SiC_AFE_capex", case, A_, 0, A["rect"] * C.P1_RED_B, afe, CONF["afe_base"], SRC["afe_base"],
            input_desc=f"dAFE {afe:g} EUR/kW IT (no red_b)", note="B rectifier is already an AFE (PF 0.99); Base dAFE = 0, never a non-zero value in the like-for-like gap")
        add("footprint_increment_above_1p0_m2_per_mw", case, X_, 1, A["space"], ct["footprint"], CONF["footprint"], SRC["footprint"],
            input_desc=f"{C.E4E_FOOTPRINT_INCREMENT_M2_PER_MW[case]:g} m2/MW (above the credited 1.0) x red_c x {C.E4E_ELECTRICAL_ROOM_EUR_PER_M2:.1f} EUR/m2")
        add("LV_AC_copper_B_only", case, X_, 1, 0.0, ct["lv"], CONF["lv"], SRC["lv"],
            input_desc=f"{C.E4E_LV_COPPER_EUR_PER_KW_IT[case]:g} EUR/kW IT x red_b {C.P1_RED_B:.4f}", note="not in the static baseline")
        add("cooling_net_indoor", case, X_, 1, 0.0, ct["cooling"], CONF["cooling"], SRC["cooling"],
            input_desc=(f"d_heat_indoor {cp['d_heat_indoor_frac']*C.PCT_PER_FRAC:+.3f} % of load (SST indoor {cp['sst_indoor_loss_frac']*C.PCT_PER_FRAC:.3f} % - B rect "
                        f"{cp['b_indoor_loss_frac']*C.PCT_PER_FRAC:.3f} %); trafo outdoor {ci[0]*C.PCT_PER_FRAC:.2f} %; COP {ci[2]:g}; CAPEX {ci[3]:g} EUR/kW_th"),
            note=("sign = -sign(d_heat_indoor); " + ("Base d_heat = 0 by construction (trafo 0.5 % = d_eta 0.5 pp)" if case == "base" else "least/most favourable corner of trafo loss x COP x CAPEX")),
            d_heat_indoor_pct_of_load=cp["d_heat_indoor_frac"] * C.PCT_PER_FRAC, pv_cooling_opex_eur_per_kw_it=-cp["pv_cooling_opex_eur_per_kw_it"] + 0.0,
            pv_cooling_capex_eur_per_kw_it=-cp["pv_cooling_capex_eur_per_kw_it"] + 0.0)
        add("GAMMA3_total", case, X_, 1, 0.0, ct["gamma3"], "Low-Estimate", "sum of the three credited Gamma-3 rows",
            input_desc="footprint + LV copper + cooling (dAFE excluded)")
        add("FINAL_like_for_like_gap", case, X_, 1, C.SST_GAP_EXACT_EUR_PER_KW_IT, fin[case], "Low-Estimate",
            "-230.825 (Static baseline C.SST_GAP_EXACT_EUR_PER_KW_IT) + dAFE_base (=0) + Gamma-3",
            input_desc=f"Low = least / High = most favourable to the SST", note="value column holds the static baseline gap; pv_added column holds the FINAL gap [EUR/kW IT]")
        # memo rows (never credited)
        cw = cooling_pv(C.E4E_TRAFO_OUTDOOR_LOSS_FRAC["base"], C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC["base"], C.E4E_COOLING_COP["base"], C.E4E_COOLING_CAPEX_EUR_PER_KW_TH["base"])
        sst_cfg_loss = 1.0 - C.ETA_SST_FRAC[case]
        d_wide = sst_cfg_loss - C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC[case]
        opex_kw = C.HOURS_PER_YEAR * C.LOAD_FACTOR * C.ELECTRICITY_EUR_PER_KWH / C.E4E_COOLING_COP[case] * ct["ann"]
        d_wide = 0.0 if abs(d_wide) < FLOAT_ZERO else d_wide
        wide = -d_wide * (C.E4E_COOLING_CAPEX_EUR_PER_KW_TH[case] + opex_kw) + 0.0
        add("memo_cooling_config_ETA_SST_corner", case, U_, 0, 0.0, wide, "Low-Estimate", SRC["cooling"],
            input_desc=f"SST loss from config.ETA_SST_FRAC['{case}'] {sst_cfg_loss*C.PCT_PER_FRAC:.2f} % vs B rect {C.E4E_B_RECTIFIER_INDOOR_LOSS_FRAC[case]*C.PCT_PER_FRAC:.2f} %",
            note="memo only: varies the efficiency gap itself, which static baseline already values at 0.5 pp (would double count); NOT credited")
        afe_pt = C.E4E_DELTA_CAPEX_AFE_POINT_EST_EUR_PER_KW[case]
        add("memo_AFE_passive_baseline_sensitivity", case, A_, 0, A["rect"] * C.P1_RED_B, afe_pt, CONF["afe_sweep"], SRC["afe_sweep"],
            input_desc=f"point est {afe_pt:g} EUR/kW IT (no red_b)", note="B's SiC rectifier already AFE (rectifier input cell); sensitivity only, never in the like-for-like gap")
        prem = C.E4E_URBAN_WHITESPACE_PREMIUM_EUR_PER_M2[case]
        inc = C.E4E_FOOTPRINT_INCREMENT_M2_PER_MW[case]
        urb = prem * (C.P1_SPACE_M2_PER_MW_CREDITED + inc) * C.P1_RED_C / C.KW_PER_MW
        add("Urban_Space_Constrained_Upside", case, U_, 0, 0.0, urb, CONF["urban"], SRC["urban"],
            input_desc=f"premium {prem:g} EUR/m2 x (1.0 + {inc:g}) m2/MW x red_c", note="separate upside-only line, NOT in Base, flag 0")
        add("memo_gap_incl_urban_upside", case, U_, 0, C.SST_GAP_EXACT_EUR_PER_KW_IT, fin[case] + urb, "Low-Estimate", "FINAL + Urban upside",
            note="memo only; value column holds static baseline gap, pv_added column holds the memo gap")
    return rows, A, fin, gam


# ============================================================================ 4E-2 AFE breakeven
def build_breakeven(A, fin, gam):
    rows = []
    for case in C.E4E_CASES:
        for afe in C.E4E_DELTA_CAPEX_AFE_SWEEP_EUR_PER_KW:
            ct = credit_terms(case, afe)
            ctl = credit_terms(case, afe, red_b=A["q"].red_b, red_c=A["q"].red_c)   # LV copper uses the variant's red_b; dAFE unchanged
            gap = C.SST_GAP_EXACT_EUR_PER_KW_IT + ct["total"]
            gap_l = A["gap_lfl"] + ctl["total"]
            be = A["be"] + ct["total"] / A["p"].red_c
            be_l = A["be_lfl"] + ctl["total"] / A["q"].red_c
            rows.append(dict(
                gamma3_case=case, delta_capex_afe_eur_per_kw_it=afe, delta_capex_afe_pv_eur_per_kw_it=ct["afe"],
                gamma3_pv_eur_per_kw_it=ct["gamma3"], total_credit_pv_eur_per_kw_it=ct["total"],
                sst_gap_eur_per_kw_it=gap, sst_gap_lfl_both_eur_per_kw_it=gap_l,
                sst_capex_breakeven_eur_per_kw_installed=be, breakeven_shift_vs_p1_base_eur_per_kw=be - A["be"],
                p1_breakeven_base_ref_eur_per_kw=A["be"],
                sst_capex_breakeven_lfl_eur_per_kw_installed=be_l, breakeven_shift_vs_p1_lfl_eur_per_kw=be_l - A["be_lfl"],
                p1_breakeven_lfl_ref_eur_per_kw=A["be_lfl"],
                sst_price_gap_to_breakeven_eur_per_kw=A["p"].sst_cost - be, sst_price_p1_eur_per_kw=A["p"].sst_cost,
                afe_sensitivity_only_flag=int(afe > 0.0),
                note=("B's SiC rectifier already AFE (rectifier input cell); sensitivity only, not part of the like-for-like gap" if afe > 0.0
                      else "Base: dAFE = 0 (B's rectifier is already an AFE)"),
                breakeven_formula="BE = static-baseline break-even (static_sst_baseline) + total_credit / red_c; LFL columns use red_b = 1.25, trafo 80 USD/kVA and the same credit with that red_b"))
    return rows


def main():
    br, A, fin, gam = build_bridge()
    results_io.write_csv("exp4e_systemic_bridge.csv", br)
    be = build_breakeven(A, fin, gam)
    results_io.write_csv("exp4e_afe_breakeven.csv", be)
    print(f"P1 gap {A['gap']:.3f}  BE {A['be']:.2f}  BE_lfl {A['be_lfl']:.2f}  space {A['space']:.3f}  eff {A['eff']:.3f}")
    for c in C.E4E_CASES:
        g = gam[c]
        print(f"{c}: footprint {g['footprint']:.3f} LV {g['lv']:.3f} cooling {g['cooling']:+.3f} Gamma3 {g['gamma3']:.3f} -> FINAL gap {fin[c]:.3f}")
    print("rows:", len(br), len(be))


if __name__ == "__main__":
    main()
