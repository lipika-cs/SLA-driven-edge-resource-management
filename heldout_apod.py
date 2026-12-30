"""Held-out check of kappa on the analysed-series design (window re-fit)."""
import json
import numpy as np, pandas as pd
import edgesim2 as e, analyze_study as a
SLA = {"node": 200.0, "replica": 129.194805}
FIT = json.load(open("cost_v3.json"))["window"]
e.COST.clear(); e.COST.update({k: FIT[k] for k in ("n0", "p", "r", "u", "qa", "H")})
d = pd.concat([pd.read_csv("v4/study_apod.csv"), pd.read_csv("v4/study_apod_w60.csv")])
m = d.groupby(["C", "peak", "a", "W", "pattern", "contention", "D"]).violation_rate.mean().unstack("D")
KS = [0.25, 0.35, 0.5, 0.75, 1.0]
rows = []
for key, c in m.iterrows():
    C, peak, ap, W, pat, cont = key
    e.ANALYSED_PER_POD = ap
    r = dict(C=C, peak=peak, a=ap, W=W, pattern=pat, contention=cont)
    for k in KS:
        D, h, S = a.rule(C, peak, 1, cont, SLA[cont], k)
        r[k] = (c[D] - c.min()) if D is not None else float('nan'); r["h"] = h
    rows.append(r)
s = pd.DataFrame(rows); s = s[s.h > 0]
print("in-sample mean regret by kappa:", {k: round(s[k].mean() * 100, 2) for k in KS})
for col, A, B in [("C", 2, 4), ("C", 4, 2), ("pattern", "periodic", "random"), ("pattern", "random", "periodic"),
                  ("W", 60, 120), ("W", 120, 60), ("a", 3, 48), ("a", 48, 3)]:
    tr, te = s[s[col] == A], s[s[col] == B]
    k = min(KS, key=lambda k: tr[k].mean())
    print(f"{col}: {A} -> {B}: kappa {k}, mean {te[k].mean()*100:.2f}, within1 {(te[k] <= 0.01).mean()*100:.0f}%")
