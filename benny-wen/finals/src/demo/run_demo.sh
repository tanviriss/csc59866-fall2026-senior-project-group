#!/bin/sh
# Runs every demo case through the real tool. Needs Python 3.9 or newer only.
# Usage:  sh demo/run_demo.sh            (from the finals/src folder)
#         sh demo/run_demo.sh 1 6        (only cases 1 and 6)
cd "$(dirname "$0")/.." || exit 1
chmod +x fake_terraform/fake_terraform.py
python3 demo/run_demo.py "$@"
