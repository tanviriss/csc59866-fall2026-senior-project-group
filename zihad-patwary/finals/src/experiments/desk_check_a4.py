"""Desk check for DESIGN.md Sections 5 to 8 (Assignment 4).

This is a throwaway prototype of the Section 7 pseudocode, not the simulator.
It checks two things before the real code is written:

  1. Coordinator.submit / close / answer: an identical resend is acknowledged
     without changing state, a conflicting resend is rejected, a report after
     close is not merged, and a doubled report would have moved the answer.
  2. The protected result save: a run killed between writing a part file and
     committing it resumes to results that are byte identical to a run that
     was never interrupted.

It is NOT test T7 or T15. Those run against the real run controller and
coordinator in Assignment 5. The grid here is a toy (8 settings, 100,000
latencies each).

Run:   python3 experiments/desk_check_a4.py
Needs: Python 3, numpy, ddsketch 3.0.1
Writes nothing in the repository except what you redirect, for example
       python3 experiments/desk_check_a4.py > evidence/desk_check_a4.txt
Temporary output goes to a fresh directory under the system temp folder.
"""

import csv
import glob
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile

import numpy as np
import ddsketch
from ddsketch import LogCollapsingLowestDenseDDSketch as CappedSketch

BYTES_PER_BIN = 16


# ---------- Section 6 helpers ----------

def nonzero_bins(sk):
    st = sk._store
    return [(st.offset + i, c) for i, c in enumerate(st.bins) if c]


def occupied_bytes(sk):
    b = nonzero_bins(sk)
    return 0 if not b else (b[-1][0] - b[0][0] + 1) * BYTES_PER_BIN


