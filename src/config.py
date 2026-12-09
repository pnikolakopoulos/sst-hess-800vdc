"""Project 2 central configuration: the locked contract, kept in one place.

Every techno-economic script (and every new simulation from Experiment #3 on)
imports its boundary conditions from here, so they can change from a single point.
Experiments #1-#2 (hess_sim.py, smart_controller.py, ai_load_profile.py) take every
dataclass default from this file (single source of truth; verify_physics.py asserts it).

Shared economic assumptions are aligned with Project 1
(~/Desktop/sst-datacenter-800vdc, src/sst_model.py `Params`, v2.0, 2026):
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
PRICE_BASE_YEAR = 2026          # real euros of this year (as Project 1)

# ---------------------------------------------------------------- economics (= Project 1)
WACC = 0.05                     # real discount rate (Project 1 Params.rate)
WACC_RANGE = (0.03, 0.08)       # sensitivity range (Project 1 tornado)
ELECTRICITY_EUR_PER_KWH = 0.135         # Project 1 Params.elec_price = 135 €/MWh
ELECTRICITY_RANGE_EUR_PER_KWH = (0.105, 0.200)  # Project 1 tornado
LOAD_FACTOR = 0.75              # Project 1 Params.load_factor
HOURS_PER_YEAR = 8760.0
USD_PER_EUR = 1.1193            # ECB, 23 Oct 2026 (Project 1)
SST_GAP_EUR_PER_KW_IT = -231.0  # Project 1 base-case NPV (C − B), 15 yr, 5 % real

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
# ETA_SST is DERIVED from Project 1, not a measured value. Project 1
# (~/Desktop/sst-datacenter-800vdc/src/sst_model.py + model/SST_break_even_model.xlsx) holds NO absolute SST
# efficiency; it holds only the gap  d_eta_pp = 0.5 pp (SST chain C minus transformer+rectifier chain B,
# range 0-1.5 pp; sst_model.Params.d_eta_pp) and the statement that chain B's total losses are 1.4-1.9 %
# (workbook sheet "Αποτέλεσμα" (Result), cell D11). Hence  ETA_SST = (1 - B_losses) + d_eta:
#   Base : (1 - 0.0165) + 0.005 = 0.9885   (mid-point of the 1.4-1.9 % B losses, gap 0.5 pp)
#   Low  : (1 - 0.019 ) + 0.000 = 0.981    (B losses 1.9 %, gap 0)
#   High : (1 - 0.014 ) + 0.005 = 0.991    (B losses 1.4 %, gap 0.5 pp)
P1_CHAIN_B_LOSS_FRAC_RANGE = (0.014, 0.019)       # workbook "Αποτέλεσμα" D11
P1_D_ETA_PP_BASE = 0.5                            # sst_model.Params.d_eta_pp
P1_D_ETA_PP_CASES = {"low": 0.0, "base": 0.5, "high": 0.5}   # gap used per case (see derivation above)
_P1_B_LOSS_FRAC_CASES = {"low": P1_CHAIN_B_LOSS_FRAC_RANGE[1],
                         "base": 0.5 * (P1_CHAIN_B_LOSS_FRAC_RANGE[0] + P1_CHAIN_B_LOSS_FRAC_RANGE[1]),
                         "high": P1_CHAIN_B_LOSS_FRAC_RANGE[0]}
ETA_SST_FRAC = {k: round(1.0 - _P1_B_LOSS_FRAC_CASES[k] + P1_D_ETA_PP_CASES[k] / PCT_PER_FRAC, 6) for k in CASES}
SST_GAP_EXACT_EUR_PER_KW_IT = -230.825   # exact Project 1 value, sst_model.npv() (C - B, 15 y, 5 % real)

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
# The 300 s profile is a synchronous-training stress profile, so sync training carries LOAD_FACTOR (0.75) as in Project 1.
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
