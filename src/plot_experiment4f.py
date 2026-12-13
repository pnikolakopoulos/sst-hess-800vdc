"""Exp #4F publication figure (13). Reads ONLY audited results/exp4f_*.csv and the exp3 GB200 / 0.1 MW/s sweep rows. Writes only outputs/13_exp4f_closure_audit.png.
No physics/economics recomputed. Style mirrors plot_experiment4e.py / plot_experiment4.py."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES, OUT = os.path.join(ROOT, "results"), os.path.join(ROOT, "outputs")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
C_BESS, C_SC, C_CROSS = "#f47230", "#00b894", "#d0021b"
C_LOW_PARAM, C_HIGH_PARAM, C_BASE = "#4c78a8", "#e0a21e", "#257de0"
GREY, LW, LW_THIN, DPI_PNG = "#9a9a9a", 1.6, 0.9, 220
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": LW,
    "legend.frameon": False, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.axisbelow": True, "savefig.dpi": DPI_PNG, "hatch.linewidth": LW_THIN,
})


def rnd(v, nd=2):
    return str(Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP))


def sg(v, nd=2):
    s = rnd(v, nd)
    return s if s.startswith("-") else "+" + s


def rd(n):
    return pd.read_csv(os.path.join(RES, n))


du, ct, dk, rs = rd("exp4f_dual_use_audit.csv"), rd("exp4f_c2b_tco.csv"), rd("exp4f_doe_sc_check.csv"), rd("exp4f_resilience_extended.csv")
sw, e3 = rd("exp3_tco_tau_sweep_0p1mws.csv"), rd("exp3_dc_vs_ac_tco.csv")

# ---------------- Panel A data ----------------
b = du[(du.scenario_case == "base") & (du.case_type == "b_case_optimum")]
NPV = "net_npv_eur_per_kw_it"


def one(df):
    assert len(df) == 1
    return float(df.iloc[0][NPV])


ref = float(b[(b.service_mode == "stacked") & (b.fcr_ler_label == "alert_floor_0p25") & (b.demand_charge_label == "high_other_market") & (b.peak_duration_h_per_mw == 1) & (b.ps_realisation_frac == 1)].iloc[0]["exp4d_equivalent_net_npv_eur_per_kw_it"])
fcr = {k: one(b[(b.service_mode == "fcr_only") & (b.fcr_ler_label == k)]) for k in ("alert_floor_0p25", "pq_primary_0p415", "tmin30_0p50")}
st = b[(b.service_mode == "stacked") & (b.fcr_ler_label == "pq_primary_0p415")]


def stk(lab, dur, real):
    return one(st[(st.demand_charge_label == lab) & (st.peak_duration_h_per_mw == dur) & (st.ps_realisation_frac == real)])


flag = int(b.credited_to_like_for_like_gap_flag.max())
gap = float(b.sst_gap_like_for_like_ref_eur_per_kw_it.iloc[0])
dc_v = float(st[st.demand_charge_label == "base_verified"].demand_charge_eur_per_kw_yr.iloc[0])
dc_h = float(st[st.demand_charge_label == "high_other_market"].demand_charge_eur_per_kw_yr.iloc[0])
tau_a = int(b.tau_star_s.iloc[0])

fig = plt.figure(figsize=(16, 13.2))
gs = fig.add_gridspec(3, 2, height_ratios=[1.15, 1.0, 0.16], hspace=0.80, wspace=0.18, left=0.06, right=0.985, top=0.935, bottom=0.03)
fig.suptitle("Exp #4F closure audit: Dual-Use verification, C2b hybrid guard, DOE SC price check, extended N-1", x=0.06, ha="left", fontsize=13, fontweight="bold", color=INK)

axA = fig.add_subplot(gs[0, :])
bars = []  # (x, value, color, hatch)
xt, xl = [], []
x = 0.0
bars.append((x, ref, GREY, "//")); xt.append(x); xl.append(f"Exp #4D bound\nstacked @ {rnd(dc_h,1)} EUR/kW-yr\nLER 0.25 h, 1 h peak"); x += 1.8
for k, lab in (("alert_floor_0p25", "0.25 h"), ("pq_primary_0p415", "0.415 h\nPQ v1.05 primary"), ("tmin30_0p50", "0.50 h\nACER 2027")):
    bars.append((x, fcr[k], C_SC, "")); xt.append(x); xl.append(f"FCR-only\nLER {lab}"); x += 1.0
x += 0.8
pair_x = []
for lab, dcv in (("base_verified", dc_v), ("high_other_market", dc_h)):
    for dur in ((1, 2, 4) if lab == "base_verified" else (1,)):
        a_, b_ = stk(lab, float(dur), 1.0), stk(lab, float(dur), 0.5)
        bars.append((x - 0.2, a_, C_BASE, "")); bars.append((x + 0.2, b_, C_HIGH_PARAM, ""))
        xt.append(x); xl.append(f"Stacked, LER 0.415 h\n{rnd(dcv,2)} EUR/kW-yr\npeak {dur} h"); x += 1.3
for i, (xx, v, c, h) in enumerate(bars):
    w = 0.38 if c in (C_BASE, C_HIGH_PARAM) else 0.7
    axA.bar(xx, v, w, color=c, hatch=h, edgecolor="white" if not h else INK2, linewidth=LW_THIN)
    axA.text(xx, v + 1.2, sg(v), ha="center", va="bottom", fontsize=9, color=INK)
axA.set_xticks(xt); axA.set_xticklabels(xl, fontsize=8.2)
axA.set_ylim(0, 82); axA.set_ylabel("Net NPV, Base scenario (EUR/kW IT)")
axA.set_title(f"A  Verified Dual-Use audit (R1 0.5 MW/s, C2 @ {tau_a} s; flag = {flag}, not credited to the SST gap)")
axA.grid(axis="x", visible=False)
from matplotlib.patches import Patch  # noqa: E402
axA.legend(handles=[Patch(color=C_BASE, label="Stacked, 100 % Section 17 StromNEV realisation"), Patch(color=C_HIGH_PARAM, label="Stacked, 50 % realisation"), Patch(color=C_SC, label="FCR-only"), Patch(facecolor=GREY, hatch="//", edgecolor=INK2, label="Exp #4D parametric upper bound")], loc="upper right", fontsize=8.5, ncol=2, bbox_to_anchor=(1.0, 0.98))
axA.text(0.0, -0.27, f"credited_to_like_for_like_gap_flag = {flag}; like-for-like SST gap stays {rnd(gap,1)} EUR/kW IT (Exp #4E). Source: exp4f_dual_use_audit.csv.", transform=axA.transAxes, fontsize=9, color=INK2)

# ---------------- Panel B left ----------------
axL = fig.add_subplot(gs[1, 0])
duty = ["low", "base", "high"]
sw_r = sw[(sw.is_tau_decision_rule_2pct_flag == 1)]
c1, c2, c2b, tau = {}, {}, {}, {}
for d in duty:
    for nm, ctl, store in (("C1", "C1", c1), ("C2", "C2", c2)):
        r = sw_r[(sw_r.controller == ctl) & (sw_r.duty_case == d)]
        assert len(r) == 1
        store[d] = float(r.iloc[0].tco_total_eur_per_kw_it); tau[(nm, d)] = int(r.iloc[0].tau_s)
    r = ct[(ct.controller == "C2B") & (ct.duty_case == d) & (ct.is_tau_decision_rule_2pct_flag == 1)]
    assert len(r) == 1
    c2b[d] = float(r.iloc[0].tco_eur_per_kw_it); tau[("C2b", d)] = int(r.iloc[0].tau_s)
    tau[("edge", d)] = int(r.iloc[0].tau_global_min_at_grid_edge_flag)
w = 0.26
for j, (nm, st_, col) in enumerate((("C1", c1, C_LOW_PARAM), ("C2", c2, C_SC), ("C2b", c2b, C_BESS))):
    for i, d in enumerate(duty):
        xx = i + (j - 1) * w
        edge = nm == "C2b" and tau[("edge", d)] == 1
        axL.bar(xx, st_[d], w * 0.92, color=col, hatch="//" if edge else "", edgecolor=INK if edge else "white", linewidth=LW_THIN)
        axL.text(xx, st_[d] + 2.5, rnd(st_[d]), ha="center", va="bottom", fontsize=8.6, color=INK)
        axL.text(xx, 4, f"tau* = {tau[(nm, d)]} s" + (" *" if edge else ""), ha="center", va="bottom", rotation=90, fontsize=8, color="white", fontweight="bold")
axL.set_xticks(range(3)); axL.set_xticklabels(["Low duty", "Base duty", "High duty"])
axL.set_ylim(0, 185); axL.set_ylabel("15-y TCO (EUR/kW IT)")
axL.set_title("B1  15-y TCO at 0.1 MW/s (Regime 2), tau* by decision rule", loc="left")
axL.grid(axis="x", visible=False)
axL.legend(handles=[Patch(color=C_LOW_PARAM, label="C1"), Patch(color=C_SC, label="C2"), Patch(color=C_BESS, label="C2b hybrid guard"), Patch(facecolor="white", hatch="//", edgecolor=INK, label="* tau* at grid edge (bound)")], loc="upper left", fontsize=8.5, ncol=4, bbox_to_anchor=(0.0, 1.0), columnspacing=1.0, handlelength=1.2)
nfe = int((ct.status == "FEASIBLE").sum()) if "status" in ct.columns else None
axL.text(0.0, -0.20, "C2b: 15/15 FEASIBLE; removes the C2 INFEASIBLE band at tau >= 180 s (Regime 2).\nGuard gain and limit are an unsourced design choice. \nSource: exp4f_c2b_tco.csv; C1/C2 from exp3_tco_tau_sweep_0p1mws.csv.", transform=axL.transAxes, fontsize=8.5, color=INK2, va="top")

# ---------------- Panel B right ----------------
axR = fig.add_subplot(gs[1, 1])
dd = dk[(dk.duty_case == "base") & (dk.variant == "base15_res0") & (dk.record_type == "design")]
rk = dk[(dk.duty_case == "base") & (dk.variant == "base15_res0") & (dk.record_type == "ranking") & (dk.sc_price_label == "doe_block")]
p_base = float(dd[dd.sc_price_label == "base_11000"].sc_module_eur_per_kwh.iloc[0]); p_doe = float(dd[dd.sc_price_label == "doe_block"].sc_module_eur_per_kwh.iloc[0])


def tv(ctl, lab):
    r = dd[(dd.controller == ctl) & (dd.sc_price_label == lab)]
    assert len(r) == 1
    return float(r.iloc[0].tco_eur_per_kw_it), int(r.iloc[0].tau_s)


dgap = float(rk.c2_minus_c1_eur_per_kw_it.iloc[0])
gb = e3[(e3.record_type == "gb200_benchmark") & (e3.duty_case == "base")]
assert len(gb) == 1
gb_v = float(gb.gb200_pv_eur_per_kw_it.iloc[0])
w = 0.36
tops = {}
for i, ctl in enumerate(("C2", "C1")):
    v0, ta = tv(ctl, "base_11000"); v1, _ = tv(ctl, "doe_block")
    axR.bar(i - w / 2, v0, w * 0.94, color=C_SC if ctl == "C2" else C_LOW_PARAM, edgecolor="white")
    axR.bar(i + w / 2, v1, w * 0.94, color=C_SC if ctl == "C2" else C_LOW_PARAM, hatch="//", edgecolor="white", alpha=0.75)
    axR.text(i - w / 2, v0 + 2, rnd(v0), ha="center", fontsize=9)
    axR.text(i + w / 2, v1 + 2, rnd(v1), ha="center", fontsize=9)
    axR.text(i, v1 + 12, f"{sg(v1 - v0)} EUR/kW IT", ha="center", fontsize=9.5, fontweight="bold", color=C_CROSS)
    tops[ctl] = v1
axR.set_xticks(range(2)); axR.set_xticklabels([f"{c} @ {tv(c,'base_11000')[1]} s" for c in ("C2", "C1")])
axR.set_ylim(0, 150); axR.set_ylabel("15-y TCO, R1 Base duty (EUR/kW IT)")
axR.set_title("B2  DOE SC cost check, R1 Base duty", loc="left")
axR.grid(axis="x", visible=False)
axR.legend(handles=[Patch(color=GREY, label=f"SC module {rnd(p_base,0)} EUR/kWh"), Patch(facecolor=GREY, hatch="//", edgecolor="white", alpha=0.75, label=f"SC module {rnd(p_doe,1)} EUR/kWh (DOE block)")], loc="upper left", fontsize=8.5, bbox_to_anchor=(0.0, 1.0))
axR.text(0.0, -0.20, f"C2 stays cheaper: {sg(dgap)} EUR/kW IT (C2 minus C1) at the DOE-price tau*.\nGB200 software-smoothing reference ~{rnd(gb_v,0)} EUR/kW IT (Exp #3) is >{int(gb_v // tops['C2'])}x the DOE-price\nC2 TCO (not drawn). Source: exp4f_doe_sc_check.csv; exp3_dc_vs_ac_tco.csv.", transform=axR.transAxes, fontsize=8.5, color=INK2, va="top")

# ---------------- summary line ----------------
ok = True
for sc in rs.scenario.unique():
    for cid in rs.case_id.str.split("|").str[0].unique():
        a = rs[(rs.case_id == f"{cid}|intact|{sc}")].iloc[0]; n = rs[(rs.case_id == f"{cid}|bess_n1_one_rack_lost|{sc}")].iloc[0]
        if a.survives == 1 and n.survives != 1:
            ok = False
        if n.survives == 1:
            assert n.bess_p_peak_over_rated_frac <= 1.0 + 1e-9
uv = rs[(rs.hardware_state == "sc_n1_one_string_lost") & (rs.v_dc_min_v < 640)]
vlo, vhi = uv.v_dc_min_v.min(), uv.v_dc_min_v.max()
e1 = rs[(rs.case_id == "R3_C1_tau180_0p1mws|intact|b2b_drops")].iloc[0]; e2 = rs[(rs.case_id == "R2_C2_tau30_0p1mws|intact|b2b_drops")].iloc[0]
axS = fig.add_subplot(gs[2, :]); axS.axis("off")
scn = rs[rs.hardware_state == "sc_n1_one_string_lost"]
n_sc, n_sc_fail, n_uv = len(scn), int((scn.survives != 1).sum()), len(uv)
n_ch = n_sc_fail - n_uv
axS.text(0.0, 0.5, ("Extended N-1 resilience summary (exp4f_resilience_extended.csv): BESS N-1 (1 of 4 LFP racks lost) survives in every case where intact survives (2C held);\n" if ok else "BESS N-1: see CSV (not all intact-surviving cases survive)")
         + f"SC N-1 fails in {n_sc_fail} of {n_sc} cases ({n_uv} by UVLO, V_dc min {rnd(vlo,0)}-{rnd(vhi,0)} V vs 640 V limit; the other {n_ch} by chopper over-voltage).\nRegime 2 (0.1 MW/s) intact b2b_drops: C1 @ {int(e1.tau_s)} s chopper {rnd(e1.e_chopper_kwh)} kWh vs C2 @ {int(e2.tau_s)} s {rnd(e2.e_chopper_kwh)} kWh.",
         transform=axS.transAxes, fontsize=9.5, va="center", color=INK, bbox=dict(boxstyle="round,pad=0.5", fc="#f6f6f6", ec=GRID))
os.makedirs(OUT, exist_ok=True)
fig.savefig(os.path.join(OUT, "13_exp4f_closure_audit.png"), dpi=DPI_PNG)
print("ok", ref, fcr, c1, c2, c2b, tau, dgap, gb_v, vlo, vhi, e1.e_chopper_kwh, e2.e_chopper_kwh, ok)
