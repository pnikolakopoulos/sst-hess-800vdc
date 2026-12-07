"""Experiment #2: C1 (LPF τ = 5 s) vs C2 (Smart: rule-based + SST-driven SC SoC restoration).

Same AI load profile, same SST ramp (0.5 MW/s), same plant and loss model.
Outputs (01–03 and summary.json from experiment #1 are left untouched):
    outputs/04_controller_comparison_power.png
    outputs/05_losses_and_sizing_savings.png
    outputs/summary_exp2.json
"""
from __future__ import annotations

import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ai_load_profile import LoadProfileConfig, generate  # noqa: E402
import config as C  # noqa: E402
import results_io  # noqa: E402
from ai_load_profile import duration_s, stats  # noqa: E402
from hess_sim import feasibility  # noqa: E402
from run_experiment import read_csv_rows  # noqa: E402
from smart_controller import HessConfig, run_experiment2  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "outputs")

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
C_BESS, C_SC, C_CROSS = "#f47230", "#00b894", "#d0021b"
SOC_LABEL_OFFSET_PCT = 0.6
CTRL_COL = {"C1": "#c2410c", "C2": "#257de0"}          # validated pair (CVD ΔE 29)
CTRL_LBL = {"C1": f"C1 · LPF (τ = {C.LPF_TAU_S:g} s)", "C2": "C2 · Smart (rule-based + SST SoC restoration)"}

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.6,
    "legend.frameon": False, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.axisbelow": True, "figure.dpi": 100, "savefig.dpi": 220,
})

# (label, metric key, format, unit)
TABLE_ROWS = [
    ("Cross-charging energy", "e_cross_kwh", "{:.2f}", "kWh"),
    ("Total HESS losses", "e_loss_hess_kwh", "{:.2f}", "kWh"),
    ("HESS losses adj. to equal end state", "e_loss_adj_hess_kwh", "{:.2f}", "kWh"),
    ("Delta E stored (BESS+SC)", "delta_e_stored_kwh", "{:.2f}", "kWh"),
    ("  BESS converter loss", "e_loss_bess_conv_kwh", "{:.2f}", "kWh"),
    ("  BESS cell loss", "e_loss_bess_cell_kwh", "{:.2f}", "kWh"),
    ("  SC converter loss", "e_loss_sc_conv_kwh", "{:.2f}", "kWh"),
    ("  SC cell loss", "e_loss_sc_cell_kwh", "{:.2f}", "kWh"),
    ("BESS energy throughput", "e_bess_throughput_kwh", "{:.1f}", "kWh"),
    ("Peak SC converter power", "p_sc_peak_mw", "{:.2f}", "MW"),
    ("Peak BESS power", "p_bess_peak_mw", "{:.2f}", "MW"),
    ("Peak BESS C-rate", "bess_peak_c_rate", "{:.2f}", "C"),
    ("V_dc min", "v_dc_min_v", "{:.1f}", "V"),
    ("V_dc max", "v_dc_max_v", "{:.1f}", "V"),
    ("SC SoC min / max", None, None, "%"),
    ("SC SoC mean", "sc_soc_mean_pct", "{:.1f}", "%"),
    ("SST max ramp", "sst_ramp_max_mw_per_s", "{:.3f}", "MW/s"),
    ("Chopper energy", "e_chopper_kwh", "{:.2f}", "kWh"),
    ("BESS size required", "bess_mwh", "{:.3f}", "MWh"),
    ("SC size required", "sc_kwh", "{:.2f}", "kWh"),
    (f"SC converter rating (+{C.PCT * (C.SIZING_MARGIN - 1):.0f} %)", "sc_p_rating_mw", "{:.2f}", "MW"),
    ("Energy-balance rel. err", "max_rel_err", "{:.1e}", ""),
]


def _mw(x_w):
    return np.asarray(x_w) / C.W_PER_MW


def _cross_mask(r):
    return (r["p_bess_w"] * r["p_sc_w"]) < 0


