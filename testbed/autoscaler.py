"""Threshold autoscaler whose decision period equals the monitoring interval.

Every INTERVAL seconds it reads per-deployment CPU usage from Prometheus,
computes utilisation against the pods' CPU limits, and scales toward TARGET_UTIL.
Each decision is logged as one JSON line to stdout (collected by run_sweep.sh)
with the decision time and the timestamp of the newest sample it used, so
decision staleness can be computed afterwards.
"""
import json
import math
import os
import sys
import time

from kubernetes import client, config

from promclient import Prom

INTERVAL = float(os.environ.get("INTERVAL", "10"))
TARGET = float(os.environ.get("TARGET_UTIL", "0.6"))
MIN_R = int(os.environ.get("MIN_REPLICAS", "1"))
MAX_R = int(os.environ.get("MAX_REPLICAS", "6"))
# Scale-down stabilisation, as in the Kubernetes HPA default (300 s). Applied
# identically at every interval so it is not a confound. Without it, short
# intervals thrash (scale down on noise, then wait for pods to start again).
STAB_DOWN = float(os.environ.get("STAB_DOWN_S", "300"))
NS = os.environ.get("NAMESPACE", "boutique")
# rate() needs at least two samples inside its window.
WINDOW = max(4 * INTERVAL, 4.0)

# Services excluded from scaling: stateful or not on the request path.
SKIP = {"redis-cart", "loadgenerator"}


def cpu_limit_cores(dep):
    """Sum of CPU limits (cores) across containers of one pod of the deployment."""
    total = 0.0
    for c in dep.spec.template.spec.containers:
        lim = (c.resources.limits or {}).get("cpu") if c.resources else None
        if not lim:
            return None
        total += float(lim[:-1]) / 1000 if lim.endswith("m") else float(lim)
    return total


def main():
    try:
        config.load_incluster_config()
    except Exception:
        config.load_kube_config(os.environ.get("KUBECONFIG", "/etc/rancher/k3s/k3s.yaml"))
    apps = client.AppsV1Api()
    prom = Prom(os.environ.get("PROM_URL", "http://prometheus.monitoring:9090"))
    history = {}  # deployment -> [(time, raw desired)]

    while True:
        t0 = time.time()
        try:
            newest = prom.query(
                f'max(timestamp(container_cpu_usage_seconds_total{{namespace="{NS}",container!=""}}))')
            newest_ts = float(newest[0]["value"][1]) if newest else None

            usage = prom.query(
                f'sum by (pod) (rate(container_cpu_usage_seconds_total'
                f'{{namespace="{NS}",container!="",container!="POD"}}[{int(WINDOW)}s]))')
            by_pod = {r["metric"]["pod"]: float(r["value"][1]) for r in usage}

            for dep in apps.list_namespaced_deployment(NS).items:
                name = dep.metadata.name
                if name in SKIP:
                    continue
                limit = cpu_limit_cores(dep)
                replicas = dep.spec.replicas or 1
                if not limit:
                    continue
                used = sum(v for p, v in by_pod.items() if p.startswith(name + "-"))
                util = used / (replicas * limit)
                raw = min(MAX_R, max(MIN_R, math.ceil(replicas * util / TARGET)))
                h = [(t, d) for t, d in history.get(name, []) if t >= t0 - STAB_DOWN]
                h.append((t0, raw))
                history[name] = h
                desired = max(d for _, d in h)   # scale up at once, down only to the window max
                if desired != replicas:
                    apps.patch_namespaced_deployment_scale(
                        name, NS, {"spec": {"replicas": desired}})
                print(json.dumps({
                    "t": t0, "newest_sample_ts": newest_ts, "deployment": name,
                    "util": round(util, 4), "replicas": replicas, "raw": raw, "desired": desired,
                }), flush=True)
        except Exception as e:  # keep the loop alive; log the failure
            print(json.dumps({"t": t0, "error": repr(e)}), file=sys.stderr, flush=True)

        time.sleep(max(0.0, INTERVAL - (time.time() - t0)))


if __name__ == "__main__":
    main()
