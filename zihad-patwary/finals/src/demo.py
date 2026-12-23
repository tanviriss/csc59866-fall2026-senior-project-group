"""Finals demo: the core workflow of DESIGN.md, from input to an observable result.

Run from this folder:
    python3 demo.py            # all scenes, no stops
    python3 demo.py --pause    # stop after each scene (for screen recording)
    python3 demo.py 2 4        # only scenes 2 and 4

Scene 1  Input: two hosts, their latencies, the alert threshold
Scene 2  Main actions and outcome: build, submit, merge, answer, page decision
Scene 3  Same workflow at fleet scale: 64 hosts, 10,000,000 latencies (Section 10.11)
Scene 4  Adverse cases: lost reply and resend, conflicting report, missing host
Scene 5  Killed while saving, then resumed (scenario S3, test T15), run live

It reuses the fleetsim package unchanged. The page decision uses fleetsim/caller.py
(DESIGN.md Section 5.2), which run_grid.py itself does not call.
"""

import glob
import os
import subprocess
import sys
import tempfile

import numpy as np

from fleetsim import caller, data, hosts, runner
from fleetsim.coordinator import Coordinator
from fleetsim.exact import nearest_rank

THRESHOLD_MS = 300.0
BUDGET = 8192           # bytes per host summary (8 KiB)
Q = 0.99
PAUSE = False


def header(n, title):
    print()
    print("=" * 72)
    print(f"SCENE {n}: {title}")
    print("=" * 72)


def pause():
    if PAUSE:
        input("\n[press Enter for the next scene] ")


def ms(x):
    return "none" if x is None else f"{x:,.2f} ms"


def fleet_answer(parts, method, run_key, seed=0):
    """Each host summarizes only its own latencies, then the coordinator merges them."""
    c = Coordinator(run_key, method, list(range(len(parts))), BUDGET,
                    alpha=hosts.alpha_for(BUDGET) if method == "ddsketch" else None,
                    bin_cap=hosts.bin_cap_for(BUDGET) if method == "ddsketch" else None)
    envs = [hosts.make_envelope(c.run_id, i, method, p, BUDGET, seed) for i, p in enumerate(parts)]
    outcomes = [c.submit(e) for e in envs]
    c.close()
    return c.answer(Q), envs, outcomes


def averaged_local_p99(parts):
    return float(np.mean([nearest_rank(np.sort(p), Q) for p in parts]))


def exact_p99(parts):
    return nearest_rank(np.sort(np.concatenate(parts)), Q)


def verdict(estimate):
    return "PAGE" if estimate > THRESHOLD_MS else "NO_PAGE"


# ---------------------------------------------------------------- scenes

def scene1():
    header(1, "INPUT")
    a, b = data.fixture_hosts("ordinary_example")
    print("One hour of request latencies on two hosts (DESIGN.md Sections 1 and 2):")
    print(f"  Host A: {len(a):>9,} requests   985,000 at 20 ms, 15,000 at 50 ms")
    print(f"  Host B: {len(b):>9,} requests       980 at 100 ms,   20 at 900 ms (overloaded)")
    print(f"Question: is the FLEET p99 above the {THRESHOLD_MS:g} ms alert threshold?")
    print(f"Each host may send a summary of at most {BUDGET:,} bytes.")
    print()
    print("p99 = the latency 99% of requests beat. DDSketch = a small summary that counts")
    print("latencies in bins; relative accuracy 0.01 means within 1% of the exact value.")
    print()
    print("Expected (DESIGN.md Section 2): exact 50 ms, averaging 475 ms (a false page),")
    print("merged DDSketch 49.5 to 50.5 ms from 2 of 2 hosts and 1,001,000 requests, NO_PAGE.")
    pause()


