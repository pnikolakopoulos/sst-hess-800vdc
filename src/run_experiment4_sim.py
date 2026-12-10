"""Experiment #4 simulations (physics only, no economics).

4A  grid ramp-rate sweep (C.RAMP_SWEEP_MW_PER_S), C1 and C2, periodic (limit-cycle) sizing, +10 % margin
    -> results/exp4_ramp_rate_sweep.csv
4B  workload profiles (sync baseline / async 4x5 MW / inference) at the base ramp, C1 and C2, periodic sizing
    -> results/exp4_workloads.csv
4C  N-1 and back-to-back checkpoint saturation on FIXED ratings (Exp #3 Base C2 @ R1 and R2), N+1 spare string
    -> results/exp4_resilience_n1.csv, results/exp4_resilience_timeseries.csv

Everything reuses the audited Exp #3 machinery by import (periodic_point, convergence, tile_profile, smart_controller).
Run:  python3 src/run_experiment4_sim.py --4a | --4b | --4c   [--cache DIR]  (cache = resumable per-point JSON lines)
Parallel workers only change the wall time, not the numbers (each point is an independent deterministic simulation).
"""
from __future__ import annotations

import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import results_io  # noqa: E402
import smart_controller as smc  # noqa: E402
import ai_load_profile_exp4 as p4  # noqa: E402
import run_experiment3_sim as ex3  # noqa: E402
from ai_load_profile import duration_s  # noqa: E402
from hess_sim import feasibility  # noqa: E402

NOT_APPLICABLE = ex3.NOT_APPLICABLE


# ============================================================================ common helpers
def _peak_dp_mw(run: dict) -> float:
    """Peak storage-covered deficit  max |P_load - P_SST|  [MW] of a run."""
    return float(np.abs(run["p_load_dem_w"] - run["p_sst_w"]).max() / C.W_PER_MW)


def _extra_cols(row: dict, run: dict | None, stats: dict | None) -> dict:
    out = dict(row)
    if run is not None:
        out["peak_dp_mw"] = _peak_dp_mw(run)
    if row.get("bess_e_rated_mwh") not in (None, NOT_APPLICABLE):
        out["bess_e_per_mw_it_mwh_per_mw"] = row["bess_e_rated_mwh"] / C.P_IT_MW
        out["sc_e_per_mw_it_kwh_per_mw"] = row["sc_e_rated_kwh"] / C.P_IT_MW
        out["sc_p_per_mw_it_mw_per_mw"] = row["sc_p_rated_mw"] / C.P_IT_MW
    if stats:
        out.update(stats)
    return out


def _cfg_from_row(row: dict) -> smc.HessConfig:
    return replace(smc.HessConfig(), controller=row["controller"], lpf_tau_s=float(row["tau_s"]),
                   sst_ramp_mw_per_s=float(row["sst_ramp_mw_per_s"]), bess_e_mwh=float(row["bess_e_rated_mwh"]),
                   sc_e_kwh=float(row["sc_e_rated_kwh"]), sc_p_max_mw=float(row["sc_p_rated_mw"]))


def _profile(name: str):
    return p4.PROFILES[name]()


def _design_point(args: tuple) -> dict:
    """Worker: one sized design (periodic sizing) -> CSV row. args = (profile, ctrl, tau_s, ramp_mw_per_s, source)."""
    profile, ctrl, tau_s, ramp, source = args
    t_s, p_mw = _profile(profile)
    pt = ex3.periodic_point(t_s, p_mw, ctrl, tau_s, ramp)
    row = ex3.periodic_row(ctrl, tau_s, pt, duration_s(t_s))
    run = pt["result"]["run"] if pt["result"] is not None else None
    row = _extra_cols(row, run, p4.load_stats(t_s, p_mw))
    row.update(profile=profile, ramp_mw_per_s=ramp, source=source)
    return row


