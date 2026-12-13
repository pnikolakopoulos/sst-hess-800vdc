"""Project 2 central configuration: the locked contract, kept in one place.

Every techno-economic script (and every new simulation from Experiment #3 on)
imports its boundary conditions from here, so they can change from a single point.
Experiments #1-#2 (hess_sim.py, smart_controller.py, ai_load_profile.py) take every
dataclass default from this file (single source of truth; verify_physics.py asserts it).

Shared economic assumptions are aligned with the static baseline
(src/static_sst_baseline.py `Params`):
real discount rate 5 %, electricity 135 €/MWh, real 2026 euros, 15-year horizon.
Units follow CLAUDE.md: MW / MWh at system level, kW / kWh at sub-system level,
V, s, F; money in EUR (real 2026).
"""
from __future__ import annotations

# ---------------------------------------------------------------- system
P_IT_MW = 20.0                  # IT load of the AI data center
V_MV_AC_KV = 20.0               # medium-voltage AC bus
V_DC_NOM_V = 800.0              # rack DC bus
C_DC_F = 0.5                    # aggregate DC-link capacitance [F] (Exp #1-#2 value)
COD_YEAR = 2029                 # commercial operation date
HORIZON_YEARS = 15              # evaluation horizon
PRICE_BASE_YEAR = 2026          # real euros of this year (as the static baseline)

# ---------------------------------------------------------------- economics (= Static baseline)
WACC = 0.05                     # real discount rate (Static baseline Params.rate)
WACC_RANGE = (0.03, 0.08)       # sensitivity range (Static baseline tornado)
ELECTRICITY_EUR_PER_KWH = 0.135         # Static baseline Params.elec_price = 135 €/MWh
ELECTRICITY_RANGE_EUR_PER_KWH = (0.105, 0.200)  # Static baseline tornado
LOAD_FACTOR = 0.75              # Static baseline Params.load_factor
HOURS_PER_YEAR = 8760.0
USD_PER_EUR = 1.1193            # ECB, 23 Oct 2026 (Static baseline)
SST_GAP_EUR_PER_KW_IT = -231.0  # Static baseline base-case NPV (C − B), 15 yr, 5 % real

# ---------------------------------------------------------------- hard physical limits
V_DC_MIN_V = 760.0              # 800 V − 5 %
V_DC_MAX_V = 840.0              # 800 V + 5 %
V_UVLO_V = 640.0                # 0.8 pu: below this the load leaves constant-power mode
V_CHOPPER_CLAMP_V = 835.0       # braking chopper clamp (safety valve only)
CHOPPER_P_MAX_MW = 10.0
BESS_C_RATE_MAX = 2.0           # LFP: |P_BESS| [MW] <= 2 · E_nom [MWh]
SIZING_MARGIN = 1.10            # +10 % on every sized rating
BESS_SOC_MIN, BESS_SOC_REST, BESS_SOC_MAX = 0.10, 0.50, 0.90
SC_SOC_MIN, SC_SOC_REST, SC_SOC_MAX = 0.20, 0.60, 1.00

# ---------------------------------------------------------------- numerics / reproducibility
DT_S = 1e-3                     # default time step [s]
DT_MAX_S = 0.1                  # CLAUDE.md rule 6: dt <= 0.1 s
SEED = 42                       # fixed seed for all random jitter
TOL_ENERGY_REL = 1e-6           # energy-balance tolerance (relative to throughput)
SIZING_UNLIMITED_FACTOR = 1e6   # sizing probe runs: 'infinite' reservoir = this many MWh / kWh
UNLIMITED_POWER_W = float('inf')  # sizing probe runs: no power clip (same convention in both simulators)
SIZING_SLACK = 1.0 + 1e-6       # re-sizing overshoot so the verified margin lands strictly >= SIZING_MARGIN
TOL_STATUS_KWH = 1e-9           # numerical zero for energy-based feasibility criteria
TOL_MARGIN = 1e-9               # numerical slack when asserting margin >= SIZING_MARGIN

TAU_SWEEP_S = (1.0, 2.0, 5.0, 10.0, 20.0, 40.0)   # Exp #1 LPF time-constant sweep

# ---------------------------------------------------------------- unit constants
W_PER_KW = 1e3
W_PER_MW = 1e6
KW_PER_MW = 1e3
J_PER_KWH = 3.6e6
KWH_PER_MWH = 1e3
J_PER_MWH = J_PER_KWH * KWH_PER_MWH     # 3.6e9
S_PER_H = 3600.0
MS_PER_S = 1e3
PCT = 100.0
PCT_PER_FRAC = 100.0            # percentage points per fraction (pp -> fraction divisor)

# ---------------------------------------------------------------- AI load profile (fractions of P_IT_MW)
LOAD_BASE_FRAC = 0.78           # base load  = 15.6 MW
LOAD_STEP_UP_FRAC = 0.20        # +4.0 MW synchronous bursts -> 19.6 MW (+ jitter, clipped at P_IT)
LOAD_CHECKPOINT_DROP_FRAC = 0.25  # -5.0 MW checkpoint -> 10.6 MW
LOAD_STEP_UP_DURATION_S = 18.0
LOAD_CHECKPOINT_DURATION_S = 10.0
LOAD_STEP_UP_STARTS_S = (15.0, 60.0, 105.0, 175.0, 220.0, 265.0)
LOAD_CHECKPOINT_STARTS_S = (140.0, 245.0)
LOAD_EDGE_TIME_S = 0.02
LOAD_JITTER_PCT_OF_BASE = 0.5   # 1-sigma [% of base load]
LOAD_JITTER_TAU_S = 0.5
PROFILE_T_END_S = 300.0

