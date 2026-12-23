"""Fleet p99 simulator: simulated hosts send quantile summaries to a coordinator.

Design: DESIGN.md Sections 4 to 7. Each module maps to one part of Figure 4:

    data.py         part 2, data source (synthetic data and the fixtures)
    partition.py    part 3, partitioner and host ledger
    hosts.py        part 4, host builders, the SummaryEnvelope and its digest
    coordinator.py  part 5, submit / close / answer (Section 7.1)
    exact.py        part 6, exact reference (both rank conventions)
    scorer.py       part 7, result rows (Section 6.1)
    runner.py       part 1, run controller, protected save and resume (Section 7.3)
"""

QUANTILES = (0.5, 0.9, 0.99, 0.999)
METHODS = ("ddsketch", "sample", "local_p99_avg")
SCHEMA_VERSION = 1
