#!/usr/bin/env bash
# T6: driftcheck on a real Terraform project (the E2 project). RUN THIS ON A MACHINE WITH TERRAFORM.
# Usage: evidence/run_t6.sh /path/to/terraform   (default: terraform)
set -u
TF="${1:-terraform}"
[ -d "$TF" ] && TF="$TF/terraform"   # accept the folder that holds the binary
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)/t6"; mkdir -p "$WORK"
cp "$HERE/evidence/a1-project/main.tf" "$WORK/"
cd "$WORK"
export PATH="$(dirname "$(command -v "$TF")"):$PATH"
echo "date: $(date -u +%FT%TZ)  terraform: $($TF version | head -1)  python: $(python3 --version)"
$TF init -input=false >/dev/null && $TF apply -auto-approve -input=false >/dev/null || { echo "setup failed"; exit 1; }
DC() { PYTHONPATH="$HERE/src" python3 -m driftcheck "$WORK" --history "$WORK/h.db" --terraform "$(command -v "$TF")"; echo "tool exit code: $?"; }
sum() { shasum -a 256 terraform.tfstate | cut -c1-16; }
echo "== (c) state checksum before the first run: $(sum)"
echo "== (a) no change";            DC
echo "== (b) delete demo.txt";      rm -f demo.txt; DC
echo "== (c) state checksum after the runs above: $(sum)"
$TF apply -auto-approve -input=false >/dev/null   # restore demo.txt (this changes state on purpose, outside driftcheck)
echo "== (d) change the contents of demo.txt by hand"; echo "changed by hand" > demo.txt; DC
echo "== commands driftcheck is allowed to run are only: plan -refresh-only -detailed-exitcode -input=false"
echo "== saved rows"; python3 - <<PY
import sqlite3
for r in sqlite3.connect("$WORK/h.db").execute("select check_id,run_id,seq,started_at,exit_code,result,failure_reason from checks"): print(r)
PY
