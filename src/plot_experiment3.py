"""Exp #3 publication figures (06-08). Reads ONLY the audited results/exp3_*.csv and src/config.py.

Writes only outputs/06_tco_tau_sweep.png, outputs/07_dc_vs_ac_coupling.png,
outputs/08_tornado_sensitivity_breakeven.png. No physics or economics are recomputed here:
every plotted number is a CSV column (or a sum of CSV columns for the stack total, checked
against the CSV total column).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
import os
import re
import sys
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(ROOT, "outputs")

# ---- palette (same as run_experiment2.py) and style constants ------------------------------
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
C_BESS, C_SC, C_CROSS = "#f47230", "#00b894", "#d0021b"
CTRL_COL = {"C1": "#c2410c", "C2": "#257de0"}
C_LOW_PARAM, C_HIGH_PARAM = "#4c78a8", "#e0a21e"
LW = 1.6
LW_THIN = 0.9
FS_SMALL = 8
FS_NOTE = 8.5
DPI_PNG = 220
ALPHA_FILL = 0.9
HATCH_NOATTR = "xx"
PAD_FRAC = 0.04
INFEAS_Y_AXES = 0.03
YLIM_HEADROOM = 1.15
TABLE_WIDTH_RATIO = 1.15
LEGEND_ANCHOR_X, LEGEND_ANCHOR_Y = 0.17, 0.05
HATCH_BY_TAG = {"(a)": "////", "(b)": "\\\\\\\\"}

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": LW,
    "legend.frameon": False, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.axisbelow": True, "figure.dpi": 100,
    "savefig.dpi": DPI_PNG, "hatch.linewidth": LW_THIN,
})

UNIT_KW = "€/kW IT"
GAP_EUR_KW = C.SST_GAP_EXACT_EUR_PER_KW_IT
DUTY_ORDER = ("low", "base", "high")
DUTY_LS = {"low": ":", "base": "-", "high": "--"}

# stacked components: (csv column, label, colour); the residual credit is negative.
COMPONENTS = [
    ("capex_bess_cells_eur_per_kw_it", "CAPEX BESS cells", C_BESS),
    ("capex_bess_dcdc_eur_per_kw_it", "CAPEX BESS DC/DC", "#f9b98f"),
    ("capex_sc_cells_eur_per_kw_it", "CAPEX SC cells", C_SC),
    ("capex_sc_dcdc_eur_per_kw_it", "CAPEX SC DC/DC", "#8fe0cf"),
    ("pv_lfp_augmentation_eur_per_kw_it", "PV LFP augmentation", "#8c564b"),
    ("pv_sc_replacement_eur_per_kw_it", "PV SC replacement", "#0b6e5a"),
    ("pv_losses_opex_eur_per_kw_it", "PV losses OPEX", C_CROSS),
    ("pv_fixed_om_eur_per_kw_it", "PV fixed O&M", "#9aa5b1"),
    ("pv_residual_credit_eur_per_kw_it", "PV residual credit (negative)", "#555555"),
]
TOTAL_COL = "tco_total_eur_per_kw_it"
STACK_CHECK_TOL_EUR_PER_KW = 1e-6


def rd(name: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(RES, name))


def note_part(note: str, key: str) -> str:
    """Return the ';'-separated sentence of a CSV note that contains `key`."""
    for part in str(note).split(";"):
        if key in part:
            return part.strip()
    raise KeyError(key)


def wrap(text: str, width: int) -> str:
    return "\n".join(textwrap.wrap(text, width))


def save(fig, name: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    fig.savefig(path)
    plt.close(fig)
    print("wrote", path)


def rnds(v: float, nd: int = 1) -> str:
    r = rnd(v, nd)
    return r if r.startswith("-") else "+" + r


def rnd(v: float, nd: int = 1) -> str:
    """Round half up (decimal), one rule for every number shown on the figures."""
    q = Decimal(1).scaleb(-nd)
    return str(Decimal(repr(float(v))).quantize(q, rounding=ROUND_HALF_UP))


# ============================================================================================
# Figure 06 - TCO vs tau
# ============================================================================================
def sentence_with(note: str, key: str) -> str:
    for part in str(note).split(". "):
        if key in part:
            return part.strip().rstrip(".")
    raise KeyError(key)


def plot_tau_panel(ax, sub: pd.DataFrame, ctrl: str, comps: list, all_duties: bool) -> None:
    """One (regime, controller) panel: stacked Base breakdown + Low/Base/High totals + tau markers."""
    base_all = sub[sub.duty_case == "base"].sort_values("tau_s")
    base = base_all[base_all.status == "FEASIBLE"]
    bad = base_all[base_all.status != "FEASIBLE"]
    tau_s = base.tau_s.to_numpy()
    pos_vals = [base[c[0]].to_numpy() for c in comps if "residual" not in c[0]]
    pos = [c for c in comps if "residual" not in c[0]]
    ax.stackplot(tau_s, pos_vals, colors=[c[2] for c in pos], alpha=ALPHA_FILL, linewidth=0)
    stack_sum = np.sum(pos_vals, axis=0)
    for c in comps:
        if "residual" in c[0]:
            res = base[c[0]].to_numpy()
            ax.fill_between(tau_s, 0, res, color=c[2], alpha=ALPHA_FILL, linewidth=0)
            stack_sum = stack_sum + res
    assert np.max(np.abs(stack_sum - base[TOTAL_COL].to_numpy())) < STACK_CHECK_TOL_EUR_PER_KW
    min_txt = []
    for k, duty in enumerate(DUTY_ORDER):
        d = sub[(sub.duty_case == duty) & (sub.status == "FEASIBLE")].sort_values("tau_s")
        lw = LW * (1.5 if duty == "base" else 1.0)
        ax.plot(d.tau_s, d[TOTAL_COL], color=INK, ls=DUTY_LS[duty], lw=lw, zorder=5)
        ax.annotate(f"{duty.capitalize()} {rnd(d[TOTAL_COL].iloc[-1], 1)}",
                    (d.tau_s.iloc[-1], d[TOTAL_COL].iloc[-1]), xytext=(6, 0), textcoords="offset points",
                    ha="left", va="center", fontsize=FS_SMALL, color=INK, zorder=6, annotation_clip=False,
                    bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.5))
        dr = d[d.is_tau_decision_rule_2pct_flag == 1].iloc[0]
        gm = d[d.is_tau_global_min_flag == 1].iloc[0]
        if duty == "base" or all_duties:
            ax.plot([dr.tau_s], [dr[TOTAL_COL]], "o", ms=8, mfc="white", mec=CTRL_COL[ctrl], mew=2, zorder=7)
            ax.plot([gm.tau_s], [gm[TOTAL_COL]], "*", ms=13, mfc=INK, mec="white", zorder=8)
        if all_duties:
            tag = "grid edge" if gm.tau_global_min_status == "grid_edge" else "interior"
            min_txt.append(f"{duty.capitalize()} {gm.tau_s:g} s ({tag})")
    dr = base[base.is_tau_decision_rule_2pct_flag == 1].iloc[0]
    gm = base[base.is_tau_global_min_flag == 1].iloc[0]
    ax.axvline(dr.tau_s, color=CTRL_COL[ctrl], ls="--", lw=LW_THIN, zorder=4)
    ax.annotate(f"decision-rule τ = {dr.tau_s:g} s (Base)\n{rnd(dr[TOTAL_COL], 1)} {UNIT_KW}, "
                f"{rnd(dr.tco_above_min_pct, 1)} % above grid min",
                (dr.tau_s, dr[TOTAL_COL]), xytext=(-12, 48), textcoords="offset points", ha="right",
                va="bottom", fontsize=FS_NOTE, color=CTRL_COL[ctrl], fontweight="bold",
                bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.5),
                arrowprops=dict(arrowstyle="-", color=CTRL_COL[ctrl], lw=LW_THIN), zorder=9)
    if not all_duties:
        st = str(gm.tau_global_min_status).replace("_", " ")
        ax.annotate(f"grid min at τ = {gm.tau_s:g} s ({st})\nasymptotic, SC-dominated;\n"
                    f"{rnd(gm[TOTAL_COL], 1)} {UNIT_KW}; BESS {rnd(gm.bess_e_rated_mwh, 2)} MWh",
                    (gm.tau_s, gm[TOTAL_COL]), xytext=(-8, -50), textcoords="offset points", ha="right",
                    va="top", fontsize=FS_NOTE, color=INK, fontweight="bold",
                    arrowprops=dict(arrowstyle="-", color=INK, lw=LW_THIN), zorder=9,
                    bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.5))
    if all_duties:
        ax.set_ylim(top=ax.get_ylim()[1] * YLIM_HEADROOM)
        ax.text(0.5, 0.985, "★ min τ:  " + "  |  ".join(min_txt), transform=ax.transAxes, ha="center", va="top",
                fontsize=FS_NOTE, fontweight="bold", color=INK, bbox=dict(fc="white", ec=INK2, pad=3), zorder=10)
    # infeasible points (TCO blank in the CSV): crosses along the bottom, label from the status column
    seen = set()
    for r in bad.itertuples():
        ax.plot([r.tau_s], [INFEAS_Y_AXES], "x", ms=9, mew=2.2, color=C_CROSS, zorder=9,
                transform=ax.get_xaxis_transform(), clip_on=False)
        seen.add(r.status)
    if len(bad):
        ax.annotate(wrap(sorted(seen)[0].split(":")[0] + ")", 14),
                    (float(np.sqrt(bad.tau_s.min() * bad.tau_s.max())), INFEAS_Y_AXES), xycoords=ax.get_xaxis_transform(),
                    xytext=(0, 12), textcoords="offset points", ha="center", va="bottom",
                    fontsize=FS_SMALL, color=C_CROSS, fontweight="bold", zorder=9)
    ax.set_xscale("log")
    all_tau = sub.tau_s.unique()
    ax.set_xlim(all_tau.min(), all_tau.max())
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _p: f"{v:g}"))
    ax.xaxis.set_minor_formatter(mticker.NullFormatter())
    ax.set_xticks(sorted(all_tau))
    ax.tick_params(axis="x", labelsize=FS_SMALL - 1)
    ax.axhline(0, color=INK2, lw=LW_THIN)
    ax.set_xlabel("LPF time constant τ [s] (log scale)", labelpad=2)


def fig06() -> None:
    t1 = rd("exp3_tco_tau_sweep.csv")
    t2 = rd("exp3_tco_tau_sweep_0p1mws.csv")
    # components that are identically zero at Base in both regimes are dropped from the stack and stated in the footer
    comps, zero_names = [], []
    for c in COMPONENTS:
        peak = max(t[t.duty_case == "base"][c[0]].abs().max() for t in (t1, t2))
        if peak > 0:
            comps.append(c)
        else:
            zero_names.append(c[1])
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 12.4), sharey="row")
    fig.subplots_adjust(left=0.07, right=0.94, top=0.90, bottom=0.215, wspace=0.14, hspace=0.34)
    for row, (t, allduty) in enumerate(((t1, False), (t2, True))):
        reg = t.regime.iloc[0]
        ramp = t.sst_ramp_mw_per_s.iloc[0]
        for ax, ctrl in zip(axes[row], ("C1", "C2")):
            plot_tau_panel(ax, t[t.controller == ctrl], ctrl, comps, allduty)
            ax.set_title(f"Regime {row + 1} ({ramp:g} MW/s SST ramp) - {ctrl} "
                         + ("LPF split" if ctrl == "C1" else "Smart controller"), color=CTRL_COL[ctrl])
        axes[row][0].set_ylabel(f"15-year TCO, HESS basis [{UNIT_KW}]\n(stack = Base duty)")
    handles = [matplotlib.patches.Patch(fc=c[2], label=c[1]) for c in comps]
    fig.legend(handles=handles, loc="lower center", ncol=4, bbox_to_anchor=(0.5, 0.115), fontsize=FS_SMALL + 1,
               title="Stacked TCO components, Base duty", title_fontsize=FS_SMALL + 1)
    stress_txt = ", ".join(f"{d.capitalize()} = {t1[t1.duty_case == d].duty_stress_frac.iloc[0]:g}" for d in DUTY_ORDER)
    note1 = note_part(next(n for n in t1.note.dropna().unique() if "decision rule tau" in n), "decision rule tau")
    note2 = sentence_with(t2.note.dropna().iloc[0], "throttled")
    weak = sentence_with(t2.note.dropna().iloc[0], "weakest-supported")
    foot = (f"Honest reading: circles = decision-rule τ (smallest τ within {rnd(C.TAU_DECISION_TOL_FRAC * C.PCT, 0)} % of the grid min, "
            "NOT an optimum); stars = grid minimum. Regime 1: grid min sits at the grid edge (asymptotic, SC-dominated; "
            "the BESS shrinks to the 300 s-profile minimum). Regime 2: interior minima for most cases; crosses = INFEASIBLE "
            f"points (TCO blank in the CSV). CSV note R2: {note2}. {weak}. "
            f"{'; '.join(zero_names)} = 0 at Base (omitted from the stack). Lines = total TCO per duty ({stress_txt}). "
            f"CSV note R1: {note1}. Sources: results/exp3_tco_tau_sweep.csv, results/exp3_tco_tau_sweep_0p1mws.csv. "
            f"Horizon {C.HORIZON_YEARS} y, WACC {rnd(C.WACC * C.PCT, 0)} % real.")
    fig.text(0.07, 0.012, wrap(foot, 200), fontsize=FS_NOTE - 0.5, color=INK2, va="bottom")
    fig.suptitle("Exp #3 - 15-year HESS TCO versus LPF time constant τ, Regime 1 (0.5 MW/s) and Regime 2 (0.1 MW/s)",
                 x=0.07, ha="left", fontsize=13, fontweight="bold")
    save(fig, "06_tco_tau_sweep.png")



# ============================================================================================
# Figure 07 - DC vs AC coupling
# ============================================================================================
def fig07() -> None:
    d = rd("exp3_dc_vs_ac_tco.csv")
    dec = d[(d.record_type == "decomposition") & d.dc_reference.str.contains("tau_decision_rule_2pct")]
    steps = [("headline_coupling_effect", "1  Coupling effect\nAC → DC (C1)"),
             ("controller_effect", "2  + Controller\nC1 → C2"),
             ("tau_effect", "3  + τ\nτ → decision-rule τ"),
             ("total", "Total\nAC → DC C2")]
    row = {(r.comparison_role, r.duty_case): r for r in dec.itertuples()}
    cum_floor = 0.0
    fig = plt.figure(figsize=(14, 7.4))
    gs = fig.add_gridspec(1, 2, width_ratios=[2.3, 1], left=0.06, right=0.985, top=0.86, bottom=0.2,
                          wspace=0.2)
    ax = fig.add_subplot(gs[0])
    ax_gb = fig.add_subplot(gs[1])
    x_pos = np.arange(len(steps) + 1)
    for i, (role, lbl) in enumerate(steps):
        b, lo, hi = (row[(role, k)] for k in ("base", "low", "high"))
        val = b.saving_dc_vs_ac_eur_per_kw_it
        is_total = role == "total"
        floor = 0.0 if is_total else cum_floor
        if role == "headline_coupling_effect":
            kw = dict(color=C_SC, hatch=None, edgecolor=INK)
        elif is_total:
            kw = dict(color=INK2, hatch=None, edgecolor=INK)
        else:
            kw = dict(color="#d9d9d9", hatch=HATCH_NOATTR, edgecolor=INK2)
        ax.bar(i, val, bottom=floor, width=0.62, lw=LW_THIN, **kw, zorder=3)
        err_lo = val - lo.saving_dc_vs_ac_eur_per_kw_it
        err_hi = hi.saving_dc_vs_ac_eur_per_kw_it - val
        top = floor + val
        ax.errorbar(i, top, yerr=[[err_lo], [err_hi]], color=INK, capsize=4, lw=LW_THIN, zorder=6)
        ax.annotate(f"{rnd(val, 1)} {UNIT_KW}\n= {rnd(b.sst_gap_coverage_pct, 1)} % of gap\n"
                    f"(Low {rnd(lo.saving_dc_vs_ac_eur_per_kw_it, 1)} / High {rnd(hi.saving_dc_vs_ac_eur_per_kw_it, 1)})",
                    (i, top + err_hi), xytext=(0, 5), textcoords="offset points", ha="center",
                    va="bottom", fontsize=FS_NOTE, fontweight="bold", color=INK)
        if not is_total:
            cum_floor += val
    # Static baseline gap (to scale)
    gap_pos = len(steps)
    gap_abs = abs(GAP_EUR_KW)
    ax.bar(gap_pos, gap_abs, width=0.8, color="white", edgecolor=INK, lw=LW, ls="--", zorder=3)
    ax.annotate(f"Static baseline\nSST gap\n{GAP_EUR_KW:.3f}\n{UNIT_KW}\n(NPV C − B,\nto scale)",
                (gap_pos, gap_abs / 2), ha="center", va="center", fontsize=FS_SMALL, color=INK,
                bbox=dict(fc="white", ec="none", pad=2), zorder=5)
    ax.set_xticks(list(range(len(steps))) + [gap_pos])
    ax.set_xticklabels([s[1] for s in steps] + ["SST gap\n(reference)"], fontsize=FS_SMALL + 0.5)
    ax.set_ylabel(f"Saving of DC-coupled HESS vs AC-coupled HESS [{UNIT_KW}]")
    ax.set_ylim(0, gap_abs * (1 + 2 * PAD_FRAC))
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.set_title(f"A  Additive decomposition, Base duty (whiskers: Low / High duty); "
                 f"{C.V_DC_NOM_V:g} V DC vs {C.V_MV_AC_KV:g} kV AC", fontsize=10.5)
    # AC banner texts from CSV notes
    hdr = d[(d.comparison_role == "headline_coupling_effect") & (d.record_type == "dc_vs_ac")].iloc[0]
    lower_bound = note_part(hdr.note, "lower bound")
    feas = note_part(hdr.note, "AC-coupled storage is only FEASIBLE")
    ax.text(0.015, 0.97, "AC = LOWER BOUND on its cost", transform=ax.transAxes, fontsize=10.5,
            fontweight="bold", color=C_CROSS, va="top")
    ax.text(0.015, 0.915, wrap(lower_bound.replace("lower bound: ", "")[0].upper() + lower_bound.replace("lower bound: ", "")[1:], 62),
            transform=ax.transAxes, fontsize=FS_NOTE, color=C_CROSS, va="top")
    ax.text(0.015, 0.83, wrap("Feasibility: " + feas, 62), transform=ax.transAxes,
            fontsize=FS_NOTE, color=INK2, va="top")
    ax.text(0.015, 0.735, wrap("Hatched bars (2, 3): not attributable to the coupling; only bar 1 is the "
                               "coupling effect. Whiskers = Low / High duty cases.", 62),
            transform=ax.transAxes, fontsize=FS_NOTE, color=INK2, va="top")

    # ---- Panel B: GB200 benchmark ----
    g = d[d.record_type == "gb200_benchmark"].set_index("duty_case").loc[list(DUTY_ORDER)]
    shares = [float(re.search(r"training share ([0-9.]+)", n).group(1)) for n in g.note]
    xs = np.arange(len(DUTY_ORDER))
    w = 0.36
    ax_gb.bar(xs - w / 2, g.gb200_pv_eur_per_kw_it, w, color="#b8b8b8", edgecolor=INK2, lw=LW_THIN,
              label="GB200 software smoothing (PV)", zorder=3)
    ax_gb.bar(xs + w / 2, g.hess_tco_dc_eur_per_kw_it, w, color=CTRL_COL["C2"], edgecolor=INK2, lw=LW_THIN,
              label="HESS C2 TCO at decision-rule τ", zorder=3)
    ymax = g.gb200_pv_eur_per_kw_it.max()
    for i, r in enumerate(g.itertuples()):
        ax_gb.annotate(f"{rnd(r.gb200_pv_eur_per_kw_it, 0)}", (i - w / 2, r.gb200_pv_eur_per_kw_it),
                       xytext=(0, 3), textcoords="offset points", ha="center", fontsize=FS_SMALL)
        ax_gb.annotate(f"{rnd(r.hess_tco_dc_eur_per_kw_it, 1)}", (i + w / 2, r.hess_tco_dc_eur_per_kw_it),
                       xytext=(0, 3), textcoords="offset points", ha="center", fontsize=FS_SMALL,
                       color=CTRL_COL["C2"])
    ax_gb.set_xticks(xs)
    ax_gb.set_xticklabels([f"{k.capitalize()}\n(duty {g.loc[k, 'duty_stress_frac']:g},\ntraining {sh * C.PCT:g} %)"
                           for k, sh in zip(DUTY_ORDER, shares)],
                          fontsize=FS_SMALL + 0.5)
    ax_gb.set_ylim(0, ymax * (1 + 3 * PAD_FRAC))
    ax_gb.set_ylabel(f"15-year cost [{UNIT_KW}]")
    ax_gb.xaxis.grid(False)
    ax_gb.legend(loc="upper left", fontsize=FS_SMALL)
    ax_gb.set_title(f"B  GB200 smoothing benchmark\n({C.GB200_SMOOTHING_ENERGY_OVERHEAD_FRAC * C.PCT:g} % "
                    f"energy overhead)", fontsize=10.5)
    scope = note_part(g.note.iloc[0], "software smoothing")
    ax_gb.text(0.02, 0.74, wrap(f"DIFFERENT SCOPE: {scope}. Overhead applies to the training share "
                                f"of IT energy (per duty case, see x labels).", 38),
               transform=ax_gb.transAxes, fontsize=FS_SMALL, color=C_CROSS, va="top")
    foot = ("Sources: results/exp3_dc_vs_ac_tco.csv (decomposition rows at DC-C2@decision-rule τ; gb200_benchmark rows). "
            "Absolute comparison-basis TCO columns of the AC/DC rows are NOT plotted (comparison basis only, not HESS TCO). "
            f"Decision-rule τ = smallest τ within {C.TAU_DECISION_TOL_FRAC * C.PCT:g} % of grid min, not an optimum. "
            f"{note_part(dec.note.iloc[0], 'BESS ')}. Loss-basis caveat (CSV): "
            f"{sentence_with(dec.note.iloc[0], 'AC loss basis')}.")
    fig.text(0.06, 0.02, wrap(foot, 165), fontsize=FS_NOTE, color=INK2, va="bottom")
    fig.suptitle(f"Exp #3 - DC-coupled {C.V_DC_NOM_V:g} V vs AC-coupled {C.V_MV_AC_KV:g} kV HESS, "
                 "and the static baseline SST gap", x=0.06, ha="left", fontsize=13, fontweight="bold")
    save(fig, "07_dc_vs_ac_coupling.png")


# ============================================================================================
# Figure 08 - tornado + breakeven
# ============================================================================================
def short_label(p: str) -> tuple[str, bool]:
    if p.startswith("BOUNDING"):
        tag = p.split(":")[0].replace("BOUNDING ", "bounding ")
        body = p.split(":", 1)[1].split("(")[0].strip()
        return f"{tag}: {body}", True
    return p.split(" (")[0], False


def nf(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:.4g}"


def tornado(ax, sub: pd.DataFrame, title: str, show_labels_left: bool = True) -> float:
    s = sub[sub.swing_eur_per_kw_it > 0].sort_values("swing_eur_per_kw_it", ascending=True)
    zero = sub[sub.swing_eur_per_kw_it <= 0]
    y = np.arange(len(s))
    for yi, r in zip(y, s.itertuples()):
        lbl, bound = short_label(r.parameter)
        hatch = next(h for k, h in HATCH_BY_TAG.items() if k in r.parameter.split(":")[0]) if bound else None
        for dlt, col in ((r.delta_low_eur_per_kw_it, C_LOW_PARAM), (r.delta_high_eur_per_kw_it, C_HIGH_PARAM)):
            if dlt != 0:
                ax.barh(yi, dlt, color=col, hatch=hatch, edgecolor=INK if bound else "white",
                        lw=LW_THIN, height=0.62, zorder=3)
        ext = max(r.delta_low_eur_per_kw_it, r.delta_high_eur_per_kw_it, 0)
        neg = min(r.delta_low_eur_per_kw_it, r.delta_high_eur_per_kw_it, 0)
        right = abs(ext) >= abs(neg)
        xt = ext if right else neg
        ax.annotate(f"{rnds(r.delta_low_eur_per_kw_it, 1)} | {rnds(r.delta_high_eur_per_kw_it, 1)}",
                    (xt, yi), xytext=(4 if right else -4, 0), textcoords="offset points",
                    ha="left" if right else "right", va="center", fontsize=FS_SMALL - 0.5, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels([wrap(short_label(p)[0], 34) for p in s.parameter], fontsize=FS_SMALL)
    ax.axvline(0, color=INK, lw=LW_THIN, zorder=4)
    ax.yaxis.grid(False)
    lo_x, hi_x = ax.get_xlim()
    span = hi_x - lo_x
    ax.set_xlim(lo_x - 0.22 * span, hi_x + 0.12 * span)
    ax.set_xlabel(f"Δ metric vs Base [{UNIT_KW}]   (labels: low | high parameter value)", fontsize=FS_SMALL + 1)
    base_v = sub.metric_base_eur_per_kw_it.iloc[0]
    ax.set_title(f"{title}\nBase = {rnd(base_v, 1)} {UNIT_KW}", fontsize=10)
    for lbl in ax.get_yticklabels():
        if lbl.get_text().startswith("bounding"):
            lbl.set_fontstyle("italic")
    if len(zero):
        ax.text(1.0, -0.115, wrap("Zero swing: " + "; ".join(short_label(p)[0] for p in zero.parameter), 70),
                transform=ax.transAxes, fontsize=FS_SMALL - 1, color=INK2, ha="right", va="top")
    return base_v


def fig08() -> None:
    tn = rd("exp3_tornado_sensitivity.csv")
    tn = tn[tn.tau_rule == "decision_rule_2pct"]
    be = rd("exp3_breakeven.csv")
    be = be[be.tau_rule == "decision_rule_2pct"]
    m_c2 = "tco_dc_c2_at_selected_tau_eur_per_kw_it"
    m_ac1 = "delta_tco_ac_minus_dc_c1_tau5_eur_per_kw_it"
    m_c2c1 = "delta_tco_c2_minus_c1_each_at_selected_tau_eur_per_kw_it"
    fig = plt.figure(figsize=(16, 13.5))
    gs = fig.add_gridspec(2, 2, left=0.17, right=0.985, top=0.93, bottom=0.17, hspace=0.38, wspace=0.62,
                          height_ratios=[1.15, 1], width_ratios=[1, TABLE_WIDTH_RATIO])
    axa = fig.add_subplot(gs[0, 0])
    axb = fig.add_subplot(gs[0, 1])
    axc = fig.add_subplot(gs[1, 0])
    axt = fig.add_subplot(gs[1, 1])
    tornado(axa, tn[tn.metric == m_c2], "A  C2 HESS TCO at decision-rule τ (primary metric)")
    tornado(axb, tn[tn.metric == m_ac1], "B  AC − DC-C1 at τ = LPF 5 s (headline coupling effect)")
    tornado(axc, tn[tn.metric == m_c2c1], "C  TCO(C2) − TCO(C1), each at its decision-rule τ (negative = C2 better)")
    # legend for the tornado colours / hatches
    from matplotlib.patches import Patch
    bnd = sorted(p for p in tn.parameter.unique() if p.startswith("BOUNDING"))
    leg = [Patch(fc=C_LOW_PARAM, label="low parameter value"), Patch(fc=C_HIGH_PARAM, label="high parameter value")]
    for p in bnd:
        leg.append(Patch(fc="white", ec=INK, hatch=next(h for k, h in HATCH_BY_TAG.items() if k in p.split(":")[0]),
                         label=p.split(":")[0].replace("BOUNDING ", "bounding ") + " (hatched)"))
    fig.legend(handles=leg, loc="lower left", bbox_to_anchor=(LEGEND_ANCHOR_X, LEGEND_ANCHOR_Y), fontsize=FS_SMALL, ncol=4,
               title="Bars (low / high = numeric parameter value, not favourability)", title_fontsize=FS_SMALL,
               alignment="left")
    bound_txt = "   ".join(wrap(p, 120) for p in bnd)
    # breakeven table
    axt.axis("off")
    axt.grid(False)
    axt.set_title("D  Breakeven / switching values\n(results/exp3_breakeven.csv, decision-rule τ)", fontsize=10,
                  loc="left")
    pick = [("BE6a", "base"), ("BE6b", "base"), ("BE7", "base"), ("BE1", "base"),
            ("BE1", "sc_calendar_life_only"), ("BE1", "with_residual_credit"), ("BE10", "base"), ("BE12", "base")]
    y0, dy = 0.93, 0.107
    axt.text(0.0, y0 + 0.01, "Question", fontsize=FS_SMALL, fontweight="bold", transform=axt.transAxes, va="bottom")
    axt.text(0.60, y0 + 0.01, "Base → switch value", fontsize=FS_SMALL, fontweight="bold", transform=axt.transAxes,
             va="bottom")
    for i, (bid, case) in enumerate(pick):
        r = be[(be.breakeven_id == bid) & (be.sensitivity_case == case)].iloc[0]
        desc = r.description
        if case != "base":
            desc += f"  [{case.replace('_', ' ')}]"
        yy = y0 - i * dy
        pct_unit = r.param_unit in ("1",) and bid == "BE7"
        if pd.isna(r.switch_value_in_unit):
            res = f"{r.status}"
            col = INK2
            res_txt = wrap(f"base {nf(r.base_value_in_unit)} → {res}", 34)
        else:
            sv = r.switch_value_in_unit
            if bid == "BE7":
                res_txt = (f"base {r.base_value_in_unit * C.PCT:g} % → {rnd(sv * C.PCT, 2)} %\n"
                           f"(energy overhead)")
            else:
                res_txt = f"base {nf(r.base_value_in_unit)} → {nf(sv)} {r.param_unit}"
            col = C_CROSS if bid != "BE12" else INK
            res_txt = wrap(res_txt, 34)
        axt.text(0.0, yy, wrap(f"{bid}: {desc}", 46), fontsize=FS_SMALL - 0.5, transform=axt.transAxes, va="top")
        axt.text(0.60, yy, res_txt, fontsize=FS_SMALL, transform=axt.transAxes, va="top", color=col,
                 fontweight="bold" if not pd.isna(r.switch_value_in_unit) else "normal")
        axt.plot([0, 1], [yy + 0.012, yy + 0.012], color=GRID, lw=LW_THIN, transform=axt.transAxes, clip_on=False)
    cav = note_part(be[be.breakeven_id == "BE6b"].note.iloc[0], "lower bound")
    axt.text(0.0, y0 - len(pick) * dy - 0.01,
             wrap(f"AC rows: {cav}. BE6a/BE6b value = AC-coupled total [€/kW] at which DC stops beating AC.", 80),
             fontsize=FS_SMALL - 0.5, color=INK2, transform=axt.transAxes, va="top")
    foot = (f"Sources: results/exp3_tornado_sensitivity.csv, results/exp3_breakeven.csv. Tornado at decision-rule τ "
            f"(smallest τ within {C.TAU_DECISION_TOL_FRAC * C.PCT:g} % of grid min, not an optimum). "
            f"{note_part(tn.note.iloc[0], 'BESS ')}.")
    fig.text(0.17, 0.005, wrap(foot + " " + bound_txt, 190), fontsize=FS_SMALL, color=INK2, va="bottom")
    fig.suptitle("Exp #3 - sensitivity (tornado, sorted by swing) and breakeven values", x=0.17, ha="left",
                 fontsize=13, fontweight="bold")
    save(fig, "08_tornado_sensitivity_breakeven.png")


if __name__ == "__main__":
    fig06()
    fig07()
    fig08()