def _power_zoom(ax, r, xlim_s, name, show_legend, run_peak_mw, annotate_peak=False, rel_txt=""):
    t_s = r["t_s"]
    m = (t_s >= xlim_s[0]) & (t_s <= xlim_s[1])
    dp_mw = _mw(r["p_load_dem_w"] - r["p_sst_w"])[m]
    pb_mw, psc_mw = _mw(r["p_bess_w"])[m], _mw(r["p_sc_w"])[m]
    cross = _cross_mask(r)[m]
    ax.axhline(0, color=INK2, lw=0.8)
    ax.fill_between(t_s[m], 0, np.where(cross, pb_mw, 0), color=C_CROSS, alpha=0.22, lw=0,
                    label="Cross-charging (P_BESS·P_SC < 0)")
    ax.fill_between(t_s[m], 0, np.where(cross, psc_mw, 0), color=C_CROSS, alpha=0.22, lw=0)
    ax.plot(t_s[m], dp_mw, color=INK, lw=1.0, ls="--", label="ΔP = P_load − P_SST")
    ax.plot(t_s[m], psc_mw, color=C_SC, lw=1.4, label="P_SC")
    ax.plot(t_s[m], pb_mw, color=C_BESS, lw=2.0, label="P_BESS")
    e_cross_kwh = r["metrics"]["e_cross_kwh"]
    if annotate_peak:
        k = np.argmax(psc_mw)
        ax.annotate(f"SC peak in window {psc_mw[k]:+.2f} MW", (t_s[m][k], psc_mw[k]), xytext=(-22, -26),
                    textcoords="offset points", fontsize=9.5, fontweight="bold", color=INK,
                    ha="right", va="top",
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    ax.text(0.99, 0.96, f"{name}  ·  cross-charging over {C.PROFILE_T_END_S:g} s: {e_cross_kwh:.2f} kWh\n"
            f"run-wide peak P_SC (sets SC rating): {run_peak_mw:.2f} MW{rel_txt}",
            transform=ax.transAxes, ha="right", va="top", fontsize=9.5, fontweight="bold", color=INK)
    ax.set_xlim(*xlim_s)
    ax.set_ylabel("Power [MW]")
    if show_legend:
        ax.legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncols=4, fontsize=9)


