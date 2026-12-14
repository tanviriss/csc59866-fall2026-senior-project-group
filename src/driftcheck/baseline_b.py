"""Approach B baseline: one-shot wrapper. One check, one status word. Uses the same runner."""
from . import runner


def run_baseline(project_dir, program="terraform", time_limit=120.0):
    chk = runner.run_one_check(project_dir, program, time_limit)
    if chk["result"] == "no_changes":
        return "in sync"
    if chk["result"] == "changes_present":
        return "drifted"
    return "unknown"