# ---------------------------------------------------------------- plant parameters shared by Exp #1 / #2
SST_P_MAX_MW = 30.0
SST_P_MIN_MW = 0.0              # no export to the MV grid
SST_RAMP_MW_PER_S = 0.5         # grid-side ramp-rate limit
SST_TAU_S = 0.010
SST_KV_KW_PER_V = 10.0          # scenario A droop
BESS_TAU_S = 0.050
BESS_KV_KW_PER_V = 5.0          # scenario B droop
BESS_REC_TIME_S = 120.0
SC_TAU_S = 0.002
SC_KV_KW_PER_V = 40.0
SC_REC_TIME_S = 60.0
LPF_TAU_S = 5.0
# Exp #1 single-stage one-way efficiencies
EXP1_BESS_ETA = 0.96
EXP1_SC_ETA = 0.98
# Exp #2 two-stage (converter x cell) one-way efficiencies
BESS_ETA_CONV, BESS_ETA_CELL = 0.975, 0.98
SC_ETA_CONV, SC_ETA_CELL = 0.98, 0.99
# Starting (pre-sizing) ratings of the dataclass defaults
BESS_E_SEED_MWH = 2.0
SC_E_SEED_KWH = 10.0
SC_P_SEED_MW = 8.0
# Exp #2 C2 smart-controller parameters
C2_BESS_DEADBAND_MW = 0.25
C2_SST_SOC_GAIN_MW_PER_PU = 1.75
C2_SST_SOC_LIMIT_MW = 0.35

# ---------------------------------------------------------------- Exp #3 / #4 inputs (real 2026 EUR)
# Low / Base / High parameter cases. Sources, conversions and confidence: docs/assumptions_register.md.
# Convention: "low" = low-COST case (favourable to the investment), "high" = high-COST case.
# This is an input store only; no economic model lives here (that is econ-modeler's job).
CASES = ("low", "base", "high")

# --- CAPEX (installed, COD 2029 prices, real 2026 EUR)
LFP_RACK_EUR_PER_KWH = {"low": 90.0, "base": 135.0, "high": 190.0}        # 2C installed, excl. PCS  [CE decision]
LFP_AUGMENTATION_EUR_PER_KWH = {"low": 70.0, "base": 105.0, "high": 150.0}  # cells / modules, 2029    [CE decision]
# LFP real cost change 2029 -> 2039, per year (negative = decline). Low-cost case = fastest decline.
LFP_LEARNING_FRAC_PER_YR = {"low": -0.070, "base": -0.040, "high": -0.015}
LFP_LEARNING_FIRST_YEAR, LFP_LEARNING_LAST_YEAR = 2029, 2039
SC_MODULE_EUR_PER_KWH = {"low": 6000.0, "base": 11000.0, "high": 20000.0}   # EDLC modules installed      [CE decision]
DCDC_BESS_EUR_PER_KW = {"low": 50.0, "base": 85.0, "high": 130.0}         # 800 V DC/DC PCS, BESS branch [CE decision]
DCDC_SC_EUR_PER_KW = {"low": 70.0, "base": 110.0, "high": 160.0}          # 800 V DC/DC PCS, SC branch   [CE decision]
AC_COUPLED_TOTAL_EUR_PER_KW = {"low": 110.0, "base": 150.0, "high": 210.0}  # 20 kV: PCS + MV trafo + switchgear [CE decision]

# --- fixed O&M, fraction of CAPEX per year
OM_BESS_FRAC_PER_YR = 0.025
OM_SC_FRAC_PER_YR = 0.010
OM_POWER_ELECTRONICS_FRAC_PER_YR = 0.020

# --- life (80 % SoH, 2C, no extra stress factor)
LFP_EFC_LIMIT_CASES = {"low": 4000.0, "base": 6000.0, "high": 8000.0}
LFP_CALENDAR_LIFE_YEARS_CASES = {"low": 10.0, "base": 15.0, "high": 20.0}
SC_CYCLE_LIFE_CYCLES = 1.0e6
SC_CALENDAR_LIFE_YEARS_CASES = {"low": 12.0, "base": 15.0, "high": 20.0}
LFP_EFC_LIMIT = LFP_EFC_LIMIT_CASES["base"]                   # = 6 000 (contract; Base)
LFP_CALENDAR_LIFE_YEARS = LFP_CALENDAR_LIFE_YEARS_CASES["base"]  # = 15 (contract; Base)