def fig_controller_comparison(res, ctrl_rows, path):
    peak_mw = {r["controller"]: r["p_sc_peak_mw"] for r in ctrl_rows}
    rel_txt = f"  ({C.PCT * (peak_mw['C2'] - peak_mw['C1']) / peak_mw['C1']:+.1f} % vs C1)"
    runs = {n: res[n]["run"] for n in res}
    fig = plt.figure(figsize=(15, 10.5))
    gs = fig.add_gridspec(3, 2, height_ratios=[1, 1, 1.05], hspace=0.38, wspace=0.14)
    _t0_s, _tc_s = C.LOAD_STEP_UP_STARTS_S[0], C.LOAD_CHECKPOINT_STARTS_S[-1]
    zooms_s = [((_t0_s - 5.0, _t0_s + 30.0), f"(a) Step-up +{C.LOAD_STEP_UP_FRAC * C.P_IT_MW:g} MW at {C.LOAD_STEP_UP_STARTS_S[0]:g} s — BESS tail / cross-charging"),
             ((_tc_s - 5.0, _tc_s + C.LOAD_CHECKPOINT_DURATION_S + 15.0), f"(b) Checkpoint {C.LOAD_CHECKPOINT_STARTS_S[-1]:g}–{C.LOAD_CHECKPOINT_STARTS_S[-1] + C.LOAD_CHECKPOINT_DURATION_S:g} s and recovery — SC peak")]
    for col, (xlim_s, ttl) in enumerate(zooms_s):
        a_top = fig.add_subplot(gs[0, col])
        a_bot = fig.add_subplot(gs[1, col], sharex=a_top, sharey=a_top)
        _power_zoom(a_top, runs["C1"], xlim_s, "C1 · LPF", True, peak_mw["C1"], annotate_peak=col == 1)
        _power_zoom(a_bot, runs["C2"], xlim_s, "C2 · Smart", False, peak_mw["C2"], annotate_peak=col == 1, rel_txt=rel_txt)
        a_top.set_ylim(*((-5.0, 5.8) if col == 0 else (-6.6, 9.0)))
        a_top.set_title(ttl, pad=26)
        a_bot.set_xlabel("Time [s]")
        plt.setp(a_top.get_xticklabels(), visible=False)

    ax = fig.add_subplot(gs[2, :])
    ax.axhspan(C.SC_SOC_MIN * C.PCT, C.SC_SOC_MAX * C.PCT, color="#f4f4f4", zorder=0)
    ax.axhline(C.SC_SOC_REST * C.PCT, color=INK2, lw=0.9, ls="--", zorder=1)
    ax.text(1.0, C.SC_SOC_REST * C.PCT + SOC_LABEL_OFFSET_PCT, f"resting SoC {C.SC_SOC_REST * C.PCT:.0f} %", ha="right", va="bottom", fontsize=9, color=INK2,
            transform=ax.get_yaxis_transform())
    for n in ("C1", "C2"):
        r = runs[n]
        soc_pct = C.PCT * r["e_sc_j"] / r["e_sc_rated_j"]
        m = r["metrics"]
        ax.plot(r["t_s"], soc_pct, color=CTRL_COL[n], lw=1.6,
                label=f"{CTRL_LBL[n]}  —  mean {m['sc_soc_mean_pct']:.1f} %, "
                      f"min {m['sc_soc_min_pct']:.0f} %, SC {r['cfg'].sc_e_kwh:.1f} kWh")
    ax.set_xlim(runs["C1"]["t_s"][0], runs["C1"]["t_s"][-1])
    ax.set_ylim(15, 102)
    ax.set_ylabel("SC SoC [%]  (energy-based)")
    ax.set_xlabel("Time [s]")
    ax.set_title(f"(c) Supercapacitor SoC over the {C.PROFILE_T_END_S:g} s profile (grey band = {C.SC_SOC_MIN * C.PCT:g}–{C.SC_SOC_MAX * C.PCT:g} % window)")
    ax.legend(loc="lower left", ncols=1, fontsize=9)

    cfg = runs["C2"]["cfg"]
    fig.suptitle(f"04 · Controller comparison C1 (LPF) vs C2 (Smart) — SST ramp "
                 f"{cfg.sst_ramp_mw_per_s} MW/s, BESS deadband {cfg.bess_deadband_mw} MW, "
                 f"SST SoC restoration ≤ ±{cfg.sst_soc_limit_mw} MW",
                 x=0.01, y=0.995, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.subplots_adjust(left=0.05, right=0.99, top=0.91, bottom=0.05)
    fig.savefig(path)
    plt.close(fig)


def fig_kpis(ctrl_rows, path):
    """Fig 05 -- all values and all % changes computed from results/exp2_c1_vs_c2.csv."""
    r1 = next(r for r in ctrl_rows if r["controller"] == "C1")
    r2 = next(r for r in ctrl_rows if r["controller"] == "C2")
    # (label, csv column, unit, value format)
    metrics = [("BESS rated energy", "bess_e_rated_mwh", "MWh", "{:.3f}"),
               ("SC rated energy", "sc_e_rated_kwh", "kWh", "{:.2f}"),
               ("SC converter rating", "sc_p_rated_mw", "MW", "{:.2f}"),
               ("BESS energy throughput", "e_bess_throughput_kwh", "kWh", "{:.1f}"),
               ("HESS losses (raw)", "e_loss_hess_kwh", "kWh", "{:.2f}"),
               ("HESS losses (equal end state)", "e_loss_adj_hess_kwh", "kWh", "{:.2f}"),
               ("Cross-charging energy", "e_cross_kwh", "kWh", "{:.2f}")]
    pct_list = [C.PCT * (r2[k] - r1[k]) / r1[k] for _, k, _, _ in metrics]
    c_dec, c_inc = C_SC, C_CROSS
    fig, (a, b) = plt.subplots(1, 2, figsize=(15, 6.6), gridspec_kw={"width_ratios": [1.5, 1]})
    ys = np.arange(len(metrics))[::-1]
    a.barh(ys, pct_list, color=[c_inc if p > 0 else c_dec for p in pct_list], height=0.6, edgecolor="white", linewidth=2)
    a.axvline(0, color=INK2, lw=1.0)
    lo_pct, hi_pct = min(pct_list), max(pct_list)
    pad_pct = 0.04 * (hi_pct - lo_pct)
    for y, p, (lbl, k, unit, fmt) in zip(ys, pct_list, metrics):
        a.text(p + (pad_pct if p >= 0 else -pad_pct), y, f"{p:+.1f} %", ha="left" if p >= 0 else "right",
               va="center", fontsize=11, fontweight="bold", color=INK)
    a.set_yticks(ys, [f"{lbl} [{unit}]\n{fmt.format(r1[k])} → {fmt.format(r2[k])}" for lbl, k, unit, fmt in metrics])
    a.set_xlim(lo_pct - 0.25 * (hi_pct - lo_pct), hi_pct + 0.25 * (hi_pct - lo_pct))
    a.grid(axis="y", visible=False)
    a.set_xlabel("Change of C2 relative to C1 [%]")
    a.set_title("(a) Signed change, C2 vs C1 (C1 → C2 values under each label)")
    from matplotlib.patches import Patch
    a.legend(handles=[Patch(color=c_dec, label="decrease (C2 < C1)"), Patch(color=c_inc, label="increase (C2 > C1)")],
             loc="lower right", fontsize=9)

    # (b) absolute energies in kWh: the loss / cross-charging side by side with SC energy
    kwh_metrics = [("SC rated\nenergy", "sc_e_rated_kwh"), ("HESS losses\n(raw)", "e_loss_hess_kwh"),
           ("HESS losses\n(equal end state)", "e_loss_adj_hess_kwh"), ("Cross-\ncharging", "e_cross_kwh")]
    xs = np.arange(len(kwh_metrics))
    w = 0.38
    for off, r, n in ((-w / 2, r1, "C1"), (w / 2, r2, "C2")):
        vals = [r[k] for _, k in kwh_metrics]
        b.bar(xs + off, vals, width=w, color=CTRL_COL[n], edgecolor="white", linewidth=1.5, label=CTRL_LBL[n])
        for x, v in zip(xs + off, vals):
            b.text(x, v, f"{v:.1f}", ha="center", va="bottom", fontsize=9, fontweight="bold", color=INK)
    b.set_xticks(xs, [l for l, _ in kwh_metrics])
    b.set_ylim(0, max(r1[k] for _, k in kwh_metrics) * 1.25)
    b.grid(axis="x", visible=False)
    b.set_ylabel("Energy [kWh]")
    b.set_title("(b) Absolute energies [kWh]")
    b.legend(loc="upper right", fontsize=8.5)
    both_status = ("both FEASIBLE" if r1["status"] == r2["status"] == "FEASIBLE"
                   else f"C1: {r1['status']}; C2: {r2['status']}")
    fig.suptitle("05 · C2 vs C1: losses, sizing and trade-offs "
                 f"(same {C.PROFILE_T_END_S:g} s profile, same {C.SST_RAMP_MW_PER_S:g} MW/s SST ramp; "
                 f"{both_status})", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.text(0.01, 0.012,
             f"Sized ≤ {C.BESS_C_RATE_MAX:g}C, +{C.PCT * (C.SIZING_MARGIN - 1):.0f} % margin, SC SoC {C.SC_SOC_REST * C.PCT:.0f} % ± "
             f"{C.PCT * (C.SC_SOC_REST - C.SC_SOC_MIN):.0f} %. Losses: DC/DC η = {C.PCT * C.BESS_ETA_CONV:g} % (BESS) / "
             f"{C.PCT * C.SC_ETA_CONV:g} % (SC), cells η = {C.PCT * C.BESS_ETA_CELL:g} % (LFP) / {C.PCT * C.SC_ETA_CELL:g} % (SC), one-way. "
             "Source: results/exp2_c1_vs_c2.csv.", fontsize=9, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(path)
    plt.close(fig)


def _row_values(res, n):
    m = dict(res[n]["run"]["metrics"])
    m.update(res[n]["run"]["energy_balance"])
    m.update(bess_mwh=res[n]["bess_mwh"], sc_kwh=res[n]["sc_kwh"],
             sc_p_rating_mw=res[n]["sc_p_rating_mw"])
    return m


def print_table(res):
    v = {n: _row_values(res, n) for n in ("C1", "C2")}
    w = 30
    line = "─" * (w + 7 + 14 * 3)
    print(f"\n=== Experiment #2 — C1 (LPF τ = {C.LPF_TAU_S:g} s) vs C2 (Smart), {C.PROFILE_T_END_S:g} s AI profile, SST {C.SST_RAMP_MW_PER_S:g} MW/s ===")
    print(line)
    print(f"{'KPI':{w}s}{'unit':>7s}{'C1 · LPF':>14s}{'C2 · Smart':>14s}{'Δ C2 vs C1':>14s}")
    print(line)
    for label, key, fmt, unit in TABLE_ROWS:
        if key is None:  # SoC min/max
            c1 = f"{v['C1']['sc_soc_min_pct']:.0f}/{v['C1']['sc_soc_max_pct']:.0f}"
            c2 = f"{v['C2']['sc_soc_min_pct']:.0f}/{v['C2']['sc_soc_max_pct']:.0f}"
            print(f"{label:{w}s}{unit:>7s}{c1:>14s}{c2:>14s}{'':>14s}")
            continue
        a, b = v["C1"][key], v["C2"][key]
        if key in ("v_dc_min_v", "v_dc_max_v", "sst_ramp_max_mw_per_s", "max_rel_err", "sc_soc_mean_pct"):
            delta_txt = ""
        elif key == "e_chopper_kwh" or a == 0:
            delta_txt = "—"
        else:
            delta_txt = f"{C.PCT * (b - a) / a:+.1f} %"
        print(f"{label:{w}s}{unit:>7s}{fmt.format(a):>14s}{fmt.format(b):>14s}{delta_txt:>14s}")
    print(line)


def _ctrl_row(res, n, dur_s):
    r = res[n]["run"]
    m, cfg, energy_balance_dict = r["metrics"], r["cfg"], r["energy_balance"]
    status, reasons = feasibility(m)
    row = {
        "controller": n, "status": status, "status_reasons": reasons,
        "lpf_tau_s": cfg.lpf_tau_s, "sst_ramp_mw_per_s": cfg.sst_ramp_mw_per_s, "c_dc_f": cfg.c_dc_f,
        "dt_s": r["dt_s"], "seed": C.SEED, "p_it_mw": C.P_IT_MW, "profile_duration_s": dur_s,
        "v_dc_min_v": m["v_dc_min_v"], "v_dc_max_v": m["v_dc_max_v"],
        "t_outside_window_s": m["t_outside_window_s"], "t_below_uvlo_s": m["t_below_uvlo_s"],
        "e_unserved_kwh": m["e_unserved_kwh"], "e_chopper_kwh": m["e_chopper_kwh"],
        "bess_e_rated_mwh": cfg.bess_e_mwh, "bess_p_rated_mw": cfg.bess_max_c_rate * cfg.bess_e_mwh,
        "p_bess_peak_mw": m["p_bess_peak_mw"], "bess_peak_c_rate": m["bess_peak_c_rate"],
        "sc_e_rated_kwh": cfg.sc_e_kwh, "sc_p_rated_mw": cfg.sc_p_max_mw, "p_sc_peak_mw": m["p_sc_peak_mw"],
        "sizing_margin_bess": res[n]["margins"]["bess"],
        "sizing_margin_sc_energy": res[n]["margins"]["sc_energy"],
        "sizing_margin_sc_power": res[n]["margins"]["sc_power"],
        "sizing_margin_required": C.SIZING_MARGIN,
        "bess_soc_min_pct": m["bess_soc_min_pct"], "bess_soc_max_pct": m["bess_soc_max_pct"],
        "bess_soc_final_pct": m["bess_soc_final_pct"],
        "sc_soc_min_pct": m["sc_soc_min_pct"], "sc_soc_max_pct": m["sc_soc_max_pct"],
        "sc_soc_final_pct": m["sc_soc_final_pct"], "sc_soc_mean_pct": m["sc_soc_mean_pct"],
        "sst_ramp_max_mw_per_s": m["sst_ramp_max_mw_per_s"],
        "e_sst_kwh": m["e_sst_kwh"], "e_load_served_kwh": m["e_load_served_kwh"],
        "e_loss_bess_conv_kwh": m["e_loss_bess_conv_kwh"], "e_loss_bess_cell_kwh": m["e_loss_bess_cell_kwh"],
        "e_loss_sc_conv_kwh": m["e_loss_sc_conv_kwh"], "e_loss_sc_cell_kwh": m["e_loss_sc_cell_kwh"],
        "e_loss_conv_kwh": m["e_loss_bess_conv_kwh"] + m["e_loss_sc_conv_kwh"],
        "e_loss_cell_kwh": m["e_loss_bess_cell_kwh"] + m["e_loss_sc_cell_kwh"],
        "e_loss_hess_kwh": m["e_loss_hess_kwh"],
        # loss_adj: losses corrected to an equal end state (initial resting state, dE_stored = 0);
        # formula documented in smart_controller.metrics
        "e_loss_adj_hess_kwh": m["e_loss_adj_hess_kwh"],
        "e_cross_kwh": m["e_cross_kwh"],
        "e_bess_throughput_kwh": m["e_bess_throughput_kwh"], "e_sc_throughput_kwh": m["e_sc_throughput_kwh"],
        "energy_balance_rel_err": energy_balance_dict["max_rel_err"],
        "e_stored_initial_kwh": m["e_bess_stored_initial_kwh"] + m["e_sc_stored_initial_kwh"],
        "e_stored_final_kwh": m["e_bess_stored_final_kwh"] + m["e_sc_stored_final_kwh"],
        "delta_e_stored_kwh": m["delta_e_stored_kwh"],
        "delta_e_bess_stored_kwh": m["delta_e_bess_stored_kwh"],
        "delta_e_sc_stored_kwh": m["delta_e_sc_stored_kwh"],
    }
    row.update(results_io.efc_info(m["e_bess_throughput_kwh"] / C.KWH_PER_MWH, cfg.bess_e_mwh, dur_s))
    return row


def main(figs_only=False):
    os.makedirs(OUT, exist_ok=True)
    t_s, p_mw = generate(LoadProfileConfig())
    res = run_experiment2(t_s, p_mw, HessConfig())
    fig_controller_comparison(res, read_csv_rows("exp2_c1_vs_c2.csv"), os.path.join(OUT, "04_controller_comparison_power.png"))
    if figs_only:   # audited CSV/JSON are read, never rewritten
        fig_kpis(read_csv_rows("exp2_c1_vs_c2.csv"), os.path.join(OUT, "05_losses_and_sizing_savings.png"))
        return res
    dur_s = duration_s(t_s)
    rows = [_ctrl_row(res, n, dur_s) for n in ("C1", "C2")]
    results_io.write_csv("exp2_c1_vs_c2.csv", rows)
    fig_kpis(read_csv_rows("exp2_c1_vs_c2.csv"), os.path.join(OUT, "05_losses_and_sizing_savings.png"))
    summary = {n: _row_values(res, n) for n in res}
    for n, row in zip(res, rows):
        summary[n]["sizing_iterations"] = res[n]["iterations"]
        summary[n]["verify_iterations"] = res[n]["verify_iterations"]
        summary[n].update({k: row[k] for k in ("status", "status_reasons", "sizing_margin_bess",
                                               "sizing_margin_sc_energy", "sizing_margin_sc_power",
                                               "efc_year_100pct_duty", "lfp_life_years_100pct_duty",
                                               "efc_year_lf075", "lfp_life_years_lf075")})
    summary["profile"] = stats(p_mw)
    summary["rows"] = rows
    with open(os.path.join(OUT, "summary_exp2.json"), "w") as f:
        json.dump(summary, f, indent=2, default=float)
    print_table(res)
    print(f"\nCSV: {results_io.RESULTS}/exp2_c1_vs_c2.csv")
    return res


if __name__ == "__main__":
    main(figs_only="--figs-only" in sys.argv)
