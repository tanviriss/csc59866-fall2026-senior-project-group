"""Part 3, partitioner: every latency gets exactly one host (F1).

Host i of H (i from 1) gets a share proportional to 1 / i^skew. Counts are
fixed first by largest remainder rounding, so each share is within 1 / N of
its target, and then a seeded permutation decides which latencies go where.
The ledger is the true count per host. Tests use it to check C2; the
coordinator never sees it.
"""

import numpy as np


def target_shares(h, skew):
    shares = 1.0 / np.arange(1, h + 1, dtype=float) ** float(skew)
    return shares / shares.sum()


def target_counts(n, h, skew):
    raw = target_shares(h, skew) * n
    counts = np.floor(raw).astype(np.int64)
    leftover = int(n - counts.sum())
    order = np.argsort(-(raw - counts), kind="stable")
    counts[order[:leftover]] += 1
    return counts


def split(values, h, skew, seed):
    """Return (parts, ledger): parts[i] holds only host i's latencies."""
    counts = target_counts(len(values), h, skew)
    perm = np.random.default_rng(seed + 1000).permutation(len(values))
    shuffled = values[perm]
    bounds = np.cumsum(counts)[:-1]
    parts = np.split(shuffled, bounds)
    ledger = {i: int(c) for i, c in enumerate(counts)}
    return parts, ledger
