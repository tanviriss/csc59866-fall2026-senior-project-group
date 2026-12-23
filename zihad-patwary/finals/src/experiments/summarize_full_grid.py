"""Summarize the 640 setting full grid for T10 to T12 (Q1 to Q3) and the error curves.

Run:  python3 experiments/summarize_full_grid.py out/<grid hash>
Reads results.csv, timing.csv and run_log.txt in that folder and prints the
tables used in DESIGN.md Section 10.14.
"""

import csv
import os
import statistics
import sys
from collections import defaultdict
from datetime import datetime

METHODS = ["ddsketch", "sample", "local_p99_avg"]
BUDGETS = ["512", "2048", "8192", "32768"]
HOSTS = ["4", "16", "64", "256"]
SKEWS = ["0.0", "1.0", "2.0", "slow_small"]
DISTS = ["lognormal", "pareto"]


def pct(xs):
    return f"median {statistics.median(xs):.3f} %, max {max(xs):.3f} %"


def main(folder):
    rows = list(csv.DictReader(open(os.path.join(folder, "results.csv"))))
    p99 = [r for r in rows if r["q"] == "0.99"]
    settings = {r["setting_key"] for r in rows}
    print(f"{folder}: {len(rows)} rows, {len(settings)} settings, statuses "
          f"{sorted({r['status'] for r in rows})}, code {sorted({r['code_version'] for r in rows})}")

    print("\nT10 / Q1: 64 hosts, skew 1, 8 KiB, 10,000,000 latencies, seeds 1 to 5, p99 error")
    for d in DISTS:
        for m in METHODS:
            rs = sorted((r for r in p99 if r["dist"] == d and r["method"] == m and r["H"] == "64"
                         and r["skew"] == "1.0" and r["budget_bytes"] == "8192"),
                        key=lambda r: int(r["seed"]))
            errs = [float(r["rel_error_pct"]) for r in rs]
            ok = len(errs) == 5 and max(errs) <= 1.0
            print(f"  {d:9s} {m:14s} seeds 1-5: {', '.join(f'{e:.3f}' for e in errs)} %; "
                  f"max {max(errs):.3f} %; within 1 % in every seed: {ok}")

    print("\nT11 / Q2: total summary bytes in the Q1 setting against 8 x N = 80,000,000 bytes")
    for d in DISTS:
        for m in ("ddsketch", "sample"):
            rs = [r for r in p99 if r["dist"] == d and r["method"] == m and r["H"] == "64"
                  and r["skew"] == "1.0" and r["budget_bytes"] == "8192"]
            tot = [int(r["summary_bytes_total"]) for r in rs]
            print(f"  {d:9s} {m:9s} {min(tot):,} to {max(tot):,} bytes, at most "
                  f"{max(tot) / 80_000_000 * 100:.3f} % (target at most 1 %)")

    print("\nT12 / Q3: time for the whole grid")
    timing = list(csv.DictReader(open(os.path.join(folder, "timing.csv"))))
    secs = [float(t["setting_seconds"]) for t in timing]
    log = open(os.path.join(folder, "run_log.txt")).read().splitlines()
    starts = [l for l in log if " STARTED " in l]
    fin = [l for l in log if " FINISHED " in l]
    stamp = lambda l: datetime.strptime(l.split(" ", 1)[0], "%Y-%m-%dT%H:%M:%S")
    print(f"  settings computed: {len(secs)}; sum of seconds per setting {sum(secs):.0f} s "
          f"({sum(secs) / 60:.1f} min), mean {statistics.mean(secs):.2f} s, max {max(secs):.2f} s")
    print(f"  processes that worked on the folder: {len(starts)}; first STARTED to last FINISHED "
          f"{(stamp(fin[-1]) - stamp(starts[0])).total_seconds():.0f} s")
    print(f"  {starts[0].split(' ', 1)[1]}")

    print("\nC4: DDSketch rows (all four quantiles)")
    dd = [r for r in rows if r["method"] == "ddsketch"]
    for b in BUDGETS:
        rs = [r for r in dd if r["budget_bytes"] == b]
        print(f"  {b:>5} bytes: {len(rs)} rows, bound_applies true {sum(r['bound_applies'] == 'true' for r in rs)}, "
              f"false {sum(r['bound_applies'] == 'false' for r in rs)}; within_bound false "
              f"{sum(r['within_bound'] == 'false' for r in rs)}")
    notapp = defaultdict(int)
    for r in dd:
        if r["bound_applies"] == "false":
            notapp[(r["budget_bytes"], r["dist"], r["q"])] += 1
    for k in sorted(notapp, key=lambda k: (int(k[0]), k[1], float(k[2]))):
        print(f"    bound not in force: {k[0]} bytes, {k[1]}, q {k[2]}: {notapp[k]} rows")

    print("\nError against memory: p99 relative error over all host counts, skews, distributions "
          "and seeds (160 settings per budget)")
    for m in METHODS:
        for b in BUDGETS:
            errs = [float(r["rel_error_pct"]) for r in p99 if r["method"] == m and r["budget_bytes"] == b]
            print(f"  {m:14s} {b:>5} bytes: {pct(errs)}")

    print("\nAveraging (local_p99_avg) p99 error by skew and host count, over budgets, "
          "distributions and seeds (40 settings each)")
    for sk in SKEWS:
        cells = []
        for h in HOSTS:
            errs = [float(r["rel_error_pct"]) for r in p99 if r["method"] == "local_p99_avg"
                    and r["skew"] == sk and r["H"] == h]
            cells.append(f"H {h}: {statistics.median(errs):.2f} / {max(errs):.2f}")
        print(f"  skew {sk:10s} " + "; ".join(cells) + "  (median / max %)")

    print("\nDDSketch and sample p99 error at 8 KiB by skew (all H, distributions, seeds)")
    for m in ("ddsketch", "sample"):
        for sk in SKEWS:
            errs = [float(r["rel_error_pct"]) for r in p99 if r["method"] == m
                    and r["skew"] == sk and r["budget_bytes"] == "8192"]
            print(f"  {m:9s} skew {sk:10s} {pct(errs)}")


if __name__ == "__main__":
    main(sys.argv[1])
