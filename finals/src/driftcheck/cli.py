"""Command line (DESIGN.md Section 5.2).

    python3 -m driftcheck PROJECT_DIR [--history FILE] [--terraform PROGRAM]

Tool exit codes: 0 in sync, 10 drifted, 20 unknown, 64 usage error.
--time-limit is an extra option used only by the demo so a hanging check can be
shown in seconds. The design keeps the limit fixed at 120 seconds (Section 5.3).
"""
import argparse
import os
import sys

from .engine import run_drift_check, DEFAULT_PROGRAM, TIME_LIMIT, USAGE_ERROR_CODE
from .history import HistoryError


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Error: %s\n" % message)
        sys.exit(USAGE_ERROR_CODE)


def main(argv=None):
    parser = _Parser(prog="driftcheck", description="Read-only Terraform drift status.")
    parser.add_argument("project_dir")
    parser.add_argument("--history", default=None)
    parser.add_argument("--terraform", default=DEFAULT_PROGRAM)
    parser.add_argument("--time-limit", type=float, default=TIME_LIMIT,
                        help="seconds per check (demo only, default %d)" % TIME_LIMIT)
    args = parser.parse_args(argv)
    history = args.history or os.path.join(args.project_dir, ".driftcheck", "history.db")
    try:
        report = run_drift_check(args.project_dir, history, args.terraform,
                                 time_limit=args.time_limit)
    except (NotADirectoryError, HistoryError) as problem:
        sys.stderr.write("Error: %s\n" % problem)
        return USAGE_ERROR_CODE
    print(report.text())
    return report.exit_code
