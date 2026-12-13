"""Exp #4E publication figure (12). Reads ONLY audited results/exp4e_systemic_bridge.csv, results/exp4e_afe_breakeven.csv and src/config.py. Writes only outputs/12_systemic_sst_gap_closure.png.
No physics/economics recomputed. Style, palette and rounding mirror plot_experiment4.py."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
import os
import sys
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES, OUT = os.path.join(ROOT, "results"), os.path.join(ROOT, "outputs")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
C_BESS, C_SC, C_CROSS = "#f47230", "#00b894", "#d0021b"
C_LOW_PARAM, C_HIGH_PARAM, C_BASE = "#4c78a8", "#e0a21e", "#257de0"
FAIL_COL, GREY = "#f6c9c9", "#9a9a9a"
LW, LW_THIN, DPI_PNG = 1.6, 0.9, 220
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": LW,
    "legend.frameon": False, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.axisbelow": True, "savefig.dpi": DPI_PNG, "hatch.linewidth": LW_THIN,
})


def rnd(v, nd=1):
    return str(Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP))


def sg(v, nd=1):
    s = rnd(v, nd)
    return s if s.startswith("-") else "+" + s


def rd(n):
    return pd.read_csv(os.path.join(RES, n))


br, be = rd("exp4e_systemic_bridge.csv"), rd("exp4e_afe_breakeven.csv")
GAP = C.SST_GAP_EXACT_EUR_PER_KW_IT


def row(item, case, col="pv_added_eur_per_kw_it"):
    r = br[(br.item == item) & (br.case == case)]
    assert len(r) == 1
    return float(r.iloc[0][col])


def cred(item):
    r = br[br.item == item]
    return r


# ---- bridge data (all runtime) -------------------------------------------------------------
for case in ("low", "base", "high"):
    assert abs(row("FINAL_like_for_like_gap", case, "value_already_in_baseline_eur_per_kw_it") - GAP) < 1e-9
steps = [("footprint_increment_above_1p0_m2_per_mw", "Footprint increment\nabove 1.0 m²/MW"),
         ("LV_AC_copper_B_only", "LV AC copper\nBoP (B only)"),
         ("cooling_net_indoor", "Net cooling\n(± indoor heat)")]
for it, _ in steps:
    r = cred(it)
    assert (r.credited_to_like_for_like_gap_flag == 1).all() and (r.attribution == "SST_exclusive_like_for_like").all()
afe0 = float(be[(be.gamma3_case == "base") & (be.delta_capex_afe_eur_per_kw_it == 0)].sst_gap_eur_per_kw_it.iloc[0])
dafe_base = row("P1_B_rectifier_SiC_AFE_capex", "base")
assert dafe_base == 0
fin = {c: row("FINAL_like_for_like_gap", c) for c in ("low", "base", "high")}
assert abs(GAP + dafe_base + sum(row(i, "base") for i, _ in steps) - fin["base"]) < 1e-6
urb = {c: row("Urban_Space_Constrained_Upside", c) for c in ("low", "base", "high")}
assert (cred("Urban_Space_Constrained_Upside").credited_to_like_for_like_gap_flag == 0).all()
p1_space = row("P1_space_1p0_m2_per_mw", "base", "value_already_in_baseline_eur_per_kw_it")
p1_eff = row("P1_efficiency_0p5pp_electricity", "base", "value_already_in_baseline_eur_per_kw_it")

fig = plt.figure(figsize=(17, 7.6))
gs = fig.add_gridspec(1, 2, width_ratios=[1.2, 1], left=0.06, right=0.985, top=0.88, bottom=0.2, wspace=0.17)
fig.suptitle("Exp #4E - Systemic bridge: closing the like-for-like SST gap (20 MW IT, 15 y, 5 % real WACC, real 2026 €)",
             x=0.06, ha="left", fontsize=13.5, fontweight="bold", color=INK)

# ============================ Panel A ==========================================================
sub = gs[0].subgridspec(2, 1, height_ratios=[0.12, 1], hspace=0.06)
axz, ax = fig.add_subplot(sub[0]), fig.add_subplot(sub[1], sharex=None)
axz.set_title("A  Waterfall: Static baseline gap → like-for-like gap (SST-exclusive items only)", pad=8)
labels = ["Static baseline\nSST gap", "ΔCAPEX_AFE\n(Base = 0)"] + [l for _, l in steps] + ["Like-for-like\nSST gap", "Urban space-\nconstrained\nupside"]
x = np.arange(len(labels))
cum = GAP
ax.bar(0, GAP + 300, bottom=-300, color=C_LOW_PARAM, width=0.6, alpha=0.9)
ax.text(0, GAP - 3, rnd(GAP, 3), ha="center", va="top", fontweight="bold", fontsize=8.5, color="white")
ax.plot([0.3, 0.7], [GAP, GAP], color=INK2, lw=LW_THIN)
ax.plot([1 - 0.3, 1 + 0.3], [cum, cum], color=INK, lw=2.4)
ax.annotate("= 0: already in the static baseline's\nSiC PFC rectifier (rectifier input cell)", xy=(1, cum), xytext=(1, cum + 9), ha="center",
            fontsize=8, color=INK2, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
for k, (it, _) in enumerate(steps):
    v, lo, hi = row(it, "base"), row(it, "low"), row(it, "high")
    xi = 2 + k
    ax.plot([xi - 1 + 0.3, xi - 0.3], [cum, cum], color=INK2, lw=LW_THIN)
    ax.bar(xi, v if v else 0.0, bottom=cum, color=C_SC if v >= 0 else C_CROSS, width=0.6)
    ax.errorbar(xi, cum + v, yerr=[[v - lo], [hi - v]], color=INK, capsize=4, lw=LW_THIN + 0.3)
    ax.text(xi, cum + hi + 2.5, f"{sg(v, 2)}\n(Low {sg(lo)} / High {sg(hi)})", ha="center", va="bottom", fontsize=8, color=INK, fontweight="bold")
    cum += v
assert abs(cum - fin["base"]) < 1e-6
xf = 5
ax.plot([xf - 1 + 0.3, xf - 0.3], [cum, cum], color=INK2, lw=LW_THIN)
ax.bar(xf, cum + 300, bottom=-300, color=C_BASE, width=0.6)
ax.errorbar(xf, cum, yerr=[[cum - fin["low"]], [fin["high"] - cum]], color=INK, capsize=5, lw=LW_THIN + 0.3)
ax.text(xf - 0.34, cum - 1.5, rnd(cum, 1), ha="right", va="top", fontweight="bold", color=INK)
ax.text(xf, fin["low"] - 2.0, f"Low {rnd(fin['low'])}", ha="center", va="top", fontsize=8, color="white")
ax.text(xf, fin["high"] + 2.0, f"High {rnd(fin['high'])}", ha="center", va="bottom", fontsize=8, color=INK2)
xu = 6
ax.bar(xu, urb["base"], bottom=cum, fill=False, edgecolor=C_HIGH_PARAM, hatch="//", ls="--", lw=LW, width=0.6)
ax.errorbar(xu, cum + urb["base"], yerr=[[urb["base"] - urb["low"]], [urb["high"] - urb["base"]]], color=C_HIGH_PARAM,
            capsize=4, lw=LW_THIN + 0.3)
ax.text(xu, cum + urb["high"] + 3, f"Base {sg(urb['base'], 2)}\n(Low {rnd(urb['low'])} / High {sg(urb['high'])})\nnot in gap (flag 0)",
        ha="center", va="bottom", fontsize=8, color=INK)
ax.set_xticks(x)
ax.set_xticklabels(labels, fontsize=8.3)
ax.set_xlim(-0.6, 6.6)
ax.set_ylim(-250, -105)
ax.set_ylabel("NPV gap, SST (C) minus B [€/kW IT]")
ax.axhline(GAP, color=INK2, lw=0.6, ls=":")
ax.text(5.55, -108, "Base bars; whiskers = Γ3 Low / High", fontsize=8, color=INK2, ha="right", va="top")
ax.text(3.0, -246, "Positive step = narrows the SST gap (favours SST)", fontsize=8, color=INK2, ha="center")
# grey box: already in static baseline
ax.text(0.0, -111, f"Not re-credited (already in {rnd(GAP, 1)}):\n  space 1.0 m²/MW {rnd(p1_space, 2)} €/kW IT\n"
        f"  efficiency +0.5 pp {rnd(p1_eff, 1)} €/kW IT\n  SiC PFC rectifier (rectifier input cell)",
        ha="left", va="top", fontsize=8, color=INK2,
        bbox=dict(boxstyle="round,pad=0.4", fc="#efefef", ec=GREY, lw=0.8))
axz.set_ylim(-14, 6)
axz.set_yticks([0])
axz.set_yticklabels(["0"])
axz.axhline(0, color=INK, lw=1.8)
axz.set_xticks([])
axz.set_xlim(-0.6, 6.6)
axz.grid(False)
axz.spines["bottom"].set_visible(False)
axz.text(6.6, -3, "Zero line = SST at parity with B (axis break below)", ha="right", va="top", fontsize=8, color=INK2)
axz.set_ylabel("")
ax.spines["bottom"].set_visible(True)

# ============================ Panel B =========================================================
sb = gs[1].subgridspec(2, 1, height_ratios=[1, 0.8], hspace=0.14)
axb, axc = fig.add_subplot(sb[0]), fig.add_subplot(sb[1], sharex=None)
axb.set_title("B  AFE sensitivity and SST breakeven (ΔAFE > 0 = sensitivity only)", pad=8)
colc = {"low": C_LOW_PARAM, "base": C_BASE, "high": C_HIGH_PARAM}
for case in ("low", "base", "high"):
    s_ = be[be.gamma3_case == case].sort_values("delta_capex_afe_eur_per_kw_it")
    xs = s_.delta_capex_afe_eur_per_kw_it
    axb.plot(xs, s_.sst_gap_eur_per_kw_it, "-o", color=colc[case], ms=4.5, label=f"Γ3 {case.capitalize()}")
    axc.plot(xs, s_.sst_capex_breakeven_eur_per_kw_installed, "-o", color=colc[case], ms=4.5)
    r0, r1 = s_.iloc[0], s_.iloc[-1]
    dy = -1 if case == "low" else 1   # Low labels below its line, Base/High above
    va_ = "top" if dy < 0 else "bottom"
    axb.annotate(rnd(r0.sst_gap_eur_per_kw_it), (0, r0.sst_gap_eur_per_kw_it), xytext=(6, 5 * dy), textcoords="offset points",
                 fontsize=8.3, color=colc[case], fontweight="bold", va=va_)
    axb.text(100, r1.sst_gap_eur_per_kw_it + 6 * dy, rnd(r1.sst_gap_eur_per_kw_it), ha="right", va=va_, fontsize=8.3, color=colc[case])
    axc.annotate(rnd(r0.sst_capex_breakeven_eur_per_kw_installed), (0, r0.sst_capex_breakeven_eur_per_kw_installed),
                 xytext=(6, 4 * dy), textcoords="offset points", fontsize=8.3, color=colc[case], fontweight="bold", va=va_,
                 bbox=dict(boxstyle="square,pad=0.1", fc="#f3f3f3", ec="none", alpha=0.9))
    axc.text(100, r1.sst_capex_breakeven_eur_per_kw_installed + 4 * dy, rnd(r1.sst_capex_breakeven_eur_per_kw_installed),
             va=va_, ha="right", fontsize=8.3, color=colc[case])
axb.axhline(0, color=INK, lw=1.8)
axb.text(100, 5, "Breakeven: gap = 0 €/kW IT", ha="right", va="bottom", fontsize=8.5, fontweight="bold")
axb.set_ylim(-262, 22)
axb.set_ylabel("Final like-for-like SST gap\n[€/kW IT]")
axb.legend(loc="lower right", fontsize=8.5)
axb.tick_params(labelbottom=False)
b0 = be[be.delta_capex_afe_eur_per_kw_it == 0].set_index("gamma3_case")
p1be, p1lfl = float(b0.p1_breakeven_base_ref_eur_per_kw.iloc[0]), float(b0.p1_breakeven_lfl_ref_eur_per_kw.iloc[0])
assert abs(p1be - C.P1_BREAKEVEN_SST_PRICE_EUR_PER_KW) < 1e-6 and abs(p1lfl - C.P1_BREAKEVEN_SST_PRICE_LFL_EUR_PER_KW) < 1e-6
axc.axhline(p1be, color=INK2, ls="--", lw=1.1)
axc.axhline(p1lfl, color=INK, ls="--", lw=1.1)
axc.text(100, p1be - 3, f"Static baseline breakeven {rnd(p1be, 2)}", ha="right", va="top", fontsize=8.3, color=INK2)
axc.text(100, p1lfl + 3, f"Static baseline like-for-like {rnd(p1lfl, 2)}", ha="right", va="bottom", fontsize=8.3, color=INK)
axc.set_ylim(400, 545)
axc.set_ylabel("SST breakeven CAPEX\n[€/kW installed]")
axc.set_xlabel("ΔCAPEX_AFE (extra active-front-end CAPEX in B) [€/kW IT]")
for a_ in (axb, axc):
    a_.axvspan(0.001, 100, color="#f3f3f3", zorder=0)
    a_.axvline(0, color=INK, lw=1.2)
    a_.set_xlim(-4, 102)
axb.text(50, -45, "ΔAFE > 0 = sensitivity only:\nthe static baseline's B already has an active SiC PFC\nrectifier (afe_sensitivity_only_flag = 1)",
         ha="center", va="center", fontsize=8.2, color=INK2, bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=GREY, lw=0.7))

foot = ("Sources: results/exp4e_systemic_bridge.csv (A), results/exp4e_afe_breakeven.csv (B), src/config.py (SST_GAP_EXACT_EUR_PER_KW_IT, static baseline breakeven prices); audited PASS. "
        "Basis: 20 MW IT, 15 y, WACC 5 % real, real 2026 €, residual value 0. "
        "Γ3 Low-Estimate inputs (footprint increment, LV copper, cooling CAPEX, urban upside) are CE-approved 2026-12-10 as parametric, subject to primary-source review Γ4.")
fig.text(0.06, 0.02, "\n".join(textwrap.wrap(foot, 190)), fontsize=8, color=INK2, va="bottom", ha="left")
os.makedirs(OUT, exist_ok=True)
fig.savefig(os.path.join(OUT, "12_systemic_sst_gap_closure.png"))
print("wrote", os.path.join(OUT, "12_systemic_sst_gap_closure.png"))
