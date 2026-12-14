# **Trustworthy Drift Status for Terraform Projects**

**Author:** Benny Wen
**Course:** CSC 59866  
**Selected project and option:** NSF project 06, "SHF: Small: Towards a Unified Approach for DevOps Configuration Drift Detection" (NSF award 2537321\)  
**Current assignment:** 6 (final design and continuation plan)  
**Commit deadline:** December 14, 2026, at 6:30 p.m. New York time  
**Monday presentation:** December 14, 2026, at 6:30 p.m. New York time (no presentation, presentation during finals week)  
**Last updated:** December 14, 2026  
**Document status:** Implemented and observed on my Mac with a fake Terraform and one small real Terraform project. CI passed 16 tests at commit 60e3f07 (fake Terraform only, Section 10.6).

# Progress note

The sixth and final version. I reconciled all twelve sections with the code and results from Assignment 5. I fixed the mismatch between rule C3 and the report by rewording C3 and test T5, and I finished Section 11 with startup, diagnosis, recovery, one future change. As well as Semester II milestones. CI now has a recorded run. On December 14, 2026 the workflow driftcheck-ci passed 16 tests with 0 failures at commit 60e3f07. Run on Python 3.11.18 (Section 10.6). That run used the fake Terraform only. I ran no new tests on my Mac this week. The main unresolved issues are that a killed real Terraform is untested and I have no evidence from real teams. Next steps is to test a killed real Terraform and add Python 3.9 to CI (for finals demonstration + next semester)

https://github.com/tanviriss/csc59866-fall2026-senior-project-group/actions/runs/49373079728

# Contents

1. Problem research and scope
2. Requirements and system specification
3. Alternatives and selected solution
4. Architectural design
5. Component design and interfaces
6. Data structure design
7. Algorithm design and execution
8. Failures and security
9. Implementation and feasibility
10. Testing and verification
11. Operation maintenance and future work
12. Revision history and references

# 1 Problem research and scope

**Problem and affected people.** Development and Operations (DevOps) is how many software teams build an app, test it, and put it on real servers without doing each step by hand. The settings behind those steps live in configuration files, which are text files that define how things should be set up. Those files must keep matching the code and the real servers. Configuration drift is when they slowly stop matching, because of software changes, environment changes, mistakes, or unknown errors. Think of the files as recipe cards and the servers as the kitchen. Drift is when someone changes the kitchen and never updates the recipe cards. The National Science Foundation (NSF) award associated with this problem is https://www.nsf.gov/awardsearch/show-award?AWD_ID=2537321.

Teams use a drift check to catch this. A drift check is a program that compares what Terraform has saved about the servers to what the real servers look like now, and reports any differences. To do that, it has to look at the real servers, and that look can go wrong for a lot of reasons. The connection can drop, the same look can be sent twice, or the answer can be old. The problem is what a drift check should report when its look goes wrong.

**Problem statement.** In one sentence, the problem is that a drift check can report that nothing has changed when it never got a successful look at the real servers. A good answer for a team is a check that says in sync only after a successful look, and says unknown otherwise.

**Concrete scenario.** Many teams describe their servers and networks in files instead of setting them up by hand. This is called infrastructure as code (IaC). One tool for this is Terraform, made by HashiCorp. HashiCorp's tutorial builds a virtual machine, which is a computer rented from a cloud company, and gives it a security group, which is a set of network rules that decides who can log in. A person then swaps that group for a different one by hand, outside the files. Terraform has a check called a refresh only plan. It reads the real machine and shows the old group removed and the new group added ("Manage Resource Drift"). This is the normal behavior of IaC. https://developer.hashicorp.com/terraform/tutorials/state/resource-drift

Here comes the problem. In one case, the connection to the cloud is lost and no answer comes back. In another, a retry sends the same request twice and the two answers differ. In a third, the answer is outdated and still shows the old security group, so the check says nothing changed while the real machine has different rules. I have not documented that Terraform does this. But a research paper titled "Robust Infrastructure by Verification Agents" (RIVA) says that when tools give incomplete, stale, or misleading output, an automated agent may conclude a system is healthy even though drift has occurred (Abuzakuk et al., sec. 2.3). Its agents run on large language models (LLMs), which are artificial intelligence programs that work with text. https://arxiv.org/pdf/2603.02345

**Boundaries.** I will focus on one tool, Terraform. The question I am scoping in on is whether its drift check can be trusted when a reading is lost, repeated, or outdated. I will not try to stop drift from occurring or to repair it (tentative).

**What the tool compares.** Three things matter in this project. The desired configuration is the Terraform files. The saved state is Terraform's own record of what it built. The latest live observation is what Terraform reads from the real servers when the check runs. My tool does not compare configuration files with each other. It runs Terraform's refresh-only plan, which compares the saved state with the live observation. So drifted means that the real servers differ from Terraform's saved state. It does not mean that they differ from the files. Terraform's own output in experiment E2 (Section 9.3) described the change as happening outside Terraform since the last apply, which fits this reference.

**Why this is a distributed problem, and the decision it supports.** A check crosses three separate parts: my tool, Terraform, and the real servers. They talk through messages, and each can fail on its own. My tool can end up knowing the result of only one part. The engineer's decision is whether the environment changed, and whether this reading can be trusted. Based on that, the engineer investigates, fixes the servers, updates the files, or runs the check again later. The tool helps by saying unknown when a reading failed and by showing how old the last good check is, so the engineer does not have to guess.

**Current workflow.**

1. A team describes its servers in Terraform files.
2. Someone changes a server by hand, so the real server no longer matches the files.
3. An engineer runs Terraform's refresh-only plan, which reads the real server.
4. The engineer reads the output and decides whether anything drifted.
5. The engineer fixes the server or updates the files.

The difficulty occurs at step 3. If the reading is lost, repeated, or outdated, the output in step 4 may be wrong or missing, and the engineer has no clear way to tell.
![Configuration files and real servers feed a drift check that reports in sync, drifted, or unknown. The reading from the real servers can fail in three places: a lost connection, a repeated request, and an old answer.](Workflow.png)
**Workflow Diagram.** Configuration files and real servers both feed a drift check that produces a report of in sync, drifted, or unknown. Three places the reading from the real servers can go wrong, which are a lost connection, a repeated request, and an old answer.

The drift check compares what should exist with what exists now. The reading from the real servers is the step my project focuses on, and it can fail in three ways.

**Who or what is affected.** The engineers who run the environment are affected first. For example, an engineer wants remote login to stay limited to approved rules. If an outdated reading hides the swap, the machine keeps the wrong rules and nobody knows. If a lost reading makes the checker report drift that is not real, the engineer may try to fix something that isn't broken. The Terraform tutorial warns that when state and configuration do not match the infrastructure, Terraform will try to reconcile them and may unintentionally destroy or recreate resources ("Manage Resource Drift"). So a false alarm can lead to a real change, and a missed alarm can leave a real problem in place.

Organizations that depend on these systems are affected too. The NSF abstract names healthcare, transportation, and technology as critical sectors that need reliable software, and it says the project aims to reduce the burden on developers. That is the NSF's claim about the project.

| Stakeholder | What they need | Basis |
|---|---|---|
| Engineers who maintain Terraform projects | A drift result they can trust, with a clear "unknown" when the check could not finish | Documented. The NSF abstract says the project aims to reduce the burden on developers who maintain these systems |
| Teams and organizations that depend on these systems | Reliable software and fewer failures and delays | Documented. The NSF abstract names healthcare, transportation, and technology as critical sectors. This is the NSF's claim about its whole project, not evidence about my case |
| Engineers who read a scheduled report | A short status that says how old the last good check is | Assumed. I have not confirmed how teams use such reports |

**Evidence.**

*Documented.* The NSF abstract says drift leads to system failures, delays, and more maintenance effort ("SHF"). HashiCorp's older guide says drift can come from changes made by hand or by other automation tools (Koehler). The RIVA authors say drift comes from bugs, manual changes, or system updates, and that checking for it is labor intensive and error prone (Abuzakuk et al., abstract and sec. 1). In their tests on a benchmark called AIOpsLab, one tool silently returning wrong data lowered detection success from 50% to 40% and success at finding where the problem was from 22.2% to 11.1% (Abuzakuk et al., sec. 1). Those numbers come from LLM agents on a benchmark, not from Terraform or CloudFormation. https://www.hashicorp.com/blog/detecting-and-managing-drift-with-terraform

*New since the first version.* HashiCorp's official page for the plan command now confirms what the detailed exit code option does. Exit code 0 means the plan succeeded with no changes, exit code 1 means an error, and exit code 2 means it succeeded with changes present. The same page describes refresh-only mode as a plan whose goal is only to update Terraform's state to match changes made to remote objects outside Terraform. It says this mode is available from Terraform 0.15.4. It also says a plan alone does not carry out the proposed changes. If Terraform cannot get the state lock, it retries for the lock timeout, if one is set, and then returns an error. HashiCorp's machine-readable output reference adds a second signal. With the JSON option (JSON is a text format programs use to exchange data), if drift is detected during planning, Terraform emits a resource_drift message for each resource that changed outside Terraform. Neither page says what exit code a refresh-only plan returns when it finds drift. https://developer.hashicorp.com/terraform/cli/commands/plan

https://developer.hashicorp.com/terraform/internals/machine-readable-ui

*Observed.* I have no observations of this problem in real teams, since my experience with DevOps is limited. What I observed is my own experiments and tests (Sections 9 and 10), run on one Mac with a fake Terraform and one small local Terraform project.

*Assumed.* I assume lost, repeated, and outdated readings happen often enough in real Terraform use to matter. I assume a refresh-only plan run with the detailed exit code option returns exit code 2 when it finds drift. HashiCorp documents the exit codes in general, but not for refresh-only plans, so I tested it. E2 (Section 9.3) returned exit code 2 for a deleted local file, and T6 part d (Section 10.6) returned it for changed file contents. The assumption that lost, repeated, and outdated readings happen often enough to matter is still unproven.

*Missing evidence.* I have not found data on how often drift checkers get failed or outdated readings. Earlier feedback asked for evidence that this matters to small Terraform teams. I still do not have an operator's report, and a fake command can only test my tool's logic, so it cannot show how often real failures happen. This stays open. The NSF award is still active, but I haven't found any large studies that have produced results yet. The Amazon Web Services (AWS) CloudFormation guide is related evidence that a drift check can fail to finish, because it has a status for that case (see Section 3). https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html

**Six-week contribution.** In the six weeks I built the smallest working version of my tool, called driftcheck. It checks one Terraform project by running the refresh-only plan and reports one of three answers, in sync, drifted, or unknown. If Terraform fails or cannot reach the cloud, the tool says unknown and never in sync. It never changes any infrastructure.

**Semester II scope.** I will build a small command line tool for the people who maintain Terraform projects, the same engineers the sources describe as carrying the burden of drift. Because reading is safe to repeat, the full version retries a failed check a limited number of times and asks for two matching results before it says in sync. It saves the time and result of every check, so the report shows when the last good check happened and warns when that result is too old to trust. I will also include a scheduled job file for GitHub Actions, an automation service, so a team can run the check automatically.

In the six weeks I compared my tool (Approach C) with a one-shot wrapper (Approach B) on 100 random result sequences, and timed both on a small real Terraform project (Section 10.6). A comparison with running the plan by hand on a wider set of situations is left for Semester II. I used Python, the free Terraform program, and a free local setup. For most tests, a fake Terraform stand in returns the exit codes I choose.

My solution direction is tentative. The three answers, the retry rule, and the age warning are my first design, and feedback from real users may change them. The work is manageable for one student because it wraps one existing command, needs little code, and needs no paid cloud account. Each feature answers one problem in my paper. Unknown and retries cover a lost reading, two matching results cover a one-time odd reading, and the age warning covers an outdated reading. Two matching results from the same tool are not independent proof, so they cannot catch an old answer that repeats. I list that as a limit in Section 2.5.

**Exclusions.** I will exclude every tool other than Terraform, source code and application drift, LLM agents, automatic repair, and a web dashboard.

**What I still don't know.** HashiCorp's documentation says exit code 1 is an error and exit code 2 means changes are present, and it does not say what a refresh-only plan returns when it finds drift. I tested that on one small project. The exit code was 2 for a deleted local file (E2, Section 9.3) and for changed file contents (T6 part d, Section 10.6), so the tool can use exit codes for those two kinds of drift. I still do not know whether that holds for other resource types or for cloud resources, how often failed or outdated readings happen in real teams, or whether Terraform users will understand the three answers. If users misunderstand unknown, I would change its wording and the report layout.

# 2 Requirements and system specification

This section says what the tool must do, in behavior a person can observe. It does not say how the tool is built. Requirement IDs, which are short labels for each requirement, follow the course scheme. F means a functional requirement, which describes what the tool does. C means a correctness rule, which describes something that must always be true. Q means a quality target. A value marked proposed has not been measured and may change.

**Words used in this section.** A check is one run of Terraform's refresh-only plan with the detailed exit code option. A good check is a check that ends with exit code 0, which means no changes, or exit code 2, which means changes are present. A failed check is anything else, such as exit code 1, a lock error, a run that takes longer than the time limit, or Terraform not starting. A fake Terraform is a small stand-in program that returns the exit codes I choose and logs every command it receives, so I can test without a cloud account.

## 2.1 What the tool must do

| ID | Type | Requirement | Acceptance check |
|---|---|---|---|
| F1 | Functional | For one project folder, the tool runs a check, and more checks when F3 or F4 call for them. It records the exit code and the time of every check. Each check uses the refresh-only option, the detailed exit code option, and the option that turns off prompts for input variables, so an automated run does not stop to ask a question. | The fake Terraform returns 0, then 0. Its log shows two commands, each with those three options, and the tool saved code 0 with a time for each. |
| F2 | Functional | After checking, the tool prints exactly one status word, which is in sync, drifted, or unknown. | For every fake result in Section 2.2, the output has exactly one status word, and it matches the table. |
| F3 | Functional | If a check fails, the tool runs another check. It stops and reports unknown after 3 failed checks in a row. It also stops after 6 checks in total. Both limits are proposed. A check that runs longer than 120 seconds (proposed) counts as failed. | The fake returns 1 every time. The fake was run exactly 3 times and the status is unknown. The fake returns 0, 1, 0, 1, 0, 1. The fake was run exactly 6 times and the status is unknown. |
| F4 | Functional | A good check with exit code 2 gives drifted right away. A good check with exit code 0 needs the very next check to also be 0, and two 0 results in a row give in sync. If the next check is 2, the status is unknown, because the checks disagreed. If the next check fails, the earlier 0 no longer counts and the tool keeps going under F3. | The fake returns 2, which gives drifted. It returns 0 then 0, which gives in sync. It returns 0 then 2, which gives unknown. It returns 0, 1, 0, 0, which gives in sync, because the failure reset the count. |
| F5 | Functional | The tool saves the time and result of every check. The report shows the time of the last good check and says too old when that check is more than 24 hours old (proposed). | A saved good check is 30 hours old and the new run fails 3 times. The report shows that time and the words too old. A saved good check is 1 hour old, so the report does not say too old. The saved record is still there after the tool is closed and run again. If no good check was ever saved, the report says the last good check is none. With an empty history file and the fake returning 1, 1, 1, the report says none and the status is unknown. |
| C1 | Correctness rule | The tool reports in sync only when its final two checks both ended with exit code 0. A failed or disagreeing check never produces in sync. | Run every sequence of up to 6 fake results using 0, 1, 2, and a timeout. Whenever the output is in sync, the final two results were both 0. |
| C2 | Correctness rule | The tool never changes infrastructure or Terraform's record of it. It only runs the refresh-only plan. | The fake Terraform logs every command it receives. In all tests, each command is a plan with the refresh-only option. None is an apply, a refresh, or a destroy. |
| C3 | Correctness rule | The tool never presents two matching results as proof that a reading was fresh. A report that says in sync includes a note that matching checks do not prove the reading was fresh, and it shows the time of the last good check. The limit that the tool cannot detect an old answer that repeats is stated in Section 2.5. | A stand-in returns the same value, 0 then 0, as if the answer were stale. The output is in sync, and it still has the freshness note and the time of the last good check. |
| Q1 | Quality target (proposed, measured with the fake only) | In at least 100 randomized runs, the tool breaks rule C1 0 times. Each run uses the fake Terraform with a random sequence of 0, 1, 2, and timeouts. A run that times out stays in the 100 runs. This tests the sequence rules only. It does not show that the real servers were read correctly. | Count the runs where the output is in sync but the final two fake results were not both 0. The count must be 0. A separate check uses a small project where I know the real drift (Section 9.1). |

