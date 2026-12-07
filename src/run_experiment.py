"""Comparative experiment A/B/C -> outputs/01..03 PNGs + summary.json."""
from __future__ import annotations

import csv
import json
import os
import sys
from dataclasses import replace

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ai_load_profile import LoadProfileConfig, duration_s, generate, stats  # noqa: E402
import config as C  # noqa: E402
from hess_sim import SimConfig, feasibility, run_comparison, size_storage  # noqa: E402
import results_io  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "outputs")

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
C_SST, C_BESS, C_SC, C_CHOP = "#257de0", "#f47230", "#00b894", "#f2a600"
LABEL_OFFSET = 1.015   # label sits 1.5 % above the 2C line
SCEN_COL = {"A": "#257de0", "B": "#f47230", "C": "#00b894"}
SCEN_LBL = {"A": "A: SST only", "B": "B: SST + BESS (BESS-only)", "C": "C: SST + HESS (BESS + SC)"}
LW_REF = 1.2           # reference-line width [pt]
C_INFEAS = "#9a9a9a"
RESULTS_DIR = os.path.join(ROOT, "results")


def read_csv_rows(name):
    """Read an audited results CSV; numeric fields -> float, others stay str."""
    with open(os.path.join(RESULTS_DIR, name), newline="") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            try:
                d[k] = float(v)
            except (TypeError, ValueError):
                d[k] = v
        out.append(d)
    return out


def short_status(status):
    """'INFEASIBLE (UVP Trip < 640 V)' -> 'INFEASIBLE (UVP Trip)' (label text only)."""
    return status.split(" <")[0] + ")" if " <" in status else status
TAU_SWEEP_S = C.TAU_SWEEP_S
STEP_UP_MW = C.LOAD_STEP_UP_FRAC * C.P_IT_MW
CKPT_MW = C.LOAD_CHECKPOINT_DROP_FRAC * C.P_IT_MW
CKPT_END_S = C.LOAD_CHECKPOINT_STARTS_S[-1] + C.LOAD_CHECKPOINT_DURATION_S

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.6,
    "legend.frameon": False, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.axisbelow": True, "figure.dpi": 100, "savefig.dpi": 220,
})


def _mw(x_w):
    return np.asarray(x_w) / C.W_PER_MW


