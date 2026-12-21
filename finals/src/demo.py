"""Final demo: the core workflow of DESIGN.md, from a workload file to saved, checked results.

Input  : a workload CSV (job_id, user, submit_h, gpus, run_h) for one shared 8-GPU cluster
Actions: load and check jobs -> simulate strict FIFO and fair-share -> check C1 and C2 -> save results
Outcome: each user's wait and slowdown, the fairness target Q1, and four saved CSV files per run

Run:   pip install -r requirements.txt
       python3 demo.py            (pauses between steps; add --no-pause to run straight through)
Out of scope: gap filling, per-user GPU limit, public trace, real GPUs.
"""
import hashlib, os, shutil, subprocess, sys
import gpu_sched as g

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "demo_output")
BURST = os.path.join(HERE, "workloads", "burst.csv")
BAD = os.path.join(HERE, "workloads", "burst_bad_rows.csv")
T5 = os.path.join(HERE, "workloads", "t5_heavy_delay.csv")
PAUSE = "--no-pause" not in sys.argv


def step(n, title):
    if PAUSE and n > 1:
        input("\n[press Enter for the next step]")
    print(f"\n{'=' * 70}\nSTEP {n}. {title}\n{'=' * 70}")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]


def mark(ok):
    return "MATCH" if ok else "DIFFERENT"


if os.path.exists(OUT):
    shutil.rmtree(OUT)

# ---------------------------------------------------------------- 1. input
step(1, "Input: the burst workload (workloads/burst.csv)")
jobs, rejected = g.load_workload(BURST)
for u in ("Ben", "Ana", "Chen"):
    mine = [j for j in jobs if j.user == u]
    j = mine[0]
    print(f"  {u:5s} {len(mine):2d} job(s), {j.gpus} GPU(s) each, {j.run:g} h each, first submitted at t = {j.submit:.2f} h")
print(f"  Cluster: 8 GPUs. Accepted {len(jobs)} jobs, rejected {len(rejected)}.")
print("  Expected: under FIFO, Ana and Chen wait about 60 h behind Ben's batch.")

# ---------------------------------------------------------------- 2. FIFO
step(2, "Action: run strict FIFO (the baseline)")
fifo, _ = g.run(BURST, "fifo", 0, OUT)

# ---------------------------------------------------------------- 3. fair-share
step(3, "Action: run fair-share on the same jobs")
fair, paths = g.run(BURST, "fair", 0, OUT)
print("\n  The key decision at t = 6 h (from the saved decisions file):")
import csv
for row in csv.DictReader(open(paths["decisions"])):
    if row["t_h"] == "6.0000":
        print(f"    active users {row['active_users']}, share {row['share']}")
        print(f"    priorities   {row['priorities']}")
        print(f"    started jobs {row['started_ids']}  ->  GPUs free after: {row['free_after']}")
for row in csv.DictReader(open(paths["results"])):
    if row["job_id"] == "3":
        print(f"    Ben's job 3 waits (needs 4 GPUs, 3 free) and starts at t = {float(row['start_h']):.2f} h")

# ---------------------------------------------------------------- 4. compare
step(4, "Outcome: expected (DESIGN.md) vs observed")
cut = 1 - fair["worst_light"] / fifo["worst_light"]
change = fair["makespan"] / fifo["makespan"] - 1
checks = [
    ("FIFO: Ana's wait", "59.92 h", f"{fifo['per']['Ana']['max_wait']:.2f} h"),
    ("FIFO: Chen's wait", "59.00 h", f"{fifo['per']['Chen']['max_wait']:.2f} h"),
    ("FIFO: worst light slowdown", "120.83", f"{fifo['worst_light']:.2f}"),
    ("Fair: Ana's wait", "5.92 h", f"{fair['per']['Ana']['max_wait']:.2f} h"),
    ("Fair: Chen's wait", "5.00 h", f"{fair['per']['Chen']['max_wait']:.2f} h"),
    ("Fair: Ben's longest wait", "57.00 h", f"{fair['per']['Ben']['max_wait']:.2f} h"),
    ("Fair: worst light slowdown", "12.83", f"{fair['worst_light']:.2f}"),
    ("Total completion, both", "63.00 h", f"{fair['makespan']:.2f} h"),
    ("Most GPUs in use (C1)", "8", f"{max(fifo['max_in_use'], fair['max_in_use'])}"),
]
print(f"  {'Measure':28s} {'Expected':>10s} {'Observed':>10s}")
for name, exp, obs in checks:
    print(f"  {name:28s} {exp:>10s} {obs:>10s}   {mark(exp == obs)}")
print(f"\n  Q1 target: cut worst light slowdown >= 50% with <= 10% more total time")
print(f"  Observed : cut {cut*100:.0f}%, total time {change*100:+.1f}%  ->  Q1 {'PASS' if cut >= 0.5 and change <= 0.10 else 'FAIL'}")
print(f"  Saved files in demo_output/: {', '.join(sorted(os.listdir(OUT)))}")

# ---------------------------------------------------------------- 5. bad input
step(5, "Adverse input: four bad rows added (workloads/burst_bad_rows.csv)")
print("  Expected: 23 accepted, 4 rejected with reasons, same results as step 3.")
g.run(BAD, "fair", 0, OUT)

# ---------------------------------------------------------------- 6. interrupted run
step(6, "Adverse case: the run is stopped at t = 30 h")
stop_dir = os.path.join(OUT, "stopped")
print("  Expected: error, exit code 2, nothing saved; a rerun gives identical files.")
p = subprocess.run([sys.executable, os.path.join(HERE, "gpu_sched.py"), "run", "--workload", BURST,
                    "--policy", "fair", "--seed", "0", "--out", stop_dir, "--stop-at-hours", "30"],
                   capture_output=True, text=True)
print(f"  Observed: {p.stderr.strip()}  (exit code {p.returncode})")
print(f"  Output folder created: {os.path.exists(stop_dir)}")
print("  Recovery: rerun the same command without the stop.")
rerun = os.path.join(OUT, "rerun")
subprocess.run([sys.executable, os.path.join(HERE, "gpu_sched.py"), "run", "--workload", BURST,
                "--policy", "fair", "--seed", "0", "--out", rerun], capture_output=True)
a, b = paths["results"], os.path.join(rerun, "burst-fair-s0_results.csv")
print(f"  SHA-256 of results: first run {sha(a)}, rerun {sha(b)}  ->  {'IDENTICAL' if sha(a) == sha(b) else 'DIFFERENT'}")

# ---------------------------------------------------------------- 7. known limit
step(7, "Known limit: T5, one heavy user and a steady stream of small jobs")
jobs, _ = g.load_workload(T5)
res = {}
for pol in ("fifo", "fair"):
    js = g.fresh(jobs)
    st, _, _ = g.simulate(js, pol)
    res[pol] = g.summarize(js, pol, st)
f, r = res["fifo"], res["fair"]
print(f"  Ana's worst slowdown : FIFO {f['per']['Ana']['max_slow']:.2f} -> fair {r['per']['Ana']['max_slow']:.2f}")
print(f"  Ben's longest wait   : FIFO {f['per']['Ben']['max_wait']:.2f} h -> fair {r['per']['Ben']['max_wait']:.2f} h")
print(f"  Total completion     : FIFO {f['makespan']:.2f} h -> fair {r['makespan']:.2f} h "
      f"({(r['makespan'] / f['makespan'] - 1) * 100:+.0f}%, above the 10% limit)")
print("  Why: Ben's next job needs 4 GPUs but only 2 are free while Ana's small jobs run.")
print("  Next step (Semester II, M1): test a reservation rule.")
print("\nDemo finished.")
