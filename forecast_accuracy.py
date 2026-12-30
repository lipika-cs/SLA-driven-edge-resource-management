"""Review item T07: forecast accuracy of the two analytics consumers on the same series.
Window re-fit: Holt with a 5x5 (alpha, beta) grid re-fitted on the last H/D points each cycle.
Incremental: 25 Holt states updated each cycle, the one with the lowest cumulative SSE is used.
Series: per-service CPU demand of the simulator's load profiles (both patterns), sampled every D s
with Poisson arrival noise. Reports MAE and RMSE (cores) at horizons of 1 and 6 steps.
Usage: python forecast_accuracy.py OUT.csv"""
import csv, itertools, sys
import numpy as np
import edgesim2 as e

GRID = np.linspace(0.1, 0.9, 5)
AB = np.array(list(itertools.product(GRID, GRID)))
H = 120

def holt_fit(y):
    best = None
    for a, b in AB:
        lv, tr, sse = y[0], y[1] - y[0], 0.0
        for v in y[1:]:
            pr = lv + tr; sse += (v - pr) ** 2
            nl = a * v + (1 - a) * pr; tr = b * (nl - lv) + (1 - b) * tr; lv = nl
        if best is None or sse < best[0]: best = (sse, lv, tr)
    return best[1], best[2]

def series(pattern, seed, D, C=2, peak=0.7):
    p = e.P(C=C, peak=peak, pattern=pattern)
    rng = np.random.default_rng(seed)
    lam = e.load_profile(p, rng)                     # requests/s at dt resolution
    step = int(D / p.dt)
    n = len(lam) // step
    lam_D = lam[: n * step].reshape(n, step).mean(axis=1)
    arrivals = rng.poisson(lam_D * D)                # observed arrivals per interval
    return arrivals / D * p.s[0]                      # cores demanded by service 1

rows = []
for D, pat, seed in itertools.product((1, 5), ("periodic", "random"), range(5)):
    y = series(pat, seed, D)
    w = int(H / D)
    lv = np.full(25, y[0]); tr = np.zeros(25); sse = np.zeros(25)
    A_, B_ = AB[:, 0], AB[:, 1]
    errs = {("window", 1): [], ("window", 6): [], ("incremental", 1): [], ("incremental", 6): []}
    for i in range(1, len(y) - 6):
        pr = lv + tr; sse += (y[i] - pr) ** 2
        nl = A_ * y[i] + (1 - A_) * pr; tr = B_ * (nl - lv) + (1 - B_) * tr; lv = nl
        if i < w or i % max(1, int(10 / D)) != 0:     # evaluate every 10 s once the window is full
            continue
        k = int(np.argmin(sse))
        l2, t2 = holt_fit(y[i - w + 1: i + 1])
        for h in (1, 6):
            errs[("incremental", h)].append(lv[k] + h * tr[k] - y[i + h])
            errs[("window", h)].append(l2 + h * t2 - y[i + h])
    for (m, h), v in errs.items():
        v = np.array(v)
        rows.append([D, pat, seed, m, h, len(v), np.abs(v).mean(), np.sqrt((v ** 2).mean())])
with open(sys.argv[1], "w", newline="") as f:
    w_ = csv.writer(f); w_.writerow(["D", "pattern", "seed", "method", "horizon", "n", "mae", "rmse"]); w_.writerows(rows)
import pandas as pd
d = pd.DataFrame(rows, columns=["D", "pattern", "seed", "method", "horizon", "n", "mae", "rmse"])
print(d.groupby(["D", "horizon", "method"])[["mae", "rmse"]].mean().round(4).unstack("method"))
