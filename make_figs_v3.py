"""Figures for the revised paper (cost model v3): Fig. 3 cost (three panels), Fig. 4 SLA curves,
Fig. 5 regret, Fig. 6 cadence ablation. Grayscale. Writes figs/*.pdf|png."""
import json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6, "lines.linewidth": 1.0,
                     "legend.frameon": False, "pdf.fonttype": 42})
DS = [1, 2, 5, 10, 15, 30, 60]
C3 = json.load(open("cost_v3.json"))
def save(fig, name):
    for ext in ("pdf", "png"): fig.savefig(f"figs/{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
def load(f, design=None):
    d = pd.read_csv(f)
    for c, v in (("design", design), ("spp", 120), ("a", 3), ("H", 120)):
        if c not in d: d[c] = v
    return d
def model(c, D, S, A, Q, H=120):
    return (c["n0"] + c["p"] * S + c["r"] * A + c["u"] * Q) / D + c["qa"] * H * A / D ** 2

def fig3():
    d = pd.concat([load("cost.csv", "window"), load("cost_incremental.csv", "incremental"), load("split.csv"), load("breadth.csv")])
    an = d[d.process == "analytics"].groupby(["design", "rep", "card", "interval_s", "spp", "a", "H"]).cpu_cores.sum()
    d = d.groupby(["design", "rep", "card", "interval_s", "spp", "a", "H"]).cpu_cores.sum().to_frame("cpu").join(an.rename("ana")).reset_index()
    d = d.groupby(["design", "card", "interval_s", "spp", "a", "H"]).agg(cpu=("cpu", "mean"), ana=("ana", "max")).reset_index()
    fig, ax = plt.subplots(1, 3, figsize=(7.16, 2.5), sharey=True)
    Dx = np.logspace(0, np.log10(60), 100)
    mk = {(22, 120, 3): "o", (88, 120, 3): "s", (352, 120, 3): "^", (22, 480, 3): "D", (88, 480, 3): "v",
          (22, 1920, 3): "x", (22, 120, 12): "P", (22, 120, 48): "*"}
    panels = [(ax[0], "window", lambda t: (t.a == 3) & (t.H == 120), "(a) Window re-fit: pods and series"),
              (ax[1], "window", lambda t: (t.card == 1) & (t.spp == 120) & (t.H == 120), "(b) Window re-fit: breadth a"),
              (ax[2], "incremental", lambda t: t.H == 120, "(c) Incremental")]
    for a_, des, sel, title in panels:
        t = d[(d.design == des) & sel(d)]
        for (card, spp, a), g in t.groupby(["card", "spp", "a"]):
            pods = 22 * card; S, A = pods * spp + 677, a * pods
            m = mk.get((pods, spp, a), "o")
            cen = g.ana >= 0.90
            a_.plot(g.interval_s[~cen], g.cpu[~cen], m, color="black", mfc="white" if m not in "x*P" else "black", ms=4,
                    label=f"{pods} pods, {spp}/pod" + (f", a={a}" if a != 3 else ""))
            if cen.any(): a_.plot(g.interval_s[cen], g.cpu[cen], m, color="0.6", ms=5)
            a_.plot(Dx, model(C3[des], Dx, S, A, a), "-", color="0.55", lw=0.7)
        a_.set_xscale("log"); a_.set_yscale("log"); a_.set_xticks([1, 2, 5, 10, 30, 60]); a_.set_xticklabels([1, 2, 5, 10, 30, 60])
        a_.set_title(title, fontsize=7.5); a_.set_xlabel("Interval D (s)"); a_.legend(fontsize=5, loc="lower left")
    ax[0].set_ylabel("Monitoring CPU (cores)")
    save(fig, "fig3_cost")

def fig_h():
    d = load("breadth.csv"); d = d[(d.design == "window") & (d.a == 12)]
    g = d.groupby(["H", "interval_s", "rep"]).cpu_cores.sum().groupby(["H", "interval_s"]).mean().unstack()
    return g

def fig4(sw, si):
    LS = {3: ("-", "o"), 12: ("--", "s"), 48: (":", "^")}
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.4), sharey=True)
    for ax, s, title in [(axes[0], sw, "(a) Window re-fit analytics"), (axes[1], si, "(b) Incremental analytics")]:
        t = s[s.h > 0]
        for ap, g in t.groupby("a"):
            R = g[[f"r{D}" for D in DS]].values * 100; ls, mk = LS[ap]
            ax.plot(DS, np.median(R, 0), ls, marker=mk, ms=3, color="black", mfc="white", label=f"a = {ap} (n={len(g)})")
            ax.fill_between(DS, np.percentile(R, 25, 0), np.percentile(R, 75, 0), color="0.88", lw=0)
        ax.set_xscale("log"); ax.set_xticks(DS); ax.set_xticklabels(DS)
        ax.set_xlabel("Interval D (s)"); ax.set_title(title, fontsize=8)
    axes[0].set_ylabel("Violation rate above best (pts)"); axes[0].legend(fontsize=6.5, loc="upper center")
    save(fig, "fig4_sla_curve")

