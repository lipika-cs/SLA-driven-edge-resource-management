"""Headroom rule on the k3s testbed using CALIBRATION runs only (reps 1-2 of the first sweep).
Speed factor k: least squares of measured monitoring CPU on the bench model, calibration runs.
h from Eq. (2) with peak demand and background load from the calibration runs.
Prints the one-interval and two-clock rule choices for each kappa; writes rule_picks.json."""
import json, numpy as np, pandas as pd
CAL = pd.read_csv("report/runs.csv"); CAL = CAL[CAL.rep <= 2]
cal = json.load(open("calib/calibration.json"))
v3 = json.load(open("cost_v3.json"))["window"]; t2 = json.load(open("cost_t23.json"))["DmDa"]
G = [1, 2, 5, 10, 30]
def m1(D, S, A, a): return (v3["n0"] + v3["p"] * S + v3["r"] * A + v3["u"] * a) / D + v3["qa"] * 120 * A / D ** 2
def m2(Dm, Da, S, A, a): return (t2["ns"] + t2["p"] * S) / Dm + (t2["na"] + t2["r"] * A + t2["u"] * a) / Da + t2["q"] * 120 * A / (Dm * Da)
au = CAL[CAL["mode"] == "auto"].dropna(subset=["S"]).copy(); au["A"] = au.a * au.pods
pred1 = np.array([m1(r.D, r.S, r.A, r.a) for r in au.itertuples()]); k1 = float(np.sum(pred1 * au.mon) / np.sum(pred1 ** 2))
pred2 = np.array([m2(r.D, r.D, r.S, r.A, r.a) for r in au.itertuples()]); k2 = float(np.sum(pred2 * au.mon) / np.sum(pred2 ** 2))
bl = CAL[CAL["mode"] == "baseline"]; peak = cal["saturation_rps"] * cal["peak_frac"]
a_p = float((bl.app / bl.rps).mean() * peak); bg = float((CAL.k3s + CAL.loadgen).mean())
h = 2.0 * (1 - cal["tau0_ms"] / cal["sla_ms"]) - a_p - bg
out = dict(k1=k1, k2=k2, h=h, a_p=a_p, bg=bg, picks={})
for a in (12, 48):
    q = au[au.a == a]; S, A = q.S.max(), q.A.max()
    for kap in (0.25, 0.35, 0.5):
        d1 = next((D for D in G if k1 * m1(D, S, A, a) <= kap * h), None)
        d2 = next(((Dm, Da) for Dm in G for Da in G if Da >= Dm and k2 * m2(Dm, Da, S, A, a) <= kap * h), None)
        out["picks"][f"{a}_{kap}"] = dict(common=d1, two_clock=d2)
print(json.dumps(out, indent=1)); json.dump(out, open("rule_picks.json", "w"), indent=1)
