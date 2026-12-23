"""History store: SQLite table from Section 6.2. Only one insert and two reads (D6)."""
import os
import sqlite3

SCHEMA = """
CREATE TABLE checks (
  check_id          INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id            TEXT    NOT NULL CHECK (length(run_id) > 0),
  seq               INTEGER NOT NULL CHECK (seq BETWEEN 1 AND 6),
  project_dir       TEXT    NOT NULL,
  terraform_program TEXT    NOT NULL,
  started_at        TEXT    NOT NULL,
  duration_ms       INTEGER NOT NULL CHECK (duration_ms >= 0),
  exit_code         INTEGER,
  result            TEXT    NOT NULL
                    CHECK (result IN ('no_changes', 'changes_present', 'failed')),
  failure_reason    TEXT
                    CHECK (failure_reason IN
                      ('timeout', 'not_started', 'terraform_error', 'unexpected_exit')),
  detail            TEXT    CHECK (length(detail) <= 200),
  UNIQUE (run_id, seq),
  CHECK (
    (result = 'no_changes'      AND exit_code IS 0 AND failure_reason IS NULL)
    OR (result = 'changes_present' AND exit_code IS 2 AND failure_reason IS NULL)
    OR (result = 'failed' AND failure_reason IS NOT NULL AND (
         (failure_reason IN ('timeout', 'not_started') AND exit_code IS NULL)
         OR (failure_reason = 'terraform_error' AND exit_code IS 1)
         OR (failure_reason = 'unexpected_exit'
             AND exit_code IS NOT NULL AND exit_code NOT IN (0, 1, 2))))
  )
);
"""
VERSION = 1


class HistoryError(Exception):
    """Usage error: tool exit code 64."""


class HistoryStore(object):
    def __init__(self, path):
        d = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(d, exist_ok=True)
            new = not os.path.exists(path) or os.path.getsize(path) == 0
            self.con = sqlite3.connect(path, isolation_level=None, timeout=5)
            if new:
                self.con.execute("BEGIN")
                self.con.execute(SCHEMA.strip().rstrip(";"))
                self.con.execute("PRAGMA user_version = %d" % VERSION)
                self.con.execute("COMMIT")
            ver = self.con.execute("PRAGMA user_version").fetchone()[0]
            has = self.con.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='checks'"
            ).fetchone()[0]
        except (sqlite3.Error, OSError) as e:
            raise HistoryError("cannot open the history file: %s (%s)" % (path, e))
        if ver != VERSION or not has:
            self.con.close()
            raise HistoryError("history file is not a driftcheck file (table version %s): %s" % (ver, path))

    def save(self, run_id, seq, project_dir, program, c):
        self.con.execute("BEGIN")
        try:
            self.con.execute(
                "INSERT INTO checks (run_id, seq, project_dir, terraform_program, started_at,"
                " duration_ms, exit_code, result, failure_reason, detail)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (run_id, seq, project_dir, program, c["started_at"], c["duration_ms"],
                 c["exit_code"], c["result"], c["failure_reason"], c["detail"]))
            self.con.execute("COMMIT")
        except Exception:
            self.con.execute("ROLLBACK")
            raise

    def last_good(self, project_dir):
        r = self.con.execute(
            "SELECT started_at, result FROM checks WHERE project_dir=? AND result != 'failed'"
            " ORDER BY check_id DESC LIMIT 1", (project_dir,)).fetchone()
        return {"started_at": r[0], "result": r[1]} if r else None

    def close(self):
        self.con.close()