def _reuse_point(args: tuple) -> dict:
    """Worker: audited Exp #3 row re-used as is; one single-period run at the CSV ratings gives peak dP and verifies that the
    CSV ratings reproduce the CSV V_dc_min / SC power peak (identical parameters)."""
    profile, ctrl, tau_s, ramp, csv_name = args
    row = next(r for r in ex3.read_csv_rows(csv_name) if r["controller"] == ctrl and float(r["tau_s"]) == tau_s)
    t_s, p_mw = _profile(profile)
    for key, val in (("sst_ramp_mw_per_s", ramp), ("c_dc_f", C.C_DC_F), ("dt_s", C.DT_S), ("seed", C.SEED), ("p_it_mw", C.P_IT_MW)):
        assert abs(row[key] / val - 1.0) < C.EXP4_REUSE_RTOL, f"{csv_name} {ctrl} {tau_s}: {key} {row[key]} != {val}"
    if row["status"] == "FEASIBLE":
        run = smc.simulate(t_s, p_mw, _cfg_from_row(row))
        for k_row, k_met in (("v_dc_min_v", "v_dc_min_v"), ("p_sc_peak_mw", "p_sc_peak_mw"), ("e_loss_hess_kwh", "e_loss_hess_kwh")):
            assert abs(run["metrics"][k_met] / row[k_row] - 1.0) < C.EXP4_REUSE_RTOL, f"{csv_name} {ctrl} {tau_s}: {k_row} mismatch"
    else:
        run = None
    out = _extra_cols(row, run, p4.load_stats(t_s, p_mw))
    out.update(profile=profile, ramp_mw_per_s=ramp, source=csv_name)
    return out


def _verify_reuse_point(args: tuple) -> dict:
    """Worker: full periodic re-sizing of one audited point; ratings must match the CSV to EXP4_REUSE_RTOL."""
    profile, ctrl, tau_s, ramp, csv_name = args
    new = _design_point((profile, ctrl, tau_s, ramp, "rerun"))
    old = next(r for r in ex3.read_csv_rows(csv_name) if r["controller"] == ctrl and float(r["tau_s"]) == tau_s)
    err = {k: abs(new[k] / old[k] - 1.0) for k in ("bess_e_rated_mwh", "sc_e_rated_kwh", "sc_p_rated_mw")}
    return {"csv": csv_name, "ctrl": ctrl, "tau_s": tau_s, "ramp": ramp, "max_rel_err": max(err.values()),
            "ok": max(err.values()) < C.EXP4_REUSE_RTOL}


# ---------------------------------------------------------------- resumable parallel map
def _key(fn, args) -> str:
    return fn.__name__ + "|" + "|".join(str(a) for a in args)


def pmap(fn, arg_list: list, cache_dir: str | None) -> list:
    """Parallel map with a resumable JSON-lines cache (cache_dir given on the command line, outside the repo)."""
    done = {}
    path = os.path.join(cache_dir, "cache.jsonl") if cache_dir else None
    if path and os.path.exists(path):
        with open(path) as f:
            for line in f:
                rec = json.loads(line)
                done[rec["k"]] = rec["v"]
    todo = [a for a in arg_list if _key(fn, a) not in done]
    print(f"{fn.__name__}: {len(arg_list)} tasks, {len(arg_list) - len(todo)} cached, {len(todo)} to run", flush=True)
    with ProcessPoolExecutor(max_workers=C.EXP4_N_WORKERS) as ex:
        futs = [(a, ex.submit(fn, a)) for a in todo]
        for a, fu in futs:
            done[_key(fn, a)] = fu.result()
            if path:
                with open(path, "a") as f:
                    f.write(json.dumps({"k": _key(fn, a), "v": done[_key(fn, a)]}) + "\n")
            print(f"  done {_key(fn, a)}", flush=True)
    return [done[_key(fn, a)] for a in arg_list]


def _unify(rows: list[dict], first_cols: list[str] | None = None) -> list[dict]:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    if first_cols:
        keys = first_cols + [k for k in keys if k not in first_cols]
    return [{k: r.get(k, NOT_APPLICABLE) for k in keys} for r in rows]


def _lead_cols(profile_col: bool) -> list[str]:
    return (["profile"] if profile_col else []) + ["ramp_mw_per_s", "controller", "tau_s", "status", "status_reasons", "source"]


# ============================================================================ 4A
def run_4a(cache_dir):
    ramps = C.RAMP_SWEEP_MW_PER_S
    prof = C.BASELINE_PROFILE_NAME
    reuse = [(prof, c, tau, r, C.EXP4_REUSE_RAMP_CSV[r]) for r in ramps if r in C.EXP4_REUSE_RAMP_CSV
             for c in smc.CONTROLLERS for tau in C.TAU_SWEEP_EXP4_S]
    new = [(prof, c, tau, r, "exp4_run") for r in ramps if r not in C.EXP4_REUSE_RAMP_CSV
           for c in smc.CONTROLLERS for tau in C.TAU_SWEEP_EXP4_S]
    verify = [(prof, "C2", 90.0, 0.5, C.EXP4_REUSE_RAMP_CSV[0.5]), (prof, "C1", 10.0, 0.1, C.EXP4_REUSE_RAMP_CSV[0.1]),
              (prof, "C2", 30.0, 0.1, C.EXP4_REUSE_RAMP_CSV[0.1])]
    ver = pmap(_verify_reuse_point, verify, cache_dir)
    for v in ver:
        print("reuse verification:", v)
        assert v["ok"], f"re-run does not reproduce the audited rows: {v}"
    rows = pmap(_reuse_point, reuse, cache_dir) + pmap(_design_point, new, cache_dir)
    order = {r: i for i, r in enumerate(ramps)}
    rows.sort(key=lambda r: (order[r["ramp_mw_per_s"]], smc.CONTROLLERS.index(r["controller"]), r["tau_s"]))
    rows = _unify(rows, _lead_cols(False))
    for r in rows:
        r.pop("profile", None)
    print(f"CSV: {results_io.write_csv(C.EXP4_RAMP_CSV, rows)}")
    return rows