def fig5(sw):
    t = sw[sw.h > 0]
    cols = [("r1", "Fixed 1 s\n(≈ free-telemetry)"), ("r2", "Fixed 2 s"), ("r5", "Fixed 5 s"), ("r_rule", "Headroom rule\n(κ = 0.5)")]
    fig, ax = plt.subplots(figsize=(3.5, 2.6)); x = np.arange(len(cols)); w = 0.26
    for j, (ap, fc) in enumerate([(3, "white"), (12, "0.7"), (48, "0.3")]):
        g = t[t.a == ap]; mean = [g[c].mean() * 100 for c, _ in cols]; p90 = [g[c].quantile(0.9) * 100 for c, _ in cols]
        ax.bar(x + (j - 1) * w, mean, w, color=fc, edgecolor="black", lw=0.6, label=f"a = {ap}")
        ax.errorbar(x + (j - 1) * w, mean, yerr=[np.zeros(len(cols)), np.clip(np.subtract(p90, mean), 0, None)],
                    fmt="none", ecolor="black", elinewidth=0.6, capsize=1.5)
    ax.set_xticks(x); ax.set_xticklabels([l for _, l in cols], fontsize=6.5); ax.set_ylabel("Regret (percentage points)")
    ax.legend(fontsize=6.5, loc="upper right", title="Window re-fit", title_fontsize=6.5)
    save(fig, "fig5_regret")

def fig6(ab):
    m = ab.groupby(["a", "mode", "D"]).violation_rate.mean().unstack("D") * 100
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.3), sharey=True)
    st = {"scrape": ("-", "o"), "analytics": ("--", "s"), "controller": ("-.", "^"), "all": (":", "D")}
    for ax, a in zip(axes, (3, 48)):
        for mode, (ls, mk) in st.items():
            ax.plot([1, 2, 5, 15], m.loc[(a, mode)].values, ls, marker=mk, ms=3, color="black", mfc="white",
                    label={"scrape": "vary scrape only", "analytics": "vary analytics only",
                           "controller": "vary controller only", "all": "vary all (main study)"}[mode])
        ax.set_xscale("log"); ax.set_xticks([1, 2, 5, 15]); ax.set_xticklabels([1, 2, 5, 15])
        ax.set_xlabel("Varied interval (s); others fixed at 5 s"); ax.set_title(f"({'ab'[a == 48]}) a = {a}", fontsize=8)
    axes[0].set_ylabel("Violation rate (%)"); axes[1].legend(fontsize=6, loc="upper right")
    save(fig, "fig6_ablation")

if __name__ == "__main__":
    fig3()
    print(fig_h().round(3))
    sw = pd.read_csv("v4/summary_apod_window.csv"); si = pd.read_csv("v4/summary_apod_incremental.csv")
    fig4(sw, si); fig5(sw); fig6(pd.read_csv("v4/ablation_twoclock.csv"))  # round 3: measured two-clock cost model
