"""T5 follow-up: GPU-hours left idle while jobs were waiting, FIFO vs fair-share.
Usage: python3 analyze_t5.py"""
import gpu_sched as g


def t5_workload():
    jobs = [g.Job(i, "Ben", 0.0, 4, 6.0) for i in range(1, 11)]
    t, i = 0.5, 11
    while t <= 48.0001:
        jobs.append(g.Job(i, "Ana", round(t, 2), 1, 1.0)); t += 0.5; i += 1
    return jobs


for pol in ("fifo", "fair"):
    js = t5_workload(); state, _, _ = g.simulate(js, pol); s = g.summarize(js, pol, state)
    ts = sorted({0.0} | {j.submit for j in js} | {j.start for j in js} | {j.finish for j in js})
    idle_waiting = idle_empty = 0.0
    for a, b in zip(ts, ts[1:]):
        m = (a + b) / 2
        used = sum(j.gpus for j in js if j.start <= m < j.finish)
        waiting = any(j.submit <= m < j.start for j in js)
        if waiting:
            idle_waiting += (8 - used) * (b - a)
        else:
            idle_empty += (8 - used) * (b - a)
    print(f"{pol}: total completion {s['makespan']:.2f} h, utilization {s['util']*100:.1f}%, "
          f"idle GPU-hours while jobs waited {idle_waiting:.1f}, idle GPU-hours with no job waiting {idle_empty:.1f}")
