#!/usr/bin/env python3
"""Fake Terraform (simulated). Reads FAKE_TF_RESULTS (a file, one result per line:
0, 1, 2, or hang). Returns the next result on each call, using FAKE_TF_RESULTS.pos as a
counter. Logs every command to FAKE_TF_LOG. For 1, prints FAKE_TF_ERROR (if set) to stderr.
'hang' writes its pid to FAKE_TF_LOG.pids and sleeps 30 seconds."""
import os, sys, time

results_file = os.environ["FAKE_TF_RESULTS"]
log = os.environ["FAKE_TF_LOG"]
with open(log, "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
pos_file = results_file + ".pos"
pos = int(open(pos_file).read()) if os.path.exists(pos_file) else 0
lines = [l.strip() for l in open(results_file) if l.strip()]
r = lines[pos] if pos < len(lines) else lines[-1]
open(pos_file, "w").write(str(pos + 1))
if r == "hang":
    with open(log + ".pids", "a") as f:
        f.write("%d\n" % os.getpid())
    time.sleep(30)
    sys.exit(0)
if r == "1" and os.environ.get("FAKE_TF_ERROR"):
    sys.stderr.write(os.environ["FAKE_TF_ERROR"] + "\n")
sys.exit(int(r))
