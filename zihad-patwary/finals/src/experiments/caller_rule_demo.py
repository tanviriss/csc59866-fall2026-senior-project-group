"""Section 5.2 caller rule on the ordinary example (test T18 checks the same cases).

Run:  python3 experiments/caller_rule_demo.py
Prints the caller's page decision for the complete answer, the answer with Host B
withheld, and no answer at all, at a 50 ms and a 300 ms threshold.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fleetsim import caller, data, hosts                      # noqa: E402
from fleetsim.coordinator import Coordinator                  # noqa: E402

a, b = data.fixture_hosts("ordinary_example")
rid = "d7bf81687f:ddsketch"
eA = hosts.make_envelope(rid, 0, "ddsketch", a, 8192, 0)
eB = hosts.make_envelope(rid, 1, "ddsketch", b, 8192, 0)


def coord(*envs):
    c = Coordinator("d7bf81687f", "ddsketch", [0, 1], 8192, alpha=0.01, bin_cap=512)
    outcomes = [c.submit(e) for e in envs]
    c.close()
    return c.answer(0.99), outcomes


for label, envs in [("both hosts", (eA, eB)), ("Host B withheld", (eA,)), ("no hosts", ())]:
    ans, outcomes = coord(*envs)
    est = "none" if ans.estimate_ms is None else f"{ans.estimate_ms:.6f} ms"
    print(f"{label}: submit {outcomes} -> caller actions {[caller.submit_action(o) for o in outcomes]}")
    print(f"  answer {est}, {ans.hosts_covered} of {ans.hosts_expected} hosts, complete {ans.complete}, "
          f"missing {ans.missing_hosts}, error {ans.error}")
    for t in (50.0, 300.0):
        d = caller.decide_page(ans, threshold_ms=t)
        print(f"  threshold {t:g} ms: {d.decision}, near_threshold {d.near_threshold} ({d.reason})")
