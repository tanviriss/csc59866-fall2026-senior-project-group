"""Status rules (Section 7.1) and run_drift_check (Section 5.2).

Python 3.9 compatible. The rules are in decide_step so tests can run them
on lists of results without the check runner (T2 part A).
"""
import uuid
from datetime import datetime, timezone

from . import history, runner

MAX_FAILED_IN_ROW = 3
MAX_CHECKS = 6
TIME_LIMIT = 120.0
OLD_AFTER = 24 * 3600
DEFAULT_PROGRAM = "terraform"

IN_SYNC, DRIFTED, UNKNOWN, USAGE = "in sync", "drifted", "unknown", "usage"
EXIT_CODES = {IN_SYNC: 0, DRIFTED: 10, UNKNOWN: 20, USAGE: 64}


class Decision(object):
    def __init__(self, status, reason, checks_run):
        self.status, self.reason, self.checks_run = status, reason, checks_run


class Rules(object):
    """The one place the status rules live (Section 7.1, 7.5). feed() returns None
    to keep going, or (status, reason_key) when the run is decided."""
    def __init__(self, max_failed=MAX_FAILED_IN_ROW, max_checks=MAX_CHECKS):
        self.max_failed, self.max_checks = max_failed, max_checks
        self.used = self.failed_in_row = 0
        self.last_was_zero = False

    def feed(self, result):
        self.used += 1
        if result == "failed":
            self.failed_in_row += 1
            self.last_was_zero = False
            if self.failed_in_row == self.max_failed:
                return UNKNOWN, "failures"
        else:
            self.failed_in_row = 0
            if result == "changes_present":
                return (UNKNOWN, "disagree") if self.last_was_zero else (DRIFTED, "drift")
            if self.last_was_zero:
                return IN_SYNC, "agree"
            self.last_was_zero = True
        if self.used == self.max_checks:
            return UNKNOWN, "limit"
        return None


def decide(results, max_failed=MAX_FAILED_IN_ROW, max_checks=MAX_CHECKS):
    """Run Rules over a list of results (T2 part A). Returns (status, key, used)."""
    rules = Rules(max_failed, max_checks)
    for r in results:
        d = rules.feed(r)
        if d:
            return d[0], d[1], rules.used
    raise ValueError("ran out of results before a decision")


class Report(object):
    def __init__(self, status, reason, checks_run, last_good, program, saved_ok=True):
        self.status, self.reason, self.checks_run = status, reason, checks_run
        self.last_good, self.program = last_good, program

    @property
    def exit_code(self):
        return EXIT_CODES[self.status]


def _parse(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _age_text(started_at, now):
    secs = (now - _parse(started_at)).total_seconds()
    if secs < 0:
        return "time is in the future, too old to trust"
    if secs < 60:
        text = "just now"
    elif secs < 3600:
        text = "%d minutes ago" % (secs // 60)
    else:
        text = "%d hours ago" % (secs // 3600)
    if secs > OLD_AFTER:
        text += ", too old to trust"
    return text


def format_report(rep, now=None):
    now = now or datetime.now(timezone.utc)
    lines = ["Status: %s" % rep.status, "Reason: %s" % rep.reason,
             "Checks run: %d" % rep.checks_run]
    g = rep.last_good
    if g is None:
        lines.append("Last good check: none")
    else:
        meaning = "no changes" if g["result"] == "no_changes" else "changes present"
        when = g["started_at"].replace("T", " ").replace("Z", " UTC")
        lines.append("Last good check: %s (%s), %s against the saved state"
                     % (when, _age_text(g["started_at"], now), meaning))
    if rep.program != DEFAULT_PROGRAM:
        lines.append("Terraform program: %s (not the default)" % rep.program)
    return "\n".join(lines)


def run_drift_check(project_dir, history_file, terraform_program=DEFAULT_PROGRAM,
                    time_limit=TIME_LIMIT, max_checks=MAX_CHECKS,
                    max_failed=MAX_FAILED_IN_ROW, save_hook=None):
    """Returns a Report. Raises history.HistoryError for usage errors (exit 64).
    save_hook(seq) may raise to simulate a failed save (fault injection, T7)."""
    import os
    if not os.path.isdir(project_dir):
        raise history.HistoryError("project folder not found: %s" % project_dir)
    store = history.HistoryStore(history_file)
    try:
        project_dir = os.path.abspath(project_dir)
        run_id = uuid.uuid4().hex[:8]
        prior_good = store.last_good(project_dir)
        rules = Rules(max_failed, max_checks)
        checks_run = failed_total = 0
        last_good_this_run = None
        last_reason = None
        while True:
            chk = runner.run_one_check(project_dir, terraform_program, time_limit)
            checks_run += 1
            try:
                if save_hook:
                    save_hook(checks_run)
                store.save(run_id, checks_run, project_dir, terraform_program, chk)
            except Exception:
                return Report(UNKNOWN, "could not save the history", checks_run,
                              last_good_this_run or prior_good, terraform_program)
            if chk["result"] == "failed":
                failed_total += 1
                last_reason = chk["failure_reason"]
            else:
                last_good_this_run = {"started_at": chk["started_at"], "result": chk["result"]}
            d = rules.feed(chk["result"])
            if d is None:
                continue
            status, key = d
            reason = {
                "drift": "Terraform reported changes.",
                "disagree": "Two checks disagreed. Run again. Do not trust either result alone.",
                "agree": "Two checks in a row agreed. This does not prove the readings were fresh.",
                "failures": "Terraform failed %d times in a row. Last failure: %s."
                            % (max_failed, runner.REASON_TEXT.get(last_reason, "unknown")),
                "limit": "Limit of %d checks reached without two 0 results in a row." % max_checks,
            }[key]
            if status == IN_SYNC and failed_total:
                reason += " %d check(s) failed earlier in this run." % failed_total
            return Report(status, reason, checks_run, last_good_this_run or prior_good,
                          terraform_program)
    finally:
        store.close()
