"""Benchmark: FIFO (baseline) vs fair-share on the same 21 workload files.

Measures, per run: worst light-user slowdown, worst heavy-user slowdown, total completion time (hours),
GPU utilization, and wall-clock time to simulate (milliseconds, median of 5 repeats).
Usage: python3 bench.py evidence/benchmark.csv
"""
import csv, glob, os, platform, statistics, sys, time
import simpy
import gpu_sched as g

HERE = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence", "benchmark.csv")
files = sorted(glob.glob(os.path.join(HERE, "workloads", "*.csv")))
rows, fails = [], 0
print(f"environment: Python {platform.python_version()}, SimPy {simpy.__version__}, {platform.system()} {platform.machine()}, "
      f"{os.cpu_count()} CPUs; code {g.code_version()}")
for path in files:
    name = os.path.splitext(os.path.basename(path))[0]
    jobs, rejected = g.load_workload(path)
    res = {}
    for pol in ("fifo", "fair"):
        times = []
        for _ in range(5):
            js = g.fresh(jobs)
            t0 = time.perf_counter(); state, events, _ = g.simulate(js, pol); times.append((time.perf_counter() - t0) * 1000)
        ok = not g.check_c2([j.id for j in js], events, js)
        fails += not ok
        s = g.summarize(js, pol, state)
        res[pol] = s
        rows.append([name, pol, len(js), len(rejected), f"{s['worst_light']:.2f}", f"{s['worst_heavy']:.2f}",
                     f"{s['makespan']:.2f}", f"{s['util']*100:.1f}", f"{statistics.median(times):.2f}", str(ok).lower()])
    f, r = res["fifo"], res["fair"]
    cut = 1 - r["worst_light"] / f["worst_light"]; change = r["makespan"] / f["makespan"] - 1
    q1 = "pass" if cut >= 0.5 and change <= 0.10 else "fail"
    rows[-1] += [f"{cut*100:.0f}", f"{change*100:+.1f}", q1]
    rows[-2] += ["", "", ""]
    print(f"{name:12s} light slowdown {f['worst_light']:7.2f} -> {r['worst_light']:7.2f} ({cut*100:+4.0f}% cut), "
          f"completion {f['makespan']:6.2f} -> {r['makespan']:6.2f} h ({change*100:+5.1f}%), Q1 {q1}")
with open(out, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["workload", "policy", "jobs", "rejected", "worst_light_slowdown", "worst_heavy_slowdown",
                "total_completion_h", "utilization_pct", "sim_ms_median_of_5", "checks_pass",
                "light_slowdown_cut_pct", "completion_change_pct", "q1"])
    w.writerows(rows)
for group in ("burst", "heavy", "balanced"):
    q = [r for r in rows if r[0].startswith(group) and r[1] == "fair"]
    print(f"{group}: Q1 passed in {sum(r[-1] == 'pass' for r in q)} of {len(q)}")
ms = [float(r[8]) for r in rows]
print(f"simulation time per run: median {statistics.median(ms):.2f} ms, max {max(ms):.2f} ms; runs failing checks: {fails}")