def content_digest(sk, alpha, bin_cap, request_count):
    payload = json.dumps({"a": alpha, "cap": bin_cap, "n": request_count,
                          "z": sk._zero_count,
                          "bins": [(k, round(c, 9)) for k, c in nonzero_bins(sk)]},
                         sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def make_envelope(run_id, host_id, values, alpha, bin_cap, attempt=1):
    sk = CappedSketch(relative_accuracy=alpha, bin_limit=bin_cap)
    for v in values:
        sk.add(float(v))
    n = len(values)
    return {"run_id": run_id, "host_id": host_id, "attempt": attempt,
            "method": "ddsketch", "request_count": n, "alpha": alpha,
            "bin_cap": bin_cap, "bytes_claimed": occupied_bytes(sk),
            "digest": content_digest(sk, alpha, bin_cap, n), "sketch": sk}


# ---------- Section 7.1 Coordinator ----------

class Coordinator:
    def __init__(self, run_id, expected_hosts, alpha, bin_cap, budget):
        self.run_id, self.expected = run_id, set(expected_hosts)
        self.alpha, self.bin_cap, self.budget = alpha, bin_cap, budget
        self.status = "OPEN"
        self.accepted = {}
        self.merged = CappedSketch(relative_accuracy=alpha, bin_limit=bin_cap)
        self.merged_count = 0
        self.rejected, self.late = [], []

    def _reject(self, host, code):
        self.rejected.append((host, code))
        return code

    def submit(self, env):
        h = env["host_id"]
        if env["run_id"] != self.run_id:
            return self._reject(h, "WRONG_RUN")
        if self.status == "CLOSED":
            self.late.append(h)
            return "LATE_AFTER_CLOSE"
        if h not in self.expected:
            return self._reject(h, "UNKNOWN_HOST")
        d = content_digest(env["sketch"], env["alpha"], env["bin_cap"], env["request_count"])
        if d != env["digest"]:
            return self._reject(h, "DIGEST_MISMATCH")
        if h in self.accepted:
            return "ALREADY_ACCEPTED" if self.accepted[h] == d else self._reject(h, "DUPLICATE_HOST")
        if env["alpha"] != self.alpha or env["bin_cap"] != self.bin_cap:
            return self._reject(h, "PARAMETER_MISMATCH")
        if round(env["sketch"].count) != env["request_count"]:
            return self._reject(h, "COUNT_MISMATCH")
        if occupied_bytes(env["sketch"]) > self.budget:
            return self._reject(h, "BUDGET_EXCEEDED")
        candidate = CappedSketch(relative_accuracy=self.alpha, bin_limit=self.bin_cap)
        candidate.merge(self.merged)
        candidate.merge(env["sketch"])
        self.merged, self.merged_count = candidate, self.merged_count + env["request_count"]
        self.accepted[h] = d
        return "ACCEPTED"

    def close(self):
        self.status = "CLOSED"

    def answer(self, q):
        if not 0 < q < 1:
            return {"error": "QUANTILE_OUT_OF_RANGE"}
        if not self.accepted:
            return {"error": "NO_SUMMARIES"}
        missing = sorted(self.expected - set(self.accepted))
        return {"estimate_ms": round(self.merged.get_quantile_value(q), 2),
                "hosts_covered": len(self.accepted), "hosts_expected": len(self.expected),
                "requests_covered": self.merged_count, "missing_hosts": missing,
                "complete": not missing, "status": self.status,
                "late_hosts": list(self.late), "rejected": list(self.rejected)}


def part1():
    print("== Part 1: coordinator outcomes ==")
    A = np.array([20.0] * 985_000 + [50.0] * 15_000)
    B = np.array([100.0] * 980 + [900.0] * 20)
    B_other = np.array([100.0] * 1_960 + [900.0] * 40)
    eA = make_envelope("ord", 0, A, 0.01, 512)
    eB = make_envelope("ord", 1, B, 0.01, 512)
    eB_other = make_envelope("ord", 1, B_other, 0.01, 512, attempt=3)
    print("Host A bytes", eA["bytes_claimed"], "digest", eA["digest"])
    print("Host B bytes", eB["bytes_claimed"], "digest", eB["digest"])
    print("Host B other content digest", eB_other["digest"])

    c = Coordinator("ord", [0, 1], 0.01, 512, 8192)
    for label, env in [("A attempt 1", eA), ("B attempt 1", eB),
                       ("B attempt 2, identical resend", dict(eB, attempt=2)),
                       ("B attempt 3, different content", eB_other)]:
        print(f"submit {label:32s} -> {c.submit(env)}")
    c.close()
    print("answer p99 after close:", c.answer(0.99))

    c2 = Coordinator("ord2", [0, 1], 0.01, 512, 8192)
    c2.submit(dict(eA, run_id="ord2"))
    c2.close()
    print("late B:", c2.submit(dict(eB, run_id="ord2")), "->", c2.answer(0.99))

    hA = make_envelope("c2", 0, np.array([10.0] * 900), 0.01, 512)
    hB = make_envelope("c2", 1, np.array([10.0] * 90 + [200.0] * 10), 0.01, 512)
    c3 = Coordinator("c2", [0, 1], 0.01, 512, 8192)
    print("C2 example:", c3.submit(hA), c3.submit(hB), c3.submit(dict(hB, attempt=2)),
          "->", {k: c3.answer(0.99)[k] for k in ("estimate_ms", "requests_covered")})
    raw = CappedSketch(relative_accuracy=0.01, bin_limit=512)
    for e in (hA, hB, hB):
        raw.merge(e["sketch"])
    print("C2 example without the check (B merged twice): p99",
          round(raw.get_quantile_value(0.99), 2), "count", int(raw.count))

    tampered = dict(eB, request_count=10_000)
    print("count changed, digest not:", Coordinator("ord", [0, 1], 0.01, 512, 8192).submit(tampered))
    tampered["digest"] = content_digest(eB["sketch"], 0.01, 512, 10_000)
    print("count and digest changed:", Coordinator("ord", [0, 1], 0.01, 512, 8192).submit(tampered))


# ---------- Section 7.3 protected save and resume ----------

def setting_key(s):
    return hashlib.sha256(json.dumps(s, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:10]


ROWS_PER_SETTING = 2   # toy grid: 1 method x 2 quantiles (the real design has 12)


def toy_grid():
    return [{"dataset": "synthetic", "dist": "lognormal", "N": 100_000, "H": H, "skew": 1.0,
             "budget_bytes": b, "seed": seed}
            for H in (4, 16) for b in (2048, 8192) for seed in (1, 2)]


def run_setting(s):
    vals = np.random.default_rng(s["seed"]).lognormal(math.log(20), 1.0, s["N"])
    shares = 1 / np.arange(1, s["H"] + 1) ** s["skew"]
    shares /= shares.sum()
    hosts = np.random.default_rng(s["seed"] + 1000).choice(s["H"], size=s["N"], p=shares)
    cap = s["budget_bytes"] // BYTES_PER_BIN
    g = math.exp(math.log(1e4) / cap)
    alpha = 0.01 if cap >= 461 else (g - 1) / (g + 1)
    key = setting_key(s)
    c = Coordinator(key, range(s["H"]), alpha, cap, s["budget_bytes"])
    for h in range(s["H"]):
        c.submit(make_envelope(key, h, vals[hosts == h], alpha, cap))
    c.close()
    srt = np.sort(vals)
    rows = []
    for q in (0.5, 0.99):
        a = c.answer(q)
        ex = float(srt[math.ceil(q * len(srt)) - 1])
        rows.append({"setting_key": key, **s, "method": "ddsketch", "q": q,
                     "exact_ms": round(ex, 4), "estimate_ms": a["estimate_ms"],
                     "rel_error_pct": round(abs(a["estimate_ms"] - ex) / ex * 100, 4),
                     "hosts_covered": a["hosts_covered"], "requests_covered": a["requests_covered"],
                     "complete": a["complete"]})
    return key, rows


def save_part(out_dir, key, rows, crash_before_commit):
    tmp = os.path.join(out_dir, "parts", key + ".csv.tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
        f.flush()
        os.fsync(f.fileno())
    if crash_before_commit:
        os._exit(9)
    os.replace(tmp, os.path.join(out_dir, "parts", key + ".csv"))


def run_grid(out_dir, crash_at):
    os.makedirs(os.path.join(out_dir, "parts"), exist_ok=True)
    for t in glob.glob(os.path.join(out_dir, "parts", "*.tmp")):
        os.remove(t)
        print("  discarded unfinished", os.path.basename(t))
    done = set()
    for p in sorted(glob.glob(os.path.join(out_dir, "parts", "*.csv"))):
        key = os.path.basename(p)[:-4]
        rows = list(csv.DictReader(open(p)))
        pairs = [(r["method"], r["q"]) for r in rows]
        if len(rows) == ROWS_PER_SETTING and all(r["setting_key"] == key for r in rows) \
                and len(set(pairs)) == len(pairs):
            done.add(key)
        else:
            os.replace(p, p + ".invalid")
            print("  invalid part", os.path.basename(p), "set aside and recomputed")
    for i, s in enumerate(toy_grid()):
        key = setting_key(s)
        if key in done:
            print(f"  setting {i} {key} skipped, already committed")
            continue
        _, rows = run_setting(s)
        save_part(out_dir, key, rows, crash_before_commit=(crash_at == i))
        print(f"  setting {i} {key} committed")
    parts = sorted(glob.glob(os.path.join(out_dir, "parts", "*.csv")))
    with open(os.path.join(out_dir, "results.csv"), "w") as out:
        for j, p in enumerate(parts):
            lines = open(p).read().splitlines(True)
            out.writelines(lines if j == 0 else lines[1:])


def part2():
    print("== Part 2: protected save and resume, toy grid of 8 settings ==")
    base = tempfile.mkdtemp(prefix="desk_check_a4_")
    a, b = os.path.join(base, "uninterrupted"), os.path.join(base, "interrupted")
    me = os.path.abspath(__file__)
    print("uninterrupted run:")
    subprocess.run([sys.executable, me, "grid", a], check=True)
    print("run killed after writing setting 5 but before committing it:")
    r = subprocess.run([sys.executable, me, "grid", b, "5"])
    print("  exit code", r.returncode)
    print("  files left:", sorted(os.listdir(os.path.join(b, "parts"))))
    print("resume:")
    subprocess.run([sys.executable, me, "grid", b], check=True)
    ra, rb = open(os.path.join(a, "results.csv"), "rb").read(), open(os.path.join(b, "results.csv"), "rb").read()
    rows = list(csv.DictReader(open(os.path.join(b, "results.csv"))))
    keys = [(r["setting_key"], r["method"], r["q"]) for r in rows]
    print("data rows", len(rows), "unique keys", len(set(keys)),
          "byte identical to uninterrupted:", ra == rb)
    print("damage one committed part (delete its last row), then rerun:")
    victim = sorted(glob.glob(os.path.join(b, "parts", "*.csv")))[2]
    lines = open(victim).read().splitlines(True)
    open(victim, "w").writelines(lines[:-1])
    subprocess.run([sys.executable, me, "grid", b], check=True)
    rb = open(os.path.join(b, "results.csv"), "rb").read()
    print("byte identical to uninterrupted after the repair:", ra == rb)


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    if len(sys.argv) > 1 and sys.argv[1] == "grid":
        run_grid(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)
    else:
        print("python", sys.version.split()[0], "numpy", np.__version__, "ddsketch", ddsketch.__version__)
        part1()
        part2()
