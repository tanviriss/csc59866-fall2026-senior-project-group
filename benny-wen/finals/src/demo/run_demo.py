#!/usr/bin/env python3
"""Runs the demo cases through the real driftcheck command and compares each
observed result with the expected one written in cases.json.

    python3 demo/run_demo.py            all cases
    python3 demo/run_demo.py 1 6        only cases 1 and 6
Prints, for each case: input, expected, observed, the saved history rows, and
the commands the stand-in Terraform received (all must be refresh-only plans).
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
FAKE = os.path.join(SRC, "fake_terraform", "fake_terraform.py")


def run_case(case):
    work = tempfile.mkdtemp(prefix="driftcheck_demo_")
    project = os.path.join(work, "project")
    os.makedirs(project)
    results = os.path.join(work, "results.txt")
    shutil.copy(os.path.join(HERE, "inputs", case["results"]), results)
    history = os.path.join(work, "history.db")
    log = os.path.join(work, "terraform-commands.log")
    env = dict(os.environ, FAKE_TF_RESULTS=results, FAKE_TF_LOG=log,
               PYTHONPATH=SRC)
    command = [sys.executable, "-m", "driftcheck", project, "--history", history,
               "--terraform", FAKE] + case["args"]
    finished = subprocess.run(command, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
    return work, history, log, finished


def parse(output):
    status = re.search(r"^Status: (.+)$", output, re.M)
    checks = re.search(r"^Checks run: (\d+)$", output, re.M)
    good = re.search(r"^Last good check: (.+)$", output, re.M)
    return (status.group(1) if status else None,
            int(checks.group(1)) if checks else None,
            good.group(1) if good else None)


def main(wanted):
    cases = json.load(open(os.path.join(HERE, "cases.json")))
    failures = 0
    for number, case in enumerate(cases, 1):
        if wanted and str(number) not in wanted:
            continue
        print("=" * 72)
        print("CASE " + case["name"])
        print("Input (fake Terraform answers, in order): " +
              ", ".join(open(os.path.join(HERE, "inputs", case["results"])).read().split()))
        expect = case["expect"]
        print("Expected: status=%s, checks run=%s, tool exit code=%s" % (
            expect["status"], expect["checks_run"], expect["exit_code"]))
        work, history, log, done = run_case(case)
        print("-" * 72)
        print(done.stdout.rstrip() if done.stdout else done.stderr.rstrip())
        status, checks, good = parse(done.stdout)
        ok = (status == expect["status"] and checks == expect["checks_run"]
              and done.returncode == expect["exit_code"]
              and ("last_good" not in expect or good == expect["last_good"]))
        print("-" * 72)
        print("Observed: status=%s, checks run=%s, tool exit code=%s" % (
            status, checks, done.returncode))
        rows = sqlite3.connect(history).execute(
            "SELECT seq, exit_code, result, failure_reason FROM checks "
            "ORDER BY check_id").fetchall()
        print("Saved history rows (seq, exit code, result, failure reason):")
        for row in rows:
            print("   ", row)
        commands = open(log).read().splitlines() if os.path.exists(log) else []
        refresh_only = all(c == "terraform plan -refresh-only -detailed-exitcode -input=false"
                           for c in commands)
        print("Commands the fake Terraform received: %d, all refresh-only plans: %s" % (
            len(commands), refresh_only))
        ok = ok and refresh_only and len(rows) == checks
        print("RESULT: " + ("MATCHES THE DESIGN" if ok else "DIFFERENT FROM THE DESIGN"))
        failures += 0 if ok else 1
        shutil.rmtree(work, ignore_errors=True)
    print("=" * 72)
    print("%s" % ("All shown cases match the expected results." if not failures
                  else "%d case(s) differ from the expected results." % failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
