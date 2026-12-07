"""Q4 answer speed benchmark (DESIGN.md Sections 2 and 10.5).

Measured: seconds from creating the coordinator, through all 256 submits
(every digest check and merge), close() and answer(0.99).
Baseline: exact pooling, the cost a summary has to beat: concatenate every
host's latencies, sort them and take the nearest rank p99.
Host sketch building is timed separately and is not part of either number,
because in a real fleet each host builds its own summary in parallel.

Run:  python3 bench/q4_answer_speed.py                 # 10M and 20M latencies, 10 runs
      python3 bench/q4_answer_speed.py --ci            # 1M and 2M latencies, 3 runs
Writes the raw timings to --out (CSV) and prints a summary.
"""

import argparse
import csv
import os
import platform
import statistics
import sys
import time

import numpy as np
import ddsketch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fleetsim import data, hosts, partition          # noqa: E402
from fleetsim.coordinator import Coordinator          # noqa: E402
from fleetsim.exact import nearest_rank               # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosts", type=int, default=256)
    ap.add_argument("--budget", type=int, default=32768)
    ap.add_argument("--sizes", type=int, nargs="+", default=[10_000_000, 20_000_000])
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--ci", action="store_true", help="small workload for CI")
    ap.add_argument("--out", default=None, help="CSV of raw timings")
    a = ap.parse_args()
    if a.ci:
        a.sizes, a.runs = [1_000_000, 2_000_000], 3
    alpha, cap = hosts.alpha_for(a.budget), hosts.bin_cap_for(a.budget)
    print(f"python {platform.python_version()} numpy {np.__version__} ddsketch {ddsketch.__version__} "
          f"on {platform.system()} {platform.machine()} {platform.processor() or ''}".rstrip())
    print(f"workload: lognormal seed 1, {a.hosts} hosts, skew 1, {a.budget} bytes per host "
          f"(alpha {alpha}, cap {cap}), q 0.99; {a.warmup} warm up run discarded, {a.runs} timed runs")
    raw, failures = [], []
    for n in a.sizes:
        values = data.synthetic("lognormal", n, 1)
        parts, ledger = partition.split(values, a.hosts, 1.0, 1)
        t0 = time.perf_counter()
        envs = [hosts.make_envelope("bench:ddsketch", h, "ddsketch", parts[h], a.budget, 1)
                for h in range(a.hosts)]
        build_s = time.perf_counter() - t0
        exact = nearest_rank(np.sort(values), 0.99)
        max_bins = max(hosts.occupied_bins(e.summary) for e in envs)
        for run in range(a.warmup + a.runs):
            t0 = time.perf_counter()
            c = Coordinator("bench", "ddsketch", range(a.hosts), a.budget, alpha=alpha, bin_cap=cap)
            outs = [c.submit(e) for e in envs]
            c.close()
            ans = c.answer(0.99)
            coord_s = time.perf_counter() - t0
            t0 = time.perf_counter()
            pooled = np.sort(np.concatenate(parts))
            exact_val = nearest_rank(pooled, 0.99)
            exact_s = time.perf_counter() - t0
            ok = (outs.count("ACCEPTED") == a.hosts and ans.complete
                  and ans.requests_covered == n and exact_val == exact)
            if not ok:
                failures.append((n, run, outs.count("ACCEPTED"), ans.error))
            if run >= a.warmup:
                raw.append({"latencies": n, "run": run - a.warmup + 1,
                            "coordinator_s": f"{coord_s:.4f}", "exact_sort_s": f"{exact_s:.4f}",
                            "estimate_ms": f"{ans.estimate_ms:.4f}", "exact_ms": f"{exact:.4f}",
                            "ok": ok})
        rows = [r for r in raw if r["latencies"] == n]
        cs = [float(r["coordinator_s"]) for r in rows]
        es = [float(r["exact_sort_s"]) for r in rows]
        err = abs(float(rows[0]["estimate_ms"]) - exact) / exact * 100
        print(f"{n:>11,} latencies: coordinator median {statistics.median(cs):.3f} s, "
              f"max {max(cs):.3f} s | exact sort median {statistics.median(es):.3f} s, "
              f"max {max(es):.3f} s | host builds {build_s:.1f} s (not timed) | "
              f"largest host {max_bins} bins | p99 {float(rows[0]['estimate_ms']):.2f} ms "
              f"vs exact {exact:.2f} ms ({err:.2f} %)")
    under = sum(float(r["coordinator_s"]) < 1.0 for r in raw)
    print(f"Q4 target (every run under 1 s): {under} of {len(raw)} runs under 1 s; "
          f"failed runs: {len(failures)} {failures if failures else ''}".rstrip())
    if a.out:
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(raw[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(raw)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