# --- efficiencies (one-way, fractions)
ETA_AC_PCS_FRAC = 0.985
ETA_MV_TRAFO_FRAC = 0.990
# ETA_SST is DERIVED from the static baseline, not a measured value. Static baseline
# (src/static_sst_baseline.py) holds NO absolute SST
# efficiency; it holds only the gap  d_eta_pp = 0.5 pp (SST chain C minus transformer+rectifier chain B,
# range 0-1.5 pp; static_sst_baseline.Params.d_eta_pp) and the statement that chain B's total losses are 1.4-1.9 %
# (workbook sheet "Αποτέλεσμα" (Result), cell D11). Hence  ETA_SST = (1 - B_losses) + d_eta:
#   Base : (1 - 0.0165) + 0.005 = 0.9885   (mid-point of the 1.4-1.9 % B losses, gap 0.5 pp)
#   Low  : (1 - 0.019 ) + 0.000 = 0.981    (B losses 1.9 %, gap 0)
#   High : (1 - 0.014 ) + 0.005 = 0.991    (B losses 1.4 %, gap 0.5 pp)
P1_CHAIN_B_LOSS_FRAC_RANGE = (0.014, 0.019)       # workbook "Αποτέλεσμα" D11
P1_D_ETA_PP_BASE = 0.5                            # static_sst_baseline.Params.d_eta_pp
P1_D_ETA_PP_CASES = {"low": 0.0, "base": 0.5, "high": 0.5}   # gap used per case (see derivation above)
_P1_B_LOSS_FRAC_CASES = {"low": P1_CHAIN_B_LOSS_FRAC_RANGE[1],
                         "base": 0.5 * (P1_CHAIN_B_LOSS_FRAC_RANGE[0] + P1_CHAIN_B_LOSS_FRAC_RANGE[1]),
                         "high": P1_CHAIN_B_LOSS_FRAC_RANGE[0]}
ETA_SST_FRAC = {k: round(1.0 - _P1_B_LOSS_FRAC_CASES[k] + P1_D_ETA_PP_CASES[k] / PCT_PER_FRAC, 6) for k in CASES}
SST_GAP_EXACT_EUR_PER_KW_IT = -230.825   # exact static baseline value, static_sst_baseline.npv() (C - B, 15 y, 5 % real)

# --- Exp #4 parameters (stored only)
RAMP_SWEEP_MW_PER_S = (0.1, 0.2, 0.5, 1.0, 2.0)
FCR_NET_REVENUE_EUR_PER_KW_YR = {"low": 18.0, "base": 32.0, "high": 48.0}        # Modo realised battery FCR (DE)
DEMAND_CHARGE_EUR_PER_KW_YR = {"low": 101.6, "base": 166.4, "high": 183.0}       # Netz Leipzig 2026 MV >= 2500 h band
# Software power-smoothing benchmark (NVIDIA GB200), energy overhead, arXiv:2508.14318 Sec. IV-B (StratoSim)
GB200_SMOOTHING_ENERGY_OVERHEAD_FRAC = 0.105

# --- Exp #3 simulation parameters
TAU_SWEEP_FINE_S = (1.0, 2.0, 3.0, 5.0, 7.5, 10.0, 15.0, 20.0, 30.0, 45.0,
                     60.0, 90.0, 120.0, 180.0, 240.0)   # C1 / C2 fine LPF-tau sweep (extended: tau* not bracketed at 45 s)
TAU_SWEEP_CHECK_S = 5.0                 # tau at which the sweep must reproduce Exp #2 exactly
SST_RAMP_REGIME2_MW_PER_S = 0.1      # Regime 2: slower grid/SST ramp limit for the tau sweep (base SST_RAMP_MW_PER_S = 0.5 untouched)
TAU_SWEEP_REGIME2_CSV = "exp3_tau_sweep_0p1mws.csv"
# Periodic (back-to-back) feasibility: the annualisation assumes the 300 s profile repeats back-to-back (~1e5 periods/yr),
# so a design must reach a limit cycle: per-period change of stored energy (BESS and SC separately) < tol * usable window
N_REPEAT_PERIODS = 6                    # initial sizing run (back-to-back periods); final sizing is on the converged run
N_PERIODIC_START = 12                   # first convergence run [periods]; doubled until converged or N_PERIODIC_MAX
N_PERIODIC_MAX = 60                     # cap [periods]; not converged by then -> non-periodic SoC drift
PERIODIC_DRIFT_TOL_FRAC = 1e-3          # per-period |dE_stored| / usable window (SOC_MAX - SOC_MIN) * E_rated, 2 consecutive periods
PERIODIC_PEAK_TOL_FRAC = 1e-4           # extrapolated remaining growth of the per-period sizing needs (SoC dev., peaks) < this x need
PERIODIC_TAIL_SAFETY = 2.0              # margin is evaluated on need + this x extrapolated remaining growth (conservative)
PERIODIC_RATIO_WINDOW = 3               # decay ratio r = (|x_n| / |x_(n-window)|)^(1/window); requires r < 1 (contracting)
PERIODIC_FLOOR_FRAC = 1e-3              # increments below this fraction of their tolerance count as zero (no ratio estimate)
TAU_SWEEP_REGIME1_CSV = "exp3_tau_sweep_c1_c2.csv"   # Regime 1 (base ramp) periodic sweep; also the econ input
# AC-coupled physics check (storage at 20 kV, upstream of the SST)
AC_LPF_TAU_CANDIDATES_S = (3.0, 5.0, 10.0)        # LPF split tau for the AC case (ii) (DC tau* candidates)
AC_SST_TAU_VARIANTS_S = (0.005, 0.002, 0.001)     # faster-SST variants of case (ii) at LPF_TAU_S (SST_TAU_S is the base)
AC_CASE_I_STORAGE_SCALE_FRAC = (0.0, 1.0, 10.0)   # case (i): AC storage = scale x case-(ii) design (0 = no storage)

