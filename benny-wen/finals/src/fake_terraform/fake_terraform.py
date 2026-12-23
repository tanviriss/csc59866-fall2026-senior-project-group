#!/usr/bin/env python3
"""Stand-in Terraform for the demo and the tests.

It answers each call with the next value from the file named by FAKE_TF_RESULTS.
Values: 0, 1, 2, or hang (sleeps so the tool's time limit stops it).
It logs every command it receives to FAKE_TF_LOG (rule C2 check).
It never touches any real infrastructure.
"""
import os
import sys
import time

results_file = os.environ.get("FAKE_TF_RESULTS")
log_file = os.environ.get("FAKE_TF_LOG")
if log_file:
    with open(log_file, "a") as log:
        log.write("terraform " + " ".join(sys.argv[1:]) + "\n")
if not results_file:
    sys.stderr.write("fake terraform: FAKE_TF_RESULTS is not set\n")
    sys.exit(1)

values = [line.strip() for line in open(results_file) if line.strip()]
counter_file = results_file + ".pos"
position = int(open(counter_file).read()) if os.path.exists(counter_file) else 0
with open(counter_file, "w") as counter:
    counter.write(str(position + 1))
value = values[position] if position < len(values) else values[-1]

if value == "hang":
    time.sleep(600)
elif value == "1":
    sys.stderr.write(os.environ.get("FAKE_TF_ERROR", "Error: stand-in failure") + "\n")
    sys.exit(1)
sys.exit(int(value))