# ============================================================================ 4B
def run_4b(cache_dir):
    base = C.BASELINE_PROFILE_NAME
    reuse = [(base, c, tau, C.SST_RAMP_MW_PER_S, C.EXP4_REUSE_RAMP_CSV[C.SST_RAMP_MW_PER_S])
             for c in smc.CONTROLLERS for tau in C.TAU_SWEEP_EXP4_S]
    new = [(p, c, tau, C.SST_RAMP_MW_PER_S, "exp4_run") for p in ("async_4x5mw", "inference")
           for c in smc.CONTROLLERS for tau in C.TAU_SWEEP_EXP4_S]
    rows = pmap(_reuse_point, reuse, cache_dir) + pmap(_design_point, new, cache_dir)
    names = list(p4.PROFILES)
    rows.sort(key=lambda r: (names.index(r["profile"]), smc.CONTROLLERS.index(r["controller"]), r["tau_s"]))
    rows = _unify(rows, ["profile"] + _lead_cols(False))
    print(f"CSV: {results_io.write_csv(C.EXP4_WORKLOAD_CSV, rows)}")
    return rows


# ============================================================================ 4C
def _survives(m: dict, t_chop_on_s: float) -> bool:
    return (m["e_chopper_kwh"] <= C.TOL_STATUS_KWH and t_chop_on_s == 0.0 and m["t_outside_window_s"] == 0.0
            and m["t_below_uvlo_s"] == 0.0 and m["e_unserved_kwh"] <= C.TOL_STATUS_KWH)


def _scenario_profile(name: str):
    if name == "base_profile":
        return p4.baseline()
    return p4.b2b_profile(name.removeprefix("b2b_"))


SCENARIOS = ("base_profile", "b2b_drops", "b2b_mixed")
B2B_SCENARIOS = ("b2b_drops", "b2b_mixed")


def _fixed_cfg(design: tuple, sc_factor_frac: float) -> smc.HessConfig:
    _, ctrl, tau_s, ramp, csv_name = design
    row = next(r for r in ex3.read_csv_rows(csv_name) if r["controller"] == ctrl and float(r["tau_s"]) == tau_s)
    assert row["status"] == "FEASIBLE"
    cfg = _cfg_from_row(row)
    return replace(cfg, sc_e_kwh=cfg.sc_e_kwh * sc_factor_frac, sc_p_max_mw=cfg.sc_p_max_mw * sc_factor_frac)


def _simulate_case(cfg: smc.HessConfig, scenario: str):
    """Run a fixed design (all limits active). Returns (run | None, collapse message)."""
    t_s, p_mw = _scenario_profile(scenario)
    try:
        run = smc.simulate(t_s, p_mw, cfg)
    except RuntimeError as exc:
        return None, str(exc)
    assert run["energy_balance"]["max_rel_err"] < C.TOL_ENERGY_REL, "energy balance violated"
    return run, ""


