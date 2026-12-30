"""Physical measurements requested in review: (1) analytics breadth a = 3, 12, 48 series
per pod at a fixed pod count (22 pods x 120 series), window re-fit consumer;
(2) history window H = 60 and 240 s at a = 12; (3) incremental consumer at a = 48.
Warm-up max(120, H) s so the history window is full; measurement 120 s.
Usage: python breadth_bench.py OUT.csv"""
import csv, os, random, sys, time, json
from pathlib import Path
import microbench as mb

B = Path(__file__).resolve().parent
out = sys.argv[1]
WIN, INC = str(B / "analytics_window.py"), str(B / "analytics_incremental.py")
plan = [("window", a, D, 120, r) for a in (12, 48) for D in (1, 2, 5, 10) for r in (1, 2)]
plan += [("window", 3, D, 120, 1) for D in (1, 2, 5, 10)]
plan += [("window", 12, D, H, 1) for H in (60, 240) for D in (1, 2)]
plan += [("incremental", 48, D, 120, 1) for D in (1, 5)]
random.Random(11).shuffle(plan)
mb.SPP = 120
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["rep", "card", "interval_s", "process", "cpu_cores", "peak_rss_kb", "steal_frac",
                "design", "a", "H", "analysed_series_seen"])
    for n, (design, a, D, H, rep) in enumerate(plan, 1):
        os.environ["A_PER_POD"] = str(a)
        os.environ["ANALYTICS_SCRIPT"] = WIN if design == "window" else INC
        log = f"/tmp/alog_{n}.jsonl"; os.environ["ANALYTICS_LOG"] = log
        mb.HISTORY = str(H); mb.warm = max(120, H); mb.meas = 120
        print(f"[{time.strftime('%H:%M:%S')}] {n}/{len(plan)} {design} a={a} D={D} H={H} rep={rep}", flush=True)
        rows = []
        class W:
            def writerow(s, r): rows.append(r)
        mb.run_one(D, rep, W(), 1)
        seen = 0
        try:
            for ln in open(log):
                j = json.loads(ln); seen = max(seen, j.get("series", 0))
        except Exception:
            pass
        for r in rows:
            w.writerow(r + [design, a, H, seen])
        f.flush()
print("done", flush=True)
