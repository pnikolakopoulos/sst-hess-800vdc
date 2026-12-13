# SST / HESS 800 V DC: sizing and 15-year economics of a DC-coupled hybrid energy storage system

Time-domain simulation and techno-economic study of a **DC-coupled hybrid energy storage system (HESS: LFP battery + supercapacitors)** on the **800 V DC bus of a Solid-State Transformer (SST)** feeding AI data-center load transients.

Scope: 20 MW IT, 20 kV AC to 800 V DC, COD 2029, 15-year horizon, 5 % real WACC (sensitivity 3 to 8 %), electricity 0.135 EUR/kWh, load factor 0.75, real 2026 EUR, residual credit 0. All numbers below come from the audited CSV/JSON files in `results/` and `outputs/` (file named next to each number). Every result passed `physics-auditor` before entering this document.

## 1. The 30-second verdict

| Question | Answer | Source |
|---|---|---|
| Is storage needed on the 800 V bus? | **Yes.** SST-only: V_dc min 529.0 V. BESS-only: V_dc min 584.1 V (UVP trip below 640 V). HESS: 791.2 to 808.7 V (+/-1.1 %) | `outputs/summary.json` |
| What does the HESS cost (Base, 0.5 MW/s, C2 @ tau* = 90 s)? | **79.4 EUR/kW IT (1.59 MEUR)**, 15-y TCO | `exp3_tco_tau_sweep.csv` |
| vs GB200 software power smoothing | **about 7.3x cheaper** (580.0 vs 79.4 EUR/kW IT). Break-even software overhead 1.44 % (modelled 10.5 %) | `exp3_dc_vs_ac_tco.csv`, `exp3_breakeven.csv` (BE7) |
| vs legacy 20 kV AC-coupled storage | **+81.8 EUR/kW IT cheaper** (of which +34.9 pure coupling effect). Legacy Reference Benchmark only, **not credited to the SST gap** (flag 0) | `exp3_dc_vs_ac_tco.csv` |
| Like-for-like SST verdict | A conventional 50 Hz transformer + SiC PFC/AFE rectifier also ends at 800 V DC and can host the same DC-HESS (dCAPEX AFE = 0, Project 1 workbook G16), so **the HESS cost cancels**. Adding SST-exclusive systemic benefits (Gamma-3 = +11.04 EUR/kW IT) gives a gap of **-219.8 EUR/kW IT** (Project 1 reference -230.825). Break-even SST CAPEX 426.9 EUR/kW | `exp4e_systemic_bridge.csv`, `exp4e_afe_breakeven.csv` |

Price-basis caveat: Project 1's SST price (602.7 EUR/kW) is a **Chinese market quote**; Western analyst estimates are **893 to 1 340 EUR/kW** (SemiAnalysis). A higher SST price makes the SST case more expensive, so -219.8 EUR/kW IT is a **conservative bound in favour of the SST** (register 12.11 item 4).

### Key results

