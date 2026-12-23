"""Shared 8-GPU cluster simulator: strict FIFO vs fair-share.

Both policies use strict order (no gap filling) and never pause running jobs.

Usage:
  python3 gpu_sched.py run --workload workloads/burst.csv --policy fair --seed 0 --out evidence/runs
  python3 gpu_sched.py run ... --stop-at-hours 30      # interrupted-run demonstration
  python3 gpu_sched.py generate --out workloads        # write the burst, balanced and heavy workloads
  python3 gpu_sched.py experiment                      # experiment 1 summary (all workloads, both policies)
"""
import argparse, csv, hashlib, math, os, random, subprocess, sys
import simpy

TOTAL_GPUS = 8
HALF_LIFE_H = 24.0
FIELDS = ["job_id", "user", "submit_h", "gpus", "run_h"]


class Job:
    def __init__(self, jid, user, submit, gpus, run):
        self.id, self.user, self.submit, self.gpus, self.run = jid, user, submit, gpus, run
        self.start = self.finish = None


class RunStopped(Exception):
    pass


class CheckFailed(Exception):
    pass


# ---------------------------------------------------------------- job loader
def validate(rows):
    """Reject impossible jobs before the run (requirement F1). Rows are Job objects."""
    ok, rejected, seen = [], [], set()
    for n, r in enumerate(rows, start=1):
        if r.id in seen:
            rejected.append((n, r.id, f"duplicate job_id {r.id}"))
        elif not (1 <= r.gpus <= TOTAL_GPUS):
            rejected.append((n, r.id, f"asks for {r.gpus} GPUs; cluster has {TOTAL_GPUS}"))
        elif r.run <= 0:
            rejected.append((n, r.id, "run time must be positive"))
        elif r.submit < 0:
            rejected.append((n, r.id, "submit time must not be negative"))
        else:
            ok.append(r)
            seen.add(r.id)
    return ok, rejected


def load_workload(path):
    """Read a workload CSV. Returns (accepted jobs, rejected rows as (row, job_id, reason))."""
    jobs, rejected = [], []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        missing_cols = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing_cols:
            raise ValueError(f"workload file is missing columns: {', '.join(missing_cols)}")
        for n, row in enumerate(reader, start=1):
            empty = [c for c in FIELDS if (row.get(c) or "").strip() == ""]
            if empty:
                rejected.append((n, row.get("job_id", ""), f"missing field {empty[0]}"))
                continue
            try:
                jobs.append(Job(int(row["job_id"]), row["user"].strip(), float(row["submit_h"]),
                                int(row["gpus"]), float(row["run_h"])))
            except ValueError:
                rejected.append((n, row["job_id"], "not a number"))
                continue
            jobs[-1].row = n
    ok, bad = validate(jobs)
    for n, jid, reason in bad:
        rejected.append((jobs[n - 1].row, jid, reason))
    rejected.sort(key=lambda r: r[0])
    return ok, rejected


