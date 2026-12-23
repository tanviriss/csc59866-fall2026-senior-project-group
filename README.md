# driftcheck

A small read-only Python command line tool. It runs `terraform plan -refresh-only
-detailed-exitcode -input=false` and prints one status: `in sync`, `drifted`, or `unknown`.
It never runs apply, destroy, or force-unlock. Design: see [DESIGN.md](DESIGN.md).

## Prerequisites

- Python 3.9 or newer (standard library only, no packages to install)
- For real runs: Terraform in your PATH (tested with v1.17.2) and a project folder
  where `terraform init` was already run
- For the tests: nothing else. They use `tests/fake_terraform.py`

## Run it

```text
PYTHONPATH=src python3 -m driftcheck PROJECT_DIR [--history FILE] [--terraform PROGRAM]
```

Default history file: `PROJECT_DIR/.driftcheck/history.db`. Tool exit codes: 0 in sync,
10 drifted, 20 unknown, 64 usage error.

Try it with the fake Terraform (no cloud, no Terraform needed):

```text
mkdir -p /tmp/demo/project && printf '0\n0\n' > /tmp/demo/results.txt
FAKE_TF_RESULTS=/tmp/demo/results.txt FAKE_TF_LOG=/tmp/demo/log.txt \
  PYTHONPATH=src python3 -m driftcheck /tmp/demo/project --history /tmp/demo/h.db \
  --terraform "$PWD/tests/fake_terraform.py"
```

Expected: `Status: in sync`, `Checks run: 2`, exit code 0, and a `Terraform program:` line,
because the fake is not the default program. Delete `/tmp/demo/results.txt.pos` before running
the fake again (it remembers how many calls it answered).

## Run the tests

```text
cd tests
PYTHONPATH=../src python3 -m unittest -v test_engine_rules test_cli      # about 10 seconds
PYTHONPATH=../src python3 run_t2b_and_baseline.py 2026                   # about 100 seconds
```

The first command covers T1, T2 part A, T3, T3b, T4, T5, T7, and T8. Expected: `Ran 16 tests`
and then `OK`. The second covers T2 part B and Measurement 1 (seed 2026).

Tests that need real Terraform are `evidence/run_t6.sh` (T6) and `evidence/run_measurement2.py`
(Measurement 2). Run them on a machine with Terraform.

`run_all_local.sh` runs everything and rewrites the `*-mac.txt` files in `evidence/`. Run it
only when you want new results, because it replaces the recorded ones.

## Reset versus recovery

Deleting `history.db` is a reset. The next run acts like a first run and reports
`Last good check: none`. It is not a recovery. Recovery after a killed run means running the
command again with the history file kept (T4).
