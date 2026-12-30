"""Incremental analytics consumer: the cheap design a reviewer would propose.

Same forecaster as analytics.py (Holt double exponential smoothing with a
5 x 5 grid over alpha and beta), but each series keeps its 25 running states
and running squared errors, and every cycle reads only the newest value of
each series (instant queries) and updates them. Work per cycle is
O(series x 25), independent of the history length, so cost should scale as
1/D instead of 1/D^2.
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from promclient import Prom  # noqa: E402

INTERVAL = float(os.environ.get("INTERVAL", "10"))
NS = os.environ.get("NAMESPACE", "boutique")
GRID = np.linspace(0.1, 0.9, 5)
A, B = np.meshgrid(GRID, GRID)
A, B = A.ravel(), B.ravel()
WINDOW = int(max(4 * INTERVAL, 4.0))
QUERIES = [
    f'sum by (pod) (rate(container_cpu_usage_seconds_total{{namespace="{NS}",container!=""}}[{WINDOW}s]))',
    f'sum by (pod) (rate(container_network_receive_bytes_total{{namespace="{NS}"}}[{WINDOW}s]))',
    f'sum by (pod) (container_memory_working_set_bytes{{namespace="{NS}",container!=""}})',
]

# Broader analytics: A_PER_POD series per pod in total (default 3 = CPU, network, memory).
# Each extra series is one more per-pod metric family read from the exporter.
A_PER_POD = int(os.environ.get("A_PER_POD", "3"))
QUERIES += [f'sum by (pod) (container_extra_metric_{k}{{namespace="{NS}"}})' for k in range(max(0, A_PER_POD - 3))]


def main():
    prom = Prom(os.environ.get("PROM_URL", "http://127.0.0.1:9090"), timeout=30)
    state = {}   # (query index, pod) -> [level(25), trend(25), sse(25), n]
    while True:
        t0 = time.time()
        n = 0
        try:
            for qi, q in enumerate(QUERIES):
                for r in prom.query(q):
                    v = float(r["value"][1])
                    if not np.isfinite(v):
                        continue
                    key = (qi, r["metric"].get("pod", ""))
                    s = state.get(key)
                    if s is None:
                        state[key] = [np.full(25, v), np.zeros(25), np.zeros(25), 1]
                        continue
                    level, trend, sse, _ = s
                    pred = level + trend
                    sse += (v - pred) ** 2
                    new_level = A * v + (1 - A) * pred
                    trend[:] = B * (new_level - level) + (1 - B) * trend
                    level[:] = new_level
                    best = int(np.argmin(sse))
                    _ = level[best] + 6 * trend[best]       # 6-step forecast
                    s[3] += 1
                    n += 1
            print(json.dumps({"t": t0, "series": n, "cycle_s": round(time.time() - t0, 4)}), flush=True)
        except Exception as e:
            print(json.dumps({"t": t0, "error": repr(e)}), file=sys.stderr, flush=True)
        time.sleep(max(0.0, INTERVAL - (time.time() - t0)))


if __name__ == "__main__":
    main()