## 2.2 Examples

An ordinary case and some unsuccessful cases, using the fake Terraform. Results are listed in the order the fake returns them.

| Fake Terraform results | Expected output |
|---|---|
| 0, then 0 (ordinary case) | Status: in sync. Two checks agree. This does not prove the readings were fresh. Last good check: now. |
| 2 | Status: drifted. Terraform reported changes. Last good check: now. |
| 0, then 2 | Status: unknown. The two checks disagreed. |
| 1, then 1, then 1 | Status: unknown. Terraform failed 3 times. The report shows the last good check and its age. |
| 1, then 0, then 0 | Status: in sync. The first check failed, but the final two checks agree. |
| 0, then 1, then 0, then 0 | Status: in sync. The failure reset the count, and the final two checks agree. |
| 0, 1, 0, 1, 0, 1 | Status: unknown. The limit of 6 checks was reached without two 0 results in a row. |
| 1, then 1, then 1, with a message that the state is locked | Status: unknown. The reason says Terraform reported an error. The lock message is saved in the history only. |
| Terraform cannot start | Status: unknown. Terraform did not run. |
| Saved good check is 30 hours old, then 1, 1, 1 | Status: unknown. Last good check 30 hours ago, too old to trust. |

## 2.3 What the documentation already establishes

- **Exit codes.** With the detailed exit code option, exit code 0 means succeeded with no changes, 1 means error, and 2 means succeeded with changes present. HashiCorp's plan command page.
- **Refresh-only mode.** A plan in this mode only updates Terraform's state to match changes made outside Terraform. It needs Terraform 0.15.4 or later, and a plan alone does not carry out changes. HashiCorp's plan command page.
- **Locking.** A state lock stops two runs from changing the same state at once. Terraform holds the lock during a plan unless locking is turned off. If a lock timeout is set, Terraform retries for that time and then returns an error. HashiCorp's plan command page.
- **Machine-readable output.** With the JSON option, Terraform emits a resource_drift message for each resource that changed outside Terraform when drift is detected during planning. HashiCorp's machine-readable output reference.

## 2.4 Assumptions

| ID | Assumption | How I checked it |
|---|---|---|
| A1 | A refresh-only plan with the detailed exit code option returns exit code 2 when something was changed outside Terraform. The documentation gives the exit codes in general but not for this mode. If it is wrong, F4 has to change, and I would read resource_drift messages from the JSON output instead. | Run it on a small project, change a resource by hand, and write down the exit code. Tested in E2 (Section 9.3). It returned 2 for a deleted local file on Terraform v1.17.2, and in T6 part d (Section 10.6) for changed file contents. |
| A2 | Running a refresh-only plan again is safe, because a plan alone does not carry out changes. It could still be slowed by a lock or by limits on a cloud service. | Run it twice in a row on the test project and compare the results and the saved state. Tested in E2. Both runs gave the same exit code and output, and the state file was unchanged. |
| A3 | The test project is small and uses resources that can run on my own computer, so no paid cloud account is needed. | Done. The E2 project uses one `local_file` resource and runs on my Mac. |
| A4 | One person runs the tool on one computer, and nobody else is changing the same project during a check. | Tested with one user only. A held lock counts as a failed check, as in the examples. A second user was not tested (S6). |
| A5 | The JSON output reports resource_drift messages in refresh-only mode. The reference says this when drift is detected during planning, but it does not name refresh-only mode. | Run the JSON option on the same hand-changed project and look for a resource_drift message. Tested in E2. The JSON output had one resource_drift line for the deleted file. |

## 2.5 Constraints

- The tool works with Terraform only, version 0.15.4 or later, which is when refresh-only mode became available.
- It is a command line tool written in Python.
- It uses free tools and no paid cloud account.
- It is built by one student in one semester.
- The tool cannot tell whether an answer from the real servers is old. It can only show when it checked and how old the last good check is. Two matching checks from the same tool are not independent confirmation.
- Terraform must be installed on the same computer.
- The scheduled job file for GitHub Actions is a stretch goal and not required here.

## 2.6 Values that are still proposed

These values are all proposed. They are the limit of 3 failed checks in a row, the limit of 6 checks in total, the time limit of 120 seconds for one check, the age limit of 24 hours, the 100 randomized runs, the 200 character limit on the saved error line, and the 10 timing runs in Section 10.5. I did not tune them. Measurement 2 (Section 10.6) timed a plan on a one-resource project, which says little about larger projects, so tuning them is Semester II work (Section 11.5).

# 3 Alternatives and selected solution

This section compares four approaches against the same requirements and ends with the approach I selected and two decision records. In the table, each entry says its basis. Documented means a source states it. Judgment means it is my own reasoning. By design means the approach is meant to meet the requirement but has not been built or tested. Not described means the pages I read do not say.

**Approach A, the baseline. An engineer runs the refresh-only plan by hand.** Terraform keeps a state file, which is its record of the resources it manages. On a plan, it updates that record from the real infrastructure, and the refresh-only option shows what would change in the record without touching the infrastructure ("Manage Resource Drift"). HashiCorp's plan page says a plan alone does not carry out the proposed changes, and the tutorial calls the refresh-only plan safer than the older refresh command, which overwrites the state file without showing the updates. The strength is a read-only view of exactly which settings differ. The limits are that Terraform only refreshes resources under its management (Koehler), and the tutorial notes that without a saved plan file, Terraform cannot guarantee that a later apply will take exactly the shown actions ("Manage Resource Drift"). The pages I read do not say what happens when a reading is lost or outdated. A person has to notice and judge. https://developer.hashicorp.com/terraform/tutorials/state/resource-drift

**Approach B. A one-shot wrapper.** This is a simple script that runs the check once and turns the exit code into a status. Exit code 0 becomes in sync, 2 becomes drifted, and anything else becomes unknown. This is my own simple candidate, based on the documented exit codes. Its strength is that it is very small and gives one plain word. Its limit is that one good check is enough for in sync, so it does not meet F4 or C1. It also remembers nothing between runs, so it does not meet F5.

**Approach C. A checked wrapper.** This is Approach B plus retries, two matching checks before in sync, and a saved history with an age warning. It is the design my paper proposes. By design, it is meant to meet F1 to F5, C1, and C2. When I compared the approaches it was not built yet. I built and tested it later (Sections 9 and 10). Its limits are that it takes more code than B, and that its retry and age limits are guesses until I test them. A variation is to also read the resource_drift messages from the JSON output as a second signal, which would echo the cross-checking idea in the RIVA research below. I decided how to handle that variation in Decision 1 at the end of this section.

**Approach D. AWS CloudFormation drift detection.** AWS stands for Amazon Web Services, Amazon's cloud service, and CloudFormation is its own way to describe servers in files, called templates. A drift detection operation compares what a template says should exist with what exists now, for each resource that supports drift detection. Its status model is richer than most. The operation status can be DETECTION_IN_PROGRESS, DETECTION_COMPLETE, or DETECTION_FAILED, and failed means detection failed for at least one resource while results are still available for the others. The stack status can be DRIFTED, IN_SYNC, UNKNOWN, or NOT_CHECKED, where UNKNOWN means CloudFormation could not run drift detection for a resource (an older copy of the AWS page calls it reserved for future use). It also records when detection started, and each resource can carry a last check time, which is optional (DescribeStackDriftDetectionStatus; StackResourceDriftInformation). These come from AWS's API reference. An API, or application programming interface, is the way one program asks a service to do something. It has limits for this project. DETECTION_COMPLETE covers only the resources that support drift detection, and the rest remain unchecked. I did not see retries or an age warning described. It also cannot check Terraform projects. The CloudFormation guide I cited in Section 1 also says it only checks properties the template sets explicitly and does not check stacks nested inside other stacks ("Detect Unmanaged"). I include D for its status model. https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html

**A research approach, RIVA, is not in the table.** Its main idea is that two tool calls with the same goal are unlikely to both be wrong. So it checks each property through different tools and compares them (Abuzakuk et al., sec. 1). When some of its tools returned wrong data, it raised average task success from 27.3% to 50%. It depends on LLMs, each task was run only 5 times, and the authors say the benchmark gave too few diagnostic paths (Abuzakuk et al., secs. 4.4, 7). I excluded LLM agents from my scope, so I use RIVA only as support for the idea behind F4, which is to confirm a result before trusting it. https://arxiv.org/pdf/2603.02345

## Comparison against the requirements

| Requirement | A. Manual refresh-only plan | B. One-shot wrapper | C. Checked wrapper | D. CloudFormation drift detection |
|---|---|---|---|---|
| F1 Run one check without prompts | Yes. A person types the command (judgment) | Yes (by design) | Yes (by design) | Not for Terraform |
| F2 One of three status words | No. A person reads the output (judgment) | Yes (by design) | Yes (by design) | Partly. Statuses include IN_SYNC, DRIFTED, UNKNOWN, and NOT_CHECKED (documented) |
| F3 Retry a failed check | No (judgment) | No (by design) | Yes (by design) | Not described |
| F4 Confirm before in sync | No (judgment) | No (by design) | Yes (by design) | Not described |
| F5 Remember the last good check and its age | No (judgment) | No (by design) | Yes (by design) | Partly. Records when detection started and an optional per-resource last check time. No age warning described (documented) |
| C1 Never in sync after a failure | Depends on the person (judgment) | No (by design) | Yes (by design) | Partly. Has UNKNOWN and DETECTION_FAILED, but DETECTION_COMPLETE leaves unsupported resources unchecked (documented) |
| C2 Read-only | Yes. A plan alone does not carry out changes (documented) | Yes (by design) | Yes (by design) | Not described |
| Q1 Zero false in sync | Not measured | Not measured | Not measured | Not measured |

The requirements that best separate the approaches are F4, F5, and C1. Approaches A and B both fail them, and C is the only one designed to meet all three. D comes closest on the status model, since it has an unknown-style status and records a time, but it does not describe confirming a result or warning about age. If I had to separate B from C, I would test the sequence "0, then 2", because B reports in sync after the first 0 and C reports unknown.

**What I did not find.** None of the pages I read describe a ready tool that gives a small team one plain status, in sync, drifted, or unknown, with the age of the last good check. I did not search for open source tools beyond these pages, so I cannot say none exist.

## Selected solution

I am selecting Approach C, the checked wrapper, built as a Python command line tool. My working name for it is driftcheck. It runs Terraform's refresh-only plan, retries a failed check, asks for two matching good checks before it says in sync, and saves every check so it can show the age of the last good check.

**Why C.** The comparison table shows that F4, F5, and C1 are the requirements that separate the approaches, and C is the only one designed to meet all three. Approach B is too weak, because one good check is enough for in sync, so a single lucky or old result passes. Approach A leaves the judgment to a person, which is the exact problem my project is about. Approach D only works for CloudFormation, so it cannot check a Terraform project and fails F1. C also fits my limits. It wraps one existing command, needs no paid cloud account, and can be tested with the fake Terraform. This was a design judgment based on the table, made before I built C. I built and tested C afterwards (Sections 9 and 10). The table shows the design as it was when I chose, so the entries marked by design are not test results.

### Decision 1: Which approach to build, and which signal it reads

**Context.** My problem is that a drift check can say nothing changed when it never got a good look at the real servers (Section 1). The requirements need a status that is never in sync after a failed or disagreeing check (C1), a retry rule (F3), and a saved history (F5). Terraform's exit codes are documented in general, but at first I did not know what a refresh-only plan returns when it finds drift (A1). I tested that later in E2 (Section 9.3).

**Options.**

1. Approach A, run the plan by hand.
2. Approach B, a one-shot wrapper.
3. Approach C using only the exit code as its signal.
4. Approach C using the exit code and also the resource_drift messages from the JSON output as a second signal.

**Choice.** Approach C using only the exit code for the first working path. The JSON output stays as a fallback for A1.

**Reasons.** Options 1 and 2 cannot meet F4, F5, and C1, as the comparison table shows. Between options 3 and 4, the exit code is the simplest signal, and it is documented in general (HashiCorp plan page). Reading the JSON output means parsing a stream of messages, which is more code, and at that point I did not know whether A5 holds in refresh-only mode (E2 later showed it does for a deleted resource). Starting with one signal keeps the first path small and easy to test with the fake Terraform.

**Consequences.** The tool depends on A1. E2 confirmed it for one kind of drift, a deleted local file, but other kinds are not tested yet. T6 part d later tested changed contents of that file, and it also gave exit code 2 (Section 10.6). If a refresh-only plan does not return exit code 2 for some kind of drift, the first path will have a wrong signal. The retry and confirm rules add a cost. With the proposed limits, the worst case is 6 checks of up to 120 seconds each, which is 6 x 120 = 720 seconds, or 12 minutes, before the tool gives up with unknown. The tool also needs more code than Approach B.

**Reconsider if.** A later test shows that a refresh-only plan does not return exit code 2 for some kind of drift. Then I switch the signal to resource_drift messages, which is option 4 without the exit code for drift. I would also reconsider if a real project makes the worst case of 12 minutes too slow, or if test users misread the unknown status.

### Decision 2: Where to save the check history

**Context.** F5 needs the time and result of every check to be saved and still there after the tool is closed and run again. A check can be cut short by a time limit or a crash, so a saved check should not be half written.

**Options.**

1. A JSON Lines text file, with one line added per check.
2. An SQLite database file, used through Python's sqlite3 module.
3. Terraform's own state file.

**Choice.** An SQLite database file.

**Reasons.** SQLite's documentation says that all changes in one transaction either happen completely or not at all, even if the program crashes, the operating system crashes, or the power fails (SQLite, "SQLite Is Transactional"). A text file written line by line could end with a half written line after a crash, and I would have to write my own code to detect that. Python's documentation describes the sqlite3 module as an interface to a disk-based SQLite database, and it says saved data stays after the Python interpreter restarts (Python sqlite3). Option 3 is out because C2 says the tool never changes Terraform's record of the infrastructure. I also tested this choice with a small experiment, described in Section 9 (E1).

**Consequences.** The history file is in a binary format, so I need a SQLite tool or a small Python script to look inside it. The table is in Section 6.2. The Python documentation calls the sqlite3 module optional, so a Python build might not include it. I assume it is there on my computer. I also assume one tool run at a time (A4).

**Reconsider if.** A reviewer or user needs to read the history without a tool. Then I would switch to a JSON Lines file and add a check for half written lines. I would also reconsider if the scheduled job in the stretch goal cannot keep a local file between runs, which I would need to check.

# 4 Architectural design

This section shows the tool from the outside first, then from the inside. The tool, driftcheck, is one Python program that starts Terraform as a separate process and saves its checks in one file. Everything runs on one computer. I made two diagrams, and each one is explained below it.

## 4.1 Context view

```mermaid
flowchart LR
    E["Engineer"] -->|"1. run a check on a project folder"| D["driftcheck (my Python tool)"]
    D -->|"2. refresh-only plan with a time limit"| T["Terraform (reused)"]
    T -->|"3. exit code"| D
    T -->|"reads"| R["Real servers (local test resources)"]
    D -->|"4. save each check"| H[("History file")]
    H -->|"5. last good check"| D
    D -->|"6. status word and report"| E
    G["GitHub Actions job (stretch goal)"] -.->|"scheduled run"| D
```

**Figure 1.** The context view, drawn in Mermaid. The engineer is the only person who uses the tool. The dashed GitHub Actions box is a stretch goal and is not part of the first working path.

What I control is driftcheck and its history file. Terraform and the real servers belong to other parties, so I can only use them through their documented behavior. These are the things that cross each boundary.

| Arrow | From and to | What is sent |
|---|---|---|
| 1 | Engineer to driftcheck | A project folder to check, and optionally the history file and the Terraform program to use |
| 2 | driftcheck to Terraform | A refresh-only plan command with the detailed exit code option and prompts turned off, with a time limit |
| 3 | Terraform to driftcheck | An exit code (0, 1, or 2) and text output |
| 4 and 5 | driftcheck and the history file | One saved record per check, and a read of the last good check |
| 6 | driftcheck to engineer | One status word and a short report |

