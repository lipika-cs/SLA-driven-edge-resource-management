"""Round-4 testbed analysis with a strict calibration / test split (C03, E01, E02, E04).
Calibration set: the first sweep (run ids t*, reps 1-2): speed factors, headroom inputs, rule choices,
and the calibrated fixed interval are all taken from it (testbed_rule.py, rule_picks.json).
Test set: the second sweep (run ids u*): reps 3-5 of the fixed intervals and five runs of each
two-clock pair. Prediction errors (E02) and regrets (E04) are computed on the test set only.
Confidence intervals resample whole runs (cluster bootstrap), never single windows.
Usage: python analyze_tb_heldout.py results calib/calibration.json report_heldout"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.argv += [] ; res, calf, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]); out.mkdir(exist_ok=True)
import importlib.util
spec = importlib.util.spec_from_file_location("atb", Path(__file__).with_name("analyze_tb.py"))
cal = json.load(open(calf)); SLA = cal["sla_ms"]; rng = np.random.default_rng(11)
MON = ("prometheus", "node_exporter", "analytics", "autoscaler")

def run(d):
    m = json.loads((d / "meta.json").read_text()); r = pd.read_csv(d / "requests.csv")
    q = r[(r.end_ts >= m["t0"]) & (r.end_ts < m["t1"])].copy()
    q["lat"] = np.where(q.ok == 1, q.latency_ms, np.inf); q["w"] = ((q.end_ts - m["t0"]) // 10).astype(int)
    nw = int((m["t1"] - m["t0"]) // 10); p95w = q.groupby("w").lat.quantile(0.95).reindex(range(nw))
    reps = []
    try:
        for ln in open(d / "autoscaler.jsonl"):
            j = json.loads(ln)
            if "replicas" in j and m["t0"] <= j["t"] < m["t1"]: reps.append((j["t"], j["replicas"]))
    except FileNotFoundError: pass
    pods = pd.DataFrame(reps, columns=["t", "r"]).groupby("t").r.sum().mean() if reps else np.nan
    return dict(run_id=m["run_id"], set="calibration" if m["run_id"].startswith("t") else "test", D=m["D"], Da=m.get("Da", m["D"]),
                mode=m["mode"], a=m["a"], rep=m["rep"], viol=float((p95w.isna() | (p95w > SLA)).mean()),
                p95=q[q.ok == 1].latency_ms.quantile(.95), fail=1 - q.ok.mean(), mon=sum(m["cores"].get(k, 0) for k in MON),
                S=m["head_series"], pods=pods, steal=m["steal"])
R = pd.DataFrame([run(d) for d in sorted(res.iterdir()) if (d / "done").exists()]); R.to_csv(out / "runs_all.csv", index=False)
au = R[R["mode"] == "auto"].copy(); au["A"] = au.a * au.pods
L = [f"runs: {len(R)} ({(R.set == 'calibration').sum()} calibration, {(R.set == 'test').sum()} test); max steal {R.steal.max():.3f}; max failure {R.fail.max():.4f}"]
def boot_diff(x, y, B=20000):
    x, y = np.asarray(x), np.asarray(y)
    d = x[rng.integers(0, len(x), (B, len(x)))].mean(1) - y[rng.integers(0, len(y), (B, len(y)))].mean(1)
    return x.mean() - y.mean(), *np.percentile(d, [2.5, 97.5])

# ---- E01: all five reps of the common-interval conditions ---------------------------------
com = au[au.D == au.Da]
g = com.groupby(["a", "D"]).agg(viol=("viol", "mean"), sd=("viol", "std"), p95=("p95", "mean"), mon=("mon", "mean"), n=("run_id", "count"))
L += ["", "E01: violation rate by condition, all repetitions (common interval):", (g.assign(viol=g.viol * 100, sd=g.sd * 100)).round(2).to_string()]
for a in (12, 48):
    q = com[com.a == a]; five = g.loc[a][g.loc[a].n >= 5].index.tolist()
    by = q[q.D.isin(five)].groupby("D").viol.mean(); best = int(by.idxmin())
    for D in five:
        if D == best: continue
        dl, lo, hi = boot_diff(q[q.D == D].viol * 100, q[q.D == best].viol * 100)
        L.append(f"  a={a}: {D} s minus {best} s = {dl:+.1f} pts (95% CI {lo:+.1f} to {hi:+.1f}), runs {len(q[q.D == D])} vs {len(q[q.D == best])}")

# ---- E02: cost model, calibration -> test --------------------------------------------------
v3 = json.load(open("cost_v3.json"))["window"]; t2 = json.load(open("cost_t23.json"))["DmDa"]
def m1(r): return (v3["n0"] + v3["p"] * r.S + v3["r"] * r.A + v3["u"] * r.a) / r.D + v3["qa"] * 120 * r.A / r.D ** 2
def m2(r): return (t2["ns"] + t2["p"] * r.S) / r.D + (t2["na"] + t2["r"] * r.A + t2["u"] * r.a) / r.Da + t2["q"] * 120 * r.A / (r.D * r.Da)
ok = au.dropna(subset=["S", "pods"]); ca, te = ok[ok.set == "calibration"], ok[ok.set == "test"]
def metrics(y, p):
    e = p - y; return dict(n=len(y), R2=1 - (e ** 2).sum() / ((y - y.mean()) ** 2).sum(), MAE=np.abs(e).mean(), RMSE=np.sqrt((e ** 2).mean()),
                           med_rel=np.median(np.abs(e / y)), max_rel=np.max(np.abs(e / y)))
rows = []
for name, f in (("Eq. (1), bench coefficients x speed factor", m1), ("Eq. (1'), bench coefficients x speed factor", m2)):
    pc = ca.apply(f, axis=1).values; k = float(np.sum(pc * ca.mon) / np.sum(pc ** 2))
    tt = te if f is m2 else te[te.D == te.Da]
    rows.append(dict(model=name, k_from_calibration=k, test_set="common-interval test runs" if f is m1 else "all test runs incl. two-clock",
                     **metrics(tt.mon.values, k * tt.apply(f, axis=1).values)))
    if f is m2:
        tc = te[te.D != te.Da]; rows.append(dict(model=name, k_from_calibration=k, test_set="two-clock test runs only",
                                                 **metrics(tc.mon.values, k * tc.apply(f, axis=1).values)))
E2 = pd.DataFrame(rows); E2.to_csv(out / "e02_cost_heldout.csv", index=False)
L += ["", "E02: monitoring-CPU prediction on test runs only (speed factor fitted on calibration runs):", E2.round(4).to_string(index=False)]

# ---- E04: rule choices (from calibration) scored on test runs only ------------------------
P = json.load(open("rule_picks.json"))["picks"]
ta = au[(au.set == "test") & (au.a == 48)]
arms = ta.groupby(["D", "Da"]).viol.apply(list); means = arms.apply(np.mean) * 100
best = means.min(); bestarm = means.idxmin()
cal48 = com[(com.set == "calibration")]
fixed_cal = int(cal48.groupby("D").viol.mean().idxmin())           # calibrated fixed interval (both breadths)
L += ["", f"E04 (a = 48, test runs only): violation rate (%) by evaluated arm (Dm, Da):", means.round(1).to_string(),
      f"best evaluated arm on the test runs: {bestarm} at {best:.1f}%; calibrated fixed interval (chosen on calibration runs): {fixed_cal} s"]
rows = []
def arm(D, Da): return np.array(arms.loc[(D, Da)]) * 100
for kap in ("0.25", "0.35", "0.5"):
    p = P[f"48_{kap}"]; c, (dm, da) = p["common"], p["two_clock"]
    x2, x1, xf = arm(dm, da), arm(c, c), arm(fixed_cal, fixed_cal)
    d21 = boot_diff(x2, x1); d2f = boot_diff(x2, xf)
    rows.append(dict(kappa=kap, two_clock=f"{dm}/{da}", common=c, viol_two_clock=x2.mean(), viol_common=x1.mean(), viol_fixed=xf.mean(),
                     regret_two_clock=x2.mean() - best, regret_common=x1.mean() - best, regret_fixed=xf.mean() - best,
                     diff_2c_minus_common=d21[0], ci_2c_common=f"[{d21[1]:+.1f}, {d21[2]:+.1f}]",
                     diff_2c_minus_fixed=d2f[0], ci_2c_fixed=f"[{d2f[1]:+.1f}, {d2f[2]:+.1f}]"))
E4 = pd.DataFrame(rows); E4.to_csv(out / "e04_rule_heldout.csv", index=False)
L += ["regrets and paired-run differences (percentage points; CIs resample runs):", E4.round(1).to_string(index=False)]
(out / "summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))
