"""CSV helpers: one row per run / sweep point, every header names its unit."""
from __future__ import annotations

import csv
import os

import config as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "results")


def write_csv(name: str, rows: list[dict]) -> str:
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, name)
    cols = list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: _fmt(r.get(k, "")) for k in cols})
    return path


def _fmt(v):
    if isinstance(v, float):
        return f"{v:.10g}"
    return v


def efc_info(bess_throughput_run_mwh: float, e_nom_mwh: float, duration_s: float) -> dict:
    """Informational EFC_yr and LFP life [yr] (Exp #3 MUST use lfp_life_years = min(15, 6000/EFC_yr)).

    The throughput of the profile run is extrapolated to a year at 100 % duty (profile repeated
    back-to-back) and at the load factor LOAD_FACTOR."""
    out = {}
    for tag, duty_frac in (("100pct_duty", 1.0), ("lf075", C.LOAD_FACTOR)):
        thr_year_mwh = C.annualise_throughput_mwh(bess_throughput_run_mwh, duration_s, duty_frac)
        efc_cycles = C.efc_per_year(thr_year_mwh, e_nom_mwh)
        out[f"efc_year_{tag}"] = efc_cycles
        out[f"lfp_life_years_{tag}"] = C.lfp_life_years(efc_cycles)
    return out