| Result | Value | CSV / JSON |
|---|---|---|
| HESS 15-y TCO, Regime 1 (0.5 MW/s), C2 @ 90 s, Base | 79.44 EUR/kW IT (1.589 MEUR) | `exp3_tco_tau_sweep.csv` |
| Same, C1 (LPF) @ 180 s | 83.20 EUR/kW IT | `exp3_tco_tau_sweep.csv` |
| HESS 15-y TCO, Regime 2 (0.1 MW/s), C1 @ 180 s / C2 @ 20 s (rule) / C2 @ 30 s (global min) | 122.95 / 129.77 / 128.35 EUR/kW IT | `exp3_tco_tau_sweep_0p1mws.csv` |
| GB200 software smoothing (alternative to storage) | 579.99 EUR/kW IT | `exp3_dc_vs_ac_tco.csv` |
| DC vs legacy AC benchmark: coupling only / total (coupling + controller + tau) | +34.86 / +81.79 EUR/kW IT | `exp3_dc_vs_ac_tco.csv` |
| Like-for-like SST gap (Project 1 -230.825 + Gamma-3) | -219.79 EUR/kW IT | `exp4e_afe_breakeven.csv` |
| Dual-Use (verified, Exp #4F), best realistic case | +26.04 EUR/kW IT at 101.62 EUR/kW-yr, 1 h peak, 100 % realisation; flag 0 | `exp4f_dual_use_audit.csv` |
| C2 vs C1 cross-charging energy | -99.2 % (32.38 to 0.271 kWh per 300 s profile) | `outputs/summary_exp2.json` |

## 2. Architecture and control (Exp #1 and #2, figures 01 to 05)

Bus equation (energy form, exactly conserving): `C_dc * V_dc * dV_dc/dt = P_SST + P_BESS + P_SC - P_load - P_chopper`. Limits: V_dc 760 to 840 V, UVLO 640 V, LFP |P| <= 2C, sizing margin +10 %, SC SoC 20 to 100 % (rest 60 %), BESS SoC 10 to 90 % (rest 50 %). Energy-balance error is checked in every run (1e-19 to 1e-14 relative).

| Scenario (300 s AI-training profile, 0.5 MW/s SST ramp) | V_dc min | V_dc max | Sizing | Status |
|---|---|---|---|---|
| A. SST only | 529.0 V | 835.0 V (chopper) | none | INFEASIBLE, 66.3 s below 640 V |
| B. SST + BESS | 584.1 V | 835.0 V | 3.119 MWh, 6.24 MW (2C) | INFEASIBLE, UVP trip (50 ms BESS lag) |
| C. SST + BESS + SC (HESS, LPF) | 791.2 V | 808.7 V | 1.876 MWh + 10.53 kWh SC | FEASIBLE, inside OCP +/-3 % band |

Scenario B is sized at the 2C limit and still fails: the 50 ms BESS response lag cannot follow millisecond-scale steps, so power rating alone does not fix it. The register and files give no single "multiplier" for this effect; the sized BESS energy in B is 1.66x that of C (3.119 vs 1.876 MWh, derived from `summary.json`).

**C2 (Smart: no-opposition clamp, BESS deadband, SST-driven SC SoC restoration) vs C1 (LPF), tau = 5 s** (`outputs/summary_exp2.json`)

| Metric | C1 | C2 | Change |
|---|---|---|---|
| SC to BESS cross-charging energy | 32.38 kWh | 0.271 kWh | **-99.2 %** |
| HESS losses, raw | 5.724 kWh | 3.533 kWh | **-38.3 %** |
| HESS losses, normalised (end-state adjusted) | 5.827 kWh | 3.678 kWh | **-36.9 %** |
| BESS throughput | 76.90 kWh | 46.23 kWh | **-39.9 %** |
| SC DC/DC rating | 7.63 MW | 5.87 MW | **-1.76 MW** |
| SC energy | 10.13 kWh | 11.50 kWh | **+13.5 %** (trade-off) |
| BESS energy | 1.876 MWh | 1.729 MWh | -7.9 % |

Figures: `01_power_split`, `02_dc_bus_voltage`, `03_bess_sizing_comparison` (Exp #1); `04_controller_comparison_power`, `05_losses_and_sizing_savings` (Exp #2).

![01](outputs/01_power_split.png)
![02](outputs/02_dc_bus_voltage.png)
![03](outputs/03_bess_sizing_comparison.png)
![04](outputs/04_controller_comparison_power.png)
![05](outputs/05_losses_and_sizing_savings.png)

## 3. 15-year TCO, grid regimes, legacy AC benchmark (Exp #3, figures 06 to 08)

Method: periodic steady-state (limit-cycle) sizing with +10 % margin, LFP augmentation at 6 000 EFC or 15 years, SC replacement by calendar life or 1e6 cycles, TCO = CAPEX + PV(O&M, losses, augmentation), residual credit 0. tau* (low-pass time constant) decision rule: **smallest tau within 2 % of the grid minimum** (a bound where the minimum sits at the grid edge, 240 s).

| Regime | SST ramp | Controller @ tau* | Low | Base | High (EUR/kW IT) |
|---|---|---|---|---|---|
| R1 (inside OCP SST v0.3 reference 0.33 to 0.83 MW/s) | 0.5 MW/s | C1 @ 180 s | 67.79 | 83.20 | 100.99 |
| R1 | 0.5 MW/s | **C2 @ 90 s (Base)** | 65.29 (120 s) | **79.44** | 88.54 (120 s) |
| R2 (stricter grid) | 0.1 MW/s | C1 @ 180 s | 95.86 | 122.95 | 156.07 |
| R2 | 0.1 MW/s | C2 (rule) | 111.48 (10 s) | 129.77 (20 s) | 151.52 (45 s) |

Source: `exp3_tco_tau_sweep.csv`, `exp3_tco_tau_sweep_0p1mws.csv`. In R2 the C2 INFEASIBLE band at tau >= 180 s (periodic UVLO / SoC drift) is a property of the frozen sizing rule, not proof that no design exists.

**Legacy AC-coupled benchmark** (20 kV AC storage, SST lag <= 2 ms; `exp3_dc_vs_ac_tco.csv`): DC-coupled saves +34.86 EUR/kW IT from coupling alone (C1 @ 5 s, like-for-like), +28.95 from controller C2, +17.97 from tau*, **+81.79 EUR/kW IT in total** (35.4 % of the Project 1 gap magnitude, by the file's own coverage metric). Per the Chief Engineer reporting rule this is a **Legacy Reference Benchmark**: it is not credited to the like-for-like SST gap (flag 0). Break-even AC-coupled total price 99.2 EUR/kW (vs C1) / 30.8 EUR/kW (vs C2) in `exp3_breakeven.csv` (BE6a, BE6b).

![06](outputs/06_tco_tau_sweep.png)
![07](outputs/07_dc_vs_ac_coupling.png)
![08](outputs/08_tornado_sensitivity_breakeven.png)

## 4. Sensitivity, workloads, resilience, Dual-Use (Exp #4A to 4D, figures 09 to 11)

| Study | Result (Base, EUR/kW IT, 15-y TCO at tau*) | CSV |
|---|---|---|
| 4A ramp-rate sweep | 0.1 MW/s: 128.35 (C2) / 122.95 (C1); 0.2: 128.11 / 127.61; 0.5: 79.44 / 83.20; 1.0: 60.85 / 60.59; 2.0: 51.14 / 49.70 (C2 / C1). From about 128 down to about 50 | `exp4_ramp_workload_tco.csv` |
| 4B async 4 x 5 MW clusters | C2 32.19, C1 29.64 | same |
| 4B inference | C2 7.22, C1 6.53 | same |
| 4B reconstructed duty mix | Low 65.37 / **Base 72.82** / High 99.93 (C2); C1 65.21 / 72.66 / 100.99 | same |

**Resilience (4C, `exp4_resilience_n1.csv`, `exp4_resilience_nplus1_capex.csv`)**. Losing one of the SC strings (N-1) is not survivable in the base design (UVP trip, V_dc min 634.2 to 638.4 V in R1; 610.1 V in R2). Cost of extra SC (CAPEX + PV of O&M, Base):

| Case | Extra SC | EUR/kW IT |
|---|---|---|
| R1, covers back-to-back drops only | +5.5 % | 3.14 |
| R1, covers drops + base profile (bisection minimum) | **+22.7 %** | **13.02** |
| R1, full spare string | +33.3 % | 19.16 |
| R2, bisection minimum | **+36.9 %** | **31.70** |
| R2, full spare string (+33.3 %) | does not cover intact `b2b_drops` (chopper 0.612 kWh) | 28.62 |

**Dual-Use, Exp #4D** (frozen, parametric): FCR and peak-shaving co-optimisation with a strictly reserved SoC/power band for the data-center duty.

![09](outputs/09_ramp_rate_and_workloads.png)
![10](outputs/10_resilience_n1_checkpoints.png)
![11](outputs/11_dual_use_sst_bridge.png)

> **Exp #4D is a parametric upper-bound envelope** (+67.45 EUR/kW IT at 166.4 EUR/kW-yr demand charge, LER 0.25 h, flag 0, `exp4_dual_use_coopt.csv`).
> It is superseded by the verified Exp #4F audit in Section 5 and is not credited to the SST gap.

## 5. Systemic SST bridge and Exp #4F closure (figures 12 and 13)

### Exp #4E: from -230.825 to -219.8 EUR/kW IT

Only SST-exclusive terms are added (`exp4e_systemic_bridge.csv`, `exp4e_afe_breakeven.csv`, dCAPEX AFE = 0).

| Step | Low | Base | High (EUR/kW IT) |
|---|---|---|---|
| Project 1 like-for-like gap (C minus B, NPV) | -230.825 | -230.825 | -230.825 |
| Footprint increment above the credited 1.0 m2/MW | 0.00 | +3.04 | +18.21 |
| LV AC copper (chain B only) | +2.67 | +8.00 | +20.00 |
| Net indoor cooling | -7.74 | 0.00 | +3.87 |
| **Gamma-3 total** | **-5.07** | **+11.04** | **+42.08** |
| **Like-for-like SST gap** | **-235.90** | **-219.79** | **-188.74** |
| Break-even SST CAPEX (EUR/kW installed; Project 1 reference price 602.7) | 414.0 | 426.9 | 451.7 |

Urban space-constrained upside (separate line, **not** in Base, flag 0): **+9.38 (Base)** and **+75.0 (High)** EUR/kW IT; Base gap including it would be -210.4. Gamma-3 inputs are Low-Estimate (no primary source).

Note: UPS ride-through synergy and the 6 to 10C BBU exception were **removed by Chief Engineer decision (2026-12-10)**; the project keeps the single LFP 2C rule (register section 11). A passive-rectifier AFE premium is shown only as a sensitivity, never in the gap.

![12](outputs/12_systemic_sst_gap_closure.png)

### Exp #4F closure audit (`results/exp4f_*.csv`)

**(i) Verified Dual-Use** (`exp4f_dual_use_audit.csv`; R1 0.5 MW/s, C2 @ 90 s; demand charge 101.62 EUR/kW-yr verified, Netz Leipzig 2026, StromNEV section 17; net NPV in EUR/kW IT; flag 0)

| Mode | LER (h/direction) | Peak | 100 % realisation | 50 % realisation |
|---|---|---|---|---|
| FCR only | 0.25 / 0.415 / 0.50 | n/a | 4.58 / 0.65 / 0.41 | n/a |
| Stacked @ 101.62 EUR/kW-yr | 0.415 | 1 h | 26.04 | 2.38 |
| Stacked @ 101.62 | 0.415 | 2 h | 2.75 | 1.07 |
| Stacked @ 101.62 | 0.415 | 4 h | 1.25 | 0.65 |
| Stacked @ 166.4 EUR/kW-yr (other-market) | 0.415 | 1 h | 59.66 | 16.48 |

**(ii) C2b hybrid guard at 0.1 MW/s** (`exp4f_c2b_tco.csv`, `exp4f_c2b_regime2.csv`): 15/15 FEASIBLE; removes the C2 INFEASIBLE band at tau >= 180 s. Guard gain 7 MW/pu and limit 0.35 MW are an unsourced design choice.

| TCO at tau* (EUR/kW IT) | Low | Base | High |
|---|---|---|---|
| C1 (180 s) | 95.86 | 122.95 | 156.07 |
| C2 (decision rule; global min 128.35 @ 30 s) | 111.48 | 129.77 | 151.52 |
| C2b | 105.43 | 122.50 | 143.02 (240 s, grid edge: a bound) |

**(iii) Extended N-1** (`exp4f_resilience_extended.csv`, 27 cases)
- BESS N-1 (1 of 4 racks lost) survives wherever the intact design survives, with |P| <= 2C held. It does **not** rescue the intact Regime-2 `b2b_drops` failure.
- SC N-1 fails in **every case (9 of 9)**: 6 by UVLO (V_dc min 610 to 638 V), 3 by chopper over-voltage.
- Regime 2 (0.1 MW/s) intact `b2b_drops`: C1 @ 180 s chopper 4.65 kWh vs C2 @ 30 s 0.61 kWh (both outside the +/-5 % window, 835 V).

**(iv) DOE SC price check** (`exp4f_doe_sc_check.csv`; 11 000 to 17 153.6 EUR/kWh, 15-y horizon, residual 0; the 16-y SC calendar-life cap has no effect here): C2 @ 90 s 79.44 to 92.20; C1 @ 180 s 83.20 to 95.22 EUR/kW IT. C2 stays cheaper by **2.10 EUR/kW IT** at the DOE-price tau*.

![13](outputs/13_exp4f_closure_audit.png)

## 6. Primary-source audit, limitations and assumptions

Seven primary PDFs were read in full (register sections 12.8 to 12.10):

| Source | Finding used |
|---|---|
| NVIDIA 800 VDC White Paper V2 | Next-generation SST expected "toward 2029"; only electrolytic capacitors at the rack, facility storage allowed |
| OCP Mt Diablo rack spec 1.0.0 | Rack DC +/-3 % transient band; rack holdup is ms-scale |
| OCP SST spec v0.3 | Utility ramp reference 20 to 50 MW/min (0.33 to 0.83 MW/s), efficiency >= 98 %, NEMA 3R outdoor allowed, ESS on a joint LVDC bus |
| DOE Supercapacitor assessment (2023) | 1e6 cycles, 16 y storage-block life, 92 % RTE, block cost about 17 153 EUR/kWh |
| Skeleton SkelMod / SCF3400 datasheets | 750 V DC max series voltage, so a DC/DC stage is required; 1 500 h at 51 V and +65 C, derating needed |
| ENTSO-E CBA explanatory document | LER FCR: 15-min energy rule (alert-state floor); the 30-min Tmin is a separate, pending ACER proposal |

Within this audit, every FEASIBLE periodic design stays within 791.2 to 808.7 V, inside the OCP +/-3 % band. Exceptions are the intact Regime-2 `b2b_drops` cases (835 V) and the R1 N+1 minimum-SC `b2b_mixed` case (762.0 V, -4.7 %).

**Limitations** (details in Section 12 of `docs/assumptions_register.md`)

1. **Model fidelity:** 1 ms averaged model with C_dc = 0.5 F; OCP recommends about 50 mF, which needs a switching/EMT model with dt < 1 ms.
2. **Dual-Use:** parametric model, not an 8 760 h dispatch; 50 % realisation is unsourced; C2b guard gain (7 MW/pu) and limit (0.35 MW) are unsourced.
3. **Sourcing:** no OEM quotes for SST, SC or 800 V DC/DC; 20 kV SST maturity risk toward 2029; the systemic-benefit inputs (footprint, LV copper, cooling, urban premium) are Low-Estimate with no primary source; the limits 760 to 840 V, 640 V, 835 V and LFP 2C are internal design thresholds, not industry-specified values.

Note: "INFEASIBLE" means "not sizable by the frozen periodic sizing rule", not "no design exists". tau* of 180 to 240 s is a grid-edge bound.

Full input list, confidence tags and CE decisions: `docs/assumptions_register.md`.

## 7. Repository structure and reproducibility

```
CLAUDE.md                  project contract and physics rules
docs/assumptions_register.md   all inputs, sources, confidence, CE decisions
src/config.py              single source of all parameters
src/hess_sim.py, smart_controller.py, smart_controller_c2b.py   simulator and controllers
src/run_experiment*.py     experiments #1 to #4F (sim and econ)
src/plot_experiment*.py    figures 06 to 13
src/verify_physics.py      physics tests (43 checks)
results/*.csv              audited result tables
outputs/01-13_*.png        figures; summary.json, summary_exp2.json
```

Setup: Python 3 with `numpy`, `pandas` and `matplotlib`; run from the repository root.

**External dependency (Project 1).** Exp #4E reads the Project 1 SST break-even model (`src/sst_model.py` of the separate *sst-datacenter-800vdc* project) read-only, from `~/Desktop/sst-datacenter-800vdc/src`. That project is not part of this repository. Without it, `src/run_experiment4e_systemic.py` cannot run, and `python3 src/verify_physics.py` stops with `ModuleNotFoundError` at the first Exp #4E check that recomputes the Project 1 gap (the 43/43 PASS above was obtained with Project 1 present). The audited Exp #4E results (`results/exp4e_*.csv`, `outputs/12_*.png`) are committed, and Experiments #1 to #4D and #4F run stand-alone.

```
python3 src/verify_physics.py          # 43/43 PASS, about 11 min
python3 src/run_experiment.py          # Exp #1  -> outputs/01-03, summary.json
python3 src/run_experiment2.py         # Exp #2  -> outputs/04-05, summary_exp2.json
python3 src/run_experiment3_sim.py && python3 src/run_experiment3_sim.py --regime1 && python3 src/run_experiment3_sim.py --regime2 \
  && python3 src/run_experiment3_econ.py && python3 src/plot_experiment3.py                                    # Exp #3
python3 src/run_experiment4_sim.py --4a --4b --4c && python3 src/run_experiment4_econ.py && python3 src/plot_experiment4.py   # Exp #4A-4D
python3 src/run_experiment4e_systemic.py && python3 src/plot_experiment4e.py                                   # Exp #4E
python3 src/run_experiment4f_sim.py --a3 --a4 && python3 src/run_experiment4f_audit.py \
  && python3 src/run_experiment4f_audit.py --c2b && python3 src/plot_experiment4f.py                         # Exp #4F
```

Runs are deterministic (fixed seed 42, dt = 1 ms). Experiments #1 and #2 are frozen.
