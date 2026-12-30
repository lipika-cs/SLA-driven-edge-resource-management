"""Edge-node SLA simulator, version 2.

One edge node with C cores hosts a 5-service request chain (shaped after
Online Boutique's browse path), a per-service HPA-style autoscaler, and the
monitoring and analytics stack. Monitoring CPU is taken from the same C cores.

Monitoring cost (cores) at interval D with S live metric series, fitted to the
measurements in cost.csv (R^2 = 0.997, 20 points):
    m(D, S) = (n0 + p*S) / D  +  q*H*S / D^2
collection (per scrape)          analytics over an H-second history

S = (sum of live replicas) * SERIES_PER_POD * M + NODE_SERIES, so scaling out
also raises the monitoring cost.

Per step (dt):
  * arrivals ~ Poisson(lambda(t) dt); every request visits all services.
  * Each service wants min(ready_k * L, demand_k + backlog_k/dt) cores. If the
    total exceeds C - m, every service is scaled down in proportion (CFS).
  * Unserved work becomes backlog (requests).
  * Latency of requests arriving in the step = sum over services of
      backlog_k / throughput_k            (queueing, Little's law)
    + (s_k / L) / (1 - rho_k)             (M/M/1 processor sharing per replica)
    rho_k = demand_k / available_k, capped at 0.95. With contention="node"
    (default) rho_k is at least the node utilisation (app demand + monitoring)/C,
    so a busy node slows every request; "replica" is the optimistic variant
    where monitoring matters only when the node runs out of CPU.
Autoscaler per service (mode "auto"): every D s, utilisation over ready
replicas averaged over a rate window max(4D, 4) s ending `age` s ago,
age = D/2 + min(D, 10)/2. rec = ceil(ready * util / TARGET), clamped.
Scale-up at once (ready after STARTUP s); scale-down to the max recommendation
of the last W s, and never while a rollout is in progress.
"""
import math
from dataclasses import dataclass, field

import numpy as np

COST = dict(n0=0.02140, p=2.691e-06, q=2.570e-07, H=120.0)
SERIES_PER_POD = 120
NODE_SERIES = 677


@dataclass
class P:
    C: float = 2.0
    L: float = 0.2
    s: tuple = (0.004, 0.0015, 0.001, 0.002, 0.0015)   # core-s per request per service
    peak: float = 0.7          # fraction of saturation C / sum(s)
    base: float = 0.4
    pattern: str = "periodic"  # or "random"
    period: float = 300.0
    rise: float = 10.0
    hold: float = 60.0
    target: float = 0.6
    rmin: int = 1
    rmax: int = 6
    startup: float = 5.0
    W: float = 120.0           # scale-down stabilisation window (s)
    M: float = 1.0             # metric-volume multiplier per pod
    free: bool = False         # True: monitoring costs nothing (the usual assumption)
    contention: str = "node"   # "node": requests also feel node-wide CPU utilisation
                               # "replica": only their own replica's utilisation
    dt: float = 0.1
    warmup: float = 300.0
    measure: float = 1800.0
    window: float = 10.0


ANALYSED_PER_POD = 3   # series the analytics consumer reads per pod (CPU, network, memory)


def mon_cost(D, S, A=None, H=None):
    """Monitoring CPU (cores). With COST["qa"] set (split model), the re-fit term
    scales with the analysed series A; otherwise (original model) with all series S."""
    H = COST["H"] if H is None else H
    if "ns" in COST:
        return mon_cost2(D, D, S, A, H)
    base = (COST["n0"] + COST["p"] * S) / D
    if "qa" in COST:
        return base + (COST.get("r", 0.0) * A + COST.get("u", 0.0) * ANALYSED_PER_POD) / D + COST["qa"] * H * A / D ** 2
    return base + COST["q"] * H * S / D ** 2


def load_profile(p, rng):
    """Offered rate (req/s) for every step."""
    n = int((p.warmup + p.measure) / p.dt)
    t = np.arange(n) * p.dt
    sat = p.C / sum(p.s)
    lam = np.full(n, p.base * sat)
    if p.pattern == "periodic":
        x = (t % p.period) - 120.0
        up = np.clip(x / p.rise, 0, 1)
        down = np.clip((x - p.rise - p.hold) / p.rise, 0, 1)
        f = np.where((x >= 0) & (x <= 2 * p.rise + p.hold), up - down, 0.0)
        lam += (p.peak - p.base) * sat * f
    else:  # random bursts: Poisson onsets, random height, rise and length
        on = 60.0
        while on < t[-1]:
            h = rng.uniform(0.6, 1.0) * (p.peak - p.base) * sat
            rise, hold = rng.uniform(5, 30), rng.uniform(30, 120)
            x = t - on
            up = np.clip(x / rise, 0, 1)
            down = np.clip((x - rise - hold) / rise, 0, 1)
            lam = np.maximum(lam, p.base * sat + h * np.where((x >= 0), up - down, 0.0))
            on += rise * 2 + hold + rng.exponential(p.period - 100)
    return lam