def scene2():
    header(2, "MAIN ACTIONS AND OUTCOME")
    parts = data.fixture_hosts("ordinary_example")
    exact = exact_p99(parts)
    avg = averaged_local_p99(parts)
    ans, envs, outcomes = fleet_answer(parts, "ddsketch", "demo")
    raw_bytes = 8 * sum(len(p) for p in parts)

    print("1. Each host builds one DDSketch from its own latencies only:")
    for e in envs:
        print(f"     host {e.host_id}: {e.request_count:>9,} requests -> {e.bytes_claimed:,} bytes, "
              f"relative accuracy {e.alpha:g}")
    print("2. Each host submits its summary; the coordinator checks and merges it:")
    for e, o in zip(envs, outcomes):
        print(f"     host {e.host_id}: {o:<16} caller action: {caller.submit_action(o)}")
    print("3. The coordinator closes the window and answers the fleet p99:")
    print(f"     {ans.hosts_covered} of {ans.hosts_expected} hosts, {ans.requests_covered:,} requests, "
          f"complete={ans.complete}")
    print()
    print(f"{'method':<28}{'fleet p99':>14}{'page decision':>16}")
    print(f"{'exact (all raw data)':<28}{ms(exact):>14}{verdict(exact):>16}")
    print(f"{'average of local p99s':<28}{ms(avg):>14}{verdict(avg):>16}   <- false page")
    d = caller.decide_page(ans, THRESHOLD_MS)
    print(f"{'merged DDSketch':<28}{ms(ans.estimate_ms):>14}{d.decision:>16}")
    err = abs(ans.estimate_ms - exact) / exact * 100
    sent = sum(e.bytes_claimed for e in envs)
    print()
    print(f"Merged DDSketch is {err:.2f}% from exact (expected: within 1%).")
    print(f"Counted bytes sent: {sent:,} instead of {raw_bytes:,} raw ({sent / raw_bytes * 100:.4f}%).")
    pause()


def threshold_case(skew, seed, label):
    s = runner.complete_setting({"dataset": "synthetic", "dist": "lognormal", "N": 10_000_000,
                                 "H": 64, "skew": skew, "budget_bytes": BUDGET, "seed": seed,
                                 "target_p99_ms": 295})
    parts, _, _ = runner.load_setting_data(s)
    exact = exact_p99(parts)
    dd, _, _ = fleet_answer(parts, "ddsketch", "t:" + label, seed=seed)
    sm, _, _ = fleet_answer(parts, "sample", "s:" + label, seed=seed)
    print(label)
    print(f"  exact p99 {exact:.0f} ms, so the right decision is {verdict(exact)}")
    print(f"  {'method':<24}{'fleet p99':>12}{'error':>9}{'decision':>11}")
    for name, est in (("average of local p99s", averaged_local_p99(parts)),
                      ("merged uniform sample", sm.estimate_ms), ("merged DDSketch", dd.estimate_ms)):
        mark = "   <- wrong" if verdict(est) != verdict(exact) else ""
        print(f"  {name:<24}{ms(est):>12}{(est - exact) / exact * 100:>+8.2f}%{verdict(est):>11}{mark}")


def scene3():
    header(3, "SAME WORKFLOW AT FLEET SCALE (DESIGN.md Section 10.11, T14)")
    print("10,000,000 synthetic latencies on 64 simulated hosts, 8 KiB each, scaled so the")
    print("exact fleet p99 is 295 ms. Expected: DDSketch never pages; averaging pages")
    print("when one small host is slow; the sample can page by chance.")
    print()
    threshold_case("slow_small", 1, "a) host 63 has 0.1% of requests at 10x latency, seed 1")
    print()
    threshold_case(1, 4, "b) uneven traffic (skew 1), hosts alike, seed 4")
    pause()


