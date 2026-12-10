# Assumptions register, Exp #3 / #4 inputs

All money in real 2026 EUR. USD to EUR at 1.1193 (ECB, 23 Oct 2026, as Project 1). Single source of truth: `src/config.py`
(Exp #3 / #4 section). Low = low-cost case, High = high-cost case (for revenues, Low = low revenue).
Discounting: (1 + WACC)^(-t), t = 1..15 for annual flows, CAPEX at t = 0 (COD 2029).
"CE decision" = Chief Engineer decision (2026-12-08): value fixed by the Chief Engineer, set at or above the
data-researcher's estimate. The researcher's original figures were not part of this task brief, so they are not reproduced here.
Confidence: High / Medium / Low-Estimate. Status: provisional until `physics-auditor` returns PASS.

## 1. Shared economics (Project 1, unchanged)

| Parameter | Unit | Low / Base / High | Source | Year | Original value and conversion | Confidence |
|---|---|---|---|---|---|---|
| WACC (real) | 1 | 0.03 / 0.05 / 0.08 | Project 1 `~/Desktop/sst-datacenter-800vdc/src/sst_model.py` `Params.rate`, tornado | 2026 | none | High |
| Electricity price | EUR/kWh | 0.105 / 0.135 / 0.200 | Project 1 `Params.elec_price` = 135 EUR/MWh, tornado | 2026 | 135 EUR/MWh / 1000 | High |
| Load factor | 1 | 0.75 | Project 1 `Params.load_factor` | 2026 | none | High |
| USD per EUR | USD/EUR | 1.1193 | ECB via Project 1 | 2026-10-23 | none | High |
| Horizon / COD | y / year | 15 / 2029 | CLAUDE.md contract | 2026 | none | High |
| SST gap (C minus B, NPV, 15 y, 5 % real) | EUR/kW IT | -231 (exact -230.825) | Project 1 `sst_model.npv()` (value supplied by Chief Engineer, not re-run; script rewrites its charts) | 2026 | none | High |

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
| ETA_SST | 1 | 0.981 / 0.9885 / 0.991 | DERIVED from Project 1, not a measured value | 2026 | see below | Medium (derived) |

ETA_SST derivation. Project 1 (`~/Desktop/sst-datacenter-800vdc/src/sst_model.py` and `model/SST_break_even_model.xlsx`)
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
4. No absolute SST efficiency in Project 1; ETA_SST is derived and should be replaced by a vendor datasheet value.
5. LFP learning curve 2029 to 2039 and the 2029 price level are projections, not observations.
6. No source for the AFE (active front end) cost premium over a passive (diode/thyristor) 50 Hz rectifier; see section 9.

## 9. Clarification: storage placement in conventional 800 VDC (no SST) and comparison with Project 1 (−231 €/kW IT)

Research by data-researcher, 2026-12-09 (web, read-only). Several primary pages were reachable only through search snippets; claims marked accordingly.

| # | Finding | Source | Confidence |
|---|---|---|---|
| 1 | Prevailing practice puts fast storage (capacitors, supercapacitors, BBU) on the **DC side**: in the power shelf/rack today, in-row/sidecar racks, or a DC battery rack behind a central grey-space rectifier (2026–28). Facility BESS at the utility interconnection (MV AC) is a separate, slower tier (s–min). Option "400/480 V AC UPS before the rectifier" is the legacy route. | [NVIDIA Technical Blog, 13 Oct 2025](https://developer.nvidia.com/blog/building-the-800-vdc-ecosystem-for-efficient-scalable-ai-factories); [SemiAnalysis, 26 May 2026](https://newsletter.semianalysis.com/p/inside-the-800vdc-revolution-part) (partly paywalled); [IEEE Spectrum, 16 Jul 2026](https://spectrum.ieee.org/800-vdc-for-data-centers) | Medium-High |
| 2 | NVIDIA's 800 VDC roadmap starts with industrial-grade rectifiers (13.8 kV AC → 800 VDC) fed by conventional transformers; SSTs come later (≈2029, secondary source). | [NVIDIA Technical Blog, 20 May 2025](https://developer.nvidia.com/blog/nvidia-800-v-hvdc-architecture-will-power-the-next-generation-of-ai-factories) | High (rectifiers) / Low (SST date) |
| 3 | Grey-space rectifiers are described as mature Si-IGBT or thyristor units (1200–1700 V); no source states AFE vs passive topology. | SemiAnalysis, 2026 | Low |
| 4 | NVIDIA puts ramp control in GPU software/firmware (power cap raised in line with grid ramp tolerances, ramp-down burner) plus PSU capacitors (~65 J/GPU), **not in the rectifier**. | [NVIDIA Technical Blog, GB300 NVL72, Jul 2025](https://developer.nvidia.com/blog/how-new-gb300-nvl72-features-provide-steady-power-for-ai) | High |
| 5 | A diode rectifier cannot control power, so it cannot ramp-limit the 20 kV draw; a thyristor bridge has only slow, cycle-scale phase control (poor PF/harmonics); a PWM AFE (IGBT/SiC) can control grid current and ramp-limit like the SST while DC-bus storage absorbs the transient. | Engineering reasoning, no data-centre citation | Medium |
| 6 | AFE cost premium over a passive rectifier: **no source found**. Cross-check only (forecasts, USD→EUR 1.1193): SST ≈ 893–1340 €/kW; rack rectifier ≈ 179 €/kW; LV equipment ≈ 491 €/kW. | SemiAnalysis, 2026 (secondary) | Low |

**Conclusion for the comparison with Project 1.** The Exp #3 coupling saving (34.9 €/kW IT, Base, like-for-like C1 @ 5 s) comes from DC-bus storage behind a converter that can ramp-limit the grid draw. It is therefore **not SST-specific**:
- If Project 1's baseline B uses a **passive (diode/thyristor) rectifier**, it cannot ramp-limit; B needs an MV AC-coupled HESS (as modelled in Exp #3) or an AFE upgrade, and the saving can be credited to the SST. Because −230.825 €/kW IT is an SST deficit (NPV C − B), crediting the saving **reduces** the gap: −230.825 + 34.863 = **≈ −196.0 €/kW IT** (coupling only), or −230.825 + 81.786 = **≈ −149.0 €/kW IT** with the full Base decomposition (coupling + C2 controller + τ).
- If baseline B uses an **AFE rectifier + DC-bus HESS**, B captures roughly the same saving minus the AFE premium, and the gap stays ≈ −230.8 €/kW IT, narrowed only by the AFE premium that B must pay (gap ≈ −230.8 + premium).
- Reporting rule: show the SST gap both with and without the coupling saving, and state B's rectifier type explicitly. The AFE premium is unquantified, so report the break-even premium (≈ 34.9 €/kW IT, the premium at which the coupling saving is cancelled) instead of a point value. This is a candidate tornado/breakeven parameter for a later run; Exp #3 numbers are unchanged.

**Reporting rule, Chief Engineer (2026-12-09): role of the AC-coupled HESS.**
The conventional AC-coupled storage (MV 20 kV AC or 400–415 V AC UPS level) is kept in this study **only as a Legacy Reference Benchmark**, like the GB200 software-smoothing benchmark. Its purpose is to show the total transition gain to the 800 V DC-HESS architecture with C2 @ τ\*: **+81.8 €/kW IT** (Base), of which **+34.9 €/kW IT** is the pure, like-for-like coupling effect. This gain is **not** credited automatically to the strictly like-for-like SST gap of **−230.8 €/kW IT** (Project 1, NPV C − B), because a conventional 800 V DC chain (50 Hz transformer + rectifier) can also use DC-side HESS if it adds an AFE, at extra cost. The credited figures above (≈ −196.0 and ≈ −149.0 €/kW IT) are therefore upper-bound illustrations for a passive-rectifier baseline only, not the headline SST gap.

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
