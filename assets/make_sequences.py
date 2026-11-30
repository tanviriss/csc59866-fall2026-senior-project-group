"""Generates assets/data_records.svg, assets/sequence_retry.svg and
assets/sequence_resume.svg (Figures 6 to 8 of DESIGN.md).

Uses the same drawing helper as make_architecture.py. Run:
  python3 assets/make_sequences.py
  rsvg-convert -w 1800 assets/data_records.svg -o assets/data_records.png
  rsvg-convert -w 1800 assets/sequence_retry.svg -o assets/sequence_retry.png
  rsvg-convert -w 1800 assets/sequence_resume.svg -o assets/sequence_resume.png
"""

from make_architecture import BUILD, EDGE, SIM, STATE, Svg, legend

LOST = "#b00020"


def data_records():
    s = Svg(1500, 800, "Figure 6. Records, how they relate, and where they live")
    # row 1
    s.cylinder(30, 70, 230, 120, "grid.json", ["committed to Git", "all settings, seeds,", "quantiles"])
    s.box(330, 70, 300, 150, "RunSetting (one per setting)",
          ["setting_key = hash of key fields:", "dataset, dist, N, H, skew,", "budget_bytes, seed, target_p99_ms,",
           "source, fault_plan"], BUILD)
    s.box(700, 70, 260, 150, "FaultPlan",
          ["drop, lose_reply, alter,", "deliver_late. The crash hook", "is a run option, not here"], SIM)
    s.cylinder(1040, 70, 420, 150, "grid.lock, runner.pid, run_log.txt",
               ["grid_hash and code_version of the run,", "the active runner, STARTED, outcomes,",
                "discarded files, FINISHED"])
    s.arrow([(260, 130), (330, 130)], "1 to many", 295, 120, size=12)
    s.arrow([(630, 145), (700, 145)], "1 to 1", 665, 135, size=12)
    # row 2
    s.box(30, 320, 260, 150, "Partition + HostLedger",
          ["one per host:", "host_id, latencies,", "request_count", "(Alibaba: HostMap)"], BUILD)
    s.box(360, 320, 300, 150, "SummaryEnvelope",
          ["run_id, host_id, attempt,", "method, request_count,", "alpha, bin_cap, digest,",
           "sketch or sample"], SIM)
    s.box(730, 320, 330, 150, "CoordinatorState (in memory)",
          ["status OPEN or CLOSED", "accepted {host_id: digest}", "merged sketch, merged_count",
           "rejected, late"], BUILD)
    s.box(1130, 320, 330, 150, "FleetAnswer",
          ["estimate_ms, coverage,", "missing_hosts, complete,", "status, alpha,",
           "lowest_uncollapsed_ms"], BUILD)
    s.arrow([(480, 220), (480, 270), (160, 270), (160, 320)], "1 setting to H partitions", 320, 262, size=12)
    s.arrow([(290, 395), (360, 395)], "1 to 1+", 325, 385, size=12)
    s.text(325, 420, ["attempts"], size=12)
    s.arrow([(660, 395), (730, 395)], "many to 1", 695, 385, size=12)
    s.text(895, 495, ["one per setting and method"], size=12)
    s.arrow([(1060, 395), (1130, 395)], "1 to 1", 1095, 385, size=12)
    s.text(1095, 420, ["per q"], size=12)
    # row 3
    s.box(730, 570, 330, 150, "ResultRow",
          ["key: setting_key, method, q", "exact, estimate, error, bound,", "page, flip, bytes, coverage,",
           "grid_hash, code_version"], BUILD)
    s.cylinder(360, 570, 300, 150, "parts/<setting_key>.csv",
               ["12 rows per setting,", "written once:", "complete or absent"])
    s.cylinder(30, 570, 260, 150, "results.csv",
               ["rebuilt from all parts,", "sorted by key,", "committed to Git"])
    s.arrow([(1295, 470), (1295, 645), (1060, 645)], "FleetAnswer + exact value", 1180, 635, size=12)
    s.arrow([(730, 645), (660, 645)], "12 to 1", 695, 635, size=12)
    s.arrow([(360, 645), (290, 645)], "many to 1", 325, 635, size=12)
    legend(s, 1130, 690, [(BUILD, "Record my code creates"), (SIM, "Simulated input or message"),
                          (STATE, "Saved on local disk")])
    s.save("data_records.svg")


class Seq:
    def __init__(self, w, h, title, lanes, top=80):
        self.s = Svg(w, h, title)
        self.x = {}
        for name, (x, label, fill) in lanes.items():
            self.x[name] = x
            self.s.box(x - 100, top, 200, 56, label[0], label[1:], fill, size=12)
            self.s.parts.append(f'<path d="M{x},{top + 56} L{x},{h - 40}" stroke="#888" '
                                f'stroke-width="1.4" stroke-dasharray="5 5"/>')

    def msg(self, a, b, y, label, dash=False, lost=False):
        xa, xb = self.x[a], self.x[b]
        if lost:
            mid = (xa + xb) / 2
            self.s.parts.append(f'<path d="M{xa},{y} L{mid},{y}" stroke="{LOST}" stroke-width="1.8" '
                                f'stroke-dasharray="6 4"/>')
            self.s.parts.append(f'<path d="M{mid - 9},{y - 9} L{mid + 9},{y + 9} M{mid - 9},{y + 9} '
                                f'L{mid + 9},{y - 9}" stroke="{LOST}" stroke-width="3"/>')
            self.s.text((xa + mid) / 2, y - 8, [label], size=12.5, color=LOST)
            return
        self.s.arrow([(xa, y), (xb + (-6 if xb > xa else 6), y)], dash=dash)
        self.s.text((xa + xb) / 2, y - 8, [label], size=12.5)

    def note(self, at, y, lines, w=250, color="#fff8d6"):
        x = self.x[at]
        h = 18 * len(lines) + 12
        self.s.parts.append(f'<rect x="{x + 12}" y="{y - 14}" width="{w}" height="{h}" rx="5" '
                            f'fill="{color}" stroke="#999"/>')
        self.s.text(x + 22, y + 4, lines, size=12, anchor="start", color="#222")

    def band(self, y0, y1, label, fill):
        self.s.parts.insert(1, f'<rect x="10" y="{y0}" width="{self.s.w - 20}" height="{y1 - y0}" '
                               f'fill="{fill}" opacity="0.45"/>')
        self.s.text(20, y0 + 18, [label], size=13, anchor="start", weight="bold", color="#333")


