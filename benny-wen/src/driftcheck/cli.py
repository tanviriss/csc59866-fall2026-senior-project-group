import argparse
import os
import sys

from . import engine, history


def main(argv=None):
    ap = argparse.ArgumentParser(prog="driftcheck")
    ap.add_argument("project_dir")
    ap.add_argument("--history", default=None)
    ap.add_argument("--terraform", default=engine.DEFAULT_PROGRAM)
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        return 64
    hist = a.history or os.path.join(a.project_dir, ".driftcheck", "history.db")
    try:
        rep = engine.run_drift_check(a.project_dir, hist, a.terraform)
    except history.HistoryError as e:
        print("Error: %s" % e)
        return 64
    print(engine.format_report(rep))
    return rep.exit_code


if __name__ == "__main__":
    sys.exit(main())
