"""Experiment #4F closure audit -- simulation part (physics only, no economics).

4F-A3  C2b (C2 + guarded BESS-assisted SC SoC recovery, smart_controller_c2b.py) at Regime 2 (0.1 MW/s): periodic
       steady-state sizing on the SAME tau grid and with the identical sizing / margin / periodic rules as the audited
       Exp #3 Regime-2 sweep (`run_experiment3_sim.periodic_point`, reused by import).
       -> results/exp4f_c2b_regime2.csv
4F-A4  Extended N-1 on FIXED Exp #3 ratings (no re-sizing), scenarios base_profile / b2b_drops / b2b_mixed (Exp #4C machinery):
       BESS N-1 (1 of BESS_N_RACKS racks lost: BESS power AND energy x BESS_N1_FACTOR_FRAC, SC intact; the 2C clip acts on the
       reduced rating = the remaining racks) and SC N-1 (SC energy and power x SC_N1_FACTOR_FRAC), for R1 / R2 (C2) and C1 @ 180 s.
       -> results/exp4f_resilience_extended.csv

Run:  python3 src/run_experiment4f_sim.py --a3 | --a4  [--cache DIR]      (resumable JSON-lines cache; <= EXP4F_N_WORKERS processes)
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import results_io  # noqa: E402
import smart_controller as smc  # noqa: E402
import smart_controller_c2b as c2b  # noqa: E402
import run_experiment3_sim as ex3  # noqa: E402
import run_experiment4_sim as ex4  # noqa: E402
from ai_load_profile import duration_s  # noqa: E402

c2b.install()          # smart_controller.simulate now also knows controller "C2B" (C1 / C2 -> frozen original)
NOT_APPLICABLE = ex3.NOT_APPLICABLE
CTRL = C.EXP4F_CONTROLLER_C2B


# ============================================================================ 4F-A3
def _ss_name(k: str) -> str:
    """guard_time_s -> guard_time_ss_s (steady-state = last period of the converged run); counts: guard_active_count -> ..._count_ss."""
    base, unit = k.rsplit("_", 1)
    return f"{k}_ss" if unit == "count" else f"{base}_ss_{unit}"


def _guard_ss(pt: dict) -> dict:
    """Guard activity of the converged periodic run (last period), by re-simulating the final ratings for the same number of periods."""
    rm = pt.get("repeat")
    if pt["result"] is None or not rm:
        return {}
    t_s, p_mw = ex3._profile()
    n = int(rm["n_repeat_periods"])
    res = pt["result"]
    cfg = replace(res["run"]["cfg"], bess_e_mwh=res["bess_mwh"], sc_e_kwh=res["sc_kwh"], sc_p_max_mw=res["sc_p_rating_mw"])
    tt_s, pp_mw = ex3.tile_profile(t_s, p_mw, n)
    run = smc.simulate(tt_s, pp_mw, cfg)
    n_per = len(run["v_dc_v"]) // n
    gm = c2b.guard_metrics(run["p_guard_w"][-n_per:], run["dt_s"])
    return {_ss_name(k): v for k, v in gm.items()} | {"guard_active_count_all_periods": c2b.guard_metrics(run["p_guard_w"], run["dt_s"])["guard_active_count"]}


def _c2_reference(tau_s: float) -> dict:
    row = next(r for r in ex3.read_csv_rows(C.TAU_SWEEP_REGIME2_CSV) if r["controller"] == "C2" and float(r["tau_s"]) == tau_s)
    return {"c2_ref_status": row["status"], "c2_ref_bess_e_rated_mwh": row["bess_e_rated_mwh"],
            "c2_ref_sc_e_rated_kwh": row["sc_e_rated_kwh"], "c2_ref_sc_p_rated_mw": row["sc_p_rated_mw"],
            "c2_ref_e_loss_hess_kwh": row.get("e_loss_hess_kwh", NOT_APPLICABLE)}


def _c2b_point(args: tuple) -> dict:
    """Worker: one periodic-sized C2b design at Regime 2 -> CSV row."""
    (tau_s,) = args
    t_s, p_mw = ex3._profile()
    pt = ex3.periodic_point(t_s, p_mw, CTRL, tau_s, C.SST_RAMP_REGIME2_MW_PER_S)
    row = ex3.periodic_row(CTRL, tau_s, pt, duration_s(t_s))
    if pt["result"] is not None:
        row.update({k: v for k, v in pt["result"]["run"]["metrics"].items() if k.startswith("guard_")})
        row.update(_guard_ss(pt))
        row["sc_soc_min_pct_ss_worst"] = row.get("repeat_sc_soc_min_worst_pct", NOT_APPLICABLE)
    row.update(guard_soc_low_frac=C.C2B_GUARD_SOC_LOW_FRAC, guard_soc_high_frac=C.C2B_GUARD_SOC_HIGH_FRAC,
               guard_gain_mw_per_pu=C.C2B_GUARD_GAIN_MW_PER_PU, guard_limit_mw=C.C2B_GUARD_LIMIT_MW,
               guard_bess_soc_band_frac=C.C2B_GUARD_BESS_SOC_BAND_FRAC)
    row.update(_c2_reference(tau_s))
    return row


def run_a3(cache_dir):
    rows = pmap(_c2b_point, [(tau,) for tau in C.TAU_SWEEP_FINE_S], cache_dir)
    head = list(next(csv_head for csv_head in [list(ex3.read_csv_rows(C.TAU_SWEEP_REGIME2_CSV)[0].keys())]))
    keys = head + [k for k in dict.fromkeys(k for r in rows for k in r) if k not in head]
    rows = [{k: r.get(k, NOT_APPLICABLE) for k in keys} for r in rows]
    print(f"CSV: {results_io.write_csv(C.EXP4F_C2B_CSV, rows)}")
    return rows


# ============================================================================ 4F-A4
STATES = (("intact", 1.0, 1.0), ("bess_n1_one_rack_lost", C.BESS_N1_FACTOR_FRAC, 1.0),
          ("sc_n1_one_string_lost", 1.0, C.SC_N1_FACTOR_FRAC))     # (state, BESS factor, SC factor)


def _fixed_cfg_4f(design: tuple, bess_factor_frac: float, sc_factor_frac: float) -> smc.HessConfig:
    """Audited Exp #3 ratings x factors. The BESS 2C clip is bess_max_c_rate x the REDUCED bess_e_mwh (= remaining racks)."""
    cfg = ex4._fixed_cfg(design, sc_factor_frac)
    return replace(cfg, bess_e_mwh=cfg.bess_e_mwh * bess_factor_frac)


