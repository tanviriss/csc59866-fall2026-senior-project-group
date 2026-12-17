"""Draws Figure 9 from the full grid's results.csv.

Run:  python3 experiments/plot_full_grid.py evidence/a6_full_grid/results.csv
Writes: assets/full_grid_results.png and assets/full_grid_results.svg
"""

import csv
import os
import statistics
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
rows = [r for r in csv.DictReader(open(sys.argv[1])) if r["q"] == "0.99"]

budgets = ["512", "2048", "8192", "32768"]
blabels = ["512 B", "2 KiB", "8 KiB", "32 KiB"]
hosts = ["4", "16", "64", "256"]

fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.8))

colors = {"ddsketch": "#1f5fa8", "sample": "#d98a00"}
names = {"ddsketch": "Merged DDSketch", "sample": "Merged uniform sample"}
for m in ("ddsketch", "sample"):
    worst = [max(float(r["rel_error_pct"]) for r in rows if r["method"] == m and r["budget_bytes"] == x)
             for x in budgets]
    med = [statistics.median(float(r["rel_error_pct"]) for r in rows
                             if r["method"] == m and r["budget_bytes"] == x) for x in budgets]
    a.plot(blabels, worst, "-o", color=colors[m], label=f"{names[m]}, worst")
    a.plot(blabels, med, "--o", color=colors[m], alpha=0.7, label=f"{names[m]}, median")
    for i, v in enumerate(worst):
        a.annotate(f"{v:.1f}%", (i, v), textcoords="offset points",
                   xytext=(0, 7) if m == "sample" else (12, -13),
                   ha="center", fontsize=8, color=colors[m])
a.axhline(1.0, color="grey", linestyle=":", linewidth=1)
a.text(-0.05, 1.1, "1% target (Q1)", fontsize=8, color="grey", ha="left")
a.set_yscale("log")
a.set_ylim(0.3, 1500)
a.set_xlabel("Memory per host")
a.set_ylabel("p99 relative error, percent (log scale)")
a.set_title("(a) Error against memory, 160 settings per budget", fontsize=10)
a.legend(fontsize=8, loc="upper right")

skew_names = {"0.0": "Even traffic (skew 0)", "1.0": "Skew 1", "2.0": "Skew 2",
              "slow_small": "Slow small host (0.1% of traffic, 10x slower)"}
skew_colors = {"0.0": "#7a7a7a", "1.0": "#5aa05a", "2.0": "#2e7d32", "slow_small": "#c62828"}
for sk, label in skew_names.items():
    med = [statistics.median(float(r["rel_error_pct"]) for r in rows if r["method"] == "local_p99_avg"
                             and r["skew"] == sk and r["H"] == h) for h in hosts]
    b.plot(hosts, med, "-o", color=skew_colors[sk], label=label,
           linewidth=2.2 if sk == "slow_small" else 1.4)
    if sk == "slow_small":
        for i, v in enumerate(med):
            b.annotate(f"{v:.1f}%", (i, v), textcoords="offset points", xytext=(6, 4),
                       fontsize=8, color=skew_colors[sk])
b.set_yscale("log")
b.set_ylim(1e-3, 1e5)
b.set_xlabel("Simulated hosts")
b.set_ylabel("Median p99 relative error, percent (log scale)")
b.set_title("(b) Averaging local p99 values, by traffic shape", fontsize=10)
b.legend(fontsize=8, loc="upper right")

fig.suptitle("Full synthetic grid: 640 settings, 10,000,000 latencies each", fontsize=11)
fig.tight_layout()
for ext in ("png", "svg"):
    fig.savefig(os.path.join(ROOT, "assets", f"full_grid_results.{ext}"), dpi=150)
print("wrote assets/full_grid_results.png and .svg")
