#!/usr/bin/env python3
"""
Static Reference Baseline: SST vs 50 Hz transformer + SiC rectifier feeding an
800 V DC bus (static 15-year NPV per kW IT). Read-only, vendored unchanged in
its numerical core so that Exp #4E and its checks run inside this repository.

Conventions: all money in EUR per kW of IT load (unless "installed"),
real 2026 euros. Option B = 50 Hz transformer + SiC rectifier,
option C = solid-state transformer (SST). NPV is for C minus B.
Inputs and sources: docs/assumptions_register.md (sections 1, 11, 12).
"""
from __future__ import annotations

from dataclasses import dataclass, replace  # noqa: F401  (replace re-exported for callers)


# --------------------------------------------------------------------------
# Inputs (sources: docs/assumptions_register.md)
# --------------------------------------------------------------------------
RMB_PER_EUR = 7.466        # ECB, 23 Oct 2026
USD_PER_EUR = 1.1193       # ECB, 23 Oct 2026


@dataclass(frozen=True)
class Params:
    d_eta_pp: float = 0.5                 # efficiency gap C - B, percentage points
    elec_price: float = 135.0             # EUR/MWh
    horizon: int = 15                     # years
    load_factor: float = 0.75
    rate: float = 0.05                    # real discount rate
    hours: float = 8760.0
    life_sst: int = 15                    # SST and rectifier life (replaced together)
    life_trafo: int = 30                  # 50 Hz transformer life
    red_b: float = 4 / 3                  # "4-to-make-3"
    red_c: float = 1.25                   # 4+1
    sst_cost: float = 4500 / RMB_PER_EUR  # EUR/kW installed (Huxiu midpoint)
    rect_cost: float = 2500 / RMB_PER_EUR # EUR/kW installed (800 V, RMB 2.5/W)
    trafo_mult: float = 1.77              # price escalation on 2020 price (Wood Mackenzie)
    trafo_2020_usd_per_kva: float = 15.0  # ETH 2022: <$15k per 1 MVA
    space_m2_per_mw: float = 1.0          # Delta 2026
    building_cost: float = 505 * 10.7639 / USD_PER_EUR  # EUR/m2 (RSMeans $505/ft2)
    sst_repl: float | None = None         # SST price at year-15 replacement (None = sst_cost)
    project_kw_it: float = 20_000.0

    # ---- derived quantities ------------------------------------------------
    @property
    def trafo_cost(self) -> float:        # EUR/kVA
        return self.trafo_2020_usd_per_kva / USD_PER_EUR * self.trafo_mult

    @property
    def space_value(self) -> float:       # EUR/kW IT
        return self.space_m2_per_mw * self.red_c * self.building_cost / 1000

    @property
    def extra_cost(self) -> float:        # capex premium of C, EUR/kW IT
        return (self.sst_cost * self.red_c
                - (self.rect_cost + self.trafo_cost) * self.red_b
                - self.space_value)



# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
def annuity(rate: float, n: int) -> float:
    return sum((1 + rate) ** -t for t in range(1, n + 1))


def value_per_pp(p: Params) -> float:
    """PV of one percentage point of efficiency over the horizon (EUR/kW IT)."""
    return 0.01 * p.hours * p.load_factor * p.elec_price / 1000 * annuity(p.rate, p.horizon)


def break_even_premium(p: Params) -> float:
    """PV of everything except the year-0 capex premium: savings,
    year-15 replacements and residual values (study formula B.6)."""
    r, n, L = p.rate, p.horizon, p.life_sst
    sst_repl = p.sst_cost if p.sst_repl is None else p.sst_repl
    pv = p.d_eta_pp * value_per_pp(p)
    if n > L:  # C replaces the SST, B replaces the rectifier
        pv -= (sst_repl * p.red_c - p.rect_cost * p.red_b) / (1 + r) ** L
    sst_last = sst_repl if n > L else p.sst_cost
    resid_c_minus_b = ((sst_last * p.red_c - p.rect_cost * p.red_b)
                       * ((L - n % L) % L) / L
                       - p.trafo_cost * p.red_b * (p.life_trafo - n) / p.life_trafo)
    pv += resid_c_minus_b / (1 + r) ** n
    return pv


def npv(p: Params) -> float:
    return break_even_premium(p) - p.extra_cost

def npv_cashflow(p: Params) -> float:
    """Same NPV built year by year (cash-flow form, cross-check of npv)."""
    L, n = p.life_sst, p.horizon
    sst_repl = p.sst_cost if p.sst_repl is None else p.sst_repl
    saving = p.d_eta_pp / 100 * p.hours * p.load_factor * p.elec_price / 1000
    total = 0.0
    for t in range(0, 26):
        cf = -p.extra_cost if t == 0 else 0.0
        if 1 <= t <= n:
            cf += saving
        if t == L and n > t:
            cf -= sst_repl * p.red_c - p.rect_cost * p.red_b
        if t == n:
            sst_last = sst_repl if n > L else p.sst_cost
            cf += ((sst_last * p.red_c - p.rect_cost * p.red_b) * ((L - t % L) % L) / L
                   - p.trafo_cost * p.red_b * (p.life_trafo - t) / p.life_trafo)
        total += cf / (1 + p.rate) ** t
    return total


def break_even_sst_price(p: Params) -> float:
    """SST price giving NPV = 0 (valid for a 15-year horizon)."""
    return (break_even_premium(p) + (p.rect_cost + p.trafo_cost) * p.red_b
            + p.space_value) / p.red_c