def _resilience_design_4f(args: tuple) -> list:
    (design,) = args
    rows = []
    for state, bf, sf in STATES:
        cfg = _fixed_cfg_4f(design, bf, sf)
        for sc in ex4.SCENARIOS:
            run, msg = ex4._simulate_case(cfg, sc)
            row = ex4._case_row(f"{design[0]}|{state}|{sc}", design, state, sf, 0.0, sc, cfg, run, msg)
            row.update(bess_rack_factor_frac=bf, bess_n_racks=C.BESS_N_RACKS,
                       bess_racks_lost=C.BESS_RACKS_LOST_N1 if bf < 1.0 else 0, bess_p_rated_mw=cfg.bess_max_c_rate * cfg.bess_e_mwh)
            if run is not None:
                row["bess_p_peak_over_rated_frac"] = row["p_bess_peak_mw"] / row["bess_p_rated_mw"]
            rows.append(row)
            del run
    return rows


def run_a4(cache_dir):
    designs = tuple(C.RESILIENCE_DESIGNS) + tuple(C.EXP4F_EXTRA_DESIGNS)
    res = pmap(_resilience_design_4f, [(d,) for d in designs], cache_dir)
    rows = ex4._unify([r for x in res for r in x],
                      ["case_id", "design_id", "controller", "tau_s", "sst_ramp_mw_per_s", "hardware_state", "scenario", "status", "survives"])
    print(f"CSV: {results_io.write_csv(C.EXP4F_RESILIENCE_CSV, rows)}")
    return rows


# ============================================================================ resumable parallel map
def _key(fn, args) -> str:
    return fn.__name__ + "|" + "|".join(str(a) for a in args)


def pmap(fn, arg_list: list, cache_dir: str | None) -> list:
    """Parallel map (<= EXP4F_N_WORKERS processes) with a resumable JSON-lines cache; each result is cached when it completes."""
    done, path = {}, (os.path.join(cache_dir, "cache.jsonl") if cache_dir else None)
    if path and os.path.exists(path):
        with open(path) as f:
            for line in f:
                rec = json.loads(line)
                done[rec["k"]] = rec["v"]
    todo = [a for a in arg_list if _key(fn, a) not in done]
    print(f"{fn.__name__}: {len(arg_list)} tasks, {len(arg_list) - len(todo)} cached, {len(todo)} to run", flush=True)
    with ProcessPoolExecutor(max_workers=C.EXP4F_N_WORKERS) as ex:
        futs = {ex.submit(fn, a): a for a in todo}
        for fu in as_completed(futs):
            a = futs[fu]
            done[_key(fn, a)] = fu.result()
            if path:
                with open(path, "a") as f:
                    f.write(json.dumps({"k": _key(fn, a), "v": done[_key(fn, a)]}) + "\n")
            print(f"  done {_key(fn, a)}", flush=True)
    return [done[_key(fn, a)] for a in arg_list]


def main(argv):
    cache = argv[argv.index("--cache") + 1] if "--cache" in argv else None
    if cache:
        os.makedirs(cache, exist_ok=True)
    if "--a3" in argv:
        run_a3(cache)
    if "--a4" in argv:
        run_a4(cache)


if __name__ == "__main__":
    main(sys.argv[1:])
