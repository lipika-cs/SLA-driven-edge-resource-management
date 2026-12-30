"""Summaries for the analysed-series design (a = 3, 12, 48 series re-fit per pod).
Writes summary_apod_window.csv, summary_apod_inc.csv and prints the headline numbers."""
import json
import numpy as np, pandas as pd
import edgesim2 as e, analyze_study as a

DS = a.DS
SLA = {"node": 200.0, "replica": 129.194805}
FIT = json.load(open("cost_v3.json"))
free = pd.read_csv("v4/free.csv")
fcur = free.groupby(["C", "peak", "W", "pattern", "contention", "D"]).violation_rate.mean()
rng = np.random.default_rng(1)

def ci(v):
    b = [rng.choice(v, len(v)).mean() for _ in range(5000)]
    return np.percentile(b, [2.5, 97.5])

def summarise(df, design):
    e.COST.clear(); e.COST.update({k: FIT[design][k] for k in ("n0", "p", "r", "u", "qa", "H")})
    m = df.groupby(["C", "peak", "a", "W", "pattern", "contention", "D"]).violation_rate.mean().unstack("D")
    sd = df.groupby(["C", "peak", "a", "W", "pattern", "contention", "D"]).violation_rate.std().mean()
    rows = []
    for key, c in m.iterrows():
        C, peak, ap, W, pat, cont = key
        e.ANALYSED_PER_POD = ap
        D, h, S = a.rule(C, peak, 1, cont, SLA[cont], 0.5)
        fD = int(fcur.loc[(C, peak, W, pat, cont)].idxmin())
        best = c.min()
        r = dict(C=C, peak=peak, a=ap, W=W, pattern=pat, contention=cont, h=h, best=best,
                 best_D=int(c.idxmin()), rule_D=D, free_D=fD,
                 rule_status="ok" if D is not None else ("INFEASIBLE_MEAN_MODEL" if h <= 0 else "NO_SAFE_INTERVAL_ON_GRID"),
                 r_rule=(c[D] - best) if D is not None else np.nan, r_free=c[fD] - best)
        for d in DS:
            r[f"r{d}"] = c[d] - best
        for th in (2, 5, 10):
            r[f"U{th}"] = int(c[1] > best + th / 100 and c[60] > best + th / 100)
        rows.append(r)
    s = pd.DataFrame(rows)
    s.to_csv(f"v4/summary_apod_{design}.csv", index=False)
    t = s[s.h > 0]
    print(f"== {design}: {len(s)} configs, {len(t)} with headroom; seed sd {sd*100:.1f} pts")
    print(" U-shape % by a:", (s.groupby("a")[["U2", "U5", "U10"]].mean() * 100).round(0).to_dict("index"))
    print(" U5 by a x contention:", (s.groupby(["a", "contention"]).U5.mean() * 100).round(0).to_dict())
    cols = ["r1", "r2", "r5", "r15", "r60", "r_free", "r_rule"]
    print(" mean regret by a:\n", (t.groupby("a")[cols].mean() * 100).round(1).to_string())
    print(" p90 regret by a:\n", (t.groupby("a")[cols].quantile(0.9) * 100).round(1).to_string())
    print(" within 1 pt by a:\n", (t.groupby("a")[cols].apply(lambda g: (g <= 0.01).mean()) * 100).round(0).to_string())
    allm = {c: round(t[c].mean() * 100, 2) for c in cols}
    print(" overall mean:", allm)
    bestfix = min(DS, key=lambda d: t[f"r{d}"].mean())
    print(" best fixed in hindsight:", bestfix, round(t[f"r{bestfix}"].mean() * 100, 2), "CI", (ci(t[f"r{bestfix}"].values) * 100).round(2))
    print(" rule CI", (ci(t.r_rule.values) * 100).round(2), " 1 s CI", (ci(t.r1.values) * 100).round(2))
    d = (t[f"r{bestfix}"] - t.r_rule).values
    print(" best-fixed minus rule:", round(d.mean() * 100, 2), "CI", (ci(d) * 100).round(2), "rule worse in", int((d < -0.01).sum()))
    print(" rule status:", s.rule_status.value_counts().to_dict())
    print(" free pick values:", s.free_D.value_counts().to_dict(), " rule D:", t.rule_D.value_counts().sort_index().to_dict())
    nh = s[s.h <= 0]
    if len(nh):
        print(" no headroom:", len(nh), "best viol mean", round(nh.best.mean() * 100, 1), "mean regret by D",
              {d: round(nh[f"r{d}"].mean() * 100, 1) for d in DS})
    return s

w = pd.concat([pd.read_csv("v4/study_apod.csv"), pd.read_csv("v4/study_apod_w60.csv")])
summarise(w, "window")
summarise(pd.read_csv("v4/study_apod_inc.csv"), "incremental")
