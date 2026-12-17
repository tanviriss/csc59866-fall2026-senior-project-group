"""Part 5, coordinator: submit, close, answer (Section 7.1, contract in 5.2).

Checks in submit run in the order of the Section 5.2 table. An accepted
envelope changes the merged summary, the merged count and the accepted map
together: the new summary is built aside and swapped in only after every
step succeeded (Section 7.7, "a merge fails halfway").
"""

import copy
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np

from . import hosts

ACCEPTED = "ACCEPTED"
ALREADY_ACCEPTED = "ALREADY_ACCEPTED"
LATE_AFTER_CLOSE = "LATE_AFTER_CLOSE"
WRONG_RUN = "WRONG_RUN"
UNKNOWN_HOST = "UNKNOWN_HOST"
DIGEST_MISMATCH = "DIGEST_MISMATCH"
DUPLICATE_HOST = "DUPLICATE_HOST"
PARAMETER_MISMATCH = "PARAMETER_MISMATCH"
COUNT_MISMATCH = "COUNT_MISMATCH"
BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
QUANTILE_OUT_OF_RANGE = "QUANTILE_OUT_OF_RANGE"
NO_SUMMARIES = "NO_SUMMARIES"


@dataclass
class FleetAnswer:
    estimate_ms: Optional[float] = None
    hosts_covered: int = 0
    hosts_expected: int = 0
    requests_covered: int = 0
    missing_hosts: List[int] = field(default_factory=list)
    complete: bool = False
    alpha: Optional[float] = None
    rejected: list = field(default_factory=list)
    late_hosts: List[int] = field(default_factory=list)
    status: str = "CLOSED"
    lowest_uncollapsed_ms: Optional[float] = None
    error: Optional[str] = None


class WeightedSample:
    """Merged uniform samples. Each value carries weight count / sample size."""

    def __init__(self):
        self.values, self.weights = [], []

    def add(self, sample, request_count):
        if len(sample):
            self.values.append(np.asarray(sample, dtype=float))
            self.weights.append(np.full(len(sample), request_count / len(sample)))

    def quantile(self, q):
        """Weighted nearest rank: the first value whose running weight reaches q * total."""
        v = np.concatenate(self.values)
        w = np.concatenate(self.weights)
        order = np.argsort(v, kind="stable")
        cum = np.cumsum(w[order])
        idx = int(np.searchsorted(cum, q * cum[-1], side="left"))
        return float(v[order][min(idx, len(v) - 1)])


class Coordinator:
    def __init__(self, setting_key, method, expected_hosts, budget_bytes,
                 alpha=None, bin_cap=None, retry_check=True):
        self.run_id = f"{setting_key}:{method}"
        self.method = method
        self.expected = set(expected_hosts)
        self.budget = budget_bytes
        self.alpha, self.bin_cap = alpha, bin_cap
        self.status = "OPEN"
        self.accepted = {}
        self.merged = hosts.new_sketch(alpha, bin_cap) if method == "ddsketch" else WeightedSample()
        self.merged_count = 0
        self.rejected, self.late = [], []
        # Test only switch for the T7 sensitivity run: with it off, a resend is merged again.
        self._retry_check = retry_check

    def _reject(self, env, code):
        self.rejected.append((env.host_id, code))
        return code

    def submit(self, env):
        if env.run_id != self.run_id:
            return self._reject(env, WRONG_RUN)
        if self.status == "CLOSED":
            self.late.append(env.host_id)
            return LATE_AFTER_CLOSE
        if env.host_id not in self.expected:
            return self._reject(env, UNKNOWN_HOST)
        d = hosts.digest_of(self.method, env.summary, env.alpha, env.bin_cap, env.request_count)
        if d != env.digest:
            return self._reject(env, DIGEST_MISMATCH)
        if env.host_id in self.accepted and self._retry_check:
            if self.accepted[env.host_id] == d:
                return ALREADY_ACCEPTED
            return self._reject(env, DUPLICATE_HOST)
        if env.alpha != self.alpha or env.bin_cap != self.bin_cap:
            return self._reject(env, PARAMETER_MISMATCH)
        if self.method == "ddsketch" and round(env.summary.count) != env.request_count:
            return self._reject(env, COUNT_MISMATCH)
        if self.method == "sample" and env.request_count < len(env.summary):
            return self._reject(env, COUNT_MISMATCH)
        if hosts.summary_bytes(self.method, env.summary) > self.budget:
            return self._reject(env, BUDGET_EXCEEDED)
        # accept step: build aside, then switch in one place
        candidate = copy.deepcopy(self.merged)
        if self.method == "ddsketch":
            candidate.merge(env.summary)
        else:
            candidate.add(env.summary, env.request_count)
        self.merged = candidate
        self.merged_count += env.request_count
        self.accepted[env.host_id] = d
        return ACCEPTED

    def close(self):
        self.status = "CLOSED"

    def answer(self, q):
        base = dict(hosts_expected=len(self.expected), alpha=self.alpha,
                    rejected=list(self.rejected), late_hosts=list(self.late),
                    status=self.status)
        if not 0 < q < 1:
            return FleetAnswer(error=QUANTILE_OUT_OF_RANGE, **base)
        if not self.accepted:
            return FleetAnswer(error=NO_SUMMARIES, missing_hosts=sorted(self.expected), **base)
        missing = sorted(self.expected - set(self.accepted))
        if self.method == "ddsketch":
            est = float(self.merged.get_quantile_value(q))
            low = hosts.lowest_uncollapsed_ms(self.merged)
        else:
            est, low = self.merged.quantile(q), None
        return FleetAnswer(estimate_ms=est, hosts_covered=len(self.accepted),
                           requests_covered=self.merged_count, missing_hosts=missing,
                           complete=not missing, lowest_uncollapsed_ms=low, **base)
