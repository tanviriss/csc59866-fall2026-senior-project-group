"""Part 1, run controller: one setting (Section 7.2) and the protected save (7.3)."""

import csv
import glob
import hashlib
import io
import itertools
import json
import os
import platform
import re
import subprocess
import sys
import time

import numpy as np
import ddsketch

from . import QUANTILES, data, hosts, partition, scorer
from .coordinator import Coordinator
from .exact import nearest_rank, package_rank

KEY_FIELDS = ("dataset", "dist", "N", "H", "skew", "budget_bytes", "seed",
              "target_p99_ms", "source", "fault_plan")
ROWS_PER_SETTING = 12
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class RunStopped(Exception):
    """RUNNER_ACTIVE, VERSION_CHANGED or DUPLICATE_SETTING: nothing was written."""

    def __init__(self, code, detail):
        super().__init__(f"{code}: {detail}")
        self.code = code


# ---------- settings ----------

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def setting_key(s):
    fields = {k: s[k] for k in KEY_FIELDS if s.get(k) not in (None, "", [])}
    return hashlib.sha256(canonical(fields).encode()).hexdigest()[:10]


def complete_setting(s):
    s = dict(s)
    if s.get("skew") not in (None, "fixture", "slow_small"):
        s["skew"] = float(s["skew"])
    s["setting_key"] = setting_key(s)
    s["bin_cap"] = hosts.bin_cap_for(s["budget_bytes"])
    s["alpha"] = hosts.alpha_for(s["budget_bytes"])
    s["expected_hosts"] = list(range(s["H"]))
    return s


def expand(grid):
    """Settings in a fixed order: explicit ones first, then the product of `vary`."""
    out = [complete_setting(s) for s in grid.get("settings", [])]
    if "vary" in grid:
        names = [n for n, _ in grid["vary"]]
        for combo in itertools.product(*[vals for _, vals in grid["vary"]]):
            out.append(complete_setting({**grid["base"], **dict(zip(names, combo))}))
    keys = [s["setting_key"] for s in out]
    if len(set(keys)) != len(keys):
        raise RunStopped("DUPLICATE_SETTING", "two settings in the grid have the same key (U1)")
    return out


# ---------- fault plan ----------

_ACTION = re.compile(r"^(drop|lose_reply|deliver_late|alter)\((.*)\)$")


def parse_fault_plan(plan):
    parsed = {"drop": set(), "lose_reply": set(), "deliver_late": set(), "alter": {}}
    for item in plan or []:
        m = _ACTION.match(item.replace(" ", ""))
        if not m:
            raise ValueError(f"bad fault plan action {item!r}")
        name, args = m.group(1), m.group(2).split(",")
        if name == "alter":
            host, fld, value = int(args[0]), args[1], int(args[2])
            if fld != "requests":
                raise ValueError("alter supports the requests field only")
            parsed["alter"][host] = value
        else:
            parsed[name].add(int(args[0]))
    return parsed


# ---------- one setting (Section 7.2) ----------

def load_setting_data(s):
    if data.is_fixture(s["dataset"]):
        parts = data.fixture_hosts(s["dataset"])
        if len(parts) != s["H"]:
            raise ValueError("fixture host count differs from H")
        ledger = {i: len(p) for i, p in enumerate(parts)}
        sorted_all = np.sort(np.concatenate(parts))
        return parts, ledger, sorted_all
    values = data.synthetic(s["dist"], s["N"], s["seed"])
    if s["skew"] == partition.SLOW_SMALL:
        # The slow host changes the data, so the threshold scaling comes after the split
        parts, ledger = partition.split(values, s["H"], s["skew"], s["seed"])
        pooled = np.concatenate(parts)
        if s.get("target_p99_ms"):
            factor = s["target_p99_ms"] / nearest_rank(np.sort(pooled), 0.99)
            parts = [p * factor for p in parts]
            pooled = pooled * factor
        return parts, ledger, np.sort(pooled)
    if s.get("target_p99_ms"):
        values = values * (s["target_p99_ms"] / nearest_rank(np.sort(values), 0.99))
    parts, ledger = partition.split(values, s["H"], s["skew"], s["seed"])
    return parts, ledger, np.sort(values)


