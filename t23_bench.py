"""T02 and T03 measurements (review round 3), 22 pods x 120 series, H = 120 s.
T02: linear-trend forecaster in the window consumer at a = 12, 48 and D = 1, 2, 5,
     paired with Holt runs at the same points (one Holt rep each, fresh).
T03: separate scrape interval Dm and analytics interval Da (history step = Dm), Holt.
Warm-up 120 s, measurement 120 s. Usage: python t23_bench.py OUT.csv"""
import csv, os, random, sys, time, json
from pathlib import Path
import microbench as mb
B = Path(__file__).resolve().parent
out = sys.argv[1]
plan = [("T02", f, a, D, D) for f in ("linear", "holt") for a in (12, 48) for D in (1, 2, 5)]
plan += [("T03", "holt", 12, Dm, Da) for Dm, Da in ((1, 2), (1, 5), (1, 10), (2, 5), (2, 10), (5, 10), (5, 1))]
plan += [("T03", "holt", 48, Dm, Da) for Dm, Da in ((1, 5), (1, 10), (2, 10), (5, 10), (10, 2))]
random.Random(31).shuffle(plan)
mb.SPP = 120; mb.HISTORY = "120"; mb.warm = 120; mb.meas = 120
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["rep", "card", "interval_s", "process", "cpu_cores", "peak_rss_kb", "steal_frac",
                "task", "forecaster", "a", "Dm", "Da", "analysed_series_seen", "mean_cycle_s"])
    for n, (task, fc, a, Dm, Da) in enumerate(plan, 1):
        os.environ.update(A_PER_POD=str(a), FORECASTER=fc, ANALYTICS_INTERVAL=str(Da),
                          ANALYTICS_SCRIPT=str(B / "analytics_window.py"))
        log = f"/tmp/t23_{n}.jsonl"; os.environ["ANALYTICS_LOG"] = log
        print(f"[{time.strftime('%H:%M:%S')}] {n}/{len(plan)} {task} {fc} a={a} Dm={Dm} Da={Da}", flush=True)
        rows = []
        class W:
            def writerow(s, r): rows.append(r)
        mb.run_one(Dm, 1, W(), 1)
        seen, cyc = 0, []
        try:
            for ln in open(log):
                j = json.loads(ln); seen = max(seen, j.get("series", 0))
                if "cycle_s" in j: cyc.append(j["cycle_s"])
        except Exception:
            pass
        for r in rows:
            w.writerow(r + [task, fc, a, Dm, Da, seen, round(sum(cyc) / max(1, len(cyc)), 4)])
        f.flush()
print("done", flush=True)