def fig_power_split(rc, path, zoom_s=(C.LOAD_STEP_UP_STARTS_S[0] - 5.0, C.LOAD_STEP_UP_STARTS_S[0] + 30.0)):
    t_s = rc["t_s"]
    fig, ax = plt.subplots(2, 2, figsize=(14, 7.5), sharex="col",
                           gridspec_kw={"width_ratios": [2.2, 1]})
    for col, (xlim_s, ttl) in enumerate([((t_s[0], t_s[-1]), "Full profile"),
                                       (zoom_s, f"Zoom: step-up at {C.LOAD_STEP_UP_STARTS_S[0]:g} s")]):
        m = (t_s >= xlim_s[0]) & (t_s <= xlim_s[1])
        a0, a1 = ax[0, col], ax[1, col]
        a0.plot(t_s[m], _mw(rc["p_load_dem_w"])[m], color=INK, lw=1.2, label="AI load demand")
        a0.plot(t_s[m], _mw(rc["p_sst_w"])[m], color=C_SST, label="SST (ramp-limited)")
        a1.axhline(0, color=INK2, lw=0.8)
        a1.plot(t_s[m], _mw(rc["p_bess_w"])[m], color=C_BESS, label="BESS (LPF part)")
        a1.plot(t_s[m], _mw(rc["p_sc_w"])[m], color=C_SC, lw=1.2, label="Supercapacitors (HPF part + V reg.)")
        if rc["p_chop_w"].max() > 0:
            a1.plot(t_s[m], -_mw(rc["p_chop_w"])[m], color=C_CHOP, label="Chopper (−)")
        a0.set_title(f"{ttl} — load vs SST" if col == 0 else ttl)
        a1.set_title("Storage power (+ = discharge)")
        a0.set_ylabel("Power [MW]")
        a1.set_ylabel("Power [MW]")
        a1.set_xlabel("Time [s]")
        a1.set_xlim(*xlim_s)
    ax[0, 0].legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncols=2)
    ax[1, 0].legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncols=3)
    cfg = rc["cfg"]
    fig.suptitle(f"01 · Power split, scenario C (SST ramp {cfg.sst_ramp_mw_per_s} MW/s, "
                 f"LPF τ = {cfg.lpf_tau_s:g} s, BESS {cfg.bess_e_mwh:.2f} MWh, SC {cfg.sc_e_kwh:.1f} kWh)",
                 x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_voltage(runs, status_by_scen, path, zooms_s=((C.LOAD_STEP_UP_STARTS_S[0] - 0.2, C.LOAD_STEP_UP_STARTS_S[0] + 1.5),
                                              (CKPT_END_S - 0.2, CKPT_END_S + 2.0))):
    fig = plt.figure(figsize=(14, 8))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.2, 1])
    top = fig.add_subplot(gs[0, :])
    zax = [fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[1, 1])]
    for a in [top, *zax]:
        a.axhspan(C.V_DC_MIN_V, C.V_DC_MAX_V, color="#f2f2f2", zorder=0)
        for y_v in (C.V_DC_MIN_V, C.V_DC_MAX_V):
            a.axhline(y_v, color=INK2, lw=0.9, ls="--", zorder=1)
        a.axhline(C.V_DC_NOM_V, color=INK2, lw=0.6, zorder=1)
    for s in ("A", "B", "C"):
        r = runs[s]
        t_s, v_dc_v = r["t_s"], r["v_dc_v"]
        m = r["metrics"]
        lbl = (f"{SCEN_LBL[s]} — {short_status(status_by_scen[s])}  "
               f"(V_dc min {m['v_dc_min_v']:.0f} V, max {m['v_dc_max_v']:.0f} V)")
        top.plot(t_s, v_dc_v, color=SCEN_COL[s], lw=1.3 if s != "C" else 1.8,
                 ls="-" if s == "C" else (0, (4, 2)), label=lbl, zorder=3 if s == "C" else 2)
        for a, (x0_s, x1_s) in zip(zax, zooms_s):
            k = (t_s >= x0_s) & (t_s <= x1_s)
            a.plot(t_s[k], v_dc_v[k], color=SCEN_COL[s], lw=1.8, zorder=3 if s == "C" else 2)
    top.set_xlim(runs["A"]["t_s"][0], runs["A"]["t_s"][-1])
    top.set_ylabel("V_dc [V]")
    top.set_xlabel("Time [s]")
    top.set_title(f"{C.V_DC_NOM_V:g} V DC bus voltage (grey band = acceptable {C.V_DC_MIN_V:g}–{C.V_DC_MAX_V:g} V)", loc="right")
    top.axhline(C.V_UVLO_V, color="#d0021b", lw=1.0, ls=":", zorder=1)
    top.text(top.get_xlim()[1], C.V_UVLO_V, f"UVLO {C.V_UVLO_V:g} V ", ha="right", va="bottom",
             fontsize=9, color="#d0021b")
    top.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncols=1, fontsize=9)
    zax[0].set_title(f"Zoom: +{STEP_UP_MW:g} MW step-up at {C.LOAD_STEP_UP_STARTS_S[0]:g} s")
    zax[1].set_title(f"Zoom: end of checkpoint (+{CKPT_MW:g} MW) at {CKPT_END_S:g} s")
    for a, (x0_s, x1_s) in zip(zax, zooms_s):
        a.set_xlim(x0_s, x1_s)
        a.set_xlabel("Time [s]")
        a.set_ylabel("V_dc [V]")
    fig.suptitle(f"02 · DC-bus voltage response ({C.P_IT_MW:g} MW IT; base {C.LOAD_BASE_FRAC * C.P_IT_MW:g} MW, +{STEP_UP_MW:g} MW steps, −{CKPT_MW:g} MW checkpoints)", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def _bar(a, labels, vals, colors, fmt):
    xs = np.arange(len(vals))
    a.bar(xs, vals, color=colors, width=0.55, edgecolor="white", linewidth=2)
    for x, v in zip(xs, vals):
        a.text(x, v, fmt.format(v), ha="center", va="bottom", color=INK, fontsize=10, fontweight="bold")
    a.set_xticks(xs, labels)
    a.grid(axis="x", visible=False)
    a.set_ylim(0, max(vals) * 1.2)


def fig_sizing(scen, sweep, path):
    """Fig 03 -- every number is read from results/exp1_scenarios.csv and exp1_tau_sweep.csv."""
    sc = {r["scenario"]: r for r in scen}
    b, c = sc["B"], sc["C"]
    fig, ax = plt.subplots(2, 2, figsize=(13.5, 9))

    # (a) rated BESS energy, B hatched/grey because infeasible
    a = ax[0, 0]
    for x, r, col in ((0, b, C_INFEAS), (1, c, C_SC)):
        infeas = r["status"].startswith("INFEASIBLE")
        a.bar(x, r["bess_e_rated_mwh"], width=0.55, color="#d9d9d9" if infeas else col,
              edgecolor=INK2 if infeas else "white", hatch="//" if infeas else None, linewidth=1.5)
        a.text(x, r["bess_e_rated_mwh"], f"{r['bess_e_rated_mwh']:.2f} MWh", ha="center", va="bottom",
               fontsize=10, fontweight="bold", color=INK)
    a.text(0, b["bess_e_rated_mwh"] * 0.5,
           f"{short_status(b['status'])}\nV_dc min {b['v_dc_min_v']:.0f} V < {C.V_UVLO_V:g} V UVLO\n"
           f"unserved {b['e_unserved_kwh']:.2f} kWh", ha="center", va="center", fontsize=9.5,
           fontweight="bold", color="#b00020", bbox=dict(fc="white", ec="#b00020", lw=1, boxstyle="round,pad=0.3"))
    a.text(1, c["bess_e_rated_mwh"] * 0.5, f"{short_status(c['status'])}\n+ SC {c['sc_e_rated_kwh']:.1f} kWh", ha="center",
           va="center", color="white", fontsize=10, fontweight="bold")
    a.set_xticks([0, 1], ["B: BESS only", "C: HESS (BESS + SC)"])
    a.grid(axis="x", visible=False)
    a.set_ylim(0, b["bess_e_rated_mwh"] * 1.2)
    a.set_ylabel("BESS rated energy [MWh]")
    a.set_title(f"Sized BESS (≤ {C.BESS_C_RATE_MAX:g}C, +{C.PCT * (C.SIZING_MARGIN - 1):.0f} % margin); B is not a valid baseline")

    # (b) V_dc minimum per scenario vs limits
    a = ax[0, 1]
    for x, name in enumerate("ABC"):
        r = sc[name]
        infeas = r["status"].startswith("INFEASIBLE")
        a.bar(x, r["v_dc_min_v"], width=0.55, color="#d9d9d9" if infeas else C_SC,
              edgecolor=INK2 if infeas else "white", hatch="//" if infeas else None, linewidth=1.5)
        a.text(x, r["v_dc_min_v"] - 6, f"{r['v_dc_min_v']:.0f} V", ha="center", va="top", fontsize=10,
               fontweight="bold", color=INK)
        a.text(x, r["v_dc_min_v"] + 6, short_status(r["status"]), ha="center",
               va="bottom", fontsize=9, fontweight="bold", color="#b00020" if infeas else "#007a62")
    a.axhline(C.V_UVLO_V, color="#d0021b", ls=":", lw=1.3)
    a.text(-0.55, C.V_UVLO_V + 4, f"UVLO {C.V_UVLO_V:g} V", ha="left", va="bottom", fontsize=9, color="#d0021b")
    a.axhline(C.V_DC_MIN_V, color=INK, ls="--", lw=LW_REF)
    a.text(-0.55, C.V_DC_MIN_V + 4, f"window min {C.V_DC_MIN_V:g} V", ha="left", va="bottom", fontsize=9, color=INK)
    a.set_xticks(range(3), [SCEN_LBL[n].split(":")[0] + ": " + {"A": "SST only", "B": "BESS only", "C": "HESS"}[n] for n in "ABC"])
    a.set_ylim(400, C.V_DC_NOM_V * 1.15)
    a.set_xlim(-0.6, 2.6)
    a.grid(axis="x", visible=False)
    a.set_ylabel("Minimum V_dc [V]")
    a.set_title("Worst-case DC-bus voltage per scenario")

    taus_s = [s["tau_s"] for s in sweep]
    a = ax[1, 0]
    a.axhline(b["bess_e_rated_mwh"], color=C_INFEAS, lw=1.4, ls="--")
    a.text(taus_s[-1], b["bess_e_rated_mwh"], f"B: BESS only, {short_status(b['status'])} — not a baseline",
           ha="right", va="bottom", color=INK2, fontsize=9)
    a.plot(taus_s, [s["bess_mwh"] for s in sweep], "o-", color=C_SC, ms=7, mec="white", mew=1.5)
    for s in sweep:
        a.annotate(f"{s['bess_mwh']:.2f}", (s["tau_s"], s["bess_mwh"]), xytext=(0, 9),
                   textcoords="offset points", ha="center", fontsize=9, color=INK)
    a.set_xscale("log")
    a.set_xticks(taus_s, [f"{x:g}" for x in taus_s])
    a.minorticks_off()
    a.set_ylim(0, b["bess_e_rated_mwh"] * 1.2)
    a.set_xlabel("LPF time constant τ [s]")
    a.set_ylabel("BESS rated energy [MWh]")
    sweep_status = "all points FEASIBLE" if all(x["status"] == "FEASIBLE" for x in sweep) else "NOT all points FEASIBLE"
    a.set_title(f"HESS ({sweep_status}): required BESS vs τ")

    a = ax[1, 1]
    a.plot(taus_s, [s["sc_kwh"] for s in sweep], "o-", color=C_SC, ms=7, mec="white", mew=1.5)
    for s in sweep:
        a.annotate(f"{s['sc_kwh']:.1f}", (s["tau_s"], s["sc_kwh"]), xytext=(0, 9),
                   textcoords="offset points", ha="center", fontsize=9, color=INK)
    a.set_xscale("log")
    a.set_xticks(taus_s, [f"{x:g}" for x in taus_s])
    a.minorticks_off()
    a.set_ylim(0, max(s["sc_kwh"] for s in sweep) * 1.2)
    a.set_xlabel("LPF time constant τ [s]")
    a.set_ylabel("Supercapacitor rated energy [kWh]")
    a.set_title(f"HESS: required SC bank vs τ (SoC {C.SC_SOC_REST * C.PCT:.0f} % ± {C.PCT * (C.SC_SOC_REST - C.SC_SOC_MIN):.0f} %)")
    fig.suptitle(f"03 · BESS sizing: BESS-only = {short_status(b['status'])}, HESS = {short_status(c['status'])} — {C.P_IT_MW:g} MW IT, "
                 f"{C.PROFILE_T_END_S:g} s profile", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def _scenario_row(name, run, sized, t_s, p_load_mw, base):
    """One CSV/JSON row for a scenario; status computed from the run metrics."""
    m, energy_balance_dict, cfg = run["metrics"], run["energy_balance"], run["cfg"]
    status, reasons = feasibility(m)
    has_b, has_sc = run["e_bess_rated_j"] > 0, run["e_sc_rated_j"] > 0
    dur_s = duration_s(t_s)
    row = {
        "scenario": name, "status": status, "status_reasons": reasons,
        "lpf_tau_s": cfg.lpf_tau_s if name == "C" else "",
        "sst_ramp_mw_per_s": cfg.sst_ramp_mw_per_s, "c_dc_f": cfg.c_dc_f,
        "dt_s": run["dt_s"], "seed": C.SEED, "p_it_mw": C.P_IT_MW,
        "p_load_peak_mw": float(p_load_mw.max()), "profile_duration_s": dur_s,
        "v_dc_min_v": m["v_dc_min_v"], "v_dc_max_v": m["v_dc_max_v"],
        "t_outside_window_s": m["t_outside_window_s"], "t_below_uvlo_s": m["t_below_uvlo_s"],
        "e_unserved_kwh": m["e_unserved_kwh"], "e_chopper_kwh": m["e_chopper_kwh"],
        "bess_e_rated_mwh": cfg.bess_e_mwh if has_b else 0.0,
        "bess_p_rated_mw": cfg.bess_max_c_rate * cfg.bess_e_mwh if has_b else 0.0,
        "p_bess_peak_mw": m["p_bess_peak_mw"],
        "bess_peak_c_rate": m.get("bess_peak_c_rate", ""),
        "sizing_margin_bess": sized["margins"]["bess"] if sized else "",
        "sc_e_rated_kwh": cfg.sc_e_kwh if has_sc else 0.0,
        "sc_p_rated_mw": cfg.sc_p_max_mw if has_sc else 0.0,
        "p_sc_peak_mw": m["p_sc_peak_mw"],
        "sizing_margin_sc_energy": sized["margins"].get("sc_energy", "") if sized else "",
        "sizing_margin_sc_power": sized["margins"].get("sc_power", "") if sized else "",
        "sizing_margin_required": C.SIZING_MARGIN,
        "bess_soc_min_pct": m.get("bess_soc_min_pct", ""), "bess_soc_max_pct": m.get("bess_soc_max_pct", ""),
        "bess_soc_final_pct": m.get("bess_soc_final_pct", ""),
        "sc_soc_min_pct": m.get("sc_soc_min_pct", ""), "sc_soc_max_pct": m.get("sc_soc_max_pct", ""),
        "sc_soc_final_pct": m.get("sc_soc_final_pct", ""),
        "e_sst_kwh": m["e_sst_kwh"], "e_load_served_kwh": m["e_load_served_kwh"],
        "e_loss_kwh": m["e_loss_kwh"],
        "e_bess_throughput_kwh": m["e_bess_throughput_mwh"] * C.KWH_PER_MWH,
        "energy_balance_rel_err": energy_balance_dict["max_rel_err"],
        "e_stored_initial_kwh": m["e_bess_stored_initial_kwh"] + m["e_sc_stored_initial_kwh"],
        "e_stored_final_kwh": m["e_bess_stored_final_kwh"] + m["e_sc_stored_final_kwh"],
        "delta_e_stored_kwh": m["delta_e_stored_kwh"],
        "delta_e_bess_stored_kwh": m["delta_e_bess_stored_kwh"],
        "delta_e_sc_stored_kwh": m["delta_e_sc_stored_kwh"],
    }
    if has_b:
        row.update(results_io.efc_info(m["e_bess_throughput_mwh"], cfg.bess_e_mwh, dur_s))
    else:
        row.update(efc_year_100pct_duty="", lfp_life_years_100pct_duty="",
                   efc_year_lf075="", lfp_life_years_lf075="")
    return row


def main(figs_only=False):
    os.makedirs(OUT, exist_ok=True)
    t_s, p_mw = generate(LoadProfileConfig())
    base = SimConfig()
    cmp = run_comparison(t_s, p_mw, base)
    runs = {"A": cmp["A"], "B": cmp["B"]["run"], "C": cmp["C"]["run"]}
    sized = {"A": None, "B": cmp["B"], "C": cmp["C"]}
    if figs_only:   # regenerate PNGs only; audited CSV/JSON are read, never rewritten
        scen = read_csv_rows("exp1_scenarios.csv")
        sweep = read_csv_rows("exp1_tau_sweep.csv")
        status_by_scen = {r["scenario"]: r["status"] for r in scen}
        fig_power_split(runs["C"], os.path.join(OUT, "01_power_split.png"))
        fig_voltage(runs, status_by_scen, os.path.join(OUT, "02_dc_bus_voltage.png"))
        fig_sizing(scen, sweep, os.path.join(OUT, "03_bess_sizing_comparison.png"))
        return
    rows = [_scenario_row(s, runs[s], sized[s], t_s, p_mw, base) for s in "ABC"]

    sweep = []
    for tau_s in TAU_SWEEP_S:
        s = size_storage(t_s, p_mw, replace(base, scenario="C", lpf_tau_s=tau_s))
        m = s["run"]["metrics"]
        status, reasons = feasibility(m)
        sweep.append({"tau_s": tau_s, "status": status, "bess_mwh": s["bess_mwh"], "sc_kwh": s["sc_kwh"],
                      "sc_p_rated_mw": s["sc_p_rating_mw"],
                      "v_dc_min_v": m["v_dc_min_v"], "v_dc_max_v": m["v_dc_max_v"],
                      "t_outside_window_s": m["t_outside_window_s"], "e_chopper_kwh": m["e_chopper_kwh"],
                      "p_bess_peak_mw": m["p_bess_peak_mw"], "bess_peak_c_rate": m["bess_peak_c_rate"],
                      "sizing_margin_bess": s["margins"]["bess"],
                      "e_loss_kwh": m["e_loss_kwh"],
                      "e_bess_throughput_kwh": m["e_bess_throughput_mwh"] * C.KWH_PER_MWH,
                      "delta_e_stored_kwh": m["delta_e_stored_kwh"],
                      "energy_balance_rel_err": s["run"]["energy_balance"]["max_rel_err"],
                      **results_io.efc_info(m["e_bess_throughput_mwh"], s["bess_mwh"],
                                            duration_s(t_s))})

    results_io.write_csv("exp1_scenarios.csv", rows)
    results_io.write_csv("exp1_tau_sweep.csv", sweep)
    fig_power_split(runs["C"], os.path.join(OUT, "01_power_split.png"))
    fig_voltage(runs, {r["scenario"]: r["status"] for r in rows}, os.path.join(OUT, "02_dc_bus_voltage.png"))
    fig_sizing(read_csv_rows("exp1_scenarios.csv"), read_csv_rows("exp1_tau_sweep.csv"),
               os.path.join(OUT, "03_bess_sizing_comparison.png"))
    st = stats(p_mw)
    results_io.write_csv("profile_stats.csv", [{
        "p_it_mw": C.P_IT_MW, **st, "profile_duration_s": duration_s(t_s),
        "dt_s": float(t_s[1] - t_s[0]), "seed": C.SEED,
        "base_mw": LoadProfileConfig().base_mw, "step_up_mw": LoadProfileConfig().step_up_mw,
        "checkpoint_drop_mw": LoadProfileConfig().checkpoint_drop_mw}])

    summary = {r["scenario"]: {**runs[r["scenario"]]["metrics"], **runs[r["scenario"]]["energy_balance"],
                               **{k: v for k, v in r.items() if k in ("status", "status_reasons")}}
               for r in rows}
    summary["B"]["bess_mwh_sized"] = cmp["B"]["bess_mwh"]
    summary["C"]["bess_mwh_sized"] = cmp["C"]["bess_mwh"]
    summary["C"]["sc_kwh_sized"] = cmp["C"]["sc_kwh"]
    summary["rows"] = rows
    summary["tau_sweep"] = sweep
    summary["profile"] = st
    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2, default=float)

    print(f"\n=== SST + HESS {C.V_DC_NOM_V:g} V DC — scenario comparison ({C.PROFILE_T_END_S:g} s AI training profile) ===")
    print(f"{'':28s}{'A: SST only':>14s}{'B: +BESS':>14s}{'C: +HESS':>14s}")
    print(f"{'status':28s}" + "".join(f"{r['status'][:13]:>14s}" for r in rows))
    tbl = [("V_dc min [V]", "v_dc_min_v", "{:.1f}"), ("V_dc max [V]", "v_dc_max_v", "{:.1f}"),
           ("Time outside window [s]", "t_outside_window_s", "{:.2f}"),
           ("Time below UVLO [s]", "t_below_uvlo_s", "{:.2f}"),
           ("Chopper energy [kWh]", "e_chopper_kwh", "{:.2f}"),
           ("Unserved load [kWh]", "e_unserved_kwh", "{:.2f}"),
           ("BESS peak power [MW]", "p_bess_peak_mw", "{:.2f}"),
           ("SC peak power [MW]", "p_sc_peak_mw", "{:.2f}"),
           ("Storage losses [kWh]", "e_loss_kwh", "{:.2f}"),
           ("Energy-balance rel. err", "energy_balance_rel_err", "{:.1e}")]
    for name, key, fmt in tbl:
        print(f"{name:28s}" + "".join(f"{fmt.format(r[key]):>14s}" for r in rows))
    print(f"\nBESS sizing (<={C.BESS_C_RATE_MAX:g}C): B = {cmp['B']['bess_mwh']:.2f} MWh ({rows[1]['status']}, not a valid baseline)"
          f"  |  C = {cmp['C']['bess_mwh']:.2f} MWh + SC {cmp['C']['sc_kwh']:.1f} kWh ({rows[2]['status']})")
    print("tau sweep (C):      " + ", ".join(f"tau={s['tau_s']:g}s->{s['bess_mwh']:.2f} MWh/{s['sc_kwh']:.1f} kWh"
                                             for s in sweep))
    print(f"\nCSV: {results_io.RESULTS}/exp1_scenarios.csv, exp1_tau_sweep.csv, profile_stats.csv")


if __name__ == "__main__":
    main(figs_only="--figs-only" in sys.argv)
