"""Part 4, host builders and the SummaryEnvelope (Sections 5.2 and 6.1).

All reads of the ddsketch package's private fields (_store, _zero_count,
_mapping) live in this module, as Section 11.2 requires, so an upgrade of the
package breaks one place loudly instead of many places silently.
"""

import hashlib
import json
import math
from dataclasses import dataclass, field, replace
from typing import Any, Optional

import numpy as np
from ddsketch import LogCollapsingLowestDenseDDSketch as CappedSketch

BYTES_PER_BIN = 16
BYTES_PER_VALUE = 8
FINEST_ALPHA = 0.01


# ---------- Decision 1: alpha sized to the budget ----------

def bin_cap_for(budget_bytes):
    return budget_bytes // BYTES_PER_BIN


def coarse_alpha(bins, lo=1.0, hi=10_000.0):
    """Smallest alpha whose bins cover lo..hi ms within `bins` bins (as in F1)."""
    ratio = math.exp(math.log(hi / lo) / bins)       # gamma = (1 + a) / (1 - a)
    return (ratio - 1) / (ratio + 1)


def alpha_for(budget_bytes):
    return max(FINEST_ALPHA, coarse_alpha(bin_cap_for(budget_bytes)))


# ---------- adapter over the package's private fields ----------

def new_sketch(alpha, bin_cap):
    return CappedSketch(relative_accuracy=alpha, bin_limit=bin_cap)


def nonzero_bins(sk):
    st = sk._store
    return [(st.offset + i, c) for i, c in enumerate(st.bins) if c]


def occupied_bytes(sk):
    b = nonzero_bins(sk)
    return 0 if not b else (b[-1][0] - b[0][0] + 1) * BYTES_PER_BIN


def occupied_bins(sk):
    return occupied_bytes(sk) // BYTES_PER_BIN


def is_collapsed(sk):
    return bool(getattr(sk._store, "is_collapsed", False))


def lowest_uncollapsed_ms(sk):
    """Value of the lowest bin that holds only its own values.

    If the store collapsed, its lowest bin also holds everything below it, so
    the first bin with its own count is the next key up.
    """
    b = nonzero_bins(sk)
    if not b:
        return None
    key = b[0][0] + (1 if is_collapsed(sk) else 0)
    return float(sk._mapping.value(key))


def bin_snapshot(sk):
    return (sk._zero_count, tuple(nonzero_bins(sk)))


def sketch_digest(sk, alpha, bin_cap, request_count):
    payload = json.dumps({"a": alpha, "cap": bin_cap, "n": request_count,
                          "z": sk._zero_count,
                          "bins": [(k, round(c, 9)) for k, c in nonzero_bins(sk)]},
                         sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def sample_digest(values, request_count):
    payload = json.dumps({"n": request_count,
                          "s": [repr(float(v)) for v in np.sort(values)]})
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def digest_of(method, summary, alpha, bin_cap, request_count):
    if method == "ddsketch":
        return sketch_digest(summary, alpha, bin_cap, request_count)
    return sample_digest(summary, request_count)


def summary_bytes(method, summary):
    if method == "ddsketch":
        return occupied_bytes(summary)
    return BYTES_PER_VALUE * len(summary)


# ---------- builders ----------

def build_ddsketch_one_by_one(values, alpha, bin_cap):
    """The Assignment 5 builder: the package's add(), one value at a time.

    Kept as the reference that build_ddsketch must match bin for bin (T16).
    """
    sk = new_sketch(alpha, bin_cap)
    add = sk.add
    for v in values.tolist():
        add(v)
    return sk


def _bin_keys(mapping, values):
    """mapping.key(v) for every value, computed with numpy.

    numpy's log may differ from math.log in the last bit, which matters only
    when a value sits on a bin edge. Values within 1e-9 of an edge are
    recomputed with the package's own mapping.key, so every key is the one
    add() would have used.
    """
    scaled = np.log2(values) * mapping._multiplier
    keys = np.ceil(scaled).astype(np.int64) + int(mapping._offset)
    near = np.abs(scaled - np.rint(scaled)) < 1e-9
    for i in np.flatnonzero(near):
        keys[i] = mapping.key(float(values[i]))
    return keys


def build_ddsketch(values, alpha, bin_cap):
    """Assignment 6 builder: the same bins as add() one value at a time, faster.

    Computes every value's bin key with numpy, counts values per key, and adds
    each distinct key once with its count through the package's own store.
    The capped store keeps the window ending at the largest key and folds
    everything below it into the lowest bin, whatever the order of adds, so
    the bins, count and zero count equal the one by one builder's. T16 checks
    this bin for bin. Only the running sum, which nothing here reads, can
    differ in its last bits.
    """
    values = np.asarray(values, dtype=float)
    sk = new_sketch(alpha, bin_cap)
    if len(values) == 0:
        return sk
    m = sk._mapping
    positive = values > m.min_possible
    if not np.all(positive) and np.any(values < -m.min_possible):
        raise ValueError("negative latency")           # the data source never produces one
    pos = values[positive]
    if len(pos):
        keys, counts = np.unique(_bin_keys(m, pos), return_counts=True)
        store = sk._store
        for k, c in zip(keys.tolist(), counts.tolist()):
            store.add(k, float(c))
    sk._zero_count += float(len(values) - len(pos))
    sk._count += float(len(values))
    sk._sum += float(values.sum())
    sk._min = min(sk._min, float(values.min()))
    sk._max = max(sk._max, float(values.max()))
    return sk


def build_sample(values, budget_bytes, seed, host_id):
    """Uniform sample without replacement, as many values as the budget holds."""
    k = budget_bytes // BYTES_PER_VALUE
    if len(values) <= k:
        return np.array(values, dtype=float)
    rng = np.random.default_rng([seed, host_id, 7])
    return rng.choice(values, size=k, replace=False)


@dataclass
class Envelope:
    run_id: str
    host_id: int
    method: str
    request_count: int
    alpha: Optional[float]
    bin_cap: Optional[int]
    bytes_claimed: int
    digest: str
    summary: Any = field(repr=False)
    attempt: int = 1

    def resend(self):
        """The identical envelope sent again after a lost reply."""
        return replace(self, attempt=self.attempt + 1)


def make_envelope(run_id, host_id, method, values, budget_bytes, seed):
    """Build one host's summary from its own partition only (F2)."""
    n = int(len(values))
    if method == "ddsketch":
        alpha, cap = alpha_for(budget_bytes), bin_cap_for(budget_bytes)
        summary = build_ddsketch(values, alpha, cap)
    elif method == "sample":
        alpha, cap = None, None
        summary = build_sample(values, budget_bytes, seed, host_id)
    else:
        raise ValueError(f"no envelope for method {method!r}")
    return Envelope(run_id=run_id, host_id=int(host_id), method=method,
                    request_count=n, alpha=alpha, bin_cap=cap,
                    bytes_claimed=summary_bytes(method, summary),
                    digest=digest_of(method, summary, alpha, cap, n),
                    summary=summary)
