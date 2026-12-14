"""Part 3, partitioner: every latency gets exactly one host (F1).

Host i of H (i from 1) gets a share proportional to 1 / i^skew. Counts are
fixed first by largest remainder rounding, so each share is within 1 / N of
its target, and then a seeded permutation decides which latencies go where.
The ledger is the true count per host. Tests use it to check C2; the
coordinator never sees it.

The slow small host case (skew "slow_small", added in Assignment 6) is the
Section 1 scenario at fleet scale: the last host, H - 1, gets SLOW_SHARE of
the requests and its latencies are multiplied by SLOW_FACTOR, while the other
H - 1 hosts split the rest evenly. Every host still gets exactly one copy of
each of its latencies, so F1 holds; the slow host's values are its own values
made slower, as an overloaded server's would be.
"""

import numpy as np

SLOW_SMALL = "slow_small"
SLOW_SHARE = 0.001        # 0.1 percent of requests, as Host B in Section 1
SLOW_FACTOR = 10.0        # its latencies are 10 times slower


def target_shares(h, skew):
    if skew == SLOW_SMALL:
        shares = np.full(h, (1.0 - SLOW_SHARE) / (h - 1))
        shares[-1] = SLOW_SHARE
        return shares
    shares = 1.0 / np.arange(1, h + 1, dtype=float) ** float(skew)
    return shares / shares.sum()


def target_counts(n, h, skew):
    if skew == SLOW_SMALL:
        if h < 2:
            raise ValueError("slow_small needs at least 2 hosts")
        slow = max(1, int(round(n * SLOW_SHARE)))
        rest = target_counts(n - slow, h - 1, 0.0)
        return np.append(rest, slow).astype(np.int64)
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
    if skew == SLOW_SMALL:
        parts[-1] = parts[-1] * SLOW_FACTOR
    ledger = {i: int(c) for i, c in enumerate(counts)}
    return parts, ledger
