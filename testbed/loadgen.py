"""Open-loop Poisson load with a repeating burst, per-request latency log (ground truth).
rate(t) = BASE x SAT, rising over RISE_S to PEAK x SAT, held HOLD_S, falling over RISE_S, every PERIOD_S.
Usage: python loadgen.py URL OUT.csv DURATION_S SAT_RPS BASE PEAK [PERIOD HOLD RISE START]"""
import asyncio, random, sys, time
from urllib.parse import urlparse
url, out, dur, sat, base, peak = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
period, hold, rise, start = (float(x) for x in (sys.argv[7:11] + ["100", "30", "5", "20"][len(sys.argv[7:11]):]))
u = urlparse(url); host, port = u.hostname, u.port or 80
REQ = f"GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode()
rows = []
def rate(t):
    x = (t - start) % period if t >= start else -1
    if x < 0: f = base
    elif x < rise: f = base + (peak - base) * x / rise
    elif x < rise + hold: f = peak
    elif x < 2 * rise + hold: f = peak - (peak - base) * (x - rise - hold) / rise
    else: f = base
    return f * sat
async def one(t0):
    ok = 0
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection(host, port), 10)
        w.write(REQ); await w.drain()
        data = await asyncio.wait_for(r.read(), 10)
        ok = int(data.startswith(b"HTTP/1.1 200") or data.startswith(b"HTTP/1.0 200")); w.close()
    except Exception:
        ok = 0
    t1 = time.time(); rows.append((t1, (t1 - t0) * 1000, ok))
async def main():
    t_start = time.time(); tasks = set(); rng = random.Random()
    nxt = t_start
    while True:
        now = time.time(); t = now - t_start
        if t >= dur: break
        lam = max(rate(t), 0.1)
        nxt += rng.expovariate(lam)
        d = nxt - time.time()
        if d > 0: await asyncio.sleep(d)
        k = asyncio.create_task(one(time.time())); tasks.add(k); k.add_done_callback(tasks.discard)
    if tasks: await asyncio.wait(tasks, timeout=15)
asyncio.run(main())
with open(out, "w") as f:
    f.write("end_ts,latency_ms,ok\n"); f.writelines(f"{a:.3f},{b:.1f},{c}\n" for a, b, c in rows)
