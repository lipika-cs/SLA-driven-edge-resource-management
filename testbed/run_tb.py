"""k3s testbed for review round 3 (T04/T05), single 2-vCPU node.
Services: 3-tier chain (fe -> mid -> be) as k3s pods. Monitoring plane on the same node:
Prometheus 2.53 scraping the kubelet's cAdvisor and node_exporter, the window re-fit analytics
consumer (Holt, H = 120 s, A_PER_POD real cAdvisor series per pod) and the threshold autoscaler
(decision period = D). Load: open-loop Poisson with bursts from the host (shares the node).
Usage: python run_tb.py calibrate | python run_tb.py sweep PLAN.csv OUTDIR"""
import csv, json, os, random, shutil, signal, subprocess, sys, time
from pathlib import Path
import pandas as pd
TB = Path(__file__).resolve().parent
K = os.environ.get("K3S_BIN", "/usr/local/bin/k3s"); ENV = dict(os.environ, KUBECONFIG="/etc/rancher/k3s/k3s.yaml")
PROM = os.environ.get("PROM_BIN", str(TB.parent / "dl/prometheus-2.53.0.linux-amd64/prometheus"))
NODEX = os.environ.get("NODEX_BIN", str(TB.parent / "dl/node_exporter-1.8.1.linux-amd64/node_exporter"))
TLS = "/var/lib/rancher/k3s/server/tls"
DEPS = ["fe", "mid", "be"]; TICK = os.sysconf("SC_CLK_TCK")
WARM, MEAS = int(os.environ.get("WARM", 120)), int(os.environ.get("MEAS", 300))

def kc(*a, check=True):
    return subprocess.run([K, "kubectl", *a], env=ENV, capture_output=True, text=True, check=check).stdout
def fe_url(): return "http://" + kc("get", "svc", "-n", "tb", "fe", "-o", "jsonpath={.spec.clusterIP}") + "/"
def scale(r):
    for d in DEPS: kc("scale", "-n", "tb", f"deploy/{d}", f"--replicas={r}")
    for d in DEPS: kc("rollout", "status", "-n", "tb", f"deploy/{d}", "--timeout=180s")
    # wait until surplus pods have terminated
    for _ in range(60):
        if len(kc("get", "pods", "-n", "tb", "--no-headers").strip().splitlines()) == 3 * r: break
        time.sleep(1)
def ticks(pid):
    f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split(); return int(f[11]) + int(f[12])
def cg(path):
    try: return int(open(path).read())
    except Exception: return None
def k3s_pid(): return int(subprocess.run(["pgrep", "-f", "k3s server"], capture_output=True, text=True).stdout.split()[0])
def load(out, dur, sat, base, peak):
    return subprocess.Popen([sys.executable, str(TB / "loadgen.py"), fe_url(), str(out), str(dur), str(sat), str(base), str(peak)])

