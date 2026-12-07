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
LFP_EFC_LIMIT = 6000.0          # equivalent full cycles over the calendar life
LFP_CALENDAR_LIFE_YEARS = 15.0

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
PCT = 100.0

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

# ---------------------------------------------------------------- Exp #3 TCO rule (MUST be used)
# Exp #3 (TCO) MUST use  lfp_life_years = min(LFP_CALENDAR_LIFE_YEARS, LFP_EFC_LIMIT / EFC_yr)
# with EFC_yr = throughput_yr / (2 * E_nom)  (see the helpers below).  Never assume 15 yr blindly.


def discount_factor(t_years: float, wacc: float = WACC) -> float:
    """(1 + WACC)^(-t); t = 0 is the COD year (undiscounted)."""
    return (1.0 + wacc) ** (-t_years)


def efc_per_year(e_throughput_year_mwh: float, e_nom_mwh: float) -> float:
    """EFC_year = E_throughput_year / (2 · E_nom); throughput = charge + discharge."""
    return e_throughput_year_mwh / (2.0 * e_nom_mwh)


def lfp_life_years(efc_year: float) -> float:
    """Battery life = min(calendar life, cycle life) [years]."""
    if efc_year <= 0:
        return LFP_CALENDAR_LIFE_YEARS
    return min(LFP_CALENDAR_LIFE_YEARS, LFP_EFC_LIMIT / efc_year)


def annualise_throughput_mwh(e_run_mwh: float, duration_s: float, duty: float = 1.0) -> float:
    """Extrapolate the throughput of one profile run to a year: the profile is repeated
    back-to-back (duty = 1.0) or scaled by a load factor (duty = LOAD_FACTOR)."""
    return e_run_mwh / duration_s * HOURS_PER_YEAR * S_PER_H * duty
