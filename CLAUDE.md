# CLAUDE.md — SST / HESS 800 V DC Sandbox

Experimental sandbox for the dynamics and sizing of a **DC-coupled HESS
(Supercapacitors + LFP BESS)** on the **800 V DC bus of a Solid-State
Transformer (SST)** feeding AI data-center load transients.
Status: exploratory. No final report, no GitHub push until told otherwise.

## Locked contract (standalone repo, aligned with the static baseline)

All values live in **`src/config.py`**, the only place they are changed.
Experiments #1–#2 (`hess_sim.py`, `smart_controller.py`, figures 01–05) are frozen.

### System
- **20 MW IT** AI data center, **20 kV AC → 800 V DC**, **COD 2029**, evaluation horizon **15 years**.

### Shared economics (taken from the static baseline, `src/static_sst_baseline.py`)
- **WACC = 5 % real** (sensitivity 3–8 %), **electricity = 0.135 €/kWh** (135 €/MWh, range 0.105–0.200),
  load factor 0.75, **real 2026 €**, USD/EUR = 1.1193 (ECB, 23 Oct 2026).
- Discounting: every cash flow in year t is multiplied by `(1 + WACC)^(-t)`, t = 0 at COD.
- Link to the static baseline: SST vs transformer + rectifier gap **−231 €/kW IT** (NPV C − B, 15 yr, 5 % real).

### Hard physical limits
- V_dc within **760–840 V** (800 V ± 5 %).
- LFP BESS **|P| ≤ 2C**, all sized ratings carry a **+10 % margin**.
- SC SoC window **20 %–100 %**, resting **60 %**; BESS SoC 10 %–90 %, resting 50 %.
- **EFC_year = E_throughput_year / (2 · E_nom)** (throughput = charge + discharge energy).
- LFP life limit: **6 000 EFC or 15 years calendar life**, whichever comes first → augmentation/replacement.

### Scope
- **Core:** (1) BESS-only failure case; (2) C2 vs C1 gains; (3) 15-year TCO with τ* optimisation and
  DC-coupled 800 V vs AC-coupled 20 kV HESS; (4) link to the −231 €/kW IT SST gap of the static baseline.
- **Supporting:** grid ramp-rate sweep 0.2–2.0 MW/s; training vs inference profiles and 4 × 5 MW
  asynchronous clusters; N-1 contingency and back-to-back checkpoints; Dual-Use (FCR / peak-shaving)
  with a strictly reserved SoC/power band for the data-center duty.

### Workflow rule (multi-agent, `.claude/agents/`)
`data-researcher` (cited inputs) → `sim-engineer` (`src/`, `results/*.csv`) → `econ-modeler`
(`results/*.csv`) → **`physics-auditor`** → `viz-publisher` (`outputs/`, `README.md`).
**No result is final, and none goes into a figure or the README, without a `PASS` from `physics-auditor`.**

## Chief Engineer's physics rules (non-negotiable)

### 1. Unit consistency
| Quantity | Units used in code, plots and reports |
|---|---|
| Power    | **MW** (system level), **kW** (sub-system / gains) |
| Energy   | **MWh** (BESS), **kWh** (supercapacitors, losses), J only internally |
| Voltage  | **V** |
| Time     | **s** |
| Capacitance | **F** |

- Internally the simulator works in **SI base units (W, J, V, s, F)**; conversion
  to MW / MWh / kWh happens only at the I/O boundary (profile in, plots/reports out).
- Every variable name carries its unit suffix (`p_load_w`, `e_bess_j`, `v_dc_v`, `t_s`).
- Never mix MW and kW in the same expression without an explicit conversion constant.

### 2. DC-link dynamics (the only allowed bus equation)

    C_dc * V_dc * dV_dc/dt = P_SST + P_BESS + P_SC - P_load - P_chopper

Sign convention: source powers (SST, BESS, SC) are **positive when injecting into
the bus** (BESS/SC discharging). `P_load` and `P_chopper` are positive sinks.
Implemented in energy form `d(½·C_dc·V_dc²)/dt = ΣP`, which is the same equation
and is exactly energy-conserving under discretisation.

### 3. DC-bus voltage window
- Nominal **800 V**, acceptable **800 V ± 5 % → 760 V … 840 V**.
- The braking chopper is a **safety valve only** (clamps at ≤ 840 V); a design
  that relies on it in normal operation is wasting energy and must be flagged.
- Below 640 V (0.8 pu) the load is assumed to fall out of constant-power
  operation (PSU under-voltage) — any such event counts as **unserved energy**.

### 4. Storage operating limits
- **LFP BESS: |P_BESS| ≤ 2C** (P_max [MW] = 2 · E_rated [MWh]). Hard clip in the
  controller, verified after every run. SoC window 10 %–90 %, resting 50 %.
- **Supercapacitors: resting SoC ≈ 60 %** (energy-based SoC, window 20 %–100 %)
  → symmetric ±40 % headroom/footroom for both step-up (discharge) and
  checkpoint step-down (charge) events. A slow recovery loop returns the SC to 60 %.
- SoC limits are enforced in the controller (no charging at max, no discharging at min).

### 5. Energy-balance check — mandatory in every simulation
Every run must end with an automatic check:

    ΔE_Cdc = ∫(P_SST + P_BESS + P_SC − P_load − P_chopper) dt      (bus)
    ΔE_store,internal = −∫P_terminal dt − E_losses                   (each storage)

Relative error must be < 1e-6 of the total energy throughput, otherwise the run
is invalid. `src/verify_physics.py` enforces this together with the 2C and ±5 % checks.

### 6. Numerical rules
- Time step **dt ≤ 0.1 s** (the default is 1 ms, because the DC link time
  constant is milliseconds: C_dc·V²/P ≈ 0.5·800²/4e6 ≈ 80 ms to fully drain the
  link energy, ~4 ms to leave the ±5 % window).
- Converter lags use exact exponential discretisation (unconditionally stable).
- Random jitter in load profiles always uses a fixed seed (reproducible runs).

## Layout
- `src/ai_load_profile.py` — AI training-cluster load profile generator
- `src/hess_sim.py` — time-domain simulator (scenarios A/B/C, auto-sizing)
- `src/verify_physics.py` — physics tests (`python3 src/verify_physics.py`)
- `src/run_experiment.py` — comparative experiment #1 (A/B/C) → `outputs/01–03*.png`, `summary.json`
- `src/smart_controller.py` — experiment #2: C1 (LPF) vs C2 (Smart: no-opposition clamp,
  BESS deadband, SST-driven SC SoC restoration), two-stage converter + cell loss model, sizing
- `src/run_experiment2.py` — experiment #2 → `outputs/04–05*.png`, `summary_exp2.json`
