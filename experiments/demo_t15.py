"""T15 demonstration (DESIGN.md Section 8.3): killed while saving, then resumed.

Steps, on the 25 setting threshold grid (10,000,000 latencies per setting):
  A  run uninterrupted
  B  run with --fault kill_before_commit=12, show the folder, rerun
  C  run and send a real SIGKILL (kill -9) partway through setting 12, show the folder, rerun
  then compare A, B and C byte for byte, check 300 rows with no repeated key,
  rerun a finished folder, and damage one committed part to show it is recomputed.

Run:  python3 experiments/demo_t15.py WORKDIR > evidence/a6_crash_resume.txt
"""

import csv
import filecmp
import glob
import os
import random
import signal
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRID = os.path.join(REPO, "config", "threshold_grid.json")


def say(*a):
    print(*a, flush=True)


def run(out, *extra):
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(REPO, "run_grid.py"), GRID, "--out", out,
                        "--quiet", *extra], cwd=REPO, capture_output=True, text=True)
    return r.returncode, time.time() - t0, (r.stdout + r.stderr).strip()


def folder(out):
    [d] = glob.glob(os.path.join(out, "*"))
    return d


def show(d):
    names = sorted(os.listdir(os.path.join(d, "parts")))
    csvs = [n for n in names if n.endswith(".csv")]
    others = [n for n in names if not n.endswith(".csv")]
    say(f"  parts/: {len(csvs)} committed .csv files; other files: {others or 'none'}")
    for n in csvs:
        rows = list(csv.DictReader(open(os.path.join(d, "parts", n))))
        assert len(rows) == 12, n
    say(f"  every committed part has 12 rows: yes")
    say(f"  results.csv present: {os.path.exists(os.path.join(d, 'results.csv'))}")
    say(f"  runner.pid present: {os.path.exists(os.path.join(d, 'runner.pid'))}")
    last = open(os.path.join(d, "run_log.txt")).read().rstrip().splitlines()[-1]
    say(f"  last run_log line: {last}")


def log_counts(d):
    text = open(os.path.join(d, "run_log.txt")).read()
    keys = {"discarded": "discarded", "skipped": "skipped", "newly committed": "committed (",
            "invalid part": "invalid part", "FINISHED": "FINISHED"}
    return {name: text.count(k) for name, k in keys.items()}


def main(work):
    os.makedirs(work, exist_ok=True)
    A, B, C = (os.path.join(work, x) for x in "ABC")
    say("== A: uninterrupted run ==")
    code, secs, _ = run(A)
    a = folder(A)
    say(f"  exit code {code}, {secs:.0f} s, log counts {log_counts(a)}")

    say("\n== B: --fault kill_before_commit=12 ==")
    code, secs, _ = run(B, "--fault", "kill_before_commit=12")
    b = folder(B)
    say(f"  exit code {code} after {secs:.0f} s (9 is the hook's exit)")
    show(b)

    say("\n== C: real SIGKILL during setting 12 ==")
    p = subprocess.Popen([sys.executable, os.path.join(REPO, "run_grid.py"), GRID, "--out", C],
                         cwd=REPO, stdout=subprocess.PIPE, text=True)
    for line in p.stdout:
        if line.startswith("setting 11 ") and "committed" in line:
            # Assignment 6: a setting now takes about 1.3 s instead of 6.1 s, so the kill
            # comes 0.2 to 1.0 s after setting 11 commits, while setting 12 is computed
            delay = random.Random(15).uniform(0.2, 1.0)
            time.sleep(delay)
            os.kill(p.pid, signal.SIGKILL)
            say(f"  sent SIGKILL {delay:.1f} s after setting 11 committed")
            break
    p.wait()
    c = folder(C)
    say(f"  exit status {p.returncode} (negative 9 means killed by SIGKILL)")
    show(c)

    for name, out, d in (("B", B, b), ("C", C, c)):
        say(f"\n== rerun {name} with the same command ==")
        code, secs, _ = run(out)
        say(f"  exit code {code}, {secs:.0f} s, log counts {log_counts(d)}")

    say("\n== compare ==")
    ra = os.path.join(a, "results.csv")
    for name, d in (("B", b), ("C", c)):
        same = filecmp.cmp(ra, os.path.join(d, "results.csv"), shallow=False)
        cmp = subprocess.run(["cmp", ra, os.path.join(d, "results.csv")], capture_output=True, text=True)
        say(f"  A vs {name}: byte identical {same}; cmp exit code {cmp.returncode} {cmp.stdout.strip()}")
    for name, d in (("A", a), ("B", b), ("C", c)):
        rows = list(csv.DictReader(open(os.path.join(d, "results.csv"))))
        keys = {(r["setting_key"], r["method"], r["q"]) for r in rows}
        say(f"  {name}: {len(rows)} data rows, {len(keys)} distinct (setting_key, method, q), "
            f"{len(os.listdir(os.path.join(d, 'parts')))} part files")

    say("\n== rerun the finished folder A ==")
    before = open(ra, "rb").read()
    code, secs, _ = run(A)
    lines = open(os.path.join(a, "run_log.txt")).read().rstrip().splitlines()
    tail = lines[-27:]
    say(f"  exit code {code}; skipped lines in this rerun: {sum('skipped' in l for l in tail)}; "
        f"newly committed: {sum('committed (' in l for l in tail)}; results.csv unchanged: {open(ra, 'rb').read() == before}")

    say("\n== negative case: delete the last row of one committed part in B, rerun ==")
    victim = sorted(glob.glob(os.path.join(b, "parts", "*.csv")))[7]
    lines = open(victim).read().splitlines(True)
    open(victim, "w").writelines(lines[:-1])
    say(f"  damaged {os.path.basename(victim)}: {len(lines) - 2} data rows left")
    code, secs, _ = run(B)
    inv = [l for l in open(os.path.join(b, "run_log.txt")) if "invalid part" in l]
    say(f"  exit code {code}; log: {inv[-1].strip() if inv else 'no invalid line'}")
    say(f"  A vs B byte identical after repair: "
        f"{filecmp.cmp(ra, os.path.join(b, 'results.csv'), shallow=False)}")


if __name__ == "__main__":
    main(sys.argv[1])
