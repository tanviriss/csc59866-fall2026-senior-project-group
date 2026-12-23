"""T2 part B (100 random runs of the whole tool, 1 second limit) and Measurement 1
(approach B vs approach C against a reference). Usage: python3 tests/run_t2b_and_baseline.py [seed]"""
import os, random, sys, time
from helpers import *  # noqa
from driftcheck import engine, baseline_b

SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
LIMIT = 1.0
TOK = {"0": "no_changes", "2": "changes_present", "1": "failed", "hang": "failed"}


def reference(seq):
    """Section 2.1 F3/F4 applied with a different method than the tool: look at the end of
    the results so far instead of keeping counters."""
    s = ["x" if r in ("1", "hang") else r for r in seq]
    for i in range(len(s)):
        so_far = s[:i + 1]
        if so_far[-3:] == ["x", "x", "x"]:
            return "unknown", i + 1
        if so_far[-1] == "2":
            return ("unknown" if i > 0 and s[i - 1] == "0" else "drifted"), i + 1
        if so_far[-2:] == ["0", "0"]:
            return "in sync", i + 1
        if i + 1 == 6:
            return "unknown", 6
    raise ValueError


rng = random.Random(SEED)
seqs = [[rng.choice(["0", "0", "1", "2", "hang"]) for _ in range(6)] for _ in range(100)]
bad_c, bad_b, c_false_sync, b_false_sync, multi, rows_mismatch = [], [], 0, 0, 0, 0
t0 = time.time()
for n, seq in enumerate(seqs):
    ref, ref_used = reference(seq)
    e = Env(seq)
    rep = engine.run_drift_check(e.project, e.hist, FAKE, time_limit=LIMIT)
    out = engine.format_report(rep)
    if sum(l.startswith("Status:") for l in out.splitlines()) != 1:
        multi += 1
    calls = len(e.log_lines())
    if len(e.rows()) != calls:
        rows_mismatch += 1
    fake_results = seq[:calls]
    if rep.status == "in sync" and not (len(fake_results) >= 2 and fake_results[-2:] == ["0", "0"]):
        c_false_sync += 1
    if (rep.status, rep.checks_run) != (ref, ref_used):
        bad_c.append((n, seq, rep.status, ref))
    e.cleanup()
    e = Env(seq)
    b = baseline_b.run_baseline(e.project, FAKE, LIMIT)
    if b == "in sync" and not (seq[0] == "0" and seq[1] == "0"):
        b_false_sync += 1
    if b != ref:
        bad_b.append((n, seq, b, ref))
    e.cleanup()
print("seed %d, limit %.1f s, 100 sequences, elapsed %.0f s" % (SEED, LIMIT, time.time() - t0))
print("T2B: runs with exactly one status word: %d of 100" % (100 - multi))
print("T2B: runs where history rows != fake calls: %d of 100" % rows_mismatch)
print("T2B: runs where C said in sync but the last two fake results were not both 0: %d of 100" % c_false_sync)
print("Measurement 1 (status differs from reference): approach C %d of 100, approach B %d of 100" % (len(bad_c), len(bad_b)))
print("Approach B said in sync when the first two results were not both 0: %d of 100" % b_false_sync)
for n, seq, got, ref in bad_c:
    print("  C differs, run %d: %s got %s reference %s" % (n, seq, got, ref))
for n, seq, got, ref in bad_b[:100]:
    print("  B differs, run %d: %s got %s reference %s" % (n, " ".join(seq), got, ref))
