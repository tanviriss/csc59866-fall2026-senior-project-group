import os, sys, tempfile, shutil, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
FAKE = os.path.join(ROOT, "tests", "fake_terraform.py")
try:
    os.chmod(FAKE, 0o755)   # an upload or zip can drop the executable bit
except OSError:
    pass


class Env(object):
    """A fresh temp folder with a project dir, history file, results file and log."""
    def __init__(self, results, error=None):
        self.d = tempfile.mkdtemp(prefix="dc_")
        self.project = os.path.join(self.d, "project")
        os.mkdir(self.project)
        self.hist = os.path.join(self.d, "history.db")
        self.results = os.path.join(self.d, "results.txt")
        self.log = os.path.join(self.d, "log.txt")
        self.set_results(results)
        os.environ["FAKE_TF_LOG"] = self.log
        os.environ["FAKE_TF_RESULTS"] = self.results
        if error:
            os.environ["FAKE_TF_ERROR"] = error
        else:
            os.environ.pop("FAKE_TF_ERROR", None)

    def set_results(self, results):
        with open(self.results, "w") as f:
            f.write("\n".join(str(r) for r in results) + "\n")
        pos = self.results + ".pos"
        if os.path.exists(pos):
            os.remove(pos)
        os.environ["FAKE_TF_RESULTS"] = self.results

    def log_lines(self):
        return open(self.log).read().splitlines() if os.path.exists(self.log) else []

    def rows(self):
        import sqlite3
        c = sqlite3.connect(self.hist)
        r = c.execute("SELECT check_id, run_id, seq, started_at, exit_code, result,"
                      " failure_reason, detail, terraform_program FROM checks ORDER BY check_id").fetchall()
        c.close()
        return r

    def cleanup(self):
        shutil.rmtree(self.d, ignore_errors=True)
