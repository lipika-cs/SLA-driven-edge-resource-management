"""Free-telemetry arm (m = 0) on the corrected allocation. Usage: python run_free.py OUT.csv"""
import csv, itertools, sys
from multiprocessing import Pool
import edgesim2 as e
SLA = {"node": 200.0, "replica": 129.194805}
def job(x):
    C, peak, W, pat, cont, D, seed = x
    p = e.P(C=C, peak=peak, M=1, W=W, pattern=pat, contention=cont, rmax=3 * C, free=True)
    r = e.simulate(D, p, seed, SLA[cont])
    return [C, peak, 1, W, pat, cont, 1, D, seed, SLA[cont], round(r["violation_rate"], 5), 0.0]
jobs = list(itertools.product((2, 4), (0.6, 0.7, 0.75), (60, 120), ("periodic", "random"), ("node", "replica"),
                              (1, 2, 5, 10, 15, 30, 60), range(5)))
with Pool(2) as pool, open(sys.argv[1], "w", newline="") as f:
    w = csv.writer(f); w.writerow(["C", "peak", "M", "W", "pattern", "contention", "free", "D", "seed", "sla_ms", "violation_rate", "mon_cores"])
    for row in pool.imap_unordered(job, jobs, chunksize=8): w.writerow(row)
print("complete", len(jobs), flush=True)
