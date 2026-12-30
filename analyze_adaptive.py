import sys, numpy as np, pandas as pd
rng = np.random.default_rng(1)
def go(adf, sfile):
    a = pd.read_csv(adf); s = pd.read_csv(sfile)
    m = a.groupby(["C","peak","a","W","pattern","contention","delta"]).agg(v=("violation_rate","mean"), mD=("mean_D","mean")).reset_index()
    t = m.merge(s[["C","peak","a","W","pattern","contention","best","h","r_rule","r2"]], on=["C","peak","a","W","pattern","contention"])
    t["reg"] = (t.v - t.best).clip(lower=0)  # adaptive is off-grid; clip at best-on-grid
    t["neg"] = t.v < t.best - 1e-9
    t = t[t.h > 0]
    for d, g in t.groupby("delta"):
        b = [rng.choice(g.reg.values, len(g)).mean() for _ in range(3000)]
        print(f"delta {d}: mean regret {g.reg.mean()*100:.1f} CI {np.percentile(b,[2.5,97.5]).round(3)*100} p90 {g.reg.quantile(.9)*100:.1f} "
              f"within1 {(g.reg<=.01).mean()*100:.0f}% meanD {g.mD.mean():.1f} beat-best {g.neg.mean()*100:.0f}% by a {(g.groupby('a').reg.mean()*100).round(1).to_dict()}")
go(sys.argv[1], sys.argv[2])
