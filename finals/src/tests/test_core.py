import itertools
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path.insert(0, SRC)
from driftcheck.engine import decide, run_drift_check  # noqa: E402
from driftcheck.history import CREATE_TABLE  # noqa: E402

FAKE = os.path.join(SRC, "fake_terraform", "fake_terraform.py")
os.chmod(FAKE, 0o755)


class RulesTest(unittest.TestCase):
    def test_examples_from_design(self):
        self.assertEqual(decide(["no_changes", "no_changes"])[0], "in sync")
        self.assertEqual(decide(["changes_present"])[0], "drifted")
        self.assertEqual(decide(["no_changes", "changes_present"])[0], "unknown")
        self.assertEqual(decide(["failed"] * 3)[0], "unknown")
        self.assertEqual(decide(["no_changes", "failed", "no_changes", "no_changes"])[0], "in sync")
        self.assertEqual(decide(["no_changes", "failed"] * 3)[0], "unknown")

    def test_c1_every_sequence_up_to_length_6(self):
        from driftcheck.engine import Rules
        checked = 0
        for length in range(1, 7):
            for seq in itertools.product(["no_changes", "changes_present", "failed"], repeat=length):
                rules = Rules()
                fed = []
                for result in seq:
                    fed.append(result)
                    answer = rules.feed(result)
                    if answer:
                        checked += 1
                        if answer[0] == "in sync":
                            self.assertEqual(fed[-2:], ["no_changes", "no_changes"])
                        break
        self.assertGreater(checked, 1000)


class ToolTest(unittest.TestCase):
    def run_tool(self, results, extra=()):
        work = tempfile.mkdtemp()
        project = os.path.join(work, "p")
        os.makedirs(project)
        rfile = os.path.join(work, "r.txt")
        with open(rfile, "w") as handle:
            handle.write("\n".join(results) + "\n")
        env = dict(os.environ, FAKE_TF_RESULTS=rfile, PYTHONPATH=SRC)
        done = subprocess.run([sys.executable, "-m", "driftcheck", project, "--history",
                               os.path.join(work, "h.db"), "--terraform", FAKE] + list(extra),
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        return done, os.path.join(work, "h.db")

    def test_in_sync(self):
        done, _ = self.run_tool(["0", "0"])
        self.assertEqual(done.returncode, 0)
        self.assertIn("Status: in sync", done.stdout)
        self.assertIn("does not prove the readings were fresh", done.stdout)

    def test_drift(self):
        done, _ = self.run_tool(["2"])
        self.assertEqual(done.returncode, 10)
        self.assertIn("Status: drifted", done.stdout)

    def test_three_failures_unknown_and_saved(self):
        done, db = self.run_tool(["1", "1", "1"])
        self.assertEqual(done.returncode, 20)
        self.assertIn("Last good check: none", done.stdout)
        rows = sqlite3.connect(db).execute("SELECT count(*) FROM checks").fetchone()[0]
        self.assertEqual(rows, 3)

    def test_hang_then_ok(self):
        done, _ = self.run_tool(["hang", "0", "0"], ["--time-limit", "1"])
        self.assertEqual(done.returncode, 0)
        self.assertIn("Checks run: 3", done.stdout)

    def test_usage_error(self):
        done = subprocess.run([sys.executable, "-m", "driftcheck", "/no/such/folder"],
                              env=dict(os.environ, PYTHONPATH=SRC), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 64)

    def test_table_refuses_contradicting_row(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(CREATE_TABLE)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO checks (run_id, seq, project_dir, terraform_program, "
                         "started_at, duration_ms, exit_code, result) VALUES "
                         "('a',1,'p','t','2026-01-01T00:00:00Z',1,0,'failed')")


if __name__ == "__main__":
    unittest.main()
