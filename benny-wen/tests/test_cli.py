"""T1, T3, T3b, T4, T5, T7, T8 on the whole tool with the fake Terraform."""
import io, os, signal, subprocess, sys, time, sqlite3, unittest, contextlib
from helpers import *  # noqa
from driftcheck import engine, cli, history

STAMP = "plan -refresh-only -detailed-exitcode -input=false"


def run_cli(env, extra=None):
    args = [env.project, "--history", env.hist, "--terraform", FAKE] + (extra or [])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(args)
    return code, buf.getvalue()


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class T1(unittest.TestCase):
    def test_normal(self):
        e = Env([0, 0])
        code, out = run_cli(e)
        self.assertEqual(code, 0)
        self.assertIn("Status: in sync", out)
        self.assertIn("Checks run: 2", out)
        self.assertIn("does not prove the readings were fresh", out)
        self.assertIn("Last good check:", out); self.assertIn("just now", out)
        self.assertIn("Terraform program: %s (not the default)" % FAKE, out)
        self.assertEqual(e.log_lines(), [STAMP, STAMP])           # C2
        rows = e.rows()
        self.assertEqual([(r[2], r[4], r[5]) for r in rows], [(1, 0, "no_changes"), (2, 0, "no_changes")])
        self.assertEqual(len(set(r[1] for r in rows)), 1)
        e.set_results([0, 0])
        code, out = run_cli(e)
        self.assertEqual(code, 0)
        rows = e.rows()
        self.assertEqual(len(rows), 4); self.assertEqual(len(set(r[1] for r in rows)), 2)
        print("T1 output:\n" + out)
        e.cleanup()

    def test_drift_and_disagree(self):
        e = Env([2]); code, out = run_cli(e)
        self.assertEqual(code, 10); self.assertIn("Status: drifted", out); e.cleanup()
        e = Env([0, 2]); code, out = run_cli(e)
        self.assertEqual(code, 20); self.assertIn("Status: unknown", out)
        self.assertIn("disagreed", out); e.cleanup()


class T3(unittest.TestCase):
    def test_hang_then_ok(self):
        e = Env(["hang", 0, 0])
        t = time.monotonic()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rep = engine.run_drift_check(e.project, e.hist, FAKE, time_limit=2)
        el = time.monotonic() - t
        out = engine.format_report(rep)
        print("T3 output:\n%s\nT3 elapsed seconds: %.2f" % (out, el))
        self.assertEqual((rep.status, rep.checks_run, rep.exit_code), ("in sync", 3, 0))
        self.assertIn("1 check(s) failed earlier", rep.reason)
        rows = e.rows()
        self.assertEqual([(r[4], r[5], r[6]) for r in rows],
                         [(None, "failed", "timeout"), (0, "no_changes", None), (0, "no_changes", None)])
        self.assertGreater(el, 2); self.assertLess(el, 10)
        pids = [int(x) for x in open(e.log + ".pids").read().split()]
        time.sleep(0.2)
        print("T3 fake sleeping pid(s) %s still running: %s" % (pids, [pid_alive(p) for p in pids]))
        self.assertFalse(any(pid_alive(p) for p in pids))
        e.cleanup()

    def test_hang_x3(self):
        e = Env(["hang"] * 3)
        t = time.monotonic()
        rep = engine.run_drift_check(e.project, e.hist, FAKE, time_limit=2)
        el = time.monotonic() - t
        print("T3b output:\n%s\nT3b elapsed seconds: %.2f" % (engine.format_report(rep), el))
        self.assertEqual((rep.status, rep.checks_run, rep.exit_code), ("unknown", 3, 20))
        self.assertIn("timed out", rep.reason)
        self.assertEqual([r[6] for r in e.rows()], ["timeout"] * 3)
        self.assertGreater(el, 5.5); self.assertLess(el, 9)
        e.cleanup()


class T4(unittest.TestCase):
    def test_kill_and_rerun(self):
        e = Env([0, "hang"])
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
        p = subprocess.Popen([sys.executable, "-m", "driftcheck", e.project, "--history", e.hist,
                              "--terraform", FAKE], stdout=subprocess.PIPE, env=env)
        for _ in range(100):
            if len(e.log_lines()) >= 2:
                break
            time.sleep(0.1)
        self.assertEqual(len(e.log_lines()), 2)
        p.send_signal(signal.SIGKILL); out = p.communicate()[0]
        self.assertEqual(out, b"")
        rows = e.rows()
        self.assertEqual([r[5] for r in rows], ["no_changes"])
        pids = [int(x) for x in open(e.log + ".pids").read().split()]
        time.sleep(0.2)
        print("T4 after kill: rows=%d, printed=%r, fake child still running: %s"
              % (len(rows), out, [pid_alive(x) for x in pids]))   # recorded, not pass/fail
        e.set_results([0, 0])
        code, out2 = run_cli(e)
        self.assertEqual(code, 0); self.assertIn("Checks run: 2", out2)
        rows = e.rows()
        self.assertEqual(len(rows), 3); self.assertEqual(len(set(r[1] for r in rows)), 2)
        for x in pids:
            try: os.kill(x, signal.SIGKILL)
            except OSError: pass
        e.cleanup()


class T5(unittest.TestCase):
    def test_stale_note(self):
        e = Env([0, 0]); code, out = run_cli(e)
        self.assertIn("Status: in sync", out); self.assertIn("does not prove the readings were fresh", out)
        self.assertIn("Last good check: 20", out); e.cleanup()


