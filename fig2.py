"""Fig. 2 concept (illustrative shapes, not data): staleness cost rises with D;
monitoring overhead falls with D; with broad re-fit analytics the sum has an interior minimum."""
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6})
D = np.logspace(0, np.log10(60), 200)
stale = 0.5 * D
narrow = 0.15 / D**2
broad = 60.0 / D**2
fig, ax = plt.subplots(figsize=(3.5, 2.9))
ax.plot(D, stale, ":", color="black", lw=1, label="staleness cost (late scaling)")
ax.plot(D, broad, "--", color="0.45", lw=1, label="overhead, broad re-fit analytics")
ax.plot(D, narrow, "--", color="0.75", lw=1, label="overhead, narrow analytics")
for y, c, lab in [(stale + broad, "black", "total, broad"), (stale + narrow, "0.6", "total, narrow")]:
    ax.plot(D, y, "-", color=c, lw=1.2, label=lab)
    i = np.argmin(y); ax.plot(D[i], y[i], "o", color=c, ms=4, mfc="white")
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_ylim(0.08, 80); ax.minorticks_off()
ax.set_xticks([1, 2, 5, 10, 30, 60]); ax.set_xticklabels([1, 2, 5, 10, 30, 60]); ax.set_yticks([])
ax.set_xlabel("Monitoring interval D (s)"); ax.set_ylabel("SLA cost (illustrative)")
ax.legend(fontsize=6, loc="upper center", bbox_to_anchor=(0.5, -0.28), ncol=2)
fig.tight_layout()
for ext in ("pdf", "png"): fig.savefig(f"../figs/fig2_concept.{ext}", dpi=300, bbox_inches="tight")