def sequence_retry():
    q = Seq(1500, 860, "Figure 7. Normal case and interrupted case: a lost reply and a retry",
            {"ctl": (150, ["Run controller", "part 1"], BUILD),
             "A": (430, ["Host builder 0", "Host A, simulated"], SIM),
             "B": (700, ["Host builder 1", "Host B, simulated"], SIM),
             "C": (980, ["Coordinator", "part 5"], BUILD),
             "S": (1300, ["Scorer", "part 7"], BUILD)})
    q.band(150, 420, "Normal case (ordinary example, alpha 0.01, bin cap 512)", "#eaf2fb")
    q.band(420, 610, "Interruption: the reply to Host B is lost, so Host B resends", "#fdecea")
    q.band(610, 820, "Both cases end the same way", "#eef7ec")
    q.msg("ctl", "A", 195, "build(partition 0: 1,000,000 requests)")
    q.msg("A", "C", 240, "submit(host 0, attempt 1, digest 312c07e9e5c0)")
    q.msg("C", "A", 285, "ACCEPTED", dash=True)
    q.note("C", 305, ["accepted {0: 312c07e9e5c0}", "merged_count 1,000,000"], w=230)
    q.msg("ctl", "B", 345, "build(partition 1: 1,000 requests)")
    q.msg("B", "C", 390, "submit(host 1, attempt 1, digest c7b6023ff119)")
    q.msg("C", "B", 450, "ACCEPTED (reply lost)", lost=True)
    q.note("C", 470, ["accepted {0, 1}", "merged_count 1,001,000", "saved before the reply was sent"], w=250)
    q.msg("B", "C", 545, "submit(host 1, attempt 2, same digest)")
    q.msg("C", "B", 585, "ALREADY_ACCEPTED (nothing changes)", dash=True)
    q.msg("ctl", "C", 650, "close(), then answer(q = 0.99)")
    q.note("C", 670, ["status CLOSED", "later reports: LATE_AFTER_CLOSE"], w=250)
    q.msg("C", "S", 735, "FleetAnswer 49.90 ms, 2 of 2 hosts, 1,001,000")
    q.note("S", 760, ["exact 50 ms, error 0.19 %", "no page, same as exact", "rows go to the part file"],
           w=180)
    q.s.text(20, 845, ["Without the retry check, attempt 2 would be merged again: count 1,002,000. In the "
                       "Section 2 C2 example the same mistake moves p99 from 10 ms to about 198 ms."],
             size=13, anchor="start", color="#333")
    q.s.save("sequence_retry.svg")


def sequence_resume():
    q = Seq(1500, 900, "Figure 8. Interrupted grid: killed during a save, then resumed",
            {"R": (150, ["Researcher", "runs the grid"], "#ffffff"),
             "P": (480, ["Run controller", "process 1, then 2"], BUILD),
             "W": (820, ["run_setting", "parts 2 to 7"], BUILD),
             "D": (1200, ["out_dir on disk", "parts/, grid.lock"], STATE)})
    q.band(150, 470, "Process 1: threshold grid, 25 settings, killed while saving setting 12", "#fdecea")
    q.band(470, 860, "Process 2: resume with the same grid and code version", "#eef7ec")
    q.msg("R", "P", 190, "run_grid(threshold_grid.json)")
    q.msg("P", "D", 230, "check grid.lock, create runner.pid")
    q.msg("P", "W", 275, "settings 0 to 11: run_setting(k)")
    q.msg("W", "P", 315, "12 result rows", dash=True)
    q.msg("P", "D", 355, "write k.csv.tmp, fsync, rename to k.csv")
    q.msg("P", "D", 400, "setting 12: write 12.csv.tmp, fsync ... killed", lost=True)
    q.note("D", 420, ["12 committed parts, 1 .tmp,", "no results.csv, log has no FINISHED"], w=270)
    q.msg("R", "P", 510, "run_grid(threshold_grid.json) again")
    q.msg("P", "D", 550, "grid.lock matches; old runner.pid is dead")
    q.msg("P", "D", 595, "delete 12.csv.tmp (log: discarded)")
    q.msg("P", "D", 640, "list committed parts: skip 0 to 11")
    q.msg("P", "W", 685, "settings 12 to 24: run_setting(k)")
    q.msg("P", "D", 730, "commit each part by rename")
    q.msg("P", "D", 775, "rebuild results.csv from 25 parts")
    q.note("D", 795, ["300 rows, no duplicate keys,", "same bytes as an uninterrupted run"], w=270)
    q.msg("P", "R", 830, "FINISHED", dash=True)
    q.s.save("sequence_resume.svg")


if __name__ == "__main__":
    data_records()
    sequence_retry()
    sequence_resume()
