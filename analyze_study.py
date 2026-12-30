"""Analyse study.csv: best interval per configuration, the headroom rule, and
regret of common fixed choices. Writes study_summary.csv and rule_eval.csv
and prints the headline numbers."""
import math
import sys

import numpy as np
import pandas as pd

import edgesim2 as e

DS = [1, 2, 5, 10, 15, 30, 60]
KEYS = ["C", "peak", "M", "W", "pattern", "contention"]


def headroom(C, peak, contention, sla_ms, p):
    """Monitoring CPU (cores) the node can spare at peak before the SLA breaks."""
    chain = sum(p.s) / p.L                       # s of service time per request at zero load
    if contention == "node":
        u_max = 1 - chain / (sla_ms / 1000)
    else:
        u_max = 1.0
    return C * (u_max - peak)


def peak_series(C, peak, M, p):
    sat = C / sum(p.s)
    pods = 0
    for sk in p.s:
        need = peak * sat * sk / (p.L * p.target)
        pods += min(3 * C, max(1, math.ceil(need)))
    return pods * e.SERIES_PER_POD * M + e.NODE_SERIES, pods * e.ANALYSED_PER_POD


def rule(C, peak, M, contention, sla_ms, kappa):
    """Algorithm 1. Returns (D, h, S); D is the smallest grid interval whose monitoring cost fits
    in kappa x headroom, or None: when h <= 0 (INFEASIBLE_MEAN_MODEL) or when no grid point fits
    the margin (NO_SAFE_INTERVAL_ON_GRID). The caller tells the two apart by the sign of h."""
    p = e.P(C=C)
    h = headroom(C, peak, contention, sla_ms, p)
    S, A = peak_series(C, peak, M, p)
    if h <= 0:
        return None, h, S
    for D in DS:
        if e.mon_cost(D, S, A) <= kappa * h:
            return D, h, S
    return None, h, S


def main():
    df = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else "study.csv")
    mean = df.groupby(KEYS + ["free", "D"]).violation_rate.mean().reset_index()
    meas = mean[mean.free == 0]
    free = mean[mean.free == 1].drop(columns=["M", "free"])

    rows = []
    for key, g in meas.groupby(KEYS):
        cfg = dict(zip(KEYS, key))
        curve = g.set_index("D").violation_rate
        fcurve = free.merge(pd.DataFrame([cfg]).drop(columns="M"),
                            on=[k for k in KEYS if k != "M"]).set_index("D").violation_rate
        best = curve.min()
        best_D = int(curve.idxmin())
        free_D = int(fcurve.idxmin())             # what a free-telemetry model would pick
        sla = df[(df.C == cfg["C"]) & (df.contention == cfg["contention"])].sla_ms.iloc[0]
        rec = dict(cfg, best_D=best_D, best_viol=best,
                   viol_1=curve[1], viol_15=curve[15], viol_30=curve[30], viol_60=curve[60],
                   free_pick=free_D, regret_free_pick=curve[free_D] - best,
                   interior=int(1 < best_D < 60),
                   u_shape=int(curve[1] > best + 0.02 and curve[60] > best + 0.02))
        for kappa in (0.25, 0.5, 1.0):
            D, h, S = rule(cfg["C"], cfg["peak"], cfg["M"], cfg["contention"], sla, kappa)
            rec[f"rule{kappa}_D"] = D
            rec[f"regret_rule{kappa}"] = curve[D] - best
            rec["headroom"] = h
            rec["S_peak"] = S
        rows.append(rec)
    s = pd.DataFrame(rows)
    s.to_csv("study_summary.csv", index=False)

    n = len(s)
    print(f"configurations: {n}")
    print(f"U-shape (1 s and 60 s both >2 pts worse than best): {s.u_shape.mean():.0%}")
    for c in ("node", "replica"):
        t = s[s.contention == c]
        print(f"  {c}: U-shape {t.u_shape.mean():.0%}, interior best {t.interior.mean():.0%}")
    print("best interval distribution:", s.best_D.value_counts().sort_index().to_dict())
    cols = {"1 s": s.viol_1 - s.best_viol, "15 s": s.viol_15 - s.best_viol,
            "30 s": s.viol_30 - s.best_viol, "60 s": s.viol_60 - s.best_viol,
            "free-telemetry pick": s.regret_free_pick}
    for kappa in (0.25, 0.5, 1.0):
        cols[f"headroom rule k={kappa}"] = s[f"regret_rule{kappa}"]
    ev = pd.DataFrame({k: [v.mean() * 100, v.quantile(0.9) * 100, (v <= 0.01).mean() * 100]
                       for k, v in cols.items()},
                      index=["mean regret (pts)", "90th pct regret (pts)", "within 1 pt of best (%)"]).T
    ev.to_csv("rule_eval.csv")
    print(ev.round(2).to_string())


if __name__ == "__main__":
    main()
