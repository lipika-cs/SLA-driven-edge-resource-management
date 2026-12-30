"""Short re-calibration on the current host. Records host details and per-run
start/end times, then re-measures a subset of the original grid.
Usage: python calib.py OUT.csv WARMUP_S MEASURE_S"""
import csv, os, subprocess, sys, time
import microbench as mb

out, warm, meas = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
mb.warm, mb.meas = warm, meas
inc = str(__import__("pathlib").Path(__file__).resolve().parent / "analytics_incremental.py")
plan = [tuple(x.split(":")[:1]) + tuple(int(v) for v in x.split(":")[1:]) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else [("window", 1, 4), ("window", 5, 4), ("window", 15, 4),
        ("incremental", 1, 4), ("incremental", 5, 4)]
host = subprocess.run("lscpu | grep -E 'Model name|^CPU\\(s\\)|Hypervisor'; free -m | sed -n 2p; uname -r",
                      shell=True, capture_output=True, text=True).stdout
open(out + ".host.txt", "w").write(host + f"warmup_s={warm} measure_s={meas}\n")
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["rep", "card", "interval_s", "process", "cpu_cores", "peak_rss_kb", "steal_frac", "design"])
    class W:
        def __init__(s, d): s.d = d
        def writerow(s, r): w.writerow(r + [s.d])
    for design, D, card in plan:
        os.environ["HISTORY_SECONDS"] = "120"
        mb.HISTORY = "120"
        if design == "incremental":
            os.environ["ANALYTICS_SCRIPT"] = inc
        else:
            os.environ.pop("ANALYTICS_SCRIPT", None)
        print(f"[{time.strftime('%H:%M:%S')}] {design} D={D} card={card}", flush=True)
        mb.run_one(D, 1, W(design), card)
        f.flush()
print("done", flush=True)
