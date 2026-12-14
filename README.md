# Zihad Patwary, CSC 59866 Senior Project I

## Project

Approximation First Telemetry with Mergeable Quantile Summaries. A one student study of how accurately mergeable quantile summaries answer fleet level monitoring questions when data is split across many simulated nodes, skewed and bursty, under a fixed memory budget.

The project is a slice of NSF award 2544434, Approximation First Telemetry for Hyperscale Networked Systems (University of Maryland, College Park), covering only the first two research thrusts: mergeable summaries with error tracking, and a simple query layer.

## Running the simulator

The simulator answers a fleet p99 from simulated hosts in three ways (merged DDSketch, a merged uniform sample, and the average of local p99 values) and scores each answer against the exact value. The design is in [DESIGN.md](DESIGN.md), Sections 4 to 11.

### Setup

Requires Python 3.10 or newer. Tested with Python 3.12 (GitHub Actions) and 3.13 (Linux), and at the Assignment 5 revision with 3.12.1 on a MacBook Air. Commands are run from the repository's top folder. To reproduce a saved result exactly, check out the revision in its `code_version` column first (Assignment 6 evidence: `aa7512697d7c`).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt        # pinned: ddsketch 3.0.1, numpy 2.5.5, pytest 9.2.0
```

### Run the ordinary example (one request, end to end)

```bash
python3 run_grid.py config/ordinary_example.json
```

This is the two host example from DESIGN.md Sections 1 and 2. It prints one line per step and ends with the path of `results.csv`. Expected: the DDSketch row for q 0.99 reads 49.902961 ms against an exact 50 ms, 2 of 2 hosts and 1,001,000 requests, while the `local_p99_avg` row reads 475 ms and pages. Saved copies are in [evidence/a6_ordinary_example/](evidence/a6_ordinary_example/) and [evidence/a5_ordinary_example/](evidence/a5_ordinary_example/).

### Other grids

Times below were measured in a Linux sandbox with 2 virtual CPUs (DESIGN.md Section 10). A recent laptop should be similar or faster.

| Command | What it runs | Time |
|---|---|---|
| `python3 run_grid.py config/fault_cases.json` | Lost reply and resend, conflicting report, dropped host, late host | About 2 s |
| `python3 run_grid.py config/ci_grid.json` | 8 small settings (tests T4 and T15 use it) | About 1 s |
| `python3 run_grid.py config/threshold_grid.json` | The 25 threshold settings (Q5), 10,000,000 latencies each, all hosts alike | About 35 s |
| `python3 run_grid.py config/slow_small_threshold_grid.json` | The same 25 settings with one small host 10 times slower, where averaging fails | About 35 s |
| `python3 run_grid.py config/full_grid.json` | The full synthetic grid: 640 settings (Q1 to Q3) | About 14 min |

Summaries: `python3 experiments/summarize_threshold.py out/<hash>/results.csv` and `python3 experiments/summarize_full_grid.py out/<hash>`. Figure 9 in DESIGN.md is drawn by `python3 experiments/plot_full_grid.py <results.csv>` (needs matplotlib).

Output goes to `out/<grid hash>/`: one part file per setting in `parts/`, `results.csv` (12 rows per setting), `run_log.txt` and `timing.csv`. `out/` is ignored by Git; selected results are copied to `evidence/`.

### Tests and benchmark

```bash
python3 -m pytest -v                        # 39 tests from DESIGN.md Section 10, about 10 s
python3 bench/q4_answer_speed.py            # Q4 answer speed, 10M and 20M latencies, under 1 min
python3 bench/q4_answer_speed.py --ci       # the same benchmark on a small workload
python3 experiments/demo_t15.py /tmp/t15    # the T15 crash and resume demonstration, about 2 min
```

The tests and the small benchmark run in GitHub Actions on every push to this branch ([.github/workflows/ci-zihad.yml](.github/workflows/ci-zihad.yml)).

### If a run is interrupted

Run the same command again. It deletes any unfinished `.tmp` file, keeps every committed part file that passes its check, recomputes the rest and rebuilds `results.csv`, which comes out identical to an uninterrupted run. Two messages stop a run without writing anything:

| Message | Meaning | What to do |
|---|---|---|
| `stopped: RUNNER_ACTIVE` | Another process is writing the same output folder | Wait for it. If no such run exists, the process number in `runner.pid` was reused: delete that file and rerun |
| `stopped: VERSION_CHANGED` | The folder holds results from different code | Use a new `--out` folder, or move the old folder away on purpose |

Diagnosis and recovery are described in full in DESIGN.md Sections 11.2 and 11.3.

### What is built, reused, simulated or not yet done

| Kind | Items |
|---|---|
| Built | `fleetsim/`: data source, partitioner, host builders and digest, coordinator, exact reference, scorer, run controller with protected save and resume; tests; benchmark |
| Reused | `ddsketch` 3.0.1 (sketch and merge), `numpy` |
| Simulated | Hosts are objects in one Python process; the network is a function call; failures come from the fault plan in the grid file or the `--fault` option |
| Blocked | The Alibaba loader and test T5, because the trace is not downloaded. This is Semester II milestone M1 (DESIGN.md Section 11.9) |
| Deferred to Semester II | KLL and t digest, my own sketch, a query layer, bursty traffic, hosts as separate processes |

### Simulator files

| Path | Purpose |
|---|---|
| [run_grid.py](run_grid.py) | Command line entry point |
| [fleetsim/](fleetsim/) | The simulator package, one module per part of DESIGN.md Figure 4 |
| [config/](config/) | Grid files |
| [tests/test_fleetsim.py](tests/test_fleetsim.py) | Tests T1 to T4, T6 to T9 and T15 to T17 |
| [bench/q4_answer_speed.py](bench/q4_answer_speed.py) | Answer speed benchmark against the exact sort baseline |
| [experiments/](experiments/) | Feasibility experiments, desk check, the T15 demonstration, grid summaries, the Figure 9 plot and the KLL side check |
| [evidence/](evidence/) | Saved output of tests, runs, demonstrations and the CI check |

## Documents

### Final Topic

| Document | What it is |
| --- | --- |
| [Problem Understanding Paper](Final_Topic_Problem_Understanding_Paper.md) | The five questions, my individual scope, and how this topic improves on A15 |
| [Candidate Problem Background](Final_Topic_Candidate_Problem_Background.md) | Problem, evidence, existing solutions, open questions, early risk, readings, and how this topic improves on my earlier topics |
| [Proposal](ZihadPatwaryProposal.md) | The full project proposal |
| [Design document](DESIGN.md) | The weekly design document for the course; its figures and editable sources are in [assets/](assets/) |

### Initial Topics

The topics I worked on before choosing the final topic, kept for the record.

| Document | Date | Topic |
| --- | --- | --- |
| [Candidate Problem Background](Candidate_Problem_Background.md) | Sep 28, 2026 | Recovering interrupted AI document analysis jobs while minimizing repeated work |
| [A15 Problem Understanding Paper](A15_Problem_Understanding_Paper.md) | Oct 19, 2026 | Safe restarts in a dataset enrichment pipeline (USGS earthquake data, Python and Delta Lake) |

## At a glance

- **Problem:** A correct fleet level percentile cannot be built from per host percentiles, and shipping every raw measurement costs too much.
- **Approaches compared:** exact aggregation as the reference, averaging local p99 values, uniform sampling and merged DDSketch. KLL and, if time allows, t digest are planned for Semester II.
- **Experiments run:** the averaging failure (slow small host case), accuracy and memory over 640 settings, merge correctness tests and an answer speed benchmark. A query layer test is planned for Semester II.
- **Excluded:** learned compression, the configuration management engine, and any claim of true hyperscale. Scale is simulated.
- **Deliverables:** Semester I: the simulator, its tests and the error versus memory results. Semester II: a minimal mergeable sketch of my own and a decision guide.