def run_setting(s, retry_check=True, provenance=None):
    """Return (12 result rows, log lines, seconds spent in coordinator calls)."""
    prov = provenance or {"grid_hash": "", "code_version": ""}
    plan = parse_fault_plan(s.get("fault_plan"))
    parts, ledger, sorted_all = load_setting_data(s)
    exact = {q: nearest_rank(sorted_all, q) for q in QUANTILES}
    bound_ref = {q: package_rank(sorted_all, q) for q in QUANTILES}
    rows, log, coord_seconds = [], [], {}
    for method in ("ddsketch", "sample"):
        envs = {h: hosts.make_envelope(f"{s['setting_key']}:{method}", h, method, parts[h],
                                       s["budget_bytes"], s["seed"]) for h in range(s["H"])}
        alpha = s["alpha"] if method == "ddsketch" else None
        cap = s["bin_cap"] if method == "ddsketch" else None
        t0 = time.perf_counter()
        coord = Coordinator(s["setting_key"], method, s["expected_hosts"], s["budget_bytes"],
                            alpha=alpha, bin_cap=cap, retry_check=retry_check)
        outcomes = []

        def send(env, note=""):
            out = coord.submit(env)
            outcomes.append(out)
            if out != "ACCEPTED" or note:
                log.append(f"{s['setting_key']} {method} host {env.host_id} attempt {env.attempt}"
                           f"{note}: {out}")
            return out

        for h in range(s["H"]):
            if h in plan["drop"]:
                log.append(f"{s['setting_key']} {method} host {h}: dropped by fault plan")
                continue
            if h in plan["deliver_late"]:
                continue
            send(envs[h], " (reply lost)" if h in plan["lose_reply"] else "")
            last = envs[h]
            if h in plan["lose_reply"]:
                last = envs[h].resend()
                send(last, " (resend after lost reply)")
            if h in plan["alter"]:
                other = hosts.make_envelope(envs[h].run_id, h, method,
                                            np.resize(parts[h], plan["alter"][h]),
                                            s["budget_bytes"], s["seed"])
                other.attempt = last.attempt + 1
                send(other, " (different content)")
        coord.close()
        for h in sorted(plan["deliver_late"]):
            send(envs[h], " (after close)")
        answers = {q: coord.answer(q) for q in QUANTILES}
        coord_seconds[method] = time.perf_counter() - t0
        accepted_bytes = [hosts.summary_bytes(method, envs[h].summary) for h in coord.accepted]
        if method == "ddsketch" and coord.accepted:
            assert coord.merged_count == round(coord.merged.count), "U4 broken"
        log.append(f"{s['setting_key']} {method}: " + ", ".join(
            f"{k} {outcomes.count(k)}" for k in sorted(set(outcomes))))
        for q in QUANTILES:
            rows.append(scorer.summary_row(s, method, q, answers[q], exact[q], bound_ref[q],
                                           sum(accepted_bytes), max(accepted_bytes, default=0),
                                           prov))
    delivered = [parts[h] for h in range(s["H"])
                 if h not in plan["drop"] and h not in plan["deliver_late"]]
    rows += scorer.local_p99_rows(s, delivered, sorted_all, prov, QUANTILES)
    return rows, log, coord_seconds, ledger


# ---------- protected save and resume (Section 7.3) ----------

