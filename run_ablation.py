"""Cadence ablation (review item): decouple scrape (Dm), analytics (Da) and controller (Dc)
intervals. Each mode varies one clock over {1, 2, 5, 15} s with the other two at 5 s;
mode 'all' varies all three together as in the main study.
Usage: python run_ablation.py OUT.csv [twoclock]"""
import csv, itertools, json, sys
from multiprocessing import Pool
import edgesim2 as e
SLA = {"node": 200.0, "replica": 129.194805}
BASE = 5
def init(cost):
    e.COST.clear(); e.COST.update(cost)
def job(x):
    a, cont, pat, mode, D, seed = x
    e.ANALYSED_PER_POD = a
    p = e.P(C=2, peak=0.7, M=1, W=120, pattern=pat, contention=cont, rmax=6)
    clk = {"scrape": (D, BASE, BASE), "analytics": (BASE, D, BASE),
           "controller": (BASE, BASE, D), "all": (D, D, D)}[mode]
    r = e.simulate(D, p, seed, SLA[cont], clocks=clk)
    return [a, cont, pat, mode, D, seed, round(r["violation_rate"], 5), round(r["mon_cores_mean"], 5)]
if len(sys.argv) > 2 and sys.argv[2] == "twoclock":   # round 3: measured two-clock model
    fit = json.load(open("cost_t23.json"))["DmDa"]; KEYS = ("ns", "p", "na", "r", "u", "q", "H")
else:
    fit = json.load(open("cost_v3.json"))["window"]; KEYS = ("n0", "p", "r", "u", "qa", "H")
jobs = list(itertools.product((3, 48), ("node", "replica"), ("periodic", "random"),
                              ("scrape", "analytics", "controller", "all"), (1, 2, 5, 15), range(10)))
with Pool(2, initializer=init, initargs=({k: fit[k] for k in KEYS},)) as pool, \
        open(sys.argv[1], "w", newline="") as f:
    w = csv.writer(f); w.writerow(["a", "contention", "pattern", "mode", "D", "seed", "violation_rate", "mon_cores"])
    for row in pool.imap_unordered(job, jobs, chunksize=8): w.writerow(row)
print("complete", len(jobs), flush=True)