# ---------------------------------------------------------------- Exp #3 duty-cycle assumptions (Low-Estimate)
# Annual stress factor = sum over workload modes of (time share x stress factor of the mode); it scales the
# 300 s stress-test throughput and losses to a year (see run_experiment3_econ.py).
# NO SOURCE for the per-mode stress factors and time shares (engineering estimate by Chief Engineer / econ-modeler,
# Low-Estimate); arXiv 2508.14318 gives qualitative support only (training = synchronous swings, inference = smooth).
# The 300 s profile is a synchronous-training stress profile, so sync training carries LOAD_FACTOR (0.75) as in the static baseline.
DUTY_CASES = ("low", "base", "high")      # Low-Stress / Base / High-Stress (upper bound)
DUTY_MODES = ("sync_training", "async_finetuning", "inference", "idle_maintenance")
DUTY_STRESS_FRAC_PER_MODE = {"sync_training": LOAD_FACTOR, "async_finetuning": 0.35,
                             "inference": 0.15, "idle_maintenance": 0.0}
DUTY_TIME_MIX_FRAC = {
    "high": {"sync_training": 1.00, "async_finetuning": 0.00, "inference": 0.00, "idle_maintenance": 0.00},
    "base": {"sync_training": 0.45, "async_finetuning": 0.15, "inference": 0.25, "idle_maintenance": 0.15},
    "low":  {"sync_training": 0.05, "async_finetuning": 0.10, "inference": 0.55, "idle_maintenance": 0.30},
}
DUTY_TRAINING_MODES = ("sync_training", "async_finetuning")   # modes that count as 'training' for the GB200 benchmark

# ---------------------------------------------------------------- Exp #3 econ decision rule / solver ranges (not physics)
EUR_PER_MEUR = 1.0e6                    # unit constant: EUR per M EUR
RESIDUAL_CREDIT_IN_BASE_FLAG = 0            # Chief Engineer decision: 1 = Base TCO includes the year-15 residual-value credit, 0 = no credit (Base)
TAU_DECISION_TOL_FRAC = 0.02            # decision-rule tau = smallest tau with TCO within 2 % of the grid minimum
TAU_PLATEAU_TOL_FRAC = 0.01             # reported plateau = all tau within 1 % of the grid minimum
# Bisection / scan ranges of the breakeven (switching-value) search: (low, high) in the unit given in the key
BREAKEVEN_RANGES = {
    "sc_eur_per_kwh": (0.0, 1.0e6),               # BE1 (extended from 1e5 after the SC-price investigation)
    "duty_stress_frac": (0.0, 1.0),
    "electricity_eur_per_kwh": (0.0, 2.0),
    "ac_total_eur_per_kw": (0.0, 400.0),
    "gb200_overhead_frac": (0.0, GB200_SMOOTHING_ENERGY_OVERHEAD_FRAC),
    "lfp_rack_eur_per_kwh_shift_scan": (0.0, 600.0),
    "sc_eur_per_kwh_shift_scan": (0.0, 4.0e4),
    "lfp_efc_limit_shift_scan": (1.0e3, 2.0e4),
    "electricity_eur_per_kwh_shift_scan": (0.0, 1.0),
}

# ---------------------------------------------------------------- Exp #3 TCO rule (MUST be used)
# Exp #3 (TCO) MUST use  lfp_life_years = min(LFP_CALENDAR_LIFE_YEARS, LFP_EFC_LIMIT / EFC_yr)
# with EFC_yr = throughput_yr / (2 * E_nom)  (see the helpers below).  Never assume 15 yr blindly.


def discount_factor(t_years: float, wacc: float = WACC) -> float:
    """(1 + WACC)^(-t); t = 0 is the COD year (undiscounted)."""
    return (1.0 + wacc) ** (-t_years)


def efc_per_year(e_throughput_year_mwh: float, e_nom_mwh: float) -> float:
    """EFC_year = E_throughput_year / (2 · E_nom); throughput = charge + discharge."""
    return e_throughput_year_mwh / (2.0 * e_nom_mwh)


def lfp_life_years(efc_year: float, calendar_life_years: float = LFP_CALENDAR_LIFE_YEARS,
                   efc_limit: float = LFP_EFC_LIMIT) -> float:
    """Battery life = min(calendar life, cycle life) [years].
    Defaults are the Base case (15 y, 6 000 EFC); pass LFP_CALENDAR_LIFE_YEARS_CASES[case] and
    LFP_EFC_LIMIT_CASES[case] for Low / High."""
    if efc_year <= 0:
        return calendar_life_years
    return min(calendar_life_years, efc_limit / efc_year)


def sc_life_years(cycles_year: float, calendar_life_years: float = SC_CALENDAR_LIFE_YEARS_CASES["base"],
                  cycle_limit: float = SC_CYCLE_LIFE_CYCLES) -> float:
    """Supercapacitor life = min(calendar life, cycle life / cycles per year) [years]."""
    if cycles_year <= 0:
        return calendar_life_years
    return min(calendar_life_years, cycle_limit / cycles_year)


def annualise_throughput_mwh(e_run_mwh: float, duration_s: float, duty: float = 1.0) -> float:
    """Extrapolate the throughput of one profile run to a year: the profile is repeated
    back-to-back (duty = 1.0) or scaled by a load factor (duty = LOAD_FACTOR)."""
    return e_run_mwh / duration_s * HOURS_PER_YEAR * S_PER_H * duty


# ============================================================================ Exp #4 simulation parameters (additions)
# Physics inputs only (no economics). Sources: engineering assumptions of the Chief Engineer / sim-engineer unless stated;
# see docs/assumptions_register.md (Exp #4 section is written by the data-researcher / viz stage, not here).
# ETA_SST = ETA_SST_FRAC["base"] = 0.9885 is an econ input: the DC-bus simulator works at bus level and does not use it.

