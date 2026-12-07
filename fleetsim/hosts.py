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

def build_ddsketch(values, alpha, bin_cap):
    sk = new_sketch(alpha, bin_cap)
    add = sk.add
    for v in values.tolist():
        add(v)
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
