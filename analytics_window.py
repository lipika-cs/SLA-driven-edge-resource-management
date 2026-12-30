"""Analytics consumer: a stand-in for the big data analytics layer.

Every INTERVAL seconds it pulls the last HISTORY_SECONDS of per-pod CPU and
network series at step = INTERVAL, then fits a Holt (double exponential
smoothing) forecast per series with a small grid search. Work therefore grows
as the interval shrinks: more points per series and more cycles per minute,
which is exactly the cost the pilot is trying to expose.

Pure numpy, so the cost is predictable and the image stays small.
"""
import json
import os
import sys
import time

import numpy as np

from promclient import Prom

INTERVAL = float(os.environ.get("INTERVAL", "10"))
HISTORY = float(os.environ.get("HISTORY_SECONDS", "600"))
HORIZON = int(os.environ.get("HORIZON_STEPS", "6"))
NS = os.environ.get("NAMESPACE", "boutique")
GRID = np.linspace(0.1, 0.9, 5)
# STEP: resolution of the history query. Default = INTERVAL (common clock). With separate
# scrape and analytics clocks, STEP is the scrape interval Dm and INTERVAL the analytics interval Da.
STEP = float(os.environ.get("STEP", str(INTERVAL)))
WINDOW = int(max(4 * STEP, 4.0))
# FORECASTER: "holt" (Holt with a 5x5 grid search, as in the paper) or "linear"
# (least-squares linear trend over the window, the forecaster used by the simulated controller).
FORECASTER = os.environ.get("FORECASTER", "holt")

QUERIES = [
    f'sum by (pod) (rate(container_cpu_usage_seconds_total{{namespace="{NS}",container!=""}}[{WINDOW}s]))',
    f'sum by (pod) (rate(container_network_receive_bytes_total{{namespace="{NS}"}}[{WINDOW}s]))',
    f'sum by (pod) (container_memory_working_set_bytes{{namespace="{NS}",container!=""}})',
]

# Broader analytics: A_PER_POD series per pod in total (default 3 = CPU, network, memory).
# Each extra series is one more per-pod metric family read from the exporter.
A_PER_POD = int(os.environ.get("A_PER_POD", "3"))
QUERIES += [f'sum by (pod) (container_extra_metric_{k}{{namespace="{NS}"}})' for k in range(max(0, A_PER_POD - 3))]


def holt_sse(y, alpha, beta):
    level, trend = y[0], y[1] - y[0]
    sse = 0.0
    for v in y[1:]:
        pred = level + trend
        sse += (v - pred) ** 2
        new_level = alpha * v + (1 - alpha) * pred
        trend = beta * (new_level - level) + (1 - beta) * trend
        level = new_level
    return sse, level, trend


def forecast_linear(y):
    t = np.arange(len(y), dtype=float)
    slope, icept = np.polyfit(t, y, 1)
    return [icept + slope * (len(y) - 1 + h + 1) for h in range(HORIZON)]


def forecast(y):
    if FORECASTER == "linear":
        return forecast_linear(y)
    best = None
    for a in GRID:
        for b in GRID:
            sse, level, trend = holt_sse(y, a, b)
            if best is None or sse < best[0]:
                best = (sse, level, trend)
    _, level, trend = best
    return [level + (h + 1) * trend for h in range(HORIZON)]


def main():
    prom = Prom(os.environ.get("PROM_URL", "http://prometheus.monitoring:9090"), timeout=30)
    while True:
        t0 = time.time()
        n_series = n_points = 0
        try:
            for q in QUERIES:
                for series in prom.query_range(q, HISTORY, STEP):
                    y = np.array([float(v[1]) for v in series["values"]])
                    if len(y) < 3 or not np.isfinite(y).all():
                        continue
                    forecast(y)
                    n_series += 1
                    n_points += len(y)
            print(json.dumps({"t": t0, "series": n_series, "points": n_points,
                              "cycle_s": round(time.time() - t0, 4)}), flush=True)
        except Exception as e:
            print(json.dumps({"t": t0, "error": repr(e)}), file=sys.stderr, flush=True)
        time.sleep(max(0.0, INTERVAL - (time.time() - t0)))


if __name__ == "__main__":
    main()
