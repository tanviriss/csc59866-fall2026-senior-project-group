"""Tests from DESIGN.md Section 10. Run: python3 -m pytest -v

Test names start with the Section 10 test ID. Expected values were fixed in
Assignment 4 before this code existed.
"""

import csv
import glob
import json
import os
import random
import signal
import subprocess
import sys
import time

import numpy as np
import pytest

from fleetsim import QUANTILES, data, hosts, partition
from fleetsim.coordinator import Coordinator
from fleetsim.exact import nearest_rank, package_rank
from fleetsim.runner import RunStopped, complete_setting, run_grid, run_setting

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(REPO, "config")
ORDINARY = complete_setting({"dataset": "ordinary_example", "dist": "fixture", "N": 1_001_000,
                             "H": 2, "skew": "fixture", "budget_bytes": 8192, "seed": 0})


def rows_of(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def pick(rows, method, q=0.99):
    [r] = [r for r in rows if r["method"] == method and float(r["q"]) == q]
    return r


def run_cli(*args, timeout=600):
    return subprocess.run([sys.executable, os.path.join(REPO, "run_grid.py"), *args, "--quiet"],
                          cwd=REPO, capture_output=True, text=True, timeout=timeout)


def ordinary_envelopes(run_id="d7bf81687f:ddsketch"):
    a, b = data.fixture_hosts("ordinary_example")
    return (hosts.make_envelope(run_id, 0, "ddsketch", a, 8192, 0),
            hosts.make_envelope(run_id, 1, "ddsketch", b, 8192, 0))


def new_coord(method="ddsketch", expected=(0, 1), budget=8192, **kw):
    alpha = hosts.alpha_for(budget) if method == "ddsketch" else None
    cap = hosts.bin_cap_for(budget) if method == "ddsketch" else None
    return Coordinator("d7bf81687f", method, expected, budget, alpha=alpha, bin_cap=cap, **kw)


# ---------- T1, F1: split the requests ----------

def test_T1_partition_counts_and_shares():
    values = data.synthetic("lognormal", 1_000_000, 1)
    parts, ledger = partition.split(values, 16, 1.0, 1)
    counts = np.array([len(p) for p in parts])
    assert counts.sum() == 1_000_000
    assert list(counts) == [ledger[h] for h in range(16)]
    gap_points = np.abs(counts / 1_000_000 - partition.target_shares(16, 1.0)) * 100
    assert gap_points.max() <= 0.1
    # every latency is on exactly one host: the pooled parts are the same multiset
    assert np.array_equal(np.sort(np.concatenate(parts)), np.sort(values))
    assert 295_000 <= counts[0] <= 296_500 and 18_000 <= counts[-1] <= 19_000


# ---------- T2, F2: own data, within budget ----------

@pytest.mark.parametrize("budget", [512, 2048, 8192, 32768])
def test_T2_summaries_within_budget(budget):
    values = data.synthetic("pareto", 200_000, 2)
    parts, ledger = partition.split(values, 4, 1.0, 2)
    for h, part in enumerate(parts):
        for method in ("ddsketch", "sample"):
            env = hosts.make_envelope("k:" + method, h, method, part, budget, 2)
            assert env.request_count == ledger[h]          # built from its own partition only
            assert hosts.summary_bytes(method, env.summary) <= budget
            if method == "ddsketch":
                assert round(env.summary.count) == ledger[h]


def test_T2_decision1_alpha_per_budget():
    assert round(hosts.alpha_for(512), 3) == 0.143
    assert round(hosts.alpha_for(2048), 3) == 0.036
    assert hosts.alpha_for(8192) == 0.01 and hosts.alpha_for(32768) == 0.01


def test_T2_digests_match_assignment4_desk_check():
    a, b = ordinary_envelopes()
    b_values = data.fixture_hosts("ordinary_example")[1]
    other = hosts.make_envelope("x", 1, "ddsketch", np.resize(b_values, 2000), 8192, 0)
    assert (a.digest, a.bytes_claimed) == ("312c07e9e5c0", 752)
    assert (b.digest, b.bytes_claimed) == ("c7b6023ff119", 1776)
    assert other.digest == "feac11a7cc54"


# ---------- exact reference ----------

def test_exact_reference_conventions():
    s = np.sort(np.concatenate(data.fixture_hosts("ordinary_example")))
    assert nearest_rank(s, 0.99) == 50.0          # position 990,990
    assert nearest_rank(np.arange(1, 101), 0.99) == 99
    assert package_rank(np.arange(1, 101), 0.99) == 99   # index floor(0.99 * 99) = 98


# ---------- T3, F3 and Q5: the ordinary example end to end ----------

def test_T3_ordinary_example_end_to_end(tmp_path):
    out = run_grid(os.path.join(CONFIG, "ordinary_example.json"), str(tmp_path), echo=False)
    rows = rows_of(os.path.join(out, "results.csv"))
    assert len(rows) == 12
    d = pick(rows, "ddsketch")
    assert d["setting_key"] == "d7bf81687f"
    assert 49.5 <= float(d["estimate_ms"]) <= 50.5
    assert (d["hosts_covered"], d["hosts_expected"], d["requests_covered"]) == ("2", "2", "1001000")
    assert d["complete"] == "true" and d["within_bound"] == "true"
    assert (d["page_exact"], d["page_estimate"], d["flip"]) == ("false", "false", "false")
    avg = pick(rows, "local_p99_avg")
    assert float(avg["estimate_ms"]) == 475.0
    assert (avg["page_estimate"], avg["flip"], avg["c2_capable"]) == ("true", "true", "false")
    assert os.listdir(os.path.join(out, "parts")) == ["d7bf81687f.csv"]
    log = open(os.path.join(out, "run_log.txt")).read()
    assert log.rstrip().splitlines()[-1].split(" ", 1)[1].startswith("FINISHED")
    assert not os.path.exists(os.path.join(out, "runner.pid"))


# ---------- T4, F4: rows per grid, identical on rerun ----------

def test_T4_small_grid_rows_and_rerun(tmp_path):
    grid = os.path.join(CONFIG, "ci_grid.json")
    a = run_grid(grid, str(tmp_path / "a"), echo=False)
    b = run_grid(grid, str(tmp_path / "b"), echo=False)
    rows = rows_of(os.path.join(a, "results.csv"))
    assert len(rows) == 96
    for q in QUANTILES:
        assert sum(float(r["q"]) == q for r in rows) == 24
    assert open(os.path.join(a, "results.csv"), "rb").read() == \
        open(os.path.join(b, "results.csv"), "rb").read()


# ---------- T6, C1: merge order ----------

@pytest.mark.parametrize("budget", [2048, 8192, None])
def test_T6_merge_order_and_grouping(budget):
    values = data.synthetic("lognormal", 160_000, 3)
    parts, _ = partition.split(values, 16, 1.0, 3)
    alpha = hosts.alpha_for(budget) if budget else 0.01
    cap = hosts.bin_cap_for(budget) if budget else 10**9
    sketches = [hosts.build_ddsketch(p, alpha, cap) for p in parts]

    def chain(order):
        m = hosts.new_sketch(alpha, cap)
        for i in order:
            m.merge(sketches[i])
        return hosts.bin_snapshot(m)

    def tree(items):
        items = list(items)
        while len(items) > 1:
            nxt = []
            for i in range(0, len(items), 2):
                m = hosts.new_sketch(alpha, cap)
                for s in items[i:i + 2]:
                    m.merge(s)
                nxt.append(m)
            items = nxt
        return hosts.bin_snapshot(items[0])

    rng = random.Random(4)
    orders = [list(range(16))] + [rng.sample(range(16), 16) for _ in range(3)]
    snaps = {chain(o) for o in orders} | {tree(sketches)}
    assert len(snaps) == 1


# ---------- T7, C2: no request lost or counted twice ----------

def test_T7_case1_resend_and_conflict():
    eA, eB = ordinary_envelopes()
    _, b_values = data.fixture_hosts("ordinary_example")
    other = hosts.make_envelope(eB.run_id, 1, "ddsketch", np.resize(b_values, 2000), 8192, 0)
    other.attempt = 3
    c = new_coord()
    outcomes = [c.submit(eA), c.submit(eB), c.submit(eB.resend()), c.submit(other)]
    assert outcomes == ["ACCEPTED", "ACCEPTED", "ALREADY_ACCEPTED", "DUPLICATE_HOST"]
    assert c.merged_count == 1_001_000 == round(c.merged.count)
    assert c.rejected == [(1, "DUPLICATE_HOST")]
    clean = new_coord()
    clean.submit(eA), clean.submit(eB)
    assert hosts.bin_snapshot(c.merged) == hosts.bin_snapshot(clean.merged)


def _c2_case(retry_check):
    a, b = data.fixture_hosts("c2_example")
    rid = "d7bf81687f:ddsketch"
    eA = hosts.make_envelope(rid, 0, "ddsketch", a, 8192, 0)
    eB = hosts.make_envelope(rid, 1, "ddsketch", b, 8192, 0)
    c = new_coord(retry_check=retry_check)
    c.submit(eA), c.submit(eB), c.submit(eB.resend())
    c.close()
    return c.answer(0.99)


def test_T7_case2_count_and_p99():
    ans = _c2_case(retry_check=True)
    assert ans.requests_covered == 1000
    assert abs(ans.estimate_ms - 10.0) / 10.0 <= 0.01


def test_T7_sensitivity_check_detects_the_defect():
    """With the retry check switched off the test's own condition must fail."""
    ans = _c2_case(retry_check=False)
    assert ans.requests_covered == 1100
    assert abs(ans.estimate_ms - 200.0) / 200.0 <= 0.01


# ---------- T8, C3: partial answers are labeled ----------

def test_T8_dropped_host_is_labeled():
    s = complete_setting({"dataset": "synthetic", "dist": "lognormal", "N": 1_000_000, "H": 16,
                          "skew": 0, "budget_bytes": 8192, "seed": 1, "fault_plan": ["drop(3)"]})
    rows, _, _, _ = run_setting(s)
    d = {k: str(v) for k, v in pick(rows, "ddsketch").items()}
    assert (d["hosts_covered"], d["hosts_expected"], d["requests_covered"]) == ("15", "16", "937500")
    assert d["complete"] == "false" and d["missing_hosts"] == "[3]"
    assert d["bound_applies"] == "false"          # a partial answer carries no bound


def test_T8_late_host_listed_not_merged():
    eA, eB = ordinary_envelopes()
    c = new_coord()
    c.submit(eA)
    c.close()
    assert c.submit(eB) == "LATE_AFTER_CLOSE"
    ans = c.answer(0.99)
    assert (ans.hosts_covered, ans.requests_covered, ans.complete) == (1, 1_000_000, False)
    assert ans.missing_hosts == [1] and ans.late_hosts == [1]


def test_T8_no_summaries_and_bad_quantile():
    c = new_coord()
    c.close()
    assert c.answer(0.99).error == "NO_SUMMARIES" and c.answer(0.99).estimate_ms is None
    eA, eB = ordinary_envelopes()
    c = new_coord()
    c.submit(eA), c.submit(eB)
    assert c.answer(1.5).error == "QUANTILE_OUT_OF_RANGE"


# ---------- Section 5.2 contract checks ----------

def test_contract_rejections_leave_state_unchanged():
    eA, eB = ordinary_envelopes()
    c = new_coord()
    c.submit(eA)
    before = (hosts.bin_snapshot(c.merged), c.merged_count, dict(c.accepted))
    wrong_run = hosts.make_envelope("other:ddsketch", 1, "ddsketch",
                                    data.fixture_hosts("ordinary_example")[1], 8192, 0)
    unknown = hosts.make_envelope(eB.run_id, 7, "ddsketch", np.array([5.0]), 8192, 0)
    lying = hosts.Envelope(**{**eB.__dict__, "request_count": 10_000})
    lying2 = hosts.Envelope(**{**lying.__dict__,
                               "digest": hosts.sketch_digest(eB.summary, 0.01, 512, 10_000)})
    coarse = hosts.make_envelope(eB.run_id, 1, "ddsketch",
                                 data.fixture_hosts("ordinary_example")[1], 2048, 0)
    assert c.submit(wrong_run) == "WRONG_RUN"
    assert c.submit(unknown) == "UNKNOWN_HOST"
    assert c.submit(lying) == "DIGEST_MISMATCH"
    assert c.submit(lying2) == "COUNT_MISMATCH"
    assert c.submit(coarse) == "PARAMETER_MISMATCH"
    assert (hosts.bin_snapshot(c.merged), c.merged_count, dict(c.accepted)) == before


def test_contract_budget_exceeded():
    big = hosts.make_envelope("k:sample", 0, "sample", np.arange(1.0, 2001.0), 32768, 0)
    c = Coordinator("k", "sample", [0], 8192)
    assert c.submit(big) == "BUDGET_EXCEEDED"


# ---------- T9, C4: the promised bound holds ----------

def test_T9_bound_on_100_random_streams():
    rng = np.random.default_rng(9)
    for i in range(100):
        dist = "lognormal" if i % 2 == 0 else "pareto"
        n = int(rng.integers(2_000, 20_000))
        values = data.synthetic(dist, n, 100 + i)
        parts, _ = partition.split(values, 4, float(rng.integers(0, 3)), 100 + i)
        c = new_coord(expected=range(4), budget=32768)
        for h, p in enumerate(parts):
            assert c.submit(hosts.make_envelope("d7bf81687f:ddsketch", h, "ddsketch", p,
                                                32768, 0)) == "ACCEPTED"
        s = np.sort(values)
        for q in QUANTILES:
            ans = c.answer(q)
            ref = package_rank(s, q)
            assert ans.lowest_uncollapsed_ms is None or ans.estimate_ms >= ans.lowest_uncollapsed_ms
            assert abs(ans.estimate_ms - ref) <= 0.01 * ref + 1e-9, (i, q)


# ---------- T15, C5: killed while saving, then resumed ----------

def _snapshot(out_root):
    [d] = glob.glob(os.path.join(out_root, "*"))
    return d


def test_T15_kill_hook_then_resume_is_identical(tmp_path):
    grid = os.path.join(CONFIG, "ci_grid.json")
    assert run_cli(grid, "--out", str(tmp_path / "A")).returncode == 0
    r = run_cli(grid, "--out", str(tmp_path / "B"), "--fault", "kill_before_commit=3")
    assert r.returncode == 9
    b = _snapshot(tmp_path / "B")
    left = sorted(os.listdir(os.path.join(b, "parts")))
    assert len([f for f in left if f.endswith(".csv")]) == 3
    assert len([f for f in left if f.endswith(".tmp")]) == 1
    assert not os.path.exists(os.path.join(b, "results.csv"))
    assert "FINISHED" not in open(os.path.join(b, "run_log.txt")).read()
    assert run_cli(grid, "--out", str(tmp_path / "B")).returncode == 0
    log = open(os.path.join(b, "run_log.txt")).read()
    assert log.count("discarded") == 1 and log.count("skipped") == 3
    a = _snapshot(tmp_path / "A")
    ra = open(os.path.join(a, "results.csv"), "rb").read()
    assert open(os.path.join(b, "results.csv"), "rb").read() == ra
    rows = rows_of(os.path.join(b, "results.csv"))
    keys = [(r["setting_key"], r["method"], r["q"]) for r in rows]
    assert len(rows) == 96 and len(set(keys)) == 96
    # rerunning a finished folder skips everything and changes nothing
    assert run_cli(grid, "--out", str(tmp_path / "B")).returncode == 0
    assert open(os.path.join(b, "results.csv"), "rb").read() == ra


def test_T15_real_sigkill_then_resume_is_identical(tmp_path):
    grid = os.path.join(CONFIG, "ci_grid.json")
    assert run_cli(grid, "--out", str(tmp_path / "A")).returncode == 0
    p = subprocess.Popen([sys.executable, os.path.join(REPO, "run_grid.py"), grid,
                          "--out", str(tmp_path / "C")], cwd=REPO,
                         stdout=subprocess.PIPE, text=True)
    for line in p.stdout:                       # kill right after the second commit
        if line.startswith("setting 1 "):
            os.kill(p.pid, signal.SIGKILL)
            break
    p.wait()
    assert p.returncode == -signal.SIGKILL
    c = _snapshot(tmp_path / "C")
    names = os.listdir(os.path.join(c, "parts"))
    assert len([f for f in names if f.endswith(".tmp")]) <= 1
    for f in names:                             # no half written .csv
        if f.endswith(".csv"):
            assert len(rows_of(os.path.join(c, "parts", f))) == 12
    assert run_cli(grid, "--out", str(tmp_path / "C")).returncode == 0
    a = _snapshot(tmp_path / "A")
    assert open(os.path.join(c, "results.csv"), "rb").read() == \
        open(os.path.join(a, "results.csv"), "rb").read()


def test_T15_negative_version_changed_writes_nothing(tmp_path):
    grid = os.path.join(CONFIG, "ordinary_example.json")
    out = run_grid(grid, str(tmp_path), version="aaaa", echo=False)
    before = sorted(os.listdir(out)), open(os.path.join(out, "results.csv"), "rb").read()
    with pytest.raises(RunStopped) as e:
        run_grid(grid, str(tmp_path), version="aaaa-dirty-12345678", echo=False)
    assert e.value.code == "VERSION_CHANGED"
    assert (sorted(os.listdir(out)), open(os.path.join(out, "results.csv"), "rb").read()) == before


def test_T15_negative_damaged_part_is_recomputed(tmp_path):
    grid = os.path.join(CONFIG, "ci_grid.json")
    a = run_grid(grid, str(tmp_path / "A"), echo=False)
    b = run_grid(grid, str(tmp_path / "B"), echo=False)
    victim = sorted(glob.glob(os.path.join(b, "parts", "*.csv")))[2]
    lines = open(victim).read().splitlines(True)
    open(victim, "w").writelines(lines[:-1])
    run_grid(grid, str(tmp_path / "B"), echo=False)
    assert "invalid part" in open(os.path.join(b, "run_log.txt")).read()
    assert os.path.exists(victim + ".invalid")
    assert open(os.path.join(b, "results.csv"), "rb").read() == \
        open(os.path.join(a, "results.csv"), "rb").read()


def test_T15_negative_second_runner_is_refused(tmp_path):
    grid = os.path.join(CONFIG, "ordinary_example.json")
    out = run_grid(grid, str(tmp_path), echo=False)
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        with open(os.path.join(out, "runner.pid"), "w") as f:
            f.write(str(sleeper.pid))
        with pytest.raises(RunStopped) as e:
            run_grid(grid, str(tmp_path), echo=False)
        assert e.value.code == "RUNNER_ACTIVE"
    finally:
        sleeper.kill()
        sleeper.wait()
    run_grid(grid, str(tmp_path), echo=False)     # a dead process's file is replaced
    assert not os.path.exists(os.path.join(out, "runner.pid"))


# ---------- T16, F2 and C1: the Assignment 6 builder gives the same bins ----------

@pytest.mark.parametrize("budget", [512, 2048, 8192, 32768, None])
@pytest.mark.parametrize("dist", ["lognormal", "pareto"])
def test_T16_fast_builder_matches_one_by_one(budget, dist):
    alpha = hosts.alpha_for(budget) if budget else 0.01
    cap = hosts.bin_cap_for(budget) if budget else 10**9
    values = data.synthetic(dist, 120_000, 16)
    parts, _ = partition.split(values * 1.4732, 8, 1.0, 16)
    parts.append(np.array([1.0, 2.0, 4.0, 8.0, 1000.0, 1e-12]))   # bin edges and a zero
    parts += data.fixture_hosts("ordinary_example")
    for p in parts:
        old = hosts.build_ddsketch_one_by_one(p, alpha, cap)
        new = hosts.build_ddsketch(p, alpha, cap)
        assert hosts.bin_snapshot(new) == hosts.bin_snapshot(old)
        assert new.count == old.count and hosts.is_collapsed(new) == hosts.is_collapsed(old)
        assert (new._min, new._max) == (old._min, old._max)
        assert (hosts.sketch_digest(new, alpha, cap, len(p))
                == hosts.sketch_digest(old, alpha, cap, len(p)))
        for q in QUANTILES:
            assert new.get_quantile_value(q) == old.get_quantile_value(q)


# ---------- T17, F1 and Section 1: the slow small host case ----------

def test_T17_slow_small_partition():
    values = data.synthetic("lognormal", 1_000_000, 1)
    parts, ledger = partition.split(values, 16, "slow_small", 1)
    counts = np.array([len(p) for p in parts])
    assert counts.sum() == 1_000_000 and list(counts) == [ledger[h] for h in range(16)]
    assert counts[-1] == 1_000                                 # 0.1 percent on host 15
    assert counts[:-1].max() - counts[:-1].min() <= 1           # the rest split evenly
    # host 15 holds its own latencies made 10 times slower; nothing else changed
    perm = np.random.default_rng(1 + 1000).permutation(1_000_000)
    assert np.array_equal(parts[-1], values[perm][-1_000:] * 10.0)
    assert np.array_equal(np.sort(np.concatenate(parts[:-1])), np.sort(values[perm][:-1_000]))


def test_T17_slow_small_host_breaks_averaging_not_ddsketch():
    s = complete_setting({"dataset": "synthetic", "dist": "lognormal", "N": 400_000, "H": 4,
                          "skew": "slow_small", "budget_bytes": 8192, "seed": 2})
    rows, _, _, _ = run_setting(s)
    avg, dd = pick(rows, "local_p99_avg"), pick(rows, "ddsketch")
    assert float(avg["rel_error_pct"]) > 100          # the Section 1 failure, at fleet scale
    assert dd["bound_applies"] == "true" and dd["within_bound"] == "true"
    assert float(dd["rel_error_pct"]) <= 1.0


# ---------- T18, C3 and Section 5.2: what the caller does with each outcome ----------

from fleetsim import caller
from fleetsim import coordinator as co
from fleetsim.coordinator import FleetAnswer


def test_T18_every_submit_outcome_has_a_caller_action():
    outcomes = [co.ACCEPTED, co.ALREADY_ACCEPTED, co.LATE_AFTER_CLOSE, co.WRONG_RUN,
                co.UNKNOWN_HOST, co.DIGEST_MISMATCH, co.DUPLICATE_HOST,
                co.PARAMETER_MISMATCH, co.COUNT_MISMATCH, co.BUDGET_EXCEEDED]
    actions = {o: caller.submit_action(o) for o in outcomes}
    assert actions[co.ACCEPTED] == actions[co.ALREADY_ACCEPTED] == caller.DONE
    assert actions[co.DUPLICATE_HOST] == caller.INVESTIGATE
    assert actions[co.LATE_AFTER_CLOSE] == caller.NEXT_WINDOW
    assert {actions[o] for o in (co.DIGEST_MISMATCH, co.COUNT_MISMATCH,
                                 co.BUDGET_EXCEEDED)} == {caller.REBUILD_AND_RESEND}
    assert {actions[o] for o in (co.WRONG_RUN, co.UNKNOWN_HOST,
                                 co.PARAMETER_MISMATCH)} == {caller.FIX_CONFIGURATION}
    with pytest.raises(ValueError):
        caller.submit_action("SOMETHING_ELSE")


def test_T18_partial_answer_never_decides_a_fleet_page():
    eA, eB = ordinary_envelopes()
    full = new_coord(); full.submit(eA); full.submit(eB); full.close()
    ans = full.answer(0.99)
    d50 = caller.decide_page(ans, threshold_ms=50.0)
    assert d50.decision == caller.NO_PAGE and d50.near_threshold      # 49.90 ms, band holds 50
    assert caller.decide_page(ans, threshold_ms=300.0).decision == caller.NO_PAGE
    # Host B withheld: the scorer would still compare Host A's number with the threshold,
    # but the caller must not decide for the whole fleet
    part = new_coord(); part.submit(eA); part.close()
    pans = part.answer(0.99)
    assert not pans.complete and pans.missing_hosts == [1]
    for t in (10.0, 50.0, 300.0):
        assert caller.decide_page(pans, threshold_ms=t).decision == caller.INSUFFICIENT_COVERAGE
    # no summaries at all
    none = new_coord(); none.close()
    assert caller.decide_page(none.answer(0.99)).decision == caller.NO_ANSWER


@pytest.mark.parametrize("estimate,expected,near", [
    (49.4, "NO_PAGE", False), (49.902961, "NO_PAGE", True), (50.0, "NO_PAGE", True),
    (50.3, "PAGE", True), (50.6, "PAGE", False), (475.0, "PAGE", False)])
def test_T18_decisions_either_side_of_a_50_ms_threshold(estimate, expected, near):
    a = FleetAnswer(estimate_ms=estimate, hosts_covered=2, hosts_expected=2,
                    requests_covered=1_001_000, complete=True, alpha=0.01)
    d = caller.decide_page(a, threshold_ms=50.0)
    assert d.decision == expected and d.near_threshold == near