def _case_row(case_id, design, state, sc_factor_frac, extra_frac, scenario, cfg, run, msg) -> dict:
    d_id, ctrl, tau_s, ramp, _ = design
    row = {"case_id": case_id, "design_id": d_id, "controller": ctrl, "tau_s": tau_s, "sst_ramp_mw_per_s": ramp,
           "hardware_state": state, "sc_string_factor_frac": sc_factor_frac, "sc_extra_installed_frac": extra_frac,
           "scenario": scenario, "bess_e_rated_mwh": cfg.bess_e_mwh, "sc_e_rated_kwh": cfg.sc_e_kwh,
           "sc_p_rated_mw": cfg.sc_p_max_mw}
    if run is None:
        row.update(status="INFEASIBLE (DC link collapse)", status_reasons=msg, survives=0)
        return row
    m, dt_s = run["metrics"], run["dt_s"]
    t_chop_s = float((run["p_chop_w"] > 0).sum() * dt_s)
    status, reasons = feasibility(m)
    row.update(
        scenario_duration_s=len(run["v_dc_v"]) * dt_s, v_dc_min_v=m["v_dc_min_v"], v_dc_max_v=m["v_dc_max_v"],
        t_outside_window_s=m["t_outside_window_s"], t_below_uvlo_s=m["t_below_uvlo_s"],
        uvlo_event=int(m["t_below_uvlo_s"] > 0.0), e_unserved_kwh=m["e_unserved_kwh"],
        sc_soc_min_pct=m["sc_soc_min_pct"], sc_soc_max_pct=m["sc_soc_max_pct"],
        bess_soc_min_pct=m["bess_soc_min_pct"], bess_soc_max_pct=m["bess_soc_max_pct"],
        bess_peak_c_rate=m["bess_peak_c_rate"], p_bess_peak_mw=m["p_bess_peak_mw"], p_sc_peak_mw=m["p_sc_peak_mw"],
        e_chopper_kwh=m["e_chopper_kwh"], t_chopper_on_s=t_chop_s,
        p_chopper_peak_mw=float(run["p_chop_w"].max() / C.W_PER_MW),
        e_loss_hess_kwh=m["e_loss_hess_kwh"], energy_balance_rel_err=run["energy_balance"]["max_rel_err"],
        status=status, status_reasons=reasons, survives=int(_survives(m, t_chop_s)))
    return row


