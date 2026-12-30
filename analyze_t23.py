"""Analyse run_t23.py output: per controller, regret of common intervals, fixed pairs and the
two-clock rule against the best COMMON interval per configuration (headroom configs only);
negative regret = better than any common interval. Also U-shape shares and the common rule."""
import json, numpy as np, pandas as pd
import edgesim2 as e, analyze_study as a, run_t23 as R
SLA = R.SLA; KEY = ["C", "peak", "a", "pattern", "contention"]
d = pd.read_csv("v4/t23_sim.csv")
rng = np.random.default_rng(5)
def ci(x):
    x = np.asarray(x); b = rng.choice(x, (10000, len(x))).mean(1); return np.percentile(b, [2.5, 97.5])
out = []
for ctrl, g in d.groupby("controller"):
    e.COST.clear(); e.COST.update(R.COSTS[ctrl])
    com = g[g.arm == "common"].groupby(KEY + ["Dm"]).violation_rate.mean().unstack("Dm")
    pair = g[g.arm != "common"].groupby(KEY + ["Dm", "Da"]).violation_rate.mean()
    rows = []
    for key, c in com.iterrows():
        C, pk, ap, pat, cont = key; e.ANALYSED_PER_POD = ap
        h = a.headroom(C, pk, cont, SLA[cont], e.P(C=C))
        if h <= 0: continue
        best = c.min()
        ev = pair.xs(key, level=KEY) if True else None            # every evaluated (Dm, Da) pair of this config
        best_all = min(best, ev.min()); bp = ev.idxmin()
        r = dict(zip(KEY, key), best=best, best_D=int(c.idxmin()), best_any=best_all,
                 best_pair=(f"{bp[0]}/{bp[1]}" if ev.min() < best else f"{int(c.idxmin())}/{int(c.idxmin())}"),
                                 U5=int(c[1] > best + .05 and c[60] > best + .05))
        for D in c.index: r[f"c{D}"] = (c[D] - best) * 100
        for Dm, Da in ((1, 5), (1, 10), (2, 10)): r[f"p{Dm}_{Da}"] = (pair[key + (Dm, Da)] - best) * 100
        for k in R.KS:
            Dc, _, _ = a.rule(C, pk, 1, cont, SLA[cont], k)
            r[f"rule_common{k}"] = (c[Dc] - best) * 100 if Dc else np.nan
            p, _ = R.rule2(C, pk, cont, SLA[cont], k)
            if p is None: r[f"rule_split{k}"] = np.nan
            else:
                v = c[p[0]] if p[0] == p[1] else pair[key + p]
                r[f"rule_split{k}"] = (v - best) * 100; r[f"pick{k}"] = f"{p[0]}/{p[1]}"
        # C04: regret of every choice also against the best evaluated interval pair (common or split)
        for col in [x for x in list(r) if x.startswith(("c", "p", "rule_")) and x not in ("contention", "pattern", "peak")]:
            if isinstance(r[col], float) and not np.isnan(r[col]):
                r[col + "_vsbestpair"] = r[col] + (best - best_all) * 100
        rows.append(r)
    s = pd.DataFrame(rows); s.to_csv(f"v4/t23_summary_{ctrl}.csv", index=False)
    print(f"== {ctrl}: {len(s)} headroom configs; best common violation {s.best.mean()*100:.1f}%")
    print("U5 share by a:", s.groupby("a").U5.mean().round(2).to_dict())
    cols = [f"c{D}" for D in (1, 2, 5, 10)] + ["p1_5", "p1_10", "p2_10"] + [f"rule_common{k}" for k in R.KS] + [f"rule_split{k}" for k in R.KS]
    print(s[cols].mean().round(2).to_string())
    vb = [c + "_vsbestpair" for c in cols if c + "_vsbestpair" in s]
    print("regret against the best EVALUATED pair (common or split):"); print(s[vb].mean().round(2).to_string())
    print("best evaluated choice is a split pair in", round((s.best_any < s.best - 1e-12).mean() * 100), "% of configs; gap", round((s.best - s.best_any).mean() * 100, 2), "pts")
    print("by a:"); print(s.groupby("a")[cols].mean().round(2).to_string())
    for k in R.KS:
        dif = (s[f"rule_split{k}"] - s[f"rule_common{k}"]).dropna(); lo, hi = ci(dif)
        b5 = (s[f"rule_split{k}"] - s.c5).dropna(); l5, h5 = ci(b5)
        print(f"kappa {k}: split - common rule {dif.mean():+.2f} [{lo:+.2f},{hi:+.2f}] n={len(dif)}; split - fixed 5 s {b5.mean():+.2f} [{l5:+.2f},{h5:+.2f}]; picks {s[f'pick{k}'].value_counts().head(6).to_dict()}")
