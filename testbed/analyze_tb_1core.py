"""E05: the same testbed on a 1-core node (second vCPU taken offline), a = 12.
Reports violation rate by interval (run-level bootstrap CIs), monitoring CPU predicted by Eq. (1) with the
speed factor fitted on the 2-core calibration runs (out-of-sample on a different node size), and the
headroom rule on this node (inputs from this node's calibration and no-monitoring run only).
Usage: python analyze_tb_1core.py results_1core calib_1core/calibration.json report_1core"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
res, cal, out = Path(sys.argv[1]), json.load(open(sys.argv[2])), Path(sys.argv[3]); out.mkdir(exist_ok=True)
SLA = cal["sla_ms"]; MON = ("prometheus", "node_exporter", "analytics", "autoscaler"); rng = np.random.default_rng(13)
rows = []
for d in sorted(res.iterdir()):
    if not (d / "done").exists(): continue
    m = json.loads((d / "meta.json").read_text()); r = pd.read_csv(d / "requests.csv")
    q = r[(r.end_ts >= m["t0"]) & (r.end_ts < m["t1"])].copy(); q["lat"] = np.where(q.ok == 1, q.latency_ms, np.inf)
    q["w"] = ((q.end_ts - m["t0"]) // 10).astype(int); nw = int((m["t1"] - m["t0"]) // 10)
    p95w = q.groupby("w").lat.quantile(.95).reindex(range(nw)); reps = []
    try:
        for ln in open(d / "autoscaler.jsonl"):
            j = json.loads(ln)
            if "replicas" in j and m["t0"] <= j["t"] < m["t1"]: reps.append((j["t"], j["replicas"]))
    except FileNotFoundError: pass
    rows.append(dict(run_id=m["run_id"], D=m["D"], Da=m.get("Da", m["D"]), mode=m["mode"], a=m["a"], rep=m["rep"],
                     viol=float((p95w.isna() | (p95w > SLA)).mean()), p95=q[q.ok == 1].latency_ms.quantile(.95), fail=1 - q.ok.mean(),
                     mon=sum(m["cores"].get(k, 0) for k in MON), app=m["pods_cores"], rps=len(q) / (m["t1"] - m["t0"]),
                     k3s=m["cores"]["k3s"], loadgen=m["cores"]["loadgen"], S=m["head_series"], steal=m["steal"],
                     pods=pd.DataFrame(reps, columns=["t", "r"]).groupby("t").r.sum().mean() if reps else np.nan, cpus=m["node_cpus"]))
R = pd.DataFrame(rows); R.to_csv(out / "runs_all.csv", index=False); au = R[R["mode"] == "auto"].copy(); bl = R[R["mode"] == "baseline"]
L = [f"1-core node (cpus seen: {sorted(R.cpus.unique())}): saturation {cal['saturation_rps']} rps, SLA {SLA} ms; runs {len(R)}; max steal {R.steal.max():.3f}"]
g = au.groupby("D").agg(viol=("viol", "mean"), sd=("viol", "std"), p95=("p95", "mean"), mon=("mon", "mean"), pods=("pods", "mean"), n=("run_id", "count"))
L += [(g.assign(viol=g.viol * 100, sd=g.sd * 100)).round(3).to_string()]
if len(bl): L.append(f"no monitoring: violation {bl.viol.mean()*100:.1f}%, P95 {bl.p95.mean():.0f} ms")
best = int(g.viol.idxmin())
def bd(x, y, B=20000):
    x, y = np.asarray(x), np.asarray(y); dd = x[rng.integers(0, len(x), (B, len(x)))].mean(1) - y[rng.integers(0, len(y), (B, len(y)))].mean(1)
    return (x.mean() - y.mean()) * 100, *(np.percentile(dd, [2.5, 97.5]) * 100)
for D in g.index:
    if D != best:
        dl, lo, hi = bd(au[au.D == D].viol, au[au.D == best].viol); L.append(f"  {D} s minus {best} s: {dl:+.1f} pts (95% CI {lo:+.1f} to {hi:+.1f}), 2 vs 2 runs")
v3 = json.load(open("cost_v3.json"))["window"]; k = json.load(open("rule_picks.json"))["k1"]
au["A"] = au.a * au.pods
pred = k * ((v3["n0"] + v3["p"] * au.S + v3["r"] * au.A + v3["u"] * au.a) / au.D + v3["qa"] * 120 * au.A / au.D ** 2)
e = pred - au.mon; y = au.mon
L.append(f"Eq. (1) with the 2-core speed factor {k:.2f}, predicting 1-core monitoring CPU: R2 {1 - (e**2).sum()/((y-y.mean())**2).sum():.3f}, "
         f"MAE {e.abs().mean():.4f}, RMSE {np.sqrt((e**2).mean()):.4f}, median rel {np.median(np.abs(e/y)):.1%}, max rel {np.max(np.abs(e/y)):.1%}")
if len(bl):
    peak = cal["saturation_rps"] * cal["peak_frac"]; a_p = float((bl.app / bl.rps).mean() * peak); bg = float((R.k3s + R.loadgen).mean())
    h = 1.0 * (1 - cal["tau0_ms"] / SLA) - a_p - bg
    L.append(f"headroom on 1 core: tau0 {cal['tau0_ms']} ms, a_p {a_p:.2f}, background {bg:.2f} -> h = {h:.2f} core")
    S, A = au.S.max(), au.A.max()
    for kap in (0.25, 0.35, 0.5):
        Dr = next((D for D in (1, 2, 5, 10, 30) if k * ((v3["n0"] + v3["p"] * S + v3["r"] * A + v3["u"] * 12) / D + v3["qa"] * 120 * A / D ** 2) <= kap * h), None) if h > 0 else None
        L.append(f"  kappa {kap}: rule D = {Dr if Dr else ('INFEASIBLE' if h <= 0 else 'none on grid')}" + (f", regret {(g.viol[Dr] - g.viol.min())*100:.1f} pts" if Dr in g.index else ""))
(out / "summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))
