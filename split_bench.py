"""Separate collection cost (all series S) from analytics cost (series the
analytics reads, 3 per pod) by varying series per pod at a fixed pod count.
Warm-up 120 s, measurement 120 s, as in the original runs.
Usage: python split_bench.py OUT.csv"""
import csv, os, random, sys, time
import microbench as mb

out = sys.argv[1]
mb.warm, mb.meas = 120, 120
os.environ["HISTORY_SECONDS"] = "120"; mb.HISTORY = "120"
INC = str(__import__("pathlib").Path(__file__).resolve().parent / "analytics_incremental.py")
plan = [("window", D, 1, spp) for spp in (480, 1920) for D in (1, 2, 5, 15)]
plan += [("window", D, 4, 480) for D in (1, 5)]
plan += [("incremental", D, 1, 1920) for D in (1, 5)]
random.Random(7).shuffle(plan)
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["rep", "card", "interval_s", "process", "cpu_cores", "peak_rss_kb", "steal_frac", "design", "spp"])
    for n, (design, D, card, spp) in enumerate(plan, 1):
        mb.SPP = spp
        if design == "incremental":
            os.environ["ANALYTICS_SCRIPT"] = INC
        else:
            os.environ.pop("ANALYTICS_SCRIPT", None)
        print(f"[{time.strftime('%H:%M:%S')}] run {n}/{len(plan)} {design} D={D} pods={22*card} spp={spp}", flush=True)
        class W:
            def writerow(s, r): w.writerow(r + [design, spp])
        mb.run_one(D, 1, W(), card)
        f.flush()
print("done", flush=True)
