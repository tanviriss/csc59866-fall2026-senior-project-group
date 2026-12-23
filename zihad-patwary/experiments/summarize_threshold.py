"""Summarize the threshold grid's results.csv for Q5 (page decision) and p99 error.

Run:  python3 experiments/summarize_threshold.py out/<grid hash>/results.csv
"""

import csv
import statistics
import sys

TARGETS = ["240", "295", "300", "305", "360"]
METHODS = ["ddsketch", "sample", "local_p99_avg"]


def main(path):
    rows = [r for r in csv.DictReader(open(path)) if r["q"] == "0.99"]
    print(f"{path}: {len(rows)} rows at q 0.99 (25 settings x 3 methods)")
    print("\np99 estimates in ms by exact target and seed 1 to 5, and page decision flips")
    for t in TARGETS:
        for m in METHODS:
            rs = sorted((r for r in rows if r["method"] == m and r["target_p99_ms"] == t),
                        key=lambda r: int(r["seed"]))
            est = ", ".join(f"{float(r['estimate_ms']):.2f}" for r in rs)
            flips = sum(r["flip"] == "true" for r in rs)
            print(f"  exact {t} ms  {m:14s} [{est}]  flips {flips}")
    print("\nper method over all 25 settings")
    for m in METHODS:
        rs = [r for r in rows if r["method"] == m]
        err = [float(r["rel_error_pct"]) for r in rs]
        out_band = sum(r["flip"] == "true" and r["in_band"] == "false" for r in rs)
        in_band = sum(r["flip"] == "true" and r["in_band"] == "true" for r in rs)
        total = [int(r["summary_bytes_total"]) for r in rs]
        bound = {v: sum(r["within_bound"] == v for r in rs) for v in ("true", "false")}
        print(f"  {m:14s} p99 error median {statistics.median(err):.3f} %, max {max(err):.3f} %; "
              f"flips outside 297 to 303 ms: {out_band}; inside: {in_band}; "
              f"summary bytes total {min(total):,} to {max(total):,} "
              f"({max(total) / 80_000_000 * 100:.2f} % of 80,000,000); "
              f"within_bound true {bound['true']}, false {bound['false']}")
    every = list(csv.DictReader(open(path)))
    dd = [r for r in every if r["method"] == "ddsketch"]
    print(f"\nddsketch rows at all four quantiles: {len(dd)}; bound_applies true "
          f"{sum(r['bound_applies'] == 'true' for r in dd)}; within_bound true "
          f"{sum(r['within_bound'] == 'true' for r in dd)}, false "
          f"{sum(r['within_bound'] == 'false' for r in dd)}")
    statuses = {r["status"] for r in every}
    print(f"\nrow statuses in the whole file: {sorted(statuses)}")


if __name__ == "__main__":
    main(sys.argv[1])
