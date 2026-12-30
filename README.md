# Monitoring-aware interval selection for SLA-driven resource management on edge nodes

Code, raw data and logs for the manuscript by L. R. Sahu and M. M. Thiruthuvanathan
(CHRIST (Deemed to be University), Bangalore), 

Requirements: Python 3.10+ with numpy, pandas, scipy and matplotlib. The measurement scripts also need
Prometheus 2.53.0 and node_exporter 1.8.1 (Linux amd64) unpacked under `dl/`; the testbed needs k3s v1.31.4
(see `testbed/README_testbed.md`). No binaries are included.

## Layout

| Path | Content |
|---|---|
| `*.py` at the top level | cost measurements, cost-model fits, simulator (`edgesim2.py`), simulation drivers and analyses |
| `cost.csv`, `cost_incremental.csv`, `split.csv`, `breadth.csv`, `calib*.csv`, `v4/t23.csv` | raw CPU measurements of all 101 cost runs |
| `cost_v3.json`, `cost_t23.json` | fitted coefficients: Eq. (1); two-clock Eq. (1') and the linear-trend forecaster |
| `v4/` | outputs of every simulation campaign and their summaries |
| `testbed/` | k3s testbed: manifests, services, load generator, autoscaler, analytics, runner, analyses, per-request logs of all 64 runs, calibration runs and console logs |
| `logs/` | console logs of the round-3 measurement and simulation campaigns |
| `docs/reference_verification.md` | how each reference was checked (Crossref record or publisher repository) |
| `fig*.png/pdf`, `Fig2_architecture.drawio` | figures; the draw.io source of Fig. 2 is editable |

## Tables and figures: commands that regenerate them

All of these read files in this repository and take seconds to a few minutes.

| Item | Command |
|---|---|
| Table III, Eq. (1) rows | `python fit_v3.py` |
| Table III, Eq. (1') and linear-trend rows; Section 3.5 | `python fit_t23.py` |
| Table V, Sections 5.3 and 5.5 | `python analyze_apod.py` |
| Section 5.4 cadence ablation, Fig. 5 | `python analyze_extra_v4.py` (ablation part reads `v4/ablation_twoclock.csv`) |
| Adaptive baseline (Section 5.5) | `python analyze_adaptive.py v4/adaptive_jump_win.csv v4/summary_apod_window.csv` |
| Table VI and pooled CIs, Section 5.7 | `python heldout_paired.py` (cluster bootstrap over configurations) |
| Sections 5.6 and 5.10, Table VII, regret against the best evaluated pair | `python analyze_t23.py` |
| Forecast accuracy (Section 5.9) | `python forecast_accuracy.py` |
| Figs. 3-6 | `mkdir -p figs && python make_figs_v3.py` |
| Figs. 1-2 | `python fig2.py; python fig1.py` |
| Table VIII, Table IX, Section 5.11 (E01, E02, E04) | `cd testbed && python analyze_tb_heldout.py results calib/calibration.json report_heldout` |
| Section 5.11, one-core node (E05) | `cd testbed && python analyze_tb_1core.py results_1core calib_1core/calibration.json report_1core` |
| Fig. 7 | `cd testbed && python make_fig_testbed.py` |

## Re-running the experiments

- Cost measurements (about 4 min per run): `microbench.py`, `split_bench.py`, `breadth_bench.py`, `t23_bench.py`.
- Simulations (hours on 2 cores): `bash run_v4.sh` (main study and further campaigns), `python run_t23.py v4/t23_sim.csv`
  (two-clock and forecast-driven controller), `python run_ablation.py v4/ablation_twoclock.csv twoclock`.
- Testbed (about 7.3 min per run): see `testbed/README_testbed.md`. Calibration runs (`results/t*`) and test runs
  (`results/u*`) are kept apart; the rule's choices are computed from calibration runs only (`testbed/testbed_rule.py`).

## Notes

- The simulator conserves CPU at every step (`edgesim2.py` asserts it). It uses the two-clock model whenever the
  cost dictionary has `ns`.
- Superseded files kept for the record: `v4/ablation.csv` (history charged at the analytics step, rejected by the
  two-clock measurements) and `v4/forecast.csv` (forecast controller charged Holt cost instead of its own).
- Test environment: one 2-vCPU, 8 GB KVM virtual machine (Intel Xeon 2.30 GHz), Linux 6.18. The k3s testbed ran on
  the same machine; its one-core runs took the second vCPU offline.

