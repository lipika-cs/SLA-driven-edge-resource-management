"""Forecast-driven scaling (review item): the controller uses the analytics output.
Window re-fit analytics, analysed-series design at W = 120 s, plus a free-telemetry arm
with the same forecast-driven controller. Also records how often the replica cap binds.
Usage: python run_forecast.py OUT.csv"""
import csv, itertools, json, sys
from multiprocessing import Pool
import edgesim2 as e
SLA = {"node": 200.0, "replica": 129.194805}
DS = [1, 2, 5, 10, 15, 30, 60]
def init(cost):
    e.COST.clear(); e.COST.update(cost)
def job(x):
    C, peak, a, pat, cont, free, D, seed = x
    e.ANALYSED_PER_POD = a
    p = e.P(C=C, peak=peak, M=1, W=120, pattern=pat, contention=cont, rmax=3 * C, free=bool(free))
    r = e.simulate(D, p, seed, SLA[cont], forecast=True)
    return [C, peak, a, 120, pat, cont, free, D, seed, SLA[cont], round(r["violation_rate"], 5),
            round(r["mon_cores_mean"], 5), round(r["cap_frac"], 5)]
fit = json.load(open("cost_v3.json"))["window"]
base = list(itertools.product((2, 4), (0.6, 0.7, 0.75), (3, 12, 48), ("periodic", "random"), ("node", "replica")))
jobs = [(C, pk, a, pat, cont, 0, D, s) for C, pk, a, pat, cont in base for D in DS for s in range(5)]
jobs += [(C, pk, 3, pat, cont, 1, D, s) for C, pk, pat, cont in
         itertools.product((2, 4), (0.6, 0.7, 0.75), ("periodic", "random"), ("node", "replica")) for D in DS for s in range(5)]
with Pool(2, initializer=init, initargs=({k: fit[k] for k in ("n0", "p", "r", "u", "qa", "H")},)) as pool, \
        open(sys.argv[1], "w", newline="") as f:
    w = csv.writer(f); w.writerow(["C", "peak", "a", "W", "pattern", "contention", "free", "D", "seed", "sla_ms",
                                   "violation_rate", "mon_cores", "cap_frac"])
    for row in pool.imap_unordered(job, jobs, chunksize=8): w.writerow(row)
print("complete", len(jobs), flush=True)
