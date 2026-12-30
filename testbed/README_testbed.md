# k3s testbed (review round 3: T04 and T05)

One 2-vCPU, 8 GB VM (the same host as the cost measurements), k3s v1.31.4+k3s1 (official binary
and air-gap image bundle from the k3s GitHub release, SHA-256 checked).

Services: `svc.py` (stdlib Python), a three-tier chain fe -> mid -> be with 4, 3 and 3 ms of CPU work per
request, deployed by `services.yaml` and `deployments.yaml` (pod limit 0.25 core, 1-4 replicas).
Container registries were not reachable from this environment, so each pod runs the busybox image
from the k3s air-gap bundle and executes the host's Python through `chroot` on a read-only hostPath
mount. The pod still has its own network namespace and cgroup.

Environment workaround: this VM refuses negative `oom_score_adj`, which the CRI sets on pod
sandboxes. k3s's bundled runc was wrapped to clamp that value to 0 before calling the real runc.
Nothing else in k3s was changed. Kubelet housekeeping: `--kubelet-arg=housekeeping-interval=1s`.

Monitoring plane on the same node (host processes): Prometheus 2.53 scraping the kubelet cAdvisor
endpoint and node_exporter every D s, `analytics_window.py` (Holt, H = 120 s, A_PER_POD real cAdvisor
series per pod), `autoscaler.py` (threshold 60% of the pod limit, scale-down window 60 s, period D).
Load: `loadgen.py`, open-loop Poisson, 100 s cycle, 30 s at 90% of saturation, rest at 50%.

```
# set paths: K3S_BIN (k3s binary), PROM_BIN, NODEX_BIN; put the absolute path of this folder into deployments.yaml
sed -i "s#TESTBED_DIR#$PWD#" deployments.yaml
python run_tb.py calibrate                      # -> calib/calibration.json (saturation, SLA, tau0)
python run_tb.py sweep plan_tb.csv results        # calibration set: 22 runs (t01-t22), about 2.7 h
python testbed_rule.py                              # rule choices from calibration runs only -> rule_picks.json
python run_tb.py sweep plan_round4.csv results      # test set: 31 runs (u01-u31), reps 3-5 and two-clock pairs
python analyze_tb_heldout.py results calib/calibration.json report_heldout   # Table VIII, Table IX, E01/E02/E04
echo 0 > /sys/devices/system/cpu/cpu1/online        # 1-core node (E05)
CALIB_DIR=calib_1core python run_tb.py calibrate && CALIB_DIR=calib_1core python run_tb.py sweep plan_1core.csv results_1core
echo 1 > /sys/devices/system/cpu/cpu1/online
python analyze_tb_1core.py results_1core calib_1core/calibration.json report_1core
python make_fig_testbed.py                          # Fig. 7
```
`results/<run>/requests.csv` holds every request (end time, latency, ok); `meta.json` the CPU of
each monitoring process, the pods, k3s and the load generator over the measured window.

Run sets: `results/t*` = calibration (first sweep), `results/u*` = test (second sweep, run afterwards in
random order), `results_1core/c*` = one-core node. Plans in `plan_*.csv`; console logs in `logs/`.
`runc_wrapper.sh` is the wrapper described above.