def code_version():
    """Git commit, plus a hash of uncommitted changes to the simulator code."""
    try:
        head = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
        paths = ["fleetsim", "run_grid.py"]
        diff = subprocess.run(["git", "-C", REPO, "diff", "HEAD", "--"] + paths,
                              capture_output=True, check=True).stdout
        untracked = subprocess.run(["git", "-C", REPO, "ls-files", "--others",
                                    "--exclude-standard", "--"] + paths,
                                   capture_output=True, text=True, check=True).stdout.split()
        for f in sorted(untracked):
            if f.endswith(".py"):
                diff += f.encode() + open(os.path.join(REPO, f), "rb").read()
    except (OSError, subprocess.CalledProcessError):
        return "unversioned"
    if diff:
        return head[:12] + "-dirty-" + hashlib.sha256(diff).hexdigest()[:8]
    return head[:12]


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _part_is_valid(path, key):
    try:
        with open(path, newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != scorer.FIELDS:
                return False
            rows = list(reader)
    except (OSError, csv.Error, UnicodeDecodeError):
        return False
    pairs = [(r["method"], r["q"]) for r in rows]
    return (len(rows) == ROWS_PER_SETTING and all(r["setting_key"] == key for r in rows)
            and len(set(pairs)) == len(pairs))


def _rows_to_csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=scorer.FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def _fsync_dir(path):
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def save_part(out_dir, key, rows, position, kill_before_commit=None):
    parts_dir = os.path.join(out_dir, "parts")
    tmp = os.path.join(parts_dir, key + ".csv.tmp")
    final = os.path.join(parts_dir, key + ".csv")
    with open(tmp, "w", newline="") as f:
        f.write(_rows_to_csv(rows))
        f.flush()
        os.fsync(f.fileno())
    if kill_before_commit is not None and kill_before_commit == position:
        os._exit(9)                       # T15 only: die between the write and the commit
    os.replace(tmp, final)                # the commit point
    _fsync_dir(parts_dir)


class RunLog:
    def __init__(self, path, echo=True):
        self.path, self.echo = path, echo

    def __call__(self, line):
        stamped = time.strftime("%Y-%m-%dT%H:%M:%S") + " " + line
        with open(self.path, "a") as f:
            f.write(stamped + "\n")
            f.flush()
        if self.echo:
            print(line, flush=True)


def grid_hash_of(grid):
    return hashlib.sha256(canonical(grid).encode()).hexdigest()[:10]


def run_grid(grid_path, out_root="out", kill_before_commit=None, version=None,
             echo=True, retry_check=True):
    with open(grid_path) as f:
        grid = json.load(f)
    ghash = grid_hash_of(grid)
    ver = version or code_version()
    out_dir = os.path.join(out_root, ghash)
    os.makedirs(os.path.join(out_dir, "parts"), exist_ok=True)
    log = RunLog(os.path.join(out_dir, "run_log.txt"), echo)

    pid_path = os.path.join(out_dir, "runner.pid")
    if os.path.exists(pid_path):
        try:
            other = int(open(pid_path).read().strip() or 0)
        except ValueError:
            other = 0
        if other and other != os.getpid() and _alive(other):
            raise RunStopped("RUNNER_ACTIVE", f"process {other} named in {pid_path} is running")
    lock_path = os.path.join(out_dir, "grid.lock")
    if os.path.exists(lock_path):
        lock = json.load(open(lock_path))
        if (lock["grid_hash"], lock["code_version"]) != (ghash, ver):
            raise RunStopped("VERSION_CHANGED",
                             f"{out_dir} holds results from code {lock['code_version']}, "
                             f"this code is {ver}")
    settings = expand(grid)           # U1 checked before anything is written
    with open(pid_path, "w") as f:
        f.write(str(os.getpid()))
    if not os.path.exists(lock_path):
        with open(lock_path, "w") as f:
            f.write(canonical({"grid_hash": ghash, "code_version": ver}) + "\n")
    log(f"STARTED grid {ghash} ({os.path.basename(grid_path)}, {len(settings)} settings) "
        f"code {ver} python {platform.python_version()} numpy {np.__version__} "
        f"ddsketch {ddsketch.__version__} on {platform.system()} {platform.machine()}")

    for tmp in sorted(glob.glob(os.path.join(out_dir, "parts", "*.tmp"))):
        os.remove(tmp)
        log(f"discarded {os.path.basename(tmp)} (unfinished save)")
    done = set()
    for p in sorted(glob.glob(os.path.join(out_dir, "parts", "*.csv"))):
        key = os.path.basename(p)[:-4]
        if _part_is_valid(p, key):
            done.add(key)
        else:
            os.replace(p, p + ".invalid")
            log(f"invalid part {os.path.basename(p)}, set aside and recomputed")

    prov = {"grid_hash": ghash, "code_version": ver}
    timing_path = os.path.join(out_dir, "timing.csv")
    if not os.path.exists(timing_path):
        with open(timing_path, "w") as f:
            f.write("setting_key,setting_seconds,ddsketch_coordinator_seconds,"
                    "sample_coordinator_seconds\n")
    for position, s in enumerate(settings):
        if s["setting_key"] in done:
            log(f"setting {position} {s['setting_key']} skipped, already committed")
            continue
        t0 = time.perf_counter()
        rows, lines, coord_s, _ = run_setting(s, retry_check=retry_check, provenance=prov)
        for line in lines:
            log("  " + line)
        save_part(out_dir, s["setting_key"], rows, position, kill_before_commit)
        secs = time.perf_counter() - t0
        with open(timing_path, "a") as f:
            f.write(f"{s['setting_key']},{secs:.3f},{coord_s['ddsketch']:.4f},"
                    f"{coord_s['sample']:.4f}\n")
        log(f"setting {position} {s['setting_key']} committed ({secs:.1f} s)")

    all_rows = []
    for p in sorted(glob.glob(os.path.join(out_dir, "parts", "*.csv"))):
        with open(p, newline="") as f:
            all_rows.extend(csv.DictReader(f))
    all_rows.sort(key=lambda r: (r["setting_key"], r["method"], float(r["q"])))
    tmp = os.path.join(out_dir, "results.csv.tmp")
    with open(tmp, "w", newline="") as f:
        f.write(_rows_to_csv(all_rows))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, os.path.join(out_dir, "results.csv"))
    log(f"FINISHED {len(all_rows)} rows from {len(all_rows) // ROWS_PER_SETTING} parts")
    os.remove(pid_path)
    return out_dir


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Run (or resume) a grid of settings.")
    ap.add_argument("grid", help="grid JSON file, for example config/threshold_grid.json")
    ap.add_argument("--out", default="out", help="output root (default out/)")
    ap.add_argument("--fault", default=None,
                    help="kill_before_commit=K exits after writing setting K's temporary file")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    kill = None
    if a.fault:
        m = re.match(r"^kill_before_commit=(\d+)$", a.fault)
        if not m:
            ap.error("--fault takes kill_before_commit=K")
        kill = int(m.group(1))
    try:
        out_dir = run_grid(a.grid, a.out, kill_before_commit=kill, echo=not a.quiet)
    except RunStopped as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 3
    print(f"results: {os.path.join(out_dir, 'results.csv')}")
    return 0
