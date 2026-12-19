"""Print the p99 rows of a results.csv as a short table that reads well on screen.

Usage:  python3 show_rows.py <results.csv> [q]

Standard library only. It reads the simulator's output and changes nothing.
"""

import csv
import sys

LABELS = {"ddsketch": "merged DDSketch", "sample": "merged sample", "local_p99_avg": "average of p99s"}


def yes_no(v):
    return {"true": "yes", "false": "no"}.get(v, "")


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    q = argv[2] if len(argv) > 2 else "0.99"
    with open(argv[1], newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["q"] == q]
    if not rows:
        sys.exit(f"no rows at q {q} in {argv[1]}")
    head = ["setting", "method", "estimate ms", "exact ms", "error %", "hosts", "requests",
            "complete", "pages?", "exact pages?", "flip"]
    table = []
    for r in rows:
        hosts = f"{r['hosts_covered']} of {r['hosts_expected']}"
        reqs = f"{int(r['requests_covered']):,}" if r["requests_covered"] else "unknown"
        table.append([r["setting_key"], LABELS.get(r["method"], r["method"]),
                      f"{float(r['estimate_ms']):.2f}", f"{float(r['exact_ms']):.2f}",
                      f"{float(r['rel_error_pct']):.2f}", hosts, reqs, yes_no(r["complete"]),
                      yes_no(r["page_estimate"]), yes_no(r["page_exact"]), yes_no(r["flip"])])
    widths = [max(len(str(x)) for x in col) for col in zip(head, *table)]
    line = "  ".join(h.ljust(w) for h, w in zip(head, widths))
    print(line)
    print("  ".join("=" * w for w in widths))
    for t in table:
        print("  ".join(str(x).ljust(w) for x, w in zip(t, widths)))
    print(f"\n{len(rows)} rows at q {q}. Page threshold is 300 ms; "
          "\"requests unknown\" means averaging cannot say how many requests it covers.")


if __name__ == "__main__":
    main(sys.argv)
