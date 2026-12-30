"""Revision analyses on v4 data: absolute violation rates, cadence ablation, forecast-driven
controller, replica-cap binding. Prints the numbers used in Section 5."""
import json
import numpy as np, pandas as pd
import edgesim2 as e, analyze_study as a
rng = np.random.default_rng(1)
SLA = {"node": 200.0, "replica": 129.194805}
DS = a.DS
K = ["C", "peak", "a", "W", "pattern", "contention"]
def ci(v):
    b = [rng.choice(v, len(v)).mean() for _ in range(4000)]
    return np.percentile(b, [2.5, 97.5])

# --- absolute violation rates, window re-fit, configurations with headroom ---
d = pd.concat([pd.read_csv("v4/study_apod.csv"), pd.read_csv("v4/study_apod_w60.csv")])
v = d.groupby(K + ["D"]).violation_rate.mean().unstack("D")
s = pd.read_csv("v4/summary_apod_window.csv").set_index(K).join(v)
t = s[s.h > 0].copy()
t["v_rule"] = [t.loc[i, int(t.loc[i, "rule_D"])] if pd.notna(t.loc[i, "rule_D"]) else np.nan for i in t.index]
print("== absolute violation rate (%), window re-fit, headroom configs, n =", len(t))
for name, col in [("best on grid", "best"), ("headroom rule", "v_rule"), ("fixed 2 s", 2), ("fixed 1 s", 1), ("fixed 5 s", 5)]:
    x = t[col] * 100
    print(f"  {name:14s} mean {x.mean():5.1f} (CI {ci(x.values)[0]:.1f}-{ci(x.values)[1]:.1f})  median {x.median():4.1f}  "
          f"zero {(x < 0.05).mean()*100:3.0f}%  <=5% {(x <= 5).mean()*100:3.0f}%")
print("  by a:", (t.groupby(level="a")[["best", "v_rule", 2, 1]].mean() * 100).round(1).to_dict("index"))

# --- ablation ---
ab = pd.read_csv("v4/ablation_twoclock.csv")
m = ab.groupby(["a", "contention", "mode", "D"]).violation_rate.mean().unstack("D") * 100
print("== ablation: violation rate (%) by varied clock (others at 5 s)\n", m.round(1).to_string())
mm = ab.groupby(["a", "mode", "D"]).violation_rate.mean().unstack("D") * 100
print("  pooled over contention/pattern:\n", mm.round(1).to_string())

# --- forecast-driven controller ---
f = pd.read_csv("v4/forecast.csv")
fm = f[f.free == 0].groupby(K + ["D"]).violation_rate.mean().unstack("D")
ff = f[f.free == 1].groupby(["C", "peak", "pattern", "contention", "D"]).violation_rate.mean().unstack("D")
fit = json.load(open("cost_v3.json"))["window"]; e.COST.clear(); e.COST.update({k: fit[k] for k in ("n0", "p", "r", "u", "qa", "H")})
rows = []
for key, c in fm.iterrows():
    C, peak, ap, W, pat, cont = key; e.ANALYSED_PER_POD = ap
    D, h, S = a.rule(C, peak, 1, cont, SLA[cont], 0.5)
    fD = int(ff.loc[(C, peak, pat, cont)].idxmin()); best = c.min()
    rows.append(dict(zip(K, key), h=h, best=best, r1=c[1] - best, r2=c[2] - best, r5=c[5] - best,
                     r_free=c[fD] - best, free_D=fD, r_rule=(c[D] - best) if D else np.nan,
                     U5=int(c[1] > best + .05 and c[60] > best + .05)))
fs = pd.DataFrame(rows); ft = fs[fs.h > 0]
print("== forecast-driven controller (window re-fit, W=120): n =", len(fs), "headroom", len(ft))
print("  U5 by a:", (fs.groupby("a").U5.mean() * 100).round(0).to_dict())
print("  mean regret:", {c: round(ft[c].mean() * 100, 2) for c in ("r1", "r2", "r5", "r_free", "r_rule")},
      "free picks", ft.free_D.value_counts().to_dict())
print("  by a:", (ft.groupby("a")[["r1", "r2", "r_rule"]].mean() * 100).round(1).to_dict("index"))
print("  rule CI", (ci(ft.r_rule.dropna().values) * 100).round(2), "best fixed:",
      min(((c, round(ft[c].mean() * 100, 2)) for c in ("r1", "r2", "r5")), key=lambda x: x[1]))
# reactive vs forecast: best achievable violation (same configs, W=120)
react = v.xs(120, level="W").min(axis=1)
fbest = fm.xs(120, level="W").min(axis=1)
both = pd.concat([react.rename("reactive"), fbest.rename("forecast")], axis=1).dropna()
print("  best-on-grid violation, reactive vs forecast (%):", (both.mean() * 100).round(2).to_dict())

# --- replica cap ---
cp = pd.read_csv("v4/capcheck.csv")
print("== replica cap: share of decisions at R_max: mean %.3f, max %.3f; configs with >5%%: %d of %d" %
      (cp.cap_frac.mean(), cp.cap_frac.max(), (cp.cap_frac > 0.05).sum(), len(cp)))
print("  by peak:", cp.groupby("peak").cap_frac.mean().round(3).to_dict(), " by D:", cp.groupby("D").cap_frac.mean().round(3).to_dict())
print("  forecast runs cap mean:", round(f.cap_frac.mean(), 3))