GRID = [1, 2, 5, 10, 15, 30, 60]


def mon_cost_split(Dm, Da, S, A, H=None):
    """Monitoring CPU with separate scrape (Dm) and analytics (Da) intervals:
    collection (n0 + pS)/Dm, analytics rA/Da + qHA/Da^2."""
    H = COST["H"] if H is None else H
    return ((COST["n0"] + COST["p"] * S) / Dm + (COST.get("r", 0.0) * A + COST.get("u", 0.0) * ANALYSED_PER_POD) / Da
            + COST["qa"] * H * A / Da ** 2)


def mon_cost2(Dm, Da, S, A, H=None):
    """Two-clock model (review round 3), active when COST has "ns":
    (ns + p*S)/Dm + (na + r*A + u*Q)/Da + q*H*A/(Dm*Da), Q = analysed series per pod.
    The history query reads H/Dm samples per series once per analytics cycle."""
    H = COST["H"] if H is None else H
    return ((COST["ns"] + COST["p"] * S) / Dm
            + (COST["na"] + COST["r"] * A + COST["u"] * ANALYSED_PER_POD) / Da
            + COST["q"] * H * A / (Dm * Da))


def simulate(D, p, seed, sla_ms=None, fixed=False, lam=None, adaptive=None, jump=False, dmax=60,
             clocks=None, forecast=False):
    """adaptive: None for a fixed interval D; otherwise a change threshold delta.
    The adaptive baseline starts at D and, at every decision, moves one grid step
    shorter when node utilisation changed by more than delta since the last
    decision and one step longer otherwise (load-triggered adaptive pace).
    clocks: optional (Dm, Da, Dc) = scrape, analytics and controller intervals; by default all equal D.
    forecast: if True the controller also uses the analytics output, a linear-trend forecast of each
    service's CPU demand over the last H seconds (sampled every Da), H = COST["H"], and scales to
    max(reactive, forecast) replicas, the forecast looking ahead by the start-up time plus Dc."""
    gi = GRID.index(D) if adaptive is not None else None
    last_u = None
    d_trace = 0.0
    rng = np.random.default_rng(seed)
    s = np.asarray(p.s)
    K = len(s)
    if lam is None:
        lam = load_profile(p, rng)
    n = len(lam)
    ready = np.full(K, p.rmax if fixed else 2, dtype=int)
    spec = ready.copy()
    starting = [[] for _ in range(K)]            # ready times of starting replicas
    backlog = np.zeros(K)
    util_hist = np.zeros((n, K))
    lat = np.zeros(n)
    arr = np.zeros(n)
    hist = [[] for _ in range(K)]                # (time, rec) per service
    Dm, Da, Dc = clocks if clocks is not None else (D, D, D)
    rate_win, age = max(4 * Dm, 4.0), Dm / 2 + min(Dm, 10) / 2
    next_dec = Dc
    next_ana = Da
    fc_hist = [[] for _ in range(K)]             # (time, observed cores) at analytics updates
    fc_pred = np.zeros(K)
    dec_n = cap_n = 0
    mon_used = 0.0
    for i in range(n):
        t = i * p.dt
        for k in range(K):
            if starting[k] and starting[k][0] <= t:
                done = sum(1 for x in starting[k] if x <= t)
                ready[k] += done
                starting[k] = starting[k][done:]
        S = (spec.sum()) * SERIES_PER_POD * p.M + NODE_SERIES
        if p.free:
            m = 0.0
        elif "ns" in COST:
            m = min(mon_cost2(Dm, Da, S, spec.sum() * ANALYSED_PER_POD), p.C * 0.95)
        elif clocks is not None:
            m = min(mon_cost_split(Dm, Da, S, spec.sum() * ANALYSED_PER_POD), p.C * 0.95)
        else:
            m = min(mon_cost(D, S, spec.sum() * ANALYSED_PER_POD), p.C * 0.95)
        d_trace += D * p.dt
        a = rng.poisson(lam[i] * p.dt)
        arr[i] = a
        demand = a * s / p.dt                      # cores wanted by new work
        want = np.minimum(ready * p.L, demand + backlog * s / p.dt)
        room = max(p.C - m, 1e-6)
        factor = min(1.0, room / max(want.sum(), 1e-9))   # proportional share when CPU is short
        used = want * factor
        avail = ready * p.L * factor                        # capacity each service effectively gets
        assert used.sum() + m <= p.C + 1e-8, "CPU conservation violated"
        served = used * p.dt / s                   # requests
        backlog = np.maximum(0.0, backlog + a - served)
        thr = np.maximum(served / p.dt, 1e-9)
        rho = (lam[i] * s) / np.maximum(avail, 1e-9)
        if p.contention == "node":                 # busy node slows every request
            u_node = (min(lam[i] * s.sum(), p.C) + m) / p.C
            rho = np.maximum(rho, u_node)
        rho = np.minimum(0.95, rho)
        lat[i] = float(np.sum(np.where(backlog > 1e-9, backlog / thr, 0.0)
                              + (s / p.L) / (1 - rho)))
        util_hist[i] = used / np.maximum(ready * p.L, 1e-9)
        mon_used += m * p.dt
        if forecast and t >= next_ana:
            next_ana += Da
            e_, s_ = t - age, t - age - max(Dm, 1.0)
            if s_ > 0:
                j0, j1 = int(s_ / p.dt), max(int(e_ / p.dt), int(s_ / p.dt) + 1)
                obs = (util_hist[j0:j1] * ready * p.L).mean(axis=0)
                H_ = COST.get("H", 120.0)
                for k in range(K):
                    fc_hist[k] = [(tt, v) for tt, v in fc_hist[k] if tt > t - H_] + [(t, obs[k])]
                    if len(fc_hist[k]) >= 3:
                        tt = np.array([x for x, _ in fc_hist[k]]); vv = np.array([v for _, v in fc_hist[k]])
                        b1 = np.polyfit(tt - t, vv, 1)
                        fc_pred[k] = max(0.0, b1[1] + b1[0] * (age + p.startup + Dc))
                    else:
                        fc_pred[k] = obs[k]
        if not fixed and t >= next_dec:
            next_dec += Dc
            end, start = t - age, t - age - rate_win
            if start > 0:
                i0, i1 = int(start / p.dt), max(int(end / p.dt), int(start / p.dt) + 1)
                util = util_hist[i0:i1].mean(axis=0)
                if adaptive is not None:
                    u_now = float((util * ready * p.L).sum() / p.C)
                    if last_u is not None:
                        gi = (0 if jump else max(0, gi - 1)) if abs(u_now - last_u) > adaptive else min(GRID.index(dmax), gi + 1)
                    last_u = u_now
                    D = GRID[gi]
                    next_dec = t + D
                    rate_win, age = max(4 * D, 4.0), D / 2 + min(D, 10) / 2
                    Dm = Da = Dc = D
                for k in range(K):
                    raw = math.ceil(ready[k] * util[k] / p.target)
                    if forecast:
                        raw = max(raw, math.ceil(fc_pred[k] / (p.L * p.target)))
                    dec_n += 1
                    cap_n += raw >= p.rmax
                    rec = min(p.rmax, max(p.rmin, raw))
                    hist[k] = [(tt, r) for tt, r in hist[k] if tt > t - p.W] + [(t, rec)]
                    if rec > spec[k]:
                        starting[k] += [t + p.startup] * (rec - spec[k])
                        spec[k] = rec
                    elif ready[k] == spec[k]:
                        new = min(spec[k], max(r for _, r in hist[k]))
                        if new < spec[k]:
                            ready[k] -= spec[k] - new
                            spec[k] = new
    m0 = int(p.warmup / p.dt)
    steps = int(p.window / p.dt)
    nw = int(p.measure / p.window)
    p95 = np.empty(nw)
    for w in range(nw):
        sl = slice(m0 + w * steps, m0 + (w + 1) * steps)
        v, wt = lat[sl], arr[sl]
        if wt.sum() == 0:
            p95[w] = 0.0
            continue
        o = np.argsort(v)
        c = np.cumsum(wt[o]) / wt.sum()
        p95[w] = v[o][np.searchsorted(c, 0.95)]
    out = {"p95_ms": p95 * 1000, "mon_cores_mean": mon_used / (n * p.dt), "mean_D": d_trace / (n * p.dt),
           "cap_frac": cap_n / max(dec_n, 1)}
    if sla_ms is not None:
        out["violation_rate"] = float((p95 * 1000 > sla_ms).mean())
    return out


def sla_target(p):
    from dataclasses import replace
    q = replace(p, base=0.5, peak=0.5, free=True)
    w = np.concatenate([simulate(10, q, s, fixed=True)["p95_ms"] for s in range(3)])
    return 2 * float(np.median(w))
