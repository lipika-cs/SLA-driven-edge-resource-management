"""Analyse the k3s testbed sweep (review round 3, T04 and T05).
Usage: python analyze_tb.py results calib/calibration.json OUTDIR"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import nnls
res, cal, out = Path(sys.argv[1]), json.load(open(sys.argv[2])), Path(sys.argv[3]); out.mkdir(exist_ok=True)
SLA, W, CYC = cal["sla_ms"], 10, 100
MON = ("prometheus", "node_exporter", "analytics", "autoscaler")
rng = np.random.default_rng(7)

def run(d):
    m = json.loads((d / "meta.json").read_text()); r = pd.read_csv(d / "requests.csv")
    t0, t1 = m["t0"], m["t1"]; q = r[(r.end_ts >= t0) & (r.end_ts < t1)].copy()
    q["lat"] = np.where(q.ok == 1, q.latency_ms, np.inf); q["w"] = ((q.end_ts - t0) // W).astype(int)
    nw = int((t1 - t0) // W); p95w = q.groupby("w").lat.quantile(0.95).reindex(range(nw))
    flags = (p95w.isna() | (p95w > SLA)).astype(float).values
    reps = []
    try:
        for ln in open(d / "autoscaler.jsonl"):
            j = json.loads(ln)
            if "replicas" in j and t0 <= j["t"] < t1: reps.append((j["t"], j["deployment"], j["replicas"]))
    except FileNotFoundError: pass
    pods = pd.DataFrame(reps, columns=["t", "dep", "r"]).groupby("t").r.sum().mean() if reps else 3 * m["cal"]["fixed_replicas"]
    c = m["cores"]
    return dict(run_id=m["run_id"], D=m["D"], mode=m["mode"], a=m["a"], rep=m["rep"], viol=flags.mean(),
                blocks=[flags[i * (CYC // W):(i + 1) * (CYC // W)].mean() for i in range(nw // (CYC // W))],
                p95=q[q.ok == 1].latency_ms.quantile(.95), mean_ms=q[q.ok == 1].latency_ms.mean(), fail=1 - q.ok.mean(),
                rps=len(q) / (t1 - t0), mon=sum(c.get(k, 0) for k in MON), ana=c.get("analytics", 0), prom=c.get("prometheus", 0),
                app=m["pods_cores"], k3s=c["k3s"], loadgen=c["loadgen"], S=m["head_series"], pods=pods, steal=m["steal"])

runs = pd.DataFrame([run(d) for d in sorted(res.iterdir()) if (d / "done").exists()])
runs.drop(columns="blocks").to_csv(out / "runs.csv", index=False)
au, bl = runs[runs["mode"] == "auto"].copy(), runs[runs["mode"] == "baseline"]
L = [f"SLA {SLA} ms (P95 per {W} s window); saturation {cal['saturation_rps']} rps; peak {cal['peak_frac']}, base {cal['base_frac']}.",
     f"runs: {len(au)} with monitoring, {len(bl)} without; max steal {runs.steal.max():.3f}"]
g = au.groupby(["a", "D"]).agg(viol=("viol", "mean"), p95=("p95", "mean"), mon=("mon", "mean"), ana=("ana", "mean"),
                               app=("app", "mean"), pods=("pods", "mean"), n=("run_id", "count"))
g.to_csv(out / "t04_by_condition.csv"); L += ["", "T04 by condition (violation rate, P95 ms, monitoring cores, analytics cores, app cores, mean pods):", g.round(3).to_string()]
if len(bl): L.append(f"no monitoring, 2 fixed replicas: violation {bl.viol.mean():.3f}, P95 {bl.p95.mean():.1f} ms, app cores {bl.app.mean():.2f}")
def boot(a, b, B=10000):
    a, b = np.asarray(a), np.asarray(b); d = a[rng.integers(0, len(a), (B, len(a)))].mean(1) - b[rng.integers(0, len(b), (B, len(b)))].mean(1)
    return a.mean() - b.mean(), *np.percentile(d, [2.5, 97.5])
for av, q in au.groupby("a"):
    by = q.groupby("D").viol.mean(); best = int(by.idxmin()); bl_ = q.groupby("D").blocks.sum()
    u = bool(by[1] > by[best] + .05 and by[max(by.index)] > by[best] + .05)
    L.append(f"a = {av}: violation by D {by.round(3).to_dict()}; best D = {best} s; U-shaped (5 pt): {u}")
    if best != 1:
        dl, lo, hi = boot(bl_[1], bl_[best]); L.append(f"  1 s minus {best} s: {dl:+.3f} (95% CI {lo:+.3f} to {hi:+.3f}), burst-cycle bootstrap, {len(bl_[1])} vs {len(bl_[best])} cycles")
    dmax = max(by.index)
    if best != dmax:
        dl, lo, hi = boot(bl_[dmax], bl_[best]); L.append(f"  {dmax} s minus {best} s: {dl:+.3f} (95% CI {lo:+.3f} to {hi:+.3f})")

# T05a: cost model on the testbed
t = au.dropna(subset=["S"]).copy(); t["A"] = t.a * t.pods; Dv = t.D.values.astype(float)
def X(t, D): return np.column_stack([1 / D, t.S / D, t.A / D, t.a / D, 120 * t.A / D ** 2])
bench = json.load(open(Path(__file__).resolve().parent / "cost_v3.json"))["window"]
mb = X(t, Dv) @ np.array([bench[k] for k in ("n0", "p", "r", "u", "qa")])
k = float(np.sum(mb * t.mon) / np.sum(mb ** 2)); e1 = np.abs(k * mb / t.mon - 1); e0 = np.abs(mb / t.mon - 1)
L += ["", f"T05a bench model, unscaled: median error {np.median(e0):.1%}, max {e0.max():.1%}",
      f"T05a bench model x one speed factor {k:.2f}: median error {np.median(e1):.1%}, max {e1.max():.1%}"]
for wq in (True, False):
    Xt = X(t, Dv) if wq else X(t, Dv)[:, :4]; w = 1 / t.mon.values
    c, _ = nnls(Xt * w[:, None], t.mon.values * w); p = Xt @ c; e = np.abs(p / t.mon - 1)
    r2 = 1 - ((t.mon - p) ** 2).sum() / ((t.mon - t.mon.mean()) ** 2).sum()
    L.append(f"T05a testbed refit {'with' if wq else 'WITHOUT'} the HA/D^2 term: R2 {r2:.3f}, median error {np.median(e):.1%}, max {e.max():.1%}")
t["pred_bench_scaled"] = k * mb
L += ["", "measured vs bench x k (cores):", t.groupby(["a", "D"])[["mon", "pred_bench_scaled"]].mean().round(3).to_string()]

# T05b: headroom rule (Eq. 2) with the node's own background load, fitted on rep 1, scored on rep 2
C = 2.0; peak = cal["saturation_rps"] * cal["peak_frac"]
if len(bl):
    per_rps = float((bl.app / bl.rps).mean()); a_p = per_rps * peak; bg = float((runs.k3s + runs.loadgen).mean())
    h = C * (1 - cal["tau0_ms"] / SLA) - a_p - bg
    L += ["", f"T05b headroom: C = {C}, tau0 = {cal['tau0_ms']} ms, l* = {SLA} ms, a_p = {a_p:.2f} cores ({per_rps*1000:.1f} mcores/rps x {peak:.0f} rps), "
          f"background (k3s + load generator) = {bg:.2f} -> h = {h:.2f} cores"]
    tr, te = t[t.rep == 1], t[t.rep == 2]; mbt = X(tr, tr.D.values.astype(float)) @ np.array([bench[k_] for k_ in ("n0", "p", "r", "u", "qa")])
    k1 = float(np.sum(mbt * tr.mon) / np.sum(mbt ** 2)); rows = []
    for av, q in te.groupby("a"):
        by = q.groupby("D").viol.mean(); S_p, pods_p = tr[tr.a == av].S.max(), tr[tr.a == av].pods.max()
        for kap in (0.25, 0.35, 0.5):
            Dr = None
            for D in (1, 2, 5, 10, 30):
                m = k1 * ((bench["n0"] + bench["p"] * S_p + bench["r"] * av * pods_p + bench["u"] * av) / D + bench["qa"] * 120 * av * pods_p / D ** 2)
                if m <= kap * h: Dr = D; break
            rows.append(dict(a=av, kappa=kap, rule_D=Dr, best_D=int(by.idxmin()), regret=(by[Dr] - by.min()) * 100 if Dr else np.nan,
                             regret_1s=(by[1] - by.min()) * 100, regret_5s=(by[5] - by.min()) * 100))
    r = pd.DataFrame(rows); r.to_csv(out / "t05_rule.csv", index=False)
    L += [f"rule uses the bench model x speed factor fitted on rep 1 ({k1:.2f}); scored on rep 2 (regret in points):", r.round(2).to_string(index=False)]
(out / "summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))
# the rule uses only cost data (rep-1 fit); scoring on the mean of both reps is therefore not circular
if len(bl):
    allv = au.groupby(["a", "D"]).viol.mean().unstack("D")
    r["regret_both_reps"] = [(allv.loc[x.a, x.rule_D] - allv.loc[x.a].min()) * 100 for x in r.itertuples()]
    r.to_csv(out / "t05_rule.csv", index=False)
    with open(out / "summary.txt", "a") as f: f.write("\nscored on both reps:\n" + r[["a", "kappa", "rule_D", "regret_both_reps"]].round(2).to_string(index=False) + "\n")
