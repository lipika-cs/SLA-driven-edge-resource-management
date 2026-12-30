"""Replica-cap binding in the main (reactive) design: re-runs the window re-fit design at W = 120 s
with seed 0 only and records the share of controller decisions whose raw recommendation reached R_max.
Usage: python run_capcheck.py OUT.csv"""
import csv, itertools, json, sys
from multiprocessing import Pool
import edgesim2 as e
SLA = {"node": 200.0, "replica": 129.194805}
def init(cost):
    e.COST.clear(); e.COST.update(cost)
def job(x):
    C, peak, a, pat, cont, D = x
    e.ANALYSED_PER_POD = a
    p = e.P(C=C, peak=peak, M=1, W=120, pattern=pat, contention=cont, rmax=3 * C)
    r = e.simulate(D, p, 0, SLA[cont])
    return [C, peak, a, pat, cont, D, round(r["violation_rate"], 5), round(r["cap_frac"], 5)]
fit = json.load(open("cost_v3.json"))["window"]
jobs = list(itertools.product((2, 4), (0.6, 0.7, 0.75), (3, 12, 48), ("periodic", "random"), ("node", "replica"),
                              (1, 2, 5, 10, 15, 30, 60)))
with Pool(2, initializer=init, initargs=({k: fit[k] for k in ("n0", "p", "r", "u", "qa", "H")},)) as pool, \
        open(sys.argv[1], "w", newline="") as f:
    w = csv.writer(f); w.writerow(["C", "peak", "a", "pattern", "contention", "D", "violation_rate", "cap_frac"])
    for row in pool.imap_unordered(job, jobs, chunksize=8): w.writerow(row)
print("complete", len(jobs), flush=True)
