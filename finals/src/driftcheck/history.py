"""History store (DESIGN.md Section 6). One SQLite table, one transaction per check."""
import os
import sqlite3

TABLE_VERSION = 1

CREATE_TABLE = """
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
)
"""


class HistoryError(Exception):
    """The history file cannot be used. The tool reports a usage error (exit 64)."""


class HistoryStore(object):
    def __init__(self, path):
        self.path = path
        folder = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(folder, exist_ok=True)
            self.conn = sqlite3.connect(path, timeout=5)
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            tables = self.conn.execute(
                "SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
            if version == 0 and tables == 0:  # a new file
                self.conn.execute(CREATE_TABLE)
                self.conn.execute("PRAGMA user_version = %d" % TABLE_VERSION)
                self.conn.commit()
            elif version != TABLE_VERSION:
                raise HistoryError("history file is not a driftcheck file "
                                   "(table version %d): %s" % (version, path))
        except sqlite3.Error as problem:
            raise HistoryError("cannot open the history file: %s (%s)" % (path, problem))
        except OSError as problem:
            raise HistoryError("cannot open the history file: %s (%s)" % (path, problem))

    def newest_good_check(self, project_dir):
        """(started_at, result) of the newest good check for this project, or None."""
        row = self.conn.execute(
            "SELECT started_at, result FROM checks WHERE project_dir = ? "
            "AND result IN ('no_changes', 'changes_present') "
            "ORDER BY check_id DESC LIMIT 1", (project_dir,)).fetchone()
        return row

    def save_check(self, run_id, seq, project_dir, program, check):
        """One transaction. Returns True on success, False on any failure."""
        try:
            with self.conn:
                self.conn.execute(
                    "INSERT INTO checks (run_id, seq, project_dir, terraform_program, "
                    "started_at, duration_ms, exit_code, result, failure_reason, detail) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (run_id, seq, project_dir, program, check.started_at,
                     check.duration_ms, check.exit_code, check.result,
                     check.failure_reason, check.detail))
            return True
        except sqlite3.Error:
            return False

    def close(self):
        self.conn.close()
