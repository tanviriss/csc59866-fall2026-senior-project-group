"""Part 7, scorer: one ResultRow per setting, method and quantile (Section 6.1).

Every value written to a row is deterministic for its setting and seed, so a
resumed grid is byte identical to an uninterrupted one (C5). Timing is
therefore kept out of the rows and written to timing.csv beside them.
"""

import json

import numpy as np

from . import SCHEMA_VERSION
from .exact import nearest_rank

PAGE_THRESHOLD_MS = 300.0
BAND = (297.0, 303.0)
DECISION_Q = 0.99
BOUND_TOLERANCE = 1e-9

FIELDS = [
    "setting_key", "method", "q",
    "dataset", "dist", "N", "H", "skew", "budget_bytes", "seed", "target_p99_ms",
    "alpha", "bin_cap",
    "estimate_ms", "hosts_covered", "hosts_expected", "requests_covered", "complete",
    "missing_hosts", "rejected", "late_hosts",
    "exact_ms", "rel_error_pct", "bound_ref_ms", "bound_applies", "within_bound",
    "lowest_uncollapsed_ms",
    "page_exact", "page_estimate", "flip", "in_band",
    "summary_bytes_total", "summary_bytes_max_host",
    "schema_version", "status", "c2_capable", "grid_hash", "code_version",
]


def _num(x, digits=6):
    return "" if x is None else repr(round(float(x), digits))


def _bool(x):
    return "" if x is None else ("true" if x else "false")


def _list(xs):
    return "" if not xs else json.dumps(xs, separators=(",", ":"))


def setting_columns(s, alpha, bin_cap):
    return {"setting_key": s["setting_key"], "dataset": s["dataset"], "dist": s["dist"],
            "N": s["N"], "H": s["H"], "skew": s["skew"], "budget_bytes": s["budget_bytes"],
            "seed": s["seed"], "target_p99_ms": s.get("target_p99_ms") or "",
            "alpha": _num(alpha, 9), "bin_cap": "" if bin_cap is None else bin_cap}


def decision(q, exact, estimate):
    if q != DECISION_Q or estimate is None:
        return {"page_exact": "", "page_estimate": "", "flip": "", "in_band": ""}
    pe, pa = exact > PAGE_THRESHOLD_MS, estimate > PAGE_THRESHOLD_MS
    return {"page_exact": _bool(pe), "page_estimate": _bool(pa), "flip": _bool(pe != pa),
            "in_band": _bool(BAND[0] <= exact <= BAND[1])}


def summary_row(s, method, q, ans, exact, bound_ref, bytes_total, bytes_max, prov):
    """Row for a method that went through the coordinator (ddsketch or sample)."""
    row = setting_columns(s, ans.alpha, s["bin_cap"] if method == "ddsketch" else None)
    row.update(method=method, q=q, schema_version=SCHEMA_VERSION, c2_capable="true", **prov)
    row.update(rejected=_list([list(r) for r in ans.rejected]), late_hosts=_list(ans.late_hosts),
               hosts_expected=ans.hosts_expected, exact_ms=_num(exact), bound_ref_ms=_num(bound_ref))
    if ans.error:
        row.update(status=ans.error, missing_hosts=_list(ans.missing_hosts))
        for k in FIELDS:
            row.setdefault(k, "")
        return row
    est = ans.estimate_ms
    applies = None
    within = None
    if method == "ddsketch":
        applies = ans.complete and (ans.lowest_uncollapsed_ms is None or est >= ans.lowest_uncollapsed_ms)
        if applies:
            within = abs(est - bound_ref) <= ans.alpha * bound_ref + BOUND_TOLERANCE
    row.update(status="OK", estimate_ms=_num(est), hosts_covered=ans.hosts_covered,
               requests_covered=ans.requests_covered, complete=_bool(ans.complete),
               missing_hosts=_list(ans.missing_hosts),
               rel_error_pct=_num(abs(est - exact) / exact * 100),
               bound_applies=_bool(applies) if method == "ddsketch" else "",
               within_bound=_bool(within),
               lowest_uncollapsed_ms=_num(ans.lowest_uncollapsed_ms),
               summary_bytes_total=bytes_total, summary_bytes_max_host=bytes_max,
               **decision(q, exact, est))
    return row


def local_p99_rows(s, delivered_parts, sorted_all, prov, quantiles):
    """The averaging baseline: mean of each delivered host's local quantile.

    It sends one number per host and no count, so it cannot pass C2
    (c2_capable false) and has no envelope (Section 5.2, resolved items).
    """
    rows = []
    sorted_parts = [np.sort(p) for p in delivered_parts if len(p)]
    for q in quantiles:
        exact = nearest_rank(sorted_all, q)
        row = setting_columns(s, None, None)
        row.update(method="local_p99_avg", q=q, schema_version=SCHEMA_VERSION,
                   c2_capable="false", hosts_expected=s["H"], exact_ms=_num(exact), **prov)
        if not sorted_parts:
            row.update(status="NO_SUMMARIES")
        else:
            est = sum(nearest_rank(p, q) for p in sorted_parts) / len(sorted_parts)
            row.update(status="OK", estimate_ms=_num(est), hosts_covered=len(sorted_parts),
                       complete=_bool(len(sorted_parts) == s["H"]),
                       rel_error_pct=_num(abs(est - exact) / exact * 100),
                       summary_bytes_total=8 * len(sorted_parts), summary_bytes_max_host=8,
                       **decision(q, exact, est))
        for k in FIELDS:
            row.setdefault(k, "")
        rows.append(row)
    return rows