def write_workload(path, jobs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for j in jobs:
            w.writerow([j.id, j.user, round(j.submit, 4), j.gpus, j.run])


# ------------------------------------------------------------- usage tracker
class Usage:
    """Decayed GPU-hours per user (half-life 24 h), updated at each event."""
    def __init__(self):
        self.u, self.last, self.running = {}, {}, {}

    def _advance(self, user, t):
        u, last, r = self.u.get(user, 0.0), self.last.get(user, 0.0), self.running.get(user, 0)
        dt = t - last
        if dt > 0:
            k = 0.5 ** (dt / HALF_LIFE_H)
            u = u * k + r * HALF_LIFE_H / math.log(2) * (1 - k)
        self.u[user], self.last[user] = u, t

    def change(self, user, t, delta_gpus):
        self._advance(user, t)
        self.running[user] = self.running.get(user, 0) + delta_gpus

    def value(self, user, t):
        self._advance(user, t)
        return self.u[user]


# ----------------------------------------------------------------- scheduler
def fair_share_factors(queue, running_users, usage, t):
    """F = 2^(-U/S) for every active user (a queued or running job at time t).
    S = 1 / number of active users. U = decayed GPU-hours / total of all active users."""
    active = sorted({j.user for j in queue} | running_users)
    S = 1.0 / len(active)
    raw = {a: usage.value(a, t) for a in active}
    total = sum(raw.values())
    F = {a: 2 ** (-(raw[a] / total if total > 0 else 0.0) / S) for a in active}
    return active, S, F


def pick_next(policy, queue, running_users, usage, t):
    if policy == "fifo":
        return min(queue, key=lambda j: (j.submit, j.id)), None
    active, S, F = fair_share_factors(queue, running_users, usage, t)
    return max(queue, key=lambda j: (F[j.user], -j.submit, -j.id)), (active, S, F)


def simulate(jobs, policy, stop_at_hours=None):
    """Run the jobs. Returns (state, events, decisions). Raises RunStopped or CheckFailed."""
    if policy not in ("fifo", "fair"):
        raise ValueError(f"unknown policy {policy!r}; use fifo or fair")
    env = simpy.Environment()
    state = {"free": TOTAL_GPUS, "max_in_use": 0, "pending": False}
    queue, running, usage, events, decisions = [], {}, Usage(), [], []

    def check_c1():
        in_use = sum(j.gpus for j in jobs if j.start is not None and j.finish is None)
        if not (0 <= state["free"] <= TOTAL_GPUS) or state["free"] + in_use != TOTAL_GPUS:
            raise CheckFailed(f"C1 violated at t={env.now:.2f} h: free={state['free']}, in use={in_use}")

    def start_next_jobs():
        started, info = [], None
        while queue:
            j, info_now = pick_next(policy, queue, {u for u, n in running.items() if n}, usage, env.now)
            info = info_now or info
            if j.gpus > state["free"]:
                break  # strict order: the chosen job waits, nothing jumps ahead
            queue.remove(j)
            state["free"] -= j.gpus
            if state["free"] < 0:
                raise CheckFailed(f"C1 violated at t={env.now:.2f} h")
            j.start = env.now
            usage.change(j.user, env.now, j.gpus)
            running[j.user] = running.get(j.user, 0) + 1
            state["max_in_use"] = max(state["max_in_use"], TOTAL_GPUS - state["free"])
            events.append(("start", j.id, env.now))
            started.append(j.id)
            env.process(run_job(j))
        check_c1()
        active, S, F = info if info else (sorted({j.user for j in queue} | {u for u, n in running.items() if n}), None, None)
        decisions.append((env.now, active, S, F, started, state["free"]))

    def request_decision():
        # one decision after every event already queued at this instant
        if not state["pending"]:
            state["pending"] = True
            def p():
                yield env.timeout(0)
                state["pending"] = False
                start_next_jobs()
            env.process(p())

    def run_job(j):
        yield env.timeout(j.run)
        state["free"] += j.gpus
        usage.change(j.user, env.now, -j.gpus)
        running[j.user] -= 1
        j.finish = env.now
        events.append(("finish", j.id, env.now))
        check_c1()
        request_decision()

    def arrive(j):
        yield env.timeout(j.submit)
        queue.append(j)
        request_decision()

    for j in jobs:
        env.process(arrive(j))
    if stop_at_hours is not None:
        env.run(until=stop_at_hours)
        if env.peek() != float("inf"):
            raise RunStopped(f"run stopped at t = {stop_at_hours:.2f} h")
    else:
        env.run()
    return state, events, decisions


# ----------------------------------------------------------- results recorder
def check_c2(accepted_ids, events, jobs=None):
    """Finished-ID set equals accepted-ID set, each ID starts and finishes exactly once,
    and (if jobs given) no start precedes its submission. Returns a list of problems."""
    problems = []
    for kind in ("start", "finish"):
        ids = [e[1] for e in events if e[0] == kind]
        missing = sorted(set(accepted_ids) - set(ids))
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        extra = sorted(set(ids) - set(accepted_ids))
        if missing:
            problems.append(f"{kind}: missing job {', '.join(map(str, missing))}")
        if repeated:
            problems.append(f"{kind}: repeated job {', '.join(map(str, repeated))}")
        if extra:
            problems.append(f"{kind}: unknown job {', '.join(map(str, extra))}")
    for j in jobs or []:
        if j.start is not None and j.start < j.submit:
            problems.append(f"job {j.id} starts before it was submitted")
    return problems


def light_users(jobs):
    dem = {}
    for j in jobs:
        dem[j.user] = dem.get(j.user, 0) + j.gpus * j.run
    tot, n = sum(dem.values()), len(dem)
    return {u: dem[u] / tot <= 1 / n for u in dem}


def summarize(jobs, policy, state):
    makespan = max(j.finish for j in jobs) - min(j.submit for j in jobs)
    util = sum(j.gpus * j.run for j in jobs) / (TOTAL_GPUS * makespan)
    per = {}
    for u in sorted({j.user for j in jobs}):
        mine = [j for j in jobs if j.user == u]
        waits = [j.start - j.submit for j in mine]
        slows = [(j.finish - j.submit) / j.run for j in mine]
        per[u] = dict(max_wait=max(waits), avg_wait=sum(waits) / len(waits),
                      max_slow=max(slows), avg_slow=sum(slows) / len(slows))
    x = [v["avg_slow"] for v in per.values()]
    jain = sum(x) ** 2 / (len(x) * sum(v * v for v in x))
    light = light_users(jobs)
    lw = max((per[u]["max_slow"] for u in per if light[u]), default=float("nan"))
    hv = max((per[u]["max_slow"] for u in per if not light[u]), default=float("nan"))
    return dict(policy=policy, makespan=makespan, util=util, jain=jain, per=per,
                worst_light=lw, worst_heavy=hv, max_in_use=state["max_in_use"])


def code_version():
    """First 12 characters of the SHA-256 of this script, so each result names the code that made it."""
    return sha256(os.path.abspath(__file__))[:12]


def save_atomic(path, rows):
    """Write to a temporary file, then rename, so a reader never sees half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        csv.writer(f).writerows(rows)
    os.replace(tmp, path)


def write_results(out_dir, run_id, workload, seed, jobs, rejected, decisions, s, c2_ok):
    os.makedirs(out_dir, exist_ok=True)
    paths = {k: os.path.join(out_dir, f"{run_id}_{k}.csv") for k in ("results", "decisions", "rejected", "summary")}
    existing = [p for p in paths.values() if os.path.exists(p)]
    if existing:
        raise FileExistsError(f"refusing to overwrite {existing[0]}; delete it or use another seed or folder")
    save_atomic(paths["results"], [["run_id", "job_id", "user", "submit_h", "gpus", "run_h", "start_h",
                                    "finish_h", "wait_h", "slowdown"]] +
                [[run_id, j.id, j.user, f"{j.submit:.4f}", j.gpus, j.run, f"{j.start:.4f}", f"{j.finish:.4f}",
                  f"{j.start - j.submit:.2f}", f"{(j.finish - j.submit) / j.run:.2f}"]
                 for j in sorted(jobs, key=lambda j: j.id)])
    save_atomic(paths["decisions"], [["run_id", "t_h", "active_users", "share", "priorities", "started_ids", "free_after"]] +
                [[run_id, f"{t:.4f}", ";".join(a), "" if S is None else f"{S:.3f}",
                  "" if F is None else ";".join(f"{u}={F[u]:.3f}" for u in sorted(F)),
                  ";".join(map(str, st)), free] for t, a, S, F, st, free in decisions])
    save_atomic(paths["rejected"], [["row", "job_id", "reason"]] + [list(r) for r in rejected])
    save_atomic(paths["summary"], [["run_id", "policy", "workload", "seed", "code_version", "accepted_jobs",
                                    "rejected_jobs", "total_completion_h", "utilization", "worst_light_slowdown",
                                    "worst_heavy_slowdown", "jain", "c1_pass", "c2_pass"],
                                   [run_id, s["policy"], workload, seed, code_version(), len(jobs), len(rejected),
                                    f"{s['makespan']:.2f}", f"{s['util']:.3f}", f"{s['worst_light']:.2f}",
                                    f"{s['worst_heavy']:.2f}", f"{s['jain']:.3f}", "true", str(c2_ok).lower()]])
    return paths


def run(workload_path, policy, seed, out_dir, stop_at_hours=None):
    """Full path: load -> simulate -> check -> save. Returns (summary, paths)."""
    random.seed(seed)  # the simulation itself uses no randomness; seed is recorded for traceability
    jobs, rejected = load_workload(workload_path)
    workload = os.path.splitext(os.path.basename(workload_path))[0]
    run_id = f"{workload}-{policy}-s{seed}"
    print(f"{run_id}: {len(jobs)} jobs accepted, {len(rejected)} rejected")
    for row, jid, reason in rejected:
        print(f"  rejected row {row} (job {jid}): {reason}")
    state, events, decisions = simulate(jobs, policy, stop_at_hours)
    problems = check_c2([j.id for j in jobs], events, jobs)
    if problems:
        raise CheckFailed("C2 violated: " + "; ".join(problems))
    s = summarize(jobs, policy, state)
    paths = write_results(out_dir, run_id, workload, seed, jobs, rejected, decisions, s, True)
    print(f"  total completion {s['makespan']:.2f} h, utilization {s['util']*100:.1f}%, "
          f"worst light slowdown {s['worst_light']:.2f}, worst heavy slowdown {s['worst_heavy']:.2f}")
    for u, v in s["per"].items():
        print(f"  {u:5s} longest wait {v['max_wait']:6.2f} h, max slowdown {v['max_slow']:6.2f}")
    print(f"  saved {paths['summary']}")
    return s, paths


# ----------------------------------------------------------------- workloads
def burst():
    jobs = [Job(i, "Ben", 0.0, 4, 6.0) for i in range(1, 21)]
    jobs.append(Job(21, "Ana", 5 / 60, 1, 0.5))
    jobs += [Job(22, "Chen", 1.0, 2, 3.0), Job(23, "Chen", 1.0, 2, 3.0)]
    return jobs


def random_workload(kind, seed):
    rng = random.Random(seed)
    jobs, jid = [], 1
    def add(user, n, t0, t1):
        nonlocal jid
        for _ in range(n):
            jobs.append(Job(jid, user, round(rng.uniform(t0, t1), 2), rng.choice([1, 2, 4]),
                            rng.choice([0.5, 1, 2, 4, 6])))
            jid += 1
    if kind == "balanced":
        for u in ("Ana", "Ben", "Chen"):
            add(u, 10, 0, 24)
    else:  # one heavy user
        add("Ben", 30, 0, 2)
        add("Ana", 5, 0, 24)
        add("Chen", 5, 0, 24)
    return jobs


def fresh(jobs):
    return [Job(j.id, j.user, j.submit, j.gpus, j.run) for j in jobs]


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--workload", required=True)
    r.add_argument("--policy", required=True, choices=["fifo", "fair"])
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--out", default="evidence/runs")
    r.add_argument("--stop-at-hours", type=float)
    g = sub.add_parser("generate")
    g.add_argument("--out", default="workloads")
    sub.add_parser("experiment")
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        os.makedirs(a.out, exist_ok=True)
        write_workload(os.path.join(a.out, "burst.csv"), burst())
        for kind in ("balanced", "heavy"):
            for seed in range(1, 11):
                write_workload(os.path.join(a.out, f"{kind}_s{seed}.csv"), random_workload(kind, seed))
        print(f"wrote 21 workload files to {a.out}")
        return 0
    if a.cmd == "experiment":
        for kind in ("burst", "balanced", "heavy"):
            for seed in ([0] if kind == "burst" else range(1, 11)):
                base = burst() if kind == "burst" else random_workload(kind, seed)
                out = []
                for pol in ("fifo", "fair"):
                    js = fresh(base); st, ev, _ = simulate(js, pol); out.append(summarize(js, pol, st))
                f, s = out
                print(f"{kind:8s} seed {seed:2d}: worst light slowdown {f['worst_light']:7.2f} -> {s['worst_light']:7.2f}"
                      f"  completion {f['makespan']:6.2f} -> {s['makespan']:6.2f} h")
        return 0
    try:
        run(a.workload, a.policy, a.seed, a.out, a.stop_at_hours)
    except RunStopped as e:
        print(f"ERROR: {e}; no results were saved", file=sys.stderr)
        return 2
    except (CheckFailed, FileExistsError, ValueError) as e:
        print(f"ERROR: {e}; no results were saved", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
