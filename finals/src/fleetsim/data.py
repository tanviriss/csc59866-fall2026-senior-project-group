"""Part 2, data source: latencies in milliseconds, every value > 0.

Synthetic data follows experiment F1 (Section 9.2) so results stay comparable.
The two fixtures are the worked examples from Section 2. The Alibaba loader
(F5) is not built yet: it is blocked on the trace download (Section 9.1 step 8).
"""

import math

import numpy as np

# Each fixture is a list of hosts; each host is a list of (latency_ms, how_many).
FIXTURES = {
    # Section 1 and 2 ordinary example: exact fleet p99 50 ms, averaging says 475 ms
    "ordinary_example": [[(20.0, 985_000), (50.0, 15_000)],
                         [(100.0, 980), (900.0, 20)]],
    # Section 2 C2 example: exact fleet p99 10 ms, 200 ms if Host B is counted twice
    "c2_example": [[(10.0, 900)],
                   [(10.0, 90), (200.0, 10)]],
}


def synthetic(dist, n, seed):
    """Seeded synthetic latencies with long right tails (same generators as F1)."""
    rng = np.random.default_rng(seed)
    if dist == "lognormal":
        return rng.lognormal(mean=math.log(20.0), sigma=1.0, size=n)   # median 20 ms
    if dist == "pareto":
        return (rng.pareto(2.5, size=n) + 1.0) * 5.0                  # minimum 5 ms
    raise ValueError(f"unknown distribution {dist!r}")


def fixture_hosts(name):
    """The fixture's fixed host partitions, as float arrays."""
    if name not in FIXTURES:
        raise ValueError(f"unknown fixture {name!r}")
    return [np.repeat([v for v, _ in host], [c for _, c in host]).astype(float)
            for host in FIXTURES[name]]


def is_fixture(dataset):
    return dataset in FIXTURES
