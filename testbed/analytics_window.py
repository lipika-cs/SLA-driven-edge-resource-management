"""Analytics consumer for the round-3 testbed (k3s, real cAdvisor metrics).

Every INTERVAL seconds it reads the last HISTORY_SECONDS of A_PER_POD per-pod series at step
STEP (default INTERVAL) and fits a forecast per series: Holt with a 5 x 5 grid search
(FORECASTER=holt, the paper's measured consumer) or a least-squares linear trend
(FORECASTER=linear). This is the same consumer as bench/analytics_window.py; only the extra
series differ. On a real node the extra series are real cAdvisor families read at several
rate windows (a feature set over time scales), instead of synthetic families.
"""
import json, os, sys, time
import numpy as np
from promclient import Prom

INTERVAL = float(os.environ.get("INTERVAL", "10"))
STEP = float(os.environ.get("STEP", str(INTERVAL)))
HISTORY = float(os.environ.get("HISTORY_SECONDS", "120"))
HORIZON = int(os.environ.get("HORIZON_STEPS", "6"))
NS = os.environ.get("NAMESPACE", "boutique")
A_PER_POD = int(os.environ.get("A_PER_POD", "3"))
FORECASTER = os.environ.get("FORECASTER", "holt")
GRID = np.linspace(0.1, 0.9, 5)
W = int(max(4 * STEP, 4.0))

COUNTERS = ["container_cpu_usage_seconds_total", "container_cpu_user_seconds_total",
            "container_cpu_system_seconds_total", "container_cpu_cfs_throttled_seconds_total",
            "container_network_receive_bytes_total", "container_network_transmit_bytes_total",
            "container_network_receive_packets_total", "container_network_transmit_packets_total",
            "container_network_receive_packets_dropped_total", "container_network_transmit_errors_total",
            "container_memory_failures_total", "container_cpu_cfs_periods_total"]
GAUGES = ["container_memory_working_set_bytes", "container_memory_rss", "container_memory_cache",
          "container_memory_usage_bytes", "container_memory_mapped_file", "container_threads"]


def queries():
    sel = f'namespace="{NS}"'
    q = []
    for mult in (1, 2, 4, 8):                      # rate windows: W, 2W, 4W, 8W
        for c in COUNTERS:
            q.append(f'sum by (pod) (rate({c}{{{sel}}}[{W * mult}s]))')
    q += [f'sum by (pod) ({g}{{{sel},container!=""}})' for g in GAUGES]
    # first three match the paper's narrow consumer: CPU, network receive, memory
    head = [q[0], q[4], q[len(COUNTERS) * 4]]
    rest = [x for x in q if x not in head]
    return (head + rest)[:A_PER_POD]


QUERIES = queries()
if len(QUERIES) < A_PER_POD:
    sys.exit(f"A_PER_POD={A_PER_POD} exceeds the {len(QUERIES)} available queries")


def holt(y):
    best = None
    for a in GRID:
        for b in GRID:
            level, trend, sse = y[0], y[1] - y[0], 0.0
            for v in y[1:]:
                pred = level + trend; sse += (v - pred) ** 2
                nl = a * v + (1 - a) * pred; trend = b * (nl - level) + (1 - b) * trend; level = nl
            if best is None or sse < best[0]:
                best = (sse, level, trend)
    return [best[1] + (h + 1) * best[2] for h in range(HORIZON)]


def linear(y):
    t = np.arange(len(y), dtype=float); s, c = np.polyfit(t, y, 1)
    return [c + s * (len(y) + h) for h in range(HORIZON)]


def main():
    f = linear if FORECASTER == "linear" else holt
    prom = Prom(os.environ.get("PROM_URL", "http://prometheus.monitoring:9090"), timeout=30)
    while True:
        t0 = time.time(); n_s = n_p = 0
        try:
            for q in QUERIES:
                for s in prom.query_range(q, HISTORY, STEP):
                    y = np.array([float(v[1]) for v in s["values"]])
                    if len(y) < 3 or not np.isfinite(y).all():
                        continue
                    f(y); n_s += 1; n_p += len(y)
            print(json.dumps({"t": t0, "series": n_s, "points": n_p, "cycle_s": round(time.time() - t0, 4)}), flush=True)
        except Exception as e:
            print(json.dumps({"t": t0, "error": repr(e)}), file=sys.stderr, flush=True)
        time.sleep(max(0.0, INTERVAL - (time.time() - t0)))


if __name__ == "__main__":
    main()
