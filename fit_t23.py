"""Review round 3.
T03: fit the two-clock model
    m = (ns + p*S)/Dm + (na + r*A + u*Q)/Da + q*H*A/(Dm*Da)
to all window re-fit runs (diagonal Dm = Da from the v3 data and v4/t23.csv, off-diagonal from
v4/t23.csv). Also fits the alternative q*H*A/Da^2 (history read at the analytics step) and reports
leave-one-out error on the off-diagonal runs for both.
T02: CPU of the linear-trend forecaster vs Holt at matched points; refit of the analytics terms for
the linear forecaster (ns, na, p fixed from the two-clock fit). Writes cost_t23.json."""
import json, numpy as np, pandas as pd
from scipy.optimize import nnls
def load(f, a=3, H=120):
    d = pd.read_csv(f)
    for c, v in (("spp", 120), ("a", a), ("H", H), ("forecaster", "holt"), ("task", "v3")):
        if c not in d: d[c] = v
    if "Dm" not in d: d["Dm"] = d.interval_s; d["Da"] = d.interval_s
    if "design" in d: d = d[d.design == "window"]
    k = ["task", "forecaster", "rep", "card", "Dm", "Da", "spp", "a", "H"]
    an = d[d.process == "analytics"].groupby(k).cpu_cores.sum(); tot = d.groupby(k).cpu_cores.sum()
    return pd.DataFrame({"cpu": tot, "ana": an}).reset_index()
d = pd.concat([load("cost.csv"), load("split.csv"), load("breadth.csv"), load("v4/t23.csv")], ignore_index=True)
d["pods"] = 22 * d.card; d["S"] = d.pods * d.spp; d["A"] = d.a * d.pods; d["Q"] = d.a
d = d[d.ana < 0.90]
def X(t, form):
    Dm, Da = t.Dm.values, t.Da.values
    last = t.H * t.A / (Dm * Da) if form == "DmDa" else t.H * t.A / Da ** 2
    return np.column_stack([1 / Dm, t.S / Dm, 1 / Da, t.A / Da, t.Q / Da, last])
def fit(t, form):
    w = 1 / t.cpu.values; c, _ = nnls(X(t, form) * w[:, None], t.cpu.values * w); return c
h = d[d.forecaster == "holt"].reset_index(drop=True)
off = (h.Dm != h.Da).values
res = {}
for form in ("DmDa", "Da2"):
    c = fit(h, form); pred = X(h, form) @ c; rel = np.abs(pred / h.cpu - 1)
    loo = []
    for i in np.where(off)[0]:
        ci = fit(h.drop(i), form); loo.append(abs((X(h.iloc[[i]], form) @ ci)[0] / h.cpu.iloc[i] - 1))
    r2 = 1 - ((h.cpu - pred) ** 2).sum() / ((h.cpu - h.cpu.mean()) ** 2).sum()
    err = pred - h.cpu.values
    res[form] = dict(zip(["ns", "p", "na", "r", "u", "q"], c.tolist()), H=120.0, R2=float(r2), n=int(len(h)),
                     MAE=float(np.abs(err).mean()), RMSE=float(np.sqrt((err ** 2).mean())),
                     med_rel=float(rel.median()), max_rel=float(rel.max()), n_off=int(off.sum()),
                     loo_off_med=float(np.median(loo)), loo_off_max=float(np.max(loo)))
    print(form, {k: f"{v:.4g}" for k, v in res[form].items()})
    if form == "DmDa":
        t = h[off].assign(pred=pred[off]); t["err"] = (t.pred / t.cpu - 1).round(2)
        print(t[["a", "Dm", "Da", "cpu", "ana", "pred", "err"]].round(3).to_string())
# T02: linear vs Holt at matched points (t23 only)
t2 = d[(d.task == "T02")].pivot_table(index=["a", "Dm"], columns="forecaster", values=["cpu", "ana"])
print("T02 matched (cores):"); print(t2.round(3).to_string())
c = res["DmDa"]; L = d[d.forecaster == "linear"]
base = (c["ns"] + c["p"] * L.S) / L.Dm + c["na"] / L.Da
Y = (L.cpu - base).values; w = 1 / L.cpu.values
Xl = np.column_stack([L.A / L.Da, L.Q / L.Da, L.H * L.A / (L.Dm * L.Da)])
cl, _ = nnls(Xl * w[:, None], Y * w); pl = base + Xl @ cl
print("linear forecaster terms r,u,q:", cl, "rel err", np.abs(pl / L.cpu - 1).round(3).tolist())
# C02: goodness of fit of the linear-forecaster model, stored separately from the Holt fit
y = L.cpu.values; e = pl.values - y
lin = dict(R2=float(1 - (e ** 2).sum() / ((y - y.mean()) ** 2).sum()), MAE=float(np.abs(e).mean()),
           RMSE=float(np.sqrt((e ** 2).mean())), med_rel=float(np.median(np.abs(e / y))), max_rel=float(np.max(np.abs(e / y))),
           n=int(len(L)), n_params_fitted=3)
# leave-one-out for the six linear runs
loo = []
for i in range(len(L)):
    m = np.ones(len(L), bool); m[i] = False
    ci, _ = nnls((Xl * w[:, None])[m], (Y * w)[m]); loo.append(abs((base.values[i] + Xl[i] @ ci) / y[i] - 1))
lin.update(loo_med=float(np.median(loo)), loo_max=float(np.max(loo)))
print("linear forecaster fit:", {k: round(v, 4) for k, v in lin.items()})
res["linear"] = dict(ns=res["DmDa"]["ns"], p=res["DmDa"]["p"], na=res["DmDa"]["na"], H=120.0,
                     r=float(cl[0]), u=float(cl[1]), q=float(cl[2]), **lin)
json.dump(res, open("cost_t23.json", "w"), indent=1)