## 4.2 Architecture view

```mermaid
flowchart LR
    subgraph laptop["One laptop"]
        subgraph proc["driftcheck process (Python)"]
            CLI["CLI: reads arguments, prints report, sets exit code"]
            ENG["Status engine: retry, confirm, choose status, check age"]
            RUN["Check runner: starts Terraform, 120 second limit"]
            HIS["History store (SQLite)"]
        end
        DB[("history.db")]
        TF["Terraform child process (reused)"]
        ST[("Terraform state file")]
        RES["Local test resources (simulated servers)"]
        FAKE["Fake Terraform script (simulated, tests only)"]
    end
    CLI -->|"1 run drift check"| ENG
    ENG -->|"2 run one check"| RUN
    RUN -->|"3 start and wait"| TF
    TF -->|"4 exit code"| RUN
    ENG -->|"5 save and read checks"| HIS
    HIS --> DB
    TF --> ST
    TF --> RES
    RUN -.->|"tests only"| FAKE
    classDef build fill:#d6e6f7,stroke:#333,color:#000
    classDef reuse fill:#e4e4e4,stroke:#333,color:#000
    classDef sim fill:#fbe3c8,stroke:#333,color:#000
    classDef state fill:#ffffff,stroke:#333,color:#000
    class CLI,ENG,RUN,HIS build
    class TF reuse
    class RES,FAKE sim
    class DB,ST state
```

**Figure 2.** The architecture view, drawn in Mermaid. Blue boxes are parts I build, gray is reused, and orange is simulated. White boxes are saved state. The dashed arrow is only used in tests. The numbers match the trace in Section 4.3.

| Part | Responsibility | Where it runs | Saved state | Build, reuse, or simulate |
|---|---|---|---|---|
| CLI | Read the command line, call the status engine, print the report, set the exit code | Inside the driftcheck process | None | Build |
| Status engine | Decide the retry, confirm, and status rules (F3, F4, C1) and check the age of the last good check (F5) | Inside the driftcheck process | None, it only holds the checks of the current run in memory | Build |
| Check runner | Start one Terraform check, apply the time limit, and return the exit code and time | Inside the driftcheck process, starting a child process | None | Build |
| History store | Save every check and read the last good one | Inside the driftcheck process | history.db on disk | Build, using Python's sqlite3 module and SQLite (reused) |
| Terraform | Run the refresh-only plan and report an exit code | A child process on the same computer | The Terraform state file, which Terraform keeps | Reuse |
| Test project and local resources | Give Terraform something to read, so I need no cloud account | Files on the same computer | Their own files | Simulate. They stand in for real servers |
| Fake Terraform | Return the exit codes I choose and log every command it receives, for tests | A small script on the same computer | A command log file | Simulate. It stands in for Terraform |

**Communication.** The parts inside the driftcheck process talk by ordinary function calls. They do not use a network. The only separate process is Terraform, which the check runner starts and waits for, and the only messages are the command line it sends and the exit code and text it gets back. The runner is the only part that waits on something outside the program, so it is the only part with a time limit.

**Where things run and saved state.** I decided to run everything on one computer. That means the history file and the Terraform state are both single points of failure. If the disk is lost, the history is lost, and the tool makes no recovery claim for that. The only state I save is history.db. The status engine keeps the current run in memory, which is lost if the process stops, and that is fine because a new run starts again from the first check.

**Why one program and not several services.** A service boundary adds messages, setup, and new ways to fail. The CLI, the status engine, the check runner, and the history store can all be modules in one program, so I did not split them into services. This is my own design judgment.

**How this connects to partial failure.** In this design, a timeout means driftcheck stopped waiting. It does not tell me whether Terraform finished reading the real servers. Because a refresh-only plan alone does not carry out changes (HashiCorp plan page), repeating the check is safe, which is assumption A2. E2 supported it for a deleted local file, but not for a lost connection or a held lock. So the tool does not need a request ID like the booking example in the course handbook. It only needs to treat a timeout as a failed check and ask again.

**What I build, reuse, and simulate.** I build the four parts inside the driftcheck process. I reuse Terraform, SQLite, and Python's standard library. I simulate the real servers with local test resources, and I simulate Terraform with the fake script when I want to control the exit codes. These simulations have limits. The fake Terraform only tests my rules, so it says nothing about how real Terraform behaves. The local resources do not show cloud network failures.

## 4.3 Tracing one request

This traces one run of `driftcheck PROJECT_DIR` where the fake Terraform returns 0 and then 0 (the ordinary case in Section 2.2). The numbers match Figure 2.

1. The CLI reads the arguments and asks the status engine to run a drift check.
2. The status engine asks the check runner for one check. Before this, at the start of the run, it read the last good check from the history store (this read is part of arrow 5 in Figure 2).
3. The check runner starts Terraform with the refresh-only plan, the detailed exit code option, and prompts turned off, and waits up to 120 seconds.
4. Terraform returns exit code 0. The runner gives the exit code and time back to the status engine.
5. The status engine asks the history store to save the check, then runs a second check the same way, because one 0 is not enough. Both checks return 0, so the engine decides in sync. The last good check for the report is the second check of this run.
6. The CLI prints the status word and the report and exits with code 0.

# 5 Component design and interfaces

## 5.1 Component responsibilities

| Component | Responsibility | Information it needs | Result it produces | Requirements |
|---|---|---|---|---|
| CLI | Read the arguments, call the status engine, print the report, and set the tool's exit code | Command line arguments | The printed report and an exit code | F2 |
| Status engine | Run checks until it can decide, then choose the status word and the age warning | The check runner, the history store, and the proposed limits (3 failed in a row, 6 total, 24 hours) | A status word, a reason, the count of checks, and the last good check | F2, F3, F4, F5, C1 |
| Check runner | Run exactly one Terraform check with the three options and the 120 second limit | Project folder, Terraform program, time limit | The exit code and time, or a failed result if it timed out or Terraform did not start | F1, F3, C2 |
| History store | Save one record per check right after it ends, and read the last good check | History file path, a check record | A saved record, or the last good check, or nothing | F5 |
| Terraform | Run the refresh-only plan (reused) | Project folder and the three options | Exit code and text output | A1 |
| Fake Terraform | Return chosen exit codes and log commands (simulated, for tests) | A list of results to return | The exit codes and a command log | C2 |

## 5.2 Critical operation: run_drift_check

I chose this operation because the whole project depends on it. It is the one operation a user can ask the tool to do, and it covers F1 to F5, C1, and C2. The command line form is:

```text
driftcheck PROJECT_DIR [--history FILE] [--terraform PROGRAM]
```

In the code, the CLI calls `run_drift_check(project_dir, history_file, terraform_program)` in the status engine. In this version, the retry limits (3 failed in a row, 6 checks in total, 120 seconds per check, 24 hours for age) are fixed values, because they are all still proposed (Section 2.6).

**Inputs.**

| Input | Meaning and allowed values | Default |
|---|---|---|
| PROJECT_DIR | The folder that holds the Terraform files. It must exist and be a folder. I assume `terraform init` was already run there | None, it is required |
| --history FILE | The SQLite file that saves checks. It is created if it does not exist. It must be possible to open and write it | `.driftcheck/history.db` inside PROJECT_DIR (proposed) |
| --terraform PROGRAM | The program to run as Terraform. Tests point this at the fake Terraform | `terraform` |

**Output.** The tool prints four lines, or five when --terraform is not the default, and sets its own exit code. The tool's exit codes are separate from Terraform's exit codes.

```text
Status: <in sync | drifted | unknown>
Reason: <one sentence>
Checks run: <number>
Last good check: <UTC time> (<age>), <no changes | changes present> against the saved state   or   none
```

For in sync, the reason also says that two matching checks do not prove the readings were fresh. The age line adds `too old to trust` when the last good check is more than 24 hours old. The tool's exit code is 0 for in sync, 10 for drifted, 20 for unknown, and 64 for a usage error. These numbers are my own proposal. The idea is that any status other than in sync stops an automated job.

**State changes.** Each check adds one record to the history file, right after that check ends and before the next one starts. This happens even when the check failed. Nothing else is changed. The tool does not change infrastructure or Terraform's record of it (C2). Terraform may hold its state lock for a moment during a plan, which is Terraform's own behavior (HashiCorp plan page). Which checks count toward a status uses only the checks of the current run. Earlier runs only supply the last good check for the age line. A good check is one that ended with exit code 0 or 2, as defined in Section 2.

**Outcomes and errors.**

| Outcome | When it happens | Tool exit code | What is saved | What the caller does |
|---|---|---|---|---|
| in sync | The final two checks both ended with exit code 0 | 0 | Every check of the run | Nothing, the project matched |
| drifted | A good check ended with exit code 2 | 10 | Every check of the run | Look at the real servers and the files |
| unknown, failures | 3 failed checks in a row, or 6 checks in total without two 0 results in a row | 20 | Every check, with failures marked | Read the reason, then fix Terraform or the connection and run again |
| unknown, disagreement | A 0 was followed by a 2 | 20 | Every check of the run | Run again. Do not trust either result alone |
| unknown, history not saved | A check could not be saved. The tool stops at once | 20 | Every check saved before the failed save | Fix the history file problem, then run again |
| usage error | PROJECT_DIR is missing or not a folder, or the history file cannot be opened or has the wrong table version | 64 | Nothing, no check was run | Correct the arguments |

A check that runs longer than 120 seconds counts as failed, and Python's documentation says that when `subprocess.run` hits its timeout, the child process is killed and waited for (Python subprocess). A Terraform that cannot start counts as a failed check too. If checks failed before a result was reached, the reason line says how many failed. For unknown after failures, it names the reason of the last failure, which is timeout, Terraform could not be started, Terraform reported an error, or an unexpected exit code. When --terraform is not the default `terraform`, the report adds a fifth line, `Terraform program: <PROGRAM> (not the default)`.

**Concrete examples.** The values below are examples that show the format. They are not measured results. Examples 2, 3, and 5 leave out the program line to save space. The tool would print it there too if --terraform were not the default.

Example 1, ordinary case. The fake Terraform returns 0 then 0.

```text
$ driftcheck ./project --terraform ./fake_terraform
Status: in sync
Reason: Two checks in a row agreed. This does not prove the readings were fresh.
Checks run: 2
Last good check: 2026-11-20 15:00:03 UTC (just now), no changes against the saved state
Terraform program: ./fake_terraform (not the default)
```

The tool exits with 0. The history file gains these two records.

| Check | Started (UTC) | Exit code | Result |
|---|---|---|---|
| 1 | 2026-11-20 15:00:00 | 0 | no changes |
| 2 | 2026-11-20 15:00:03 | 0 | no changes |

Example 2, drift. The fake Terraform returns 2.

```text
Status: drifted
Reason: Terraform reported changes.
Checks run: 1
Last good check: 2026-11-20 15:10:00 UTC (just now), changes present against the saved state
```

The tool exits with 10.

Example 3, failure with an old saved check. The history file has a good check from 2026-11-19 09:00 UTC, and the fake Terraform returns 1, 1, 1.

```text
Status: unknown
Reason: Terraform failed 3 times in a row. Last failure: Terraform reported an error.
Checks run: 3
Last good check: 2026-11-19 09:00:00 UTC (30 hours ago, too old to trust), no changes against the saved state
```

The tool exits with 20. The three failed checks are saved too.

Example 4, usage error. The folder does not exist.

```text
$ driftcheck ./does-not-exist
Error: project folder not found: ./does-not-exist
```

The tool exits with 64. No status word is printed and nothing is saved.

Example 5, first run with no history. The history file is empty, and the fake Terraform returns 1, 1, 1.

```text
Status: unknown
Reason: Terraform failed 3 times in a row. Last failure: Terraform reported an error.
Checks run: 3
Last good check: none
```

The tool exits with 20, and the three failed checks are saved.

