"""Check runner (DESIGN.md Section 5.1 and 7.1, RUN_ONE_CHECK).

Runs ONE refresh-only plan as a child process. It never builds any other
Terraform command (rule C2), never uses a shell, and stops the child on timeout.
"""
import subprocess
import time
from datetime import datetime, timezone

PLAN_OPTIONS = ["plan", "-refresh-only", "-detailed-exitcode", "-input=false"]
BOX_CHARS = "\u2502\u2577\u2575\u2574\u2576\u2500\u250c\u2510\u2514\u2518 "


class CheckResult(object):
    def __init__(self, started_at, duration_ms, exit_code, result,
                 failure_reason=None, detail=None):
        self.started_at = started_at
        self.duration_ms = duration_ms
        self.exit_code = exit_code
        self.result = result  # no_changes | changes_present | failed
        self.failure_reason = failure_reason
        self.detail = detail


def utc_text(moment=None):
    moment = moment or datetime.now(timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def first_error_line(text):
    """First line that has a letter or digit, box characters stripped, max 200."""
    for line in (text or "").splitlines():
        cleaned = line.strip(BOX_CHARS).strip()
        if any(ch.isalnum() for ch in cleaned):
            return cleaned[:200]
    return None


def run_one_check(project_dir, terraform_program, time_limit):
    started_at = utc_text()
    timer = time.monotonic()

    def elapsed_ms():
        return int((time.monotonic() - timer) * 1000)

    command = [terraform_program] + PLAN_OPTIONS
    try:
        done = subprocess.run(command, cwd=project_dir, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=time_limit)
    except subprocess.TimeoutExpired:  # run() has killed and waited for the child
        return CheckResult(started_at, elapsed_ms(), None, "failed", "timeout",
                           "the check passed the time limit")
    except OSError as problem:
        return CheckResult(started_at, elapsed_ms(), None, "failed", "not_started",
                           str(problem)[:200])

    code = done.returncode
    if code == 0:
        return CheckResult(started_at, elapsed_ms(), 0, "no_changes")
    if code == 2:
        return CheckResult(started_at, elapsed_ms(), 2, "changes_present")
    if code == 1:
        detail = first_error_line(done.stderr) or first_error_line(done.stdout)
        return CheckResult(started_at, elapsed_ms(), 1, "failed", "terraform_error", detail)
    return CheckResult(started_at, elapsed_ms(), code, "failed", "unexpected_exit",
                       "exit code %d" % code)