def scene4():
    header(4, "ADVERSE CASES")
    a, b = data.fixture_hosts("ordinary_example")
    alpha, cap = hosts.alpha_for(BUDGET), hosts.bin_cap_for(BUDGET)

    def coord():
        return Coordinator("demo", "ddsketch", [0, 1], BUDGET, alpha=alpha, bin_cap=cap)

    c = coord()
    eA = hosts.make_envelope(c.run_id, 0, "ddsketch", a, BUDGET, 0)
    eB = hosts.make_envelope(c.run_id, 1, "ddsketch", b, BUDGET, 0)

    print("(Faults are simulated: hosts are objects in one process, and a lost reply is the")
    print(" same envelope submitted twice. DESIGN.md Sections 4.3 and 8.1)")
    print()
    print("a) Host B's reply is lost, so Host B resends the identical summary:")
    print("     expected (DESIGN.md 5.2): ALREADY_ACCEPTED, Host B counted once")
    first, again = c.submit(eA), [c.submit(eB), c.submit(eB.resend())]
    c.close()
    ans = c.answer(Q)
    print(f"     submits: A {first}, B {again[0]}, B resend {again[1]}")
    print(f"     requests counted: {ans.requests_covered:,} (1,001,000 expected, Host B counted once)")
    print(f"     fleet p99 {ms(ans.estimate_ms)}, decision {caller.decide_page(ans, THRESHOLD_MS).decision}")

    print("b) Host B sends a DIFFERENT report after its first was accepted:")
    print("     expected (DESIGN.md 5.2): DUPLICATE_HOST, the first report stands")
    c = coord()
    c.submit(eA)
    c.submit(eB)
    altered = hosts.make_envelope(c.run_id, 1, "ddsketch", np.append(b, [900.0] * 2000), BUDGET, 0)
    o = c.submit(altered)
    c.close()
    after = c.answer(Q)
    print(f"     submit: {o} -> caller action {caller.submit_action(o)}")
    print(f"     still {after.requests_covered:,} requests, fleet p99 {ms(after.estimate_ms)}: the first report stands")

    print("c) Host B never reports before the window closes:")
    print("     expected (DESIGN.md 5.2 caller rule): INSUFFICIENT_COVERAGE, no page decision")
    c = coord()
    c.submit(eA)
    c.close()
    ans = c.answer(Q)
    d = caller.decide_page(ans, THRESHOLD_MS)
    print(f"     answer {ms(ans.estimate_ms)} from {ans.hosts_covered} of {ans.hosts_expected} hosts, "
          f"missing {ans.missing_hosts}")
    print(f"     caller decision: {d.decision} (a partial answer never decides a fleet page)")
    late = c.submit(eB)
    print(f"     Host B arrives late: {late} -> caller action {caller.submit_action(late)}")
    pause()


DEMO_OUT = ""


def run(args, label):
    shown = " ".join(args).replace(DEMO_OUT, "$OUT") if DEMO_OUT else " ".join(args)
    print(f"  $ python3 run_grid.py {shown}")
    r = subprocess.run([sys.executable, "run_grid.py"] + args, capture_output=True, text=True)
    return r


def scene5():
    header(5, "KILLED WHILE SAVING, THEN RESUMED (DESIGN.md 8.3, test T15)")
    print("Input: config/ci_grid.json, 8 small settings. The run controller saves each")
    print("setting by writing a .tmp file and renaming it, so a crash cannot leave half a result.")
    print("Expected: after the kill, 4 committed parts, one .tmp, no results.csv; the rerun")
    print("discards the .tmp, skips the 4, finishes, and matches an uninterrupted run byte for byte.")
    print("(The kill is simulated by the run's own test hook, kill_before_commit=4.)")
    print()
    global DEMO_OUT
    tmp = tempfile.mkdtemp(prefix="finals_demo_")
    DEMO_OUT = tmp
    print(f"  OUT={tmp}")
    clean, crash = os.path.join(tmp, "clean"), os.path.join(tmp, "crash")
    run(["config/ci_grid.json", "--out", clean, "--quiet"], "clean")
    r = run(["config/ci_grid.json", "--out", crash, "--fault", "kill_before_commit=4", "--quiet"], "crash")
    print(f"  exit code {r.returncode} (the process died between writing and committing setting 4)")
    out_dir = glob.glob(os.path.join(crash, "*"))[0]
    names = sorted(os.listdir(os.path.join(out_dir, "parts")))
    print(f"  parts: {sum(n.endswith('.csv') for n in names)} committed, "
          f"{sum(n.endswith('.tmp') for n in names)} .tmp; "
          f"results.csv present: {os.path.exists(os.path.join(out_dir, 'results.csv'))}")
    pause()
    r = run(["config/ci_grid.json", "--out", crash], "resume")
    for line in r.stdout.splitlines():
        if any(w in line for w in ("discarded", "skipped", "FINISHED")):
            print("   ", line[:90])
    a = open(glob.glob(os.path.join(clean, "*", "results.csv"))[0], "rb").read()
    b = open(os.path.join(out_dir, "results.csv"), "rb").read()
    rows = a.count(b"\n") - 1
    print(f"  resumed results.csv vs uninterrupted run: {'identical' if a == b else 'DIFFERENT'} ({rows} rows)")
    print(f"  output kept in {tmp}")
    print()
    print("Tests: python3 -m pytest -q")


SCENES = {1: scene1, 2: scene2, 3: scene3, 4: scene4, 5: scene5}

if __name__ == "__main__":
    args = sys.argv[1:]
    PAUSE = "--pause" in args
    chosen = [int(x) for x in args if x.isdigit()] or sorted(SCENES)
    for n in chosen:
        SCENES[n]()
    print()