# --- 4A: grid ramp-rate sweep (RAMP_SWEEP_MW_PER_S above), periodic (limit-cycle) sizing, +10 % margin
TAU_SWEEP_EXP4_S = (1.0, 2.0, 5.0, 10.0, 15.0, 30.0, 45.0, 90.0, 180.0, 240.0)   # indicative LPF-tau grid (subset of TAU_SWEEP_FINE_S)
EXP4_RAMP_CSV = "exp4_ramp_rate_sweep.csv"
EXP4_WORKLOAD_CSV = "exp4_workloads.csv"
EXP4_RESILIENCE_CSV = "exp4_resilience_n1.csv"
EXP4_RESILIENCE_TS_CSV = "exp4_resilience_timeseries.csv"
# audited Exp #3 periodic sweeps that may be re-used for a ramp (only if the re-run of a point matches the ratings)
EXP4_REUSE_RAMP_CSV = {0.5: TAU_SWEEP_REGIME1_CSV, 0.1: TAU_SWEEP_REGIME2_CSV}
EXP4_REUSE_RTOL = 1e-6                  # relative tolerance when matching ratings / V_dc_min of a re-run to the audited CSV
EXP4_N_WORKERS = 5                      # parallel worker processes (compute resource only; results do not depend on it)

# --- 4B: workload profiles (300 s, periodic over PROFILE_T_END_S, peak <= P_IT_MW)
# (i) asynchronous training: N clusters, each = the Exp #1 sync-training profile scaled to P_IT / N, with independent
#     random phase offsets (circular shift => wrap-around, exactly periodic) and its own periodic OU jitter.
ASYNC_N_CLUSTERS = 4                    # 4 x 5 MW
ASYNC_PHASE_SEED = SEED + 1             # fixed seed of the phase offsets (rejection-sampled, see next line)
ASYNC_MIN_PHASE_SEPARATION_S = 20.0     # minimum circular separation between any two cluster offsets (events do not coincide)
ASYNC_JITTER_SEED_BASE = SEED + 10      # cluster i jitter seed = base + i
# (ii) AI inference: smooth filtered noise + request bursts, no checkpoints, same mean load as the sync baseline.
# NO SOURCE for the numbers (engineering estimate, Low-Estimate); arXiv 2508.14318 gives qualitative support only
# (inference = many small independent requests = smooth aggregate).
INFER_SEED = SEED + 20
INFER_NOISE_SIGMA_FRAC_OF_IT = 0.015    # 1-sigma of the slow filtered noise [fraction of P_IT] (= 0.3 MW)
INFER_NOISE_TAU_S = 3.0                 # noise correlation time (periodic OU spectrum)
INFER_BURST_COUNT = 24                  # request bursts per 300 s period
INFER_BURST_AMP_FRAC_RANGE_OF_IT = (0.01, 0.03)    # burst amplitude, uniform [fraction of P_IT] (0.2 .. 0.6 MW)
INFER_BURST_DURATION_S_RANGE = (3.0, 12.0)         # burst duration, uniform [s]
INFER_BURST_EDGE_S = 0.5                # burst rise / fall time (batching smooths the edges vs 20 ms of the training profile)
LOAD_RAMP_WINDOW_S = 1.0                # window of the 'max load ramp over 1 s' statistic
BASELINE_PROFILE_NAME = "sync_training_baseline"

# --- 4C: N-1 / N+1 resilience on FIXED ratings (no re-sizing)
SC_N_STRINGS = 4                        # parallel SC strings (each with its own modules and DC/DC share); equal strings
SC_STRINGS_LOST_N1 = 1                  # N-1: one string lost, isolated at the resting SoC
SC_N1_FACTOR_FRAC = (SC_N_STRINGS - SC_STRINGS_LOST_N1) / SC_N_STRINGS    # 0.75 on SC energy and power
SC_N_PLUS1_FACTOR_FRAC = SC_N_STRINGS / (SC_N_STRINGS - SC_STRINGS_LOST_N1)   # 4/3: one spare string on top of the N-1 design
B2B_N_EVENTS = 3                        # consecutive checkpoint drops (and, in the mixed profile, preceding step-ups)
B2B_GAP_S = 10.0                        # recovery gap between consecutive events [s]
B2B_LEAD_IN_S = 20.0                    # rest at base load before the first event [s]
B2B_TAIL_S = 30.0                       # rest at base load after the last event [s]
RESILIENCE_DESIGNS = (                  # (design id, controller, tau [s], grid ramp [MW/s], audited CSV)
    ("R1_C2_tau90_0p5mws", "C2", 90.0, 0.5, TAU_SWEEP_REGIME1_CSV),
    ("R2_C2_tau30_0p1mws", "C2", 30.0, 0.1, TAU_SWEEP_REGIME2_CSV),
)
N_PLUS1_BISECT_MAX_FRAC = 1.0           # upper bound of the extra installed SC fraction searched
N_PLUS1_BISECT_TOL_FRAC = 0.002         # bisection tolerance on the extra SC fraction
RESILIENCE_TS_DECIMATION_S = 0.01       # time-series output step for figure 10 [s]
INFER_NOISE_FILTER_ORDER = 2            # cascaded first-order low-pass stages of the inference noise (2 = differentiable, smooth)
RESILIENCE_TS_SIGNIFICANT_DIGITS = 6      # significant digits written to the time-series CSV (file size only)


