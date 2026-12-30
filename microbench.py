"""Measure the CPU and memory cost of the monitoring stack per scrape interval.

For each (rep, interval) in random order: start node-exporter, the synthetic
cAdvisor exporter, a fresh Prometheus (empty TSDB) and the analytics consumer;
warm up; then read cumulative CPU ticks of every process from /proc at the
start and end of the measurement window. Writes one CSV row per process per run.

Usage: python microbench.py OUT.csv REPS WARMUP_S MEASURE_S
"""
import csv
import os
import random
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

B = Path(__file__).resolve().parent
PROM = B / "dl/prometheus-2.53.0.linux-amd64/prometheus"
NODEX = B / "dl/node_exporter-1.8.1.linux-amd64/node_exporter"
ANALYTICS = B   # analytics consumers live next to this script
INTERVALS = [1, 2, 5, 10, 15, 30, 60]
PODS, SPP = 22, 120          # 11 services x 2 replicas, ~120 series per pod
CARDS = [1, 4, 16]           # pod-count multipliers (22, 88, 352 pods)
TICK = os.sysconf("SC_CLK_TCK")

HISTORY = os.environ.get("HISTORY_SECONDS", "300")
warm, meas = 300, 180


def ticks(pid):
    f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
    return int(f[11]) + int(f[12])  # utime + stime


def rss_kb(pid):
    for line in open(f"/proc/{pid}/status"):
        if line.startswith("VmHWM:"):
            return int(line.split()[1])
    return 0


def steal():
    v = open("/proc/stat").readline().split()[1:]
    v = list(map(int, v))
    return v[7], sum(v)


def run_one(interval, rep, w, card=1):
    data = Path(f"/tmp/promdata_{interval}_{rep}")
    shutil.rmtree(data, ignore_errors=True)
    cfg = Path("/tmp/prom.yml")
    timeout = min(interval, 10)
    cfg.write_text(f"""global:
  scrape_interval: {interval}s
  scrape_timeout: {timeout}s
  evaluation_interval: {interval}s
scrape_configs:
  - job_name: cadvisor
    static_configs: [{{targets: ['127.0.0.1:9200']}}]
  - job_name: node
    static_configs: [{{targets: ['127.0.0.1:9100']}}]
""")
    da = os.environ.get("ANALYTICS_INTERVAL", str(interval))   # separate analytics clock (round 3)
    env = dict(os.environ, PROM_URL="http://127.0.0.1:9090", INTERVAL=da, STEP=str(interval),
               HISTORY_SECONDS=HISTORY, PYTHONPATH=str(ANALYTICS))
    procs = {
        "node_exporter": subprocess.Popen([NODEX, "--web.listen-address=127.0.0.1:9100"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
        "cadvisor_synth": subprocess.Popen([sys.executable, B / "synth_exporter.py", "9200",
                                            str(PODS * card), str(SPP)]),
        "prometheus": subprocess.Popen([PROM, f"--config.file={cfg}", f"--storage.tsdb.path={data}",
                                        "--web.listen-address=127.0.0.1:9090"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
    }
    time.sleep(3)
    script = os.environ.get("ANALYTICS_SCRIPT", str(ANALYTICS / "analytics_window.py"))
    alog = os.environ.get("ANALYTICS_LOG")
    procs["analytics"] = subprocess.Popen([sys.executable, script], env=env,
                                          stdout=open(alog, "w") if alog else subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
    time.sleep(warm)
    t0, s0 = time.time(), steal()
    c0 = {k: ticks(p.pid) for k, p in procs.items()}
    time.sleep(meas)
    t1, s1 = time.time(), steal()
    c1 = {k: ticks(p.pid) for k, p in procs.items()}
    mem = {k: rss_kb(p.pid) for k, p in procs.items()}
    steal_frac = (s1[0] - s0[0]) / max(1, s1[1] - s0[1])
    for k in procs:
        cores = (c1[k] - c0[k]) / TICK / (t1 - t0)
        w.writerow([rep, card, interval, k, f"{cores:.5f}", mem[k], f"{steal_frac:.4f}"])
    for p in procs.values():
        p.send_signal(signal.SIGTERM)
    for p in procs.values():
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()
    shutil.rmtree(data, ignore_errors=True)


def main():
    global warm, meas
    out, reps, warm, meas = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    if os.environ.get("PLAN") == "incremental":
        plan = [(i, 1, c) for c in CARDS for i in (1, 2, 5, 10)]
    else:
        plan = [(i, 1, c) for c in CARDS for i in INTERVALS]
        plan += [(i, 2, c) for c in CARDS for i in (1, 10)]   # repeatability check
    random.Random(2026).shuffle(plan)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rep", "card", "interval_s", "process", "cpu_cores", "peak_rss_kb", "steal_frac"])
        for n, (i, r, c) in enumerate(plan, 1):
            print(f"[{time.strftime('%H:%M:%S')}] run {n}/{len(plan)} interval={i}s rep={r} card={c}", flush=True)
            run_one(i, r, w, c)
            f.flush()
    print("done", flush=True)


if __name__ == "__main__":
    main()
