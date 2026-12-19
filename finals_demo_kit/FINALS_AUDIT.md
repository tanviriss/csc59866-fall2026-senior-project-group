# Finals audit: dry run and rubric check (December 19, 2026)

Scope: branch `zihad-patwary` at `113cc6d` (December 17), the course site on Bitbucket at `0e02088` (December 17), the feedback recorded in DESIGN.md Section 12, and Brightspace mail in the CCNY inbox up to December 19. Nothing on `zihad-patwary` was changed. Fixes to the demo kit are on `zihad-patwary-demo-prep`.

## 1. Dry run

Environment: Linux sandbox, Python 3.13.18, the pinned ddsketch 3.0.1, numpy 2.5.5 and pytest 9.2.0 in a separate virtual environment. Everything ran from `finals/src`.

| Check | Command | Result |
|---|---|---|
| Demo, all five steps | `NOPAUSE=1 REPO=<zihad-patwary checkout> demo.sh` | Pass, about 2 seconds in total. Every step printed its expected values; the run log shows code `113cc6df532d` |
| Ordinary example | step 1 | DDSketch 49.90 ms against exact 50 ms, 2 of 2 hosts, 1,001,000 requests, no page; averaging 475 ms and pages. Same as `evidence/a6_ordinary_example` |
| Caller rule | step 2 | Host B withheld gives `INSUFFICIENT_COVERAGE`, 1 of 2 hosts; no hosts gives `NO_ANSWER` |
| Fault cases | step 3 | `ALREADY_ACCEPTED`, `DUPLICATE_HOST`, 15 of 16 hosts not complete, `LATE_AFTER_CLOSE` |
| Killed while saving | step 4 | Exit code 9, 4 parts and one `.tmp`, no results.csv; rerun discarded 1, skipped 4, finished; `cmp` found no difference (96 rows) |
| Test suite | `python -m pytest -q` | 47 passed in 9.6 s |
| Small benchmark | `bench/q4_answer_speed.py --ci` | 6 of 6 runs under 1 second |
| Full T15 demonstration | `experiments/demo_t15.py` | Hook kill and real `SIGKILL` both resumed byte identical; damaged part recomputed |
| Threshold grid reproduction | run A of the T15 script against `evidence/a6_threshold_grid/results.csv` | All 300 rows identical apart from the `code_version` column |
| Full grid reproduction | `run_grid.py config/full_grid.json` | All 7,680 rows identical to `evidence/a6_full_grid` apart from `code_version`; 14.1 minutes. See Section 4 |

## 2. Rubric used

Built from `ASSIGNMENT6_THE_FINALS.md`, `DESIGN_CHECKPOINTS.md` (Assignment 6 sections and common criteria) and `PRESENTATION_GUIDE.md`.

| Item | Points | Due | Status before fixes |
|---|---:|---|---|
| V1 Coverage of presentation and demo: final design, main choices, limitations, continuation plan, expected flow, observed results, alignment | 4 | Dec 21 | Script covered most; part 1 did not name the requirement and part 6 had no completion criteria. The AI tool explanation is blank |
| V2 Understanding of input, action, outcome through a concrete example | 2 | Dec 21 | Covered by the ordinary example |
| V3 Running prototype, readable results, expected against observed, simulated parts named | 2 | Dec 21 | Covered; simulated faults were not labeled aloud |
| V4 Six part order, own words, takeaway | 1 | Dec 21 | Covered |
| V5 Video at most 10:00 including titles | 1 | Dec 21 | First draft narration would have run about 10:20 |
| U1 `finals/src` holds the complete runnable project with dependency files and sample inputs | Required | Dec 21 | Met; verified above |
| U2 `finals/video/finals-demo.mp4` uploaded, downloads and plays | Required | Dec 21 | Not uploaded yet |
| U3 Prototype built from the submitted DESIGN.md with an AI coding tool, and the video says how | Required | Dec 21 | No record in the repo or DESIGN.md of how an AI tool was used |
| W Written Assignment 6 (60 technical, 10 feedback, 5 usability, 5 submission) | 80 | Dec 14, closed | Graded on the December 14 version; the course says not to resubmit |

## 3. Findings, ranked by what they could cost