# ============================================================================ Exp #4 econ / 4D  (econ-modeler, appended 2026-12-09)
# Inputs of run_experiment4_econ.py only. No existing value above is changed. Every row is also in docs/assumptions_register.md s10.
# Dual-Use (FCR / peak shaving) case convention: low / base / high = lower / higher NUMERIC value. The 4D scenario cases map them as
#   pessimistic = low revenue price + HIGH throughput + HIGH peak-shave duration; base = base; optimistic = high revenue + LOW throughput
#   + LOW duration (revenue prices FCR_NET_REVENUE_EUR_PER_KW_YR / DEMAND_CHARGE_EUR_PER_KW_YR are defined in the Exp #4 block above).
# FCR energy reservoir (limited-energy-reservoir, LER) per direction per MW offered [MWh/MW = h]: 15 min = 0.25 h.
# SOURCE: Chief Engineer instruction (German / ENTSO-E 15-min LER requirement; ENTSO-E SO GL (EU) 2017/1485 Art. 156 and the German
# TSO FCR prequalification conditions). NOT re-verified against the primary text by econ-modeler -> confidence Medium; verify before report.
FCR_LER_ENERGY_H_PER_DIRECTION = 0.25
# FCR throughput (charge + discharge energy) per MW offered per year [MWh/MW-yr]: ~0.11 x P_nom mean absolute activation incl. SoC
# restoration. NO SOURCE (engineering estimate, Low-Estimate).
FCR_THROUGHPUT_MWH_PER_MW_YR = {"low": 600.0, "base": 1000.0, "high": 1500.0}
# Peak shaving: energy duration the BESS must hold per MW shaved [h] (NO SOURCE, engineering estimate, Low-Estimate)
PEAK_SHAVE_ENERGY_H_PER_MW = {"low": 0.5, "base": 1.0, "high": 2.0}
# Peak shaving: full discharge events per year (each = discharge of PEAK_SHAVE_ENERGY_H x MW + recharge; throughput counted both ways).
# NO SOURCE (engineering estimate, Low-Estimate): 12 = one billing-peak event per month, 250 = daily on working days.
PEAK_SHAVE_EVENTS_PER_YR = {"low": 12.0, "base": 50.0, "high": 250.0}
# Fraction of the shaved kW that is actually billed as avoided demand charge (NO SOURCE, engineering estimate; 1.0 = optimistic upper bound)
PEAK_SHAVE_REALISATION_FRAC = 1.0
DUAL_USE_RAMP_MW_PER_S = 0.5            # Regime 1 ramp whose C2 tau* is the 4D base design
DUAL_USE_EXTRA_BESS_MAX_MWH = 12.0      # co-optimisation sweep: extra BESS energy on top of the tau* design, 0 .. max [MWh]
DUAL_USE_EXTRA_BESS_STEP_MWH = 0.05     # sweep step [MWh]
DUAL_USE_SPLIT_STEPS = 50               # FCR / peak-shave power split grid (fractions k / steps of the offerable power)
DUAL_USE_PRICE_ESCALATION_FRAC_PER_YR = 0.0   # real revenue price change per year (0 = flat real; no FCR price cannibalisation modelled)
# Peak shaving: maximum shaveable demand reduction [fraction of P_IT_MW]. A flat AI-training load has a flat-topped 15-min demand
# distribution, so only the top few per cent of the billing peak can be shaved by a 0.5-2 h reservoir.
# NO SOURCE (engineering estimate, Low-Estimate); DOMINANT uncertainty of the peak-shaving revenue. 0.05 x 20 MW = 1 MW (Base).
PEAK_SHAVE_MAX_FRAC_OF_IT = {"low": 0.025, "base": 0.05, "high": 0.10}


