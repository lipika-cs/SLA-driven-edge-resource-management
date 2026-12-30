"""Cost model v3 (after broad-analytics measurements):
m = (n0 + p*S + r*A + u*Q)/D + q*H*A/D^2, where Q = queries per analytics cycle (one per metric
family read, so Q = a) and A = a x pods. Runs where the analytics process used >= 0.90 core are
censored (capacity-capped) and excluded from the fit. Writes cost_v3.json; prints diagnostics."""
import json
import numpy as np, pandas as pd

def load(f, design=None, a=3, H=120):
    d = pd.read_csv(f)
    for c, v in (("design", design), ("spp", 120), ("a", a), ("H", H)):
        if c not in d: d[c] = v
    an = d[d.process == "analytics"].groupby(["design", "rep", "card", "interval_s", "spp", "a", "H"]).cpu_cores.sum()
    tot = d.groupby(["design", "rep", "card", "interval_s", "spp", "a", "H"]).cpu_cores.sum()
    return pd.DataFrame({"cpu": tot, "ana": an}).reset_index()

d = pd.concat([load("cost.csv", "window"), load("cost_incremental.csv", "incremental"), load("split.csv"),
               load("breadth.csv")], ignore_index=True)
d["pods"] = 22 * d.card; d["S"] = d.pods * d.spp; d["A"] = d.a * d.pods; d["Q"] = d.a
d["censored"] = d.ana >= 0.90
out = {}
for des in ("window", "incremental"):
    t = d[(d.design == des) & ~d.censored].copy(); Dv = t.interval_s.values
    cols = [1 / Dv, t.S / Dv, t.A / Dv, t.Q / Dv] + ([t.H * t.A / Dv ** 2] if des == "window" else [])
    X = np.column_stack(cols); w = 1 / t.cpu.values
    coef, *_ = np.linalg.lstsq(X * w[:, None], t.cpu.values * w, rcond=None)
    pred = X @ coef; rel = np.abs(pred - t.cpu.values) / t.cpu.values
    r2 = 1 - ((t.cpu - pred) ** 2).sum() / ((t.cpu - t.cpu.mean()) ** 2).sum()
    names = ["n0", "p", "r", "u", "qa"]
    c = dict(zip(names, coef.tolist())); c.setdefault("qa", 0.0); c["H"] = 120.0
    out[des] = dict(c, R2=float(r2), n=int(len(t)), med_rel=float(np.median(rel)), max_rel=float(rel.max()),
                    censored=int((d.design == des).sum() - len(t)))
    print(des, {k: f"{v:.4g}" for k, v in out[des].items()})
    t["pred"] = pred; t["err"] = (pred / t.cpu - 1).round(2)
    print(t[(t.a != 3) | (t.H != 120)][["a", "H", "pods", "interval_s", "rep", "cpu", "pred", "err"]].round(3).to_string())
    # leave-breadth-out: fit without a>3 runs, predict them
    o = (t.a == 3).values
    if (~o).any():
        Xo = X[:, :4] if des == "incremental" else np.delete(X, 3, axis=1)  # without u: Q const in a=3 data
        c2, *_ = np.linalg.lstsq((Xo * w[:, None])[o], (t.cpu.values * w)[o], rcond=None)
        e2 = np.abs(Xo[~o] @ c2 - t.cpu.values[~o]) / t.cpu.values[~o]
        print("  model without query term, fitted on a=3 only -> error on broad runs: median %.2f max %.2f" % (np.median(e2), e2.max()))
print("censored runs:", d[d.censored][["design", "a", "pods", "interval_s", "rep", "cpu", "ana"]].round(3).to_string())
json.dump(out, open("cost_v3.json", "w"), indent=1)