def monitoring(D, a, d, Da=None):
    Da = Da or D   # analytics interval; scrape and controller run at D
    data = Path(f"/tmp/tbprom"); shutil.rmtree(data, ignore_errors=True)
    cfg = d / "prom.yml"
    cfg.write_text(f"""global: {{scrape_interval: {D}s, scrape_timeout: {min(D, 10)}s, evaluation_interval: {D}s}}
scrape_configs:
  - job_name: kubelet-cadvisor
    scheme: https
    metrics_path: /metrics/cadvisor
    tls_config: {{cert_file: {TLS}/client-admin.crt, key_file: {TLS}/client-admin.key, insecure_skip_verify: true}}
    static_configs: [{{targets: ['127.0.0.1:10250']}}]
  - job_name: node
    static_configs: [{{targets: ['127.0.0.1:9100']}}]
""")
    env = dict(ENV, PROM_URL="http://127.0.0.1:9090", INTERVAL=str(D), HISTORY_SECONDS="120", A_PER_POD=str(a),
               NAMESPACE="tb", FORECASTER="holt", STAB_DOWN_S="60", MAX_REPLICAS="4", TARGET_UTIL="0.6", PYTHONPATH=str(TB))
    p = {"node_exporter": subprocess.Popen([NODEX, "--web.listen-address=127.0.0.1:9100"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
         "prometheus": subprocess.Popen([PROM, f"--config.file={cfg}", f"--storage.tsdb.path={data}", "--web.listen-address=127.0.0.1:9090"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)}
    time.sleep(3)
    p["analytics"] = subprocess.Popen([sys.executable, str(TB / "analytics_window.py")], env=dict(env, INTERVAL=str(Da), STEP=str(D)), stdout=open(d / "analytics.jsonl", "w"), stderr=subprocess.DEVNULL)
    p["autoscaler"] = subprocess.Popen([sys.executable, str(TB / "autoscaler.py")], env=env, stdout=open(d / "autoscaler.jsonl", "w"), stderr=open(d / "autoscaler.err", "w"))
    return p

def stop(procs):
    for x in procs.values(): x.send_signal(signal.SIGTERM)
    for x in procs.values():
        try: x.wait(10)
        except subprocess.TimeoutExpired: x.kill()

def run(row, outdir, cal):
    D, mode, a, rep = int(row["D"]), row["mode"], int(row["a"]), int(row["rep"]); d = outdir / row["run_id"]
    Da = int(row.get("Da") or D)
    if (d / "done").exists(): return
    d.mkdir(parents=True, exist_ok=True); print(time.strftime("%H:%M:%S"), dict(row), flush=True)
    scale(1 if mode == "auto" else cal["fixed_replicas"]); time.sleep(5)
    procs = monitoring(D, a, d, Da) if mode == "auto" else {}
    lg = load(d / "requests.csv", WARM + MEAS, cal["saturation_rps"], cal["base_frac"], cal["peak_frac"])
    t_start = time.time(); time.sleep(WARM)
    kp = k3s_pid(); c0 = {k: ticks(x.pid) for k, x in procs.items()}; c0["k3s"] = ticks(kp); c0["loadgen"] = ticks(lg.pid)
    pods0 = cg("/sys/fs/cgroup/cpuacct/kubepods/cpuacct.usage"); s0 = open("/proc/stat").readline().split(); t0 = time.time()
    time.sleep(MEAS)
    c1 = {k: ticks(x.pid) for k, x in procs.items()}; c1["k3s"] = ticks(kp); c1["loadgen"] = ticks(lg.pid)
    pods1 = cg("/sys/fs/cgroup/cpuacct/kubepods/cpuacct.usage"); s1 = open("/proc/stat").readline().split(); t1 = time.time()
    head = None
    if procs:
        try:
            import requests
            head = float(requests.get("http://127.0.0.1:9090/api/v1/status/tsdb", timeout=5).json()["data"]["headStats"]["numSeries"])
        except Exception: pass
    lg.wait(); stop(procs)
    cores = {k: (c1[k] - c0[k]) / TICK / (t1 - t0) for k in c1}
    steal = (int(s1[8]) - int(s0[8])) / max(1, sum(map(int, s1[1:9])) - sum(map(int, s0[1:9])))
    meta = dict(run_id=row["run_id"], D=D, Da=Da, mode=mode, a=a, rep=rep, t_start=t_start, t0=t0, t1=t1, cores=cores,
                pods_cores=(pods1 - pods0) / 1e9 / (t1 - t0), head_series=head, steal=steal, node_cpus=os.cpu_count(), **{"cal": cal})
    (d / "meta.json").write_text(json.dumps(meta, indent=1)); (d / "done").touch()

def p95(f, last):
    r = pd.read_csv(f); r = r[r.end_ts >= r.end_ts.max() - last]
    return r[r.ok == 1].latency_ms.quantile(0.95), 1 - r.ok.mean(), r[r.ok == 1].latency_ms.mean()

def calibrate():
    out = TB / os.environ.get("CALIB_DIR", "calib"); out.mkdir(exist_ok=True); scale(3); first = sat = None; res = []
    for rps in (20, 40, 60, 80, 100, 120, 140, 160):
        f = out / f"sat_{rps}.csv"; lg = load(f, 70, rps, 1, 1); lg.wait()
        q, fail, mean = p95(f, 50); res.append((rps, q, fail, mean)); print("rps", rps, "P95", round(q, 1), "fail", round(fail, 4), flush=True)
        if first is None: first = (q, mean)
        if q <= 3 * first[0] and fail < 0.01: sat = rps
        else: break
    scale(2); f = out / "sla.csv"; lg = load(f, 90, sat / 2, 1, 1); lg.wait(); q, fail, _ = p95(f, 60)
    cal = dict(saturation_rps=sat, sla_ms=round(2 * q), p95_at_half_ms=round(q, 1), tau0_ms=round(first[1], 1),
               fixed_replicas=2, base_frac=0.5, peak_frac=0.9, steps=res, date_utc=time.strftime("%FT%TZ", time.gmtime()))
    (out / "calibration.json").write_text(json.dumps(cal, indent=1)); print(cal)

if __name__ == "__main__":
    if sys.argv[1] == "calibrate": calibrate()
    else:
        cal = json.loads((TB / os.environ.get("CALIB_DIR", "calib") / "calibration.json").read_text()); outdir = Path(sys.argv[3]); outdir.mkdir(exist_ok=True)
        for row in csv.DictReader(open(sys.argv[2])): run(row, outdir, cal)
        print("sweep complete", flush=True)