# ============================================================================ Exp #4E  Systemic SST Gap Closure (econ-modeler, appended 2026-12-13)
# Pure techno-economics, no simulation. Case convention here: "low" = LEAST favourable to the SST, "high" = MOST favourable
# (for numeric inputs whose sign of effect is ambiguous the script enumerates the corners; see run_experiment4e_systemic.py).
# Every row is also in docs/assumptions_register.md section 11. Positive EUR/kW IT = moves the SST gap towards zero.
E4E_CASES = ("low", "base", "high")
# --- static baseline anchors (values the 4E bridge must NOT double count)
P1_RED_B = 4.0 / 3.0                    # Static baseline Params.red_b ("4-to-make-3")
P1_RED_C = 1.25                         # Static baseline Params.red_c (4+1)
P1_SPACE_M2_PER_MW_CREDITED = 1.0       # Static baseline Params.space_m2_per_mw, already credited in the -230.825
P1_BUILDING_EUR_PER_M2 = 4856.400875547217   # Static baseline Params.building_cost = RSMeans 505 USD/ft2 (505*10.7639/1.1193)
P1_BREAKEVEN_SST_PRICE_EUR_PER_KW = 418.07239342377653    # Static baseline base break-even SST price, full precision (static_sst_baseline.break_even_sst_price)
P1_BREAKEVEN_SST_PRICE_LFL_EUR_PER_KW = 437.29199375101643  # Static baseline like-for-like "both" (red_b = 1.25 + trafo 80 USD/kVA), full precision (sst_cost + npv/red_c)
# --- Delta CAPEX of an active front end (AFE) vs the static baseline chain B  [EUR/kW IT, added to the gap directly, NO red_b (CE 2026-12-13)]
# Base = 0: Static baseline B rectifier is "800 V HVDC, SiC" RMB 2.5/W = 334.85 EUR/kW (workbook sheet Parametri F15, Sina Finance 2025-09-01)
# and G16 states PF ~ 0.99 "typical for a SiC rectifier with power-factor correction" -> already an AFE. Confidence Medium.
E4E_DELTA_CAPEX_AFE_EUR_PER_KW = {"low": 0.0, "base": 0.0, "high": 0.0}
# Sensitivity only ("if B's 335 EUR/kW were a passive-rectifier price"); NO SOURCE, engineering estimate, Low-Estimate.
E4E_DELTA_CAPEX_AFE_SWEEP_EUR_PER_KW = (0.0, 25.0, 50.0, 75.0, 100.0)
E4E_DELTA_CAPEX_AFE_POINT_EST_EUR_PER_KW = {"low": 0.0, "base": 40.0, "high": 100.0}   # NO SOURCE, Low-Estimate, sensitivity only
# --- footprint increment above the credited 1.0 m2/MW (NO SOURCE; static baseline tornado range 1-4 m2/MW) Low-Estimate
E4E_FOOTPRINT_INCREMENT_M2_PER_MW = {"low": 0.0, "base": 0.5, "high": 3.0}
E4E_ELECTRICAL_ROOM_EUR_PER_M2 = P1_BUILDING_EUR_PER_M2    # same as the static baseline, no premium (RSMeans 505 USD/ft2), Medium
# --- urban white-space upside (separate line, NOT in Base): premium of one released m2 over its construction cost
# NO SOURCE; explicit engineering estimate, Low-Estimate, upside only: 0 / 5000 / 15000 EUR per m2 (about 1x to 3x the 4856 EUR/m2 room cost)
E4E_URBAN_WHITESPACE_PREMIUM_EUR_PER_M2 = {"low": 0.0, "base": 5000.0, "high": 15000.0}
# --- LV AC busduct / cable + installation between the 50 Hz transformer and the rectifier (chain B only) [EUR/kW IT]
# NO SOURCE (about 24 kA at 480 V, 4-5 kA runs of 20-40 m, 500-1500 EUR/m), Low-Estimate. Applied x red_b (B installs red_b kW per kW IT).
E4E_LV_COPPER_EUR_PER_KW_IT = {"low": 2.0, "base": 6.0, "high": 15.0}
# --- losses [fraction of load]
E4E_TRAFO_OUTDOOR_LOSS_FRAC = {"low": 0.004, "base": 0.005, "high": 0.007}       # 50 Hz oil trafo, free to ambient; NO SOURCE, Low-Estimate
E4E_B_RECTIFIER_INDOOR_LOSS_FRAC = {"low": 0.009, "base": 0.0115, "high": 0.015}  # derived from the static baseline (B total ~1.65 %), Low-Estimate
# --- cooling
E4E_COOLING_COP = {"low": 3.0, "base": 4.7, "high": 6.0}                          # Trane DC-WPR002A-EN; Base 4.7 Medium
E4E_COOLING_CAPEX_EUR_PER_KW_TH = {"low": 300.0, "base": 500.0, "high": 800.0}    # NO SOURCE, Low-Estimate


# ============================================================================ Exp #4F  Closure audit (sim-engineer, appended 2026-12-13)
# Physics inputs only. C2b = C2 + BESS-assisted SC SoC recovery used ONLY as a guard outside the band [LOW, HIGH]
# (engineering choice of the closure audit, NO SOURCE; thresholds fixed by the Chief Engineer, gain / limit are sim-engineer values).
EXP4F_N_WORKERS = 3                     # parallel worker processes (compute resource only; CPU limit of the closure audit)
C2B_GUARD_SOC_LOW_FRAC = 0.35           # SC SoC below which the BESS additionally discharges into the bus (SC charges)
C2B_GUARD_SOC_HIGH_FRAC = 0.85          # SC SoC above which the BESS additionally charges from the bus (SC discharges)
C2B_GUARD_GAIN_MW_PER_PU = 7.0          # guard power per unit SoC excursion beyond the threshold [MW per 1.0 SoC]
C2B_GUARD_LIMIT_MW = 0.35               # guard power cap (= C2_SST_SOC_LIMIT_MW; the BESS 2C clip still applies on top)
C2B_GUARD_BESS_SOC_BAND_FRAC = 0.05     # guard is tapered to zero over this BESS-SoC band at the BESS window edges
EXP4F_C2B_CSV = "exp4f_c2b_regime2.csv"
EXP4F_RESILIENCE_CSV = "exp4f_resilience_extended.csv"
EXP4F_CONTROLLER_C2B = "C2B"
# 4F-A4: BESS N-1 (4 equal LFP racks, one lost: BESS power AND energy x 0.75; the 2C clip acts on the remaining racks)
BESS_N_RACKS = 4
BESS_RACKS_LOST_N1 = 1
BESS_N1_FACTOR_FRAC = (BESS_N_RACKS - BESS_RACKS_LOST_N1) / BESS_N_RACKS
# extra fixed design of the 4F-A4 audit (audited Exp #3 Regime-2 row), same tuple layout as RESILIENCE_DESIGNS
EXP4F_EXTRA_DESIGNS = (("R3_C1_tau180_0p1mws", "C1", 180.0, SST_RAMP_REGIME2_MW_PER_S, TAU_SWEEP_REGIME2_CSV),)