**Link to requirements.** run_drift_check carries out F1 (the check runner), F2 (one status word), F3 and F4 (the status engine's retry and confirm rules), F5 (the history store and the age line), C1 (in sync only after two 0 results), C3 (the freshness note), and C2 (only the refresh-only plan is ever run). The acceptance checks in Section 2.1 apply to it directly.

## 5.3 Interface details

These details were open in Assignment 3 and were decided in Assignment 4. Section 7.1 has the matching pseudocode.

| Detail | Decision | Reason | Status |
|---|---|---|---|
| History records | One table, `checks`, with the fields and rules in Section 6.2 | F5 needs the time and result of every check, and the rows must not contradict themselves | Decided |
| A failed save | Stop at once. Report unknown with the reason "could not save the history" and tool exit code 20 | F5 says every check is saved. A run that cannot be recorded cannot be explained later | Decided |
| Reasons for failure | Four reasons are saved and shown: timeout, not_started, terraform_error, and unexpected_exit | The engineer can tell "Terraform is not set up" from "Terraform reported an error" | Decided |
| Limits | They stay fixed values in the command line tool. `run_drift_check` takes optional values so tests can use short limits | Fewer options to explain and test. Command line options can come later | Decided and implemented |
| Two runs at once | Each run has a random run_id and counts only its own checks. A locked history file is a failed save | Keeps C1 true for each run. Still not a supported case (A4, Section 7.4) | Decided for C1. Overlap is a known limit |
| How Terraform is started | The child process gets PROJECT_DIR as its working folder, uses the three options, and is started without a shell | A folder name with spaces or symbols is not read as extra commands | Decided |
| When the last good check is read | At the start of the run, before any new check | The report never depends on reading the file again after the checks | Decided |
| Which program ran | The program is saved in every check row. The report adds a line when it is not the default | A fake Terraform must not pass as a real one without a sign (M1) | Decided |
| Timeouts and leftovers | Not decided. The tool treats a timeout as a failed check and never stops other processes or unlocks anything | With the fake, a timed out child was stopped (T3), but when the tool itself was killed, the fake's child kept running (T4). I do not know what a killed real Terraform does about its lock | Partly observed with the fake. Real Terraform is still open (Section 10.6) |
| Drift exit code | Not decided. The interface depends on other kinds of drift also giving exit code 2 | E2 showed it for a deleted local file, and T6 part d showed it for changed contents of that file | Observed for those two kinds. Other kinds are still untested |

# 6 Data structure design

This section says what the tool saves and what each saved item means. The tool saves one kind of record, called a check record, in one SQLite table. Everything else is either held in memory during a run or belongs to Terraform. Check records support F1 (the time and exit code of every check), F5 (the last good check and its age), and C1 (the rows show exactly which results a run used). I think of `history.db` as a logbook in a kitchen. Each check is one line in the book, written right after the look at the stove. Labels in this section are the same as before. Documented means a source says it, Observed means I saw it, Assumed means I am relying on it, and By design means I chose it. Section 9 says which by design items I later built and tested.

## 6.1 What exists and who owns it

| Item | What it means | Where it lives | Survives a restart? | Owner |
|---|---|---|---|---|
| Check record | One run of Terraform's refresh-only plan and what came back | The table `checks` in `history.db` | Yes, once committed | driftcheck (the history store) |
| Run | One use of the command, from the start to the printed status. It has no record of its own. Every check of the run carries the same run_id | Only as the run_id on saved check records | Only through those records | driftcheck (the status engine) |
| Run state | The results so far in this run, the count of failed checks in a row, and whether the last check was a 0 | Memory of the status engine | No. It is lost if the process stops | driftcheck (the status engine) |
| Prior good check | The newest good check for this project that was saved before this run started. A good check is a check that ended with exit code 0 or 2 | Read from `history.db` at the start of the run and held in memory | Yes, because it is a saved check record | driftcheck (the history store) |
| Terraform state file | Terraform's own record of the resources it manages | Terraform's folder | Yes | Terraform. driftcheck never reads or writes it (C2) |
| Command log of the fake Terraform | The commands the fake received, for tests | A file next to the fake | Tests only | The test setup |

I do not save the final status. A run's status can be worked out again from its saved checks with the rules in Section 7. Not saving it means the tool writes once per check and never writes a second time at the end, which could fail on its own.

## 6.2 The check record

A check record is one row in the table `checks`. It describes one run of Terraform's refresh-only plan. This is the table definition. `history.py` creates this table, and test T7 checked its rules (Section 10.6).

```sql
CREATE TABLE checks (
  check_id          INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id            TEXT    NOT NULL CHECK (length(run_id) > 0),
  seq               INTEGER NOT NULL CHECK (seq BETWEEN 1 AND 6),
  project_dir       TEXT    NOT NULL,
  terraform_program TEXT    NOT NULL,
  started_at        TEXT    NOT NULL,
  duration_ms       INTEGER NOT NULL CHECK (duration_ms >= 0),
  exit_code         INTEGER,
  result            TEXT    NOT NULL
                    CHECK (result IN ('no_changes', 'changes_present', 'failed')),
  failure_reason    TEXT
                    CHECK (failure_reason IN
                      ('timeout', 'not_started', 'terraform_error', 'unexpected_exit')),
  detail            TEXT    CHECK (length(detail) <= 200),
  UNIQUE (run_id, seq),
  CHECK (
    (result = 'no_changes'      AND exit_code IS 0 AND failure_reason IS NULL)
    OR (result = 'changes_present' AND exit_code IS 2 AND failure_reason IS NULL)
    OR (result = 'failed' AND failure_reason IS NOT NULL AND (
         (failure_reason IN ('timeout', 'not_started') AND exit_code IS NULL)
         OR (failure_reason = 'terraform_error' AND exit_code IS 1)
         OR (failure_reason = 'unexpected_exit'
             AND exit_code IS NOT NULL AND exit_code NOT IN (0, 1, 2))))
  )
);
-- the table version is stored with: PRAGMA user_version = 1;
```

The `IS` word in the rules is on purpose. In SQL, a plain `=` against an empty value gives neither true nor false, and a rule that gives neither lets the row in. Test T7 checked that the table refuses rows that contradict themselves, such as exit code 0 with result failed. It refused 9 of 9 such rows (Section 10.6).

| Field | Meaning | Type and allowed values | Example |
|---|---|---|---|
| check_id | A number SQLite gives in the order checks are saved. It is never reused | Whole number that goes up (integer) | 3 |
| run_id | Groups the checks of one run. It is a random text made at the start of the run | Text that is not empty (text) | `7c2e` (shortened here) |
| seq | The position of the check inside its run | Whole number, 1 to 6 | 2 |
| project_dir | The full path of the project folder that was checked | Text | `/Users/me/demo` |
| terraform_program | The program that was run | Text | `terraform` |
| started_at | When the check started, in UTC | Text in the form `2026-11-20T15:02:01Z` | `2026-11-20T15:02:01Z` |
| duration_ms | How long the check took, in milliseconds | Whole number, 0 or more | 2013 |
| exit_code | The exit code. It is empty when there is no exit code, because the check timed out or the program never started | Whole number or empty (integer) | 0 |
| result | What the check means. no_changes is exit code 0, changes_present is exit code 2, and failed is anything else | Text: no_changes, changes_present, or failed | no_changes |
| failure_reason | Why a check failed. It is empty unless the result is failed | Text or empty: timeout, not_started, terraform_error (exit code 1), or unexpected_exit (any other code) | timeout |
| detail | The first line of Terraform's error output, cut to 200 characters. It is empty when there is none | Text up to 200 characters | (the first line of the error) |

A **good check** means a check whose result is no_changes or changes_present. This one definition is used in Section 2, in the code, and in the query for the last good check.

**Sample records.** These rows are made up to show the format. They are not results from a running tool. I left out the columns project_dir, terraform_program, and duration_ms.

| check_id | run_id | seq | started_at | exit_code | result | failure_reason |
|---|---|---|---|---|---|---|
| 1 | a1f3 | 1 | 2026-11-19T09:00:00Z | 0 | no_changes | |
| 2 | a1f3 | 2 | 2026-11-19T09:00:04Z | 0 | no_changes | |
| 3 | 7c2e | 1 | 2026-11-20T15:00:00Z | | failed | timeout |
| 4 | 7c2e | 2 | 2026-11-20T15:02:01Z | 0 | no_changes | |
| 5 | 7c2e | 3 | 2026-11-20T15:02:05Z | 0 | no_changes | |
| 6 | d90b | 1 | 2026-11-20T15:10:00Z | 2 | changes_present | |

Run `a1f3` is the ordinary case from Section 2.2 (0 then 0). Run `7c2e` is the case I demonstrated (S1, Section 8). The rows in this example are illustrative, not saved test output. The first check timed out, then two checks returned 0, so the run ended in sync with three checks. Run `d90b` found drift on its first check. If I started a new run on this project now, the prior good check would be row 6.

## 6.3 Relationships and rules

- One run has 1 to 6 check records. Each check record belongs to exactly one run.
- One project folder can have many check records across many runs. The last good check is looked up by project_dir, so one history file can hold more than one project without mixing them.
- check_id shows the order checks were saved in. seq shows the order inside one run.

| Rule | Why it matters | Enforced by |
|---|---|---|
| D1. A failed check always has a failure reason. A check that is not failed never has one | The report must say why a check failed, and a good check must not look like a failure | The table (the CHECK rule) |
| D2. The exit code and the result agree. 0 is no_changes, 2 is changes_present, 1 is terraform_error, timeout and not_started have no exit code | A row that contradicts itself could produce a wrong last good check | The table (the CHECK rule) |
| D3. No two rows share the same run_id and seq | A check cannot be saved twice, and two runs cannot mix their rows if run_ids are different | The table (UNIQUE) and the random run_id (assumed to be different every time) |
| D4. seq is never above 6 | The run limit in F3 is 6 checks | The table, and the status engine, which stops at 6 |
| D5. started_at is UTC text in one format | Ages are worked out from it, and two formats would break the comparison | The history store, which writes it. The table cannot check the format |
| D6. Rows are never changed or deleted by driftcheck | History is a record of what happened. It is not a place to fix things | By design. The history store only has one insert and two reads |

**Invalid combinations.** The table refuses a row that breaks D1, D2, D3, or D4. A row that breaks D5 is only prevented because only one part of the code writes it. If someone edits the file by hand, the tool cannot tell (see misuse case M2 in Section 8). When the tool opens the history file, it checks that the table exists and that its version is 1. If not, it stops with a usage error and writes nothing.

## 6.4 Persistence, ownership, and retention

**Persistence.** The history store saves each check in its own transaction, right after the check ends and before the next check starts. A transaction is a group of database changes that either all happen or none happen. SQLite documents that this holds even after a crash or a power failure (SQLite, "SQLite Is Transactional"). Experiment E1 observed the crash case for a simple stand-in. In 5 of 5 runs, the child process was killed with SIGKILL and only the committed row was there when I reopened the file. I did not test a power loss.

**Ownership.** The history store is the only part that writes `history.db`. The status engine keeps the facts of the current run in memory. For the question "what happened in this run," the memory of the status engine is the authority. For the question "what was the last good check before this run," the file is the authority. If a save fails, the two can disagree, and then the run reports unknown (Section 7). Terraform owns its state file. The tool never touches it.

**Retention.** In these six weeks, the tool keeps every row and deletes nothing. A run saves at most 6 rows. If a scheduled job ran once an hour, that would be at most 144 rows a day. At a rough guess of 300 bytes a row, that is about 43 kilobytes a day. That size is a guess and I have not measured it. If someone deletes the history file, the next run acts like a first run and reports the last good check as none (Example 5 in Section 5.2). That is the honest answer, because nothing is known. A later version needs a rule for old rows, and the rule must never delete the newest good check of a project. That goes into Section 11.

## 6.5 How the report in Section 5.2 comes from the data

The interface in Section 5.2 and the records in Section 6.2 have to agree. This table shows where each part of the report comes from.

| Report part (Section 5.2) | Where it comes from | Field or variable |
|---|---|---|
| Status | The decision made by the status engine in this run. It is not saved | Return value of `run_drift_check` (Section 7.1) |
| Reason | The decision, plus the saved failure reasons of this run | failed_in_row, and failure_reason of the last failed check |
| Checks run | The number of checks made in this run | checks_run, which equals the highest seq saved for the run_id |
| Last good check, time | The newest good check, from this run if there is one, otherwise from before the run | started_at of last_good_this_run, or of prior_good |
| Last good check, meaning | What that check found | result (no_changes or changes_present) |
| Last good check, age and warning | The time now minus started_at. More than 24 hours, or a time in the future, gives "too old to trust" | started_at and the constant OLD_AFTER |
| Terraform program line | The program that ran, shown when it is not the default | terraform_program |
| Tool exit code | The status | 0, 10, 20, or 64 (Section 5.2) |

# 7 Algorithm design and execution

This section gives the steps of `run_drift_check`, the one critical operation from Section 5.2. It shows one normal sequence, two interrupted sequences, and what happens when activities overlap. It ends with the reason the tool cannot report in sync after a failed or disagreeing check. Think of someone who checks whether the stove is off. One look can be wrong, so they look twice, and they write each look in the logbook right away.

## 7.1 Pseudocode

The limits are the proposed values from Section 2.6. They are named constants so there is one place to change them.

```text
CONSTANTS (all proposed)
    MAX_FAILED_IN_ROW = 3
    MAX_CHECKS        = 6
    TIME_LIMIT        = 120 seconds per check
    OLD_AFTER         = 24 hours

RUN_DRIFT_CHECK(project_dir, history_file, terraform_program)
    if project_dir is not an existing folder:
        return USAGE_ERROR                                  # tool exit code 64
    open history_file and create the table if the file is new
    if the file cannot be opened or its table version is not 1:
        return USAGE_ERROR                                  # tool exit code 64

    run_id             = a new random text
    prior_good         = newest good check saved for project_dir, or none
    checks_run         = 0
    failed_in_row      = 0
    last_was_zero      = false     # true only if the check just before was exit code 0
    last_good_this_run = none

    repeat:
        check = RUN_ONE_CHECK(project_dir, terraform_program, TIME_LIMIT)
        checks_run = checks_run + 1

        if SAVE_CHECK(run_id, checks_run, check) fails:
            return UNKNOWN("could not save the history")    # tool exit code 20

        if check.result == failed:
            failed_in_row = failed_in_row + 1
            last_was_zero = false                           # a failure cancels an earlier 0
            if failed_in_row == MAX_FAILED_IN_ROW:
                return UNKNOWN("failed 3 times in a row")   # tool exit code 20
        else:
            failed_in_row      = 0
            last_good_this_run = check
            if check.result == changes_present:             # exit code 2
                if last_was_zero:
                    return UNKNOWN("two checks disagreed")  # tool exit code 20
                return DRIFTED                              # tool exit code 10
            else:                                           # exit code 0
                if last_was_zero:
                    return IN_SYNC                          # tool exit code 0
                last_was_zero = true

        if checks_run == MAX_CHECKS:
            return UNKNOWN("limit of 6 checks reached")     # tool exit code 20

RUN_ONE_CHECK(project_dir, program, limit)
    started_at = now in UTC, and start a timer
    command    = [program, "plan", "-refresh-only", "-detailed-exitcode", "-input=false"]
    run command as a child process, with project_dir as its working folder,
        with no shell, and wait up to limit seconds
    if the program could not be started:
        return failed, reason not_started
    if the limit passed:
        stop the child process
        return failed, reason timeout
    if exit code is 0:  return no_changes
    if exit code is 2:  return changes_present
    if exit code is 1:  return failed, reason terraform_error,
                               detail = first line of the error output, cut to 200 characters
    otherwise:          return failed, reason unexpected_exit
    # every return also carries started_at, the elapsed time, and the exit code if there is one

SAVE_CHECK(run_id, seq, check)
    begin a transaction
    insert one row into checks
    commit
    if anything went wrong, return failure. Otherwise return success

BUILD_REPORT(status, reason)
    last_good = last_good_this_run if it exists, otherwise prior_good
    print Status, Reason, Checks run
    print the Last good check line from last_good, or "none"
    if checks failed earlier in this run, say how many in the reason,
        and for unknown after failures, name the reason of the last failure
    add "too old to trust" if last_good is more than OLD_AFTER old,
        or if its time is in the future (the clock may be wrong)
    if status is in sync, add the note that matching checks do not prove freshness (C3)
    if terraform_program is not the default, add the Terraform program line
```

**In plain words.** The tool checks the arguments and opens the history. It remembers the newest good check from before this run, so it can show its age later. Then it runs checks one at a time and saves each one right away. After each check it asks what the run knows now. A failure cancels any earlier 0. A 2 means drifted, unless a 0 came right before it, in which case the two disagree. A 0 means in sync only if a 0 came right before it. If nothing decides the run, the tool stops after 3 failures in a row or 6 checks and says unknown.

**Resolved decisions in this pseudocode.** The prior good check is read at the start of the run, not at the end. This way the report never depends on reading the file again after the checks. If the save fails, the run stops at once and reports unknown. The check runner sets the working folder of the child process instead of passing a `-chdir` option. It also does not use a shell. This way, a folder name with spaces or symbols is not read as extra commands.

**Evidence labels.** By design: all of the pseudocode. Documented: the three Terraform exit codes (HashiCorp plan page), and that `subprocess.run` kills the child on a timeout (Python subprocess). Observed: a timed out stand-in was stopped in E1.

## 7.2 Normal sequence

The ordinary case from Section 2.2. The fake Terraform returns 0 and then 0, and the history file is new.

1. The CLI passes the arguments to `run_drift_check`. The folder exists, so the history store opens `.driftcheck/history.db` and creates the table.
2. The status engine reads the prior good check. There is none.
3. Check 1. The check runner starts the fake with the three options. It returns exit code 0, so the result is no_changes. The history store saves row 1 (run_id `a1f3`, seq 1). The engine sets last_was_zero to true.
4. Check 2. The same steps give exit code 0 and row 2 (seq 2). Because last_was_zero is true, the engine returns IN_SYNC.
5. The CLI prints the four lines, with the freshness note in the reason, and exits with 0.

The only state that changed is two new rows in `history.db`. Nothing else was written (C2).

```mermaid
sequenceDiagram
    participant E as Engineer
    participant C as CLI
    participant S as Status engine
    participant R as Check runner
    participant T as Terraform
    participant H as History store
    E->>C: driftcheck PROJECT_DIR
    C->>S: run_drift_check
    S->>H: read the prior good check
    H-->>S: none
    S->>R: run check 1
    R->>T: plan with refresh-only and a 120 second limit
    T-->>R: exit code 0
    R-->>S: no_changes
    S->>H: save check 1
    H-->>S: committed
    S->>R: run check 2
    R->>T: plan with refresh-only and a 120 second limit
    T-->>R: exit code 0
    R-->>S: no_changes
    S->>H: save check 2
    H-->>S: committed
    S-->>C: in sync, 2 checks run
    C-->>E: report and tool exit code 0
```

**Figure 3.** The normal sequence for two checks that both return 0, drawn in Mermaid. Time goes from top to bottom. Each check is saved before the next one starts.

## 7.3 Interrupted sequences

**Interruption A. A check hangs (the case I demonstrated, T3).** The fake Terraform hangs on the first call and then returns 0 and 0. This is the lost reading from my problem statement, in its simplest form.

1. Check 1 starts. Nothing comes back for 120 seconds.
2. The check runner stops the child process and returns failed with the reason timeout and no exit code. The history store saves row 3 (run `7c2e`, seq 1). The engine sets failed_in_row to 1 and last_was_zero to false.
3. Check 2 returns 0 and check 3 returns 0. They are saved as rows 4 and 5. After check 3, last_was_zero is true and the result is 0, so the engine returns IN_SYNC.
4. The caller sees: Status in sync, Checks run 3, and a reason that says one check failed earlier in this run. The run took a little over 120 seconds.

Surviving state is three rows, one of them failed. The tool does not hide the failure. The rows show it, and the reason line says it. The timeout told the tool that it stopped waiting. It did not tell the tool whether Terraform had finished reading the servers (Section 4.2). Because a refresh-only plan alone does not change anything (HashiCorp plan page), asking again is safe by assumption A2.

**Interruption B. The tool itself is killed.** The process is stopped after check 1 is saved and before check 2 ends. This could be a crash, a power loss, or SIGKILL.

```mermaid
sequenceDiagram
    participant S as Status engine
    participant R as Check runner
    participant H as History store
    participant D as history.db
    S->>R: run check 1
    R-->>S: exit code 0
    S->>H: save check 1
    H->>D: commit the row
    D-->>H: committed
    S->>R: run check 2
    Note over S,D: The tool is killed here
    Note over D: Row 1 is saved. There is no row 2 and no report was printed
    Note over S: A later run gets a new run_id and counts from zero
```

**Figure 4.** An interruption after the first check was saved. The saved row stays. The report and the status are never produced.

What the caller sees: nothing, because no status was printed. What stays saved: row 1, which is a good check. What the next run does: it starts a new run with a new run_id. It reads row 1 as its prior good check, and it needs two new 0 results of its own. The 0 from the killed run does not count toward in sync. This is on purpose, because that 0 is from an earlier moment. Experiment E1 observed the saved row staying after a kill for a simple stand-in. Whether the Terraform child process keeps running after the tool is killed is not known yet (Section 5.3).

## 7.4 Overlapping activities

Activities overlap in three places in this design.

| Overlap | What could go wrong | How the design handles it |
|---|---|---|
| The time limit passes at about the same moment Terraform finishes | The tool might record both a timeout and an exit code, or neither | The tool treats a check as one call that either returns or times out. Python's `subprocess.run` ends one of those two ways, and the check runner builds exactly one record from it. This is by design. T3 and T2 will exercise it |
| Two driftcheck runs on the same project at the same time | One run could count the other's 0 results | Each run has its own run_id and its own variables. The status uses only this run's variables and never reads other rows (Section 7.5). Terraform also holds a state lock during a plan, so a second plan at the same time is expected to wait or to fail with an error. An error becomes a failed check (HashiCorp plan page, documented in general, not tested) |
| Two runs write `history.db` at the same time | A save might fail | SQLite lets one writer in at a time. I assume, from Python's sqlite3 documentation, that a second writer waits a few seconds and then gets an error. The tool counts that as a failed save and reports unknown. T7 will test a failed save by fault injection, which means making the error happen on purpose |

Here is an example of two overlapping runs, X and Y, if Terraform's lock did not stop them. X gets 0 and Y gets 0. Then X gets 2, so X reports unknown, because its 0 and 2 disagree. Y then gets 0 and reports in sync, because its own two checks were 0. Rule C1 holds for both runs. But the two runs saw different things, and neither one knows. This is why A4 says one person runs the tool at a time, and why I list two runs at once as a limit and not as a supported case.

## 7.5 Why the tool cannot report in sync after a failure or a disagreement

There is exactly one place in the pseudocode that returns IN_SYNC. It needs two things. The check just finished must be a 0, and last_was_zero must be true. The variable last_was_zero starts as false. It becomes true in one place, after a 0 that did not decide the run. It becomes false after every failed check. A check with exit code 2 always ends the run, so the loop never continues past a 2. This means last_was_zero is true only if the check just before was a 0 in the same run. So when the tool says in sync, the final two checks of that run were both 0. That is rule C1.

Three more points follow from the pseudocode. First, the status uses only variables of the current run, so an old 0 in the history file, or a 0 saved by another run, can never count. Second, a failed save returns unknown before any rule that could return in sync. Third, a run can end after 6 checks without a decision, and that gives unknown. I have not run any test on these rules yet. Test T2 is the planned test, and part A tries every sequence of up to 6 results.

What this does not show: the tool cannot tell if two matching 0 results come from an old answer that repeats. That is rule C3 and the limit in Section 2.5.

## 7.6 Resource estimate

The slowest case is 6 checks of 120 seconds each. That is 6 x 120 = 720 seconds, or 12 minutes, the same number as in Decision 1. The common good case needs 2 checks, so it takes about two Terraform plans, where Approach B needs one. Measurement 2 (Section 10.6) measured it on one small project: about 0.18 seconds for one check and 0.36 seconds for the tool's two checks. Each save is one small insert, and I assume it is small next to a Terraform plan. A run saves at most 6 rows.

# 8 Failures and security

This section lists what can go wrong, what stays saved, what the caller sees, and what to do next. It starts with accidental failures and then covers misuse. The terms are the same as in Section 5.2. The tool exit codes are 0, 10, 20, and 64.

## 8.1 Adverse scenarios

| Scenario | State that may survive | What the caller sees | Recovery or response | Check |
|---|---|---|---|---|
| **S1. A check passes the 120 second limit** (selected to demonstrate) | A failed row with reason timeout. Earlier rows are untouched. Processes that Terraform started may still run, and a Terraform lock may remain. not tested on real Terraform (E1 limit) | A wait, then the normal result of the rules. If 3 failures happen in a row, unknown with exit code 20 and the last reason, timeout | The tool tries again up to its limits. If the result is unknown, the engineer looks for leftover Terraform processes and a lock before running again. The tool never kills other processes or unlocks anything (C2) | T3 with the fake. Then, on the real project, whether a killed Terraform leaves a lock (Assignment 5) |
| **S2. driftcheck is killed in the middle of a run** | Every check saved before the kill. Nothing for the check in progress | No status and no report | Run the command again. The next run starts fresh and does not count the earlier 0 (Section 7.3) | T4 |
| **S3. A check cannot be saved** (disk full, locked file, or no permission) | Rows saved earlier in the run. The failed row may be missing | Status unknown, reason "could not save the history," exit code 20 | Fix the file problem and run again. The tool stops at once and does not run more checks | T7 |
| **S4. Terraform cannot start** (not installed, wrong name, or no permission) | Failed rows with reason not_started and no exit code | Status unknown after 3 failed checks. The reason says Terraform could not be started and to check the program name or path | Install Terraform or fix the path. The three tries are fast and cause no harm, though they are useless | T8 part d (a program name that does not exist). A real wrong name is not tested separately |
| **S5. Terraform cannot get its state lock** | Failed rows with reason terraform_error and the first line of the error as detail | Status unknown after 3 failed checks, with the last reason | Wait, or find out who holds the lock. If a lock was left behind, the engineer decides about it. The tool never unlocks (C2) | T8 part a (a fake that returns exit code 1 with an error line). A real lock test is untested (Section 12) |
| **S6. Two runs at the same time on one project** | Rows from both runs, with different run_ids | Each run reports its own result, or one reports unknown because of a lock or a failed save | Run the tool once at a time. This is a limit, not a supported case (A4) | Not tested. Deferred to Semester II |

**Selected adverse case to demonstrate: S1, a check that hangs.** I chose it for three reasons. It is the lost reading from my problem statement in the simplest form. E1 already gave some evidence for the stop rule. And it shows the retry rule, a saved failure, and the C1 rule working together. In Assignment 5, I demonstrated it with the fake Terraform and a 2 second limit (T3, Section 10.6). The 2 second limit is set through an optional argument of `run_drift_check`, not on the command line, so I can test without waiting 120 seconds.

**Excluded conditions.** I make no claim for these cases. The whole disk is lost. Someone with write access to the project folder or the history file changes it on purpose. Terraform itself reports a wrong answer without an error (this is the old answer that repeats, covered in C3). A real cloud connection fails in some way I did not test. The sqlite3 module is missing from Python. The computer clock jumps. For each of these, the tool does not promise to detect the problem.

## 8.2 Misuse cases

The tool is a local command line program for one person. It has no login and no network part, so these cases are about wrong use more than attack. I still include them because a wrong in sync is the worst result for this tool.

| Possible misuse and affected asset | What the caller observes | Response in the design | Remaining limitation and check |
|---|---|---|---|
| **M1. Pointing --terraform at a different program.** For example a script that always exits 0. The affected asset is trust in the word in sync | A normal in sync report, with an extra Terraform program line that names the program | The tool records the program in every check row. When the program is not the default `terraform`, the report adds a line that names it. The child process is started without a shell, so odd characters in a path are not read as extra commands | The tool cannot tell a real Terraform from a script that acts like one. T1 and T3 use the fake on purpose, so the report line must show it. Check in T1 that the line appears |
| **M2. Editing the history file or changing the computer's clock.** For example, so an old good check looks new. The affected asset is the last good check and its age | A last good check time that looks wrong. A time in the future is flagged. A hand edit that keeps the rows valid looks normal | The age is worked out from the saved time, and the report always prints the time itself. A time in the future is shown as too old to trust. The table refuses rows that contradict themselves (Section 6.3) | Someone who edits a valid row by hand cannot be detected. Check in T7 that a contradicting row is refused and a future time is flagged |
| **M3. Saving sensitive text in the history.** Terraform's error text might contain a name or value from the project. The affected asset is information in the project | Nothing in the report. The text is only in the history file, in the detail field | The tool saves only the first line of the error output, cut to 200 characters, and never the plan output | A first line can still contain a name. The history file stays on the same computer and it is not sent anywhere. I do not use real credentials in tests. Check by reading the saved detail in T3 and T8 |

**What is implemented, simulated, and untested.** Implemented and observed with the fake Terraform: the timeout rule (T3), the kill and rerun case (T4), the refused contradicting rows and flagged future time (T7), failed saves by fault injection (T7 part 3), and the wrong program name (T8). The failures are simulated by the fake, so they do not show what real Terraform does. Untested: a real Terraform error or held lock, a killed real Terraform, a second writer to the history file, and a hand edit that keeps a row valid (M2). The saved error line (M3) was checked with the fake only.


# 9 Implementation and feasibility

## 9.1 Smallest implementation path

The smallest working path is one run of `driftcheck` on one project folder, using the fake Terraform for most tests and real Terraform for T6. I built it in the steps below, and each step can be run before the next one. I ran the tests on my Mac. The statuses use the course words: implemented, observed, blocked, and planned.

| Step | What I build | Needs first | Done when | Requirements | Tests | Status |
|---|---|---|---|---|---|---|
| 1 | The fake Terraform. It reads a list of results, one per line (0, 1, 2, or hang), returns the next one on each call, and logs every command it receives (Section 10.1) | Nothing | I run it by hand and the log shows the codes and commands | F1, C2 | Used by T1 to T5 | Implemented (`tests/fake_terraform.py`). Observed in T1 to T5 (Mac) |
| 2 | The status engine's rules, as one function that takes a list of results (Section 7.1) | Nothing (it takes a list of results) | The examples in Section 2.2 give the expected status words, and a stand-in that returns 0 twice still gets the freshness note | F2, F3, F4, C1, C3 | T2 part A, T5 | Implemented (`engine.py`, class `Rules`). Observed in T2 part A (Mac) |
| 3 | The check runner, which starts a program with a time limit and builds one check record | Step 1 | A stuck fake is stopped at the limit and counts as a failed check | F1, F3 | T3 | Implemented (`runner.py`). Observed in T3 (Mac) |
| 4 | The history store in SQLite, with the table in Section 6.2 | Nothing | A saved check is still there after the program is closed and run again, and a contradicting row is refused | F5 | T1, T4, T7 | Implemented (`history.py`). Observed in T4 and T7 (Mac) |
| 5 | The CLI that joins the parts and prints the report | Steps 2, 3, and 4 | One command on the fake gives the output in Section 5.2, Example 1 | F1 to F5 | T1, T8 | Implemented (`cli.py`). Observed in T1 and T8 (Mac) |
| 6 | One small real Terraform project with local resources, using the E2 project | Step 5 | The tool runs on it and I compare its status with the drift I know about, because I made the change myself (A1, A3, A5) | A1, A3, A5, C2 | T6 | Implemented. Observed in T6 on the E2 project with real Terraform (Mac) |
| 7 | The one-shot wrapper (Approach B) as a baseline, about 20 lines | Step 3 | It gives one status word from one check, using the same check runner | Baseline for Section 10.5 | T2 part B and T6 | Implemented (`baseline_b.py`). Observed in Measurement 1 and Measurement 2 (Mac) |

**Automated check.** The course asks for the working path to run in continuous integration (CI), which means a service runs checks automatically when I push to the repository. The file .github/workflows/ci.yml runs the tests with the fake Terraform. They need no Terraform program and no cloud account. The workflow driftcheck-ci ran in GitHub Actions on December 14, 2026 and passed 16 tests at commit `60e3f07`. The result and its limits are in Section 10.6. The same tests can be repeated locally with the test command in [README.md](README.md).

**Layout.** The code is in `src/driftcheck/` and the tests in `tests/`, next to DESIGN.md. The folder `evidence/` keeps raw output. [README.md](README.md) has the run instructions.

**Status at the end of Assignment 6.** All seven steps are implemented and were observed on my Mac. The CI check also ran on December 14, 2026 (Section 10.6). Assignment 6 changed this document and added the CI record. I did not change the code or rerun the Mac tests.

## 9.2 Feasibility experiment E1: timeouts and saved history

**Question.** The design depends on two things I was not sure about. First, when the check runner's time limit passes, does the Terraform process really stop, so that F3 can count a long check as failed? Second, if the tool is stopped in the middle of a run, do the checks that were already saved stay in the history file, and is a check that was never committed absent? If the first answer is no, F3 is not safe. If the second is no, F5 and Decision 2 are in trouble. I chose this because both answers affect the core of the tool, and I can test them without Terraform.

**Procedure.** I wrote a Python script, `evidence/e1_timeout_and_history.py`, and ran it in the terminal on my laptop. The laptop runs macOS 26.6 (Darwin 25.6.0), with Python 3.9.6 and SQLite 3.51.0. The script has two parts.

- Part A. A shell script stands in for a stuck Terraform. It saves its process ID and then sleeps for 30 seconds. My script runs it with `subprocess.run` and a 2 second limit, catches the timeout, measures the time, and checks if that process is still running.
- Part B. A child Python process saves one row in a committed transaction. It then inserts a second row without committing and sleeps. The parent kills the child with SIGKILL, opens the history file again, and lists the rows. This was repeated 5 times with a new file each time.

**Evidence.** This is the output, and the full file is [evidence/e1-experiment.txt](evidence/e1-experiment.txt). It was recorded on November 20, 2026.

```text
Python 3.9.6 | sqlite library 3.51.0

== Part A: timeout on a stuck child process ==
TimeoutExpired raised: True
elapsed seconds: 2.01 (limit was 2)
child pid 13346 still running after timeout: False

== Part B: history rows after the process is killed ==
run 1: child killed with SIGKILL, rows found after reopening: ['committed row']
run 2: child killed with SIGKILL, rows found after reopening: ['committed row']
run 3: child killed with SIGKILL, rows found after reopening: ['committed row']
run 4: child killed with SIGKILL, rows found after reopening: ['committed row']
run 5: child killed with SIGKILL, rows found after reopening: ['committed row']
all 5 runs kept only the committed row: True
```

**Finding.** Both things held in this setup. A timed out child was stopped, so a long check can be treated as a failed check. A row that was committed before a kill was still there when the file was opened again, and an uncommitted row was not. This matches what the SQLite and Python documentation say, so it supports Decision 2 and F5.

**Limits.** The stand-in is a simple shell script. Real Terraform starts other processes, and the Python documentation only says the child it started is killed, so I have not shown that those other processes stop. I did not test a power loss or an operating system crash, or whether a killed Terraform leaves a state lock behind. I only ran it on one laptop. Five runs show that it worked, not that it always works.

**Resulting decision.** I keep Decision 2 and the check runner design, where a timeout counts as a failed check and each check is saved as soon as it ends. I added the two open items about Terraform's own processes and its state lock to Section 5.3, They are still untested on real Terraform and are deferred to Semester II (Section 11.5).

## 9.3 Feasibility experiment E2: exit codes and JSON output on drift (A1, A2, A5)

**Question.** Does `terraform plan -refresh-only -detailed-exitcode` return exit code 0 when nothing changed and exit code 2 when something was changed outside Terraform? Does a failed run give exit code 1? Does the `-json` option print a resource_drift message? Does running the plan twice in a row give the same result? This is the most important question because F2, F4, and C1 depend on the exit code, and Decision 1 chose the exit code as the first signal.

**Procedure.** I ran this on my laptop. It runs macOS 26.6. I used Terraform v1.17.2 (darwin_arm64) and the hashicorp/local provider v2.9.1. The test project has one `local_file` resource, so no cloud account is needed (A3). The setup is in `evidence/a1-project/main.tf`, and the script `evidence/run_a1.sh` runs the steps and saves the output.

1. Run `terraform init` and `terraform apply` to create `demo.txt`.
2. Run `terraform plan -refresh-only -detailed-exitcode -input=false` (Run 1, no change).
3. Delete `demo.txt` by hand, outside Terraform.
4. Run the same plan command twice (Runs 2 and 3).
5. Run it again with `-json` added and count the lines that mention resource_drift (Run 4).
6. Run the same plan with `-chdir` pointing at a folder that does not exist (Run 5, a failure).

**Evidence.** The full output is in [evidence/a1-experiment.txt](evidence/a1-experiment.txt). It was recorded on the evening of November 20, 2026, New York time. The file's own header shows 2026-11-21T01:22:50Z, which is the same moment in UTC.

| Run | What I did | Exit code | What the output showed |
|---|---|---|---|
| 1 | No change | 0 | "No changes. Your infrastructure still matches the configuration." |
| 2 | After deleting `demo.txt` by hand | 2 | "Objects have changed outside of Terraform" and `local_file.demo has been deleted` |
| 3 | Same command again | 2 | The same output as Run 2 |
| 4 | Same command with `-json` | 2 | One line with type resource_drift, "Drift detected (delete)" |
| 5 | `-chdir` to a folder that does not exist | 1 | "Error handling -chdir option: chdir does-not-exist: no such file or directory" |

After the runs, I also opened `terraform.tfstate`. It still lists `local_file.demo` (serial 1) even though `demo.txt` was gone, so the plans did not update the state.

**Finding.** A1 held in this test. The exit code was 0 for no change, 2 for a change made outside Terraform, and 1 for a failed run. So the tool can tell a changed project from a failed check by the exit code. A5 held too, because the JSON output had a resource_drift message for the deleted file. A2 held in this case. Running the plan again gave the same exit code and output, and the state file was not changed.

**Limits.** I only tested one kind of drift, a deleted local file. I did not test a changed setting on an existing resource in E2 (T6 part d later tested one, see Section 10.6), and at that point I did not know whether changing the contents of the file counts as drift for this provider. T6 part d showed that it does. I also did not test cloud resources, a lost connection, a lock held by another run, or a slow run. The failure in Run 5 is an easy error, a missing folder. This is one Terraform version, one provider version, and one laptop, and I repeated the plan only twice. A real cloud service could act differently.

**Resulting decision.** I keep Decision 1 and use the exit code as the first signal. The resource_drift messages stay as the fallback, and now I know they work for a deleted resource. I updated assumptions A1, A2, and A5 in Section 2.4. I tested changed file contents in T6 part d (Section 10.6), and it also gave exit code 2.

## 9.4 The working path and what is reused, simulated, incomplete, or blocked

**The path.** `driftcheck PROJECT_DIR --history H --terraform FAKE` checks the folder, opens the history file, runs the fake Terraform with the three options, saves a row for each check, applies the rules from Section 7, and prints the report from Section 5.2 with the tool exit code. The fake Terraform is a Python script that returns results from a file and logs every command. A normal run is T1 and the hang run is T3 (Section 10.6). The run instructions are in [README.md](README.md). The code is about 330 lines of Python (standard library only) and works with Python 3.9 syntax. The tests ran on Python 3.9.6 on my Mac.

| Part | Status | Notes |
|---|---|---|
| CLI, status engine, check runner, history store | Implemented | Section 5.1 had these four parts and the code has the same four files |
| SQLite table (Section 6.2) | Implemented and reused | The table is the one in Section 6.2. SQLite and Python's `sqlite3` module are reused |
| Fake Terraform | Simulated | A Python script. It cannot show what real Terraform does |
| Real Terraform on the E2 project (step 6, T6) | Observed | Ran on my Mac with Terraform v1.17.2. Raw output is in `evidence/t6-mac.txt` |
| Timing measurement 2 | Observed | 10 runs each of the baseline and the tool on the E2 project. Raw output is in `evidence/measurement2-mac.txt` |
| CI check | Observed | Passed in GitHub Actions on December 14, 2026 at commit 60e3f07: 16 tests OK, fake Terraform only (Section 10.6) |
| Command line options for the limits | Deferred | Limits are fixed values. Tests set them through `run_drift_check` |
| Stopping a killed tool's child process | Incomplete | T4 shows the child keeps running when the tool is killed (Section 10.6) |
| Two runs at once (S6) | Not tested | A known limit |

## 9.5 Reconciling Sections 4 to 8 with the code

The design was compared with the code. These are the differences and what was done about them.

| Item | Design said | Code does | Action |
|---|---|---|---|
| Where the rules live | Section 7.1 shows them inside `RUN_DRIFT_CHECK` | The rules are one class, `Rules`, used by both the run loop and the test that tries every sequence | Kept. A first draft had the rules in two places, so T2 part A would not have tested the code that runs. I fixed that before running the tests |
| Wording of the reasons | Section 5.2 gave example text | The code prints that text. For in sync after a failure, it adds `N check(s) failed earlier in this run.` | Section 5.2 examples are still correct. Section 7.3 said "one check failed earlier", and the code says `1 check(s) failed earlier` |
| The saved error line | The first line of Terraform's error output | The first line that has a letter or a digit, with box characters removed | Changed. A real Terraform error may start with a line of box characters. That is an assumption and I have not seen it, so a real Terraform error has not been produced yet, so it is still unchecked |
| Age wording | "just now", "30 hours ago" | Under 60 seconds is "just now", then minutes, then hours | Same as the examples. Not tested at the edges |
| Errors when opening the history | A usage error, exit 64 | Same, for a missing folder, a file that is not a driftcheck file, and a file that is not a database | Matches (T8) |
| Failed save | Stop at once, unknown, exit 20 | Any error while saving stops the run with unknown and exit 20 | Matches (T7 part 3, by fault injection only). A real locked file is not tested |
| Report shows check times | Before Assignment 6, C3 and T5 said the report shows the times of the checks | The report shows only the time of the last good check, and the note says the readings are not proved fresh | Resolved in Assignment 6 by changing the wording of C3 and T5 to match the code. The code was not changed |
| Lock message in the report | Section 2.2 had a row where the report says another run held the lock | The report says Terraform reported an error. The first error line is saved in the history only, as M3 says | Section 2.2 row changed to match |
| Overlap in Section 7.4 | By design | Nothing built for it | Still a known limit |

# 10 Testing and verification

This section plans the tests and reports their results. **The expected results in 10.3 and 10.4 were written in Assignment 4, before any code existed, except the T5 wording, which I changed in Assignment 6 and mark where it appears.** Section 10.6 has the actual results next to them. I ran them on my Mac. A test passes only if the actual result matches what I wrote, or if I explain a change in the design.

## 10.1 How the tests work

The **fake Terraform** is a small script that stands in for Terraform. It reads a results file with one result per line. A result is 0, 1, 2, or hang. Each time the tool starts it, the fake returns the next result. A hang means it sleeps for 30 seconds and does not return, like the stuck stand-in in E1. The fake also adds one line to a command log file for every call, with the arguments it received. A test can therefore check what the tool asked for and how many times, without trusting the tool's own history. For a failed check with exit code 1, the fake can print one error line, so I can test the detail field.

Each test starts from a fresh temporary folder and a new history file. T4 and T6 keep the history on purpose, because they test recovery and not a clean start. Resetting a history file is not evidence that saved checks survive a restart. T4 is that evidence.

## 10.2 Which test checks which requirement

| Requirement | Design explanation | Test | Status |
|---|---|---|---|
| F1 Run a check with the three options and record it | Section 5.2, Section 7.1 (RUN_ONE_CHECK) | T1, T6 | Observed (T1 with the fake, T6 on real Terraform) |
| F2 Print exactly one status word | Section 5.2, Section 7.1 | T1, T2, T8 | Observed (fake) |
| F3 Retry, with limits and the 120 second rule | Section 7.1, Section 7.3 | T2, T3 | Observed (fake) |
| F4 Confirm before in sync | Section 7.1, Section 7.5 | T1, T2 | Observed (fake) |
| F5 Save every check, show the last good check and its age | Section 6, Section 7.1 | T1, T4, T7, T8 | Observed (fake) |
| C1 In sync only after two 0 results | Section 7.5 | T2, T4 | Observed (fake) |
| C2 Never change infrastructure or Terraform's record | Section 7.1 (only one command is ever built) | T1, T6 | Observed. T1 command log (fake). T6 state checksum, unchanged for runs (a) and (b) |
| C3 Matching results are not proof of freshness | Section 5.2, Section 7.5 | T5 | Observed (fake) for the freshness note and the last good check time. Wording changed in Assignment 6 (Section 10.6) |
| Q1 Zero false in sync in 100 randomized runs (sequence rules only) | Section 7.5 | T2 part B | Observed (fake). Sequence rules only |
| A1, A5 Exit code 2 and resource_drift for drift | E2, Section 9.3 | T6 | Observed in E2 and T6 for a deleted file and for changed contents of a local file. Other kinds of drift are not tested |

## 10.3 Test specifications

### T1. Normal operation (F1, F2, F4, F5, C2)

**Setup.** A new temporary folder as the project, an empty history file, and a fake Terraform with the results 0 and 0. The default limits. I record the code revision and the Python version.

**Procedure.** Run `driftcheck PROJECT_DIR --history H --terraform FAKE`. Then read the printed output, the tool's exit code, the command log, and every row of the history file. Then run the tool again with the results 0 and 0 and look at the last good check line.

**Expected result.**

- The output has `Status: in sync`, `Checks run: 2`, and a reason with the freshness note. The Last good check line shows the start time of check 2 and "just now". It has a Terraform program line, because the fake is not the default program.
- The tool's exit code is 0.
- The command log has exactly 2 lines. Each line is `plan -refresh-only -detailed-exitcode -input=false`. There is no apply, no refresh, and no destroy.
- The history has exactly 2 rows with seq 1 and 2, the same run_id, exit code 0, and result no_changes.
- After the second run, the history has 4 rows with two run_ids, and the Last good check line shows a time from the second run.

**Limit.** This is the ordinary path with the fake. It does not show anything about overlapping runs, restarts, or real Terraform.

### T2. The correctness rule (C1, Q1, F3, F4)

**Setup.** Two parts, because they answer slightly different questions. Part A runs the status engine on in-memory lists of results, without the check runner. Part B runs the whole tool with the fake and a 1 second limit.

**Procedure.** Part A gives the engine every sequence of results made from 0, 1, 2, and a timeout, up to length 6. The engine stops reading as soon as it decides. Part B runs 100 randomized sequences of the same four results. I record the random seed so the 100 runs can be repeated. For every run, the test reads what the fake actually returned from its command log, and not from the tool's history.

**Expected result.**

- Part A. Every sequence in the Section 2.2 table gives the status shown there. Whenever the engine says in sync, the last two results it used are both 0. The engine never asks for a 7th result.
- Part B. In 100 of 100 runs the output has exactly one status word. In 0 of 100 runs the output is in sync while the last two results from the fake were not both 0. The number of history rows for each run equals the number of fake calls. A run that times out stays in the 100.

**Limit.** This tests the sequence rules only. It does not show that real servers were read correctly, and it cannot catch an old answer that repeats (C3). A hundred random runs do not cover every sequence, which is why Part A covers all of them for the rules alone.

### T3. A check that hangs (S1, the selected adverse case; F3, F5, C1)

**Setup.** A fake with the results hang, 0, 0. The time limit is 2 seconds, set through the optional argument of `run_drift_check`. A fresh history file. A variant, T3b, uses hang, hang, hang.

**Procedure.** Run the tool and time it. Read the output, the exit code, and the history rows. Look for the fake's sleeping process by its process ID, as E1 did.

**Expected result.**

- T3. `Status: in sync`, `Checks run: 3`, exit code 0. The reason says that 1 check failed earlier in the run. The history has 3 rows. Row 1 is failed with reason timeout and an empty exit code. Rows 2 and 3 are no_changes. The run takes about 2 seconds plus a little more, and it is well under 10 seconds. The fake's sleeping process is not running after the timeout.
- T3b. `Status: unknown`, `Checks run: 3`, exit code 20, and the reason names timeout. The history has 3 failed rows. The run takes about 6 seconds.

**Limit.** The fake is a simple script. E1 had the same limit. It does not show that real Terraform and its child processes stop, or that a killed Terraform leaves no lock.

## 10.4 Other tests

| Test | Requirement or scenario | Setup and procedure | Expected result |
|---|---|---|---|
| **T4. Kill and rerun** | S2, C1, F5 | The fake returns 0 on the first call and then hangs. When the command log shows 2 calls, I stop the tool with SIGKILL. Then I run the tool again with a fake that returns 0 and 0 | After the kill, the history has 1 row (no_changes), and nothing was printed. After the rerun, the output is in sync with `Checks run: 2`, not 3. The history has 3 rows with two run_ids, and the last good check is from the second run. I expect the fake's child process to keep running until its sleep ends, because Python only stops a child on its own timeout. I will write down what I see, and I do not count it as a pass or a failure |
| **T5. A stale value that repeats** | C3 | The fake returns 0 and 0, and I pretend the answer is old | The output is in sync. It has the freshness note and the time of the last good check. (Written in Assignment 4 as "both check times", and changed in Assignment 6 to match the report.) The test passes if the note is there. It does not show that the tool detects old answers. It cannot, and the note says so |
| **T6. A real project with known drift** | A1, A5, C2, Q1 check | The E2 project with real Terraform. (a) No change. (b) Delete `demo.txt` by hand and run again. (c) Compare a checksum of `terraform.tfstate` before and after all runs. (d) Change the contents of `demo.txt` by hand and run again | (a) in sync, exit code 0, 2 checks. (b) drifted, exit code 10, 1 check. (c) The checksums are the same. (d) I have no expectation, because E2 did not test it. If Terraform returns exit code 2 the tool says drifted. If it returns 0 for a changed file, A1 fails for that kind of drift and F4 must change. Either result is recorded |
| **T7. History rules** | D1 to D3, M2, S3, F5 | Part 1. Try to insert rows that break the rules, such as exit code 0 with result failed. Part 2. Save a check with a time in the future and run the report. Part 3. Make the second save fail on purpose with fault injection, and run the tool with the results 0 and 0 | Part 1. The table refuses every contradicting row and accepts the valid ones. Part 2. The Last good check line says too old to trust. Part 3. `Status: unknown`, reason "could not save the history", `Checks run: 2`, exit code 20, and 1 saved row |
| **T8. First run, usage errors, and Terraform cannot start** | F5, S4, Example 4, Example 5 | (a) An empty history and the results 1, 1, 1 (with an error line on each). (b) A folder that does not exist. (c) A history file that is not a driftcheck file. (d) `--terraform` names a program that does not exist | (a) `Status: unknown`, `Last good check: none`, exit code 20, 3 failed rows with the error line saved in detail. (b) and (c) The tool prints an error, exits with 64, writes no row, and prints no status word. (d) `Status: unknown`, `Checks run: 3`, exit code 20, 3 failed rows with reason not_started and no exit code, and a reason that says Terraform could not be started |

## 10.5 Baseline and measurement

**Comparison question.** Does the checked wrapper (Approach C) give a wrong status less often than the one-shot wrapper (Approach B)? What does the extra checking cost in time? Approach A, the manual plan, cannot be automated, so B is the baseline that I can run on the same inputs.

**Measurement 1. Wrong statuses.** I use the same 100 random sequences from T2 part B, in the same order, for both B and C. The reference status for each sequence comes from the rules written in F3 and F4 (Section 2.1), applied to the sequence. The plan said by hand, but a separate function applies them by looking at the end of the results so far. It is not the tool's own code (Section 10.6). For each tool I count the runs where its status differs from the reference. I report both counts out of 100, and I list the sequences that differ. Timeouts stay in the 100. My expectation is 0 for C. For B, I expect some, for example a sequence that starts 0, 2. I will not guess how many.

**Measurement 2. Time.** On the E2 project with real Terraform and no change, I run B and C 10 times each, taking turns. For each run I record two things. One is the seconds from the start of the command to the printed status, measured with a timer in the test script. The other is the number of Terraform calls from the command log. I report all 10 values for each, and the smallest, the middle, and the largest. My expectation is that C takes about twice as long as B, because C needs two checks and B needs one. That is my reasoning, not a measurement. Runs that fail are kept and listed.

**Workload and environment.** My MacBook Air with an M2 chip, macOS 26.6, Python 3.9.6, SQLite 3.51.0, Terraform v1.17.2, on battery power (`evidence/environment-mac.txt`). The E2 project uses one `local_file` resource from hashicorp/local. The fake Terraform is used for the correctness tests, and real Terraform for T6 and Measurement 2. Measurement 1 used seed 2026.

**Measurement units and populations.** Counts of runs for Measurement 1, and seconds for Measurement 2. Failed and timed out runs stay in every count.

## 10.6 Actual results, limits, and next test

**Who ran what, and where.** I ran every test below on my MacBook Air with an M2 chip, macOS 26.6, Python 3.9.6, SQLite 3.51.0, and Terraform v1.17.2 (darwin_arm64), on battery power. Raw output is in [evidence/environment-mac.txt](evidence/environment-mac.txt), [evidence/tests-run.txt](evidence/tests-run.txt) (T1 to T5, T7, T8, and T2 part A), [evidence/t2b-and-baseline-mac.txt](evidence/t2b-and-baseline-mac.txt) (T2 part B and Measurement 1, seed 2026), [evidence/t6-mac.txt](evidence/t6-mac.txt) (T6), and [evidence/measurement2-mac.txt](evidence/measurement2-mac.txt) (Measurement 2). **Code revision.** The run was made from an unzipped folder and not a git checkout, so `tests-run.txt` says "not a git checkout". The committed files are the files that ran, as long as no source file changed after the run. To repeat the run, use the commands in [README.md](README.md).

| Test | Expected (Section 10.3 and 10.4) | Actual | Result |
|---|---|---|---|
| T1 normal | in sync, 2 checks, exit 0, freshness note, program line, command log has exactly 2 plan lines, 2 rows, then 4 rows with two run_ids after a second run | Matched, except two items the test did not check by program: that the last good check line showed the time of check 2, and the second run's time after the second run | Pass for what was checked |
| T2 part A | Every sequence gives the Section 2.2 status. In sync only after two 0 results. Never a 7th result | The 7 examples from Section 2.1 and 2.2 matched. For every sequence of length 1 to 6 over 0, 1, 2, and timeout, in which the rules decide, they never said in sync without two 0 results at the end. The test counted 5,347 sequences, of which 697 were in sync. Sequences are counted once for each length, so the same start can appear more than once | Pass |
| T2 part B | 100 of 100 with one status word. 0 of 100 false in sync. Rows equal fake calls | 100 of 100 had one status word. 0 of 100 false in sync. 0 of 100 had rows not equal to fake calls. Seed 2026, limit 1 second, 110 seconds in total. The test counted the fake's calls from its command log and took the results from the configured list, because the log records commands and not results. The plan said to read the results from the log | Pass, with that method change |
| T3 hang, then 0, 0 | in sync, 3 checks, exit 0, rows: timeout, 0, 0, about 2 seconds, sleeping process gone | in sync, 3 checks, exit 0, rows: failed with timeout and no exit code, then two no_changes. **2.12 seconds** for a 2 second limit. The fake's sleeping process was not running afterwards. The reason said `1 check(s) failed earlier in this run` | Pass |
| T3b hang x3 | unknown, 3 checks, exit 20, reason names timeout, about 6 seconds | Matched. **6.04 seconds**, 3 rows with reason timeout | Pass |
| T4 kill and rerun | 1 row after the kill and no output. After the rerun, in sync with 2 checks, 3 rows with two run_ids. I expected the fake's child to keep running | 1 row and no output after the kill. The rerun gave in sync, 2 checks, 3 rows, two run_ids. **The fake's sleeping child was still running after the tool was killed.** I recorded it and did not count it as pass or fail | Pass for the rows and status. The last good check line after the rerun was not checked. Leftover process observed |
| T5 stale value | in sync with the freshness note and both check times (original wording, changed in Assignment 6 to the last good check time) | The freshness note was in the output, with the time of the last good check only. It did not show both check times. The note says the readings are not proved fresh, not that the tool cannot detect an old answer that repeats | Partial against the original wording. After the wording change in Assignment 6, the output I observed matches T5 and C3. I did not rerun the test, and the code did not change |
| T7 history rules | Part 1 refuses contradicting rows. Part 2 flags a future time. Part 3 gives unknown, 2 checks, exit 20, 1 saved row | Part 1: all 6 valid rows accepted and all 9 contradicting rows refused. Part 2: `too old to trust` printed for a time in 2099. Part 3 (fault injection): unknown, `could not save the history`, 2 checks, exit 20, 1 saved row | Pass |
| T8 first run and errors | (a) unknown, none, exit 20, error line saved. (b) and (c) exit 64, no status, no row. (d) unknown, 3 rows with not_started | All matched. A history file with a wrong table and a file that was not a database both gave exit 64. The fake was not started for the wrong-table file (checked). For the missing folder and the file that was not a database, only the exit code was checked | Pass |
| T6 real project | (a) in sync, exit 0, 2 checks. (b) drifted, exit 10, 1 check. (c) same checksums. (d) no expectation | (a) in sync, 2 checks, exit 0. (b) drifted, 1 check, exit 10. (c) the state file checksum was `49746569c4f3e358` before and after runs (a) and (b). (d) **drifted, 1 check, exit 10**. The saved rows show Terraform exit code 2 for (b) and (d). The checksum was not taken again after (d), and the state was changed on purpose by an apply between (b) and (d) | Pass. (d) is a new finding: changed contents also give exit code 2 |

**What T6 part d means.** In Section 10.4 I wrote that if Terraform returned exit code 2 for changed contents, the tool says drifted, and if it returned 0, A1 fails for that kind of drift. It returned 2, so A1 holds for this kind of drift too. It was one resource type (`local_file`), one change, and one Terraform version. Other kinds of drift are not tested.

**Measurement 1. Wrong statuses (baseline B against checked wrapper C).** The 100 sequences are the ones from T2 part B, with the same seed. The reference status comes from the F3 and F4 rules. It is a separate function that looks at the end of the results so far, and not with counters like the tool. It was not computed by hand.

| Tool | Statuses that differ from the reference (out of 100) | Said in sync when the first two results were not both 0 |
|---|---|---|
| C, the checked wrapper | 0 | 0 |
| B, the one-shot wrapper | 43 | 16 |

Units are runs. Timeouts stay in the 100. The 43 for B includes sequences where B said unknown or drifted after one result and the reference had more checks to use. So that number mostly shows that B has no retry, not that B is wrong for every difference. The 16 false in sync results are the important ones, for example the sequence `0 2 hang hang 2 2` where B saw only the first 0. The full list of 43 is in the evidence file. **Limits.** The tool, the reference, and the tests were all written together, so a shared misreading of F3 or F4 is possible. The 7 sequences in my Section 2.2 table were also coded as examples in T2 part A, and they passed. The fake cannot show an old answer that repeats. The sequences are random with my choice of how often each result appears, so the 43 depends on that choice.

**Measurement 2. Time on real Terraform (observed).** Workload: the E2 project (one `local_file` resource, no change, no drift), with the baseline B (one check) and the tool C taking turns, 10 runs each. Unit: seconds from the start of the call in Python to the returned status. Environment: the M2 MacBook Air on battery power, Terraform v1.17.2. All values are in [evidence/measurement2-mac.txt](evidence/measurement2-mac.txt).

| | Seconds, 10 runs | Smallest | Middle | Largest |
|---|---|---|---|---|
| B, one check | 0.18 0.19 0.18 0.18 0.19 0.18 0.18 0.18 0.18 0.18 | 0.18 | 0.18 | 0.19 |
| C, driftcheck | 0.36 0.36 0.36 0.37 0.36 0.36 0.37 0.36 0.37 0.37 | 0.36 | 0.36 | 0.37 |

No run ended in anything other than in sync. My expectation was that C takes about twice as long as B, and it did: 0.36 is twice 0.18. The reason is that the tool needs two matching checks when nothing has changed, and B does one. So this result shows that the cost is two Terraform plans and little else on this project. It does not separate the time of saving to the history from the time of the plans. **Limits.** The project has one resource and no network calls, so a plan is fast. A project with many cloud resources would take much longer for each check, and the number of checks would matter more. I did not time a drift case, a failed check, or a timeout. The Mac was on battery, and there were only 10 runs each.

**Unsuccessful outcomes.** No test failed. T5 only partly matched its expected result, because the report shows one check time and not both (Section 9.5). I resolved it in Assignment 6 by changing the wording of C3 and T5, so I did not rerun the test. One fix happened before the first recorded run: the rules were in two places in a first draft, and they were merged (Section 9.5). I do not have a failed run to report because the broken draft's output was not kept.

**Limits.** Most tests use the fake Terraform, so they test my rules and not real servers. Real Terraform was used for T6 and Measurement 2 only, with one small local project, a deleted file, and changed contents. I did not run a real Terraform error case, so the saved error line is not checked against real output. T4 shows a leftover process, but only for a Python sleep, so I do not know what a killed real Terraform does about its lock or processes. Everything ran on one Mac, with one Python version, one SQLite version, and one Terraform version. The SQLite rules held in this SQLite version. A real locked history file and a second writer were not tested.

CI. The workflow driftcheck-ci ran in GitHub Actions on December 14, 2026 (19:29 UTC) at commit 60e3f07 and passed. Run URL: https://github.com/tanviriss/csc59866-fall2026-senior-project-group/actions/runs/49373079728. Its output was kept as ci-output. Unlike my Mac runs this run has a git revision.

| Item | Value |
|---|---|
| Workflow | driftcheck-ci |
| Code revision | 60e3f07 |
| Environment | GitHub Actions Linux runner, Python 3.11.18, SQLite 3.46.1 |
| Tests | 16 run, 16 OK, 0 failures, 8.977 seconds |
| Result | OK |

What the log shows. T2 part A decided 5,347 sequences and 697 were in sync, the same counts as on my Mac. T3 gave in sync with 3 checks in 2.04 seconds, and the sleeping process was gone. T3b gave unknown with 3 checks in 6.02 seconds. T4 left 1 saved row after the kill, and the fake sleeping child was still running, as on my Mac. T7 part 1 accepted 6 of 6 valid rows and refused 9 of 9 contradicting rows. T7 part 2 gave unknown, and part 3 gave unknown after 2 checks. All four T8 tests passed.

Limits. The CI run used the fake Terraform only. The log I have does not show T2 part B, T6, or either measurement, so those results still come from my Mac alone. CI used Python 3.11.18, and my Mac used 3.9.6, so Python 3.9 was not tested in CI. The timings differ a little from my Mac (2.04 and 6.02 seconds in CI, 2.12 and 6.04 on the Mac), as expected on another machine. The run showed one warning that an action in the workflow uses Node.js 20, which GitHub is phasing out. The tests passed anyway, and I did not change the workflow.

**Correction plan.** The T5 and C3 mismatch is resolved by wording. Still open: run a real Terraform that is killed in the middle (S1 and S2) to learn whether it leaves a lock or a leftover process, and add Python 3.9 to the CI run. Both are in Section 11.5.

# 11 Operation maintenance and future work

This section says how to start the tool, diagnose a problem, and recover, then gives one likely future change, the risks, and the Semester II plan. Behavior is labeled implemented, observed, untested, or deferred where it matters.

## 11.0 Startup, diagnosis, and recovery

These steps match what the code does now. I ran the first two on my Mac with the fake Terraform. The tool also ran on a real Terraform project (T6). The recovery rows that depend on a killed real Terraform are untested.

**Startup.**

1. Install Python 3.9 or newer, and Terraform in your PATH. Run `terraform init` in the project folder once.
2. From this repository, run `PYTHONPATH=src python3 -m driftcheck PROJECT_DIR`. The history goes in `PROJECT_DIR/.driftcheck/history.db` unless you pass `--history`.
3. Read the Status line. The tool exit code is 0 for in sync, 10 for drifted, 20 for unknown, and 64 for wrong arguments.

**Diagnosis. If the status is unknown.** Read the Reason line. Then look at the saved rows. Section 11.2 has a one line Python command for the last 10 rows. The failure reasons are timeout, not_started, terraform_error, and unexpected_exit.

**Recovery.**

| Situation | What to do |
|---|---|
| The tool was killed in the middle | Run the command again and keep the history file. The new run starts from zero and the earlier 0 does not count (T4, fake) |
| A timeout, or the tool was killed | Look for a leftover `terraform` process (for example with `ps aux`) and for a state lock error on the next run. Remove them only if you know they are yours. The tool never kills processes or unlocks. T4 showed a leftover process for the fake. Real Terraform is not tested |
| The history file will not open or has the wrong table version | The tool exits with 64 and does not write. Move the file aside and run again. That is a reset and the next report says `Last good check: none` |
| Could not save the history | Fix the cause (disk space, permissions, a lock on the file), then run again. The run stopped at once and no more checks were made |
| Terraform could not be started | Install Terraform or fix the `--terraform` path. Three quick failed checks are saved |

A reset (new history file) and a recovery (same history file, run again) are different things, and only the second shows that saved checks survive.

## 11.1 Main risks

| Risk | Early sign | Response or fallback |
|---|---|---|
| Exit code 2 is not returned for some kinds of drift | A kind of drift gives exit code 0. T6 part d did not: changed contents of a local file gave exit code 2. Other kinds are untested | Use the resource_drift messages from the JSON output as the signal, which is the fallback in Decision 1 |
| A killed Terraform leaves a state lock or a running process | After a T3-style timeout on a real project, the next run fails with a lock error | Write a short note for the engineer on how to look for the lock. The tool still never unlocks anything (C2). Lower the time limit or add a limit option |
| The worst case of 12 minutes is too slow | A real run on a bigger project takes minutes | Make the limits command line options and lower the defaults |
| People read in sync or unknown as proof of freshness or failure | Oral feedback shows confusion | Change the wording of the reason and keep the C3 note |
| A later push breaks the CI workflow, or GitHub stops supporting an action it uses | A red run in the Actions tab, or the Node.js 20 warning from the recorded run becomes an error | Read the failed step, fix the cause, update the action version, and push again. Until it is fixed, repeat the tests locally with the test command in README.md and say so |
| The saved error line is useless for real Terraform errors | T8 on real Terraform shows a box character or an empty detail | The code already skips lines with no letters or digits. Check with a real error |
| There is no evidence that small teams see failed or old readings | Still open in Section 12 | Keep the claim labeled as assumed and say so in the final design |

## 11.2 Maintenance considerations

- **The history format.** The table version is stored in the file, and the tool refuses a file with another version. A newer version of the tool that adds columns would use a new version number and add new columns with default values, so rows from before can still be read.
- **Terraform versions.** Refresh-only mode needs Terraform 0.15.4 or later (HashiCorp plan page). I tested only v1.17.2. A new Terraform version could change an exit code. T6 is cheap, so I can run it again after any upgrade.
- **Python.** I tested on Python 3.9.6 on my Mac and 3.11.18 in CI. Python 3.9 is not tested in CI. The sqlite3 module must be present (Python sqlite3 documentation).
- **Looking inside the history.** The file is in a binary format. This Python line shows the latest rows, and I have not run it on a real history file, and its column names match the table in Section 6.2: `python3 -c "import sqlite3; [print(r) for r in sqlite3.connect('history.db').execute('SELECT check_id, run_id, seq, started_at, exit_code, result, failure_reason FROM checks ORDER BY check_id DESC LIMIT 10')]"`.
- **Old rows.** Nothing is deleted in these six weeks. A later rule for old rows must keep the newest good check of each project.

## 11.3 One likely future change: add the JSON signal as a second check

Decision 1 kept the resource_drift messages as a fallback. A likely change is to read them as a second signal, next to the exit code. Here is what it would touch.

| Part | Effect |
|---|---|
| Check runner | Adds the JSON option to the command and reads the output to find resource_drift messages |
| Status engine | A new rule for when the exit code and the messages disagree. I would call that unknown |
| Interface (Section 5.2) | The report stays the same. The reason has a new sentence for this disagreement |
| Data (Section 6) | A new column, such as `drift_messages`, with a default value, and a new table version |
| Tests | New tests for T2 part A with a second input per check, and a T6 run that compares the two signals |

**Update and rollback.** I keep each version in the repository. If a change fails, I go back to the earlier commit. The old tool refuses a history file with a newer table version and writes nothing to it, so a rollback cannot damage the file.

## 11.4 Responsible design

The history stays on the same computer and holds only times, exit codes, and one error line per failed check. The tool never runs apply, destroy, or any command that changes things, so a wrong answer from the tool can mislead a person but cannot change the servers. One run can use Terraform for up to 12 minutes, which is a cost the engineer pays in time. I do not use real credentials or cloud resources in tests. The saved error line can still hold a name from Terraform's output (M3), so the history file should be treated as private and not shared or committed. The tool has been tested on one small local project only, so its answers should not be used to decide on real infrastructure yet. A wrong in sync could hide real drift, which is why C3 says that matching checks do not prove freshness. The sources I used and the tools that helped me are listed in Section 12.

## 11.5 Semester II milestones

Each milestone has a dependency, a completion criterion, and a fallback if the dependency is not available. M1 is a small follow-up to the recorded CI run. M2 to M4 are essential because they close open items from Section 10.6.

| ID | Milestone | Depends on | Completion criterion | Fallback | Essential or optional |
|---|---|---|---|---|---|
| M1 | Run CI on Python 3.9 as well as 3.11, and update the action that gives the Node.js 20 warning | The recorded CI run (Section 10.6) | A green run on Python 3.9 and no deprecation warning, recorded in Section 10.6 | Keep the Mac result for Python 3.9 and the warning noted | Optional |
| M2 | Test a killed real Terraform (S1, S2) | The E2 project and a way to stop the tool during a plan | A note on whether a leftover process or a state lock remains, and the recovery table in Section 11.0 updated | Report that it could not be tested and keep the manual check in Section 11.0 | Essential |
| M3 | Make the limits command line options and tune them | M2 result | Options in the CLI, T1 to T8 rerun, and new values explained by a measurement on a larger project | Keep the fixed proposed values and label them untuned | Essential |
| M4 | Test a real Terraform error and a real held lock | The E2 project | The saved error line compared with real output, and S5 tested | Keep the fake test and label S5 as untested on real Terraform | Essential |
| M5 | Test another kind of drift | M4 | T6 repeated with a second resource type, with the exit code recorded | Read the resource_drift messages (Decision 1 fallback) | Optional |
| M6 | Ask a few Terraform users whether failed or old readings matter | None | Short notes, labeled as reported, in Section 1 | Keep the claim labeled as assumed | Optional |
| M7 | Add the JSON signal as a second check (Section 11.3) | M5 | New tests for T2 part A and T6 that compare the two signals | Keep the exit code only | Optional |
| M8 | Add a scheduled GitHub Actions job | M1 and a way to keep the history file between runs | A recorded scheduled run | Run the tool by hand | Optional (stretch goal) |
| M9 | Test two runs at once (S6) and a second writer to the history file | None | A test result and a decision on whether to support it | Keep it as a known limit (A4) | Optional |

# 12 Revision history and references

| Revision date | Change to my design | Reason and evidence |
|---|---|---|
| November 6, 2026 | First version. Added the problem, workflow image, stakeholders, and scope | Assignment 1 |
| November 15, 2026 | Second version. Revised Section 1, wrote the requirements in Section 2, and drafted the comparison in Section 3 | Assignment 2. Replaced library evidence with HashiCorp's official exit code documentation, added a JSON output fallback, renamed requirements to the course scheme (F, C, Q), added Approach D evidence from the AWS API pages, and fixed an overlap between the retry and confirmation rules |
| November 20, 2026 | Third version. Selected Approach C and wrote two decision records in Section 3, added the context and architecture views in Section 4, added the component table and the run_drift_check contract in Section 5, and began Section 9 with a build path and two experiments, E1 and E2 | Assignment 3. Decided to use only the exit code as the first signal and to save history in SQLite. E1 supported both the timeout rule and the SQLite choice. E2 confirmed A1, A2, and A5 for a deleted local file. Also answered the feedback from Assignments 1 and 2.|
| November 27, 2026 | Fourth version. Wrote Section 6 (one check table with rules), Section 7 (pseudocode, normal and interrupted sequences, overlap, and the argument for rule C1), Section 8 (six adverse scenarios, three misuse cases), Section 10 (eight planned tests, baseline, and measurement method), and a draft of Section 11. Refined Section 9.1 and settled the interface details in Section 5.3 | Assignment 4. Decided to stop and report unknown if a check cannot be saved, to read the last good check at the start of a run, to save four failure reasons, and to show the program name when it is not the default. No new experiment was run, so every test is planned |
| December 7, 2026 | Fifth version. Built all 7 steps of Section 9.1 (the tool, the fake Terraform, the baseline, the tests, README.md, a CI file). Added 9.4 and 9.5, test results and both measurements in Section 10.6, startup and recovery in Section 11.0, and updated Section 5.3 | Assignment 5. I ran all tests, T6, and the timing on my Mac. A recorded CI run is still open. T5 only partly matched. Reconciliation found a code structure change and a change to the saved error line (Section 9.5). No new written feedback has been added |
| December 12, 2026 | Sixth version. Reworded C3 and T5 to match the report, changed the stale future tense text in Sections 1 to 9, updated Section 8 to say what is implemented, finished Section 11 (diagnosis, recovery, risks, one future change, Semester II milestones M1 to M9), and updated the open questions | Assignment 6. No new experiment or test was run, and the code did not change. A recorded CI run was still open in this version. The T5 and C3 mismatch from Section 9.5 is resolved by wording. No new written feedback has been added |
| December 14, 2026 | Added the recorded CI run: workflow driftcheck-ci, commit 60e3f07, Python 3.11.18, SQLite 3.46.1, 16 tests OK in 8.977 seconds (Section 10.6). Updated the status line, progress note, Section 9.1, Section 9.4, the risks, and milestone M1 | The CI run is evidence that was missing from the December 12 version. No code was changed in this document update. The Node.js 20 warning and Python 3.9 in CI are open |

## Response to feedback

This table lists the feedback from Assignments 1 and 2 and what I did about each item. Peer review was cancelled for Assignment 3, and grading for Assignment 3 has not been returned as of December 1, 2026. So there is no Assignment 3 feedback to answer. If grading comes back, I will add a row for each item and revise the affected sections. Everything below is feedback from Assignments 1 and 2.

| Feedback | From | What I changed | Where | Status |
|---|---|---|---|---|
| Show that failed or old readings matter to small Terraform teams | Assignments 1 and 2 | Kept the claim labeled as assumed, and said that a fake command cannot show how often real failures happen | Section 1, missing evidence | Unresolved. I still have no operator report |
| Explain the distributed systems problem and the operator decision | Assignment 1 | Added a paragraph on the three parts that can fail separately and the decision the tool supports | Section 1 | Done |
| Separate configuration, saved state, and live observation, and say what the tool compares | Assignment 1 | Defined the three terms. The tool compares the saved state with the live observation, not files with files | Section 1, Section 9.3 | Done. E2 only covered a deleted resource |
| Two matching results do not prove freshness, and repeated checks are not independent | Assignments 1 and 2 | Added rule C3, a freshness note in the report, a limit in Section 2.5, and softer wording | Sections 1, 2.1, 2.5, 5.2 | Done in the design. The tool still cannot detect an old answer that repeats. T5 partly matched its original wording with the fake, and I changed the wording of C3 and T5 to match the report in Assignment 6. The note appears |
| Reword F1 and define the report when there is no previous good result | Assignment 2 | Reworded F1, added the first run rule to F5, and added Example 5 | Sections 2.1, 5.2 | Done |
| The zero false in sync target only tests the tool against its own rule | Assignment 2 | Limited Q1 to the sequence rules and added a check on a project with known drift | Sections 2.1, 9.1, 10.4 (test T6), 10.5 | Done for one kind of drift. Measurement 1 compared the tool and the baseline on the fake, and T6 ran on real Terraform with known drift (Section 10.6). The zero false in sync result still tests my own rule |
| Test a real controlled change and a failure | Assignment 1 | Ran experiment E2 on a small Terraform project | Section 9.3 | Done for a deleted file and, in T6 part d, for changed contents. A real failure such as a lock or a killed Terraform is still untested. The stale value stand-in (T5) matches the report after the Assignment 6 wording change, but it cannot detect an old answer |
| Show the reference in the report | Assignment 1 | The last good check line now says what it was compared against | Section 5.2 | Done |
| Update old dates and the empty image description | Assignment 2 | Updated the header and added alt text to the workflow image | Header, Section 1 | Done |
| Keep scheduled CI for later | Assignment 1 | No change. It stays a stretch goal | Section 2.5 | Deferred |

## Open questions

| Open question | Why it matters | Next action |
|---|---|---|
| Does a refresh-only plan return exit code 2 for kinds of drift other than a deleted file and changed contents of a local file? | Requirements F2 and F4 depend on it. E2 covered a deleted local file and T6 part d covered changed contents | Test a second resource type in Semester II (M5). Read resource_drift messages from the JSON output if one does not return 2 |
| Are the proposed limits (3 checks, 120 seconds, 24 hours) reasonable? | Requirements F3 and F5 use them | Tune them on a larger project in Semester II (M3) |
| Does a killed Terraform leave a state lock behind, and do the processes it starts stop when the time limit passes? | The check runner's time limit in F3 depends on it. T3 and T4 (fake) showed a timed out child stopped but a child of a killed tool kept running | Test on a real Terraform project in Semester II (M2) |
| Does a second writer to `history.db` wait and then get an error? | The failed save rule depends on it. T7 part 1 showed that SQLite refused all 9 contradicting rows (my Mac, SQLite 3.51.0). The second writer case is not tested, only an injected failed save | Test with two processes in Semester II (M9) |
| Do small Terraform teams see failed or outdated readings often enough that this tool matters? | It is the main unresolved feedback item. Everything I tested uses a fake Terraform or one small local project | Ask a few users in Semester II (M6) and label what they say as reported |
| Does a refresh-only plan give a clear error when a real state lock is held, and does the first line of that error show in the saved detail? | Scenario S5 and the detail field depend on it | Test on the real project in Semester II (M4) |

**Assistance and reuse.**

For Assignment 1, I used ChatGPT to help me better understand what the NSF was asking for to be built as the topic is new to me and I have limited experience with DevOps. 

For Assignment 2, I used Claude to help format tables to display correctly in Markdown format. As well as using Claude to format references, and synthesis some run on sentences to be more concise. 

For Assignment 3, I used Claude to help me format the Mermaid diagrams and imbed them so they would properly display in Github's Markdown format. Claude was used to generate the code for e1_timeout_and_history.py, a1_experiment.txt, and main.tf. The experiment was ran locally on my machine on MacOs using the Terminal and VsCode with Claude and ChatGPT guiding me on how to execute certain terminal commands. Claude was used to format additional references added this week, aswell as formatting the tables. And like assignment 2, Claude was used to help synthesis some run on sentences to be more concise.

For Assignment 4, I used Claude to hep me generate the pseudocode for section 7.1, also the SQL table definition, and the Mermaid sequence diagrams to imbed them so they would properly display in Github's Markdown format. Now new experiments were run this week. Like previous weeks, Claude was occasionally used to hep synthesis run on sentences to be more concise.

For Assignment 5, I used Claude to help revise Python Code and implement the CLI, status enginge, check runner, and SQLite history store. I also used it section 10  for test procedures and troubleshooting test failures. I asked it clarifying questions to help me better understand the results. Like previous weeks, Claude was occasionally used to hep synthesis run on sentences to be more concise.

For Assignment 6, I used ChatGPT to walk me through setting up the Github Actions CI workflow, guiding me through uploading certain test files. Claude was used to help format for the markdown file and shorten run on sentences. I also used Claude to help guide me along analyzing the CI workflow results. Claude was also used to write README.md.

Plan for Semester 2. I plan on using Gemini Pro, through my student plan, to help build the Semester 2 version of this project.

## References

1. HashiCorp Developer. "Manage resource drift." Terraform tutorial, accessed November 6, 2026. Supports the example, the refresh-only plan, and the warning about reconciling. Used as Approach A. https://developer.hashicorp.com/terraform/tutorials/state/resource-drift
2. Koehler, Christie. "Detecting and Managing Drift with Terraform." HashiCorp blog, June 7, 2018, accessed November 6, 2026. Supports how drift arises and that Terraform only refreshes resources it manages. The page says it is kept for historical purposes and points to reference 1. https://www.hashicorp.com/blog/detecting-and-managing-drift-with-terraform
3. Abuzakuk, Sami, et al. "RIVA: Leveraging LLM Agents for Reliable Configuration Drift Detection." arXiv preprint 2603.02345, March 2, 2026. Supports the effect of wrong tool output on drift checks and the idea behind confirming a result. https://arxiv.org/pdf/2603.02345
4. Amazon Web Services. "Detect unmanaged configuration changes to stacks and resources with drift detection." AWS CloudFormation User Guide, accessed November 6, 2026. Supports Approach D, including that it only checks properties the template sets and skips nested stacks. https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html
5. National Science Foundation. "SHF: Small: Towards a Unified Approach for DevOps Configuration Drift Detection." Award 2537321. Abstract read in the course handout and checked against the NSF award record. Supports the definition of drift and the project's goals. https://api.nsf.gov/services/v1/awards/2537321.json
6. HashiCorp Developer. "terraform plan command." Terraform command line documentation, version 1.17.x, Accessed November 13, 2026. Supports the exit codes, refresh-only mode, locking, and the statement that a plan alone does not carry out changes (Sections 1 and 2). https://developer.hashicorp.com/terraform/cli/commands/plan
7. HashiCorp Developer. "Machine-readable UI (user interface) output reference." Terraform internals, version 1.17.x, Accessed November 13, 2026. Supports the resource_drift message and the JSON fallback in assumptions A1 and A5. https://developer.hashicorp.com/terraform/internals/machine-readable-ui
8. Amazon Web Services. "DescribeStackDriftDetectionStatus." AWS CloudFormation API Reference, Accessed November 13, 2026. Supports the operation statuses, the stack statuses including UNKNOWN, and the detection start time in Approach D. https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_DescribeStackDriftDetectionStatus.html
9. Amazon Web Services. "StackResourceDriftInformation." AWS CloudFormation API Reference, Accessed November 13, 2026. Supports the per-resource statuses and the optional last check time in Approach D. https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_StackResourceDriftInformation.html

10. Python Software Foundation. "subprocess: Subprocess management." Python 3 documentation, accessed November 20, 2026. Supports the statement that when a timeout passes, the child process is killed and waited for, and that a timeout exception is raised (Sections 5.2 and 9.2). https://docs.python.org/3/library/subprocess.html
11. Python Software Foundation. "sqlite3: DB-API 2.0 interface for SQLite databases." Python 3 documentation, accessed November 20, 2026. Supports the description of a disk-based database that keeps saved data after the interpreter restarts, and the note that the module is optional (Decision 2). https://docs.python.org/3/library/sqlite3.html
12. SQLite. "SQLite Is Transactional." sqlite.org, accessed November 20, 2026. Supports the statement that all changes in a transaction happen completely or not at all, even after a program crash, operating system crash, or power failure (Decision 2). https://sqlite.org/transactional.html
13. CCNY CSC 59866. "Software Project Design Handbook." Fall 2026, course handout, Chapters 6, 7, and 11 and Appendix A. Supports the Assignment 3 and 4 requirements, including the decision record, interface contract, feasibility experiment, data, algorithm, failure, and test specification formats.

## Supporting media and evidence

- Workflow diagram (Workflow.png). Shows where the reading can go wrong.
- Context view and architecture view (Mermaid diagrams in Section 4), and the normal and interrupted sequence diagrams (Mermaid diagrams in Section 7.2 and 7.3).
- Experiment E1 script and output (evidence/e1_timeout_and_history.py and evidence/e1-experiment.txt).
- Experiment E2 setup, script, and output (evidence/a1-project/main.tf, evidence/run_a1.sh, and evidence/a1-experiment.txt).
- Final package, Assignment 6: this DESIGN.md with the same code, tests, and evidence as Assignment 5. The items below are that code, those instructions, and the raw output.
- Assignment 5 code and run instructions: [src/driftcheck/](src/driftcheck/), [tests/](tests/), [README.md](README.md), and [.github/workflows/ci.yml](.github/workflows/ci.yml).
- Assignment 5 test output, run on my Mac: [evidence/environment-mac.txt](evidence/environment-mac.txt), [evidence/tests-run.txt](evidence/tests-run.txt), [evidence/t2b-and-baseline-mac.txt](evidence/t2b-and-baseline-mac.txt), [evidence/t6-mac.txt](evidence/t6-mac.txt), and [evidence/measurement2-mac.txt](evidence/measurement2-mac.txt).
- Scripts for the runs that need real Terraform: [evidence/run_t6.sh](evidence/run_t6.sh) and [evidence/run_measurement2.py](evidence/run_measurement2.py). The one command that ran everything is [run_all_local.sh](run_all_local.sh).