| Rank | Finding | Rubric item | Possible cost | Fix | Status |
|---|---|---|---|---|---|
| 1 | The video is not in `finals/video/` yet | U2, V1 to V5 | All 10 video points and the required upload | Record, run `finish_video.sh`, push to `zihad-patwary`, then download it from GitHub and play it | Yours |
| 2 | Brightspace has a separate **Final Demo Video** dropbox due Mon Dec 21, 6:00 p.m. I can't see what it asks for. Your Assignment 6 dropbox entry went in at 6:44 p.m. on Dec 14, after its 6:30 deadline | Submission | Late or missing submission | Open the dropbox today. Submit what it asks for (likely the link to `finals/` on your branch and the commit) well before 6:00 | Yours |
| 3 | No record of how an AI coding tool produced `finals/src`. The folder is an exact copy of your Assignment 6 prototype; the course allows building on it, but asks you to explain the AI tool step | U3, V1 | Up to 1 coverage point, more if the grader reads it as missing | Fill in card 4 and part 3 with what you actually did, in two or three sentences | Yours |
| 4 | First draft narration ran about 10:20 | V5 | 1 point | Parts 1, 3 and 6 trimmed; narration now about 7 minutes, the full take about 9 | Fixed in kit |
| 5 | Part 1 did not state the requirement; part 6 had milestones without completion criteria, which the Assignment 6 structure asks for | V1 | 1 coverage point | Requirement line added to part 1 and card 2; completion checks added to part 6 and card 8 | Fixed in kit |
| 6 | Injected faults and the crash hook were not called simulated in the narration | V3 | Part of 1 point | One sentence each added to steps 3 and 4 | Fixed in kit |
| 7 | Running the demo from the prep branch would show that branch's commit as the code version on screen | V3 clarity | Confusion only | `demo.sh` now takes `REPO=` so it runs your `zihad-patwary` checkout; the script sets this up with a worktree | Fixed in kit |
| 8 | Speed targets Q3 and Q4 are defined on your laptop but were measured only in a sandbox and CI | V1 limitations | None if said aloud | Already stated in part 5 and card 6; milestone M0 | Covered |
| 9 | No real data result; the Alibaba trace is still not downloaded (Tanvir's November 9 request, deferred) | V1 limitations | None if said aloud | Stated as the main risk in part 6 | Covered |
| 10 | Three helper scripts in `finals/src/experiments` (`plot_feasibility.py`, `plot_full_grid.py`, `feasibility_budget.py`) expect `evidence/` or `assets/` folders and matplotlib, which `finals/src` does not have | U1 | Very low; they are not part of the core workflow | Leave as is, or I can remove or adjust them on your branch if you want | Needs your call |
| 11 | No grade or comment emails exist for Design Documents 4, 5 or 6. Brightspace showed one assignment with unread feedback on Dec 12 and 13 | Feedback, next revision | None for the video (no recap is scored) | Check Brightspace for comments on Assignments 4 and 5; if one names a design error, mention it in your limits | Yours |
| 12 | Written Assignment 6 has small stale counts: Section 9.6 and the supporting media table say 39 tests, and milestone M0's completion evidence says "39 passed" while the final count is 47. The final document check leaves the oral review box unticked | W usability | 0 to 1 point, already graded | No change now, since the course says not to resubmit; fix in Semester II | Informational |

Everything else checked out against the rubric: DESIGN.md is at the branch root with `finals/` beside it, all 47 tests pass, CI succeeded on every push since December 7 including `113cc6d`, the progress note is 139 words, and no relative link in DESIGN.md is broken. Every feedback item in Section 12 is marked resolved, or deferred with a reason and next step.

## 4. Full grid reproduction

`python run_grid.py config/full_grid.json` from `finals/src`, 640 settings, started 14:22 and finished 14:36 New York time, 14.1 minutes in one process (844 seconds of setting time), with the T15 demonstration running beside it for part of that time. All 7,680 result rows match `evidence/a6_full_grid/results.csv` field for field apart from `code_version`. So `finals/src` reproduces the Assignment 6 results exactly, and the grid again fits the 30 minute target in a sandbox. This is still not your laptop, so it does not close milestone M0.