# ============================================================================ Exp #4F econ  (econ-modeler, appended 2026-12-13)
# Inputs of run_experiment4f_audit.py only (Dual-Use audit sensitivity 4F-A1, DOE supercapacitor cost check 4F-DOE).
# No existing value above is changed. Source rows: docs/assumptions_register.md section 12.4 (FCR LER), 12.5 (demand charge),
# 12.8 DOE table (row "Findings from Storage Innovations 2030: Supercapacitors", p4 Table 2), 12.11 items 1, 2, 5a (CE decisions).
# --- 4F-A1: FCR limited-energy-reservoir per direction per MW offered [h = MWh/MW]; labels -> value
#   alert_floor_0p25 : SO GL Art. 156(9) alert-state term = the Exp #4D value (register 12.4, Medium)
#   pq_primary_0p415 : German PQ-Bedingungen FCR/aFRR/mFRR v1.05 (05.07.2024), symmetric 0.83 MWh per MW = 0.415 h per direction
#                      (register 12.4 and 12.11-2, CE primary reference, Medium: TSO text read, legal text quoted not read)
#   tmin30_0p50      : ENTSO-E CE TSOs Tmin = 30 min proposal (open, ACER decision about 2027; register 12.4, Medium)
E4F_FCR_LER_H_CASES = {"alert_floor_0p25": 0.25, "pq_primary_0p415": 0.415, "tmin30_0p50": 0.50}
E4F_FCR_LER_PRIMARY_LABEL = "pq_primary_0p415"
# --- 4F-A1: demand charge [EUR/kW-yr]
E4F_DEMAND_CHARGE_VERIFIED_EUR_PER_KW_YR = 101.62     # Netz Leipzig Preisblatt NNE Strom 2026, MV >= 2 500 h/a, net (register 12.5 and 12.11-1), High
E4F_DEMAND_CHARGE_OTHER_MARKET_EUR_PER_KW_YR = DEMAND_CHARGE_EUR_PER_KW_YR["base"]   # 166.4, NOT traceable to the Leipzig sheet; sensitivity only (12.11-1)
E4F_DEMAND_CHARGE_CASES = {"base_verified": E4F_DEMAND_CHARGE_VERIFIED_EUR_PER_KW_YR,
                           "high_other_market": E4F_DEMAND_CHARGE_OTHER_MARKET_EUR_PER_KW_YR}
# Peak duration = energy the reservoir must hold per MW shaved [h]. NO SOURCE (engineering sweep, Low-Estimate); replaces the 4D case values.
E4F_PEAK_DURATION_H_SWEEP = (1.0, 2.0, 4.0)
# Realisation = expected fraction of the annual demand-charge saving actually captured. Under section 17(2) StromNEV (register 12.5) one missed
# 15-min interval removes the whole annual saving; 0.5 = a coin-flip on the single annual peak (NO SOURCE for the 0.5, mechanism High).
E4F_PS_REALISATION_FRAC_SWEEP = (1.0, 0.5)
E4F_DUAL_USE_SCENARIOS = ("pessimistic", "base", "optimistic")     # 4D case mapping kept (FCR price, FCR throughput, events/yr, depth cap)
E4F_BASE_SCENARIO = "base"
E4F_DUAL_USE_CSV = "exp4f_dual_use_audit.csv"
E4F_LFL_GAP_CSV = "exp4e_systemic_bridge.csv"          # like-for-like gap (Exp #4E, Base = -219.8 EUR/kW IT) read as a REFERENCE column only
E4F_LFL_GAP_ITEM = "FINAL_like_for_like_gap"
# --- 4F-DOE: SC module price at the DOE TSA 2023 block cost
E4F_SC_DOE_BLOCK_USD_PER_KWH = 19200.0                 # DOE/OE-0039 (July 2023) p4 Table 2, "lower estimate" DC storage block cost (register 12.8), Low-Estimate
E4F_SC_MODULE_DOE_EUR_PER_KWH = E4F_SC_DOE_BLOCK_USD_PER_KWH / USD_PER_EUR   # = 17 153.6 EUR/kWh (the CE brief rounds it to 17 150)
E4F_SC_CAL_LIFE_HIGH_CAPPED_YEARS = 16.0               # CE decision 12.11-5a (DOE TSA 2023 p4 "storage block calendar life 16"), replaces 20 y in the High-life case
E4F_DOE_CSV = "exp4f_doe_sc_check.csv"
E4F_DOE_FROZEN_DESIGNS = (("C2", 90.0), ("C1", 180.0))  # audited R1 (0.5 MW/s) decision-rule designs, Base duty
E4F_DOE_CAL_RESIDUAL_VARIANTS = (                      # (variant id, SC calendar life [y], residual credit flag)
    ("base15_res0", SC_CALENDAR_LIFE_YEARS_CASES["base"], 0),
    ("high20_res0", SC_CALENDAR_LIFE_YEARS_CASES["high"], 0),
    ("high16_res0", E4F_SC_CAL_LIFE_HIGH_CAPPED_YEARS, 0),
    ("high20_res1", SC_CALENDAR_LIFE_YEARS_CASES["high"], 1),
    ("high16_res1", E4F_SC_CAL_LIFE_HIGH_CAPPED_YEARS, 1),
)
E4F_TOL_REL = 1.0e-9                                   # self-check tolerance (hand recompute, reproduction of audited values)
E4F_C2B_TCO_CSV = "exp4f_c2b_tco.csv"                # 4F C2b 15-y TCO on the Regime-2 (0.1 MW/s) grid (econ-modeler)
