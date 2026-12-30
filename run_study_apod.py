"""Window re-fit analytics, split cost model, varying how many series per pod the
analytics re-fits (a = 3, 12, 48) at the default series volume (M = 1), W = 120 s.
Usage: python run_study_apod.py OUT.csv"""
import csv, itertools, json, sys
from multiprocessing import Pool
import edgesim2 as e

DS = [1, 2, 5, 10, 15, 30, 60]
SLA = {(2, "node"): 200.0, (4, "node"): 200.0, (2, "replica"): 129.194805, (4, "replica"): 129.194805}

def init(cost):
    e.COST.clear(); e.COST.update(cost)

def job(x):
    C, peak, a, W, pattern, cont, D, seed = x
    e.ANALYSED_PER_POD = a
    p = e.P(C=C, peak=peak, M=1, W=W, pattern=pattern, contention=cont, rmax=3 * C)
    r = e.simulate(D, p, seed, SLA[(C, cont)])
    return [C, peak, a, W, pattern, cont, 0, D, seed, SLA[(C, cont)],
            round(r["violation_rate"], 5), round(r["mon_cores_mean"], 5)]

DESIGN = sys.argv[3] if len(sys.argv) > 3 else "window"
fit = json.load(open("cost_v3.json"))[DESIGN]
cost = {k: fit[k] for k in ("n0", "p", "r", "u", "qa", "H")}
Ws = tuple(int(x) for x in sys.argv[2].split(",")) if len(sys.argv) > 2 else (120,)
jobs = [(C, peak, a, W, pat, cont, D, s)
        for C, peak, a, W, pat, cont in itertools.product((2, 4), (0.6, 0.7, 0.75), (3, 12, 48), Ws,
                                                          ("periodic", "random"), ("node", "replica"))
        for D in DS for s in range(5)]
print(len(jobs), "simulations", flush=True)
with Pool(2, initializer=init, initargs=(cost,)) as pool, open(sys.argv[1], "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["C", "peak", "a", "W", "pattern", "contention", "free", "D", "seed",
                "sla_ms", "violation_rate", "mon_cores"])
    for k, row in enumerate(pool.imap_unordered(job, jobs, chunksize=8), 1):
        w.writerow(row)
print("complete", flush=True)
