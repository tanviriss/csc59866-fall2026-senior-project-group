# Finals video: recording script and shot list

Due Monday, December 21, 2026, 6:00 p.m. New York time. One MP4, at most 10 minutes in total, uploaded to `finals/video/finals-demo.mp4` on the `zihad-patwary` branch, beside `DESIGN.md`. The rubric and the six part order come from the course's `ASSIGNMENT6_THE_FINALS.md` and `DESIGN_CHECKPOINTS.md`.

Target length: **9:15**. That leaves 45 seconds of room under the limit.

The narration below is a first draft built from DESIGN.md. Say it in your own words; the rubric scores "a coherent, prepared explanation in the presenter's own words." Text in [brackets] is for you to fill in.

## What is in this kit

| File | What it does |
|---|---|
| `slides.html` | Eight presentation cards that use the figures in `assets/`. Open in a browser; right arrow moves on, F goes full screen. Edit the text directly |
| `demo.sh` | Runs the prototype in `finals/src` one step at a time, pausing before each command, with fresh output folders in `/tmp` |
| `show_rows.py` | Prints the p99 rows of a `results.csv` as a readable table (standard library only) |
| `finish_video.sh` | Trims your raw recording, converts it to MP4, and refuses to finish if it is 10:00 or longer |

## Before you record (about 15 minutes)

1. `git fetch origin && git checkout zihad-patwary-demo-prep`, then activate your venv (`source .venv/bin/activate`; if you have none, follow the Setup section of README.md).
2. Rehearse the demo once with no pauses and time it: `time NOPAUSE=1 ./finals_demo_kit/demo.sh`. All five steps should finish in a few seconds. If a step prints something different from the "Expected" line above it, stop and look before recording.
3. Terminal: font size 18 or larger, a light or dark theme with strong contrast, window about 120 columns wide. Close Slack, mail and notifications (Focus mode on the Mac).
4. Browser: open `finals_demo_kit/slides.html`, press F. Fill in the AI tool box on card 4 first.
5. Recorder: QuickTime (File, New Screen Recording) or OBS. Record the whole screen with your microphone on. Do one 20 second test and play it back to check the audio.
6. Recording in separate takes per part is fine. Join them in iMovie, or record one take and trim the start and end with `finish_video.sh`.

## Shot list and timing

| Part (rubric order) | Time | On screen | Length |
|---|---|---|---|
| 1 Problem and core scope | 0:00 to 0:55 | Card 1 (5 s), then card 2 | 55 s |
| 2 Submitted design overview | 0:55 to 1:50 | Card 3, architecture figure | 55 s |
| 3 Choices, expected flow, AI tool | 1:50 to 2:50 | Card 4 | 60 s |
| 4 Running demonstration | 2:50 to 6:50 | Card 5 for 10 s, then the terminal running `demo.sh` steps 1 to 4 | 4:00 |
| 5 Observations and alignment | 6:50 to 8:15 | Terminal step 5, then card 6, then card 7 | 85 s |
| 6 Limits and continuation | 8:15 to 9:15 | Card 8 | 60 s |

Inside part 4: step 1 ordinary example 2:55 to 4:10, step 2 caller rule 4:10 to 4:55, step 3 adverse cases 4:55 to 5:40, step 4 crash and resume 5:40 to 6:50.

## Narration draft

### Part 1. Problem and core scope (0:00 to 0:55), card 1 then card 2

"Hi, I'm Zihad Patwary, and this is my CSC 59866 final: approximation first telemetry with mergeable quantile summaries. It's a slice of NSF award 2544434.

The user is an on call engineer who watches a fleet p99, the latency that 99 percent of requests beat, across all servers. Each host only sees its own requests, so the fleet number has to be assembled. A common shortcut averages each host's p99. In this example Host A served a million requests with a p99 of 50 milliseconds, and Host B served only a thousand with a p99 of 900. Averaging shows 475 milliseconds and pages someone, while the true fleet p99 is 50.

The workflow I built: each host sends a small mergeable summary, a DDSketch, and a coordinator checks, merges and answers the fleet p99 together with how much of the fleet it covers. Out of scope: a real network, real Alibaba data, which is still blocked, other sketch types, a query layer, and any claim of true hyperscale."

### Part 2. Submitted design overview (0:55 to 1:50), card 3

"Here's the architecture from my submitted design. It's one Python program with seven parts. The run controller reads a grid file and runs each setting. The data source makes latencies, and the partitioner gives each simulated host only its own share. Each host builder makes one DDSketch within its memory budget and wraps it in an envelope with a fingerprint. The coordinator checks every envelope, merges the accepted ones and answers with coverage. The exact reference sorts all the data to get the true answer, and the scorer compares the two and makes the 300 millisecond page decision. The controller saves each setting's rows with an atomic rename, so a crash can never leave a half written result."

### Part 3. Design choices, expected flow, and the AI tool (1:50 to 2:50), card 4

"The input is a grid file: how many hosts, how traffic is split, the memory budget per host, a seed, and an optional fault plan. The main actions are split, summarize, check and merge, then answer and score. The expected outcome is a fleet p99 within 1 percent at 8 KiB per host, the hosts and requests it covers, the page decision, and a saved results file.

Two decisions shaped this. First, I size DDSketch's accuracy to the memory budget, so even the 512 byte budget keeps a real error bound instead of collapsing. Second, hosts are objects in one process, which was the shortest path that still tests what a summary can represent.

