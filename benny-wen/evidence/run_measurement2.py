#!/usr/bin/env python3
"""Measurement 2: seconds for approach B (one check) and approach C (driftcheck) on a real
Terraform project with no change, 10 runs each, taking turns. RUN WHERE TERRAFORM IS INSTALLED.
Usage: python3 evidence/run_measurement2.py PROJECT_DIR_ALREADY_APPLIED [TERRAFORM_PATH]
Run `terraform init` and `terraform apply` in PROJECT_DIR first (as in evidence/run_a1.sh)."""
import os, sys, time, tempfile, statistics
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from driftcheck import engine, baseline_b

proj = os.path.abspath(sys.argv[1]); tf = sys.argv[2] if len(sys.argv) > 2 else "terraform"
if os.path.isdir(tf):
    tf = os.path.join(tf, "terraform")   # accept the folder that holds the binary
hist = os.path.join(tempfile.mkdtemp(), "h.db")
b, c, bad = [], [], []
for i in range(10):
    t = time.monotonic(); s = baseline_b.run_baseline(proj, tf); b.append(time.monotonic() - t)
    if s != "in sync": bad.append(("B", i, s))
    t = time.monotonic(); r = engine.run_drift_check(proj, hist, tf); c.append(time.monotonic() - t)
    if r.status != "in sync": bad.append(("C", i, r.status))
for name, v in (("B (one check)", b), ("C (driftcheck)", c)):
    print("%s seconds: %s" % (name, " ".join("%.2f" % x for x in v)))
    print("   min %.2f  median %.2f  max %.2f" % (min(v), statistics.median(v), max(v)))
print("runs that did not end in sync (kept): %s" % (bad or "none"))
