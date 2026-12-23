"""Status engine (DESIGN.md Section 5.1 and 7.1, RUN_DRIFT_CHECK).

The status rules live in ONE class, Rules, so the exhaustive test checks the
same code that the tool runs.
"""
import os
import uuid
from datetime import datetime, timezone

from .history import HistoryStore, HistoryError
from .runner import run_one_check

MAX_FAILED_IN_ROW = 3      # proposed (Section 2.6)
MAX_CHECKS = 6             # proposed
TIME_LIMIT = 120           # seconds per check, proposed
OLD_AFTER_HOURS = 24       # proposed
DEFAULT_PROGRAM = "terraform"

IN_SYNC, DRIFTED, UNKNOWN = "in sync", "drifted", "unknown"
EXIT_CODES = {IN_SYNC: 0, DRIFTED: 10, UNKNOWN: 20}
USAGE_ERROR_CODE = 64

FAILURE_TEXT = {
    "timeout": "the check timed out",
    "not_started": "Terraform could not be started (check the program name or path)",
    "terraform_error": "Terraform reported an error",
    "unexpected_exit": "Terraform ended with an unexpected exit code",
}


class Rules(object):
    """Feed it one check result at a time. It answers None (keep going) or
    (status, reason_key)."""

    def __init__(self, max_failed=MAX_FAILED_IN_ROW, max_checks=MAX_CHECKS):
        self.max_failed = max_failed
        self.max_checks = max_checks
        self.checks_run = 0
        self.failed_in_row = 0
        self.last_was_zero = False

    def feed(self, result):  # result: no_changes | changes_present | failed
        self.checks_run += 1
        if result == "failed":
            self.failed_in_row += 1
            self.last_was_zero = False          # a failure cancels an earlier 0
            if self.failed_in_row == self.max_failed:
                return UNKNOWN, "failed_in_row"
        else:
            self.failed_in_row = 0
            if result == "changes_present":     # exit code 2
                if self.last_was_zero:
                    return UNKNOWN, "disagreed"
                return DRIFTED, "drift"
            if self.last_was_zero:              # exit code 0 after a 0
                return IN_SYNC, "agreed"
            self.last_was_zero = True
        if self.checks_run == self.max_checks:
            return UNKNOWN, "limit"
        return None


def decide(results, max_failed=MAX_FAILED_IN_ROW, max_checks=MAX_CHECKS):
    """Pure helper for tests: the answer for a list of results, or None."""
    rules = Rules(max_failed, max_checks)
    for result in results:
        answer = rules.feed(result)
        if answer:
            return answer
    return None


class Report(object):
    def __init__(self, status, reason, checks_run, last_good_line, program_line):
        self.status = status
        self.reason = reason
        self.checks_run = checks_run
        self.last_good_line = last_good_line
        self.program_line = program_line
        self.exit_code = EXIT_CODES[status]

    def text(self):
        lines = ["Status: %s" % self.status, "Reason: %s" % self.reason,
                 "Checks run: %d" % self.checks_run,
                 "Last good check: %s" % self.last_good_line]
        if self.program_line:
            lines.append(self.program_line)
        return "\n".join(lines)


def _parse(started_at):
    return datetime.strptime(started_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _age_text(seconds):
    if seconds < 300:
        return "just now"
    if seconds < 3600:
        return "%d minutes ago" % (seconds // 60)
    if seconds < 48 * 3600:
        return "%d hours ago" % (seconds // 3600)
    return "%d days ago" % (seconds // 86400)


def _last_good_line(good):
    """good is (started_at, result) or None."""
    if good is None:
        return "none"
    started_at, result = good
    moment = _parse(started_at)
    seconds = (datetime.now(timezone.utc) - moment).total_seconds()
    age = _age_text(seconds) if seconds >= 0 else "time is in the future"
    if seconds < 0 or seconds > OLD_AFTER_HOURS * 3600:
        age += ", too old to trust"
    meaning = "no changes" if result == "no_changes" else "changes present"
    return "%s (%s), %s against the saved state" % (
        moment.strftime("%Y-%m-%d %H:%M:%S UTC"), age, meaning)


def _reason(key, failed_total, last_failure):
    last = FAILURE_TEXT.get(last_failure, "an unknown problem")
    if key == "agreed":
        text = "Two checks in a row agreed. This does not prove the readings were fresh."
        if failed_total:
            text += " %d check(s) failed earlier in this run." % failed_total
        return text
    if key == "drift":
        return "Terraform reported changes."
    if key == "disagreed":
        return "The two checks disagreed. Run again and do not trust either result alone."
    if key == "failed_in_row":
        return "Terraform failed 3 times in a row. Last failure: %s." % last
    if key == "limit":
        text = "The limit of 6 checks was reached without two 0 results in a row."
        if failed_total:
            text += " %d check(s) failed. Last failure: %s." % (failed_total, last)
        return text
    return key


def run_drift_check(project_dir, history_file, terraform_program=DEFAULT_PROGRAM,
                    time_limit=TIME_LIMIT, max_checks=MAX_CHECKS,
                    max_failed=MAX_FAILED_IN_ROW, save_hook=None):
    """Returns a Report. Raises HistoryError or NotADirectoryError for usage errors."""
    if not os.path.isdir(project_dir):
        raise NotADirectoryError("project folder not found: %s" % project_dir)
    store = HistoryStore(history_file)
    try:
        run_id = uuid.uuid4().hex[:8]
        prior_good = store.newest_good_check(project_dir)
        last_good_this_run = None
        failed_total = 0
        last_failure = None
        rules = Rules(max_failed, max_checks)
        program_line = None
        if terraform_program != DEFAULT_PROGRAM:
            program_line = "Terraform program: %s (not the default)" % terraform_program

        def report(status, key):
            good = last_good_this_run or prior_good
            return Report(status, _reason(key, failed_total, last_failure),
                          rules.checks_run, _last_good_line(good), program_line)

        while True:
            check = run_one_check(project_dir, terraform_program, time_limit)
            seq = rules.checks_run + 1
            saved = (save_hook(seq) if save_hook else True) and store.save_check(
                run_id, seq, project_dir, terraform_program, check)
            if not saved:
                rules.checks_run = seq
                return report(UNKNOWN, "could not save the history")
            if check.result == "failed":
                failed_total += 1
                last_failure = check.failure_reason
            else:
                last_good_this_run = (check.started_at, check.result)
            answer = rules.feed(check.result)
            if answer:
                return report(*answer)
    finally:
        store.close()