def _timeseries(case_id: str, run: dict) -> list[dict]:
    """Downsample to RESILIENCE_TS_DECIMATION_S: sample at the window start, V_dc also window min / max, P_chopper window max."""
    dt_s = run["dt_s"]
    k = int(round(C.RESILIENCE_TS_DECIMATION_S / dt_s))
    n = (len(run["v_dc_v"]) // k) * k
    w = lambda a: np.asarray(a)[:n].reshape(-1, k)  # noqa: E731
    soc_s = w(run["e_sc_j"])[:, 0] / run["e_sc_rated_j"] * C.PCT
    soc_b = w(run["e_bess_j"])[:, 0] / run["e_bess_rated_j"] * C.PCT
    cols = {"t_s": w(run["t_s"])[:, 0], "v_dc_v": w(run["v_dc_v"])[:, 0], "v_dc_min_window_v": w(run["v_dc_v"]).min(axis=1),
            "v_dc_max_window_v": w(run["v_dc_v"]).max(axis=1), "sc_soc_pct": soc_s, "bess_soc_pct": soc_b,
            "p_chopper_mw": w(run["p_chop_w"]).max(axis=1) / C.W_PER_MW, "p_load_mw": w(run["p_load_dem_w"])[:, 0] / C.W_PER_MW,
            "p_sc_mw": w(run["p_sc_w"])[:, 0] / C.W_PER_MW, "p_bess_mw": w(run["p_bess_w"])[:, 0] / C.W_PER_MW,
            "p_sst_mw": w(run["p_sst_w"])[:, 0] / C.W_PER_MW}
    return [{"case_id": case_id, **{c: float(v[i]) for c, v in cols.items()}} for i in range(n // k)]


def _min_extra_frac(design: tuple, scenario: str) -> dict:
    """Smallest installed extra SC fraction x (installed = (1+x) x original ratings; one of SC_N_STRINGS strings lost ->
    (1+x) x SC_N1_FACTOR_FRAC x original) such that `scenario` is survived. Bisection on a boolean pass criterion."""
    def ok(x_frac: float) -> bool:
        cfg = _fixed_cfg(design, (1.0 + x_frac) * C.SC_N1_FACTOR_FRAC)
        run, _ = _simulate_case(cfg, scenario)
        return run is not None and _survives(run["metrics"], float((run["p_chop_w"] > 0).sum() * run["dt_s"]))
    if ok(0.0):
        return {"x_min_frac": 0.0, "found": True}
    lo, hi = 0.0, C.N_PLUS1_BISECT_MAX_FRAC
    if not ok(hi):
        return {"x_min_frac": float("nan"), "found": False}
    while hi - lo > C.N_PLUS1_BISECT_TOL_FRAC:
        mid = 0.5 * (lo + hi)
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return {"x_min_frac": hi, "found": True}


def _resilience_design(args: tuple) -> dict:
    """Worker: all 4C cases of one design. Returns {'rows': [...], 'ts': [...]}."""
    (design,) = args
    rows, ts = [], []
    d_id = design[0]

    def add(state, sc_factor_frac, extra_frac, scenarios, keep_ts):
        cfg = _fixed_cfg(design, sc_factor_frac)
        for sc in scenarios:
            run, msg = _simulate_case(cfg, sc)
            cid = f"{d_id}|{state}|{sc}"
            rows.append(_case_row(cid, design, state, sc_factor_frac, extra_frac, sc, cfg, run, msg))
            if keep_ts and run is not None and sc != "base_profile":
                ts.extend(_timeseries(cid, run))
            del run

    add("intact", 1.0, 0.0, SCENARIOS, True)
    add("n1_one_string_lost", C.SC_N1_FACTOR_FRAC, 0.0, SCENARIOS, True)
    # N+1: one spare string installed (ratings x 4/3); one string then lost -> factor 4/3 * 3/4 = 1 (original ratings)
    spare_extra = C.SC_N_PLUS1_FACTOR_FRAC - 1.0
    add("n_plus1_spare_installed_one_string_lost", C.SC_N_PLUS1_FACTOR_FRAC * C.SC_N1_FACTOR_FRAC, spare_extra, SCENARIOS, False)
    # minimum extra installed SC fraction per scenario (bisection); criterion sets are the max over the member scenarios
    x_min = {sc: _min_extra_frac(design, sc) for sc in SCENARIOS}
    for crit, members in (("b2b_only", B2B_SCENARIOS), ("b2b_and_base_profile", SCENARIOS)):
        found = all(x_min[s]["found"] for s in members)
        x_crit = max(x_min[s]["x_min_frac"] for s in members) if found else float("nan")
        if found:
            add(f"n_plus1_min_extra_{crit}_one_string_lost", (1.0 + x_crit) * C.SC_N1_FACTOR_FRAC, x_crit, SCENARIOS, crit == "b2b_only")
        rows.append({"case_id": f"{d_id}|min_extra_sc|{crit}", "design_id": d_id, "controller": design[1], "tau_s": design[2],
                     "sst_ramp_mw_per_s": design[3], "hardware_state": f"bisection_min_extra_sc_{crit}",
                     "scenario": "+".join(members), "sc_extra_installed_frac": x_crit,
                     "sc_extra_installed_kwh": x_crit * _fixed_cfg(design, 1.0).sc_e_kwh if found else float("nan"),
                     "sc_extra_installed_mw": x_crit * _fixed_cfg(design, 1.0).sc_p_max_mw if found else float("nan"),
                     "survives": int(found), "status": "FOUND" if found else "NOT FOUND within N_PLUS1_BISECT_MAX_FRAC",
                     "status_reasons": "; ".join(f"{s}: x_min={x_min[s]['x_min_frac']:.4g}" for s in members)})
    return {"rows": rows, "ts": ts}


def run_4c(cache_dir):
    res = pmap(_resilience_design, [(d,) for d in C.RESILIENCE_DESIGNS], cache_dir)
    rows = [r for x in res for r in x["rows"]]
    for r in rows:        # extra SC (kWh, MW) of every case relative to the original ratings
        if "sc_extra_installed_kwh" not in r:
            d = next(d for d in C.RESILIENCE_DESIGNS if d[0] == r["design_id"])
            base = _fixed_cfg(d, 1.0)
            r["sc_extra_installed_kwh"] = r["sc_extra_installed_frac"] * base.sc_e_kwh
            r["sc_extra_installed_mw"] = r["sc_extra_installed_frac"] * base.sc_p_max_mw
    rows = _unify(rows, ["case_id", "design_id", "controller", "tau_s", "sst_ramp_mw_per_s", "hardware_state", "scenario", "status",
                         "survives"])
    print(f"CSV: {results_io.write_csv(C.EXP4_RESILIENCE_CSV, rows)}")
    ts = [{k: (float(f"{v:.{C.RESILIENCE_TS_SIGNIFICANT_DIGITS}g}") if isinstance(v, float) else v) for k, v in r.items()}
          for x in res for r in x["ts"]]   # compact file: fixed significant digits
    print(f"CSV: {results_io.write_csv(C.EXP4_RESILIENCE_TS_CSV, ts)}")
    return rows


def main(argv):
    cache = argv[argv.index("--cache") + 1] if "--cache" in argv else None
    if cache:
        os.makedirs(cache, exist_ok=True)
    if "--4a" in argv:
        run_4a(cache)
    if "--4b" in argv:
        run_4b(cache)
    if "--4c" in argv:
        run_4c(cache)


if __name__ == "__main__":
    main(sys.argv[1:])
