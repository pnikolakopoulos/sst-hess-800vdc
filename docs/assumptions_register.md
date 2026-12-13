# Assumptions register, Exp #3 / #4 inputs

All money in real 2026 EUR. USD to EUR at 1.1193 (ECB, 23 Oct 2026, as the static baseline). Single source of truth: `src/config.py`
(Exp #3 / #4 section). Low = low-cost case, High = high-cost case (for revenues, Low = low revenue).
Discounting: (1 + WACC)^(-t), t = 1..15 for annual flows, CAPEX at t = 0 (COD 2029).
"CE decision" = Chief Engineer decision (2026-12-08): value fixed by the Chief Engineer, set at or above the
data-researcher's estimate. The researcher's original figures were not part of this task brief, so they are not reproduced here.
Confidence: High / Medium / Low-Estimate. Status: provisional until `physics-auditor` returns PASS.

## 1. Shared economics (Static baseline, unchanged)

| Parameter | Unit | Low / Base / High | Source | Year | Original value and conversion | Confidence |
|---|---|---|---|---|---|---|
| WACC (real) | 1 | 0.03 / 0.05 / 0.08 | Static baseline `src/static_sst_baseline.py` `Params.rate`, tornado | 2026 | none | High |
| Electricity price | EUR/kWh | 0.105 / 0.135 / 0.200 | Static baseline `Params.elec_price` = 135 EUR/MWh, tornado | 2026 | 135 EUR/MWh / 1000 | High |
| Load factor | 1 | 0.75 | Static baseline `Params.load_factor` | 2026 | none | High |
| USD per EUR | USD/EUR | 1.1193 | ECB via static baseline | 2026-10-23 | none | High |
| Horizon / COD | y / year | 15 / 2029 | CLAUDE.md contract | 2026 | none | High |
| SST gap (C minus B, NPV, 15 y, 5 % real) | EUR/kW IT | -231 (exact -230.825) | Static baseline `static_sst_baseline.npv()` (value supplied by Chief Engineer, not re-run; script rewrites its charts) | 2026 | none | High |

## 2. CAPEX (installed, COD 2029)

| Parameter | Unit | Low / Base / High | Source + URL | Year | Original value and conversion | Confidence |
|---|---|---|---|---|---|---|
| LFP racks, 2C, installed, excl. PCS | EUR/kWh | 90 / 135 / 190 | CE decision (2026-12-08). Anchors: BNEF Energy Storage Systems Cost Survey 2025, Europe turnkey 177 USD/kWh https://www.energy-storage.news/battery-storage-system-prices-continue-to-fall-sharply-bnef-and-ember-reports-find/ ; Ember https://ember-energy.org/latest-insights/how-cheap-is-battery-storage/ | 2025 anchor, 2029 value | 177 USD/kWh / 1.1193 = 158 EUR/kWh turnkey (includes PCS, EPC); Base is below it because PCS is excluded and 2029 is later | Medium (anchor High, 2029 projection Medium) |
| LFP augmentation cells / modules | EUR/kWh | 70 / 105 / 150 | CE decision (2026-12-08). Cell datasheets via https://www.energy-storage.news/beyond-314ah-a-comparison-of-large-format-lfp-battery-cells-for-bess/ and https://www-cdn.trinasolar.com/wwwstorage/sites/6/Trina-Storage-Cell-314Ah-Cell-Datasheet.pdf | 2029 | none (decision) | Medium |
| LFP real learning 2029 to 2039 | %/yr (stored as fraction) | -7.0 / -4.0 / -1.5 | CE decision (2026-12-08); low-cost case = fastest decline | 2029-2039 | none | Low-Estimate |
| Supercapacitor EDLC modules, installed | EUR/kWh | 6 000 / 11 000 / 20 000 | CE decision (2026-12-08). Thunder Said Energy https://thundersaidenergy.com/?p=71119 ; Skeleton SkelGrid/SkelMod https://www.skeletontech.com/hubfs/DS-Skeleton-SkelGrid-V2-230605.pdf | 2029 | no vendor quote | Low-Estimate |
| DC/DC 800 V PCS, BESS branch | EUR/kW | 50 / 85 / 130 | CE decision (2026-12-08); no vendor quote | 2029 | none | Low-Estimate |
| DC/DC 800 V PCS, SC branch | EUR/kW | 70 / 110 / 160 | CE decision (2026-12-08); no vendor quote | 2029 | none | Low-Estimate |
| AC-coupled 20 kV total (PCS + MV trafo + switchgear) | EUR/kW | 110 / 150 / 210 | CE decision (2026-12-08); no vendor quote | 2029 | none | Low-Estimate |

## 3. Operations and maintenance (fixed, fraction of CAPEX per year)

| Parameter | Unit | Value | Source | Year | Conversion | Confidence |
|---|---|---|---|---|---|---|
| BESS | 1/yr | 0.025 | Chief Engineer | 2026 | 2.5 % | Medium |
| Supercapacitors | 1/yr | 0.010 | Chief Engineer | 2026 | 1.0 % | Low-Estimate |
| Power electronics | 1/yr | 0.020 | Chief Engineer | 2026 | 2.0 % | Low-Estimate |

## 4. Efficiencies (one-way)

| Parameter | Unit | Low / Base / High | Source | Year | Derivation | Confidence |
|---|---|---|---|---|---|---|
| ETA_AC_PCS | 1 | 0.985 | Chief Engineer | 2026 | none | Medium |
| ETA_MV_TRAFO | 1 | 0.990 | Chief Engineer | 2026 | none | Medium |
| ETA_SST | 1 | 0.981 / 0.9885 / 0.991 | DERIVED from the static baseline, not a measured value | 2026 | see below | Medium (derived) |

ETA_SST derivation. Static baseline (`src/static_sst_baseline.py` and `model/SST_break_even_model.xlsx`)
contains no absolute SST efficiency. It contains (a) `Params.d_eta_pp = 0.5` percentage points, the efficiency gap
of the SST chain C minus the transformer + rectifier chain B (tornado range 0 to 1.5 pp), and (b) the statement in
workbook sheet "Αποτέλεσμα" (Result), cell D11, that the total losses of chain B are 1.4 to 1.9 %.
Hence ETA_SST = (1 - B losses) + gap:
Base (1 - 0.0165) + 0.005 = 0.9885 (mid-point of B losses, gap 0.5 pp); Low (1 - 0.019) + 0 = 0.981; High (1 - 0.014) + 0.005 = 0.991.
The Low case uses a zero gap, the High case keeps the 0.5 pp base gap (not the 1.5 pp tornado maximum), as instructed.

## 5. Life (80 % SoH, 2C, no extra stress factor)

| Parameter | Unit | Low / Base / High | Source | Year | Conversion | Confidence |
|---|---|---|---|---|---|---|
| LFP cycle life | EFC | 4 000 / 6 000 / 8 000 | CE decision (2026-12-08); cell datasheets (links in section 2); base equals the CLAUDE.md contract | 2026 | none | Medium |
| LFP calendar life | y | 10 / 15 / 20 | CE decision (2026-12-08); base equals the contract | 2026 | none | Medium |
| SC cycle life | cycles | 1e6 | Skeleton datasheet (link in section 2) | 2023 | none | High |
| SC calendar life | y | 12 / 15 / 20 | CE decision (2026-12-08) | 2026 | none | Medium |

`config.lfp_life_years(efc_year, calendar_life_years, efc_limit)` = min(calendar life, efc_limit / EFC_year); the defaults are the Base case.
`config.sc_life_years(cycles_year, calendar_life_years, cycle_limit)` is the same rule for the supercapacitors.

## 6. Exp #4 parameters (stored only, not used in Exp #3)

| Parameter | Unit | Low / Base / High | Source + URL | Year | Original value and conversion | Confidence |
|---|---|---|---|---|---|---|
| Grid ramp-rate sweep | MW/s | 0.1, 0.2, 0.5, 1.0, 2.0 | Chief Engineer. No published grid-code ramp limit for AI data centers was found (open gap) | 2026 | none | Low-Estimate |
| FCR net revenue | EUR/kW-yr | 18 / 32 / 48 | Modo Energy DE benchmarks, realised battery FCR https://modoenergy.com/research/en/germany-bess-benchmark-de-me-bess-de-2h-ancillary-price-afrr-fcr-increase-heatwave-hitzeflaute-day-ahead-price-spikes-june-2026 | 2026 | none | Medium |
| Demand charge | EUR/kW-yr | 101.6 / 166.4 / 183.0 | Netz Leipzig Preisblatt NNE Strom 2026, MV, at least 2 500 h band https://files.l.de/lde-typo3/Netz/Downloads/Netznutzung/Strom/Netz_Leipzig_Preisblatt_NNE_Strom_2026_final.pdf | 2026 | as published | High |
| GB200 software power-smoothing energy overhead | fraction | 0.105 | arXiv:2508.14318 Sec. IV-B (StratoSim) https://arxiv.org/html/2508.14318v1 ; related load-swing context ERCOT NPRR 1191 comments https://www.ercot.com/files/docs/2023/08/31/Galaxy%20comments%20on%201191NPRR.pdf | 2025 | 10.5 % | Medium |

## 7. Exp #3 simulation parameters (config.py, no external source)

Fine tau sweep 1, 2, 3, 5, 7.5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240 s (C1 and C2; extended because tau* was not bracketed at 45 s); AC-case LPF tau candidates 3, 5, 10 s; faster-SST variants
5, 2, 1 ms (base SST lag 10 ms = `SST_TAU_S`); case (i) storage scale 0, 1, 10 times the case (ii) design.

Chief Engineer decision 2026-12-08 (approved 2026-12-09): Exp #3 Regime 1 and Regime 2 designs use periodic (limit-cycle) sizing with +10 % margin in steady-state repeated operation; `exp3_tau_sweep_c1_c2.csv` regenerated accordingly. Exp #1/#2 committed designs remain single-period sized (their margin erodes to >= 1.086 in steady-state repetition, no limit breached). At tau = 5 s only C1 reproduces Exp #2 exactly; C2 SC power is +0.5 % under periodic sizing.

| Parameter | Unit | Value | Source | Year | Note | Confidence |
|---|---|---|---|---|---|---|
| Residual credit in Base TCO | flag | 0 (`config.RESIDUAL_CREDIT_IN_BASE_FLAG`) | Chief Engineer decision | 2026-12-08 (approved 2026-12-09) | no year-15 residual value in Base; credit only as bounding sensitivity | n/a |
| SC cycle ageing | EFC | EFC_SC = SC_throughput_yr / (2 x E_SC_rated), life = min(calendar, 1e6 / EFC_SC) | Chief Engineer decision (formula left as is) | 2026-12-08 | shallow cycles counted as full equivalent cycles (conservative) | Low-Estimate |

## 8. Open gaps

1. No vendor quotes for power electronics (DC/DC PCS, AC PCS, MV trafo, switchgear) or for supercapacitor modules.
2. No published ramp-rate limits (grid code or utility) applicable to a 20 MW AI data center, so the sweep range is an engineering choice.
3. No real duty-cycle traces of AI load, so the duty mix (training, inference, checkpoints) is an estimate (Low-Estimate).
4. No absolute SST efficiency in the static baseline; ETA_SST is derived and should be replaced by a vendor datasheet value.
5. LFP learning curve 2029 to 2039 and the 2029 price level are projections, not observations.
6. No source for the AFE (active front end) cost premium over a passive (diode/thyristor) 50 Hz rectifier; see section 9.

## 9. Clarification: storage placement in conventional 800 VDC (no SST) and comparison with the static baseline (−231 €/kW IT)

Research by data-researcher, 2026-12-09 (web, read-only). Several primary pages were reachable only through search snippets; claims marked accordingly.

| # | Finding | Source | Confidence |
|---|---|---|---|
| 1 | Prevailing practice puts fast storage (capacitors, supercapacitors, BBU) on the **DC side**: in the power shelf/rack today, in-row/sidecar racks, or a DC battery rack behind a central grey-space rectifier (2026–28). Facility BESS at the utility interconnection (MV AC) is a separate, slower tier (s–min). Option "400/480 V AC UPS before the rectifier" is the legacy route. | [NVIDIA Technical Blog, 13 Oct 2025](https://developer.nvidia.com/blog/building-the-800-vdc-ecosystem-for-efficient-scalable-ai-factories); [SemiAnalysis, 26 May 2026](https://newsletter.semianalysis.com/p/inside-the-800vdc-revolution-part) (partly paywalled); [IEEE Spectrum, 16 Jul 2026](https://spectrum.ieee.org/800-vdc-for-data-centers) | Medium-High |
| 2 | NVIDIA's 800 VDC roadmap starts with industrial-grade rectifiers (13.8 kV AC → 800 VDC) fed by conventional transformers; SSTs come later (≈2029, secondary source). | [NVIDIA Technical Blog, 20 May 2025](https://developer.nvidia.com/blog/nvidia-800-v-hvdc-architecture-will-power-the-next-generation-of-ai-factories) | High (rectifiers) / Low (SST date) |
| 3 | Grey-space rectifiers are described as mature Si-IGBT or thyristor units (1200–1700 V); no source states AFE vs passive topology. | SemiAnalysis, 2026 | Low |
| 4 | NVIDIA puts ramp control in GPU software/firmware (power cap raised in line with grid ramp tolerances, ramp-down burner) plus PSU capacitors (~65 J/GPU), **not in the rectifier**. | [NVIDIA Technical Blog, GB300 NVL72, Jul 2025](https://developer.nvidia.com/blog/how-new-gb300-nvl72-features-provide-steady-power-for-ai) | High |
| 5 | A diode rectifier cannot control power, so it cannot ramp-limit the 20 kV draw; a thyristor bridge has only slow, cycle-scale phase control (poor PF/harmonics); a PWM AFE (IGBT/SiC) can control grid current and ramp-limit like the SST while DC-bus storage absorbs the transient. | Engineering reasoning, no data-centre citation | Medium |
| 6 | AFE cost premium over a passive rectifier: **no source found**. Cross-check only (forecasts, USD→EUR 1.1193): SST ≈ 893–1340 €/kW; rack rectifier ≈ 179 €/kW; LV equipment ≈ 491 €/kW. | SemiAnalysis, 2026 (secondary) | Low |

**Conclusion for the comparison with the static baseline.** The Exp #3 coupling saving (34.9 €/kW IT, Base, like-for-like C1 @ 5 s) comes from DC-bus storage behind a converter that can ramp-limit the grid draw. It is therefore **not SST-specific**:
- If the static baseline's chain B uses a **passive (diode/thyristor) rectifier**, it cannot ramp-limit; B needs an MV AC-coupled HESS (as modelled in Exp #3) or an AFE upgrade, and the saving can be credited to the SST. Because −230.825 €/kW IT is an SST deficit (NPV C − B), crediting the saving **reduces** the gap: −230.825 + 34.863 = **≈ −196.0 €/kW IT** (coupling only), or −230.825 + 81.786 = **≈ −149.0 €/kW IT** with the full Base decomposition (coupling + C2 controller + τ).
- If baseline B uses an **AFE rectifier + DC-bus HESS**, B captures roughly the same saving minus the AFE premium, and the gap stays ≈ −230.8 €/kW IT, narrowed only by the AFE premium that B must pay (gap ≈ −230.8 + premium).
- Reporting rule: show the SST gap both with and without the coupling saving, and state B's rectifier type explicitly. The AFE premium is unquantified, so report the break-even premium (≈ 34.9 €/kW IT, the premium at which the coupling saving is cancelled) instead of a point value. This is a candidate tornado/breakeven parameter for a later run; Exp #3 numbers are unchanged.

**Reporting rule, Chief Engineer (2026-12-09): role of the AC-coupled HESS.**
The conventional AC-coupled storage (MV 20 kV AC or 400–415 V AC UPS level) is kept in this study **only as a Legacy Reference Benchmark**, like the GB200 software-smoothing benchmark. Its purpose is to show the total transition gain to the 800 V DC-HESS architecture with C2 @ τ\*: **+81.8 €/kW IT** (Base), of which **+34.9 €/kW IT** is the pure, like-for-like coupling effect. This gain is **not** credited automatically to the strictly like-for-like SST gap of **−230.8 €/kW IT** (Static baseline, NPV C − B), because a conventional 800 V DC chain (50 Hz transformer + rectifier) can also use DC-side HESS if it adds an AFE, at extra cost. The credited figures above (≈ −196.0 and ≈ −149.0 €/kW IT) are therefore upper-bound illustrations for a passive-rectifier baseline only, not the headline SST gap.

## 10. Exp #4 econ / 4D (Dual-Use) inputs (econ-modeler, 2026-12-09; config.py block "Exp #4 econ / 4D", append-only)

All provisional until `physics-auditor` PASS. Existing prices (LFP, PCS, SC, O&M, lives, WACC, electricity, FCR and demand-charge revenue) are re-used from sections 1 to 6 unchanged.

| Parameter | Unit | Low / Base / High | Source | Year | Confidence |
|---|---|---|---|---|---|
| FCR energy reservoir (LER) per direction per MW offered, `FCR_LER_ENERGY_H_PER_DIRECTION` | h (= MWh/MW) | 0.25 | Chief Engineer instruction: German / ENTSO-E 15-min LER requirement (ENTSO-E SO GL (EU) 2017/1485 Art. 156; German TSO FCR prequalification conditions). Not re-verified against the primary text by econ-modeler | 2026 | Medium (verify) |
| FCR throughput (charge + discharge) per MW offered, `FCR_THROUGHPUT_MWH_PER_MW_YR` | MWh/MW-yr | 600 / 1000 / 1500 | NO SOURCE (engineering estimate): about 0.11 x P_nom mean absolute activation incl. SoC restoration | 2026 | Low-Estimate |
| Peak-shave energy duration per MW shaved, `PEAK_SHAVE_ENERGY_H_PER_MW` | h | 0.5 / 1.0 / 2.0 | NO SOURCE (engineering estimate) | 2026 | Low-Estimate |
| Peak-shave full discharge events per year, `PEAK_SHAVE_EVENTS_PER_YR` | 1/yr | 12 / 50 / 250 | NO SOURCE (engineering estimate): 12 = one billing peak per month, 250 = daily on working days | 2026 | Low-Estimate |
| Peak-shave realisation of the demand charge, `PEAK_SHAVE_REALISATION_FRAC` | 1 | 1.0 | NO SOURCE (engineering estimate); 1.0 = optimistic upper bound | 2026 | Low-Estimate |
| Peak-shave depth cap, `PEAK_SHAVE_MAX_FRAC_OF_IT` | fraction of P_IT | 0.025 / 0.05 / 0.10 (0.5 / 1 / 2 MW) | NO SOURCE (engineering estimate): flat-topped 15-min demand of an AI-training load. DOMINANT uncertainty of the peak-shave revenue | 2026 | Low-Estimate |
| Co-optimisation sweep range and step, `DUAL_USE_EXTRA_BESS_MAX_MWH`, `_STEP_MWH` | MWh | 0 to 12, step 0.05 | numerical choice, not physics | 2026 | n/a |
| Revenue price escalation, `DUAL_USE_PRICE_ESCALATION_FRAC_PER_YR` | 1/yr | 0 | convention: flat real prices, no FCR price cannibalisation (upper-bound feature) | 2026 | n/a |

Case mapping in 4D: pessimistic = low revenue (FCR 18, demand charge 101.6 EUR/kW-yr) + HIGH throughput, duration, events + low cap; optimistic = high revenue (48 / 183) + LOW throughput, duration, events + high cap. Market losses use eta = BESS_ETA_CONV x BESS_ETA_CELL (config), loss / throughput = (1 - eta^2) / (1 + eta^2). Market ratings carry the +10 % sizing margin. Reporting rule: 4D is NOT credited to the like-for-like SST gap (section 9, CE rule 2026-12-09); it is an upper-bound illustration only.

**Approval, Chief Engineer (2026-12-10): Exp #4 results, figures and caveats.**
The audited Exp #4 results (4A ramp-rate sweep, 4B workloads, 4C N-1/N+1 resilience, 4D Dual-Use; `physics-auditor` PASS for 4A–4D and for figures `outputs/09–11`) are approved as they stand, with no change to code, CSVs or figures. Approved assumptions and caveats:
1. **Peak-shave depth cap** `PEAK_SHAVE_MAX_FRAC_OF_IT` = 0.5 / 1.0 / 2.0 MW (Low / Base / High, 20 MW IT): approved as a parametric sensitivity assumption, a Fermi engineering estimate (Low-Estimate) with no commercial source.
2. **FCR LER energy requirement** `FCR_LER_ENERGY_H_PER_DIRECTION` = 0.25 h per direction: recorded as **Medium confidence**. It rests on the ENTSO-E European 15-min requirement for Limited Energy Reservoirs; the original legal PDF was not read directly.
3. **Technical clarifications kept in all reporting:**
   - (a) "INFEASIBLE" means "not sizable by the frozen periodic sizing rule", not "no design exists".
   - (b) The C1 τ\* of 180–240 s lies at the edge of the τ grid: it is a bound, not an interior optimum.

## 11. Exp #4E systemic inputs (econ-modeler, 2026-12-13; config.py block "Exp #4E", append-only)

Pure techno-economics (no simulation). Low = least favourable to the SST, High = most favourable. Positive EUR/kW IT moves the SST gap towards zero.
All provisional until `physics-auditor` PASS. Outputs: `results/exp4e_systemic_bridge.csv`, `exp4e_afe_breakeven.csv`.

| Parameter (config name) | Unit | Low / Base / High | Source | Confidence |
|---|---|---|---|---|
| dCAPEX AFE vs the static baseline B (`E4E_DELTA_CAPEX_AFE_EUR_PER_KW`) | EUR/kW IT (added directly, no red_b) | 0 / 0 / 0 | Static baseline workbook Parametri F15/G16 (Sina Finance 2025-09-01, 800 V HVDC SiC, PFC PF ~ 0.99): B rectifier is already an AFE, so the AFE cost is embedded in the static baseline | Medium |
| dCAPEX AFE sensitivity vs passive baseline (`E4E_DELTA_CAPEX_AFE_SWEEP_EUR_PER_KW`, `_POINT_EST_`) | EUR/kW IT | sweep 0, 25, 50, 75, 100; point 0 / 40 / 100 | NO SOURCE (engineering estimate). Sensitivity only ("if B's 335 EUR/kW were a passive-rectifier price"); never in the like-for-like gap | Low-Estimate |
| Footprint increment above the credited 1.0 m2/MW (`E4E_FOOTPRINT_INCREMENT_M2_PER_MW`) | m2/MW | 0 / 0.5 / 3.0 | NO SOURCE; static baseline tornado 1 to 4 m2/MW. Only the increment above 1.0 is added (the 1.0 m2/MW = 6.07 EUR/kW IT is in the -230.825) | Low-Estimate |
| Electrical-room construction cost (`E4E_ELECTRICAL_ROOM_EUR_PER_M2`) | EUR/m2 | 4856.4 (no premium) | Static baseline `Params.building_cost`, RSMeans 505 USD/ft2 x 10.7639 / 1.1193 | Medium |
| Urban white-space premium (`E4E_URBAN_WHITESPACE_PREMIUM_EUR_PER_M2`) | EUR/m2 | 0 / 5000 / 15000 | NO SOURCE; explicit engineering estimate (about 1x to 3x the room cost), applied to (1.0 + increment) m2/MW x red_c; separate upside-only line, NOT in Base, flag 0 | Low-Estimate |
| LV AC busduct / cable + install, chain B only (`E4E_LV_COPPER_EUR_PER_KW_IT`) | EUR/kW IT (x red_b 4/3) | 2 / 6 / 15 | NO SOURCE (about 24 kA at 480 V, 4 to 5 kA runs of 20 to 40 m, 500 to 1500 EUR/m). Not in the static baseline | Low-Estimate |
| Outdoor oil 50 Hz trafo losses (`E4E_TRAFO_OUTDOOR_LOSS_FRAC`) | fraction of load | 0.004 / 0.005 / 0.007 | NO SOURCE | Low-Estimate |
| B indoor rectifier losses (`E4E_B_RECTIFIER_INDOOR_LOSS_FRAC`) | fraction of load | 0.009 / 0.0115 / 0.015 | derived from the static baseline (B total about 1.65 %, SST about 1.15 %) | Low-Estimate |
| Cooling COP (`E4E_COOLING_COP`) | 1 | 3 / 4.7 / 6 | Trane DC-WPR002A-EN (Base 4.7) | Medium (4.7) |
| Cooling CAPEX (`E4E_COOLING_CAPEX_EUR_PER_KW_TH`) | EUR/kW_th | 300 / 500 / 800 | NO SOURCE | Low-Estimate |

| Electrical-room cost (`E4E_ELECTRICAL_ROOM_EUR_PER_M2`) | EUR/m2 | 4856.4 (= Static baseline value, single) | see room-cost row above; listed again because it is a config input | Medium |

Method notes.
0. Cooling Low/High corners vary the outdoor trafo loss with d_eta fixed at 0.5 pp, so only the indoor-heat difference (trafo loss - 0.5 pp) is priced; absolute losses are not re-valued (they are in the static baseline electricity term).
1. Cooling: SST indoor loss = (rectifier + trafo losses of B) - 0.5 pp (Static baseline gap, held in every case because it is already valued as electricity); B indoor loss = rectifier only (trafo outdoors). Net indoor heat difference = trafo loss - 0.5 pp (rectifier cancels); Base = 0. Cooling PV = - d_heat x (CAPEX per kW_th + 8760 h x 0.75 x 0.135 EUR/kWh / COP x annuity 10.38). No redundancy factor on heat. Low / High are the least / most favourable corner of (trafo loss, COP, CAPEX), sign-agnostic.
2. dAFE is specified by the Chief Engineer in EUR/kW IT and is added to the gap directly (no red_b). LV copper (2 / 6 / 15 EUR/kW IT is per 24 kA = 20 MW IT run) carries red_b = 4/3 because the 4-to-make-3 trains each carry their own LV run, so installed busduct = 4/3 x IT; footprint carries red_c = 1.25 (as the static baseline space_value). Break-even SST price = Static baseline break-even (418.0724 base, 437.2920 like-for-like, exact; shifts are taken from the exact values) + total credit / red_c.

**Approval, Chief Engineer (2026-12-10).**
(a) The UPS Ride-Through Synergy model and the 6 to 10 C BBU exception are removed from Exp #4E entirely; the project keeps the single LFP 2C rule (CLAUDE.md). Exp #4E covers only the SST-exclusive systemic terms (Gamma-3) and the AFE break-even.
(b) The Gamma-3 parametric Low-Estimate inputs (footprint increment, LV AC copper, cooling CAPEX, urban white-space value) are approved as parametric sensitivity inputs, subject to the final primary-source review (Gamma-4, section 12).

## 12. Deep Primary-Source Audit (Γ4 & A1) (data-researcher, 2026-12-13; register only, no code / CSV / figure changed)

Rule: a finding counts only if the primary page was opened and read (WebFetch). Search snippets are not evidence. PDFs that could not be parsed in this environment (no poppler / pdftotext) are marked **unverified primary → Limitation Γ4**. USD→EUR at 1.1193. Proposed tags below are **proposals for the Chief Engineer**; config values are unchanged until a CE decision.

### 12.1 NVIDIA 800 VDC / OCP (Γ4)

| Document read (URL) | Confirms | Changes / flags | Tag |
|---|---|---|---|
| NVIDIA Tech Blog, "NVIDIA 800 VDC Architecture Will Power the Next Generation of AI Factories", https://developer.nvidia.com/blog/nvidia-800-v-hvdc-architecture-will-power-the-next-generation-of-ai-factories/ | NVIDIA evaluates both "traditional transformer-based and solid-state transformer (SST) approaches" → static baseline B vs C is a fair comparison | "up to 5%" end-to-end efficiency vs 54 V; "45%" copper reduction vs 415 VAC refers to rack/row busway, **not** to the 20 MW LV AC run of 4E | High (quotes); Low-Estimate as a basis for the 4E copper line |
| NVIDIA Tech Blog, "Building the 800 VDC Ecosystem for Efficient, Scalable AI Factories", https://developer.nvidia.com/blog/building-the-800-vdc-ecosystem-for-efficient-scalable-ai-factories | Storage acts as "a low-pass filter" (= our HESS concept); rack swings "around 30% to 100%" "in milliseconds"; facility swings "hundreds of megawatts … in seconds" | **Topology flag:** "supercapacitors are placed close to the compute racks"; "facility-level BESS … at the utility interconnection". Our SC sits on the facility 800 V bus, which is a design choice, not the NVIDIA reference | High |
| NVIDIA Tech Blog, "How New GB300 NVL72 Features Provide Steady Power for AI", https://developer.nvidia.com/blog/how-new-gb300-nvl72-features-provide-steady-power-for-ai | GB300 PSU storage 65 J/GPU; peak grid demand "up to 30%" lower; ramp "aligned with the ramp rates the grid can tolerate" | **No published MW/s or %/s ramp number** (parameters only in an image table). SST_RAMP_MW_PER_S = 0.5 (sweep 0.1–2.0) stays a modelling assumption. The external HESS must be justified **over** the in-PSU firmware smoothing / capacitor baseline | High (quotes); ramp: no source exists |
| NVIDIA, "800 VDC Architecture" product page, https://www.nvidia.com/en-us/data-center/technologies/800-vdc-architecture/ | MGX power rack lists "power smoothing, battery backup" | No m²/MW footprint, no copper figure | High |
| OCP news, "Powering the next era of AI: how Google, Microsoft and NVIDIA are standardizing…", opencompute.org (2026) | MVAC→800 VDC via "transformer rectifiers or solid-state transformer skids" (co-equal); "optional BESS integration" with "direct DC coupling" on the 800 VDC backbone (supports the DC-coupled HESS premise); OCP SST Spec v0.3 exists | Mt Diablo output "±400 or 0–800 VDC"; native 800 V with Mt Diablo 2.0 | High (qualitative) |
| SemiAnalysis, "Inside the 800VDC Revolution" (analyst, secondary), https://newsletter.semianalysis.com/p/inside-the-800vdc-revolution-part | SST η 98–98.5 % state of the art (ETH 13.2 kV→800 V prototype 98 % @ 400 kW) → ETA_SST 0.9885 is at the **top** of the range | **SST cost estimate $1.0–1.5 M/MW = €893–1 340/kW**, vs the static baseline's 602.7 €/kW (RMB 4 500/kW, China basis). Avoided LV equipment $0.55 M/MW (€491/kW) + rectifier $0.20 M/MW (€179/kW). The SC role is described as "microsecond-to-millisecond", which is at the edge of our seconds-scale use. Western estimate vs China quote: **the market and region basis of the static baseline prices must be stated** | Medium (analyst estimate); Low-Estimate as a price |
| **Unverified primary → Γ4** | NVIDIA "800 VDC White Paper V2" PDF; OCP Mt Diablo Disaggregated Power Rack Spec v1.0.0 (§7.1.3 ride-through, §7.2 energy storage); OCP SST Design Spec v0.3 (all PDFs, not parseable here) | | |

### 12.2 OEM 800 VDC / SST / MV rectifier (Γ4)

| Document read (URL) | Confirms | Changes / flags | Tag |
|---|---|---|---|
| eeNews Europe, "Solid-state transformers at the heart of 800V AI datacentre power", https://www.eenewseurope.com/en/solid-state-transformers-at-the-heart-of-800v-ai-datacentre-power/ | Vertiv PowerNexus 5 MW MV SST "98% AC-to-DC efficiency"; SolarEdge SST up to 34.5 kV, single stage | Vertiv SST is **liquid-cooled and outdoor** ("recover valuable indoor space"). The 4E cooling term assumes an indoor SST loading an air-cooled room (COP 4.7); an outdoor liquid-cooled SST would shift the 4E cooling term in favour of the SST (sign/size not re-computed) | Medium (vendor claim via trade press) |
| Delta GTC 2026 pages: https://www.deltapowersolutions.com/en/mcis/news-2026-delta-exhibits-energy-saving-solutions-for-800-vdc-at-nvidia-gtc-2026.php ; https://brandnews.deltaww.com/EN/IoTSolutionsDetail/12772 | 660 kW in-row power racks, AC-DC η up to 98 %; 80 kW BBU per shelf | **the static baseline's "Delta 2026: 1.0 m²/MW" was NOT found on these pages**; the SST has no rating, η or size there | Static baseline space input: Low-Estimate until a primary page is found |
| pv magazine USA, 2026-11-20, "Delta BESS U Series and 800 VDC SST power system…", https://pv-magazine-usa.com/2026/11/20/delta-bess-u-series-and-800-vdc-sst-power-system-target-space-savings-and-ai-load-swings/ | Delta pairs the SST with "high C-rate batteries to handle rapid AI load swings" (batteries, not SC) | Only footprint figure: "roughly 40%" saving for back-to-back deployment (relative, no m²/MW) | Medium |
| EE Power, Eaton interview, https://eepower.com/market-insights/exclusive-interview-aerospace-quality-at-automotive-volumes-to-power-ai-racks/ | Eaton SST "in development", deployed and certified "in 2027" | No observed SST price before COD 2029 is possible from Eaton | High |
| StorageReview, ABB Infinitus 800 VDC, https://www.storagereview.com/news/abb-infinitus-brings-a-source-to-rack-800-vdc-portfolio-to-ai-data-centers | ">5%" efficiency gains; platform "isn't available today" | Qualitative only | Medium |
| Skeleton / DG Matrix news, skeletontech.com | DG Matrix SST: 12–34.5 kV AC → HVDC, single stage, natively 800 VDC; only primary pairing of an SC vendor with an SST vendor | No η, kW or kWh | High (qualitative) |
| **Unverified primary → Γ4** | Heron Power datasheet / press release (host not reachable); Vertiv official pages (HTTP 403); Schneider blog (403) | | |

### 12.3 Supercapacitor modules and 800 V DC/DC (Γ4)

| Document read (URL) | Confirms | Changes / flags | Tag |
|---|---|---|---|
| Skeleton GrapheneCBU / GrapheneGPU page, https://www.skeletontech.com/graphene-gpu-ai-peak-load-shaving | An 800 VDC SC product exists: GrapheneCBU 800, 240 kW peak / 160 kW nominal, liquid-cooled, MGX-compatible | No energy, cycle life or price | High (existence) |
| Skeleton SkelCap cells, https://www.skeletontech.com/en/skelcap-supercapacitors | SCF3400 3.0 V 3 400 F (≈4.25 Wh/cell); SCX5000 3.0 V 5 000 F | "Pricing requires contacting sales" → no public price | High (specs) |
| DigiKey, Eaton XLR module highlight, https://www.digikey.com/en/product-highlight/e/eaton/xlr-supercapacitor-module | XLR-48 48 V 166 F (≈54.5 Wh); "millions of charge/discharge cycles"; "up to a 20-year lifespan" → consistent with SC_CYCLE_LIFE 1e6 and SC calendar life High 20 y | Ratings are at 48–51 V module level, not 800 V string level (balancing not covered) | Medium-High |
| DigiKey, SKELCAP-SCF3200 | 1 500 h @ 65 °C stress rating (not a calendar life); obsolete; no price | | High (as stated) |
| **No source found** | SC_MODULE_EUR_PER_KWH 6 000 / 11 000 / 20 000; DCDC_BESS_EUR_PER_KW 50 / 85 / 130; DCDC_SC_EUR_PER_KW 70 / 110 / 160 (no manufacturer, tender or government price was read). The SemiAnalysis "$200k/MW" BBU rack figure is €/kW for BBU racks and must not be used for LFP €/kWh | | Remain [CE decision] / Low-Estimate |
| **Unverified primary → Γ4** | DOE Supercapacitor Technology Strategy Assessment 2023 (PDF); Eaton XLR datasheet PDF (timeout); Skeleton SCF3400 / SKELMOD datasheets (PDF) | | |

### 12.4 FCR LER energy, SO GL Art. 156 (A1)

| Document read (URL) | Confirms | Changes / flags | Tag |
|---|---|---|---|
| German TSOs, "PQ-Bedingungen für FCR, aFRR und mFRR in Deutschland" v1.05 (05.07.2024), regelleistung.net, read in full | §3.1.6: 15-min minimum activation period applies per SO GL Art. 156(9) while no Tmin under Art. 156(10) is fixed; the alert-state value may move "zwischen 15 und 30 Minuten" after the Art. 156(11) CBA | **Our 0.25 h per direction is only the alert-state term, not the full requirement.** German PQ storage per 1 MW marketable: symmetric **0.83 MWh** (= 0.5 + max{0.25; 0.25} + 0.08) ≈ **0.415 h per direction**; asymmetric 0.42 MWh (0.25 + max{0.125; 0.125} + 0.04). Also P_max ≥ 1.25 × P_offered. Values are at the connection point, before SoC-window / η derating | Medium (partially verified: TSO text read; legal text not) |
| ENTSO-E CE TSOs' Tmin proposal, explanatory document (42 pp.), read in full | TSOs recommend Option D: Tmin_LER = **30 min** for all LER, with an interim period for existing units | If adopted, the alert-state term rises from 0.25 h to **0.5 h** per direction | Medium (proposal, not decision) |
| ACER Decision 01/2026 and ACER news "Regulators request more time…" (4 Dec 2025, updated 7 Jul 2026), read | The CE Tmin is **open**: referred to ACER on 7 Jul 2026, decision due within 6 months (≈ Jan 2027); NRAs flag over-dimensioning from normal-state depletion | 15 vs 30 min is genuinely undecided at 2026-12-13 | High (that it is open) |
| **Unverified primary → Γ4** | EUR-Lex text of Reg. (EU) 2017/1485 Art. 156(9)–(13) (EUR-Lex returned empty content; Art. 156 known only via the quotations above); FCR Cooperation rules; REE CBA methodology PDF | | |

**Verdict on `FCR_LER_ENERGY_H_PER_DIRECTION = 0.25`:** correct as the alert-state term under today's 15-min rule, but **understates the German PQ requirement** (≈ 0.415 h per direction, symmetric product) and could double to 0.5 h if Tmin = 30 min is adopted. Proposed tag: **Medium (partially verified)**. It must **not** be upgraded to High (legal text unread, Tmin open). Proposed sensitivity for a later CE decision: Low 0.25 / Base 0.415 / High 0.5+ h. Not applied: 4D / 4E CSVs are unchanged. A larger LER only lowers the FCR value (more MWh per offered MW); it does not touch the like-for-like SST gap (flag 0).

### 12.5 Peak shaving and the German demand charge (A1)

| Document read (URL) | Confirms | Changes / flags | Tag |
|---|---|---|---|
| Netz Leipzig, Preisblatt NNE Strom 2026, https://files.l.de/lde-typo3/Netz/Downloads/Netznutzung/Strom/Netz_Leipzig_Preisblatt_NNE_Strom_2026_final.pdf (9 pp., read in full) | MV ≥ 2 500 h/a: **101.62 €/kW/a** net (120.93 gross), energy price 1.62 ct/kWh; < 2 500 h/a: 12.16 €/kW/a + 5.19 ct/kWh; Monatsleistungspreis MV 16.94 €/kW/month | **The Base 166.4 and High 183.0 €/kW-yr in the register row of section 3 (tagged High) are NOT found on this sheet.** Only 101.62 is traceable. The register row's High tag applies only to the Low value; Base/High become **no source found** pending CE review | High (101.62); Base/High: unsourced |
| §17 StromNEV, https://www.gesetze-im-internet.de/stromnev/__17.html | §17(2): annual charge = Jahresleistungspreis × **Jahreshöchstleistung** (single annual maximum) | One missed 15-min interval in a year resets the whole saving; for a flat AI-training load (high load factor) this makes reliable peak shaving harder than the 4D model assumes (realisation 1.0). The 15-min interval and the 2 500 h band are not in §17 (tariff-sheet level) | High (mechanism) |
| §19 StromNEV, https://www.gesetze-im-internet.de/stromnev/__19.html | §19(2) atypical use and intensive use (≥ 7 000 h/a and > 10 GWh; reductions at 7 000 / 7 500 / 8 000 h) | A flat 20 MW AI load may qualify for **intensive-use** reductions, which would lower the effective demand charge and the peak-shave value; atypical use is unlikely at a high load factor | Medium-High (statute read; BNetzA practice not) |
| **No source found / unverified** | PEAK_SHAVE_ENERGY_H_PER_MW, PEAK_SHAVE_EVENTS_PER_YR, PEAK_SHAVE_MAX_FRAC_OF_IT (EPRI / LBNL / IEEE / NREL: nothing opened; PNNL-39627 listed, not opened); FCR_NET_REVENUE 18/32/48 (Modo Energy login-gated); FCR_THROUGHPUT 600/1000/1500 | | Remain Low-Estimate (CE-approved Fermi sensitivity, 2026-12-10) |

### 12.6 What remains genuinely unavailable publicly (input for README Limitation Γ4)
1. Any manufacturer SST or MV-rectifier price (€/kW); only an analyst estimate (SemiAnalysis €893–1 340/kW) exists, and Eaton / Heron SSTs are not commercial before 2027.
2. A primary m²/MW footprint figure (the static baseline's "Delta 2026: 1.0 m²/MW" not found; Delta gives only ~40 % relative); LV AC copper €/kW.
3. A published grid / GPU ramp-rate limit in MW/s (NVIDIA GB300 values only in an image table).
4. Supercapacitor module / system €/kWh and 800 V bidirectional DC/DC €/kW (quote-only).
5. The EUR-Lex Art. 156 text (not retrievable here) and the final CE Tmin (ACER decision ≈ Jan 2027).
6. AI-data-center peak-shaving duration / events / depth; FCR realised revenue (login-gated) and FCR throughput.
7. PDFs saved but not parseable in this environment (NVIDIA white paper V2, OCP Mt Diablo v1.0.0, OCP SST v0.3, DOE SC assessment, REE CBA): could be read later with `pdftotext` (poppler), then re-tagged.

### 12.7 Items flagged for a Chief Engineer decision (no value changed yet)
- (a) Demand charge Base 166.4 / High 183.0: unsourced on the cited Netz Leipzig sheet → re-source or replace.
- (b) FCR LER: 0.25 h → proposed sensitivity 0.25 / 0.415 / 0.5 h.
- (c) static baseline space input "Delta 2026 1.0 m²/MW": downgrade to Low-Estimate.
- (d) SST price basis: Static baseline China quote (602.7 €/kW) vs Western analyst estimate (€893–1 340/kW): state region and market basis in the README.
- (e) SC placement: NVIDIA puts SC at the rack; our facility-bus SC is a design choice to state explicitly.
- (f) 4E cooling: Vertiv's MV SST is outdoor and liquid-cooled → the 4E indoor-SST cooling assumption is conservative against the SST.

### 12.8 Part 2 (2026-12-13): the 7 previously unread PDFs, read in full via `pdftotext -layout`
These are the PDFs listed in 12.6 item 7. The text was extracted with poppler and read in full by two `data-researcher` instances. The main session spot-checked the key quotes against the extracted text. Page numbers are PDF pages, which match the printed footers. Register only: no code, CSV or figure changed.

| PDF (primary) | Finding: exact quote / number | Page, section | Effect on our assumptions | Tag |
|---|---|---|---|---|
| **NVIDIA, "800 VDC Architecture: Industry Alignment & Execution White Paper" V2 (Huntington & Tu, 2026)** | "Transformer Rectifier Unit (TRU) or Solid-State Transformer (SST) based architectures"; "4.8 MW capacity per cluster"; "4+1 catcher configuration"; "20 MW Deployment Unit (DU) consisting of four Scalable Units" | p18–20, Option C | Confirms B (TRU) vs C (SST) as equal options and our 20 MW = 4 × ~5 MW block | High (qualitative) |
| | Rack storage: "minimal energy storage (e.g., electrolytic capacitors) deployed within or near the compute racks"; facility: "additional energy storage … may be implemented at the facility or grid interface"; 800 V block eases "DC UPS … BESS … DC microgrid" | p4, Exec. Summary; p18 | **Corrects 12.1.** The WP V2 puts only electrolytic capacitors at the rack and never names supercapacitors (0 hits). Facility-level storage is allowed. Our facility-bus SC is consistent with it | Medium |
| | "The next generation SST is expected to be launched toward 2029"; SSTs today "focused on approximately 15kV-class input"; "TRU architectures remain highly practical for approximately 5 MW-class" | p22–23 | **Readiness risk** for a 20 kV SST at COD 2029. B (TRU) is credible | Medium |
| | SST benefits listed only qualitatively ("Reduced equipment footprint"); "modularized outdoor containerized deployment … Reduced indoor electrical room footprint" (applies to TRU too) | p18, p22–23 | No m²/MW, efficiency or cost. Outdoor containerised siting weakens the "indoor room m²" logic of the P1 space credit and of the 4E footprint increment | Low-Estimate (for any number) |
| | PSU "1200 J of energy storage"; rack BBU "80 kW for 60 seconds with 4x20kW BBUs" | p12 | Rack BBU ≈ 60 C-equivalent (derived). This is a different product class and gives **no** support for LFP 2C | High (as quoted) |
| | Power-smoothing / slew-rate parameters "are being standardized" | p5, p31 | **No MW/s, %/s or ms number anywhere** | no source found |
| **OCP Mt. Diablo Disaggregated Power Rack Spec 1.0.0 (Microsoft, Meta, Google; eff. 8 Oct 2026)**: rack-level sidecar, not the facility bus | "Minimum holdup without energy storage … up to 20msec at 100% loading" | p14, §7.1.3.1 | Rack holdup is ms-scale | High |
| | BBU "range of 45 to 90 seconds holdup at 100% loading"; CBU "power and duration may be specific to each application" | p15, §7.2.1.1, §7.2.2 | Rack BBU ≈ 40–80 C-equivalent (derived). The CBU (capacitor bank) slot has no numbers | High (as quoted) |
| | DC output "±0.5%" static; transient "±3% from typical set point"; load pulses "<50 msec load step 150% of TDP", "1 sec moving average 100%" | p15–16, §7.3.1–7.3.2 | Rack PSU absorbs ≤ 50 ms pulses, so the facility sees ≥ 1 s dynamics, which is consistent with our HESS time scale. Rack ±3 % is tighter than our bus ±5 % (different boundary) | Medium |
| | End-to-end efficiency (incl. cooling) ">98% @50%" (480 V) | p18, Table 9 | Rack AC→DC benchmark, not like-for-like with SST | Medium |
| **OCP SST Specification, MV to 800 VDC, Rev 0.3.0 (eff. 22 Jun 2026; draft with TBDs)** | "Recommended MVAC Load Acceptance and Rejection: Approx. 20~50MW/min for utility; TBD MW/s for gensets"; "Coordination between SST and ESS shall be designed with the utility ramp rate as reference" | p9, §4.2; p14, §5.3 | = 0.33–0.83 MW/s (derived). **Our base 0.5 MW/s (30 MW/min) lies inside the OCP reference.** Sweep ends 0.1 and 2.0 MW/s lie outside it (sensitivities) | Medium (base); Low-Estimate (sweep ends) |
| | Efficiency "≥ 98% between 50-100% utilization (power train loss only)" | p10, §4.3 | ETA_SST base 0.9885 is above the floor, and the Low case of 0.981 sits at the floor | Medium |
| | DC output 800 V "±1% (static) … ±3% (dynamic regulation, load step TBD)"; "LVDC conveyance parasitics: 4%" (TBD) | p10, §4.3; p14, §5.2.1 | SST dynamic band 776–824 V is tighter than our 760–840 V contract window. Chopper 835 V is above the SST dynamic band | Medium |
| | "Output DC link cap size: Maximum 10mF per 4 MW output" (recommended, TBD) | p10, §4.3 | ≈ 50 mF at 20 MW (derived) vs our frozen C_DC_F = 0.5 F (10×). Affects only ms-scale V excursions, not energy or ramp sizing. At 50 mF, dt = 1 ms may be too coarse | Low-Estimate (OCP value TBD) |
| | Overload "150% … for 150 milliseconds"; "120% for 5 seconds" | p10, §4.3 | Not credited in our sizing (conservative) | Low-Estimate |
| | "Physical envelope range: 10-20' L x 8' D x 8.5' H"; SKUs 5 MW (13.8 kV), 5 / 10 MW (34.5 kV) | p9–10, §4.2–4.3 | SST unit alone ≈ 0.74–2.97 m²/MW (derived; no clearances). It is not a delta vs TRU, so it **does not verify** P1's 1.0 m²/MW. 20 kV is not a listed SKU | Medium (envelope); n/a (delta) |
| | "Option #1: indoor, grey space, environmentally conditioned; Option #2: outdoor"; "NEMA 3R Outdoor rated"; "Design Life 15+ Years" | p10, p15 §6 | Indoor or outdoor is allowed. The 4E indoor air-cooled assumption is one option, not required (conservative against the SST). Design life matches the 15-y horizon. Cooling medium not specified | Medium |
| | "SST and ESS operating in conjunction … to a joint LVDC bus"; "coupled with energy storage could function as a … MV-UPS"; LVRT range #2: "SST coupled energy storage shall provide 100% of the rated output load" | p7 §3; p11–12 §5.1.2 | **Strongest primary support for DC-coupled storage on the SST 800 V bus.** LVRT ride-through (≈ 0.15–0.5 s, ≈ 0.8–2.8 kWh at 20 MW, derived) is not simulated in our model | Medium–High |
| **U.S. DOE, "Findings from Storage Innovations 2030: Supercapacitors" (DOE/OE-0039, July 2023)**: 1 MW / 45 s EDLC reference, 2025 estimates from PNNL 2019 | "lower estimate of $240/kW was used for the DC storage block cost … $19,200/kWh" | p4, Baseline Cost, Table 2 | ≈ €17 153/kWh block (cells + modules; derived). Our SC_MODULE 6 000 / **11 000** / 20 000 €/kWh: DOE block sits in the upper half and the Base is ≈ 36 % below DOE | Low-Estimate (forecast) |
| | BoP 7 600 $/kWh; integration, development and EPC 7 824 / 11 058 / 8 731 $/kWh: "taken from … 1-MW lead-acid battery" | p4–5, Table 2 and footnote a | Full turnkey ≈ €48 600/kWh (derived; lead-acid proxies). If "installed" meant full turnkey, DOE implies 2–3× our High case | Low (proxy) |
| | "Power equipment 142.5 $/kW" | p5, Table 2 | ≈ 127 €/kW (lead-acid PCS proxy). It is a loose cross-check inside DCDC_SC 70 / 110 / 160, not an 800 V DC/DC price | Low-Estimate |
| | "Cycle life 1,000,000"; "Storage block calendar life 16"; "Round-trip efficiency (RTE) 92%"; "100% depth of discharge" | p4, Tables 1–2 | Cycle life 1e6 is confirmed. Calendar life 16 y is a model input, so our High of 20 y is unsupported. Our SC chain (0.98 × 0.99)² ≈ 0.941 is ≈ 2 pp above DOE's 92 % (slightly optimistic) | Medium |
| | "EDLCs are best suited for … 30 minutes or less of operation per day"; market minimum-duration rules exceed what SC "can economically provide" | p4, p11 | Supports SC = dynamics and BESS = energy / LER | Info |
| **ENTSO-E, Explanatory document, CBA methodology under SO GL Art. 156(11) (2018 draft after NRA RfA)**: methodology only, no results | "at least 15 minutes … or for a period defined by each TSO, which shall not be greater than 30 or smaller than 15 minutes" | p3 §2.1; p5 §3 | Quotes the SO GL text: the 15–30 min range and the 15-min default are confirmed | High |
| | "starting value of energy level will be equal to half of the equivalent reservoir energy capacity"; recovery "aiming at a full recharge in 2 hours"; energy before alert state counts towards the requirement | p24–25, §5.4.3 | Mid-point SoC, consistent with BESS rest at 50 %. Per-direction factor: P·T for T = 15 min supports 0.25 h as the alert-state term. **0.415 / 0.5 h are not in this document** (0.415 is from the German PQ, 0.5 from Tmin = 30) | Medium |
| | "flywheels and supercapacitors will be considered if their energy storage capacity can fulfil at least … (15 minutes)"; multi-use: capacity allocated elsewhere "should be charged on the offered FCR" | p33, §5.6.1.1 | The SC alone cannot be an LER FCR provider; FCR energy must come from the BESS (as in 4D). Supports the strictly reserved band | High |
| | Grid analysed: Tmin 15 / 20 / 25 / 30 min | p35, Table 1 | No CBA result or cost numbers | High (grid) |
| **Skeleton SCF3400 cell datasheet (02-DS-230526, 2023)** | 3400 F, 3.0 V, 4.25 Wh, 8.27 Wh/kg, ESR 0.12 mΩ; "Cycle life @ RT, between VR and VR/2: 1,000,000"; EoL C 80 %, ESR 200 %; "Storage life @ RT, uncharged: 5 years"; leakage < 8 mA after 72 h at 3.0 V | p1–2 | 1e6 cycles confirmed for the 25–100 % energy window. Our 20 % floor is slightly deeper than tested. **No operating calendar life is given** (storage life only). No price, no efficiency | High (specs) |
| **Skeleton SkelMod 51V188F module datasheet (01-DS-2026-03-10)** | 51 V, 188 F, 18 cells in series, 67.9 Wh, 4.0 Wh/kg, 16 kg; continuous 156 A at ΔT 40 °C; "Projected cycle life … 51 V–25.5 V: 1,000,000", "48 V–24 V: 2,000,000"; "Lifetime @ 51V and maximum operating temperature: 1500 Hours" (2 500 h at 48 V; +65 °C); "Maximum series working voltage 750 V DC"; railway standards EN 50155 / EN 45545-2 | p1–3 | The 750 V series limit means **a direct 800 V connection is excluded, which confirms the DC/DC PCS topology**. Voltage derating doubles cycle life. Calendar life at normal ambient is not published, so our 12 / 15 / 20 y is unsupported by the maker. No stationary or data-center certification. Some ESR / peak-current table cells were blank in the extraction | High (specs); calendar life: Low-Estimate |

### 12.9 Confidence tags after part 2 (proposals for the Chief Engineer; no config value changed)
| Assumption | Before | After | Basis |
|---|---|---|---|
| SST_RAMP_MW_PER_S = 0.5 (base) | assumption, no source | **Medium** ↑ | OCP SST v0.3 p9 / p14: 20–50 MW/min utility reference. Sweep ends 0.1 / 2.0 MW/s stay Low-Estimate |
| ETA_SST 0.9885 (derived) | Medium | Medium (=) | OCP floor ≥ 98 % (50–100 % load, power train only) |
| SC on the facility 800 V bus | flagged (12.1 "SC at the rack") | **Medium** ↑; the 12.1 rack-SC flag is superseded | NVIDIA WP V2 p4 (electrolytic at rack, facility storage allowed); OCP SST §5.1.2 (ESS on joint LVDC bus) |
| SC cycle life 1e6 | no source | **High** ↑ (upper bound, 25–100 % window, room temperature) | DOE p4; SCF3400; SkelMod |
| SC calendar life 12 / 15 / 20 y | no source | Low-Estimate; **High case 20 y unsupported** | DOE 16 y (model input); Skeleton gives only storage life and 1 500 / 2 500 h at +65 °C |
| SC η conv 0.98 / cell 0.99 | no source | cell 0.99 Medium (ESR-derived); conv 0.98 unchanged. The chain is ≈ 2 pp above DOE's 92 % RTE | DOE p4; SCF3400 ESR |
| SC SoC window 20–100 %, rest 60 % | design choice | Medium | DOE 100 % DoD; Skeleton cycles to VR/2 (25 % energy); module allows discharge to 0 V |
| SC_MODULE_EUR_PER_KWH 6 000 / 11 000 / 20 000 | CE decision, no source | Low-Estimate, "DOE-bracketed" (DOE block ≈ €17 153/kWh) | DOE p4 |
| DCDC_SC / DCDC_BESS €/kW | no source | Low-Estimate (=) | DOE "power equipment" ≈ 127 €/kW is only a lead-acid proxy |
| FCR LER 0.25 h | Medium (partially verified) | Medium (=). The 15–30 min range is High (SO GL as quoted by ENTSO-E p3 / p5). Keep the 12.4 sensitivity 0.25 / 0.415 / 0.5 h | ENTSO-E CBA |
| V_dc window 760–840 V, UVLO 640 V, chopper 835 V, LFP 2C | locked contract | contract (=); **no external source**. OCP SST dynamic ±3 % is tighter | OCP SST p10; Mt Diablo p15 |
| P1 space 1.0 m²/MW; 4E footprint increment; 4E LV AC copper | Low-Estimate / NO SOURCE | unchanged; still **no primary source** | OCP gives only the SST envelope (0.74–2.97 m²/MW) and no delta vs TRU |
| 4E "indoor air-cooled SST" siting | Medium (COP) | siting Low-Estimate (conservative against the SST); COP 4.7 unchanged | OCP allows indoor or outdoor (NEMA 3R); NVIDIA option C is outdoor containerised |

### 12.10 Effect on numbers and updated Limitation Γ4
- **No finding in part 2 forces a number change in Exp #3 / #4D / #4E** beyond the items already flagged in 12.7. Optional sensitivities, flagged only:
  - (g) SC €/kWh at the DOE block cost (≈ €17 153/kWh) instead of the Base 11 000.
  - (h) cap the SC calendar life High case at 16 y (DOE).
  - (i) C_dc ≈ 50 mF (OCP recommended maximum, TBD) instead of the frozen 0.5 F; this affects only ms-scale voltage excursions and may need dt < 1 ms.
  - (j) V-window ±3 % (OCP SST dynamic band) as a stress case.
  - (k) SST LVRT ride-through (OCP §5.1.2) is not simulated; the rough energy (≈ 0.8–2.8 kWh at 20 MW) is probably not binding.
  - (l) technology readiness: NVIDIA expects the next-generation SST "toward 2029"; 20 kV is not an OCP SKU.
- **Limitation Γ4 (final): still unavailable publicly**
  1. Any manufacturer price for an SST, MV rectifier, SC module or system, or 800 V DC/DC (the three industry specs and both datasheets contain no prices; DOE gives only a 2025 forecast with lead-acid proxies).
  2. Any primary m²/MW delta of SST vs TRU and any LV AC copper €/kW.
  3. A numeric SST or GPU ramp limit beyond the OCP utility reference (generator-set ramp is "TBD"); NVIDIA smoothing parameters not published.
  4. SC calendar life under operating voltage, temperature and SoC.
  5. The EUR-Lex Art. 156 text (quoted only, via ENTSO-E and the German PQ), the final CE Tmin (ACER ≈ Jan 2027), and the exact per-direction LER energy formula (it is an image in the ENTSO-E document).
  6. AI-data-center peak-shaving duration, events and depth; FCR realised revenue and throughput.
  7. External sources for the contract limits (760–840 V, 640 V UVLO, 835 V chopper, LFP 2C): these are project design rules, not industry-specified values.
- 12.6 item 7 is **closed**: all 7 PDFs have now been read.

### 12.11 Chief Engineer decisions (section 12.7, 7-PDF audit and Exp #4F)
Recorded 2026-12-13 by the main session from the Chief Engineer's instruction. These decisions apply to Exp #4F onwards and to the README. The frozen Exp #1–#4E files, CSVs and figures are **not** re-run or changed; where a decision differs from a frozen input, the frozen result stays as historical and the difference is stated.
1. **Demand charge.** Verified Base = **101.62 €/kW-yr** (Netz Leipzig Preisblatt NNE Strom 2026, MV ≥ 2 500 h/a, net; section 12.5) is used in the Exp #4F audit. 166.4 €/kW-yr is kept **only as a High / other-market sensitivity** (not traceable to the cited sheet). **Single-peak risk:** under §17(2) StromNEV the annual charge is set by the Jahreshöchstleistung, so one missed 15-min interval removes the whole year's saving; Exp #4F therefore runs 100 % and 50 % realisation. The frozen Exp #4D rows (Base 166.4) stay as historical upper-bound illustrations (flag 0).
2. **FCR LER.** Primary reference = **0.415 h per direction** (German PQ-Bedingungen v1.05, 0.83 MWh per MW symmetric; section 12.4), with sensitivity 0.25 h (alert-state floor, the Exp #4D reference) and 0.50 h (Tmin = 30 min, pending ACER ≈ 2027). Confidence stays Medium (legal text quoted, not read; Tmin open).
3. **Static baseline space input.** "Delta 2026: 1.0 m²/MW" is downgraded to **Low-Estimate** (not found on the Delta pages; OCP SST v0.3 gives only the SST envelope 0.74–2.97 m²/MW). The ≈ 40 % relative saving (Delta, back-to-back deployment) is kept as context only. The static baseline value (6.07 €/kW IT) is not changed and is not re-credited.
4. **SST price basis (README statement).** The static baseline's SST price (602.7 €/kW, RMB 4 500/kW) is a **Chinese market quote**; Western analyst estimates are **893–1 340 €/kW** (SemiAnalysis, $1.0–1.5 M/MW, section 12.1). A higher SST price makes C more expensive, so the like-for-like gap of **−219.8 €/kW IT** (Exp #4E) is a **conservative bound in favour of the SST** (its true value at Western prices would be more negative).
5. **Alignment with the 7 PDFs.**
   - (a) **SC calendar life**: the upper case is capped at **16 years** (DOE TSA 2023, p4), not 20. Operating life needs **thermal and voltage derating** (Skeleton SkelMod 51V188F: 1 500 h at 51 V / +65 °C, 2 500 h at 48 V). Frozen Exp #3 High-case rows used 20 y and are kept as historical; the 16-y cap applies from Exp #4F.
   - (b) **OCP ±3 % dynamic band**: every FEASIBLE periodic design of Exp #3, #4A and #4B stays within **791.2–808.7 V (±1.1 %)**, and every FEASIBLE intact 4C case within 791.2–808.7 V (±1.1 %), so the HESS meets the OCP SST v0.3 ±3 % dynamic band (776–824 V) on the audited periodic duty. **Exceptions (not within ±3 %):** (i) at 0.1 MW/s the intact `b2b_drops` case fails for R2 C2 @ 30 s (V_dc max 835.0 V, +4.4 %, chopper 0.61 kWh; Exp #4C and #4F) and for C1 @ 180 s (835 V, chopper 4.65 kWh; Exp #4F); the periodic sizing does not cover three back-to-back drops; (ii) the 4C contingency case R1 N+1 with the bisection-minimum extra SC (`b2b_mixed`) survives the ±5 % contract window but reaches 762.0 V (−4.7 %).
   - (c) **C_dc = 50 mF** (OCP SST v0.3 recommended maximum, TBD) stays in **Limitation Γ1**. The frozen C_DC_F = 0.5 F is kept; a 50 mF bus needs a switching / EMT model with dt < 1 ms.
