# Fair Scheduling for Shared AI Computing
 
**Author:** Tanvir Islam  
**Course:** CSC 59866  
**Selected project and option:** A02 Fair scheduling for shared AI computing; Option 1  
**Current assignment:** 6  
**Commit deadline:** December 14, 2026, at 6:30 p.m. New York time  
**Monday presentation:** December 14, 2026, at 6:30 p.m. New York time  
**Last updated:** December 13, 2026  
**Document status:** Final for Semester I
 
## Progress note
 
No feedback was received on Assignment 5, so the responses in Section 12 still apply. This week I finished the design. I investigated the main open problem: in T5, fair-share added 12% to total completion time. The cause is that for 40.5 hours Ben had one 4-GPU job running and Ana had two 1-GPU jobs, which left 2 GPUs that no waiting job could use. I tested gap filling on a copy of the scheduler. It did not change T5, it shortened total completion time in 16 of 21 workloads, but it made the worst light-user slowdown worse in 5. So the 12% stays as a documented limit, and fixing it is the first Semester II milestone. I also completed Section 11, added a requirement-to-evidence table, and labeled the status of each part. The simulator code and tests did not change.
 
## Contents
 
1. [Problem research and scope](#1-problem-research-and-scope)
2. [Requirements and system specification](#2-requirements-and-system-specification)
3. [Alternatives and selected solution](#3-alternatives-and-selected-solution)
4. [Architectural design](#4-architectural-design)
5. [Component design and interfaces](#5-component-design-and-interfaces)
6. [Data structure design](#6-data-structure-design)
7. [Algorithm design and execution](#7-algorithm-design-and-execution)
8. [Failures and security](#8-failures-and-security)
9. [Implementation and feasibility](#9-implementation-and-feasibility)
10. [Testing and verification](#10-testing-and-verification)
11. [Operation maintenance and future work](#11-operation-maintenance-and-future-work)
12. [Revision history and references](#12-revision-history-and-references)
 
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
- *Observed (simulation):* The simulator in Section 9 reproduces the 59 hour 55 minute FIFO wait, and the tests and benchmark in Section 10 measure fair-share's effect.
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
 
**Semester II scope:** Keep the same question, workloads, seeds, metrics, and success target. First fix the T5 completion-time cost with a reservation rule, then add gap filling and a per-user GPU limit as options, and add a public trace sample as a fourth workload (milestones in Section 11).
 
**Exclusions:** This project does not include real hardware, making individual jobs run faster, scheduling across multiple clusters, billing, security, or pausing jobs that are already running.
 
## 2 Requirements and system specification
 
| ID | Required behavior and conditions | Acceptance check | Design and test reference |
|---|---|---|---|
| F1 | Load a job list with user, submit time, GPUs, and run time; reject invalid jobs with a clear message | Burst workload gives 23 accepted jobs; a job asking for 10 GPUs and a job with a negative run time are rejected | Section 5, job loader; T4 (passed) |
| F2 | Run the same job list and seed under FIFO and fair-share | Both runs finish the same 23 burst jobs | Section 5, scheduler; T1 (passed) |
| F3 | Record each job's start, finish, and wait, and each user's longest wait and slowdown | Under FIFO, Ana's wait is 59 h 55 min and her slowdown is 120.83 | Section 5, results recorder; T1 (passed) |
| F4 | Report total completion time, GPU utilization, light and heavy users' worst slowdown, and Jain's index for each run | Burst FIFO: 63.00 h, 97.7%, Jain 0.478 | Section 5, results recorder; T1 and summary files (passed) |
| F5 | Give identical results for the same input, policy, and seed | Two runs produce identical results | T3 (passed: byte-identical files) |
| C1 | GPUs in use never exceed 8, and a job never starts with fewer GPUs than it asked for | Jobs 2 and 3 (4 GPUs each) become ready at the same moment with 4 GPUs free; only one may start | Section 5, operation "start next jobs"; T2 (passed) |
| C2 | The set of finished job IDs equals the set of accepted job IDs, every accepted ID starts and finishes exactly once, and no job starts before it was submitted | With accepted IDs {A, B, C}, finishes {A, B, B} must fail, because C is missing and B repeats | Section 5, results recorder; T2 (passed) |
| Q1 | Fair-share cuts the worst light-user slowdown by at least 50% versus FIFO, with total completion time no more than 10% higher, on the burst and one-heavy-user workloads | Compare both runs' results on the same jobs and seeds | Proposed target; measured in T1 and the Section 10 benchmark (met on 11 of 11 uneven workloads; time limit not met in adverse test T5) |
 
**Inputs and outputs:**
 
*Ordinary example (simulator output, Section 9):*
 
| Policy | Ana's wait | Chen's wait | Ben's longest wait | Worst light-user slowdown | Total completion time | GPU utilization |
|---|---|---|---|---|---|---|
| FIFO | 59.92 h | 59.00 h | 54.00 h | 120.83 | 63.00 h | 97.7% |
| Fair-share | 5.92 h | 5.00 h | 57.00 h | 12.83 | 63.00 h | 97.7% |
 
*Unsuccessful example.* Input: a job asking for 10 GPUs, or with a negative run time. Output: the job is rejected before the simulation starts, with the message "asks for 10 GPUs; cluster has 8" or "run time must be positive," it is listed in the rejected CSV, and no results are produced for it (observed in T4).
 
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
| Fair-share plus gap filling (Slurm's default backfill, [SchedMD, scheduling guide](https://slurm.schedmd.com/sched_config.html)) | A smaller job may use idle GPUs if it does not delay the chosen job | Did not change T5; made the worst light-user slowdown worse in 5 of 21 workloads | Observed in a check script ([gapfill_log.txt](evidence/gapfill_log.txt)); not in the simulator |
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
**Status and revisit condition:** Accepted. Revisit if, with reservation, gap filling, or the public trace (Semester II), fair-share fails Q1 in more than 2 of 10 uneven runs, or adds more than 10% to completion time.
 
### Decision 2
 
**Context and requirement:** Q1 needs a fairness measure that tells unfair waiting apart from a user waiting behind their own jobs.  
**Options:** each user's longest wait (the earlier measure); Jain's index over all users; worst slowdown among light users, with the heavy user's cost reported separately.  
**Decision and reason:** Worst light-user slowdown. In the burst experiment, the longest-wait measure barely moved (59.92 to 57.00 hours, a 5% cut) because Ben's last job waits behind his own batch, even though Ana's wait fell from 59.92 to 5.92 hours. Jain's index over all users scored FIFO 0.935 and fair-share 0.514 in one-heavy-user seed 1, rewarding everyone waiting equally long.  
**Consequences:** The measure matches the problem, but it needs a light/heavy rule (demand at most 1/n of the total). The heavy user's cost must always be reported beside it so it is not hidden.  
**Status and revisit condition:** Accepted. Revisit if the light/heavy split changes for small changes in the workload, or if reviewers want a cost limit on heavy users.
 
### Decision 3
 
**Context and requirement:** In T5, fair-share added 12% to total completion time, above Q1's 10% limit.  
**Options:** add gap filling now; add a reservation rule now; keep the simulator as it is, document the limit, and fix it first in Semester II.  
**Decision and reason:** Document the limit. The cause is that 2 GPUs stay free while Ben's next job needs 4 (Section 10), so no smaller job can fill them. Gap filling was tested and left T5 unchanged at 55.00 hours, and it made the worst light-user slowdown worse in 5 of 21 workloads. A reservation rule might fix T5, but it would change Ana's results and every test expectation, and it has not been tested.  
**Consequences:** Q1's time limit holds on the target workloads (burst and one heavy user) but not in T5. The 12% is reported, not hidden.  
**Status and revisit condition:** Accepted for Semester I. Revisit at Semester II milestone M1.
 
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
 
**Saved state:** During a run, the queue, free GPU count, usage, and job times live only in memory. The workload file and the four result files are the only saved data. Result files are written only after the run finishes and passes C1 and C2, each to a temporary file that is then renamed. If a run stops early, nothing is saved; it is rerun from the same workload and seed, which gives identical results (shown in T3).
 
**Where parts run:** All six parts run in one Python process ([gpu_sched.py](gpu_sched.py)) on my laptop, and the same code runs in GitHub Actions for the CI check. There is no network and no shared machine. The cluster's GPUs are modeled, not real.
 
**What I build, reuse, or simulate:**
 
| Build | Reuse | Simulate |
|---|---|---|
| Job loader, scheduler with both policies, usage tracker, results recorder and writer, workload generator, tests, benchmark | SimPy event engine ([SimPy documentation](https://simpy.readthedocs.io/)); Slurm's fair-share formula | The 8 GPUs, time, job running, and the three users |
 
**Built versus designed:** The code follows this architecture. The six parts are functions and classes in one file rather than separate modules, and the Job, Usage, and Decision records in Section 6 are Python objects during the run and CSV rows afterward.
 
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
| Free count would go below 0, or free + running GPUs ≠ 8 after any event | Run stops with "C1 violated at t = … h" and saves nothing | This is a program bug; fix the code and rerun |
| Unknown policy name | Run refuses to start ("use fifo or fair") | Use "fifo" or "fair" |
| Invalid job (for example, 10 GPUs) | Never reaches this operation; rejected by the loader | Correct the workload file |
 
**Repeated or overlapping calls:** When several events happen at the same instant (for example, two of Ben's jobs finishing at t = 6 h), the engine waits until all of them are processed and then calls the operation once, so it sees all 8 free GPUs. A job is removed from the queue before it starts, so it cannot start twice (C2).
 
**File formats (the records are defined in Section 6):**
 
| File | Columns | Example row |
|---|---|---|
| Workload CSV (input) | job_id, user, submit_h, gpus, run_h | `21,Ana,0.0833,1,0.5` ([burst.csv](workloads/burst.csv)) |
| Rejected CSV | row (data row in the workload file), job_id, reason | `24,24,asks for 10 GPUs; cluster has 8` |
| Results CSV | run_id, job_id, user, submit_h, gpus, run_h, start_h, finish_h, wait_h, slowdown | `burst-fair-s0,21,Ana,0.0833,1,0.5,6.0000,6.5000,5.92,12.83` |
| Decisions CSV | run_id, t_h, active_users, share, priorities, started_ids, free_after | `burst-fair-s0,6.0000,Ana;Ben;Chen,0.333,Ana=1.000;Ben=0.125;Chen=1.000,21;22;23,3` |
| Summary CSV | run_id, policy, workload, seed, code_version, accepted_jobs, rejected_jobs, total_completion_h, utilization, worst_light_slowdown, worst_heavy_slowdown, jain, c1_pass, c2_pass | `burst-fair-s0,fair,burst,0,ec87b530303d,23,0,63.00,0.977,12.83,10.50,0.735,true,true` |
 
The operation's queue holds Job records, it reads and updates the User usage and Cluster records, and each call adds one Decision record.
 
**Deferred:** behavior when a job fails partway. Jobs never fail in this simulator (Section 8).
 
## 6 Data structure design
 
| Record or structure | Fields and example values | Relationships and rules | Persistence |
|---|---|---|---|
| Job | job_id 21 (integer > 0); user "Ana" (text); submit_h 0.0833 (≥ 0); gpus 1 (1 to 8); run_h 0.5 (> 0); start_h 6.0 (empty until started); finish_h 6.5 (empty until finished) | job_id is unique in a workload. Each job belongs to one user. start_h ≥ submit_h; finish_h = start_h + run_h; start_h and finish_h are set once | Input fields: workload CSV. start_h and finish_h: memory during the run, then results CSV |
| Waiting queue | job IDs in arrival order: [3, 4, …, 20] at t = 6.0 h after the decision | Holds only accepted jobs that have arrived and not started; an ID appears at most once | Memory only |
| Cluster | total_gpus 8; free_gpus 3 | 0 ≤ free_gpus ≤ 8, and free_gpus = 8 − GPUs of all running jobs | Memory only |
| User usage | user "Ben"; decayed_gpu_h 44.07; last_update_h 6.0; running_gpus 0 | One record per user in the workload. All values ≥ 0; running_gpus = GPUs of that user's running jobs | Memory only |
| Decision | t_h 6.0; active [Ana, Ben, Chen]; share 0.333; priority {Ana 1, Ben 0.125, Chen 1}; started [21, 22, 23]; free_after 3 | One per scheduler call. Every started ID was in the queue at that moment | decisions CSV |
| Rejected job | row 24; job_id 24; reason "asks for 10 GPUs; cluster has 8" | One per rejected row. A rejected job never enters the queue | rejected CSV |
| Run summary | run_id "burst-fair-s0"; policy fair; workload burst; seed 0; code_version "ec87b530303d"; accepted_jobs 23; rejected_jobs 0; total_completion_h 63.00; utilization 0.977; worst_light_slowdown 12.83; worst_heavy_slowdown 10.50; jain 0.735; c1_pass true; c2_pass true | One per run. run_id = workload-policy-seed and is unique | summary CSV |
 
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
    CHECK free_gpus + GPUs of running jobs = 8, else STOP RUN with "C1 violated"
    RECORD decision (t, active, S, F, started, cluster.free_gpus)
    RETURN started
 
ALGORITHM ARRIVE(job)               # at t = job.submit_h
    add job.job_id to queue
    REQUEST_DECISION(t)
 
ALGORITHM FINISH(job)               # at t = job.start_h + job.run_h
    cluster.free_gpus ← cluster.free_gpus + job.gpus
    DECAYED_USAGE(job.user, t); usage[job.user].running_gpus −= job.gpus
    job.finish_h ← t
    CHECK free_gpus + GPUs of running jobs = 8, else STOP RUN with "C1 violated"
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
| Surviving state | The workload CSV, unchanged. No results file for burst-fair-s0, because results are written only after the run finishes and passes C1 and C2, each to a temporary file that is then renamed. A .tmp file can be left only if the program dies during that final write. Observed in T3: the output folder was never created |
| Lost state | Queue, cluster, usage records, and job times, which were in memory only |
| Caller observes | `ERROR: run stopped at t = 30.00 h; no results were saved` and exit code 2 (T3) |
| Recovery | Delete any leftover .tmp file and rerun with the same workload, policy, and seed |
| Verification | The rerun's results file is byte-identical to an uninterrupted run's (same SHA-256), because the simulation uses no clock time or unseeded randomness |
 
**Overlapping activity:** In the burst workload, two of Ben's jobs finish at exactly 6.0 h. If the scheduler ran after only the first finish, it would see 4 free GPUs instead of 8 and could choose differently depending on event order. REQUEST_DECISION prevents this: the pending flag merges every request at one instant into a single decision that runs after all of that instant's events. If START_NEXT_JOBS were called twice at the same t anyway, the second call would see the started jobs already gone from the queue and free_gpus already reduced, so it could not start a job twice (C2) or exceed 8 GPUs (C1). In the C1 fixture, jobs 2 and 3 (4 GPUs each) become ready together with 4 free; the first chosen takes all 4, and the second fails the fit check and waits.
 
**Resource estimate:** Each decision scans the queue and the active users. A run of up to 96 jobs takes about 1 to 2 ms (Section 10 benchmark), so this does not affect the choice for the planned workloads. For the full public trace (117,325 jobs), the scan would need to be replaced by one queue per user.
 
## 8 Failures and security
 
| Scenario | State that may survive | Expected behavior | Planned check |
|---|---|---|---|
| Invalid workload rows: 10 GPUs, negative run time, a repeated job_id, or a missing field | Workload file unchanged; rejected CSV lists each bad row | Bad rows are rejected with a reason before the run; valid jobs run normally; the caller sees how many were accepted and rejected | T4 (passed) |
| Run interrupted partway (process killed or laptop closed) | Workload file; no results file for that run | The caller sees an error and exit code 2; a rerun with the same inputs gives identical results | T3 (selected, passed) |
| Heavy user's job delayed for a long time because light users keep arriving | The job stays in the queue; decision records show it was not chosen | All jobs still finish once arrivals stop; the report shows Ben's longest wait and worst slowdown; no limit yet | T5 (passed; Ben's longest wait 24 → 49 h) |
| A C1 or C2 check fails because of a code bug | No results file is saved | The run stops with an error naming the failed check and the job IDs involved; the code is fixed and the run repeated | T2 (passed) |
 
**Selected adverse case for the prototype:** the interrupted run. The comparison depends on reruns being identical, and a half-finished run must never leave partial results that could be mistaken for a complete one. It is demonstrated with the `--stop-at-hours 30` option: the stopped run saved nothing, and the reruns matched the uninterrupted run byte for byte (T3, [t3_interrupted_log.txt](evidence/t3_interrupted_log.txt)).
 
**Excluded conditions and consequences:** GPU hardware failures, jobs that crash partway, network loss, and run times that differ from the stated ones are not modeled. Results therefore describe an ideal cluster; real waits would be longer, and failed jobs would add usage without useful work.
 
| Possible misuse and affected asset | Response | Remaining limitation and check |
|---|---|---|
| A user submits under two names (Ben and Ben2) to get two shares. Affects the fairness of shares | Shares follow user names in the workload, so this succeeds in the simulation; the summary lists each name's demand so the split is visible | A real cluster would tie shares to accounts. Check: rerun the burst workload with Ben's jobs split across two names and compare Ana's slowdown |
| Choosing only the seeds or workloads where fair-share looks good, or editing results files. Affects the integrity of the comparison | The three workloads and seeds 1 to 10 are fixed in Section 1; every summary records the workload, policy, seed, and code version; every result can be regenerated | Files can still be edited by hand. Check: regenerate from the workload and seed and compare SHA-256 |
 
## 9 Implementation and feasibility
 
**Minimal path (working):** `workloads/burst.csv` → job loader → simulation under FIFO or fair-share → C1 and C2 checks → four saved CSV files → summary printed. This supports requirements F1 to F5, C1, C2, and Q1, and it is the path tests T1 to T4 exercise.
 
```bash
pip install -r requirements.txt
python3 gpu_sched.py run --workload workloads/burst.csv --policy fair --seed 0 --out evidence/runs
```
 
Output of that run ([t1_normal_log.txt](evidence/t1_normal_log.txt)):
 
```text
burst-fair-s0: 23 jobs accepted, 0 rejected
  total completion 63.00 h, utilization 97.7%, worst light slowdown 12.83, worst heavy slowdown 10.50
  Ana   longest wait   5.92 h, max slowdown  12.83
  Ben   longest wait  57.00 h, max slowdown  10.50
  Chen  longest wait   5.00 h, max slowdown   2.67
  saved evidence/runs/burst-fair-s0_summary.csv
```
 
| Step | What | Depends on | Status |
|---|---|---|---|
| 1 | Job loader: reads the workload CSV; rejects invalid, incomplete, and repeated rows with reasons | Nothing | Built |
| 2 | Event engine, scheduler (FIFO and fair-share), usage tracker, cluster | 1 | Built (event engine reused from SimPy) |
| 3 | C1 check after every start, finish, and decision; C2 check by job-ID sets | 2 | Built |
| 4 | Results writer: results, decisions, rejected, and summary CSV files, each written to a temporary file and renamed, after the checks pass; refuses to overwrite | 2, 3 | Built |
| 5 | `--stop-at-hours` option for the interrupted-run demonstration | 4 | Built |
| 6 | Tests T1 to T5 ([test_gpu_sched.py](test_gpu_sched.py)), benchmark ([bench.py](bench.py)), [README.md](README.md), CI workflow | 1 to 5 | Built |
 
**Current implementation:**
 
| Part | Status |
|---|---|
| Job loader, scheduler with FIFO and fair-share, usage tracker, results recorder, results writer, workload generator | Implemented and observed in tests ([gpu_sched.py](gpu_sched.py)) |
| Event engine | Reused: SimPy 4.1.2 |
| 8-GPU cluster, users, time, and job running | Simulated |
| Workloads | Generated ([workloads/](workloads/)); the public trace is not used yet |
| Charts | Deferred: results are tables only |
| Gap filling | Tested in a check script only ([gapfill_check.py](gapfill_check.py)); deferred to Semester II (M2) |
| Reservation rule, per-user GPU cap | Proposed; deferred to Semester II (M1, M5) |
| Public trace sample | Blocked: the full trace is 6.6 GB; a smaller sample still has to be extracted (M3) |
 
**Run instructions and CI:** Setup, run, test, and recovery commands are in [README.md](README.md). To reproduce every result in this document from a fresh copy:
 
```bash
git clone https://github.com/tanviriss/csc59866-fall2026-senior-project-group.git
cd csc59866-fall2026-senior-project-group
git checkout tanvir-islam
pip install -r requirements.txt
python3 -m unittest -v      # T1 to T5
python3 bench.py out.csv    # benchmark, FIFO baseline vs fair-share
python3 analyze_t5.py       # idle GPU-hours in T5
python3 gapfill_check.py    # gap-filling check
```
 
 The CI workflow ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs on every push to this branch: it installs `requirements.txt` on Python 3.12, runs `python -m unittest -v` (tests T1 to T5), and runs `python bench.py ci_benchmark.csv`.
 
| CI record | Value |
|---|---|
| Commit | `36fb6d7` |
| Run | [CI run #1 on branch tanvir-islam](https://github.com/tanviriss/csc59866-fall2026-senior-project-group/actions/workflows/ci.yml?query=branch%3Atanvir-islam) |
| Result | **Success** in 10 s: all 6 tests passed and the benchmark completed. One warning: GitHub reported that the checkout and setup-python actions target Node.js 20, which is deprecated; this does not affect the tests |
| Local run of the same steps | 6 tests passed in 0.35 s ([tests_log.txt](evidence/tests_log.txt)) |
| Changes since this run | Assignment 6 added [gapfill_check.py](gapfill_check.py) and its log and changed documentation. gpu_sched.py, the tests, and the CI workflow are unchanged (code version `ec87b530303d`) |
 
**Feasibility experiment 1:**
 
- **Question:** Without pausing jobs or gap filling, does fair-share meet Q1 on the same jobs as strict FIFO, and do C1 and C2 hold?
- **Procedure:** On November 22, I built a first prototype with the six parts from Section 4 and ran the F1 check, the C1 fixture, the burst workload, and the balanced and one-heavy-user workloads with seeds 1 to 10 under both policies.
- **Evidence:** raw output in [experiment1_results.txt](experiment1_results.txt) and [experiment1_light_vs_heavy.txt](experiment1_light_vs_heavy.txt). The finished simulator reproduces the same numbers in the benchmark (Section 10).
- **Finding:** Fair-share works for the target problem (uneven demand) without pausing or gap filling. The longest-wait measure failed in the burst workload because Ben's last job waited 57 hours behind his own jobs, and fair-share gave no clear benefit when demand was balanced.
- **Resulting decision:** Select fair-share (Decision 1) and judge fairness by worst light-user slowdown, with the heavy user's cost reported (Decision 2).
 
## 10 Testing and verification
 
All tests are in [test_gpu_sched.py](test_gpu_sched.py) and ran on code version `ec87b530303d` (the first 12 characters of the SHA-256 of gpu_sched.py, also recorded in every summary file). Full output: [tests_log.txt](evidence/tests_log.txt).
 
| Test and requirement | Setup and procedure | Expected result | Status and evidence |
|---|---|---|---|
| T1 normal operation (F2, F3, F4, Q1) | `workloads/burst.csv` (23 jobs); run FIFO and fair-share with seed 0 | FIFO: Ana waits 59.92 h, Chen 59.00 h, total completion 63.00 h, utilization 97.7%. Fair-share: Ana 5.92 h, Chen 5.00 h, Ben's job 3 starts at 6.50 h, total completion 63.00 h, worst light slowdown 12.83 (−89%) | **Passed.** Observed exactly as expected. [t1_normal_log.txt](evidence/t1_normal_log.txt), [runs/](evidence/runs/) |
| T2 correctness rule (C1, C2) | (a) Job 1: Ben, 4 GPUs, 0 h, 1 h. Jobs 2 (Ana) and 3 (Chen): 4 GPUs, 0.5 h, 1 h. Both policies. (b) C2 checker given accepted {1, 2, 3} and finishes {1, 2, 2} | (a) At most 8 GPUs in use; job 2 starts at 0.5 h, job 3 at 1.0 h; free + running = 8 after every event. (b) C2 fails, naming job 3 as missing and job 2 as repeated | **Passed.** (b) reported "finish: missing job 3" and "finish: repeated job 2" |
| T3 adverse: interrupted run (selected) | Run burst fair-share with `--stop-at-hours 30`; then run it twice normally and compare SHA-256 | Exit with "run stopped at t = 30.00 h" and no results file; workload unchanged; the two normal runs byte-identical | **Passed.** See below. [t3_interrupted_log.txt](evidence/t3_interrupted_log.txt) |
| T4 adverse: invalid input (F1) | Burst CSV plus: job 24 with 10 GPUs, job 25 with run_h −1, a second job 21, and a row missing gpus | 23 accepted; 4 rejected with reasons; results equal T1 | **Passed.** Rows 24 to 27 rejected: "asks for 10 GPUs; cluster has 8", "run time must be positive", "duplicate job_id 21", "missing field gpus"; Ana's wait 5.92 h, total 63.00 h |
| T5 adverse: heavy user delayed | Ben: 10 jobs, 4 GPUs, 6 h, at 0 h. Ana: one 1-GPU, 1-hour job every 30 minutes from 0.5 h to 48 h (96 jobs) | All jobs finish; Ana's worst slowdown lower under fair-share; Ben's longest wait longer under fair-share | **Passed.** Ana's worst slowdown 30.50 → 6.50; Ben's longest wait 24.00 → 49.00 h. Also observed: total completion 49.00 → 55.00 h (+12%) |
 
**Selected adverse test (T3) in detail:**
 
| Item | Observation |
|---|---|
| Caller-visible outcome | `ERROR: run stopped at t = 30.00 h; no results were saved`, exit code 2 |
| Saved state | The output folder was never created: no results file and no .tmp file. The workload's SHA-256 was the same before and after (`9d3bfda4…`) |
| Recovery | Rerunning the same command succeeded (exit code 0) |
| Evidence that recovery is exact | Both reruns and the T1 run produced identical files: results `2a9c1127…`, decisions `c1766f61…`, summary `4344470b…` |
 
**Code revisions made while building and testing:**
 
| Problem found | Revision |
|---|---|
| The first loader did not detect a repeated job_id, so the second job 21 would have run twice and broken C2 | Added a duplicate check in `validate()` (T4 covers it) |
| The first draft reported rejected rows by their position among parsed jobs, not their row in the file | Reported rows now use the CSV row number (T4 checks rows 24 to 27) |
| C1 was only checked when a job started | It is now also checked after every finish and every decision, as free + running GPUs = 8 |
| Results did not say which code made them | Every summary records the code version |
 
No required behavior failed, so no recovery plan is needed for a failed test. The cost observed in T5 is handled under limits below.
 
**Baseline and comparison question:** The baseline is strict FIFO on the same workload file, with the same checks and no gap filling or pausing. Question: does fair-share cut the worst light-user slowdown by at least 50% with at most 10% more total completion time?
 
**Benchmark (actual measurement):** [bench.py](bench.py) ran both policies on all 21 workload files. Raw data: [benchmark.csv](evidence/benchmark.csv) and [benchmark_log.txt](evidence/benchmark_log.txt).
 
| Workload | Worst light-user slowdown, FIFO → fair-share | Total completion time, FIFO → fair-share | Q1 (target: ≥ 50% cut, ≤ +10% time) |
|---|---|---|---|
| Burst (23 jobs) | 120.83 → 12.83 (−89%) | 63.00 → 63.00 h (+0.0%) | Pass |
| One heavy user (40 jobs, seeds 1 to 10) | cut by 65% to 96% | −7.3% to +7.9% | Pass in 10 of 10 |
| Balanced (30 jobs, seeds 1 to 10) | from 102% worse to 62% better | −3.8% to +6.5% | Pass in 2 of 10 |
 
Simulation speed: median 1.02 ms per run (maximum 1.58 ms), median of 5 repeats per run.
 
**Workload and environment:** The 21 files in `workloads/`. Python 3.13.18 and SimPy 4.1.2 on Linux x86_64 with 2 CPUs; CI uses Python 3.12 on GitHub's Ubuntu runner. Each run starts from a fresh simulator state.
 
**Measurements:** Slowdown = (wait + run time) ÷ run time, no unit. Waits and total completion time in simulated hours. Utilization in percent. Speed in milliseconds of real time per run, which measures only how fast the simulator is, not the cluster. Light users have demand at most 1/n of the total.
 
**Unsuccessful outcomes:** 0 of 42 runs failed C1 or C2. No generated job was rejected. Fair-share failed Q1 in 8 of 10 balanced runs. In T5 it increased total completion time by 12%, above the 10% limit.
 
**Actual results:** Fair-share meets Q1 in all 11 uneven-demand workloads, which is the problem this project targets. It does not reliably help when demand is balanced, and the heavy user always pays: Ben's longest wait doubled in T5.
 
**The T5 problem and what was done about it:**
 
| Question | Finding | Evidence |
|---|---|---|
| Where does the extra 12% come from? | Fair-share left 84 GPU-hours idle while jobs were waiting (FIFO: 0) | [t5_idle_log.txt](evidence/t5_idle_log.txt), from [analyze_t5.py](analyze_t5.py) |
| Why were GPUs idle? | For 40.5 hours, Ben had one 4-GPU job running and Ana had two 1-GPU jobs running, with none of Ana's jobs waiting. That leaves 2 free GPUs, and Ben's next job needs 4. This explains 81 of the 84 idle GPU-hours | [gapfill_log.txt](evidence/gapfill_log.txt) |
| Does gap filling fix it? | No. With gap filling, T5 still takes 55.00 hours, because no waiting job fits in 2 GPUs | [gapfill_log.txt](evidence/gapfill_log.txt), from [gapfill_check.py](gapfill_check.py) |
| What does gap filling do elsewhere? | It changed fair-share's result in 17 of 21 workloads: shorter total completion time in 16 (up to 4.0 hours, heavy_s9), but a worse worst light-user slowdown in 5 (heavy_s8: 1.71 → 13.74) | [gapfill_log.txt](evidence/gapfill_log.txt) |
 
**Result:** The 12% is the cost of giving Ana's small jobs priority when the job sizes do not pack into 8 GPUs. It is kept as a documented limit (Decision 3). The fix to test first is a reservation rule (Section 11, M1).
 
**Limits:** The results describe generated workloads on a simulated cluster with known run times and no job failures. They do not show how a real cluster would behave.
 
**Requirement-to-evidence traceability:**
 
| Requirement | Operation | Design decision | Tests and evidence | Status |
|---|---|---|---|---|
| F1 load and reject | Job loader | Section 6 invalid combinations | T4; [tests_log.txt](evidence/tests_log.txt) | Implemented, observed |
| F2 same jobs under both policies | Start next jobs | Decision 1 | T1; [runs/](evidence/runs/) | Implemented, observed |
| F3 per-job and per-user results | Results recorder | Decision 2 | T1; [t1_normal_log.txt](evidence/t1_normal_log.txt) | Implemented, observed |
| F4 run measures | Results recorder | Decision 2 | T1; summary files | Implemented, observed |
| F5 identical reruns | Whole run, atomic save | Section 4 saved state | T3; [t3_interrupted_log.txt](evidence/t3_interrupted_log.txt) | Implemented, observed |
| C1 never over 8 GPUs | Start next jobs, finish | Section 7 protected step | T2; 42 benchmark runs | Implemented, observed |
| C2 each job once | Results recorder | Section 6 ownership | T2; T3; 42 benchmark runs | Implemented, observed |
| Q1 fairness target | Start next jobs (fair-share) | Decisions 1, 2, 3 | T1; [benchmark.csv](evidence/benchmark.csv) | Observed on 11 of 11 target workloads; time limit not met in T5 |
 
**Not yet supported, and the work needed:**
 
| Gap | Work needed | Milestone |
|---|---|---|
| Q1's time limit in cases like T5 | Test a reservation rule on T5 and all 21 workloads | M1 |
| Gap filling without hurting light users | Add it as an option and find why 5 workloads got worse | M2 |
| Results on real usage | Extract and convert a public trace sample | M3 (blocked by trace size) |
| Run-time estimates that are wrong | Rerun the benchmark with random run-time error | M6 |
| Jobs that fail partway | Not planned; stays excluded | Deferred |
 
## 11 Operation maintenance and future work
 
**Startup and diagnosis:**
 
1. `pip install -r requirements.txt` (SimPy 4.1.2).
2. `python3 gpu_sched.py run --workload <file> --policy fifo|fair --seed <n> --out <folder>`.
3. A healthy run prints the accepted and rejected counts and ends with "saved …_summary.csv". Exit code 0 means success.
4. Problems show as `ERROR:` with exit code 1 or 2:
   - "C1 violated" or "C2 violated" means a code bug; the message names the time and the job IDs.
   - "refusing to overwrite" means the run was already saved.
   - "workload file is missing columns" means the workload file is malformed.
   - A rejected count larger than expected means bad workload rows; their reasons are printed and saved in the rejected CSV.
5. `python3 -m unittest -v` checks that the installation behaves as documented.
 
**Recovery:** No results are saved for a failed or interrupted run. Delete any leftover `.tmp` file in the output folder and rerun the same command. Verify recovery by comparing the new results file's SHA-256 with an earlier run of the same workload, policy, and seed, which must match exactly (as shown in T3).
 
**One likely future change: adding gap filling.** Real schedulers such as Slurm fill gaps by default, and the check script showed it shortens total completion time in 16 of 21 workloads. It would be added as an option, off by default.
 
```text
IN START_NEXT_JOBS, replace BREAK with:
    ready ← earliest time enough GPUs free up for the chosen job (from running jobs' finish times)
    fill ← first queued job (by submit_h, job_id) with gpus ≤ free_gpus and t + run_h ≤ ready
    IF fill exists: start fill and continue the loop
    ELSE: BREAK
```
 
| Affected part | Effect |
|---|---|
| Components | Scheduler: the operation above. Results recorder: a new measure, idle GPU-hours while jobs wait. Loader, event engine, usage tracker, and cluster are unchanged |
| Interfaces | A new `--gap-fill` option. run_id gets a `-gf` suffix so results never overwrite runs without it |
| Data | Decision records add `filled_ids` and `ready_h`. Summary adds `gap_fill` and `idle_gpu_h` as new last columns, so older files still read correctly |
| Tests | T1 to T5 with the option off must give byte-identical files to the saved evidence. New T6: a small job fills a gap, and the chosen job's start time does not move. C1 and C2 are checked as before. The benchmark is rerun with the option on and off |
 
**Update and rollback:** Each change is a separate commit, and every summary file records the code version. New behavior is added as an option that is off by default, so existing results do not change. To roll back, check out the previous commit, rerun the tests, and compare the SHA-256 of the new files with the saved evidence. Old result files are never overwritten.
 
**Semester II milestones:**
 
| Milestone | Weeks | Depends on | Completion criterion |
|---|---|---|---|
| M1 Reservation rule for T5: once the chosen job has waited a set time, later jobs may not take the GPUs it needs | 1 to 2 | None | T5 and all 21 workloads rerun for waits of 0.5, 1, and 2 hours. Either Q1 is met on T5, or the trade-off between Ana's slowdown and total time is recorded as a decision in Section 3 |
| M2 Gap filling as an option | 2 to 3 | M1 (shares the "when can the chosen job start" calculation) | T1 to T5 unchanged with the option off; T6 passes; the 5 workloads where light users got worse are explained |
| M3 Public trace sample | 1 to 4, alongside M1 and M2 | None | A converter turns at least 1,000 jobs from the Philly trace into a workload CSV that the loader accepts, with reasons for every rejected row |
| M4 One queue per user, for speed | 4 to 5 | M3 | The trace sample runs in under 1 minute, and results on the 21 workloads are byte-identical to the current code |
| M5 Fair-share with a per-user GPU limit | 5 to 7 | M2, M4 | All policies compared on the 21 workloads and the trace sample with the same checks; requirement-by-policy table updated |
| M6 Wrong run-time estimates | 7 to 8 | M5 | Benchmark rerun with ±50% random error in run times; Q1 pass counts reported for each policy |
 
**Risks:**
 
| Risk | Early sign | Response or fallback |
|---|---|---|
| The T5 cost cannot be fixed without hurting light users | M1 shows Ana's slowdown rising past half of FIFO's | Keep the cost as a stated limit of Q1 and report it with every result |
| Results depend on generated workloads | A trace sample shows a different light/heavy pattern | Add the trace sample as a fourth workload and report both |
| The trace sample cannot be extracted | Download or conversion fails by week 4 | Use a smaller published sample, or keep generated workloads and say so |
| Fair-share's cost to heavy users is too high | Ben's longest wait doubles (T5) | Add a cost limit to Q1, or test the GPU limit or an aging rule |
| The queue scan is too slow for the trace | A run over 10,000 jobs takes minutes | M4: one queue per user |
| A SimPy update changes results | CI fails, or T1 numbers change | SimPy is pinned to 4.1.2; CI reruns T1 to T5 on every push |
 
**Responsible design:**
 
| Consideration | Response |
|---|---|
| Fairness to heavy users | Their cost is always reported beside the main measure (Decision 2), so a policy cannot look good by hiding it |
| Honest claims | Results are from a simulation of one 8-GPU cluster. They support a choice of policy for testing, not a claim that fair-share works on a real cluster |
| Privacy in the trace | Use only the fields needed. Keep the trace's user IDs as given, do not try to link them to people, and do not publish more of the trace than the sample used |
| Gaming the scheduler | Splitting work across two names gets two shares in the simulation (Section 8). A real cluster would tie shares to accounts |
| Who decides | The administrator chooses the policy. The report shows each policy's gains and costs rather than naming one as best for everyone |
| Integrity of results | Fixed workloads and seeds, the code version in every summary, and SHA-256 checks let anyone regenerate and compare every result |
 
**Maintenance:** Keep each workload file and seed with its results. CI reruns the tests on every push. Record any change to the priority formula or measures in Section 12.
 
## 12 Revision history and references
 
| Revision date | Change to my design | Reason and evidence |
|---|---|---|
| November 6, 2026 | First version: Section 1 | Assignment 1 |
| November 15, 2026 | Added fair-use rules, measures, success target, and workloads; wrote Section 2; drafted Section 3 | Feedback asked how "fair" is decided and how load is distributed |
| November 22, 2026 | Selected fair-share; changed the fairness measure; added architecture, interface, and experiment | Grading feedback on Assignments 1 and 2, and experiment 1 |
| November 29, 2026 | Added data records, file formats, pseudocode, sequences, failure and misuse cases, test plan, and risks | Assignment 4; no new feedback on Assignment 3 |
| December 6, 2026 | Built the full path, tests T1 to T5, benchmark, README, and CI; reconciled Sections 4 to 8 with the code; added startup and recovery | Assignment 5; no new feedback on Assignment 4; test and benchmark results |
| December 13, 2026 | Found the cause of the T5 cost and tested gap filling; added Decision 3, the traceability table, status labels, the gap-filling change analysis, update and rollback, Semester II milestones, risks, and responsible design; added contents | Assignment 6; no new feedback on Assignment 5; [gapfill_log.txt](evidence/gapfill_log.txt) |
 
**Feedback response record:**
 
| Feedback received | Change made | Where | Status |
|---|---|---|---|
| The workload is an example, not a documented local case | Evidence separates the published study from the simulated scenario | Section 1 evidence | Done |
| State assumptions: strict queue, no backfilling, no preemption | Stated for both policies; made "no gap filling" a rule | Section 1 rule 7; Section 2 assumptions | Done |
| Make the workload repeatable; list Chen's arrivals | Exact burst table; random workloads defined with seeds 1 to 10 | Section 1 | Done |
| Priority needs explicit normalization and an active-user rule | Rules 1, 2, 5, and 6 with a worked example | Section 1 | Done |
| C2 count check can hide a missing and a duplicate job | C2 now compares job-ID sets and requires exactly one run per ID | Section 2 | Done |
| Jain's index needs a worked example and a stated active-user rule | Worked FIFO and fair-share examples; users with no jobs excluded; demoted to secondary after experiment | Section 1 measures; Decision 2 | Done |
| Apply the same checks to every policy | Requirement-by-policy table | Section 3 | Done |
| Semester II should keep the same narrow question | Same workloads, seeds, metrics, and target; each change is added as an option and compared with the same checks | Sections 1 and 11 | Done |
| Confirm the trace fields before using it | Checked: see open questions | Section 12 | Partial: fields confirmed; sample blocked by size (M3) |
| Presentation: show components and trace one arrival through the priority decision | Architecture, component table, and worked t = 6 h decision | Sections 4 and 5 | Done |
| Assignment 3: no feedback received | No change needed; earlier responses above still apply | — | — |
| Assignment 4: no feedback received | No change needed; earlier responses above still apply | — | — |
| Assignment 5: no feedback received | No change needed; earlier responses above still apply | — | — |
 
**Unresolved:** no real usage data yet (M3); fair-share's heavy-user cost has no limit; the T5 cost of 12% stays above Q1's time limit (Decision 3, M1); gap filling is tested only in a check script (M2); the GPU limit is not built (M5).
 
| Open question | Why it matters | Next action |
|---|---|---|
| Can a reservation rule remove the T5 cost without hurting light users? | It is the main unresolved risk | M1 |
| Why does gap filling make light users worse in 5 workloads? | Real schedulers fill gaps by default | M2 |
| Should the heavy user's extra delay have a limit? | Ben's worst slowdown rose from 59 to 90 in one run | Ask reviewers; consider a cost limit in Q1 |
| Can I use the public trace? | Generated jobs may not match real use | The [Philly trace README](https://github.com/msr-fiddle/philly-traces) lists `submitted_time`, `user`, and attempts with start time, end time, and GPU list, so the fields fit. Next: download a sample (the full set is 6.6 GB) and convert it (M3) |
 
**Assistance and reuse:** SimPy is reused as the event engine. I used an AI assistant (Claude) to help draft text, write the simulator, tests, benchmark, and check scripts, and draw the diagrams; I reviewed the code and results.
 
### References
 
- SchedMD. [Slurm priority, fairshare and fair tree](https://slurm.schedmd.com/SLUG19/Priority_and_Fair_Trees.pdf). 2019. Slurm's default FIFO ordering.
- SchedMD. [Scheduling configuration guide](https://slurm.schedmd.com/sched_config.html). Slurm documentation. Backfill (gap filling) is loaded by default; without it, jobs start strictly in priority order.
- SchedMD. [Classic fairshare algorithm](https://slurm.schedmd.com/classic_fair_share.html). Slurm documentation. Fair-share formula F = 2^(−U/S) and usage decay.
- Jeon, M., et al. [Analysis of large-scale multi-tenant GPU clusters for DNN training workloads](https://www.usenix.org/conference/atc19/presentation/jeon). USENIX ATC, 2019. Measured delays in a shared GPU cluster.
- Microsoft Research. [Philly traces](https://github.com/msr-fiddle/philly-traces). GitHub repository. Public trace from the Jeon et al. study and its fields.
- Mahajan, K., et al. [Themis: Fair and efficient GPU cluster scheduling](https://www.usenix.org/conference/nsdi20/presentation/mahajan). USENIX NSDI, 2020. Finish-time fairness for AI jobs.
- Jain, R., Chiu, D., and Hawe, W. [A quantitative measure of fairness and discrimination for resource allocation in shared computer systems](https://arxiv.org/abs/cs/9809099). DEC Technical Report, 1984. Jain's fairness index.
- SimPy developers. [SimPy documentation](https://simpy.readthedocs.io/). Discrete-event simulation library used as the event engine.
- National Science Foundation. [State and Regional AI Infrastructure Hubs (NSF 26-513)](https://www.nsf.gov/funding/opportunities/us-national-science-foundation-state-regional-artificial). 2026. Published opportunity.
 
