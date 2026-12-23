"""Tests T1 to T5 from DESIGN.md Section 10. Run with: python3 -m unittest -v"""
import os, subprocess, sys, tempfile, unittest
import gpu_sched as g

HERE = os.path.dirname(os.path.abspath(__file__))
BURST = os.path.join(HERE, "workloads", "burst.csv")


def cli(*args):
    return subprocess.run([sys.executable, os.path.join(HERE, "gpu_sched.py"), *args],
                          capture_output=True, text=True)


class T1Normal(unittest.TestCase):
    """T1 normal operation (F2, F3, F4, Q1): burst workload, both policies."""
    def test_burst_both_policies(self):
        with tempfile.TemporaryDirectory() as d:
            fifo, _ = g.run(BURST, "fifo", 0, d)
            fair, paths = g.run(BURST, "fair", 0, d)
            self.assertAlmostEqual(fifo["per"]["Ana"]["max_wait"], 59.92, places=2)
            self.assertAlmostEqual(fifo["per"]["Chen"]["max_wait"], 59.00, places=2)
            self.assertAlmostEqual(fifo["makespan"], 63.00, places=2)
            self.assertAlmostEqual(fifo["util"], 0.977, places=3)
            self.assertAlmostEqual(fair["per"]["Ana"]["max_wait"], 5.92, places=2)
            self.assertAlmostEqual(fair["per"]["Chen"]["max_wait"], 5.00, places=2)
            self.assertAlmostEqual(fair["makespan"], 63.00, places=2)
            self.assertAlmostEqual(fair["worst_light"], 12.83, places=2)
            self.assertGreaterEqual(1 - fair["worst_light"] / fifo["worst_light"], 0.50)   # Q1 benefit
            self.assertLessEqual(fair["makespan"] / fifo["makespan"] - 1, 0.10)            # Q1 cost limit
            with open(paths["results"]) as f:
                rows = f.read().splitlines()
            job3 = next(r for r in rows if r.split(",")[1] == "3")
            self.assertEqual(job3.split(",")[6], "6.5000")                                # Ben's job 3 starts at 6.5 h


class T2Correctness(unittest.TestCase):
    """T2 correctness rule (C1, C2)."""
    def test_c1_fixture_both_policies(self):
        for pol in ("fifo", "fair"):
            jobs = [g.Job(1, "Ben", 0, 4, 1.0), g.Job(2, "Ana", 0.5, 4, 1.0), g.Job(3, "Chen", 0.5, 4, 1.0)]
            state, events, _ = g.simulate(jobs, pol)   # C1 is checked after every event inside simulate
            self.assertEqual(state["max_in_use"], 8)
            self.assertEqual({j.id: j.start for j in jobs}, {1: 0, 2: 0.5, 3: 1.0})
            self.assertEqual(g.check_c2([1, 2, 3], events, jobs), [])

    def test_c2_catches_missing_and_repeated(self):
        events = [("start", 1, 0), ("start", 2, 0), ("start", 3, 0),
                  ("finish", 1, 1), ("finish", 2, 1), ("finish", 2, 1)]
        problems = g.check_c2([1, 2, 3], events)
        self.assertIn("finish: missing job 3", problems)
        self.assertIn("finish: repeated job 2", problems)


class T3Interrupted(unittest.TestCase):
    """T3 adverse (selected): run stopped at 30 h leaves no results; reruns are identical."""
    def test_interrupt_then_rerun(self):
        before = g.sha256(BURST)
        with tempfile.TemporaryDirectory() as d:
            stopped = cli("run", "--workload", BURST, "--policy", "fair", "--seed", "0",
                          "--out", d, "--stop-at-hours", "30")
            self.assertEqual(stopped.returncode, 2)
            self.assertIn("run stopped at t = 30.00 h", stopped.stderr)
            self.assertEqual(os.listdir(d), [])                       # no results and no .tmp file
            self.assertEqual(g.sha256(BURST), before)                 # workload unchanged
            r1, r2 = os.path.join(d, "a"), os.path.join(d, "b")
            self.assertEqual(cli("run", "--workload", BURST, "--policy", "fair", "--seed", "0", "--out", r1).returncode, 0)
            self.assertEqual(cli("run", "--workload", BURST, "--policy", "fair", "--seed", "0", "--out", r2).returncode, 0)
            for kind in ("results", "decisions", "summary"):
                f = f"burst-fair-s0_{kind}.csv"
                self.assertEqual(g.sha256(os.path.join(r1, f)), g.sha256(os.path.join(r2, f)))


class T4InvalidInput(unittest.TestCase):
    """T4 adverse: invalid rows are rejected with reasons; valid jobs give T1's results."""
    def test_bad_rows(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "burst_bad.csv")
            with open(BURST) as f:
                text = f.read()
            text += "24,Ana,1.0,10,1.0\n25,Ana,1.0,1,-1\n21,Ana,2.0,1,0.5\n26,Ana,2.0,,1.0\n"
            with open(path, "w") as f:
                f.write(text)
            jobs, rejected = g.load_workload(path)
            self.assertEqual(len(jobs), 23)
            self.assertEqual([r[2] for r in rejected], ["asks for 10 GPUs; cluster has 8", "run time must be positive",
                                                        "duplicate job_id 21", "missing field gpus"])
            s, _ = g.run(path, "fair", 0, os.path.join(d, "out"))
            self.assertAlmostEqual(s["per"]["Ana"]["max_wait"], 5.92, places=2)
            self.assertAlmostEqual(s["makespan"], 63.00, places=2)


class T5HeavyUserDelayed(unittest.TestCase):
    """T5 adverse: light user keeps arriving; heavy user's jobs are delayed but finish."""
    def test_heavy_delay(self):
        def workload():
            jobs = [g.Job(i, "Ben", 0.0, 4, 6.0) for i in range(1, 11)]
            t, i = 0.5, 11
            while t <= 48.0001:
                jobs.append(g.Job(i, "Ana", round(t, 2), 1, 1.0)); t += 0.5; i += 1
            return jobs
        out = {}
        for pol in ("fifo", "fair"):
            jobs = workload(); state, events, _ = g.simulate(jobs, pol)
            self.assertEqual(g.check_c2([j.id for j in jobs], events, jobs), [])
            out[pol] = g.summarize(jobs, pol, state)
            print(f"\n    T5 {pol}: Ana worst slowdown {out[pol]['per']['Ana']['max_slow']:.2f}, "
                  f"Ben longest wait {out[pol]['per']['Ben']['max_wait']:.2f} h, "
                  f"total completion {out[pol]['makespan']:.2f} h")
        self.assertLess(out["fair"]["per"]["Ana"]["max_slow"], out["fifo"]["per"]["Ana"]["max_slow"])
        self.assertGreater(out["fair"]["per"]["Ben"]["max_wait"], out["fifo"]["per"]["Ben"]["max_wait"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
