"""What the caller does with each coordinator outcome (DESIGN.md Section 5.2).

Added in Assignment 6 in answer to the Assignment 3 feedback: the contract named
every rejection code but did not say what the caller should do next, or whether
an answer that is missing a host may decide a fleet wide page.

Nothing else in the simulator imports this module, so it changes no earlier
result. Test T18 checks it.
"""

from dataclasses import dataclass
from typing import Optional

from .coordinator import (ACCEPTED, ALREADY_ACCEPTED, BUDGET_EXCEEDED, COUNT_MISMATCH,
                          DIGEST_MISMATCH, DUPLICATE_HOST, LATE_AFTER_CLOSE,
                          PARAMETER_MISMATCH, UNKNOWN_HOST, WRONG_RUN)

# What a host's caller does after submit returns each outcome
DONE = "DONE"                              # nothing more to send for this window
REBUILD_AND_RESEND = "REBUILD_AND_RESEND"  # rebuild from the host's own data, resend once
INVESTIGATE = "INVESTIGATE"                # the first accepted report stands; do not resend
FIX_CONFIGURATION = "FIX_CONFIGURATION"    # wrong run, host ID or settings; resend only after a fix
NEXT_WINDOW = "NEXT_WINDOW"                # too late for this answer; keep it for the next window

SUBMIT_ACTIONS = {
    ACCEPTED: DONE,
    ALREADY_ACCEPTED: DONE,                # a resend after a lost reply; it was counted once
    DIGEST_MISMATCH: REBUILD_AND_RESEND,
    COUNT_MISMATCH: REBUILD_AND_RESEND,
    BUDGET_EXCEEDED: REBUILD_AND_RESEND,
    DUPLICATE_HOST: INVESTIGATE,
    WRONG_RUN: FIX_CONFIGURATION,
    UNKNOWN_HOST: FIX_CONFIGURATION,
    PARAMETER_MISMATCH: FIX_CONFIGURATION,
    LATE_AFTER_CLOSE: NEXT_WINDOW,
}


def submit_action(outcome):
    """The caller's next step for one submit outcome. A second REBUILD_AND_RESEND
    rejection for the same host means a host defect: stop sending, and the host
    stays in missing_hosts, so the answer is partial."""
    if outcome not in SUBMIT_ACTIONS:
        raise ValueError(f"unknown submit outcome {outcome!r}")
    return SUBMIT_ACTIONS[outcome]


# What the caller may conclude from one fleet answer
PAGE = "PAGE"
NO_PAGE = "NO_PAGE"
INSUFFICIENT_COVERAGE = "INSUFFICIENT_COVERAGE"
NO_ANSWER = "NO_ANSWER"


@dataclass
class PageDecision:
    decision: str
    near_threshold: bool = False   # the bound band around the estimate contains the threshold
    reason: str = ""


def decide_page(answer, threshold_ms=300.0, alpha: Optional[float] = None):
    """Fleet wide page decision from one FleetAnswer.

    A fleet wide decision needs a complete answer. A partial answer is not
    evidence either way, because a missing host's requests could put the fleet
    p99 above or below the threshold: the caller shows INSUFFICIENT_COVERAGE with
    the hosts covered and asks again after the missing hosts report. When alpha
    is given and the band estimate x (1 +/- alpha) contains the threshold, the
    decision stands but near_threshold says a flip is possible (Q5 band).
    """
    if answer.error is not None or answer.estimate_ms is None:
        return PageDecision(NO_ANSWER, reason=answer.error or "no estimate")
    if not answer.complete:
        return PageDecision(INSUFFICIENT_COVERAGE,
                            reason=f"{answer.hosts_covered} of {answer.hosts_expected} hosts, "
                                   f"missing {answer.missing_hosts}")
    a = answer.alpha if alpha is None else alpha
    near = a is not None and answer.estimate_ms * (1 - a) <= threshold_ms <= answer.estimate_ms * (1 + a)
    decision = PAGE if answer.estimate_ms > threshold_ms else NO_PAGE
    return PageDecision(decision, near_threshold=near,
                        reason=f"{answer.estimate_ms:.6g} ms against {threshold_ms:g} ms, "
                               f"{answer.hosts_covered} of {answer.hosts_expected} hosts")
