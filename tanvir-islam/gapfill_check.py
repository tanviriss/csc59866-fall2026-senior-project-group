"""Check whether gap filling fixes the T5 completion-time cost.

Loads a copy of gpu_sched.py with one change: when the chosen job does not fit, a later queued job may
start if it fits in the free GPUs now and finishes before the chosen job could start (so the chosen job
is never delayed). gpu_sched.py itself is not changed.
Usage: python3 gapfill_check.py
"""
import glob, os, sys, types
import gpu_sched as g

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "gpu_sched.py")).read()
OLD = '''            if j.gpus > state["free"]:
                break  # strict order: the chosen job waits, nothing jumps ahead'''
NEW = '''            if j.gpus > state["free"]:
                ends = sorted((x.start + x.run, x.gpus) for x in jobs if x.start is not None and x.finish is None)
                f, ready = state["free"], None
                for end, n in ends:
                    f += n
                    if f >= j.gpus:
                        ready = end
                        break
                fill = next((k for k in sorted(queue, key=lambda x: (x.submit, x.id))
                             if k is not j and k.gpus <= state["free"] and env.now + k.run <= ready + 1e-9), None)
                if fill is None:
                    break
                j = fill'''
assert OLD in src, "gpu_sched.py changed; update this check"
gf = types.ModuleType("gpu_sched_gapfill")
exec(compile(src.replace(OLD, NEW), "gpu_sched_gapfill", "exec"), gf.__dict__)


def run(mod, jobs, pol):
    js = [mod.Job(j.id, j.user, j.submit, j.gpus, j.run) for j in jobs]
    state, events, _ = mod.simulate(js, pol)
    assert not mod.check_c2([j.id for j in js], events, js), "C2 failed"
    return js, mod.summarize(js, pol, state)


def t5_workload():  # same as T5 and analyze_t5.py
    jobs = [g.Job(i, "Ben", 0.0, 4, 6.0) for i in range(1, 11)]
    t, i = 0.5, 11
    while t <= 48.0001:
        jobs.append(g.Job(i, "Ana", round(t, 2), 1, 1.0)); t += 0.5; i += 1
    return jobs


# 1. T5 with and without gap filling
t5 = t5_workload()
for pol in ("fifo", "fair"):
    _, a = run(g, t5, pol)
    _, b = run(gf, t5, pol)
    print(f"T5 {pol}: total completion {a['makespan']:.2f} h -> {b['makespan']:.2f} h with gap filling")

# 2. Why: while Ben's chosen job waits under fair-share, how many GPUs are free?
js, _ = run(g, t5, "fair")
ts = sorted({j.submit for j in js} | {j.start for j in js} | {j.finish for j in js})
hours = {}
for a, b in zip(ts, ts[1:]):
    m = (a + b) / 2
    if any(j.user == "Ben" and j.submit <= m < j.start for j in js):
        ana = sum(1 for j in js if j.user == "Ana" and j.start <= m < j.finish)
        ben = sum(1 for j in js if j.user == "Ben" and j.start <= m < j.finish)
        ana_q = sum(1 for j in js if j.user == "Ana" and j.submit <= m < j.start)
        key = (ben, ana, ana_q)
        hours[key] = hours.get(key, 0) + (b - a)
print("T5 fair, hours while a Ben job waited, by (Ben jobs running, Ana jobs running, Ana jobs queued):")
for k, h in sorted(hours.items(), key=lambda x: -x[1]):
    print(f"  {k}: {h:.1f} h, free GPUs {8 - 4 * k[0] - k[1]}")

# 3. All 21 workloads: does gap filling change fair-share's results?
changed = shorter = worse = 0
for path in sorted(glob.glob(os.path.join(HERE, "workloads", "*.csv"))):
    jobs, _ = g.load_workload(path)
    _, a = run(g, jobs, "fair")
    _, b = run(gf, jobs, "fair")
    if (a["makespan"], a["worst_light"]) != (b["makespan"], b["worst_light"]):
        changed += 1
        shorter += b["makespan"] < a["makespan"] - 1e-9
        worse += b["worst_light"] > a["worst_light"] + 1e-9
        print(f"  {os.path.basename(path)}: completion {a['makespan']:.2f} -> {b['makespan']:.2f} h, "
              f"worst light slowdown {a['worst_light']:.2f} -> {b['worst_light']:.2f}")
print(f"workloads where gap filling changed fair-share's result: {changed} of 21; "
      f"shorter total completion in {shorter}; worse worst light-user slowdown in {worse}")