class T7(unittest.TestCase):
    BASE = ("INSERT INTO checks (run_id,seq,project_dir,terraform_program,started_at,duration_ms,"
            "exit_code,result,failure_reason,detail) VALUES (?,?,?,?,?,?,?,?,?,?)")

    def test_part1_rules(self):
        e = Env([0])
        hist = history.HistoryStore(e.hist)
        con = hist.con
        good = [("r", 1, "/p", "t", "2026-01-01T00:00:00Z", 5, 0, "no_changes", None, None),
                ("r", 2, "/p", "t", "2026-01-01T00:00:00Z", 5, 2, "changes_present", None, None),
                ("r", 3, "/p", "t", "2026-01-01T00:00:00Z", 5, None, "failed", "timeout", None),
                ("r", 4, "/p", "t", "2026-01-01T00:00:00Z", 5, None, "failed", "not_started", None),
                ("r", 5, "/p", "t", "2026-01-01T00:00:00Z", 5, 1, "failed", "terraform_error", "x"),
                ("r", 6, "/p", "t", "2026-01-01T00:00:00Z", 5, 9, "failed", "unexpected_exit", None)]
        bad = [("b", 1, "/p", "t", "t", 5, 0, "failed", "timeout", None),          # code 0 but failed
               ("b", 1, "/p", "t", "t", 5, 0, "failed", None, None),               # failed, no reason
               ("b", 1, "/p", "t", "t", 5, None, "no_changes", None, None),        # empty exit code
               ("b", 1, "/p", "t", "t", 5, 0, "no_changes", "timeout", None),      # good with reason
               ("b", 1, "/p", "t", "t", 5, 2, "no_changes", None, None),           # code 2 not 0
               ("b", 1, "/p", "t", "t", 5, 1, "failed", "unexpected_exit", None),  # 1 is terraform_error
               ("b", 7, "/p", "t", "t", 5, 0, "no_changes", None, None),           # seq above 6
               ("b", 1, "/p", "t", "t", 5, 0, "no_changes", None, "x" * 201),      # detail too long
               ("r", 1, "/p", "t", "t", 5, 0, "no_changes", None, None)]           # duplicate (run_id, seq)
        ok = 0
        for r in good:
            con.execute(self.BASE, r); ok += 1
        refused = 0
        for r in bad:
            try:
                con.execute(self.BASE, r)
            except sqlite3.IntegrityError:
                refused += 1
        print("T7 part 1: valid rows accepted %d of %d; contradicting rows refused %d of %d"
              % (ok, len(good), refused, len(bad)))
        self.assertEqual((ok, refused), (6, 9))
        e.cleanup()

    def test_part2_future_time(self):
        e = Env([1, 1, 1])
        h = history.HistoryStore(e.hist)
        h.con.execute(self.BASE, ("old", 1, os.path.abspath(e.project), "t", "2099-01-01T00:00:00Z", 5,
                                  0, "no_changes", None, None)); h.close()
        code, out = run_cli(e)
        print("T7 part 2 output:\n" + out)
        self.assertIn("too old to trust", out); self.assertEqual(code, 20); e.cleanup()

    def test_part3_failed_save(self):
        e = Env([0, 0])
        def hook(seq):
            if seq == 2: raise sqlite3.OperationalError("database is locked")
        rep = engine.run_drift_check(e.project, e.hist, FAKE, save_hook=hook)
        print("T7 part 3 output:\n" + engine.format_report(rep))
        self.assertEqual((rep.status, rep.checks_run, rep.exit_code), ("unknown", 2, 20))
        self.assertIn("could not save the history", rep.reason)
        self.assertEqual(len(e.rows()), 1); e.cleanup()


class T8(unittest.TestCase):
    def test_first_run_errors(self):
        e = Env([1, 1, 1], error="Error: Error acquiring the state lock")
        code, out = run_cli(e)
        print("T8a output:\n" + out)
        self.assertEqual(code, 20); self.assertIn("Last good check: none", out)
        rows = e.rows()
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r[6] == "terraform_error" and "state lock" in r[7] for r in rows)); e.cleanup()

    def test_error_line_skips_box_characters(self):
        e = Env([1, 1, 1], error="\u2577\n\u2502 Error: Error acquiring the state lock\n\u2502 more text")
        run_cli(e)
        self.assertEqual(e.rows()[0][7], "Error: Error acquiring the state lock"); e.cleanup()

    def test_usage_errors(self):
        e = Env([0, 0])
        code, out = cli.main([os.path.join(e.d, "nope"), "--history", e.hist]), None
        self.assertEqual(code, 64)
        self.assertFalse(os.path.exists(e.hist))
        bad = os.path.join(e.d, "other.db")
        c = sqlite3.connect(bad); c.execute("CREATE TABLE x (a)"); c.commit(); c.close()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main([e.project, "--history", bad, "--terraform", FAKE])
        print("T8b/c output: %r" % buf.getvalue())
        self.assertEqual(code, 64); self.assertNotIn("Status:", buf.getvalue())
        self.assertEqual(e.log_lines(), [])           # no check was run
        garbage = os.path.join(e.d, "garbage.db"); open(garbage, "w").write("not a database " * 20)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main([e.project, "--history", garbage, "--terraform", FAKE]), 64)
        e.cleanup()

    def test_terraform_cannot_start(self):
        e = Env([0])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main([e.project, "--history", e.hist, "--terraform", "/no/such/terraform"])
        print("T8d output:\n" + buf.getvalue())
        self.assertEqual(code, 20)
        self.assertIn("could not be started", buf.getvalue())
        rows = e.rows()
        self.assertEqual([(r[4], r[6]) for r in rows], [(None, "not_started")] * 3); e.cleanup()


if __name__ == "__main__":
    unittest.main()
