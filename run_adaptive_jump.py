"""Load-triggered adaptive-interval baseline on the analysed-series design.
Usage: python run_adaptive.py window|incremental OUT.csv"""
import csv, itertools, json, sys
from multiprocessing import Pool
import edgesim2 as e
SLA = {(2, "node"): 200.0, (4, "node"): 200.0, (2, "replica"): 129.194805, (4, "replica"): 129.194805}
def init(cost):
    e.COST.clear(); e.COST.update(cost)
def job(x):
    C, peak, a, W, pat, cont, delta, seed = x
    e.ANALYSED_PER_POD = a
    p = e.P(C=C, peak=peak, M=1, W=W, pattern=pat, contention=cont, rmax=3 * C)
    r = e.simulate(5, p, seed, SLA[(C, cont)], adaptive=delta, jump=True, dmax=15)
    return [C, peak, a, W, pat, cont, delta, seed, round(r["violation_rate"], 5), round(r["mean_D"], 2)]
design, out = sys.argv[1], sys.argv[2]
fit = json.load(open("cost_v3.json"))[design]
Ws = (60, 120) if design == "window" else (120,)
jobs = [(C, pk, a, W, pat, cont, d, s) for C, pk, a, W, pat, cont, d in itertools.product(
    (2, 4), (0.6, 0.7, 0.75), (3, 12, 48), Ws, ("periodic", "random"), ("node", "replica"), (0.005, 0.01, 0.02))
    for s in range(5)]
print(len(jobs), flush=True)
with Pool(2, initializer=init, initargs=({k: fit[k] for k in ("n0", "p", "r", "u", "qa", "H")},)) as pool, open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["C", "peak", "a", "W", "pattern", "contention", "delta", "seed", "violation_rate", "mean_D"])
    for row in pool.imap_unordered(job, jobs, chunksize=8): w.writerow(row)
print("complete", flush=True)
