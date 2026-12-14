#!/usr/bin/env bash
# Runs the fast tests and writes raw output to evidence/tests-run.txt
set -euo pipefail
cd "$(dirname "$0")/tests"
{ echo "date: $(date -u +%FT%TZ)"; echo "python: $(python3 --version)"; echo "sqlite: $(python3 -c 'import sqlite3;print(sqlite3.sqlite_version)')"
  echo "code revision: $(git -C .. rev-parse --short HEAD 2>/dev/null || echo 'not a git checkout')"
  PYTHONPATH=../src python3 -W ignore -m unittest -v test_engine_rules test_cli 2>&1; } | tee ../evidence/tests-run.txt
