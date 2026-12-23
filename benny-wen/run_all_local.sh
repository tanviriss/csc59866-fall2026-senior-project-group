#!/usr/bin/env bash
# Runs every local check for Assignment 5 and saves the raw output in evidence/.
# Usage: bash run_all_local.sh         (uses ~/Downloads/terraform_1.17.2_darwin_arm64/terraform)
#        bash run_all_local.sh /other/path/to/terraform
# No git, no network, and nothing is installed. It keeps going if a step fails.
cd "$(dirname "$0")" || exit 1
TF="${1:-$HOME/Downloads/terraform_1.17.2_darwin_arm64/terraform}"
[ -d "$TF" ] && TF="$TF/terraform"
mkdir -p evidence

echo "== 0. environment"
{ echo "date: $(date -u +%FT%TZ)"; echo "macOS: $(sw_vers -productVersion 2>/dev/null)"
  echo "chip: $(sysctl -n machdep.cpu.brand_string 2>/dev/null) ($(uname -m))"
  echo "python: $(python3 --version 2>&1)"; echo "sqlite: $(python3 -c 'import sqlite3;print(sqlite3.sqlite_version)')"
  echo "power: $(pmset -g batt 2>/dev/null | head -1)"
  echo "terraform: $("$TF" version 2>&1 | head -1)"; } | tee evidence/environment-mac.txt

echo; echo "== 1. fast tests (about 10 seconds)"
bash ./run_tests.sh > /dev/null 2>&1; tail -3 evidence/tests-run.txt

echo; echo "== 2. random runs and baseline (about 100 seconds)"
( cd tests && PYTHONPATH=../src python3 run_t2b_and_baseline.py 2026 ) > evidence/t2b-and-baseline-mac.txt 2>&1
head -6 evidence/t2b-and-baseline-mac.txt

if [ ! -x "$TF" ]; then
  echo; echo "Terraform not found at: $TF"
  echo "Steps 3 and 4 skipped. Run again with the right path: bash run_all_local.sh /path/to/terraform"
else
  echo; echo "== 3. T6 on real Terraform"
  bash evidence/run_t6.sh "$TF" > evidence/t6-mac.txt 2>&1; cat evidence/t6-mac.txt

  echo; echo "== 4. Measurement 2, timing (10 runs each of B and C)"
  E2="$(mktemp -d)/e2"; mkdir -p "$E2"; cp evidence/a1-project/main.tf "$E2/"
  ( cd "$E2" && "$TF" init -input=false >/dev/null && "$TF" apply -auto-approve -input=false >/dev/null ) \
    && python3 evidence/run_measurement2.py "$E2" "$TF" > evidence/measurement2-mac.txt 2>&1
  cat evidence/measurement2-mac.txt
fi

echo; echo "Done. Upload these files to the chat:"
ls evidence/environment-mac.txt evidence/tests-run.txt evidence/t2b-and-baseline-mac.txt evidence/t6-mac.txt evidence/measurement2-mac.txt 2>/dev/null
