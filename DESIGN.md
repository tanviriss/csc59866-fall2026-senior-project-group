# Fair Scheduling for Shared AI Computing
 
**Author:** Tanvir Islam  
**Course:** CSC 59866  
**Selected project and option:** A02 Fair scheduling for shared AI computing; Option 1  
**Current assignment:** 4  
**Commit deadline:** November 30, 2026, at 6:30 p.m. New York time  
**Monday presentation:** November 30, 2026, at 6:30 p.m. New York time  
**Last updated:** November 29, 2026  
**Document status:** Revised
 
## Progress note
 
No new feedback was received on Assignment 3, so the earlier responses in Section 12 still apply. This week I defined the simulator's data records, who owns each fact, and what is saved, and fixed the file formats left open in Section 5. I wrote pseudocode for the start-next-jobs operation with a normal and an interrupted sequence, and explained how one decision per instant keeps the 8-GPU limit when events overlap. I analyzed four adverse scenarios and two misuse cases and planned five tests with expected results. The most important choice is to save results only after a run finishes and passes its checks, so an interrupted run leaves nothing misleading and is recovered by an identical rerun. Still unresolved: the heavy user's extra delay has no limit, and gap filling is untested. Next I will build the CSV loader and results writer and run T3.
 
## 1 Problem research and scope
 
**Problem and affected people:** Students and researchers share a cluster of GPUs, which are the processors used to train artificial intelligence (AI) models. A scheduler decides which waiting job should run next. If one user submits a large batch of jobs, smaller jobs from other users can end up waiting much longer than they actually take to run. The scheduler has to balance giving users fair access while also keeping the GPUs busy.
 
| Stakeholder | Need | Problem today |
|---|---|---|
| User with small jobs | Quick results | Has to wait behind another user's large batch |
| User with large batches | Finish many long jobs | Fairness rules may limit how many GPUs they can use |
| Cluster administrator | A fair policy that still keeps GPUs busy | Has to choose a policy without fully knowing the trade-offs |
 
