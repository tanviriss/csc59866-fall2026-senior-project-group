# Fair scheduling simulator for a shared 8-GPU cluster
 
Simulates one 8-GPU cluster shared by several users and compares two scheduling policies on the same jobs:
strict first-in, first-out (FIFO) and fair-share. Both start jobs in strict order (no gap filling) and never pause a running job.
The design is in [DESIGN.md](DESIGN.md).
 
## Setup
 
Requires Python 3.10 or newer.
 
```bash
pip install -r requirements.txt
```
 
## Run one simulation
 
```bash
python3 gpu_sched.py run --workload workloads/burst.csv --policy fair --seed 0 --out evidence/runs
```
 
- `--policy` is `fifo` or `fair`.
- Four files are saved in the `--out` folder, named `<workload>-<policy>-s<seed>_*.csv`: results (one row per job), decisions (one row per scheduler decision), rejected (invalid input rows), and summary (one row per run).
- Results are saved only after the run finishes and passes its checks. An existing file is never overwritten.
- `--stop-at-hours 30` stops the run at simulated hour 30 to demonstrate an interrupted run. It exits with code 2 and saves nothing.
 
## Workload files
 
`workloads/` holds the burst workload and the balanced and one-heavy-user workloads for seeds 1 to 10.
Each file has the columns `job_id,user,submit_h,gpus,run_h`. To recreate them:
 
```bash
python3 gpu_sched.py generate --out workloads
```
 
## Tests and benchmark
 
```bash
python3 -m unittest -v        # tests T1 to T5 from DESIGN.md Section 10
python3 bench.py out.csv      # FIFO vs fair-share on all 21 workloads
python3 analyze_t5.py         # idle GPU-hours in T5
python3 gapfill_check.py      # does gap filling fix T5? (uses a patched copy; gpu_sched.py is unchanged)
```
 
The same two commands run in GitHub Actions on every push ([.github/workflows/ci.yml](.github/workflows/ci.yml)).
 
## Recovery
 
If a run is interrupted or fails a check, no results are saved. Delete any leftover `.tmp` file in the output folder
and rerun the same command. The same workload, policy and seed always give byte-identical results.
 
## Files
 
| File | Purpose |
|---|---|
| `gpu_sched.py` | Simulator: loader, event engine (SimPy), scheduler, usage tracker, cluster, results recorder |
| `test_gpu_sched.py` | Tests T1 to T5 |
| `bench.py` | Benchmark of fair-share against the FIFO baseline |
| `analyze_t5.py` | Idle GPU-hours in test T5 |
| `gapfill_check.py` | Gap-filling check on T5 and all 21 workloads |
| `workloads/` | Input workload files |
| `evidence/` | Saved test, demonstration and benchmark output |
 
