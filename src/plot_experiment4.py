"""Exp #4 publication figures (09-11). Reads ONLY the audited results/exp4_*.csv and src/config.py.

Writes only outputs/09_ramp_rate_and_workloads.png, outputs/10_resilience_n1_checkpoints.png,
outputs/11_dual_use_sst_bridge.png. No physics or economics are recomputed: every plotted number is a
CSV column / config constant. Style, palette and rounding mirror src/plot_experiment3.py.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
import os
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

# ---- palette / style (identical to plot_experiment3.py) ------------------------------------
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
C_BESS, C_SC, C_CROSS = "#f47230", "#00b894", "#d0021b"
CTRL_COL = {"C1": "#c2410c", "C2": "#257de0"}
C_LOW_PARAM, C_HIGH_PARAM = "#4c78a8", "#e0a21e"
LW, LW_THIN = 1.6, 0.9
FS_SMALL, FS_NOTE = 8, 8.5
DPI_PNG = 220
UNIT_KW = "€/kW IT"
GAP_EUR_KW = C.SST_GAP_EXACT_EUR_PER_KW_IT
OK_COL, FAIL_COL = "#cfeee6", "#f6c9c9"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": LW,
    "legend.frameon": False, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.axisbelow": True, "figure.dpi": 100,
    "savefig.dpi": DPI_PNG, "hatch.linewidth": LW_THIN,
})


def rd(name: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(RES, name))


def rnd(v: float, nd: int = 1) -> str:
    q = Decimal(1).scaleb(-nd)
    return str(Decimal(repr(float(v))).quantize(q, rounding=ROUND_HALF_UP))


def wrap(text: str, width: int) -> str:
    return "\n".join(textwrap.wrap(text, width))


def save(fig, name: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    fig.savefig(path)
    plt.close(fig)
    print("wrote", path)


def gfmt(v: float) -> str:
    return f"{v:g}"


# ============================================================================================
# Figure 09 - ramp-rate sweep and workloads
# ============================================================================================
def fig09() -> None:
    sw = rd("exp4_ramp_rate_sweep.csv")
    wl = rd("exp4_workloads.csv")
    tco = rd("exp4_ramp_workload_tco.csv")
    a = tco[(tco.experiment == "4A_ramp") & (tco.sens_case == "base")]
    ramps = sorted(a.ramp_mw_per_s.unique())
    tau_grid = sorted(a.tau_s.unique())
    edge_taus = set(tau_grid[-2:])          # top two grid values: tau* there is a bound, not an optimum
    star = a[a.is_tau_star_decision_flag == 1]
    # the infeasible grid points come from the sweep CSV status column (no TCO exists for them)
    bad = sw[sw.status.str.startswith("INFEASIBLE")]
    assert a[a.status != "FEASIBLE"].tco_eur_per_kw_it.isna().all()

    fig = plt.figure(figsize=(16, 11.4))
    gs = fig.add_gridspec(2, 6, left=0.06, right=0.985, top=0.92, bottom=0.17, wspace=1.0, hspace=0.36)
    ax_a = fig.add_subplot(gs[0, 0:2])
    ax_b = fig.add_subplot(gs[0, 2:4])
    ax_c = fig.add_subplot(gs[0, 4:6])
    ax_d = fig.add_subplot(gs[1, 0:3])
    ax_e = fig.add_subplot(gs[1, 3:6])

    def xaxis_ramp(ax):
        ax.set_xscale("log")
        ax.set_xticks(ramps)
        ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _p: gfmt(v)))
        ax.xaxis.set_minor_formatter(mticker.NullFormatter())
        ax.set_xlim(min(ramps) / 1.35, max(ramps) * 1.35)
        ax.set_xlabel("Grid ramp limit [MW/s] (log scale)")

    # ---- (a) tau* TCO ----
    for ctrl in ("C1", "C2"):
        s = star[star.controller == ctrl].sort_values("ramp_mw_per_s")
        ax_a.plot(s.ramp_mw_per_s, s.tco_eur_per_kw_it, "-", color=CTRL_COL[ctrl], zorder=4,
                  label=f"{ctrl} " + ("LPF split" if ctrl == "C1" else "Smart controller"))
        for r in s.itertuples():
            edge = (ctrl == "C1") and (r.tau_s in edge_taus)
            ax_a.plot([r.ramp_mw_per_s], [r.tco_eur_per_kw_it], "s" if edge else "o", ms=8,
                      mfc="white" if edge else CTRL_COL[ctrl], mec=CTRL_COL[ctrl], mew=2, zorder=6)
        # direct labels: C1 above, C2 below (values nearly equal at several ramps)
        for r in s.itertuples():
            edge = (ctrl == "C1") and (r.tau_s in edge_taus)
            dy = 11 if ctrl == "C1" else -12
            ax_a.annotate(f"{rnd(r.tco_eur_per_kw_it, 1)}\nτ*={gfmt(r.tau_s)} s" + ("*" if edge else ""),
                          (r.ramp_mw_per_s, r.tco_eur_per_kw_it), xytext=(0, dy), textcoords="offset points",
                          ha="center", va="bottom" if dy > 0 else "top", fontsize=FS_SMALL - 0.5,
                          color=CTRL_COL[ctrl], fontweight="bold",
                          bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.5), zorder=7)
    # infeasible grid points: hollow crosses at the bottom, one per infeasible tau (never a TCO value)
    for ramp in ramps:
        n = len(bad[(bad.ramp_mw_per_s == ramp)])
        for k in range(n):
            ax_a.plot([ramp], [0.03 + 0.045 * k], "X", ms=8, mfc="white", mec=CTRL_COL["C2"], mew=1.6,
                      transform=ax_a.get_xaxis_transform(), clip_on=False, zorder=8)
    ax_a.plot([], [], "X", ms=8, mfc="white", mec=CTRL_COL["C2"], mew=1.6, ls="none",
              label="INFEASIBLE C2 grid point (one × per τ;\nno TCO plotted)")
    ax_a.plot([], [], "s", ms=8, mfc="white", mec=CTRL_COL["C1"], mew=2, ls="none",
              label=f"C1 τ* = {gfmt(tau_grid[-2])}/{gfmt(tau_grid[-1])} s (grid edge, *): bound")
    xaxis_ramp(ax_a)
    ax_a.set_ylim(0, star.tco_eur_per_kw_it.max() * 1.75)
    ax_a.set_ylabel(f"15-year TCO at τ*, HESS basis [{UNIT_KW}]")
    ax_a.legend(loc="upper right", fontsize=FS_SMALL - 0.5)
    ax_a.set_title("(a) TCO at decision-rule τ* vs grid ramp")

    # ---- (b) BESS energy, (c) SC energy at tau* ----
    for ax, col, unit, ttl, nd in ((ax_b, "bess_e_rated_mwh", "MWh", "(b) BESS E_rated at τ*", 2),
                                   (ax_c, "sc_e_rated_kwh", "kWh", "(c) SC E_rated at τ*", 1)):
        for ctrl in ("C1", "C2"):
            s = star[star.controller == ctrl].sort_values("ramp_mw_per_s")
            ax.plot(s.ramp_mw_per_s, s[col], "o-", color=CTRL_COL[ctrl], ms=7, label=ctrl, zorder=4)
            for r in s.itertuples():
                dy = 8 if ctrl == "C1" else -9
                other = star[(star.controller != ctrl) & (star.ramp_mw_per_s == r.ramp_mw_per_s)][col].iloc[0]
                up = r._asdict()[col] >= other
                ax.annotate(rnd(r._asdict()[col], nd), (r.ramp_mw_per_s, r._asdict()[col]),
                            xytext=(0, 8 if up else -9), textcoords="offset points", ha="center",
                            va="bottom" if up else "top", fontsize=FS_SMALL - 0.5, color=CTRL_COL[ctrl],
                            fontweight="bold", bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.4), zorder=7)
        xaxis_ramp(ax)
        ax.set_ylim(0, star[col].max() * 1.22)
        ax.set_ylabel(f"E_rated [{unit}]")
        ax.set_title(ttl)
        ax.legend(loc="upper right", fontsize=FS_SMALL)

    # ---- (d) workload load statistics (one 300 s period) ----
    prof_order = ["sync_training_baseline", "async_4x5mw", "inference"]
    prof_lbl = {"sync_training_baseline": "Sync training\nbaseline", "async_4x5mw": "Async 4 × 5 MW\nclusters",
                "inference": "Inference"}
    st = wl[(wl.controller == "C1") & (wl.tau_s == wl.tau_s.min())].set_index("profile")
    p_it = float(st.p_it_mw.iloc[0])
    per = float(st.profile_duration_s.iloc[0])
    for i, p in enumerate(prof_order):
        r = st.loc[p]
        ax_d.bar(i, r.p_load_peak_mw - r.p_load_min_mw, bottom=r.p_load_min_mw, width=0.5, color="#d9d9d9",
                 edgecolor=INK2, lw=LW_THIN, zorder=3)
        ax_d.plot([i - 0.25, i + 0.25], [r.p_load_mean_mw] * 2, color=INK, lw=2.4, zorder=5)
        ax_d.errorbar(i, r.p_load_mean_mw, yerr=r.p_load_std_mw, color=C_BESS, capsize=5, lw=1.6, zorder=6)
        ax_d.annotate(f"peak {rnd(r.p_load_peak_mw, 1)} MW\nmean {rnd(r.p_load_mean_mw, 1)} MW\n"
                      f"min {rnd(r.p_load_min_mw, 1)} MW", (i + 0.29, (r.p_load_peak_mw + r.p_load_min_mw) / 2),
                      va="center", fontsize=FS_SMALL, color=INK, linespacing=1.5)
        ax_d.annotate(f"swing {rnd(r.p_load_swing_mw, 1)} MW; σ {rnd(r.p_load_std_mw, 2)} MW\n"
                      f"max 1 s ramp {rnd(r.p_load_ramp_1s_max_mw_per_s, 1)} MW/s",
                      (i, r.p_load_peak_mw), xytext=(0, 24), textcoords="offset points", ha="center", va="bottom",
                      fontsize=FS_SMALL, color=INK2)
    ax_d.axhline(p_it, color=C_CROSS, ls="--", lw=LW_THIN)
    ax_d.annotate(f"P_IT = {gfmt(p_it)} MW", (-0.45, p_it), xytext=(0, 3), textcoords="offset points",
                  fontsize=FS_SMALL, color=C_CROSS, va="bottom")
    ax_d.set_xticks(range(3))
    ax_d.set_xticklabels([prof_lbl[p] for p in prof_order], fontsize=FS_SMALL + 0.5)
    ax_d.set_xlim(-0.5, 2.95)
    ax_d.set_ylim(0, p_it * 1.28)
    ax_d.xaxis.grid(False)
    ax_d.set_ylabel(f"Facility load P_load over one {per:.0f} s period [MW]")
    ax_d.set_title(f"(d) Workload profiles: min-peak bar, mean (black), ±σ (orange)")

    # ---- (e) tau* TCO per workload, C1 vs C2, + reconstructed duty mix ----
    b = tco[(tco.experiment.isin(["4B_profile", "4B_mix"])) & (tco.sens_case == "base")
            & (tco.is_tau_star_decision_flag == 1)]
    groups = prof_order + ["exp3_duty_mix_low", "exp3_duty_mix_base", "exp3_duty_mix_high"]
    glbl = [prof_lbl[g] for g in prof_order] + [f"Duty mix\n{k} (reconst.)" for k in ("Low", "Base", "High")]
    cost = tco[(tco.experiment == "4B_profile") & (tco.sens_case.isin(["cost_low", "cost_high"]))]
    w = 0.36
    tops = {}
    ymaxe = [b.tco_eur_per_kw_it.max()]
    for gi, g in enumerate(groups):
        for off, ctrl in ((-w / 2, "C1"), (w / 2, "C2")):
            r = b[(b.group_id == g) & (b.controller == ctrl)].iloc[0]
            mix = g.startswith("exp3_duty_mix")
            ax_e.bar(gi + off, r.tco_eur_per_kw_it, w, color=CTRL_COL[ctrl], edgecolor=INK2, lw=LW_THIN,
                     hatch="////" if mix else None, alpha=0.9, zorder=3, label=ctrl if gi == 0 else None)
            top = r.tco_eur_per_kw_it
            if not mix:
                cc = cost[(cost.group_id == g) & (cost.controller == ctrl) & (cost.tau_s == r.tau_s)]
                lo = cc[cc.sens_case == "cost_low"].tco_eur_per_kw_it.iloc[0]
                hi = cc[cc.sens_case == "cost_high"].tco_eur_per_kw_it.iloc[0]
                ax_e.errorbar(gi + off, top, yerr=[[top - lo], [hi - top]], color=INK, capsize=3, lw=LW_THIN, zorder=6)
                top = hi
                ymaxe.append(hi)
            ax_e.annotate(rnd(r.tco_eur_per_kw_it, 1), (gi + off, top), xytext=(0, 3), textcoords="offset points",
                          ha="center", va="bottom", fontsize=FS_SMALL, color=CTRL_COL[ctrl], fontweight="bold")
            tops[(g, ctrl)] = r.tau_s
    ax_e.axvline(2.5, color=INK2, lw=LW_THIN, ls=":")
    ax_e.set_xticks(range(len(groups)))
    tau_lbl = [f"\nτ* C1/C2:\n{gfmt(tops[(g, 'C1')])}{'*' if tops[(g, 'C1')] in edge_taus else ''} / {gfmt(tops[(g, 'C2')])} s"
               for g in groups]
    ax_e.set_xticklabels([a + t for a, t in zip(glbl, tau_lbl)], fontsize=FS_SMALL)
    ax_e.set_ylim(0, max(ymaxe) * 1.3)
    ax_e.xaxis.grid(False)
    ax_e.set_ylabel(f"15-year TCO at τ*, HESS basis [{UNIT_KW}]")
    ax_e.set_title("(e) TCO per workload at 0.5 MW/s (profiles priced at 100 % of year)", fontsize=10.5)
    ax_e.legend(loc="upper right", fontsize=FS_SMALL, ncol=2,
                handles=[matplotlib.patches.Patch(fc=CTRL_COL["C1"], label="C1"),
                         matplotlib.patches.Patch(fc=CTRL_COL["C2"], label="C2"),
                         matplotlib.patches.Patch(fc="white", ec=INK2, hatch="////", label="reconstructed mix"),
                         matplotlib.lines.Line2D([], [], color=INK, lw=LW_THIN, marker="_", label="whiskers: cost Low / High")])

    ramp_txt = f"{gfmt(min(ramps))}-{gfmt(max(ramps))}"
    cmin, cmax = star.tco_eur_per_kw_it.min(), star.tco_eur_per_kw_it.max()
    foot = ("Reading: τ* = decision-rule τ (smallest τ within the 2 % tolerance of the grid minimum), NOT an optimum. "
            f"Hollow × = INFEASIBLE grid points (TCO blank in the CSV): INFEASIBLE = not sizable by the frozen periodic sizing "
            "rule, not 'no design exists'. "
            f"C1 τ* at the grid edge ({gfmt(tau_grid[-2])}/{gfmt(tau_grid[-1])} s) is a bound: * / squares mark it, the true "
            "minimum lies beyond the sweep. Workload bars (e): each profile is priced as if it ran 100 % of the year "
            "(duty factor 1.0, upper bound for the TCO of that profile); the duty mix is the Exp #3 Low/Base/High mix "
            "reconstructed from the simulated profiles (weights = share × stress, ratings = max over profiles). "
            f"Mix points where a component profile is INFEASIBLE are not plotted. Ramp grid {ramp_txt} MW/s; C_dc = "
            f"{gfmt(float(sw.c_dc_f.iloc[0]))} F; P_IT = {gfmt(p_it)} MW; horizon {C.HORIZON_YEARS} y, WACC "
            f"{rnd(C.WACC * C.PCT, 0)} % real. Sources: results/exp4_ramp_rate_sweep.csv, results/exp4_workloads.csv, "
            "results/exp4_ramp_workload_tco.csv (Base case).")
    fig.text(0.06, 0.012, wrap(foot, 215), fontsize=FS_NOTE - 0.5, color=INK2, va="bottom")
    fig.suptitle("Exp #4A/4B - TCO, sizing and workloads versus grid ramp limit (0.1-2.0 MW/s), "
                 "C1 vs C2", x=0.06, ha="left", fontsize=13, fontweight="bold")
    save(fig, "09_ramp_rate_and_workloads.png")


# ============================================================================================
# Figure 10 - resilience (N-1 / N+1 / back-to-back checkpoints)
# ============================================================================================
STATE_LBL = {"intact": "Intact", "n1_one_string_lost": "N-1 (string lost)",
             "n_plus1_spare_installed_one_string_lost": "N+1 (full spare)",
             "n_plus1_min_extra_b2b_only_one_string_lost": "N+1 (min extra, b2b)",
             "n_plus1_min_extra_b2b_and_base_profile_one_string_lost": "N+1 (min extra, b2b+base)"}
SCEN_ORDER = ["base_profile", "b2b_drops", "b2b_mixed"]


def short_reason(r) -> str:
    s = str(r.status_reasons) if isinstance(r.status_reasons, str) else str(r.status)
    if "UVP" in s:
        return "UVLO"
    if "chopper" in s:
        return "chopper"
    return "fail"


def fig10() -> None:
    n = rd("exp4_resilience_n1.csv")
    ts = rd("exp4_resilience_timeseries.csv")
    cap = rd("exp4_resilience_nplus1_capex.csv")
    designs = list(dict.fromkeys(n.design_id))
    dlbl = {d: d.split("_")[0] + " " + f"(C2, τ={n[n.design_id == d].tau_s.iloc[0]:g} s, "
            f"{n[n.design_id == d].sst_ramp_mw_per_s.iloc[0]:g} MW/s)" for d in designs}

    fig = plt.figure(figsize=(16, 13.4))
    gs_top = fig.add_gridspec(1, 2, left=0.065, right=0.985, top=0.925, bottom=0.58, wspace=0.12)
    gs_bot = fig.add_gridspec(1, 2, left=0.20, right=0.985, top=0.47, bottom=0.17, wspace=0.2)
    ax_t = [fig.add_subplot(gs_top[0, i]) for i in range(2)]
    ax_m = fig.add_subplot(gs_bot[0, 0])
    ax_x = fig.add_subplot(gs_bot[0, 1])

    # ---- V_dc time series: worst scenario per design ----
    state_ts = [("intact", "Intact", INK2), ("n1_one_string_lost", "N-1 (one SC string lost)", C_CROSS),
                ("n_plus1_min_extra_b2b_only_one_string_lost", "N+1 (min extra SC, b2b only)", CTRL_COL["C2"])]
    worst = {designs[0]: "b2b_mixed", designs[1]: "b2b_drops"}   # R1: N-1 UVLO; R2: chopper even when intact
    for ax, d in zip(ax_t, designs):
        sc = worst[d]
        for hs, lbl, col in state_ts:
            cid = f"{d}|{hs}|{sc}"
            t = ts[ts.case_id == cid]
            ax.plot(t.t_s, t.v_dc_v, color=col, lw=1.3 if hs != "intact" else 1.6,
                    zorder=3 if hs != "intact" else 4, label=lbl)
        vmin_all = ts[ts.case_id.str.startswith(d) & ts.case_id.str.endswith(sc)].v_dc_v.min()
        lo = C.V_UVLO_V - 12 if vmin_all < C.V_DC_MIN_V else C.V_DC_MIN_V - 12
        ax.set_ylim(lo, C.V_DC_MAX_V + 45)
        ax.axhspan(C.V_DC_MIN_V, C.V_DC_MAX_V, color="#e8f4ee", alpha=0.6, zorder=0)
        for v, txt, col, ls, va_ in ((C.V_DC_MAX_V, f"{C.V_DC_MAX_V:g} V window max", INK2, "--", "bottom"),
                                (C.V_DC_MIN_V, f"{C.V_DC_MIN_V:g} V window min", INK2, "--", "bottom"),
                                (C.V_CHOPPER_CLAMP_V, f"{C.V_CHOPPER_CLAMP_V:g} V chopper clamp", C_BESS, ":", "top"),
                                (C.V_UVLO_V, f"{C.V_UVLO_V:g} V UVLO (unserved energy)", C_CROSS, "-.", "bottom")):
            if ax.get_ylim()[0] < v < ax.get_ylim()[1]:
                ax.axhline(v, color=col, ls=ls, lw=LW_THIN, zorder=2)
                ax.annotate(txt, (0.80 if v == C.V_UVLO_V else 0.995, v), xycoords=ax.get_yaxis_transform(), xytext=(0, 2 if va_ == "bottom" else -2),
                            textcoords="offset points", ha="right", va=va_, fontsize=FS_SMALL - 0.5, color=col)
        # direct label of the worst-state numbers from the CSV
        r1 = n[(n.design_id == d) & (n.hardware_state == "n1_one_string_lost") & (n.scenario == sc)].iloc[0]
        r0 = n[(n.design_id == d) & (n.hardware_state == "intact") & (n.scenario == sc)].iloc[0]
        txt = (f"N-1: V_min {rnd(r1.v_dc_min_v, 1)} V, V_max {rnd(r1.v_dc_max_v, 1)} V; below UVLO "
               f"{rnd(r1.t_below_uvlo_s, 2)} s;\n      unserved {rnd(r1.e_unserved_kwh, 3)} kWh; chopper "
               f"{rnd(r1.e_chopper_kwh, 4)} kWh -> {'SURVIVES' if r1.survives else 'FAILS'}\n"
               f"Intact: V_min {rnd(r0.v_dc_min_v, 1)} V, V_max {rnd(r0.v_dc_max_v, 1)} V, chopper "
               f"{rnd(r0.e_chopper_kwh, 4)} kWh -> {'SURVIVES' if r0.survives else 'FAILS'}")
        ax.text(0.01, 0.14, txt, transform=ax.transAxes, fontsize=FS_SMALL - 0.5, va="bottom", color=INK,
                bbox=dict(fc="white", ec=INK2, pad=3, alpha=0.9), zorder=10)
        ax.set_xlabel("Time [s]")
        ax.set_xlim(0, ts[ts.case_id.str.startswith(d) & ts.case_id.str.endswith(sc)].t_s.max())
        ax.set_title(f"{'AB'[designs.index(d)]}  V_dc, {dlbl[d]} - scenario {sc}", fontsize=10.5)
        ax.legend(loc="upper left", fontsize=FS_SMALL - 0.5, ncol=3, bbox_to_anchor=(0.0, 1.0), columnspacing=1.2)
    ax_t[0].set_ylabel("DC-bus voltage V_dc [V]")

    # ---- survive / fail matrix ----
    rows = [(d, hs) for d in designs for hs in STATE_LBL]
    ax_m.set_xlim(0, len(SCEN_ORDER))
    ax_m.set_ylim(len(rows), 0)
    ax_m.grid(False)
    for s in ax_m.spines.values():
        s.set_visible(False)
    for ri, (d, hs) in enumerate(rows):
        for ci, sc in enumerate(SCEN_ORDER):
            q = n[(n.design_id == d) & (n.hardware_state == hs) & (n.scenario == sc)]
            if q.empty:
                continue
            r = q.iloc[0]
            ok = bool(r.survives)
            ax_m.add_patch(matplotlib.patches.Rectangle((ci, ri), 1, 1, fc=OK_COL if ok else FAIL_COL, ec="white", lw=2))
            ax_m.text(ci + 0.5, ri + 0.5,
                      ("SURVIVES" if ok else f"FAILS ({short_reason(r)})") + f"\nV {rnd(r.v_dc_min_v, 0)}-{rnd(r.v_dc_max_v, 0)} V",
                      ha="center", va="center", fontsize=FS_SMALL - 0.5, color="#0b6e5a" if ok else C_CROSS,
                      fontweight="bold")
    ax_m.set_xticks([i + 0.5 for i in range(3)])
    ax_m.set_xticklabels(SCEN_ORDER, fontsize=FS_SMALL + 0.5)
    ax_m.xaxis.tick_top()
    ax_m.set_yticks([i + 0.5 for i in range(len(rows))])
    ax_m.set_yticklabels([f"{d.split('_')[0]}: {STATE_LBL[hs]}" for d, hs in rows], fontsize=FS_SMALL)
    ax_m.tick_params(length=0)
    ax_m.axhline(len(STATE_LBL), color=INK, lw=1.2)
    ax_m.set_title("C  Survive / fail matrix (design × hardware state × scenario; V_dc min-max in each cell)",
                   fontsize=10.5, pad=24)

    # ---- bisection: minimum extra SC fraction ----
    bis = n[n.case_id.str.contains("min_extra_sc")]
    spare = n[n.hardware_state == "n_plus1_spare_installed_one_string_lost"].drop_duplicates("design_id")
    labels, vals, cols, capb = [], [], [], []
    for d in designs:
        for key, nm in (("b2b_only", "b2b only"), ("b2b_and_base_profile", "b2b + base profile")):
            r = bis[(bis.design_id == d) & bis.case_id.str.endswith(key)].iloc[0]
            labels.append(f"{d.split('_')[0]}\n{nm}")
            vals.append(r.sc_extra_installed_frac * C.PCT)
            cols.append(CTRL_COL["C2"] if key == "b2b_only" else C_SC)
            cc = cap[(cap.design_id == d) & (cap.hardware_state == f"bisection_min_extra_sc_{key}")
                     & (cap.cost_case == "base")].iloc[0]
            capb.append(cc)
    ax_x.bar(range(len(vals)), vals, 0.6, color=cols, edgecolor=INK2, lw=LW_THIN, zorder=3)
    for i, (v, cc) in enumerate(zip(vals, capb)):
        ax_x.annotate(f"{rnd(v, 1)} %\n{rnd(cc.sc_extra_installed_kwh, 1)} kWh\n{rnd(cc.sc_extra_installed_mw, 2)} MW\n"
                      f"{rnd(cc.capex_plus_pv_om_eur_per_kw_it, 1)} {UNIT_KW}",
                      (i, v), xytext=(0, 4), textcoords="offset points", ha="center", va="bottom",
                      fontsize=FS_SMALL - 0.5, fontweight="bold", color=INK)
    sp = float(spare.sc_extra_installed_frac.iloc[0]) * C.PCT
    ax_x.axhline(sp, color=C_CROSS, ls="--", lw=LW_THIN)
    ax_x.annotate(f"full spare string (N+1 as installed) = {rnd(sp, 1)} %", (-0.45, sp), xytext=(0, 3),
                  textcoords="offset points", fontsize=FS_SMALL, color=C_CROSS, va="bottom")
    ax_x.set_xticks(range(len(vals)))
    ax_x.set_xticklabels(labels, fontsize=FS_SMALL + 0.5)
    ax_x.set_ylim(0, max(vals + [sp]) * 1.5)
    ax_x.xaxis.grid(False)
    ax_x.set_ylabel("Minimum extra installed SC [% of design E_rated]")
    ax_x.set_title("D  Bisection: minimum extra SC so that N+1 survives", fontsize=10.5)

    foot = ("Reading: N-1 = one of the SC strings is lost (SC string factor "
            f"{rnd(float(n[n.hardware_state == 'n1_one_string_lost'].sc_string_factor_frac.iloc[0]), 2)}); N+1 = extra SC "
            "installed so that the remaining strings still carry the design; 'b2b' = back-to-back checkpoint step "
            "scenarios (b2b_drops, b2b_mixed), base_profile = the 300 s Base training profile. 'min extra SC' = smallest "
            f"extra fraction found by bisection (tolerance {rnd(C.N_PLUS1_BISECT_TOL_FRAC * C.PCT, 1)} %) for which every "
            "scenario in the row's target set (b2b only, or b2b + base profile) passes the 760-840 V window with no chopper use in normal operation and no UVLO. The R2 "
            "design (0.1 MW/s) already fails b2b_drops when intact (chopper in normal operation), so its extra SC is "
            "needed even without a hardware fault. Time series are the audited V_dc traces sampled at 0.01 s. "
            "Bar labels: extra SC energy, extra SC power, Base-cost CAPEX+O&M in €/kW IT = extra SC DC/DC + cells + PV of fixed O&M (first order, no replacement/residual). "
            "Sources: results/exp4_resilience_n1.csv, results/exp4_resilience_timeseries.csv, "
            "results/exp4_resilience_nplus1_capex.csv.")
    fig.text(0.065, 0.012, wrap(foot, 210), fontsize=FS_NOTE - 0.5, color=INK2, va="bottom")
    fig.suptitle("Exp #4C - N-1 / N+1 resilience and back-to-back checkpoints on the 800 V DC link (R1 vs R2)",
                 x=0.065, ha="left", fontsize=13, fontweight="bold")
    save(fig, "10_resilience_n1_checkpoints.png")


# ============================================================================================
# Figure 11 - Dual-Use and SST-gap bridge (upper-bound illustration only)
# ============================================================================================
MODE_LBL = {"fcr_only": "FCR only", "ps_only": "Peak-shave only", "stacked": "Stacked (FCR + peak-shave)"}
MODE_COL = {"fcr_only": C_LOW_PARAM, "ps_only": C_HIGH_PARAM, "stacked": INK}
SCEN_ORD = ("pessimistic", "base", "optimistic")


def fig11() -> None:
    d = rd("exp4_dual_use_coopt.csv")
    zc = d[d.case_type == "a_zero_capex"]
    sw = d[d.case_type == "b_coopt_sweep"]
    assert (d.credited_to_like_for_like_gap_flag == 0).all()
    flag = int(d.credited_to_like_for_like_gap_flag.iloc[0])
    gap = float(d.sst_gap_like_for_like_eur_per_kw_it.iloc[0])
    assert abs(gap - GAP_EUR_KW) < 1e-9
    zero_val = float(zc.net_npv_eur_per_kw_it.abs().max())

    fig = plt.figure(figsize=(16, 9.6))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.05, 1], left=0.06, right=0.985, top=0.80, bottom=0.22, wspace=0.17)
    ax = fig.add_subplot(gs[0])
    ax2 = fig.add_subplot(gs[1])

    # ---- (a) net NPV vs extra BESS energy ----
    def curve(mode, case):
        s = sw[(sw.service_mode == mode) & (sw.scenario_case == case)].sort_values("extra_bess_energy_mwh")
        return s
    for mode in ("fcr_only", "ps_only", "stacked"):
        lo, ba, hi = (curve(mode, c) for c in SCEN_ORD)
        ax.fill_between(ba.extra_bess_energy_mwh, lo.net_npv_eur_per_kw_it.to_numpy(),
                        hi.net_npv_eur_per_kw_it.to_numpy(), color=MODE_COL[mode], alpha=0.09, lw=0, zorder=2)
        ax.plot(ba.extra_bess_energy_mwh, ba.net_npv_eur_per_kw_it, color=MODE_COL[mode],
                lw=LW * (1.6 if mode == "stacked" else 1.0), ls="-", zorder=4, label=f"{MODE_LBL[mode]} (Base; band = pessimistic-optimistic)")
        opt = ba[ba.is_case_optimum_flag == 1].iloc[0]
        ax.plot([opt.extra_bess_energy_mwh], [opt.net_npv_eur_per_kw_it], "*", ms=17, mfc=MODE_COL[mode],
                mec="white", mew=1.2, zorder=11)
    ax.plot([0], [zero_val], "D", ms=8, mfc="white", mec=INK, mew=1.8, zorder=9, clip_on=False)
    ax.annotate(f"Zero-Capex = {rnd(zero_val, 1)} {UNIT_KW}\n(no capacity outside the\nreserved band)", (0, zero_val),
                xytext=(8, -34), textcoords="offset points", fontsize=FS_SMALL, color=INK, va="top",
                arrowprops=dict(arrowstyle="-", color=INK, lw=LW_THIN))
    # optimum labels (Base) staggered
    off = {"stacked": (30, 26), "ps_only": (-10, 75), "fcr_only": (-4, -50)}
    for mode in ("stacked", "ps_only", "fcr_only"):
        ba = curve(mode, "base")
        opt = ba[ba.is_case_optimum_flag == 1].iloc[0]
        ax.annotate(f"{MODE_LBL[mode].split(' (')[0]} optimum (Base)\n{rnd(opt.extra_bess_energy_mwh, 2)} MWh, "
                    f"{rnd(opt.net_npv_eur_per_kw_it, 1)} {UNIT_KW}",
                    (opt.extra_bess_energy_mwh, opt.net_npv_eur_per_kw_it), xytext=off[mode],
                    textcoords="offset points", fontsize=FS_SMALL, fontweight="bold", color=MODE_COL[mode],
                    ha="left", va="bottom" if off[mode][1] > -10 else "top",
                    bbox=dict(fc="white", ec="none", alpha=0.85, pad=1), zorder=10,
                    arrowprops=dict(arrowstyle="-", color=MODE_COL[mode], lw=LW_THIN))
    ax.axhline(0, color=INK2, lw=LW_THIN)
    ax.set_xlim(-0.2, sw.extra_bess_energy_mwh.max() + 0.2)
    ax.set_xlabel("Extra BESS energy on top of the τ* design [MWh]")
    ax.set_ylabel(f"Net NPV of the market services, 15 y [{UNIT_KW}]")
    ax.legend(loc="lower left", fontsize=FS_SMALL, bbox_to_anchor=(0.0, 0.0))
    ax.set_title("A  Net NPV vs extra BESS energy (stars = Base optimum)", fontsize=10.5)

    # ---- (b) bridge from the SST gap to the upper bound if credited ----
    bars = []
    for sc in SCEN_ORD:
        for mode in ("fcr_only", "ps_only", "stacked"):
            s = d[(d.service_mode == mode) & (d.scenario_case == sc) & (d.is_case_optimum_flag == 1)].iloc[0]
            bars.append((sc, mode, s))
    ys = []
    y = 0
    for i, (sc, mode, s) in enumerate(bars):
        ys.append(y)
        y += 1 if (i % 3) != 2 else 1.7
    for (sc, mode, s), yy in zip(bars, ys):
        ub = float(s.upper_bound_gap_if_credited_eur_per_kw_it)
        ax2.barh(yy, ub - gap, left=gap, height=0.72, color=MODE_COL[mode], alpha=0.85, edgecolor=INK2, lw=LW_THIN,
                 zorder=3)
        ebess = "Zero-Capex" if s.case_type == "a_zero_capex" else f"{rnd(s.extra_bess_energy_mwh, 2)} MWh"
        lbl = (f"{rnd(ub, 1)}  (+{rnd(s.net_npv_eur_per_kw_it, 1)}; {ebess})")
        ax2.annotate(lbl, (max(ub, gap), yy), xytext=(5, 0), textcoords="offset points", va="center",
                     fontsize=FS_SMALL - 0.5, color=INK, fontweight="bold")
    ax2.axvline(gap, color=C_CROSS, lw=LW * 1.3, zorder=5)
    ax2.annotate(f"Like-for-like SST gap\n{gap:.3f} {UNIT_KW}\nflag = {flag}: STAYS", (gap, 1.0),
                 xycoords=ax2.get_xaxis_transform(), xytext=(6, -4), textcoords="offset points", va="top",
                 fontsize=FS_SMALL, color=C_CROSS, fontweight="bold")
    ax2.axvline(0, color=INK2, lw=LW_THIN, ls="--")
    ax2.set_yticks([np.mean(ys[i:i + 3]) for i in (0, 3, 6)])
    ax2.set_yticklabels([s.capitalize() for s in SCEN_ORD], fontsize=FS_SMALL + 1)
    ax2.set_ylim(max(ys) + 0.8, -2.3)
    ax2.set_xlim(gap - 12, max(b[2].upper_bound_gap_if_credited_eur_per_kw_it for b in bars) + 120)
    ax2.yaxis.grid(False)
    ax2.set_xlabel(f"Upper bound IF credited = SST gap + net NPV [{UNIT_KW}]  (label: value, net NPV gain, extra BESS)")
    ax2.legend(handles=[matplotlib.patches.Patch(fc=MODE_COL[m], alpha=0.85, label=MODE_LBL[m]) for m in MODE_COL],
               loc="upper right", fontsize=FS_SMALL, bbox_to_anchor=(1.0, 1.0))
    ax2.set_title("B  Bridge from the static baseline SST gap (UPPER-BOUND ILLUSTRATION ONLY)", fontsize=10.5)

    # ---- banner ----
    fig.text(0.06, 0.915, f"credited_to_like_for_like_gap_flag = {flag}: the like-for-like SST gap stays {gap:.1f} {UNIT_KW}.",
             fontsize=12.5, fontweight="bold", color=C_CROSS, va="center")
    fig.text(0.06, 0.875, "The bridge (B) is an upper-bound illustration only (CE reporting rule, docs/assumptions_register.md): "
             "FCR / peak-shaving revenue is available to any DC-side HESS incl. an AFE baseline, so it is not SST-specific.",
             fontsize=FS_NOTE + 0.5, color=INK, va="center")
    fig.text(0.06, 0.84, f"Zero-Capex = {rnd(zero_val, 1)} {UNIT_KW}: no capacity outside the strict reserved SoC/power band "
             "for the data-center duty, so nothing is offered without extra BESS.", fontsize=FS_NOTE + 0.5, color=INK, va="center")

    pr = sw.groupby("scenario_case")[["fcr_price_eur_per_kw_yr", "demand_charge_eur_per_kw_yr", "peak_shave_cap_mw",
                                      "peak_shave_energy_h_per_mw", "peak_shave_events_per_yr",
                                      "fcr_throughput_mwh_per_mw_yr"]].first()
    cases = "; ".join(f"{k}: FCR {gfmt(pr.loc[k].fcr_price_eur_per_kw_yr)} €/kW-yr, demand charge "
                      f"{gfmt(pr.loc[k].demand_charge_eur_per_kw_yr)} €/kW-yr, shave cap {gfmt(pr.loc[k].peak_shave_cap_mw)} MW"
                      for k in SCEN_ORD)
    foot = ("Confidence: the peak-shave depth cap, the peak-shave duration / events / realisation and the FCR throughput are "
            "NO SOURCE engineering estimates (Low-Estimate); the peak-shave depth cap is the dominant uncertainty of the "
            f"peak-shave revenue. FCR LER {gfmt(C.FCR_LER_ENERGY_H_PER_DIRECTION)} h (MWh/MW per direction) is Medium confidence "
            "(verify against the primary text). Scenario cases - " + cases + ". Base design: "
            f"{sw.base_design.iloc[0]}. Net NPV = PV(market revenue) minus extra CAPEX (energy + PCS), aging/augmentation, fixed O&M and market "
            "conversion losses; prices flat real; WACC "
            f"{rnd(C.WACC * C.PCT, 0)} % real, horizon {C.HORIZON_YEARS} y. Stacked optimum in Optimistic is the only case that "
            "exceeds the gap magnitude (upper bound > 0) and still does not change the like-for-like value. "
            "Source: results/exp4_dual_use_coopt.csv.")
    fig.text(0.06, 0.012, wrap(foot, 215), fontsize=FS_NOTE - 0.5, color=INK2, va="bottom")
    fig.suptitle("Exp #4D - Dual-Use (FCR / peak shaving) co-optimisation and SST-gap bridge",
                 x=0.06, y=0.985, ha="left", fontsize=13, fontweight="bold")
    save(fig, "11_dual_use_sst_bridge.png")


if __name__ == "__main__":
    fig09()
    fig10()
    fig11()
