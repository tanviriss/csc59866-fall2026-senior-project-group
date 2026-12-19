#!/usr/bin/env bash
# Finals demo driver: runs the prototype in finals/src one step at a time, with a pause
# before each command, so the screen recording shows input, action and outcome.
#
#   ./finals_demo_kit/demo.sh            all steps, pausing before each command
#   ./finals_demo_kit/demo.sh 3          only step 3
#   NOPAUSE=1 ./finals_demo_kit/demo.sh  no pauses (rehearsal and timing)
#   PYTHON=.venv/bin/python3 ./finals_demo_kit/demo.sh   pick the Python to use
#   REPO=~/code/senior-project ./finals_demo_kit/demo.sh run against another checkout,
#        so the run log shows the zihad-patwary commit as the code version
#
# Steps: 1 ordinary example, 2 caller rule, 3 fault cases, 4 crash and resume,
#        5 saved slow small host result (read only).
# Every run writes into a fresh folder under /tmp, so nothing in the repo changes.
# Works with the bash that ships with macOS (3.2).

set -u
KIT="$(cd "$(dirname "$0")" && pwd)"
REPO="${REPO:-$(cd "$KIT/.." && pwd)}"   # set REPO to record from your zihad-patwary checkout
SRC="$REPO/finals/src"
PY="${PYTHON:-python3}"
OUT="$(mktemp -d /tmp/finals_demo.XXXXXX)"
ONLY="${1:-all}"

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
note() { printf '\033[2m%s\033[0m\n' "$*"; }
pause() {
  if [ "${NOPAUSE:-0}" != "1" ]; then
    printf '\033[2m[press Enter to run]\033[0m '
    read -r _
  fi
}
show() { printf '\033[36m$ %s\033[0m\n' "$*"; }
want() { [ "$ONLY" = "all" ] || [ "$ONLY" = "$1" ]; }

cd "$SRC" || { echo "finals/src not found under $REPO"; exit 1; }
if ! "$PY" -c "import ddsketch, numpy" 2>/dev/null; then
  echo "ddsketch or numpy is missing for $PY."
  echo "Activate your venv, or run: $PY -m pip install -r $SRC/requirements.txt"
  exit 1
fi
clear 2>/dev/null || true
note "Prototype: $SRC"
note "Output folder for this take: $OUT"

if want 1; then
  bold "Step 1. The ordinary example: Host A 1,000,000 requests, Host B 1,000 requests, 8 KiB per host"
  note "Expected: DDSketch about 50 ms (exact 50), 2 of 2 hosts, no page. Averaging 475 ms and pages."
  show "python3 run_grid.py config/ordinary_example.json --out $OUT/ordinary"
  pause
  "$PY" run_grid.py config/ordinary_example.json --out "$OUT/ordinary"
  R1="$(ls "$OUT"/ordinary/*/results.csv)"
  bold "The p99 answer from each method, scored against the exact value"
  show "python3 show_rows.py results.csv"
  pause
  "$PY" "$KIT/show_rows.py" "$R1"
fi

if want 2; then
  bold "Step 2. The caller rule: what the on call engineer gets when a host report is missing"
  note "Expected: both hosts gives NO_PAGE. Host B withheld gives INSUFFICIENT_COVERAGE, never a page decision."
  show "python3 experiments/caller_rule_demo.py"
  pause
  "$PY" experiments/caller_rule_demo.py
fi

if want 3; then
  bold "Step 3. Adverse cases from the fault plan: lost reply and resend, conflicting report, dropped host, late host"
  note "Expected: resend ALREADY_ACCEPTED, conflict DUPLICATE_HOST, dropped host gives 15 of 16, late host LATE_AFTER_CLOSE."
  show "python3 run_grid.py config/fault_cases.json --out $OUT/faults"
  pause
  "$PY" run_grid.py config/fault_cases.json --out "$OUT/faults"
  R3="$(ls "$OUT"/faults/*/results.csv)"
  bold "Coverage of each answer"
  show "python3 show_rows.py results.csv"
  pause
  "$PY" "$KIT/show_rows.py" "$R3"
fi

if want 4; then
  bold "Step 4. Killed while saving, then resumed (scenario S3, test T15) on the small 8 setting grid"
  note "Expected: after the kill, 4 saved parts, one .tmp, no results.csv. The rerun discards the .tmp,"
  note "skips the 4 saved parts, finishes, and its results.csv is byte identical to a clean run."
  show "python3 run_grid.py config/ci_grid.json --out $OUT/clean --quiet      # clean run A"
  pause
  "$PY" run_grid.py config/ci_grid.json --out "$OUT/clean" --quiet
  show "python3 run_grid.py config/ci_grid.json --out $OUT/crash --fault kill_before_commit=4"
  pause
  "$PY" run_grid.py config/ci_grid.json --out "$OUT/crash" --fault kill_before_commit=4
  note "exit code $? (9 means the process died between writing and committing setting 4)"
  CR="$(ls -d "$OUT"/crash/*/ | sed 's#/$##')"
  show "ls parts/   and   ls results.csv"
  pause
  ls -1 "$CR/parts/"
  if [ -f "$CR/results.csv" ]; then echo "results.csv is present (not expected)"; else echo "results.csv: not there, so nothing partial can be read as a result"; fi
  bold "Same command again: resume"
  show "python3 run_grid.py config/ci_grid.json --out $OUT/crash"
  pause
  "$PY" run_grid.py config/ci_grid.json --out "$OUT/crash" | grep -E "discarded|skipped|committed|FINISHED|results:"
  bold "Compare with the clean run"
  show "cmp clean/results.csv crash/results.csv"
  pause
  CL="$(ls "$OUT"/clean/*/results.csv)"
  if cmp "$CL" "$CR/results.csv"; then
    echo "cmp: no difference. Both files have $(($(wc -l < "$CL") - 1)) data rows."
  else
    echo "cmp found a difference (not expected; see run_log.txt in $CR)"
  fi
fi

if want 5; then
  bold "Step 5. Saved result: one slow small host, 64 hosts, 25 threshold settings (DESIGN.md 10.11)"
  note "Read only. This is the evidence file from the Assignment 6 run, not a new run (it takes about 35 s)."
  show "grep -A3 'per method' evidence/a6_slow_small_threshold/summary.txt"
  pause
  grep -A3 "per method" "$REPO/evidence/a6_slow_small_threshold/summary.txt" | sed "s/; summary.*//"
fi

bold "Done. Output of this take: $OUT"
