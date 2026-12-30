"""Review round 3 simulations (W = 120 s, window re-fit analytics, two-clock cost model).
controller = reactive: cost model fitted to the Holt runs (analytics CPU spent, output unused).
controller = forecast: cost model with the analytics terms measured for the linear-trend
forecaster, i.e. the forecaster the simulated controller actually runs (T02).
Arms: common interval D on the grid (Dm = Da = Dc = D), and the two-clock rule (Dm, Da) for
kappa in {0.25, 0.35, 0.5} with Dc = Dm (T03). 5 seeds.  Usage: python run_t23.py OUT.csv"""
import csv, itertools, json, sys
from multiprocessing import Pool
import edgesim2 as e, analyze_study as a
SLA = {"node": 200.0, "replica": 129.194805}
DS = [1, 2, 5, 10, 15, 30, 60]
KS = [0.25, 0.35, 0.5]
FIT = json.load(open("cost_t23.json"))
COSTS = {"reactive": {k: FIT["DmDa"][k] for k in ("ns", "p", "na", "r", "u", "q", "H")},
         "forecast": {k: FIT["linear"][k] for k in ("ns", "p", "na", "r", "u", "q", "H")}}

def rule2(C, peak, contention, sla_ms, kappa):
    """Two-clock headroom rule: smallest scrape interval Dm for which some analytics interval
    Da >= Dm fits kappa x headroom; for that Dm the smallest such Da. None if nothing fits."""
    p = e.P(C=C); h = a.headroom(C, peak, contention, sla_ms, p); S, A = a.peak_series(C, peak, 1, p)
    if h <= 0: return None, h
    for Dm in DS:
        for Da in DS:
            if Da >= Dm and e.mon_cost2(Dm, Da, S, A) <= kappa * h:
                return (Dm, Da), h
    return None, h

def job(x):
    ctrl, C, peak, ap, pat, cont, arm, kappa, Dm, Da, seed = x
    e.COST.clear(); e.COST.update(COSTS[ctrl]); e.ANALYSED_PER_POD = ap
    p = e.P(C=C, peak=peak, M=1, W=120, pattern=pat, contention=cont, rmax=3 * C)
    r = e.simulate(Dm, p, seed, SLA[cont], clocks=(Dm, Da, Dm), forecast=(ctrl == "forecast"))
    return [ctrl, C, peak, ap, pat, cont, arm, kappa, Dm, Da, seed, round(r["violation_rate"], 5),
            round(r["mon_cores_mean"], 5)]

if __name__ == "__main__":
    base = list(itertools.product((2, 4), (0.6, 0.7, 0.75), (3, 12, 48), ("periodic", "random"), ("node", "replica")))
    jobs = []
    for ctrl in COSTS:
        e.COST.clear(); e.COST.update(COSTS[ctrl])
        for C, pk, ap, pat, cont in base:
            e.ANALYSED_PER_POD = ap
            for D in DS:
                jobs += [(ctrl, C, pk, ap, pat, cont, "common", 0, D, D, s) for s in range(5)]
            for Dm, Da in ((1, 5), (1, 10), (2, 10)):
                jobs += [(ctrl, C, pk, ap, pat, cont, "fixedpair", 0, Dm, Da, s) for s in range(5)]
            pairs = {}
            for k in KS:
                r, h = rule2(C, pk, cont, SLA[cont], k)
                if r is not None and r[0] != r[1] and r not in ((1, 5), (1, 10), (2, 10)): pairs.setdefault(r, k)
            for (Dm, Da), k in pairs.items():
                jobs += [(ctrl, C, pk, ap, pat, cont, "split", k, Dm, Da, s) for s in range(5)]
    print("jobs", len(jobs), flush=True)
    with Pool(2) as pool, open(sys.argv[1], "w", newline="") as f:
        w = csv.writer(f); w.writerow(["controller", "C", "peak", "a", "pattern", "contention", "arm", "kappa",
                                       "Dm", "Da", "seed", "violation_rate", "mon_cores"])
        for i, row in enumerate(pool.imap_unordered(job, jobs, chunksize=4)):
            w.writerow(row)
            if i % 500 == 0: print(i, flush=True); f.flush()
    print("complete", len(jobs), flush=True)