[AI tool: which tool you used, that you gave it the DESIGN.md you submitted, what you asked it to implement, and what you ran and checked yourself. Keep it to two or three sentences and describe only what you actually did.]"

### Part 4. Running demonstration (2:50 to 6:50), card 5 then the terminal

Show card 5 for about 10 seconds: "Here's what I'll run, all from the code in `finals/src`." Switch to the terminal and start `./finals_demo_kit/demo.sh`. Press Enter at each pause after you have said what is about to happen.

**Step 1, ordinary example (2:55 to 4:10).** Before Enter: "The input is the two host example: one million requests on Host A, a thousand on Host B, 8 KiB per host. I expect DDSketch to land near 50 milliseconds, covering 2 of 2 hosts, with no page, and averaging to say 475 and page." After the run: point at `ACCEPTED 2` in the log ("both envelopes passed every check"), then press Enter for the table and point at the DDSketch row, 49.90 against an exact 50, 0.19 percent error, 1,001,000 requests, no page. Then the averaging row: "475, a false page, and it can't even say how many requests it covers." Close with: "This matches the trace in section 4.4 of my design exactly."

**Step 2, caller rule (4:10 to 4:55).** Before Enter: "Now Host B's report never arrives. My design says a partial answer must never decide a page." After: point at `INSUFFICIENT_COVERAGE` and `1 of 2 hosts, missing [1]`. "The number alone, 49.9, looks fine, which is exactly why coverage has to travel with it."

**Step 3, adverse cases (4:55 to 5:40).** Before Enter: "Four failures from the fault plan: a lost reply, so the host resends; a second report with different content; a dropped host; and a late host." After: point at `ALREADY_ACCEPTED` ("the resend is recognized, not double counted"), `DUPLICATE_HOST` ("the conflicting report is refused"), and `LATE_AFTER_CLOSE`. In the table, point at `15 of 16` and `complete no` on the dropped host row.

**Step 4, killed while saving (5:40 to 6:50).** Before the first Enter: "This is the scenario I chose for demonstration: the process dies while saving. First a clean run for comparison." Then: "Now the same grid, with the process killed right after setting 4's temporary file is written." After: point at exit code 9, the four `.csv` parts, the one `.tmp`, and the missing `results.csv`. "Nothing partial can be read as a result." Rerun: point at `discarded`, `skipped` and `FINISHED`. Compare: "cmp finds no difference. The resumed run is byte identical to the clean one."

If a live step fails during recording, say so plainly, then show the matching saved file in `evidence/a6_*` and label it as the saved run from Assignment 6.

### Part 5. Observations and design alignment (6:50 to 8:15), step 5 then cards 6 and 7

Run `./finals_demo_kit/demo.sh 5`. "This one is a saved result, not a live run, because it takes about 35 seconds. One small host gets 0.1 percent of the traffic at 10 times the latency, across 64 hosts. Averaging reads 11.9 percent high and pages falsely in all five seeds. DDSketch stays within 0.99 percent and makes no wrong page outside the 297 to 303 millisecond band."

Card 6: "Putting it side by side: every expected outcome from my design matched what we just saw. I found no difference in the workflow itself. The one gap is where things were measured: the full grid time and the answer speed targets were met in a Linux sandbox and in CI, but they're defined on my laptop, and I haven't timed the full grid there yet."

Card 7: "Across the full grid of 640 settings, DDSketch stayed inside its error bound in every row and under 1 percent from 8 KiB. Averaging is nearly exact when hosts are alike and badly wrong when one small host is slow, and that error shrinks as hosts are added."

### Part 6. Limits and continuation (8:15 to 9:15), card 8

"The limits: all data so far is synthetic, hosts are objects rather than machines, I tested one slowdown factor and no bursty traffic, and at the two smallest budgets the error bound is 14 and 4 percent. The main risk is that I have no real data result yet, because the Alibaba trace isn't downloaded.

For Semester II, my first step is to confirm the timing targets on my laptop, then download one Alibaba file and rerun the accuracy and page decision targets on real latencies. After that I add KLL and my own mergeable sketch, checked bin for bin against DDSketch, then bursty traffic and a simple query layer, ending with a decision guide where every recommendation links to result rows.

The takeaway: merge summaries, don't average percentiles, and always say how much of the fleet an answer covers. Thanks for watching."

## After you record

1. `./finals_demo_kit/finish_video.sh ~/Desktop/<your recording>.mov [start seconds] [end seconds]`. It writes `finals-demo.mp4` to your Desktop and stops if the result is 10:00 or longer. If the file is over 100 MB, rerun with `CRF=28` in front.
2. Watch the MP4 once from start to finish.
3. `git checkout zihad-patwary`, then `mkdir -p finals/video && cp ~/Desktop/finals-demo.mp4 finals/video/`, commit, and push that branch. Do not push this demo prep branch's kit into your submission; the course asks for only the code and the video.
4. On GitHub, open `finals/video/finals-demo.mp4` on the `zihad-patwary` branch, download it, and check that it plays.

## Notes

* The run log on screen shows the demo prep branch's commit as the code version. The simulator files in `finals/src` are identical to the submission branch; this kit only adds files outside it.
* Observed numbers on card 6 come from the saved Assignment 6 runs. The simulator is deterministic, so your take should print the same values; if anything differs, change the card to what you actually saw.
* Delete this branch once the video is submitted: `git push origin --delete zihad-patwary-demo-prep`.
