"""Check runner: one Terraform refresh-only plan, one check record (Section 7.1)."""
import subprocess
import time
from datetime import datetime, timezone

REASON_TEXT = {
    "timeout": "the check timed out",
    "not_started": "Terraform could not be started (check the program name or path)",
    "terraform_error": "Terraform reported an error",
    "unexpected_exit": "Terraform returned an unexpected exit code",
}
# Only this command is ever built (C2).
ARGS = ["plan", "-refresh-only", "-detailed-exitcode", "-input=false"]


def _first_line(data):
    """First line that has a letter or digit, without leading box characters, up to 200 chars.
    Terraform error blocks may start with a line of box drawing characters (unverified)."""
    if not data:
        return None
    text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
    for line in text.splitlines():
        line = line.strip().lstrip("\u2502|").strip()
        if any(ch.isalnum() for ch in line):
            return line[:200]
    return None


def run_one_check(project_dir, program, limit):
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t0 = time.monotonic()

    def rec(result, exit_code=None, reason=None, detail=None):
        return {"started_at": started, "duration_ms": int((time.monotonic() - t0) * 1000),
                "exit_code": exit_code, "result": result,
                "failure_reason": reason, "detail": detail}

    try:
        p = subprocess.run([program] + ARGS, cwd=project_dir, shell=False,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=limit)
    except subprocess.TimeoutExpired:
        return rec("failed", None, "timeout")
    except (OSError, ValueError):
        return rec("failed", None, "not_started")
    code = p.returncode
    if code == 0:
        return rec("no_changes", 0)
    if code == 2:
        return rec("changes_present", 2)
    if code == 1:
        return rec("failed", 1, "terraform_error", _first_line(p.stderr) or _first_line(p.stdout))
    return rec("failed", code, "unexpected_exit")