**Current workflow:** First, a user submits a job and says how many GPUs it needs and roughly how long it will run. The scheduler then puts the job into a queue. When enough GPUs become available, the next job starts running. After it finishes, the results are returned to the user. The main problem happens when deciding which job should run next. Slurm, a widely used scheduler, uses first-in, first-out (FIFO) ordering by default ([SchedMD, 2019](https://slurm.schedmd.com/SLUG19/Priority_and_Fair_Trees.pdf)), which means jobs are mainly started based on when they were submitted.
 
**Scenario:** An 8-GPU cluster is shared by Ana, Ben, and Chen with equal shares. The scheduler uses strict FIFO: the oldest job must start first, no later job may jump into leftover GPUs (no backfilling), and running jobs are never paused (no preemption). The exact workload is:
 
| User | Jobs | GPUs per job | Run time per job | Submitted at |
|---|---|---|---|---|
| Ben | 20 | 4 | 6 hours | 9:00 a.m. (t = 0) |
| Ana | 1 | 1 | 30 minutes | 9:05 a.m. (t = 5 minutes) |
| Chen | 2 | 2 | 3 hours | 10:00 a.m. (t = 1 hour) |
 
Ben's jobs fill all 8 GPUs, two at a time, for 60 hours. Under strict FIFO, Ana waits 59 hours 55 minutes and Chen waits 59 hours. GPU utilization is high (97.7%), so the cluster looks efficient, but Ana and Chen are treated poorly. The problem is unfair waiting, not idle GPUs.
 
![Three users submit jobs into a first-in, first-out queue. Ben's 4-GPU jobs use all 8 GPUs while Ana's 1-GPU job waits in the queue.](workflow.png)
 
**Figure 1.** The current workflow in this example. Since Ben's batch arrived first and uses all the GPUs, Ana's 30-minute job waits about 2.5 days. This waiting problem is what my project focuses on.
 
**Evidence:**
 
- *Documented:* The National Science Foundation (NSF) AI Infrastructure Hubs program is expanding access to shared AI computing ([NSF 26-513](https://www.nsf.gov/funding/opportunities/us-national-science-foundation-state-regional-artificial)). This shows a growing need, but not that any policy is unfair.
- *Documented:* A study of Microsoft's shared GPU cluster found jobs delayed while waiting for their fair share and for enough GPUs to free up ([Jeon et al., 2019](https://www.usenix.org/conference/atc19/presentation/jeon)).
- *Observed (simulation):* The prototype in Section 9 reproduces the 59 hour 55 minute FIFO wait and measures fair-share's effect.
- *Assumed:* Job run times are known at submission, and the three workloads in this section resemble real student use.
### How I define fair GPU use
 
Fair use in this project means **each user who currently has work gets an equal share of the GPUs over time, and users who stay within their share do not wait far longer than their job sizes justify.** The scheduler distributes GPUs using these rules:
 
| Rule | What it means | Why |
|---|---|---|
| 1. Active users | A user is active at time t if they have at least one job waiting or running. Only active users are counted. | GPUs should not be reserved for a user who is away. |
| 2. Equal share | Each active user's share is S = 1 / (number of active users). With three active users, S = 1/3. | Users are in the same department and no one has a reason for higher priority. Slurm's fair-share also starts from assigned shares ([SchedMD, classic fair-share](https://slurm.schedmd.com/classic_fair_share.html)). |
| 3. Usage in GPU-hours | Usage = GPUs used × hours, including jobs still running. A 4-GPU, 6-hour job counts as 24 GPU-hours. | Counting jobs instead would treat a tiny job and a huge job as equal. |
| 4. Older usage counts less | Usage is cut in half every 24 simulated hours (a "half-life"). | A user who ran a lot last week should not be punished forever. Slurm uses the same idea through its decay half-life setting. |
| 5. Normalized usage | U = the user's decayed GPU-hours ÷ the total decayed GPU-hours of all active users. If the total is 0, every U is 0. | Puts usage and share on the same 0-to-1 scale. |
| 6. Priority | F = 2^(−U / S), Slurm's fair-share formula. The waiting job of the user with the highest F goes next; ties go to the earlier submission, then the lower job ID. | Users below their share move ahead. |
| 7. Strict order | If the chosen job does not fit in the free GPUs, it waits and no other job starts (no backfilling). FIFO follows the same rule. | Keeps the comparison fair: any difference comes from the order rule, not from gap filling. |
| 8. No pausing | A running job always finishes. | Pausing a long training job can lose its work, and pausing is outside my scope. |
 
*Worked priority example.* At t = 6 hours in the burst workload, Ben's first two jobs finish. Active users: Ana, Ben, Chen, so S = 1/3. Ben's decayed usage is 44.07 GPU-hours and the others have 0, so U(Ben) = 44.07 / 44.07 = 1 and U(Ana) = U(Chen) = 0. Priorities: F(Ana) = F(Chen) = 2^0 = 1 and F(Ben) = 2^(−1 / (1/3)) = 2^(−3) = 0.125. Ana goes first (earlier submission), then both of Chen's jobs.
 
**How I will measure whether the result is fair:**
 
- **Light and heavy users.** A user is *light* if their total GPU-hour demand in the workload is at most 1/(number of users) of the total; otherwise they are *heavy*. In the burst workload, Ben is heavy (97% of demand) and Ana and Chen are light. Users with no jobs are excluded from all fairness measures, under both policies.
- **Slowdown per job = (wait + run time) / run time.** This judges each wait against job size. Under FIFO, Ana's slowdown is 120.83.
- **Main fairness measure:** the worst slowdown among light users.
- **Heavy users' cost:** the worst slowdown among heavy users, reported but not limited. Fair-share is expected to make heavy users wait longer.
- **Jain's fairness index (secondary):** J = (x₁ + … + xₙ)² / (n × (x₁² + … + xₙ²)) over each user's average slowdown ([Jain, Chiu, and Hawe, 1984](https://arxiv.org/abs/cs/9809099)). J = 1 when all users have equal slowdown. Worked FIFO burst example: x = (120.83, 5.50, 20.67), so J = 146.99² / (3 × 15,058.4) = 0.478. Under fair-share, x = (12.83, 5.76, 2.67) and J = 0.735. The experiment showed J can be high when everyone waits equally long, so it is reported but does not decide success.
- **Cost measures:** total completion time (first submission to last finish), GPU utilization (busy GPU-hours ÷ 8 × total completion time), and each user's longest wait.
**Success target (proposed design target):** fair-share is better than FIFO if it cuts the **worst light-user slowdown by at least 50%** while increasing **total completion time by no more than 10%**.
 
**Six-week contribution:** A Python simulation, built with the SimPy event library, of one 8-GPU cluster shared by three users with equal shares. The same jobs and seeds run under strict FIFO and fair-share. Three workloads are used:
 
| Workload | Definition |
|---|---|
| Burst | The fixed table above |
| Balanced | Each user submits 10 jobs at random times between 0 and 24 hours |
| One heavy user | Ben submits 30 jobs between 0 and 2 hours; Ana and Chen submit 5 each between 0 and 24 hours |
 
In the random workloads, each job's GPU count is chosen from {1, 2, 4} and its run time from {0.5, 1, 2, 4, 6} hours. Each random workload runs with seeds 1 to 10.
 
**Semester II scope:** Keep the same question, workloads, seeds, metrics, and success target, and add one policy: fair-share with a limit on how many GPUs one user can hold at once. If the public trace fits, add it as a fourth workload.
 
**Exclusions:** This project does not include real hardware, making individual jobs run faster, scheduling across multiple clusters, billing, security, or pausing jobs that are already running.
 
## 2 Requirements and system specification
 
| ID | Required behavior and conditions | Acceptance check | Design and test reference |
|---|---|---|---|
| F1 | Load a job list with user, submit time, GPUs, and run time; reject invalid jobs with a clear message | Burst workload gives 23 accepted jobs; a job asking for 10 GPUs and a job with a negative run time are rejected | Section 5, job loader; Section 9 experiment (passed) |
| F2 | Run the same job list and seed under FIFO and fair-share | Both runs finish the same 23 burst jobs | Section 5, scheduler; Section 9 (passed) |
| F3 | Record each job's start, finish, and wait, and each user's longest wait and slowdown | Under FIFO, Ana's wait is 59 h 55 min and her slowdown is 120.83 | Section 5, results recorder; Section 9 (passed) |
| F4 | Report total completion time, GPU utilization, light and heavy users' worst slowdown, and Jain's index for each run | Burst FIFO: 63.00 h, 97.7%, Jain 0.478 | Section 5, results recorder; Section 9 (passed) |
| F5 | Give identical results for the same input, policy, and seed | Two runs produce identical results | Section 9 (passed for both policies) |
| C1 | GPUs in use never exceed 8, and a job never starts with fewer GPUs than it asked for | Jobs 2 and 3 (4 GPUs each) become ready at the same moment with 4 GPUs free; only one may start | Section 5, operation "start next jobs"; Section 9 (passed) |
| C2 | The set of finished job IDs equals the set of accepted job IDs, every accepted ID starts and finishes exactly once, and no job starts before it was submitted | With accepted IDs {A, B, C}, finishes {A, B, B} must fail, because C is missing and B repeats | Section 5, results recorder; Section 9 (passed) |
| Q1 | Fair-share cuts the worst light-user slowdown by at least 50% versus FIFO, with total completion time no more than 10% higher, on the burst and one-heavy-user workloads | Compare both runs' results on the same jobs and seeds | Proposed target; first measurement in Section 9 |
 
**Inputs and outputs:**
 
*Ordinary example (simulator output, Section 9):*
 
| Policy | Ana's wait | Chen's wait | Ben's longest wait | Worst light-user slowdown | Total completion time | GPU utilization |
|---|---|---|---|---|---|---|
| FIFO | 59.92 h | 59.00 h | 54.00 h | 120.83 | 63.00 h | 97.7% |
| Fair-share | 5.92 h | 5.00 h | 57.00 h | 12.83 | 63.00 h | 97.7% |
 
*Unsuccessful example.* Input: a job asking for 10 GPUs, or with a negative run time. Output: the job is rejected before the simulation starts, with the message "asks for 10 GPUs; cluster has 8" or "run time must be positive," and no results are produced for it.
 
**Assumptions:**
 
- Run times are known when the job is submitted. In real clusters they are estimates; I will check this later by adding random error to run times.
- All 8 GPUs are identical and on one machine, so placement does not matter.
- Both policies use strict order with no backfilling and no pausing.
- Users have equal shares, do not change behavior to game the scheduler, and jobs never fail.
- A public trace is used only if it has arrival time, duration, GPU count, and user identity for each job.
**Constraints:** Six weeks, Python with SimPy on a laptop, no real cluster, and generated job data unless a usable public trace is found.
 
## 3 Alternatives and selected solution
 
| Approach and source | Useful behavior | Limitation | Evidence or assumption |
|---|---|---|---|
| Strict FIFO, simple baseline ([SchedMD, 2019](https://slurm.schedmd.com/SLUG19/Priority_and_Fair_Trees.pdf)) | Simple, predictable, keeps GPUs busy | Light users wait behind a heavy user's batch: Ana's slowdown is 120.83 | Measured in Section 9 |
| Fair-share priority ([SchedMD, classic fair-share](https://slurm.schedmd.com/classic_fair_share.html)) | Moves users below their share ahead | Cannot help until a running job finishes, because there is no pausing; makes heavy users wait longer; no benefit when demand is balanced | Measured in Section 9 |
| Fair-share plus per-user GPU cap (Semester II) | Could keep GPUs free so small jobs start immediately | With a cap of 6 and 4-GPU jobs, Ben can use only 4 of 8 GPUs when alone | Assumed; not built |
| Finish-time fairness, Themis ([Mahajan et al., 2020](https://www.usenix.org/conference/nsdi20/presentation/mahajan)) | Designed for AI jobs; improved fairness by more than 2.25 times on a production trace | Auction design is complex and built for large clusters | Documented; reference only |
 
**Requirement-by-policy comparison** (same jobs, seeds, and checks for every policy):
 
| Requirement | Strict FIFO | Fair-share | Fair-share plus cap | Themis |
|---|---|---|---|---|
| F1 rejects invalid jobs | Pass (shared loader) | Pass (shared loader) | Not built | Not built |
| F5 same seed, same result | Pass | Pass | Not built | Not built |
| C1 never over 8 GPUs | Pass (fixture, burst, 20 random runs) | Pass (fixture, burst, 20 random runs) | Not built | Not built |
| C2 every job ID exactly once | Pass (burst, 20 random runs) | Pass (burst, 20 random runs) | Not built | Not built |
| Q1 burst workload | Baseline: worst light slowdown 120.83 | Pass: 12.83 (−89%), completion +0.0% | Not built | Not built |
| Q1 one-heavy-user workload | Baseline | Pass in 10 of 10 seeds (−65% to −96%; completion −7.3% to +7.9%) | Not built | Not built |
| Balanced workload (not the target problem) | Baseline | Pass in 2 of 10 seeds; sometimes worse | Not built | Not built |
| Heavy user's cost | Baseline | Higher: Ben's worst slowdown rose from 10.0 to 10.5 (burst) and, in one-heavy-user seed 1, from 59 to 90 | Not built | Not built |
 
**Choice and reason:** I select **fair-share priority**, compared against strict FIFO. It meets every correctness requirement and passed Q1 in all 11 uneven-demand runs, which is the problem this project targets, without exceeding the completion-time limit. Its costs are explicit: heavy users wait longer, and it gives no clear benefit when demand is balanced.
 
### Decision 1
 
**Context and requirement:** Q1 needs a policy that protects users who stay within their share, without breaking C1 and C2 or adding more than 10% to total completion time.  
**Options:** strict FIFO only; fair-share priority; fair-share plus a per-user GPU cap; Themis finish-time fairness.  
**Decision and reason:** Fair-share priority. In the experiment it cut the worst light-user slowdown by 65% to 96% in every uneven run, with completion-time changes between −7.3% and +7.9%. Its formula is documented and used by Slurm. The cap is deferred to Semester II, and Themis is too complex for six weeks.  
**Consequences:** Light users are protected; the heavy user's worst slowdown rises (for example, from 59 to 90 in one-heavy-user seed 1). Fair-share cannot help until a running job finishes. Balanced workloads gain little.  
**Status and revisit condition:** Accepted. Revisit if, with gap filling or the public trace, fair-share fails Q1 in more than 2 of 10 uneven runs, or adds more than 10% to completion time.
 
### Decision 2
 
**Context and requirement:** Q1 needs a fairness measure that tells unfair waiting apart from a user waiting behind their own jobs.  
**Options:** each user's longest wait (the earlier measure); Jain's index over all users; worst slowdown among light users, with the heavy user's cost reported separately.  
**Decision and reason:** Worst light-user slowdown. In the burst experiment, the longest-wait measure barely moved (59.92 to 57.00 hours, a 5% cut) because Ben's last job waits behind his own batch, even though Ana's wait fell from 59.92 to 5.92 hours. Jain's index over all users scored FIFO 0.935 and fair-share 0.514 in one-heavy-user seed 1, rewarding everyone waiting equally long.  
**Consequences:** The measure matches the problem, but it needs a light/heavy rule (demand at most 1/n of the total). The heavy user's cost must always be reported beside it so it is not hidden.  
**Status and revisit condition:** Accepted. Revisit if the light/heavy split changes for small changes in the workload, or if reviewers want a cost limit on heavy users.
 
## 4 Architectural design
 
![Architecture: a user supplies a policy, seed, and workload. Inside one Python process, the job loader passes accepted jobs to the SimPy event engine, which notifies the scheduler of each arrival or finish. The scheduler reads usage from the usage tracker, takes GPUs from the simulated 8-GPU cluster, and reports start times to the results recorder, which writes result files.](architecture.png)
 
**Figure 2.** The simulator's architecture: six parts running in one Python process, with the scheduler at the center deciding which jobs take GPUs.
 
**Boundary and outside participants:** The system is the simulator. Outside it are the person running it (who chooses the policy, seed, and workload) and the workload source (a CSV file, the seeded generator, or later the public trace). Nothing else connects to it.
 
**Main parts and messages:**
 
1. **Job loader** reads the job list, rejects invalid jobs (F1), and passes accepted jobs to the event engine.
2. **Event engine** (SimPy) keeps the simulated clock and fires an *arrival* event at each job's submit time and a *finish* event at start time + run time. After all events at the same instant are processed, it asks the scheduler for one decision.
3. **Scheduler** holds the waiting queue, applies the policy (FIFO or fair-share), and runs the critical operation *start next jobs* (Section 5).
4. **Usage tracker** keeps each user's decayed GPU-hours and the number of GPUs each user is running; it updates on every start and finish.
5. **Simulated cluster** keeps the free GPU count (0 to 8). Starting a job takes GPUs; a finish event returns them.
6. **Results recorder** stores each job's start and finish time, checks C1 and C2, and computes the measures in Section 1.
**Saved state:** During a run, the queue, free GPU count, usage, and job times live only in memory. The workload file and the result files are the only saved data. If a run crashes, nothing is recovered; it is rerun from the same workload and seed, which gives identical results (F5).
 
**Where parts run:** All six parts run in one Python process on my laptop. There is no network and no shared machine. The cluster's GPUs are modeled, not real.
 
**What I build, reuse, or simulate:**
 
| Build | Reuse | Simulate |
|---|---|---|
| Job loader, scheduler with both policies, usage tracker, results recorder, workload generator | SimPy event engine ([SimPy documentation](https://simpy.readthedocs.io/)); Slurm's fair-share formula | The 8 GPUs, time, job running, and the three users |
 
## 5 Component design and interfaces
 
| Component | Responsibility | Input | Output or state change |
|---|---|---|---|
| Job loader | Check and accept jobs (F1) | Rows of user, submit time, GPUs, run time | Accepted jobs; rejected jobs with a reason |
| Event engine | Keep simulated time; fire arrival and finish events | Accepted jobs; finished jobs | One scheduler call after each instant's events |
| Scheduler | Hold the queue; choose and start jobs (C1, Q1) | Event at time t; queue; free GPUs; usage | Jobs started; queue and free GPUs updated |
| Usage tracker | Keep decayed GPU-hours per user | Start or finish of a job at time t | Updated usage per user |
| Simulated cluster | Keep the free GPU count | GPUs taken or returned | Free count between 0 and 8 |
| Results recorder | Record times; check C1 and C2; compute measures (F3, F4) | Start and finish times | Results tables and files |
 
**Critical operation: start next jobs.** It decides which waiting jobs start at time t. It is linked to **C1** (never over 8 GPUs), **C2** (each job starts once, not before submission), and **Q1** (its ordering rule is what changes fairness).
 
**Input:**
 
| Field | Type and allowed values | Example |
|---|---|---|
| Caller | The event engine only, once per instant after all events at that instant | Called at t = 6.0 h |
| t | Simulated time in hours, ≥ 0 | 6.0 |
| policy | "fifo" or "fair" | "fair" |
| queue | Waiting jobs: id (integer), user (text), submit (hours ≥ 0), gpus (1 to 8), run (hours > 0) | Ana #21 (1 GPU), Chen #22 and #23 (2 GPUs each), Ben #3 to #20 (4 GPUs each) |
| free | Integer 0 to 8 | 8 |
| usage | Decayed GPU-hours per user, ≥ 0 | Ben 44.07; Ana 0; Chen 0 |
 
**Output:** a list of (job id, start time) for jobs started at t, possibly empty. Example: [(#21, 6.0), (#22, 6.0), (#23, 6.0)].
 
**State changes for each started job:** the job leaves the queue; free GPUs drop by its GPU count; the usage tracker adds its GPUs to that user's running count; a finish event is scheduled at t + run; the recorder stores the start time.
 
**Steps:** repeat while the queue is not empty: choose the job with the highest priority (FIFO: earliest submission; fair-share: highest F, then earlier submission, then lower ID). If its GPUs exceed the free count, stop. Otherwise, start it.
 
**Successful example:** At t = 6.0 h in the burst workload, free = 8, F(Ana) = F(Chen) = 1, F(Ben) = 0.125. Ana #21 starts (free 7), Chen #22 starts (free 5), Chen #23 starts (free 3). Ben #3 needs 4 GPUs but only 3 are free, so the operation stops.
 
**Unsuccessful example (job must wait):** At that same moment, Ben #3 does not start, and no other job may jump ahead of it. It starts at t = 6.5 h, when Ana's job finishes and 4 GPUs are free.
 
**Errors:**
 
| Condition | Behavior | Caller action |
|---|---|---|
| Chosen job needs more GPUs than are free | Not an error: the job waits; nothing else starts | None; the next finish event calls again |
| Queue is empty | Returns an empty list | None |
| Free count would go below 0 | Run stops with "C1 violated" | This is a program bug; fix the code and rerun |
| Unknown policy name | Run refuses to start | Use "fifo" or "fair" |
| Invalid job (for example, 10 GPUs) | Never reaches this operation; rejected by the loader | Correct the workload file |
 
**Repeated or overlapping calls:** When several events happen at the same instant (for example, two of Ben's jobs finishing at t = 6 h), the engine waits until all of them are processed and then calls the operation once, so it sees all 8 free GPUs. A job is removed from the queue before it starts, so it cannot start twice (C2).
 
**File formats (the records are defined in Section 6):**
 
| File | Columns | Example row |
|---|---|---|
| Workload CSV (input) | job_id, user, submit_h, gpus, run_h | `21,Ana,0.0833,1,0.5` |
| Rejected CSV | row, job_id, reason | `24,24,asks for 10 GPUs; cluster has 8` |
| Results CSV | run_id, job_id, user, submit_h, gpus, run_h, start_h, finish_h, wait_h, slowdown | `burst-fair-s0,21,Ana,0.0833,1,0.5,6.0,6.5,5.92,12.83` |
| Decisions CSV | run_id, t_h, active_users, share, priorities, started_ids, free_after | `burst-fair-s0,6.0,Ana;Ben;Chen,0.333,Ana=1;Ben=0.125;Chen=1,21;22;23,3` |
| Summary CSV | run_id, policy, workload, seed, total_completion_h, utilization, worst_light_slowdown, worst_heavy_slowdown, jain, c1_pass, c2_pass | `burst-fair-s0,fair,burst,0,63.00,0.977,12.83,10.50,0.735,true,true` |
 
The operation's queue holds Job records, it reads and updates the User usage and Cluster records, and each call adds one Decision record.
 
**Still being worked out:** behavior when a job fails partway, which is excluded for now.
 
## 6 Data structure design
 
| Record or structure | Fields and example values | Relationships and rules | Persistence |
|---|---|---|---|
| Job | job_id 21 (integer > 0); user "Ana" (text); submit_h 0.0833 (≥ 0); gpus 1 (1 to 8); run_h 0.5 (> 0); start_h 6.0 (empty until started); finish_h 6.5 (empty until finished) | job_id is unique in a workload. Each job belongs to one user. start_h ≥ submit_h; finish_h = start_h + run_h; start_h and finish_h are set once | Input fields: workload CSV. start_h and finish_h: memory during the run, then results CSV |
| Waiting queue | job IDs in arrival order: [3, 4, …, 20] at t = 6.0 h after the decision | Holds only accepted jobs that have arrived and not started; an ID appears at most once | Memory only |
| Cluster | total_gpus 8; free_gpus 3 | 0 ≤ free_gpus ≤ 8, and free_gpus = 8 − GPUs of all running jobs | Memory only |
| User usage | user "Ben"; decayed_gpu_h 44.07; last_update_h 6.0; running_gpus 0 | One record per user in the workload. All values ≥ 0; running_gpus = GPUs of that user's running jobs | Memory only |
| Decision | t_h 6.0; active [Ana, Ben, Chen]; share 0.333; priority {Ana 1, Ben 0.125, Chen 1}; started [21, 22, 23]; free_after 3 | One per scheduler call. Every started ID was in the queue at that moment | decisions CSV |
| Rejected job | row 24; job_id 24; reason "asks for 10 GPUs; cluster has 8" | One per rejected row. A rejected job never enters the queue | rejected CSV |
| Run summary | run_id "burst-fair-s0"; policy fair; workload burst; seed 0; total_completion_h 63.00; utilization 0.977; worst_light_slowdown 12.83; worst_heavy_slowdown 10.50; jain 0.735; c1_pass true; c2_pass true | One per run. run_id = workload-policy-seed and is unique | summary CSV |
 
**Ownership:**
 
| Fact | Owner (only writer) |
|---|---|
| Job definitions (job_id, user, submit_h, gpus, run_h) | Job loader; read-only after loading. The workload CSV is the authoritative source |
| start_h, queue membership | Scheduler |
| finish_h | Event engine's finish handler |
| free_gpus | Scheduler (takes GPUs) and finish handler (returns GPUs); nothing else |
| Usage records | Usage tracker, called by the scheduler on start and by the finish handler on finish |
| Decisions, results, summary | Results recorder. The saved results files are the authoritative record of a run |
 
**Invalid combinations:**
 
- *Prevented at load:* GPUs outside 1 to 8, run time ≤ 0, negative submit time, a missing field, or a repeated job_id. The row is rejected with a reason.
- *Prevented by the operation:* a job is started only after checking gpus ≤ free_gpus, and it is removed from the queue before it starts, so it cannot start twice.
- *Detected:* after every event, the recorder checks 0 ≤ free_gpus ≤ 8 and free_gpus + running GPUs = 8 (C1). At the end, it checks that the finished job-ID set equals the accepted set, that each ID finished exactly once, and that no start is before its submission (C2). If any check fails, the run stops and no results are saved.
**Retention and deletion:** Workload and results files are kept as the evidence for the comparison. Each run writes new files named by its run_id and refuses to overwrite an existing one. Deleting a results file removes only that run's evidence; it can be regenerated from the workload and seed. The workloads contain no personal data.
 
## 7 Algorithm design and execution
 
```text
ALGORITHM START_NEXT_JOBS(t, policy)
    # Called once per instant, after every arrival and finish at time t
    IF policy NOT IN {"fifo", "fair"}: STOP RUN with "unknown policy"
    started ← empty list
    WHILE queue is not empty:
        IF policy = "fifo":
            job ← queued job with the smallest (submit_h, job_id)
        ELSE:
            active ← users with a queued job or running_gpus > 0
            S ← 1 / size(active)
            FOR each user u in active: d[u] ← DECAYED_USAGE(u, t)
            total ← sum of d[u] over active
            FOR each user u in active:
                U ← d[u] / total IF total > 0 ELSE 0
                F[u] ← 2 ^ (−U / S)
            job ← queued job with the largest F[job.user],
                  then the smallest submit_h, then the smallest job_id
        IF job.gpus > cluster.free_gpus:
            BREAK                       # strict order: the chosen job waits; nothing jumps ahead
        # Protected step: no other event runs between these lines
        remove job.job_id from queue
        cluster.free_gpus ← cluster.free_gpus − job.gpus
        IF cluster.free_gpus < 0: STOP RUN with "C1 violated"
        job.start_h ← t
        DECAYED_USAGE(job.user, t); usage[job.user].running_gpus += job.gpus
        SCHEDULE FINISH(job) at t + job.run_h
        append job.job_id to started
    RECORD decision (t, active, S, F, started, cluster.free_gpus)
    RETURN started
 
ALGORITHM ARRIVE(job)               # at t = job.submit_h
    add job.job_id to queue
    REQUEST_DECISION(t)
 
ALGORITHM FINISH(job)               # at t = job.start_h + job.run_h
    cluster.free_gpus ← cluster.free_gpus + job.gpus
    DECAYED_USAGE(job.user, t); usage[job.user].running_gpus −= job.gpus
    job.finish_h ← t
    REQUEST_DECISION(t)
 
ALGORITHM REQUEST_DECISION(t)
    IF no decision is pending:
        pending ← true
        SCHEDULE after all other events already at time t:
            pending ← false
            START_NEXT_JOBS(t, policy)
 
ALGORITHM DECAYED_USAGE(u, t)
    k ← 0.5 ^ ((t − usage[u].last_update_h) / 24)
    usage[u].decayed_gpu_h ← usage[u].decayed_gpu_h × k
                             + usage[u].running_gpus × (24 / ln 2) × (1 − k)
    usage[u].last_update_h ← t
    RETURN usage[u].decayed_gpu_h
```
 
The protected step works because the simulator runs one event at a time in one thread, and START_NEXT_JOBS never pauses to wait. Once the scheduler checks that a job fits, no finish or arrival can run until it has taken the GPUs and removed the job from the queue.
 
**Normal sequence:**
 
![Sequence at t = 6.0 hours. The event engine returns 8 GPUs from Ben's jobs 1 and 2 and records their finish, then calls the scheduler once. The scheduler reads usage (Ana 0, Ben 44.07, Chen 0), computes priorities Ana 1, Chen 1, Ben 0.125, and takes GPUs for Ana's job 21 and Chen's jobs 22 and 23, leaving 3 free. Ben's job 3 needs 4, so the scheduler stops, updates usage, records start times, and schedules finishes at 6.5 and 9.0 hours.](sequence_normal.png)
 
**Figure 3.** One decision in the burst workload under fair-share.
 
1. At t = 6.0 h, Ben's jobs 1 and 2 finish. The finish handler returns 8 GPUs, sets Ben's running GPUs to 0, and records both finish times.
2. After both finishes are processed, the engine calls START_NEXT_JOBS once.
3. Usage is Ana 0, Ben 44.07, Chen 0, so F is Ana 1, Chen 1, Ben 0.125.
4. Ana's job 21 starts (free 7), then Chen's jobs 22 and 23 (free 5, then 3).
5. Ben's job 3 needs 4 GPUs with 3 free, so it waits. Caller-visible outcome: jobs 21 to 23 have start_h 6.0; job 3 starts at 6.5 h when Ana's job returns 1 GPU.
**Interrupted sequence:** The burst fair-share run is stopped at simulated t = 30 h (the process is killed, the laptop closes, or a check fails).
 
| Item | What happens |
|---|---|
| Failure point | t = 30 h, between decisions; Ben's jobs 1 to 8, Ana's job 21, and Chen's jobs 22 and 23 have finished |
| Surviving state | The workload CSV, unchanged. No results file for burst-fair-s0, because results are written to a temporary file and renamed only after the run finishes and passes C1 and C2. A leftover .tmp file may remain |
| Lost state | Queue, cluster, usage records, and job times, which were in memory only |
| Caller observes | An error message, or no output, and no results file for that run_id |
| Recovery | Delete any leftover .tmp file and rerun with the same workload, policy, and seed |
| Verification | The rerun's results file is byte-identical to an uninterrupted run's (same SHA-256), because the simulation uses no clock time or unseeded randomness |
 
**Overlapping activity:** In the burst workload, two of Ben's jobs finish at exactly 6.0 h. If the scheduler ran after only the first finish, it would see 4 free GPUs instead of 8 and could choose differently depending on event order. REQUEST_DECISION prevents this: the pending flag merges every request at one instant into a single decision that runs after all of that instant's events. If START_NEXT_JOBS were called twice at the same t anyway, the second call would see the started jobs already gone from the queue and free_gpus already reduced, so it could not start a job twice (C2) or exceed 8 GPUs (C1). In the C1 fixture, jobs 2 and 3 (4 GPUs each) become ready together with 4 free; the first chosen takes all 4, and the second fails the fit check and waits.
 
**Resource estimate:** Each decision scans the queue and the active users. Experiment 1 (43 runs of up to 40 jobs) took 0.11 seconds on a laptop, so this does not affect the choice for the planned workloads. For the full public trace (117,325 jobs), the scan would need to be replaced by one queue per user.
 
## 8 Failures and security
 
| Scenario | State that may survive | Expected behavior | Planned check |
|---|---|---|---|
| Invalid workload rows: 10 GPUs, negative run time, a repeated job_id, or a missing field | Workload file unchanged; rejected CSV lists each bad row | Bad rows are rejected with a reason before the run; valid jobs run normally; the caller sees how many were accepted and rejected | T4 |
| Run interrupted partway (process killed or laptop closed) | Workload file; possibly a leftover .tmp file; no results file for that run | The caller sees an error or no results; a rerun with the same inputs gives identical results | T3 (selected) |
| Heavy user's job delayed for a long time because light users keep arriving | The job stays in the queue; decision records show it was not chosen | All jobs still finish once arrivals stop; the report shows Ben's longest wait and worst slowdown; no limit yet | T5 |
| A C1 or C2 check fails because of a code bug | No results file is saved | The run stops with an error naming the failed check and the job IDs involved; the code is fixed and the run repeated | T2 |
 
**Selected adverse case for the prototype:** the interrupted run. The comparison depends on reruns being identical, and a half-finished run must never leave partial results that could be mistaken for a complete one. It will be demonstrated by adding a `--stop-at-hours 30` option that stops the burst fair-share run at simulated 30 hours, showing that no results file exists, then rerunning and showing that the results match an uninterrupted run byte for byte.
 
**Excluded conditions and consequences:** GPU hardware failures, jobs that crash partway, network loss, and run times that differ from the stated ones are not modeled. Results therefore describe an ideal cluster; real waits would be longer, and failed jobs would add usage without useful work.
 
| Possible misuse and affected asset | Response | Remaining limitation and check |
|---|---|---|
| A user submits under two names (Ben and Ben2) to get two shares. Affects the fairness of shares | Shares follow user names in the workload, so this succeeds in the simulation; the summary lists each name's demand so the split is visible | A real cluster would tie shares to accounts. Check: rerun the burst workload with Ben's jobs split across two names and compare Ana's slowdown |
| Choosing only the seeds or workloads where fair-share looks good, or editing results files. Affects the integrity of the comparison | The three workloads and seeds 1 to 10 are fixed in Section 1; every summary records the workload, policy, seed, and code version; every result can be regenerated | Files can still be edited by hand. Check: regenerate from the workload and seed and compare SHA-256 |
 
## 9 Implementation and feasibility
 
**Minimal path:**
 
| Step | What | Depends on | Status |
|---|---|---|---|
| 1 | Job loader reads the workload CSV, rejects invalid and repeated rows, and writes the rejected CSV | Nothing | Planned (generated workloads already implemented) |
| 2 | Event engine, scheduler (FIFO and fair-share), usage tracker, cluster | 1 | Implemented in the prototype |
| 3 | C1 check after every event; C2 check by job-ID sets | 2 | Implemented |
| 4 | Results writer: results, decisions, and summary CSV through a temporary file and rename; refuses to overwrite | 2, 3 | Planned |
| 5 | `--stop-at-hours` option for the interrupted-run demonstration | 4 | Planned |
| 6 | Tests T1 to T5, README.md, and a CI check | 1 to 5 | Planned |
 
The smallest useful end-to-end run is steps 1 to 4 on the burst workload: load the CSV, run FIFO and fair-share, and write both summaries.
 
**Feasibility experiment 1:**
 
- **Question:** Without pausing jobs or gap filling, does fair-share meet Q1 on the same jobs as strict FIFO, and do C1 and C2 hold?
- **Procedure:** I built a prototype ([gpu_sched.py](gpu_sched.py)) with the six parts from Section 4. I ran (1) the F1 invalid-job check, (2) the C1 fixture, (3) the burst workload under both policies, (4) the balanced and one-heavy-user workloads with seeds 1 to 10 under both policies, and (5) repeat runs for F5. [summary.py](summary.py) splits users into light and heavy.
- **Evidence:** raw output in [experiment1_results.txt](experiment1_results.txt) and [experiment1_light_vs_heavy.txt](experiment1_light_vs_heavy.txt).
| Workload | Worst light-user slowdown (FIFO → fair-share) | Total completion time change | Q1 |
|---|---|---|---|
| Burst | 120.83 → 12.83 (−89%) | +0.0% (63.00 h both) | Pass |
| One heavy user, 10 seeds | cut by 65% to 96% | −7.3% to +7.9% | Pass in 10 of 10 |
| Balanced, 10 seeds | from −102% (worse) to +62% | −3.8% to +6.5% | Pass in 2 of 10 |
 
C1 and C2 passed in every run, and repeat runs gave identical results for both policies.
 
- **Finding:** Fair-share is feasible and works for the target problem (uneven demand) without pausing or gap filling. Two things I did not expect: the longest-wait measure failed in the burst workload because Ben's last job waited 57 hours behind his own jobs, and fair-share gave no clear benefit when demand was balanced.
- **Resulting decision:** Select fair-share (Decision 1) and judge fairness by worst light-user slowdown, with the heavy user's cost reported (Decision 2). Limit the Q1 claim to uneven-demand workloads.
**Current implementation:**
 
| Part | Status |
|---|---|
| Job loader | Generated workloads implemented; CSV reading and rejected CSV planned |
| Event engine | Reused (SimPy 4.1.2) |
| Scheduler, FIFO and fair-share | Implemented as a prototype |
| Usage tracker | Implemented |
| Simulated cluster | Simulated |
| C1 and C2 checks | Implemented |
| Results, decisions, and summary files | Planned |
| Interruption option, charts, gap filling, GPU cap | Deferred |
 
**Run instructions and CI:** Run `python3 gpu_sched.py experiment1_results.txt`, then `python3 summary.py experiment1_light_vs_heavy.txt` (requires `pip install simpy`).
 
## 10 Testing and verification
 
| Test and requirement | Setup and procedure | Expected result | Status and evidence |
|---|---|---|---|
| T1 normal operation (F2, F3, F4, Q1) | Burst workload CSV (23 jobs); run FIFO and fair-share with seed 0; read both summaries | FIFO: Ana waits 59.92 h, Chen 59.00 h, total completion 63.00 h, utilization 97.7%. Fair-share: Ana 5.92 h, Chen 5.00 h, Ben's job 3 starts at 6.50 h, total completion 63.00 h, worst light slowdown 12.83 (−89%) | Planned. The same values were observed in the experiment 1 prototype |
| T2 correctness rule (C1, C2) | (a) Job 1: Ben, 4 GPUs, submitted 0 h, runs 1 h. Jobs 2 (Ana) and 3 (Chen): 4 GPUs each, submitted 0.5 h, run 1 h. Run both policies. (b) Give the C2 checker accepted IDs {1, 2, 3} and finishes {1, 2, 2} | (a) Under both policies, at most 8 GPUs in use; job 2 starts at 0.5 h and job 3 waits until 1.0 h; free + running GPUs = 8 after every event. (b) C2 fails and names job 3 as missing and job 2 as repeated | Planned. (a) was observed in experiment 1 |
| T3 adverse: interrupted run (selected) | Run burst fair-share with `--stop-at-hours 30`; then run it twice without the option and compare the SHA-256 of the two results files | The first run exits with "run stopped at t = 30.00 h" and leaves no burst-fair-s0 results file; the workload file is unchanged; the two normal runs produce byte-identical results files | Planned |
| T4 adverse: invalid input (F1) | Burst CSV plus: job 24 with 10 GPUs, job 25 with run_h −1, a second row with job_id 21, and a row missing gpus | 23 jobs accepted; 4 rejected with reasons "asks for 10 GPUs; cluster has 8", "run time must be positive", "duplicate job_id 21", and "missing field gpus"; results equal T1 | Planned |
| T5 adverse: heavy user delayed | Ben: 10 jobs, 4 GPUs, 6 h, at 0 h. Ana: one 1-GPU, 1-hour job every 30 minutes from 0.5 h to 48 h | All jobs finish under both policies. Ana's worst slowdown is lower under fair-share than FIFO; Ben's longest wait is longer under fair-share than FIFO | Planned |
 
**Baseline and comparison question:** The baseline is strict FIFO on the same workload, with the same seed and no gap filling or pausing. Question: does fair-share cut the worst light-user slowdown by at least 50% with at most 10% more total completion time?
 
**Workload and environment:** Burst (23 jobs), balanced (30 jobs per seed), and one heavy user (40 jobs per seed), with seeds 1 to 10, plus the T2, T4, and T5 files. Python 3.13 and SimPy 4.1.2 on a laptop. Each run is a fresh process, so no state carries over between runs.
 
**Measurements:** Waits and total completion time in hours, to two decimals. Slowdown has no unit. Utilization in percent = busy GPU-hours ÷ (8 × total completion time). Results are reported per user and for light and heavy users (light: demand at most 1/n of the total). Rejected jobs are counted separately and never included in waits. A run that fails C1 or C2, or is interrupted, counts as failed and produces no metrics.
 
**Actual results:** Only experiment 1 has run (Section 9). Tests T1 to T5 have not been run.
 
**Limits and next test:** The workloads are generated, run times are known in advance, and there is no gap filling. Next: build the results writer and run T3 and T4.
 
## 11 Operation maintenance and future work
 
**Startup and diagnosis:** Run the simulator with a workload, policy, and seed. A problem shows up as an error naming the failed check, a rejected-rows count larger than expected, or a missing summary file.
 
**Recovery:** Delete any leftover .tmp file and rerun with the same workload, policy, and seed; compare SHA-256 with an earlier run.
 
**One future change (draft): adding gap filling.** Scheduler: continue to a smaller job that fits instead of stopping. Interface: a new policy option. Data: decision records list skipped job IDs. Tests: a new C1 test where a small job fills a gap, and new T1 expectations.
 
| Risk | Early sign | Response or fallback |
|---|---|---|
| Results depend on generated workloads | A sample of the public trace shows a different light/heavy pattern | Add the trace sample as a fourth workload and report both |
| The queue scan is too slow for the trace | A run over 10,000 jobs takes minutes | Keep one queue per user |
| Fair-share's cost to heavy users is too high | Ben's worst slowdown more than doubles | Add a cost limit to Q1, or test a cap or aging rule |
| A SimPy update changes results | T1 results differ after an upgrade | Pin SimPy 4.1.2 and rerun T1 after any upgrade |
 
**Maintenance:** Keep each workload file and seed with its results. Rerun T1 to T4 after every code change. Record any change to the priority formula or measures in Section 12.
 
**Update and rollback, responsible design, and Semester II milestones:** *Work to come.*
 
## 12 Revision history and references
 
| Revision date | Change to my design | Reason and evidence |
|---|---|---|
| November 6, 2026 | First version: Section 1 | Assignment 1 |
| November 15, 2026 | Added fair-use rules, measures, success target, and workloads; wrote Section 2; drafted Section 3 | Feedback asked how "fair" is decided and how load is distributed |
| November 22, 2026 | Selected fair-share; changed the fairness measure; added architecture, interface, and experiment | Grading feedback on Assignments 1 and 2, and experiment 1 |
| November 29, 2026 | Added data records, file formats, pseudocode, sequences, failure and misuse cases, test plan, and risks | Assignment 4; no new feedback on Assignment 3 |
 
**Feedback response record:**
 
| Feedback received | Change made | Where |
|---|---|---|
| The workload is an example, not a documented local case | Evidence separates the published study from the simulated scenario | Section 1 evidence |
| State assumptions: strict queue, no backfilling, no preemption | Stated for both policies; made "no gap filling" a rule | Section 1 rule 7; Section 2 assumptions |
| Make the workload repeatable; list Chen's arrivals | Exact burst table; random workloads defined with seeds 1 to 10 | Section 1 |
| Priority needs explicit normalization and an active-user rule | Rules 1, 2, 5, and 6 with a worked example | Section 1 |
| C2 count check can hide a missing and a duplicate job | C2 now compares job-ID sets and requires exactly one run per ID | Section 2 |
| Jain's index needs a worked example and a stated active-user rule | Worked FIFO and fair-share examples; users with no jobs excluded; demoted to secondary after experiment | Section 1 measures; Decision 2 |
| Apply the same checks to every policy | Requirement-by-policy table | Section 3 |
| Semester II should keep the same narrow question | Same workloads, seeds, metrics, and target; only one policy added | Section 1 |
| Confirm the trace fields before using it | Checked: see open questions | Section 12 |
| Presentation: show components and trace one arrival through the priority decision | Architecture, component table, and worked t = 6 h decision | Sections 4 and 5 |
| Assignment 3: no feedback received | No change needed; earlier responses above still apply | — |
 
**Unresolved:** no real-cluster data yet; fair-share's heavy-user cost has no limit; gap filling and the GPU cap are untested.
 
| Open question | Why it matters | Next action |
|---|---|---|
| Does gap filling (backfilling) change the result for either policy? | Real schedulers often fill gaps; my results assume they do not | Add gap filling to both policies and rerun the same seeds (future change in Section 11) |
| Should the heavy user's extra delay have a limit? | Ben's worst slowdown rose from 59 to 90 in one run | Ask reviewers on Monday; consider a cost limit in Q1 |
| Can I use the public trace? | Generated jobs may not match real use | The [Philly trace README](https://github.com/msr-fiddle/philly-traces) lists `submitted_time`, `user`, and attempts with start time, end time, and GPU list, so the fields fit. Next: download a sample (the full set is 6.6 GB) and convert it |
 
**Assistance and reuse:** SimPy is reused as the event engine. I used an AI assistant (Claude) to help draft text, write the prototype, and draw the diagrams; I reviewed the code and results.
 
### References
 
- SchedMD. [Slurm priority, fairshare and fair tree](https://slurm.schedmd.com/SLUG19/Priority_and_Fair_Trees.pdf). 2019. Slurm's default FIFO ordering.
- SchedMD. [Classic fairshare algorithm](https://slurm.schedmd.com/classic_fair_share.html). Slurm documentation. Fair-share formula F = 2^(−U/S) and usage decay.
- Jeon, M., et al. [Analysis of large-scale multi-tenant GPU clusters for DNN training workloads](https://www.usenix.org/conference/atc19/presentation/jeon). USENIX ATC, 2019. Measured delays in a shared GPU cluster.
- Microsoft Research. [Philly traces](https://github.com/msr-fiddle/philly-traces). GitHub repository. Public trace from the Jeon et al. study and its fields.
- Mahajan, K., et al. [Themis: Fair and efficient GPU cluster scheduling](https://www.usenix.org/conference/nsdi20/presentation/mahajan). USENIX NSDI, 2020. Finish-time fairness for AI jobs.
- Jain, R., Chiu, D., and Hawe, W. [A quantitative measure of fairness and discrimination for resource allocation in shared computer systems](https://arxiv.org/abs/cs/9809099). DEC Technical Report, 1984. Jain's fairness index.
- SimPy developers. [SimPy documentation](https://simpy.readthedocs.io/). Discrete-event simulation library used as the event engine.
- National Science Foundation. [State and Regional AI Infrastructure Hubs (NSF 26-513)](https://www.nsf.gov/funding/opportunities/us-national-science-foundation-state-regional-artificial). 2026. Published opportunity.
 
