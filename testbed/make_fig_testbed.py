"""Fig. 7: k3s testbed. (a) 2-core node: violation rate vs interval (all reps), a = 12 and 48, with the
deployed two-clock pairs (1 s scrape, analytics every Da s) at x = Da; (b) 1-core node, a = 12.
Error bars: 95% bootstrap interval over runs. Grayscale."""
import sys, json
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "serif", "font.size": 8})
rng = np.random.default_rng(5)
def ci(x):
    x = np.asarray(x); b = x[rng.integers(0, len(x), (5000, len(x)))].mean(1); return np.percentile(b, [2.5, 97.5])
r2 = pd.read_csv("report_heldout/runs_all.csv"); r1 = pd.read_csv("report_1core/runs_all.csv")
fig, ax = plt.subplots(1, 2, figsize=(7.0, 2.5), sharey=False)
def curve(a_, q, mk, ls, lab):
    g = q.groupby("D").viol; m = g.mean() * 100; e = np.array([ci(v * 100) for _, v in g])
    a_.errorbar(m.index, m.values, yerr=[m.values - e[:, 0], e[:, 1] - m.values], color="k", marker=mk, ls=ls, ms=4, lw=1, capsize=2, mfc="white" if mk == "s" else "k", label=lab)
au = r2[r2["mode"] == "auto"]; com = au[au.D == au.Da]
curve(ax[0], com[com.a == 12], "o", "-", "common interval, a = 12")
curve(ax[0], com[com.a == 48], "s", "--", "common interval, a = 48")
tc = au[(au.D != au.Da)]
for Da, q in tc.groupby("Da"):
    m = q.viol.mean() * 100; e = ci(q.viol * 100)
    ax[0].errorbar([Da], [m], yerr=[[m - e[0]], [e[1] - m]], color="0.35", marker="^", ms=6, capsize=2, ls="none",
                   label="two-clock, 1 s scrape, a = 48" if Da == 5 else None)
bl = r2[r2["mode"] == "baseline"].viol.mean() * 100
ax[0].axhline(bl, color="0.6", lw=0.8, ls=":", label="no monitoring")
au1 = r1[r1["mode"] == "auto"]; curve(ax[1], au1, "o", "-", "common interval, a = 12")
b1 = r1[r1["mode"] == "baseline"]
if len(b1): ax[1].axhline(b1.viol.mean() * 100, color="0.6", lw=0.8, ls=":", label="no monitoring")
for a_, t in zip(ax, ("(a) 2 cores; x = analytics interval for two-clock", "(b) 1 core")):
    a_.set_xscale("log"); a_.set_xticks([1, 2, 5, 10, 30]); a_.set_xticklabels(["1", "2", "5", "10", "30"])
    a_.set_xlabel("Interval (s)"); a_.set_ylabel("SLA violation rate (%)"); a_.set_title(t, fontsize=8); a_.legend(frameon=False, fontsize=6.5)
fig.tight_layout(); fig.savefig("fig7_testbed.png", dpi=300); fig.savefig("fig7_testbed.pdf")
print("ok")
