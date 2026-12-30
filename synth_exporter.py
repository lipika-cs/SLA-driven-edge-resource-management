"""Synthetic stand-in for the kubelet/cAdvisor metrics endpoint.

Exposes per-container series shaped like cAdvisor's for PODS pods with
SERIES_PER_POD series each, under namespace="boutique". Counter values
advance with wall time and CPU values follow a slow burst pattern, so the
analytics consumer sees realistic, changing data.
Usage: python synth_exporter.py PORT PODS SERIES_PER_POD
"""
import math
import random
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, PODS, SPP = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
SERVICES = ["frontend", "cartservice", "productcatalogservice", "currencyservice",
            "paymentservice", "shippingservice", "emailservice", "checkoutservice",
            "recommendationservice", "adservice", "redis-cart"]
T0 = time.time()
rng = random.Random(1)
pods = [(SERVICES[i % len(SERVICES)], f"{SERVICES[i % len(SERVICES)]}-{rng.getrandbits(32):08x}")
        for i in range(PODS)]
# Fixed per-pod extra series names, mimicking cAdvisor's many fs/net/memory series.
EXTRA = [f"container_extra_metric_{k}" for k in range(max(0, SPP - 3))]


def render():
    t = time.time() - T0
    load = 0.6 + 0.3 * max(0.0, math.sin(2 * math.pi * t / 300))
    out = []
    for i, (svc, pod) in enumerate(pods):
        lab = f'namespace="boutique",pod="{pod}",container="{svc}"'
        cpu = load * 0.15 * (1 + 0.1 * (i % 3)) * t
        out.append(f"container_cpu_usage_seconds_total{{{lab}}} {cpu:.4f}")
        out.append(f"container_network_receive_bytes_total{{{lab}}} {cpu * 5e5:.0f}")
        out.append(f"container_memory_working_set_bytes{{{lab}}} {6e7 + 1e6 * math.sin(t / 30 + i):.0f}")
        for k, name in enumerate(EXTRA):
            out.append(f'{name}{{{lab},idx="{k % 8}"}} {(t * (k + 1)) % 1e6:.3f}')
    return ("\n".join(out) + "\n").encode()


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = render()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
