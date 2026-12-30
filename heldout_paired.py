"""T01: kappa and the best fixed interval are chosen on the SAME training configurations
and evaluated on the SAME held-out configurations. Reports paired regret difference
(rule - fixed) with a bootstrap 95% CI, per split and pooled over splits."""
import json, numpy as np, pandas as pd
import edgesim2 as e, analyze_study as a
SLA = {"node": 200.0, "replica": 129.194805}
FIT = json.load(open("cost_v3.json"))["window"]
e.COST.clear(); e.COST.update({k: FIT[k] for k in ("n0", "p", "r", "u", "qa", "H")})
d = pd.concat([pd.read_csv("v4/study_apod.csv"), pd.read_csv("v4/study_apod_w60.csv")])
m = d.groupby(["C", "peak", "a", "W", "pattern", "contention", "D"]).violation_rate.mean().unstack("D")
KS = [0.25, 0.35, 0.5, 0.75, 1.0]; DS = list(m.columns)
rows = []
for key, c in m.iterrows():
    C, peak, ap, W, pat, cont = key; e.ANALYSED_PER_POD = ap
    r = dict(C=C, peak=peak, a=ap, W=W, pattern=pat, contention=cont)
    for k in KS:
        D, h, S = a.rule(C, peak, 1, cont, SLA[cont], k)
        r[f"k{k}"] = (c[D] - c.min()) if D is not None else np.nan; r["h"] = h
    for D in DS: r[f"d{D}"] = c[D] - c.min()
    rows.append(r)
s = pd.DataFrame(rows); s = s[s.h > 0]
rng = np.random.default_rng(1)
def ci(x, B=10000):
    x = np.asarray(x); b = rng.choice(x, (B, len(x))).mean(1); return np.percentile(b, [2.5, 97.5])
splits = [("C", 2, 4), ("C", 4, 2), ("pattern", "periodic", "random"), ("pattern", "random", "periodic"),
          ("W", 60, 120), ("W", 120, 60), ("a", 3, 48), ("a", 48, 3)]
out, pool, cl = [], [], []
for col, A, B in splits:
    tr, te = s[s[col] == A], s[s[col] == B]
    k = min(KS, key=lambda k: tr[f"k{k}"].mean()); D = min(DS, key=lambda D: tr[f"d{D}"].mean())
    rr, rf = te[f"k{k}"].values * 100, te[f"d{D}"].values * 100; diff = rr - rf; pool.append(diff)
    cl.append(te[["C", "peak", "a", "W", "pattern", "contention"]].assign(diff=diff, split=f"{col} {A}->{B}"))
    lo, hi = ci(diff)
    out.append(dict(split=f"{col} {A}->{B}", n=len(te), kappa=k, fixed_D=D, rule=rr.mean().round(2), fixed=rf.mean().round(2),
                    diff=diff.mean().round(2), lo=round(lo, 2), hi=round(hi, 2), rule_w1=(rr <= 1).mean().round(2), fixed_w1=(rf <= 1).mean().round(2)))
o = pd.DataFrame(out); print(o.to_string(index=False)); o.to_csv("v4/heldout_paired.csv", index=False)
# C01: a configuration is held out in several splits, so the 440 split-level evaluations are not
# independent. Average each configuration's paired difference over the splits that hold it out, then
# bootstrap over the unique configurations (cluster bootstrap).
K = ["C", "peak", "a", "W", "pattern", "contention"]
def pooled(frames, label):
    c = pd.concat(frames).groupby(K)["diff"].mean().values; lo, hi = ci(c)
    print(f"{label}: {len(c)} unique held-out configurations, mean rule-fixed {c.mean():.2f} pts, cluster-bootstrap CI [{lo:.2f}, {hi:.2f}]")
    return dict(label=label, n_configs=len(c), mean=round(c.mean(), 2), lo=round(lo, 2), hi=round(hi, 2))
res = [pooled(cl, "all 8 splits"), pooled([f for f in cl if not f.split.iloc[0].startswith("a ")], "without the two breadth splits")]
pd.DataFrame(res).to_csv("v4/heldout_paired_pooled.csv", index=False)
print("macro mean over splits: rule", o.rule.mean().round(2), "fixed", o.fixed.mean().round(2))
