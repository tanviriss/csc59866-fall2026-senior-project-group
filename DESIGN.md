# Approximation First Telemetry with Mergeable Quantile Summaries

**Author:** Zihad Patwary  
**Course:** CSC 59866  
**Selected project and option:** 04 CAREER: Approximation-First Telemetry for Hyperscale Networked Systems  
**Current assignment:** 6, final design and continuation plan

## Progress note

This final version answers the question Assignment 5 left open. With one small host carrying 0.1 percent of the traffic at 10 times the latency, averaging reads 11.9 percent high at 64 hosts and pages falsely in all 5 seeds, while merged DDSketch meets Q5 ([10.11](#1011-t14-the-page-decision-q5-on-two-traffic-shapes)). A faster builder, proven identical by T16, ran the full 640 setting grid in 13.8 minutes in a Linux sandbox, a cloud test machine, meeting Q1 to Q3 ([10.14](#1014-full-synthetic-grid-t10-to-t12-q1-to-q3-and-the-error-against-memory-curve)). The Assignment 3 feedback, received December 14, added a caller rule: a partial answer returns INSUFFICIENT_COVERAGE and never decides a fleet page ([5.2](#52-interface-contract-answer-a-fleet-quantile), T18). All 47 tests pass, also in CI (continuous integration on GitHub). [Section 11](#11-operation-maintenance-and-future-work) adds diagnosis, recovery and Semester II milestones; the [feedback record](#feedback-response-record) lists every response. Next: download one Alibaba file and count calls per container, which settles assumption A2.

## Contents

- [1 Problem research and scope](#1-problem-research-and-scope)
- [2 Requirements and system specification](#2-requirements-and-system-specification)
- [3 Alternatives and selected solution](#3-alternatives-and-selected-solution)
- [4 Architectural design](#4-architectural-design)
- [5 Component design and interfaces](#5-component-design-and-interfaces)
- [6 Data structure design](#6-data-structure-design)
- [7 Algorithm design and execution](#7-algorithm-design-and-execution)
- [8 Failures and security](#8-failures-and-security)
- [9 Implementation and feasibility](#9-implementation-and-feasibility)
- [10 Testing and verification](#10-testing-and-verification)
- [11 Operation maintenance and future work](#11-operation-maintenance-and-future-work)
- [12 Revision history and references](#12-revision-history-and-references)

## 1 Problem research and scope

**Problem and affected people:** Teams that run large online services judge speed with a number called the fleet p99. A p99 is the 99th percentile latency: 99 percent of requests finish faster than it. "Fleet" means all requests from all servers, called hosts, taken together. Each host only sees its own requests, so the fleet number has to be assembled from many hosts, and hosts rarely carry equal traffic. When the assembly is done the cheap way, the number can be badly wrong, and people make decisions on it.

| Who | What they need from the fleet p99 | What a wrong number costs them |
|---|---|---|
| On call engineer | To know whether users are really getting slow responses right now | A false alarm wakes someone for nothing, and a hidden slowdown goes unfixed |
| Service owner | To check the service against its promised latency target | Reports that do not match what users experienced |
| Monitoring platform team | A correct fleet number without storing every request | Exact answers cost bandwidth, storage and query time that grow with traffic |

**Concrete scenario:** In one hour, Host A serves 1,000,000 requests: 985,000 take 20 milliseconds (ms) and 15,000 take 50 ms, so its local p99 is 50 ms. Host B is overloaded and serves 1,000 requests: 980 take 100 ms and 20 take 900 ms, so its local p99 is 900 ms. The dashboard averages the two local values and shows (50 + 900) / 2 = 475 ms. That crosses a 300 ms alert threshold, so if the alert works as I assume in Figure 1, the on call engineer is paged. Pooling all 1,001,000 requests and taking the nearest rank p99, position ⌈0.99 × 1,001,000⌉ = 990,990 in sorted order, gives an exact fleet p99 of 50 ms, because Host B served only about 0.1 percent of the requests. Almost no users were slow, so that page would be false. The arithmetic error is certain for this invented data. That it wakes a real operator is a workflow assumption, labeled Assumed in the evidence table below. The reverse also happens: when one busy host is slow and several small hosts are fast, the average comes out low and hides a slowdown that most users feel. These numbers and the 300 ms threshold are synthetic, not measurements, but every request is listed, so anyone can recompute the exact answer. Section 2 uses the same data as its ordinary example, and Figure 2 below draws the gap.

**Is the averaging calculation used in practice?** Yes, by real teams, though no source I found reports how large its error was. The GOV.UK platform team at the UK Government Digital Service fixed a Grafana dashboard whose request duration panel averaged Prometheus summary quantiles across pods, noting that it took "the mean across pods of the median request durations", and moved the metric to histograms. Datadog's engineers write that many monitoring vendors compute percentiles per host and that combining those values across hosts gives misleading results. So the practice is documented, while the size of the error and the pages it causes stay a synthetic evaluation until the simulation measures them. Section 2 fixes in advance how much error the page decision can tolerate (Q5).

In one sentence: for an on call engineer reading a fleet dashboard, uneven traffic across hosts whose latencies differ makes an averaged fleet p99 wrong, which causes false alarms or missed slowdowns. My project will investigate whether merged quantile sketches, small summaries that hosts can send instead of raw measurements, give a fleet p99 close to the exact answer while using far less memory.

**Current workflow:** Figure 1 shows the steps from measurement to decision as I understand them from the sources in Section 12. Two parts are documented. Google's Site Reliability Engineering (SRE) book treats latency as one of four golden signals, says teams page a human when one of them is problematic, and suggests watching the 99th percentile response time, which documents steps 4 and 5. The GOV.UK fix documents averaging in step 3. I have not found a source where an averaged fleet p99 was the number that paged someone, and I have not watched a real team, so that link between the steps stays an assumption.

1. **Record.** Each host times every request it serves.
2. **Report.** Each host sends a report to the monitoring system on a fixed schedule.
3. **Combine.** The monitoring system turns the host reports into one fleet p99. This is where the difficulty occurs.
4. **Display.** The dashboard shows the number and raises an alert if it crosses the target.
5. **Decide.** The engineer investigates, pages a teammate or waits.

![Flowchart of five steps from left to right: Record, Report, Combine, Display and Decide. Step 3, Combine, is outlined in red and labeled as where the workflow fails. An arrow from step 3 leads to a panel listing four ways to combine host reports for the example in Section 1: averaging local p99 values gives 475 ms, a false alarm; shipping every measurement gives exactly 50 ms but at a cost that grows with traffic; adding up fixed bucket histograms gives near 50 ms with error that depends on the buckets; merging quantile sketches, drawn with a dashed outline as this project, has its error still to be measured.](assets/workflow.png)

**Figure 1.** The current workflow. Whatever step 3 produces is the only number the engineer sees in steps 4 and 5, so an error there passes straight into the decision. The dashed row is the option this project measures.

The sources describe three common ways to do step 3. Averaging each host's p99 is cheap but wrong under uneven traffic. Sending every measurement to one place is exact but costly. Adding up histograms of fixed latency buckets is approximate, and its error depends on where the bucket edges fall. A fourth way, merging quantile sketches, is what this project studies.

This is a distributed systems problem because the hosts are separate machines that share information only by sending messages. No single machine sees every request unless every request is shipped, which is the costly option. Each host must therefore send something smaller, and the design question is what that something should be so the pieces still add up to a correct fleet answer. A host's report can also arrive late or not at all while the others arrive. A fleet number built from only some hosts should say which hosts it covers, and I will return to that case in Section 8.

**Evidence:** The table uses the handbook's labels. Documented means a source states it, and Assumed means I rely on it but have not established it. Observed means the simulator measured it. Observed results start in Assignment 5 and are reported in Sections 9 and 10.

| Claim | Source | Label |
|---|---|---|
| Precomputed percentiles from separate summaries generally cannot be combined meaningfully, while histogram bucket counts can be added across hosts | [Prometheus documentation](https://prometheus.io/docs/practices/histograms/) | Documented |
| DDSketch, a small summary that counts values in bins whose width grows with the value, can be merged and keeps a relative error guarantee, which sketches with only a rank error guarantee do not give on skewed data | [Masson, Rim and Lee, 2019](https://www.vldb.org/pvldb/vol12/p2195-masson.pdf) | Documented |
| Monitoring data can be too large to analyze in full when operators need answers in real time | [National Science Foundation (NSF) award 2544434](https://www.nsf.gov/awardsearch/show-award?AWD_ID=2544434) | Documented. It shows the research motivation, not that my scenario happens |
| The two host scenario reports 475 ms against an exact 50 ms | Arithmetic on the synthetic distribution listed above and in Section 2 | Documented by arithmetic for this synthetic data. I do not claim a team saw these exact numbers |
| A real team's dashboard averaged per pod quantiles, and the team replaced it with histograms | [GOV.UK pull request 1302](https://github.com/alphagov/govuk-helm-charts/pull/1302) | Documented. It shows the practice, not the size of its error |
| Many monitoring vendors compute percentiles per host, and combining them across hosts misleads | [Lin and Woo, Datadog, 2025](https://www.datadoghq.com/blog/distribution-metrics/) | Documented, by a vendor that sells the alternative |
| Public production data exists with a response time for each call and the identity of the container that served it | [Alibaba 2022 microservices trace description](https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2022) | Documented |
| Workloads in a large production deployment follow long tailed distributions | [Winchester et al., 2025](https://arxiv.org/abs/2504.13141) | Documented for load across microservices. Whether the containers of one microservice are uneven is still Assumed and is checked in Section 2 |
| Teams page a human when latency, one of four golden signals, is problematic, and the 99th percentile response time is a signal worth watching | [Beyer et al., Google SRE book, Chapter 6](https://sre.google/sre-book/monitoring-distributed-systems/) | Documented for Google's practice. It supports steps 4 and 5 of Figure 1, not my dashboard |
| An averaged fleet p99 is the number that triggers such a page, as in Figure 1 | My reading of the sources | Assumed |
| Uneven traffic alone does not make averaging wrong when every host draws from the same latency distribution: on the 25 threshold settings (64 hosts, skew 1) the averaged p99 was within 0.14 percent of the exact value | Simulator run, Section 10.11 | Observed. It narrows the claim above to hosts whose latencies differ, as Host B's do |
| When one host with 0.1 percent of the traffic is 10 times slower, the averaged p99 is 11.9 percent too high at 64 hosts and 5 of 25 page decisions flip outside the 297 to 303 ms band, while merged DDSketch stays within 0.99 percent and flips none outside the band | Simulator run, Sections 10.11 and 10.14 | Observed on synthetic data. It is the Section 1 failure at fleet scale, and its size shrinks as hosts are added (Figure 9) |

![Number line from 0 to 1000 milliseconds. Host A's local p99 is 50 ms and Host B's is 900 ms. The dashboard reports 475 ms, which is 425 ms above the exact fleet p99 of 50 ms. A bar below shows Host A has 99.9 percent of requests and Host B has 0.1 percent.](assets/fleet_p99_gap.png)

**Figure 2.** The scenario on a number line. Averaging gives each host half the weight, but Host B served only 0.1 percent of the requests, so the reported fleet p99 lands far from the true one.

**Six-week contribution:** A Python simulation that splits one stream of request latencies across simulated hosts with uneven traffic, then answers the fleet p99 three ways: averaging each host's p99, merging a uniform random sample from each host, and merging one DDSketch per host. Each answer is compared with the exact p99 computed from all the data. The measure is relative error at p99, meaning the gap between the estimate and the exact value divided by the exact value.

The scale is fixed in advance so results can be compared. I will simulate 4, 16, 64 and 256 hosts. A simulated host is a separate data partition with its own summary inside one Python program on my laptop, not a real server, and it shares nothing with other hosts except the summary it reports. Each host may use 512 bytes, 2 KiB, 8 KiB or 32 KiB for its summary, where 1 KiB is 1,024 bytes. At 8 bytes per stored latency, 32 KiB holds 4,096 values, while keeping every value for 10 million requests takes 80 MB (80 million bytes). Section 2 lists the full settings.

The data comes from two sources. The first is synthetic latencies with heavy tails, where I control the traffic split. The second is real data: one slice of Alibaba's public 2022 microservices trace, which records the response time of each call between services in a production cluster and the container that served it. Each container is treated as a host. One student can do this because it needs one language, an existing open source DDSketch package, and data that is public or generated.

**What Semester I delivered.** Implemented and observed: the simulator in `fleetsim/` with all three methods, the exact reference, the protected save, the caller rule for partial answers, 47 passing tests, the full 640 setting synthetic grid and both threshold grids (Sections 9 and 10). Blocked: the Alibaba loader and every real data result, because the trace is not downloaded (A2). Deferred to Semester II: everything in the next paragraph. Section 10.16 lists each requirement's status.

**Semester II scope:** The completed project is a decision guide that says which summary suits which data shape and accuracy target, backed by measurements. It adds the KLL sketch (named for its authors Karnin, Lang and Liberty) and, if time allows, the t digest sketch, one minimal mergeable sketch that I write and validate myself, a simple query layer that answers questions from merged summaries, more hosts with bursty and skewed traffic, and a second dataset. Section 11.9 turns this into milestones with dependencies and completion evidence.

**Exclusions:** The NSF project has four research thrusts. My work sits inside the first, mergeable summaries that track their own error, and in Semester II part of the second, answering queries from summaries. I exclude the third and fourth thrusts, learned compression for long term storage and the engine that turns accuracy and cost goals into settings. I also exclude real network deployment, security monitoring and failure spread across services. I make no claim of true hyperscale: scale is simulated by splitting data across hosts, and the results will say so.

## 2 Requirements and system specification

The system is a simulator. Its user is me, or anyone repeating the study, acting for the on call engineer in Section 1. It takes a set of request latencies, splits them across simulated hosts, lets each host build a summary of its own requests, combines the summaries into one fleet answer, and scores that answer against the exact one.

**Terms used below.**

- **Exact p99:** sort all N latencies from all hosts and take the value at position ⌈0.99 × N⌉, counting from 1. This is the nearest rank definition, and every estimate is judged against it. Other quantiles q work the same way with ⌈q × N⌉.
- **Two reference values.** The *scoring reference* is the nearest rank exact value above, and every reported error and page decision uses it. The *bound check reference* is the exact value at the rank the DDSketch package uses, q × (N − 1), and is used only by C4 to test whether an answer broke its α bound. They can differ by one position, so results always say which one a number uses.
- **Relative error:** |estimate − exact| / exact against the scoring reference, reported as a percentage.
- **Summary:** what a host reports instead of its raw latencies. The four kinds are its local p99 (for averaging), a uniform random sample with the host's request count, a DDSketch, and the full list of latencies (for the exact reference only).
- **Memory budget:** the bytes one host may use for its summary, counted as 8 bytes per stored latency value and 16 bytes per DDSketch bin, which holds a bin index and a count. DDSketch bins are counted over the occupied range, from the lowest to the highest bin that holds a count, not over the array the package allocates, which grows in chunks of 128 (feasibility experiment F1, Section 9). Python object overhead is not counted, and results will say so.
- **Traffic skew:** how requests are split across H hosts. Under a skew of s, host i (for i from 1 to H) receives a share of requests proportional to 1 / i^s. A skew of 0 is an even split, and a skew of 2 gives the busiest of 64 hosts about 61 percent of requests.
- **Requirement IDs:** F means a functional requirement, C a correctness rule and Q a quality target, following the course guide. A numbers are assumptions and T numbers are tests (Section 10). U numbers are data rules (Section 6.4), and S and M numbers are adverse scenarios and misuse cases (Section 8).
- **Resend:** a host sending the same report again because it never heard back. A resend carries the same digest, a short fingerprint of the report's contents (Section 6.1).
- **Page decision:** whether the fleet p99 is above 300 ms, the proposed alert threshold from Section 1. A decision flip is a case where an estimate and the exact p99 fall on different sides of 300 ms.
- **α (alpha):** the relative accuracy setting of a summary that promises a relative error bound. α = 0.01 promises that an answer is within 1 percent of the exact value.

### Requirements

The last column ends with each requirement's status after Assignment 6: proposed, implemented, observed, blocked or deferred. Section 10.16 traces each one to its evidence.

| ID | Required behavior and conditions | Acceptance check | Design, test and status |
|---|---|---|---|
| F1 | Given latencies, a host count H and a traffic skew, the simulator assigns every request to exactly one host and reports each host's request count. With Alibaba data, a host is one serving container and the split comes from the data | Synthetic: 1,000,000 latencies, H = 16, skew 1. Host counts must sum to 1,000,000 and each host's share must be within 0.1 percentage points of its target share. Alibaba: host counts must equal the row counts per container after filtering | Partitioner assigns host IDs and counts requests per host. T1: 1,000,000 latencies, 16 hosts, check sum and shares. Implemented and observed for synthetic data (T1, T17). Blocked for Alibaba data |
| F2 | Each host builds its summary from its own requests only. The three candidate summaries (local p99, uniform sample, DDSketch) stay within the memory budget. The full list of latencies is the exact scoring reference and is exempt from the budget, as Section 3 states | Give the summary builder one host's partition and confirm it never receives another host's data. Measure each candidate summary at all four budgets and confirm none exceeds its budget | Host builder gets one host's data and a byte budget. T2: the three candidate summaries at all four budgets stay within budget, and the exact reference is not budgeted. Implemented and observed (T2, T16) |
| F3 | The coordinator combines the host summaries and answers a fleet quantile q for q = 0.5, 0.9, 0.99 and 0.999. Every answer lists how many hosts and how many requests it covers | Run the ordinary example below and check the returned estimate, host count and request count | Coordinator merges summaries and adds coverage. T3: two host example returns 49.5 to 50.5 ms (49.90 ms in Section 5.2) and 2 of 2 hosts. Implemented and observed: 49.902961 ms (T3) |
| F4 | For every run the simulator computes the exact quantile, the estimate and the relative error, and writes one result row per setting, method and quantile with the dataset, host count, skew, budget and random seed (Section 6.1) | For one quantile, a grid of 2 host counts × 2 budgets × 2 seeds, with 3 methods each, must produce 24 rows. Running the same settings and seeds again must produce identical rows | Scorer builds 12 rows per setting and the run controller saves them. T4: 8 settings give 24 rows per quantile, identical on rerun. Implemented and observed (T4) |
| F5 | The data loader turns raw Alibaba rows into latencies and reports how many rows it dropped and why | On a sample file, the counts of kept rows and dropped rows (negative times, missing container, wrong call type) must add up to the total rows read | Alibaba loader keeps positive times and counts drops by reason. T5: kept plus dropped equals rows read. Blocked: no trace file. Semester II milestone M1 |
| C1 | Merging the same host summaries in any order or grouping gives the same merged summary. If a method's merge is documented as lossless, the merged summary must also equal one built from all the data at once | Merge 16 host summaries in three shuffled orders, as a chain and as a pairwise tree, and compare their contents exactly. First planned case: DDSketch with no bin limit, comparing bin counts | Merge step adds bin counts. T6: 16 sketches merged in any order give identical bins. Implemented and observed (T6) |
| C2 | No request is lost or counted twice. The merged request count equals the sum of the counts of the hosts it covers, even when a host resends its report or sends a second, different one | Compare the merged count with the per host counts. Resend Host B's identical summary: it is acknowledged as already accepted and nothing changes. Send a different summary for Host B: it is rejected as a duplicate host. The count is unchanged in both cases | Coordinator keeps one accepted digest per host (Section 7.1). T7: resend and conflicting report, count stays 1,000 and p99 within 1 percent of 10 ms. Implemented and observed (T7) |
| C3 | The simulator never reports a partial fleet answer as complete. If summaries are missing, the answer states the hosts and requests covered. With no summaries, it returns an error and no number | Drop host 3 of 16 and confirm the answer says 15 of 16 hosts and the matching request count. Drop all hosts and confirm an error | Coordinator checks received hosts against the expected list. T8: drop host 3 of 16 and expect "15 of 16 hosts". The caller makes no fleet wide page decision from a partial answer (Section 5.2). Implemented and observed (T8, T18) |
| C4 | When a summary method documents a relative error bound α and its settings keep that bound in force, every fleet answer it gives is within α of the exact value. An answer outside a documented bound is a defect, not an accuracy result | First planned case, DDSketch with α = 0.01 and no bin limit: run the ordinary example and 100 random synthetic streams. Compare against the bound check reference (the package's rank), not the scoring reference. Any estimate more than 1 percent from it fails, and the result row records which reference was used | Scorer flags answers outside α and labels the reference. T9: DDSketch at α = 0.01 stays within 1 percent on 100 random streams. Implemented and observed (T9, and every DDSketch row of the full grid) |
| C5 | Results survive an interrupted run. Every setting's rows are saved completely once or not at all, and resuming an interrupted grid gives the same results as an uninterrupted run, with no lost, repeated or partial rows | Kill the run after one setting's file is written and before it is committed, rerun, and compare with an uninterrupted run byte for byte. Also kill it by hand at a random point | Run controller writes each setting to a temporary file and renames it (Section 7.3). T15: threshold grid killed at setting 12, 300 rows, identical. Implemented and observed (T15) |
| Q1 | Accuracy, proposed: with 64 hosts, skew 1, 8 KiB per host and 10,000,000 synthetic requests, at least one summary method gives a merged fleet p99 with a relative error of at most 1 percent in each of 5 seeds. Section 3 selects merged DDSketch as the method expected to meet it | Run the setting with seeds 1 to 5 and record the largest relative error. A run that crashes or gives no answer counts as a miss | Scorer reports p99 relative error. T10: 64 hosts, 8 KiB, 5 seeds. Observed on synthetic data, Section 10.14 |
| Q2 | Memory, proposed: in the Q1 setting, all host summaries together use at most 1 percent of the bytes needed to store every latency | Add the summary bytes across hosts and divide by 8 × N. By my arithmetic the target needs 64 × 8 KiB = 512 KiB against 80 MB, or about 0.7 percent | Summaries report counted bytes. T11: total bytes at most 1 percent of 80 MB. Observed, Section 10.14 |
| Q3 | Run time, proposed: the full synthetic grid below finishes within 30 minutes on my laptop | Time one full run of the grid from start to final result file. If the run is interrupted and resumed, add up the time of every session (Section 10.5) | Run script times the whole grid. T12: all 640 settings under 30 minutes. Observed in the sandbox, not on my laptop, Section 10.14 |
| Q4 | Answer speed, proposed: with 256 hosts at 32 KiB each, the coordinator combines every summary and returns the fleet p99 in under 1 second on my laptop | Time from the first submitted summary to the returned answer, so every merge is counted, 10 times. Every run must finish in under 1 second. Repeat with twice the synthetic traffic to confirm the time does not depend on the number of requests | Coordinator times each merge. T13: 256 hosts at 32 KiB, 10 runs, each under 1 second. Observed in the sandbox, not on my laptop, Section 10.10 |
| Q5 | Page decision, proposed before testing: the on call engineer is paged when the fleet p99 is above 300 ms. With 64 hosts, skew 1 and 8 KiB per host, on the five threshold cases below (exact fleet p99 of 240, 295, 300, 305 and 360 ms), a method meets Q5 when its estimate gives the same page or no page decision as the exact p99 in every case outside the band 297 to 303 ms, in each of 5 seeds. Inside the band a flip is counted and reported, not failed | For every method, case and seed, record the estimate, its relative error, its summary bytes and whether its decision matches the exact one. Count the flips | Scorer compares each estimate and the exact p99 with the 300 ms threshold. T14: five threshold cases, 5 seeds, every method. Observed for both traffic shapes, Section 10.11 |

### Why each requirement matters

F rows say what the simulator must do, C rows say what must never be accepted as a valid result, and Q rows say how well it must perform, with a number. Each entry gives the reason for the requirement and a small example. The numbers in the examples are invented to show the effect, and none of them are measurements.

**F1, split the requests.** Every request goes to exactly one host, and each host's count is reported. This matters because the project's claim is about uneven traffic, so I have to know exactly how uneven the split is. With 1,000,000 requests, 16 hosts and a skew of 1, the busiest host should get about 295,800 requests and the quietest about 18,500. If a request landed on two hosts or on none, the exact answer and the estimates would be computed from different data, and every error number after that would mean nothing.

**F2, summarize locally and within the budget.** Each host builds its summary from its own requests and stays inside its memory budget. A real server sees only its own requests, so a simulated host must too. The budget also keeps the comparison fair. At 2 KiB a sample may hold 256 values and a DDSketch may hold 128 bins. If the sample quietly kept 1,000 values, it would look better than it deserves and the comparison in Section 3 would be wrong.

**F3, one fleet answer that states its coverage.** The coordinator combines the summaries into one answer and says how much of the fleet that answer covers. This is the number the on call engineer acts on, so it has to say what it was built from. In the ordinary example the answer is about 50 ms from 2 of 2 hosts and 1,001,000 requests. If 10,000,000 requests are split evenly across 16 hosts and host 3 never reports, the answer must say 15 of 16 hosts and 9,375,000 requests. It works like a sales total that says 15 of 16 stores reported.

**F4, score every run against the exact answer.** Each run records the exact quantile, the estimate and the relative error, and the same settings and seed always give the same row. Without the exact value nobody can say an estimate is wrong. An estimate of 50.4 ms means nothing until it sits next to an exact 50 ms, which makes it a 0.8 percent error. Repeatable rows matter because sampling is random. If a rerun gave a different number, I could not tell a real effect from luck and a reviewer could not check my results.

**F5, load real data and report what was dropped.** The loader turns Alibaba rows into latencies and counts every row it drops, by reason. The trace stores server side times as negative numbers. A row with a time of −7 kept by mistake would sort below every real latency and shift every quantile. Dropped rows must also be visible. If 1,000,000 rows are read and 480,000 are kept, the report has to account for the other 520,000, so a reader knows how much data each result rests on.

**C1, merge order does not change the answer.** Merging the same summaries in any order or grouping gives the same result. In a real fleet, summaries arrive in whatever order the network delivers them, and they are often combined in groups, for example per rack and then per region. If order or grouping changed the result, the same fleet could show two different p99 values for the same minute. For three hosts whose 10 ms bucket holds 5, 3 and 2 requests, every order and every grouping must give 10. A method that fails this gives answers that depend on timing and not on the data.

**C2, no request is lost or counted twice.** The merged count has to equal the sum of what the hosts actually served. Host A has 900 requests, all at 10 ms. Host B has 100 requests: 90 at 10 ms and 10 at 200 ms. That is 1,000 requests and only 10 slow ones, exactly 1 percent, so the true fleet p99 is 10 ms. Now say Host B's summary is counted twice by mistake. The system sees 1,100 requests and 20 slow ones. That is more than 1 percent, so the p99 jumps to 200 ms. A healthy fleet now looks slow and someone is paged for nothing. The coordinator prevents this by remembering which hosts it has already accepted and a fingerprint of each report: an identical resend, which happens when a reply is lost, is acknowledged without being merged again, and a different second report from the same host is rejected. This rule also rules out the averaging baseline, which sends one number per host with no count at all and so cannot pass C2.

**C3, a partial answer is never passed off as complete.** If summaries are missing, the answer says which part of the fleet it covers, and with no summaries it returns an error. The host most likely to stop reporting is the one in trouble. If host 3 of 16 is overloaded and its summary never arrives, the other 15 can show a healthy p99. Without the label 15 of 16, the engineer trusts a number that leaves out the one host with the problem. With no summaries at all, an answer like 0 ms would look like a perfectly fast fleet, so the system returns an error and no number.

**C4, a promised error bound must hold.** When a method documents an error bound and its settings keep that bound in force, every answer must stay inside it. DDSketch with α = 0.01 promises answers within 1 percent, so for an exact value of 50 ms the estimate must fall between 49.5 and 50.5 ms. An answer of 52 ms is 4 percent off. That is not an accuracy result to plot. It means my code or my use of the package is broken, and no experiment can be trusted until it is fixed. This rule separates a bug from a finding. At the small budgets, where the bound is no longer in force, error is measured under Q1 and is not treated as a defect.

**C5, an interrupted run never leaves wrong results.** When this rule was written the grid was projected to take over half an hour on a laptop, and even at the 13.8 minutes measured in Assignment 6 (Section 10.14) it can be interrupted by sleep, a closed lid or a crash. If a half written file were read as complete, a setting could be missing or counted twice in every figure, the same way C2 protects a single answer. Say the run dies while saving setting 12 of 25. Afterwards there must be 12 complete settings and nothing else, and after a rerun there must be exactly 25 settings and 300 rows, the same as if nothing had happened.

**Q1, accuracy within 1 percent.** This is the target that decides whether a summary is good enough to act on. Say the true fleet p99 is 280 ms and the alert fires at 300 ms. With 1 percent error the dashboard shows between 277.2 and 282.8 ms, still under 300, so there is no false alarm. Averaging showed 475 ms against a true 50 ms in Section 1, an error of 425 ms. One limit: if the true value is 298 ms, a 1 percent error can show up to 301 ms and fire the alert. Small errors matter only near the threshold. If baseline runs show the target is too easy or impossible, I will revise it and record why in Section 12.

**Q2, memory at most 1 percent of storing everything.** Accuracy alone is not enough, because keeping every request is already perfectly accurate. Storing 10,000,000 requests at 8 bytes each takes 80 MB. The summaries take 64 hosts × 8 KiB = 512 KiB, about 0.7 percent of that. The gap grows with traffic. If traffic doubles to 20,000,000 requests, exact storage doubles to 160 MB while the summaries stay at 512 KiB, because each host's budget is fixed. Q2 is always read together with Q1, since a summary that is tiny but wrong is useless.

**Q3, the full grid runs in 30 minutes.** This target protects the schedule. I have six weeks and one laptop, and I will rerun the grid every time I fix a bug or change a setting. The grid has 640 runs, so 30 minutes allows about 2.8 seconds per run. If one pass took hours, I could afford only a few reruns and would be tempted to trust results I had not repeated.

**Q4, a fleet answer in under 1 second.** A correct number that arrives late is an old number. Dashboards usually refresh every few seconds to every minute, so an answer that takes longer to build than the refresh is already out of date when the engineer reads it during an outage. The exact answer has to sort every request and slows down as traffic grows. Combining summaries depends only on the number of hosts and their budgets, which is why the test repeats the timing with twice the traffic and expects about the same time.

**Q5, the error must not change the page decision.** Relative error is a means. What the on call engineer acts on is whether the dashboard crosses 300 ms, so the tolerance is set by that decision and fixed before any run, so the results cannot choose it afterwards. A method within 1 percent can flip the decision only when the exact p99 lies between about 297 and 303 ms, since 300 / 1.01 ≈ 297 and 300 / 0.99 ≈ 303. At an exact 295 ms, a 1 percent method shows at most 297.95 ms and never pages, while averaging in Section 1 pages at an exact 50 ms. At an exact 300 ms, even a tiny error decides the page, so flips there are counted and not failed. Each result reports the decision next to the relative error and the summary bytes, which ties accuracy to the saving in Q2: in the ordinary example, two 8 KiB summaries send 16 KiB against about 8 MB for every latency (1,001,000 × 8 bytes), about 0.2 percent.

### Experiment settings

These settings answer how many hosts I simulate and how much memory I test.

| Setting | Values | Reason |
|---|---|---|
| Simulated hosts | 4, 16, 64, 256 | Shows how error changes as more summaries are merged. 256 hosts still fit in one program on a laptop |
| Memory per host | 512 bytes, 2 KiB, 8 KiB, 32 KiB. That is 64, 256, 1,024 or 4,096 sampled values, or 32, 128, 512 or 2,048 DDSketch bins | Four times apart, so the curve of error against memory has enough points |
| Traffic skew | 0 (even), 1, 2, and a slow small host case: the last host gets 0.1 percent of the requests and its latencies are multiplied by 10, while the other hosts split the rest evenly, as Host B in Section 1. The factor of 10 was fixed in Assignment 6 when the case was built | Averaging should do well when traffic is even and badly when one host's latencies differ. Assignment 5 found it also does well under skew alone when hosts share one distribution (Section 10.11) |
| Synthetic data | 10,000,000 latencies from a lognormal distribution and from a Pareto distribution, which both have long right tails | Two tail shapes, generated with fixed seeds |
| Real data | One 3 minute file of the Alibaba 2022 call graph table, using calls to one busy microservice, with containers as hosts. If its containers carry nearly equal traffic, the same real latencies are also split with the synthetic skews | Real latency values, plus a natural host split if the data has one |
| Quantiles | 0.5, 0.9, 0.99, 0.999 | p99 is the focus. The others show where each method breaks |
| Seeds | 1 to 5 | Sampling and synthetic data are random, so each result is repeated |
| Threshold cases (Q5) | 10,000,000 lognormal latencies, each multiplied by one constant so the exact fleet p99 is 240, 295, 300, 305 or 360 ms, with 64 hosts, skew 1 and 8 KiB per host. Multiplying every latency by the same number keeps their order, so the exact p99 lands on the target | Tests below, near and above the 300 ms threshold whether a method's error changes the page decision |

The synthetic grid is 4 host counts × 4 budgets × 4 skew cases × 2 distributions × 5 seeds = 640 runs, each scored for every method and quantile. The threshold cases add 5 targets × 5 seeds = 25 runs outside that grid, and Assignment 6 repeated them with the slow small host as a second set of 25 (Section 10.11).

### Inputs and outputs

**Ordinary example.** This is the Section 1 scenario with exact values, so the expected output can be checked by hand.

| Input | Value |
|---|---|
| Host A | 1,000,000 requests: 985,000 at 20 ms and 15,000 at 50 ms. Its local p99 is position 990,000, which is 50 ms |
| Host B | 1,000 requests: 980 at 100 ms and 20 at 900 ms. Its local p99 is position 990, which is 900 ms |
| Query | Fleet p99. DDSketch with α = 0.01 and an 8 KiB budget, so a bin cap of 512. The merged sketch occupies 192 bins, so the cap is never reached and the answer is the same as with no bin limit |

| Output | Expected value |
|---|---|
| Exact fleet p99 | Position ⌈0.99 × 1,001,000⌉ = 990,990 of the pooled sorted list, which falls inside Host A's 50 ms requests, so 50 ms |
| Averaging | (50 + 900) / 2 = 475 ms, a relative error of 850 percent |
| Merged DDSketch | Between 49.5 ms and 50.5 ms, by C4 |
| Coverage | 2 of 2 hosts and 1,001,000 requests |

**Unsuccessful cases.**

| Input | Expected behavior |
|---|---|
| Query q = 1.5 | Rejected with "quantile must be between 0 and 1". No number is returned |
| Every host summary missing | Error "no host summaries received". No number is returned (C3) |
| Host B's identical summary resent after a lost reply | Acknowledged as `ALREADY_ACCEPTED` and not merged again. The fleet count stays 1,001,000 (C2) |
| A second, different summary for Host B | Rejected as `DUPLICATE_HOST`. The fleet count stays 1,001,000 (C2) |
| The run is killed while saving a setting | No partial results file. Rerunning resumes and finishes with the same results as an uninterrupted run (C5) |
| Alibaba row whose response time field (rt) is −7 | Not used as a latency. The trace records server side times as negative numbers, so the loader drops the row and counts it under "negative time" (F5) |

### Assumptions

| ID | Assumption | How it is checked | Status after Assignment 6 |
|---|---|---|---|
| A1 | Hosts simulated inside one program are enough for this question, because the question is about what a summary can represent, not about network delay | Code review that each host builder receives only its own partition (F2). Network timing is excluded in Section 1 | Holds by design: T2 and T16 observed each builder using only its own partition. Network effects stay excluded |
| A2 | One 3 minute Alibaba file has enough calls per container for a p99 to mean something, which I set at 1,000 or more calls per host | Download one file in week 1 and count calls per container for the busiest microservices before relying on it | **Blocked**: the trace is not downloaded. Semester II milestone M1 |
| A3 | Whole millisecond times are precise enough at p99. The trace stores times under 1 ms as 0 | Measure the share of zeros and repeated values in the slice. If an exact quantile is below 1 ms, report absolute error for it instead of relative error | **Blocked** on the trace. Milestone M2 |
| A4 | The open source DDSketch package behaves as its paper describes, including merging and limiting the number of bins | Partly checked in F1 (Section 9): the bin cap held and merge order did not matter. Run tests T6 and T9 before the full grid | **Checked**: T6 and T9 passed, and all 2,560 DDSketch rows of the full grid stayed inside their bound (Section 10.14) |
| A5 | Lognormal and Pareto latencies are a fair stand in for real latencies | Compare their tails with the Alibaba slice and report any large difference | **Blocked** on the trace. Milestone M2 |

### Constraints

- Six weeks, one student, one laptop, Python 3 with NumPy and the open source `ddsketch` package.
- Only public or synthetic data. The Alibaba repository has no license file, so I will not copy the trace into my repository. I will commit the download and filtering steps and my derived results, and cite the paper the trace asks users to cite.
- The Alibaba call graph table is about 4 GiB (gibibytes, about 4.3 billion bytes) compressed per hour, and the download script fetches it in 3 minute files. I will use one file and process it in chunks, so the full table never has to fit in memory.
- At most 256 simulated hosts and no real network, as stated in Section 1.

## 3 Alternatives and selected solution

The question for every approach is the same: what should each host send so that the pieces still add up to a correct fleet p99 within the memory budget? Exact pooling is listed only as the reference answer, because it breaks the memory constraint by design.

| Approach and source | Useful behavior | Limitation | Evidence or assumption |
|---|---|---|---|
| Exact pooling: every host sends every latency | Gives the exact answer and serves as ground truth for every test | Memory and transfer grow with traffic: 8 bytes per request, or 80 MB for 10 million requests | Arithmetic |
| Averaging local p99 values (simple baseline, today's cheap practice) | One number per host, trivial to merge in any order | Ignores how many requests each host served, so it is wrong under skew: 475 ms against 50 ms in the ordinary example. Weighting by request count does not fix it in general, because percentiles do not add | [Prometheus documentation](https://prometheus.io/docs/practices/histograms/) states precomputed percentiles generally cannot be combined. Ordinary example in Section 2 |
| Uniform random sample with each host's request count | Simple, works for any range of values, and merges by weighting each sampled value by its host's count divided by the sample size | Only about 1 percent of a sample lies above p99, so 256 values give about 3 tail values per host and a noisy estimate. Results are random, so C1 holds only on average | Judgment, to be measured |
| Fixed bucket histogram: count requests in latency ranges agreed in advance | Merges exactly by adding bucket counts, so C1 and C2 hold | Accuracy depends on where the bucket edges fall, and all hosts must use the same edges, chosen before seeing the data | Prometheus documentation states bucket counts can be added across hosts. Accuracy is my judgment |
| Merged DDSketch: buckets spaced so each one covers a fixed relative width | Fully mergeable by adding bin counts, with a relative error bound α that rank based sketches do not give on skewed data | Covering 1 ms to 10 s at α = 0.01 needs about 461 bins, which is about 7.2 KiB. That count holds only while values span at most 10,000 to 1. Wider synthetic tails need more bins, and with a bin cap the lowest values collapse instead (Decision 1). At 512 bytes or 2 KiB the sketch must either merge its lowest bins or use a coarser α. Decision 1 below chooses the coarser α | [Masson, Rim and Lee, 2019](https://arxiv.org/abs/1908.10693) for mergeability and relative error. Bin count is my arithmetic, where ln is the natural logarithm: ln(10,000) / ln(1.01 / 0.99) ≈ 461 |

[Agarwal et al., 2013](https://dimacs.rutgers.edu/~graham/pubs/html/AgarwalCormodeHuangPhillipsWeiYi13.html) give the definition I use to judge every row: a summary is mergeable when two summaries can be combined into a summary of the combined data while keeping the same error and size guarantees. That definition is the source of C1 and C2.

### Comparison against the requirements

Each cell says whether the approach can meet the requirement and what the claim rests on: documented in a source, arithmetic, or my judgment until measured.

| Requirement | Averaging (baseline) | Uniform sample | Fixed bucket histogram | Merged DDSketch |
|---|---|---|---|---|
| F2: summary from own data, within budget | Yes, 8 bytes per host (arithmetic) | Yes, sample size set by the budget (arithmetic) | Yes, number of buckets set by the budget (arithmetic) | Yes, bin limit set by the budget. Library support for a bin limit is assumed (A4) |
| F3: one fleet answer with coverage | Yes, but the answer is not a fleet p99 under skew (documented) | Yes (judgment) | Yes, by finding the bucket that holds position ⌈q × N⌉ (judgment) | Yes (documented) |
| C1: same result in any merge order or grouping | Yes for order. Merging in groups changes the result unless each group carries its number of hosts: local p99 values of 50, 900 and 100 ms average to 350 ms together but to 287.5 ms if the first two are averaged first (arithmetic) | Only on average, because merging draws random values (judgment) | Yes, addition does not depend on order (documented) | Yes, addition of bin counts (documented) |
| C2: no request lost or counted twice | Fails unless request counts are sent too (judgment) | Yes, counts are sent with the sample (judgment) | Yes, counts are the summary (documented) | Yes, counts are the summary (documented) |
| Q1: at most 1 percent p99 error at 8 KiB, 64 hosts, skew 1 | Not expected, error is unbounded under skew (ordinary example) | Unlikely, since 1,024 values give about 10 tail values per host (judgment) | Depends on bucket edges (judgment) | Expected when values span at most 10,000 to 1, since 512 bins exceed the 461 needed for α = 0.01. F1 confirmed it at 8 KiB, where the merged p99 error was at most 0.99 percent |
| Q2: total summaries at most 1 percent of exact storage | Yes, far below (arithmetic) | Yes, at the same budget (arithmetic) | Yes, at the same budget (arithmetic) | Yes, at the same budget (arithmetic) |
| Q4: fleet answer in under 1 second at 256 hosts and 32 KiB each | Yes, averaging 256 numbers (arithmetic) | Likely, since sorting up to 1,048,576 sampled values is a small job (judgment, to be measured) | Likely, since it adds bucket counts (judgment, to be measured) | Likely, since it adds up to 524,288 bin counts (judgment, to be measured) |
| Q5: same page decision as the exact p99 outside 297 to 303 ms | Fails: it pages at 475 ms when the exact value is 50 ms (ordinary example) | Unlikely at 295 and 305 ms, since about 10 tail values per host probably give more noise than the 1.7 percent margin (judgment, to be measured) | Depends on whether a bucket edge falls near 300 ms (judgment) | Expected, since an error within 1 percent cannot flip the decision outside the band (arithmetic from Q1 and C4) |
| Effort in six weeks | Smallest | Small | Small, but the bucket edges are a design choice of their own | Moderate, since the package exists but the bin limit needs care |

**Judgments checked against measurements in Semester I.** Several cells above were judgments. The measurements in Section 10 settled them: merged DDSketch met Q1, Q2 and Q5 at 8 KiB and Q4 at 32 KiB; the uniform sample stayed above 1 percent at 8 KiB in some settings and flipped one page decision at 295 ms; averaging failed Q5 only when hosts' latencies differed; and the fixed bucket histogram was not built. The cells keep their original wording so the reasoning at selection time stays visible.

A second, smaller choice is how to simulate hosts. Hosts can be objects inside one program, or separate operating system processes that send serialized summaries to a coordinator. Separate processes would measure the real size of a sent summary and make host isolation (F2) automatic, at the cost of setup and slower runs at 256 hosts. Objects in one program are simpler and meet every requirement above if summary sizes are counted as defined in Section 2.

### Selected solution

**Choice:** each simulated host builds one DDSketch from its own requests, using the package's sketch that caps the number of bins and collapses the lowest ones when the cap is reached. The bin cap is the host's budget divided by 16 bytes, and α is the finest accuracy whose bins still cover 1 ms to 10 s within that cap (Decision 1). A coordinator checks and merges the host sketches and answers the fleet quantile with the hosts and requests it covers. Averaging local p99 values and a uniform sample with counts run beside it as baselines, and exact pooling is the reference every answer is scored against. Hosts are objects inside one Python process (Decision 2).

**Reasons:**

1. **It is the only option expected to meet Q1 and Q5.** At 8 KiB the sketch has 512 bins, more than the 461 that α = 0.01 needs, so its error bound is in force. Experiment F1 measured at most 0.99 percent p99 error at 8 KiB across 10 runs (Section 9).
2. **It meets C1 and C2 by construction.** Merging adds bin counts, so order and grouping do not matter and counts are never lost. F1 found identical bins for five merge orders at every budget.
3. **The baselines stay because their failure is part of the result.** The decision guide planned for Semester II has to show where averaging and sampling break, not only that DDSketch works. Averaging already fails C2 and the ordinary example. Section 10.11 found it accurate when every host shares one latency distribution and 11.9 percent too high, with 5 false pages, when one small host is slow.
4. **The fixed bucket histogram is left out of the six week build.** A DDSketch is itself a histogram with fixed bucket edges, spaced by α instead of chosen by hand. Adding a Prometheus style histogram would mostly test my choice of edges, which does not answer the central question. It returns as a Semester II candidate if time allows.

**What this costs:** at 512 bytes and 2 KiB the error bound is 14.3 and 3.6 percent instead of 1 percent, so those budgets show the memory curve but cannot meet Q1. Every host in a run must use the same α, which becomes a checked rule in the Section 5 contract.

### Decision 1: fitting DDSketch into the two smallest budgets

| Part | Record |
|---|---|
| Context | At 16 bytes per bin, 512 bytes allow 32 bins and 2 KiB allow 128. Covering 1 ms to 10 s at α = 0.01 needs about 461 bins (Section 3 table), so the sketch must give up something at those budgets |
| Options | **A.** Keep α = 0.01 and let the package collapse the lowest bins when the cap is reached. **B.** Choose a coarser α so 1 ms to 10 s fits the cap: α = 0.143 for 32 bins and α = 0.036 for 128 bins, keeping the same cap as a safety limit. **C.** Drop the two smallest budgets from the grid |
| Choice | **B**, coarser α sized to the budget. At 8 KiB and 32 KiB, B and A are the same setting, α = 0.01 |
| Reasons | In F1 (Section 9), option A gave p99 errors of 432 to 1,316 percent (lognormal) and 2,248 to 15,155 percent (Pareto) at 512 bytes, and up to 2,136 percent at 2 KiB. Collapsing keeps only the 32 highest bins, which at α = 0.01 span a factor of about 1.9 below the single largest latency, so p99 falls into the collapsed bin and the answer depends on one outlier. Option B stayed inside its own bound in all 20 small budget runs: at most 1.0 and 14.3 percent at 512 bytes, at most 3.6 percent at 2 KiB. Option C would remove the left end of the error against memory curve, which is half of what the grid is meant to show |
| Consequences | α is no longer one fixed value: each run sets it from the budget, and all hosts and the coordinator must share it, because sketches with different α cannot be merged. The C4 bound check uses the run's α. At 512 bytes and 2 KiB, Q1 and Q5 are not expected to pass, and results will report those budgets as below the accuracy target, not as defects. Values outside the covered range never raise memory, because the bin cap holds. A value above the range moves the covered window up, and values below the window collapse into the lowest bin. The α bound then holds only for a quantile at or above the lowest uncollapsed bin, so the scorer reports that bin's value and flags any quantile that falls below it as outside the bound |
| Checked and untested after Assignment 6 | **Checked:** the four budgets with their α (0.143, 0.036, 0.01, 0.01) on lognormal and Pareto synthetic data, 4 traffic shapes, 4, 16, 64 and 256 hosts, 5 seeds each: all 2,560 DDSketch rows inside their bound (Section 10.14); merge order in T6 (four chain orders and a pairwise tree of 16 sketches at 2 KiB, 8 KiB and no cap). **Untested:** real latencies, bursty traffic, other α values or bin caps at the same budget, budgets between the four, merge orders and groupings beyond T6, and hosts that build with different α, which the coordinator rejects rather than merges |
| Reconsider if | Real Alibaba latencies span much more than 10,000 to 1 between the largest value and p50; a rank based sketch such as KLL in Semester II beats B at 512 bytes; or the merged p999 needs a finer α than the budget allows |

### Decision 2: simulated hosts as objects in one process

| Part | Record |
|---|---|
| Context | F2 requires each host to see only its own requests and stay within its budget, Q3 requires the grid to finish in 30 minutes, and the grid goes up to 256 hosts on one laptop |
| Options | **A.** Hosts are objects in one Python process, and the coordinator receives sketch objects inside an envelope. **B.** Hosts are separate operating system processes that send serialized sketches to the coordinator. **C.** One process, but every sketch passes through serialized bytes, so the coordinator only ever sees bytes |
| Choice | **A**, objects in one process. Isolation comes from the partitioner handing each host builder only its own array, and the budget comes from the bin cap and the byte count defined in Section 2 |
| Reasons | A side check (Section 9) found that the package's serialized format decodes into a sketch without its bin cap, and merging that into a capped sketch fails with an error at all four budgets. B and C would need my own encoder before any experiment can run. A is the shortest path to the walking skeleton in Section 9, and C1 to C4 are about what a summary can represent, which A tests fully (assumption A1) |
| Consequences | Isolation is enforced by code structure and a review, not by the operating system, so T2 must check that a host builder never receives another host's rows. Summary size is computed, not measured on a wire. There is no parallelism, which puts Q3 at risk: F1 took about 0.36 seconds per million latencies on my laptop, so the 10 million latency grid could need about 38 minutes |
| Reconsider if | The first full grid run misses Q3, in which case B with a small encoder of my own is the fallback; or Semester II adds network delay or late reports, which need real messages |
| Outcome after Assignment 6 | Kept. The Q3 risk was removed without processes: building each sketch from numpy bin counts made the grid about 4.8 times faster with identical bins (Section 10.13), and the full grid took under 30 minutes in the sandbox (Section 10.14). Processes stay as optional milestone M8 |

## 4 Architectural design

The system is one Python program that plays every part of the fleet: the data, the hosts, the monitoring coordinator and the judge. Two views describe it. The context view shows what lies outside the program, and the architecture view shows the parts inside one run.

### 4.1 Context view

![Context diagram. In the center is the fleet p99 simulator, one Python 3 program on my laptop. On the left the researcher sends grid settings and receives results, a run log and figures. Above it the Alibaba 2022 trace provides one 3 minute call graph file, downloaded once by hand and kept on local disk. At the lower left, the open source packages ddsketch and numpy are imported at run time. On the right the simulator pushes code, DESIGN.md and results to the zihad-patwary branch of the Git repository, which holds no raw trace data. The reviewer pulls from the repository and reruns the grid. A note says nothing runs on a real network.](assets/context_view.png)

**Figure 3.** Context view. The simulator has no live connection to anything outside the laptop: the trace is read from a local file, and results leave only through Git. The researcher stands in for the on call engineer and platform team from Section 1.

### 4.2 Architecture view

![Architecture diagram inside a dashed boundary labeled one Python 3 process on my laptop. A grid.json file is read once by part 1, the run controller. The controller calls part 2, the data source, with load dataset and seed, and sends the setting and fault plan (H, budget, alpha, expected host IDs, for example drop host 3 or lose the reply to host B) to part 5, the coordinator. A local CallGraph slice file, not committed, is read in chunks of one million rows by the data source. The data source passes latencies in milliseconds to part 3, the partitioner. The partitioner passes each partition and its count to part 4, the host builders, drawn as a stack of H boxes in the simulated color, each using the reused ddsketch package. It also passes all latencies to part 6, the exact reference. Host builders send a SummaryEnvelope to the coordinator. The coordinator checks each envelope's run, host, digest, parameters, count and bytes, merges accepted sketches, and after close sends a FleetAnswer or error to part 7, the scorer, which also receives the exact quantile from the exact reference. Its 12 rows per setting are saved by the run controller as one part file by rename, and all part files become results.csv, with run_log.txt beside them. A legend marks parts I build, reused parts, simulated parts and saved state.](assets/architecture_view.png)

**Figure 4.** Architecture view of one run, updated in Assignment 4 for the retry checks and the protected save. Arrows inside the boundary are Python function calls that pass the record named on the arrow. Saved state is drawn as cylinders and lives only on local disk.

| Part | Responsibility | Talks to, and how | Saved state | Runs where |
|---|---|---|---|---|
| 1 Run controller | Reads the grid, runs each setting and seed in order, tells the coordinator which hosts to expect, injects the fault plan, and saves each setting's rows once by rename (Section 7.3) | Reads grid.json once. Calls 2, sends each setting to 5, receives rows from 7 | Reads grid.json. Writes grid.lock, runner.pid, one part file per setting, results.csv, run_log.txt with package versions, outcomes and start and end times, and timing.csv with seconds per setting | The one Python process |
| 2 Data source | Produces a float array of latencies in ms: synthetic (lognormal or Pareto, seeded) or loaded from the Alibaba slice, keeping rows with rt > 0 and counting dropped rows by reason (F5) | Called by 1. Reads the CallGraph file in chunks. Returns latencies (and container IDs for Alibaba) to 3 | Reads the local CallGraph file. Holds nothing between runs | Same process |
| 3 Partitioner | Gives every latency exactly one host ID, by traffic skew or by container, and counts requests per host (F1) | Gives host h only partition h and its count. Gives 6 the full array | None | Same process |
| 4 Host builder, one per host | Builds one summary from its own partition within the byte budget, wraps it in a SummaryEnvelope (F2). Uses the ddsketch package for the DDSketch method | Receives one partition. Sends one envelope to 5 | None. Its sketch lives only until the coordinator has merged it | Same process. A simulated host, not a machine |
| 5 Coordinator | Checks each envelope's run, host, digest, α, count and bytes, recognizes resends, merges accepted sketches, closes the run, and answers a quantile with its coverage (F3, C1 to C4) | Receives the setting from 1 and envelopes from 4. Returns an outcome to each envelope and a FleetAnswer or error to 7 | In memory for one run: status, accepted host IDs with their digests, merged sketch, merged count, rejected and late hosts (Section 6.1). Discarded after scoring | Same process. Stands in for the monitoring backend |
| 6 Exact reference | Pools all latencies and returns the nearest rank quantile (F4) | Receives the full array from 3. Returns the exact value to 7 | None | Same process |
| 7 Scorer | Computes relative error, the 300 ms page decision and flip (Q5), checks the α bound (C4), and builds one result row per setting, method and quantile (F4, Section 6.1) | Receives from 5 and 6. Returns rows to 1 | None. Part 1 saves its rows | Same process |

### 4.3 What I build, reuse or simulate

| Kind | Items | Why | Status after Assignment 6 |
|---|---|---|---|
| Build | Run controller with the protected save, synthetic data source, partitioner, host builder wrapper with the digest, coordinator checks, exact reference, scorer, averaging and sampling baselines | These parts carry the requirements: coverage, resend and duplicate detection, safe saving, scoring and the page decision exist in no package | Implemented in `fleetsim/` and observed in tests (Sections 9.6 and 10) |
| Build | Alibaba loader and HostMap | Real latencies (F5) | Blocked: the trace is not downloaded. Semester II milestone M1 |
| Build | The slow small host skew case of Section 2 | The case where averaging is expected to fail | Implemented in Assignment 6 as skew `slow_small` in `fleetsim/partition.py`, observed in T17 and Section 10.11 |
| Reuse | `ddsketch` 3.0.1 for the sketch and its merge, `numpy` for data generation and sorting, the Alibaba 2022 trace for real latencies | Writing my own DDSketch would add a source of bugs without answering the question. A4 is checked by T6 and T9, and F1 already exercised merge and the bin cap | ddsketch and numpy in use. The trace is not used yet |
| Simulate | Hosts are objects and the network is a function call. Failures come from the fault plan (Section 6.1): a host failure is an envelope withheld, a lost reply is the same envelope sent again, a conflicting report is a second envelope with different content, a late report is one delivered after close, and a crash is the controller stopping itself between writing and committing a result file | The question is what a summary can represent (A1). Real machines and network timing are out of scope (Section 1) | Built as designed. The fault plan is read from the grid file, and a crash comes from the `--fault` option or a real `kill -9` |

### 4.4 Tracing one request: the ordinary example

This trace follows the fleet p99 query for the Section 2 ordinary example, at 8 KiB per host, through Figure 4.

1. **Run controller** reads the setting H = 2, budget 8 KiB, method DDSketch, q = 0.99. It derives a bin cap of 8,192 / 16 = 512 and α = 0.01, and tells the coordinator to expect hosts 0 and 1.
2. **Data source** returns 1,001,000 latencies: 985,000 at 20 ms, 15,000 at 50 ms, 980 at 100 ms and 20 at 900 ms.
3. **Partitioner** gives host 0 (Host A) its 1,000,000 latencies and host 1 (Host B) its 1,000, and passes all 1,001,000 to the exact reference.
4. **Host builders** each build a DDSketch with α = 0.01 and cap 512 and send an envelope: host 0 with count 1,000,000, host 1 with count 1,000.
5. **Coordinator** accepts both envelopes (right run, expected host, digest verified, not already accepted, same α, counts match, within budget), merges them, and answers 49.90 ms covering 2 of 2 hosts and 1,001,000 requests. The merged sketch occupies 192 bins, 3,072 bytes.
6. **Exact reference** returns 50 ms, position 990,990 of the sorted list.
7. **Scorer** records a relative error of 0.19 percent, inside the 1 percent bound, and no page, matching the exact decision. Averaging, scored in the same row set, reports 475 ms and pages.

Since Assignment 5 every step runs in the simulator with `python3 run_grid.py config/ordinary_example.json`, which gives exactly these values (49.902961 ms, 2 of 2 hosts, 1,001,000 requests, 0.19 percent, no page, averaging 475 ms). Section 10.7 reports the Assignment 6 run.

**A design choice in this path:** the coordinator checks every report's host ID and fingerprint instead of trusting the counts to reveal a duplicate. Merging Host B twice would leave the p99 at 49.90 ms in this example, because Host B is so small, so an accuracy check would not notice. Only the merged count would change, from 1,001,000 to 1,002,000. Checking identity catches the duplicate at the point where it enters, whether or not it moves the answer, which is what C2 requires. Assignment 4 refines this: an identical resend is acknowledged as already accepted, and only a different second report is rejected (Section 7.5).

## 5 Component design and interfaces

### 5.1 Component responsibilities

| Component | Responsible for | Not responsible for | Main input | Main output | Requirements |
|---|---|---|---|---|---|
| Run controller | Order of runs, seeds, fault plan, run log, protected save and resume | Any statistics | grid.json | Setting records, part files, results.csv, run_log.txt | F4, Q3, C5 |
| Data source | Producing clean latencies in ms and counting dropped rows | Deciding hosts | Dataset name, seed, file path | Latency array, drop counts | F5, A3 |
| Partitioner | One host per latency, request count per host | Summaries | Latency array, H, skew | H partitions with counts | F1 |
| Host builder | One summary per host within budget, filling the envelope honestly | Merging, knowing other hosts | One partition, method, α, bin cap | SummaryEnvelope | F2 |
| Coordinator | Accepting, acknowledging resends or rejecting envelopes, merging, closing, answering with coverage | Knowing the exact answer or the true host counts | Setting, envelopes, q | Outcomes, FleetAnswer or error | F3, C1, C2, C3, C4 |
| Exact reference | Nearest rank quantile of all data | Summaries | All latencies, q | Exact value | F4 |
| Scorer | Error, page decision, bound check, result rows | Changing any answer, saving files | FleetAnswer, exact value | 12 ResultRows per setting | F4, C4, Q1, Q5 |

### 5.2 Interface contract: answer a fleet quantile

This is the critical operation: it produces the only number the on call engineer would see. It implements **F3** (one fleet answer with coverage), **C2** (no request lost or counted twice), **C3** (a partial answer is never complete) and **C4** (a promised bound holds).

**Operations:** Assignment 4 splits the single call into three, so a report can be answered as it arrives and a resend can be recognized. `Coordinator(setting, method)` creates the run, `submit(envelope) → outcome` checks and merges one report, `close()` stops accepting reports, and `answer(q) → FleetAnswer or error` reads the result. Section 7.1 gives the pseudocode and Section 6.1 the full records.

**Input records:**

| Field | Type and rule | Example (Host A) |
|---|---|---|
| `setting.expected_hosts` | Set of host IDs the run expects. Integers 0 to H − 1 for synthetic data | {0, 1} |
| `setting.alpha` | Float in (0, 1), shared by every host in the run (Decision 1) | 0.01 |
| `setting.bin_cap` | Integer, budget in bytes divided by 16 | 512 |
| `envelope.run_id` | Setting key and method. Must match the run | `d7bf81687f:ddsketch` |
| `envelope.host_id` | One ID from `expected_hosts`. Alibaba container names are mapped to integers by the partitioner (Section 6.1, HostMap) | 0 |
| `envelope.attempt` | Integer ≥ 1, logged only | 1 |
| `envelope.request_count` | Integer ≥ 0, the number of requests the host summarized | 1,000,000 |
| `envelope.method` | "ddsketch" or "sample". The local p99 baseline sends no envelope (see Resolved below) | "ddsketch" |
| `envelope.alpha`, `envelope.bin_cap` | Must equal the setting | 0.01, 512 |
| `envelope.bytes_claimed` | Occupied bins × 16 as the host reports it. Logged only: the coordinator recomputes it | 752 (47 bins) |
| `envelope.digest` | 12 hexadecimal characters fingerprinting the summary (Section 6.1) | `312c07e9e5c0` |
| `envelope.summary` | The host's sketch object, or its sample | DDSketch with 1,000,000 values |
| `q` | Float, 0 < q < 1 | 0.99 |

**Output record, FleetAnswer:**

| Field | Meaning | Example |
|---|---|---|
| `estimate_ms` | Merged estimate of quantile q | 49.90 |
| `hosts_covered`, `hosts_expected` | Accepted envelopes and expected hosts | 2, 2 |
| `requests_covered` | Sum of accepted request counts | 1,001,000 |
| `missing_hosts` | Expected IDs with no accepted envelope | [] |
| `complete` | True only when `missing_hosts` is empty | true |
| `alpha` | The bound the estimate carries | 0.01 |
| `rejected` | List of (host_id, reason) for envelopes refused | [] |
| `late_hosts` | Hosts whose report arrived after `close()` | [] |
| `status` | "CLOSED" for every scored answer | "CLOSED" |
| `lowest_uncollapsed_ms` | Value of the lowest bin with its own count, so the scorer knows whether the bound applies at q | 19.89 |

**State changes:** for one run the coordinator holds a status (OPEN or CLOSED), a map from each accepted host ID to its digest, one merged sketch created with the run's α and bin cap, and the merged count. Each envelope is checked on its own. An accepted envelope adds its host ID and digest, merges its sketch and adds its count, all three together. A resend with the stored digest changes nothing. A rejected envelope changes nothing except being listed in `rejected`. After `close()`, reports are listed in `late_hosts` and never merged. `answer` reads the state and does not change it, so asking for p50 and p99 from the same merge gives consistent coverage. The state is discarded after the scorer writes its rows.

**Checks in `submit`, in order, and outcomes:**

| Order | Condition | Outcome | Requirement |
|---|---|---|---|
| 1 | `run_id` differs from the run | Rejected, `WRONG_RUN` | U8 |
| 2 | Run already closed | `LATE_AFTER_CLOSE`, listed in `late_hosts`, not merged | C3, S4 |
| 3 | Host ID not in `expected_hosts` | Rejected, `UNKNOWN_HOST` | C2 |
| 4 | Recomputed digest differs from `envelope.digest` | Rejected, `DIGEST_MISMATCH` | C2, M1 |
| 5 | Host already accepted with the same digest | `ALREADY_ACCEPTED`, nothing changes. Not a rejection | C2, U3 |
| 6 | Host already accepted with a different digest | Rejected, `DUPLICATE_HOST` | C2, U2 |
| 7 | α or bin cap differ from the setting (both are empty for the sample method) | Rejected, `PARAMETER_MISMATCH`. The package itself would raise an error on this DDSketch merge | Decision 1, U5 |
| 8 | `request_count` differs from the sketch's own count, or for a sample is smaller than the number of sampled values | Rejected, `COUNT_MISMATCH` | C2, M1 |
| 9 | Recomputed summary bytes above the budget: occupied bins × 16, or 8 per sampled value | Rejected, `BUDGET_EXCEEDED` | F2 |
| 10 | None of the above | `ACCEPTED`: merge, add count, store digest | C2, U4 |

The digest is checked before the duplicate test so that a host cannot pass a different summary off as a resend. The parameter, count and budget checks come after it because a true resend of an accepted envelope has already passed them.

**Checks in `answer`:**

| Order | Condition | Result | Requirement |
|---|---|---|---|
| 1 | q ≤ 0 or q ≥ 1 | Error `QUANTILE_OUT_OF_RANGE`, no number | Section 2 unsuccessful cases |
| 2 | No envelope accepted | Error `NO_SUMMARIES`, no number | C3 |
| 3 | Some expected hosts missing | Answer returned with `complete` false and `missing_hosts` listed | C3, U6 |

**What the caller does with each outcome.** *Added in Assignment 6 in answer to the Assignment 3 feedback, implemented in [fleetsim/caller.py](fleetsim/caller.py) and checked by T18.* The contract above says what the coordinator returns. The caller also needs a rule for what to do next.

| Outcome | Caller's next step | Why |
|---|---|---|
| `ACCEPTED`, `ALREADY_ACCEPTED` | Done for this window | The summary is counted exactly once, even after a lost reply |
| `DIGEST_MISMATCH`, `COUNT_MISMATCH`, `BUDGET_EXCEEDED` | Rebuild the summary from the host's own data and resend once. A second rejection is a host defect: stop sending, and the host stays in `missing_hosts` | The summary is damaged or broke a rule, and a fresh build may fix a one time fault |
| `DUPLICATE_HOST` | Investigate. Do not resend | The first accepted report stands. A second, different report from the same host means a host fault (M1) |
| `WRONG_RUN`, `UNKNOWN_HOST`, `PARAMETER_MISMATCH` | Fix the configuration. Resend only after the fix | The host has the wrong run, host ID or α and bin cap, so every resend would fail the same way |
| `LATE_AFTER_CLOSE` | Keep the summary for the next window | This answer is already closed and stays partial |

**Page decision rule.** A fleet wide page decision needs a complete answer. A partial answer is not evidence either way: in the ordinary example, the answer with Host B withheld is 49.90 ms from Host A alone, and it is Host B, the missing one, that is slow. So the caller gets one of four results:

```text
function decide_page(answer, threshold_ms, alpha):        # fleetsim/caller.py
    if answer has an error or no estimate:  return NO_ANSWER
    if not answer.complete:                 return INSUFFICIENT_COVERAGE
        # show "k of H hosts, missing [...]" and ask again after the missing hosts report
    decision = PAGE if answer.estimate_ms > threshold_ms else NO_PAGE
    near_threshold = threshold_ms lies inside estimate × (1 − alpha) to estimate × (1 + alpha)
    return decision, near_threshold                       # near: within the α band, a flip is possible
```

| Input, from T18 | Threshold | Caller result |
|---|---|---|
| Ordinary example, 2 of 2 hosts, 49.902961 ms | 50 ms | `NO_PAGE`, near threshold: the 1 percent band around 49.90 contains 50 |
| The same answer | 300 ms | `NO_PAGE` |
| Host B withheld, 1 of 2 hosts, 49.902961 ms | 10, 50 or 300 ms | `INSUFFICIENT_COVERAGE`, missing [1], whatever the number says |
| No hosts | Any | `NO_ANSWER` (`NO_SUMMARIES`) |
| Complete answers of 49.4, 50.0, 50.3, 50.6 and 475 ms | 50 ms | `NO_PAGE`, `NO_PAGE` near, `PAGE` near, `PAGE`, `PAGE` |

The result rows in Section 6.1 still record `page_estimate` for partial answers, because the scorer studies what each number would do. The caller rule is what acts on an answer. Run [experiments/caller_rule_demo.py](experiments/caller_rule_demo.py) to see the first four rows ([evidence/a6_caller_rule.txt](evidence/a6_caller_rule.txt)).

**Concrete examples.** Since Assignment 5 all nine examples run as tests against the real coordinator in [tests/test_fleetsim.py](tests/test_fleetsim.py), and each gives the stated result. Example 3 runs with 1,000,000 requests instead of 10,000,000, so its answer covers 937,500 requests.

| # | Input | Expected result | State after |
|---|---|---|---|
| 1 | Ordinary example: Host A (ID 0, 1,000,000) and Host B (ID 1, 1,000), α = 0.01, cap 512, q = 0.99 | 49.90 ms, 2 of 2 hosts, 1,001,000 requests, complete. Exact is 50 ms, error 0.19 percent | Accepted {0, 1}, count 1,001,000 |
| 2 | Example 1, then Host B's identical envelope again (attempt 2, after a lost reply) | `ALREADY_ACCEPTED`. Answer unchanged at 49.90 ms and 1,001,000. Without the check the count would read 1,002,000 | Unchanged |
| 3 | 16 expected hosts, host 3 withheld by the fault plan, 10,000,000 requests split evenly | Answer with 15 of 16 hosts, 9,375,000 requests, `complete` false, `missing_hosts` [3] | Accepted 15 IDs |
| 4 | An envelope with α = 0.036 sent to a run with α = 0.01 | Rejected `PARAMETER_MISMATCH`. Merging it directly raised "Cannot merge two DDSketches with different parameters" | Unchanged |
| 5 | Example 1 with q = 1.5 | Error `QUANTILE_OUT_OF_RANGE`, no number | Unchanged |
| 6 | No envelopes | Error `NO_SUMMARIES`, no number | Empty |
| 7 | Example 2, then a different envelope for Host B: 1,960 × 100 ms and 40 × 900 ms, digest `feac11a7cc54` | Rejected `DUPLICATE_HOST`. Answer unchanged | `rejected` [(1, DUPLICATE_HOST)] |
| 8 | Host A accepted, `close()`, then Host B | `LATE_AFTER_CLOSE`. Answer 49.90 ms, 1 of 2 hosts, 1,000,000 requests, `complete` false, `late_hosts` [1] | Accepted {0}, late [1] |
| 9 | Host B's envelope with `request_count` changed to 10,000 | Rejected `DIGEST_MISMATCH`. With the digest recomputed to match: `COUNT_MISMATCH` | Unchanged |

**Resolved in Assignment 4:**

- **Rank definition.** Error and page decisions use the nearest rank scoring reference, and C4 uses the package's rank as a separate bound check reference (Section 2 terms). The result row stores both (Section 6.1).
- **Host IDs for Alibaba data.** The partitioner maps container names to integers through a HostMap, so `host_id` stays an integer (Section 6.1).
- **Envelopes for the baselines.** The local p99 baseline has no envelope. The scorer computes it from the delivered partitions and marks its rows `c2_capable` false (Section 7.2).
- **Byte count.** The coordinator recomputes occupied bytes, and the host's claim is only logged (check 9).
- **Late reports.** `close()` ends the run. A later report gets `LATE_AFTER_CLOSE` and is listed but never merged (check 2, Section 8, S4).

**Reconciled with the code in Assignment 5:**

- **Sample quantile.** Assignment 4 left the sample method's read unspecified. The code uses a weighted nearest rank: every sampled value weighs `request_count` divided by the sample size, values are sorted, and the answer is the first value whose running weight reaches q times the total weight. A host with no more requests than the sample holds sends every value, as Host B does at 8 KiB.
- **Bound on a partial answer.** `bound_applies` is false whenever `complete` is false, because the bound check reference covers every host and a partial merge was never promised to match it.
- **Lowest uncollapsed bin.** The value of the lowest occupied bin, or of the next bin up once the store has collapsed, since a collapsed lowest bin also holds everything below it.
- **Errors keep their coverage fields.** `NO_SUMMARIES` lists every expected host as missing, so the result row still says what was expected.

**Reconciled with the code in Assignment 6:** nothing in the contract changed. The host builder now fills the same sketch faster (Section 7.2), so envelopes, digests and outcomes are unchanged, which T16 and the identical threshold grid confirm.

**Deferred:** whether a missing host should be retried before `close()` instead of the answer being labeled partial at once. In the simulator the fault plan decides, so the question matters only for a real deployment, which milestone M8 would add.

## 6 Data structure design

This section names every record the simulator creates, what each field holds, where it lives and which part owns it. The samples use the ordinary example from Section 2 unless a row says otherwise. Digests, byte counts and answers come from the desk check in Section 9.5, and setting keys from the hashing rule below, so none of them are invented.

### 6.1 Records and fields

**RunSetting**, one per setting of the grid. Created by the run controller from grid.json.

| Field | Type and rule | Sample |
|---|---|---|
| `setting_key` | String, the first 10 hexadecimal characters of the SHA-256 hash of the key fields below that have a value, written as JSON with sorted keys and no spaces. Empty fields are left out, so a synthetic setting's key does not change when a field it does not use is added. Same fields always give the same key | `d7bf81687f` (ordinary example). The Q1 setting with seed 1 is `02c4586649` |
| `dataset`, `dist` | "synthetic", "alibaba" or "ordinary_example"; "lognormal", "pareto", "alibaba" or "fixture" | "ordinary_example", "fixture" |
| `N` | Integer > 0, total latencies in the setting. Empty for Alibaba, where the count comes from the file after filtering | 1,001,000 |
| `H` | Integer, one of 2 (fixtures), 4, 16, 64, 256 | 2 |
| `skew` | Float 0, 1 or 2, or "slow_small" (implemented in Assignment 6: host H − 1 gets 0.1 percent of requests at 10 times the latency), or "fixture" | "fixture" |
| `budget_bytes` | Integer, one of 512, 2,048, 8,192, 32,768 | 8,192 |
| `seed` | Integer, 1 to 5 (0 for fixtures) | 0 |
| `target_p99_ms` | Float, one of 240, 295, 300, 305, 360 for the Q5 threshold cases, empty otherwise. When set, every latency is multiplied by one constant so the exact p99 equals it (Section 2) | Empty. A threshold case looks like 295 |
| `source` | String, Alibaba only: the 3 minute file name and the microservice used. Empty for synthetic data | Empty |
| `bin_cap`, `alpha` | Derived, not key fields: budget / 16, and α from Decision 1 | 512, 0.01 |
| `fault_plan` | List of delivery actions (below). A key field when not empty, so a fault test never shares a key with a clean run | Empty |
| `expected_hosts` | Derived: set of integer host IDs, 0 to H − 1 | {0, 1} |

Key fields: `dataset`, `dist`, `N`, `H`, `skew`, `budget_bytes`, `seed`, `target_p99_ms`, `source` and `fault_plan`. Derived fields are left out of the key because they follow from these.

**FaultPlan**, one per setting, empty for ordinary grid runs. Read from grid.json with the setting. Each entry is an action on one host's envelope.

| Action | Effect | Sample |
|---|---|---|
| `drop(host)` | The envelope is never delivered | `drop(3)` in contract example 3 |
| `lose_reply(host)` | The envelope is delivered and processed, but the outcome is not returned, so the host resends the same envelope with attempt + 1 | `lose_reply(1)` in Figure 7 |
| `alter(host, field, value)` | A second envelope for the host with different content | `alter(1, requests, 2000)` in T7 |
| `deliver_late(host)` | The envelope is delivered after `close()` | `deliver_late(1)` in Section 8 |
| `kill_before_commit=k` | Not a setting field but a command line option, `--fault kill_before_commit=k`: the process exits after writing setting k's temporary file and before renaming it. Because it is not in the key, the resumed results can be compared byte for byte with a clean run | `--fault kill_before_commit=12` in T15 |

**Partition and HostLedger**, one per host. Created by the partitioner. The ledger is the true request count per host, used by tests to check C2, and never shown to the coordinator, because a real monitoring backend would not have it.

| Field | Type and rule | Sample (Host B) |
|---|---|---|
| `host_id` | Integer 0 to H − 1 | 1 |
| `latencies` | Float array in ms, every value > 0 | 980 × 100.0 and 20 × 900.0 |
| `request_count` | Integer, the array length. Counts over all hosts sum to N | 1,000 |

**HostMap**, Alibaba data only. Created by the partitioner. Resolves the Section 5.2 open item on string IDs: containers are sorted by name and numbered from 0, so `host_id` stays an integer everywhere else.

| Field | Type and rule | Sample |
|---|---|---|
| `container_id` | String from the trace | a container name from the slice |
| `host_id` | Integer, position in the sorted list of containers | 0 |

**SummaryEnvelope**, one per delivery attempt. Created by a host builder.

| Field | Type and rule | Sample (Host B, first attempt) |
|---|---|---|
| `run_id` | String, `setting_key` + ":" + method. An envelope for another run is rejected | `d7bf81687f:ddsketch` |
| `host_id` | Integer in `expected_hosts` | 1 |
| `attempt` | Integer ≥ 1, increases on every resend. Logged only, never used to decide | 1 |
| `method` | "ddsketch" or "sample". The local p99 baseline has no envelope (Section 5.2) | "ddsketch" |
| `request_count` | Integer ≥ 0 | 1,000 |
| `alpha`, `bin_cap` | Must equal the setting. Empty for "sample" | 0.01, 512 |
| `bytes_claimed` | Integer, what the host says it used. Logged only, because the coordinator recomputes it | 1,776 (111 bins) |
| `digest` | String, 12 hexadecimal characters: SHA-256 of α, bin cap, request count, zero count and the sorted list of (bin index, count) pairs. For "sample", of the sorted sample and the count. Two envelopes with the same digest carry the same summary | `c7b6023ff119` |
| `summary` | The host's sketch, or its sample for the "sample" method | DDSketch with 1,000 values |

**CoordinatorState**, one per run (setting and method), in memory only. Owned by the coordinator.

| Field | Type and rule | Sample after Figure 7 |
|---|---|---|
| `status` | "OPEN" or "CLOSED". Moves only from OPEN to CLOSED | "CLOSED" |
| `accepted` | Map from host ID to digest. At most one entry per host | {0: `312c07e9e5c0`, 1: `c7b6023ff119`} |
| `merged` | Capped DDSketch with the run's α and bin cap, or a merged weighted sample | 192 bins over its occupied range |
| `merged_count` | Integer, the sum of accepted request counts | 1,001,000 |
| `rejected` | List of (host ID, code) | [(1, DUPLICATE_HOST)] in T7 |
| `late` | List of host IDs that arrived after close | [] |

**FleetAnswer**: the Section 5.2 output, with three fields added in Assignment 4: `status` (always "CLOSED" when scored), `late_hosts`, and `lowest_uncollapsed_ms`, the value of the lowest bin that still has its own count (19.89 ms in the ordinary example), so the scorer can tell whether the bound applies to the asked quantile.

**ResultRow**, one per setting, method and quantile, so 3 methods × 4 quantiles = 12 rows per setting. Created by the scorer. This answers the Assignment 3 open question about where the bound flag and represented range go.

| Field group | Fields | Sample (ordinary example, DDSketch, q = 0.99) |
|---|---|---|
| Key | `setting_key`, `method`, `q` | `d7bf81687f`, "ddsketch", 0.99 |
| Setting copy | `dataset`, `dist`, `N`, `H`, `skew`, `budget_bytes`, `seed`, `alpha`, `bin_cap` | "ordinary_example", "fixture", 1,001,000, 2, "fixture", 8,192, 0, 0.01, 512 |
| Answer | `estimate_ms`, `hosts_covered`, `hosts_expected`, `requests_covered`, `complete`, `missing_hosts`, `rejected`, `late_hosts` | 49.90, 2, 2, 1,001,000, true, "", "", "" |
| Scoring | `exact_ms` (scoring reference), `rel_error_pct`, `bound_ref_ms` (bound check reference), `bound_applies`, `within_bound`, `lowest_uncollapsed_ms` | 50.0, 0.19, 50.0, true, true, 19.89 |
| Decision (Q5) | `page_exact`, `page_estimate`, `flip`, `in_band` | false, false, false, false |
| Cost | `summary_bytes_total`, `summary_bytes_max_host` | 2,528, 1,776 |
| Provenance | `schema_version`, `status`, `c2_capable`, `grid_hash`, `code_version` | 1, "OK", true, hash of grid.json, Git commit |

`page_estimate` and `flip` judge the number alone, also on rows where `complete` is false; the caller rule in Section 5.2 never acts on such a row. `status` is "OK" or an error code such as `NO_SUMMARIES`, in which case the answer and scoring fields are empty, never 0. `c2_capable` is false only for the local p99 baseline. The page decision fields are filled only for q = 0.99, because Q5 is about the p99.

**Changed in Assignment 5:** `merge_seconds` moved out of the row. A time differs on every run, so keeping it would have broken the byte identical resume that C5 requires. The run controller writes seconds per setting to `timing.csv` instead (Section 6.3).

**DropCounts**, one per Alibaba file. Created by the data source (F5).

| Field | Type and rule | Sample |
|---|---|---|
| `rows_read` | Integer | measured when the file is loaded |
| `kept` | Integer, rows with rt > 0, a container and the chosen call type | measured |
| `dropped_by_reason` | Map of reason to integer: "negative time", "missing container", "wrong call type", "zero time" | measured |
| Rule | `kept` + sum of `dropped_by_reason` = `rows_read` | checked by T5 |

### 6.2 Relationships

![Diagram of the records. grid.json, saved on disk and committed, gives one to many RunSetting records. Each RunSetting has one FaultPlan and is split into H Partition and HostLedger records. Each partition gives one or more SummaryEnvelope attempts. Many envelopes feed one CoordinatorState per setting and method, held in memory. The coordinator gives one FleetAnswer per quantile. A FleetAnswer and the exact value make a ResultRow. Twelve result rows are written to one part file per setting, and all part files are combined into results.csv, committed to Git. grid.lock, runner.pid and run_log.txt sit on disk beside them.](assets/data_records.png)

**Figure 6.** The records and their relationships. Blue records are created by my code, orange ones are simulated inputs or messages, and grey cylinders are saved on local disk.

- One grid has many settings, and one setting has one fault plan and H partitions.
- One partition gives one or more envelope attempts. Only one per host can be accepted.
- One setting and one method share one coordinator state, which gives one answer per quantile.
- One setting gives exactly one part file of 12 rows. results.csv is derived from the part files and can always be rebuilt from them.

### 6.3 Persistence and ownership

| Record | Lives in | Created and changed by | Lifetime | In Git |
|---|---|---|---|---|
| grid.json | `config/` | Me, by hand | Until the grid changes | Yes |
| RunSetting, FaultPlan | Memory | Run controller | One setting | No |
| Partition, HostLedger, HostMap | Memory. HostMap is also written to `data/host_map.csv` | Partitioner | One setting | No, it holds trace data |
| SummaryEnvelope | Memory | Host builder creates it. Nobody changes it | Until the coordinator returns an outcome | No |
| CoordinatorState | Memory | Coordinator only | One setting and method, discarded after scoring | No |
| FleetAnswer | Memory | Coordinator | Until scored | No |
| ResultRow | `out/<grid_hash>/parts/<setting_key>.csv` | Scorer creates. Run controller saves | Permanent, never edited | Only through results.csv |
| results.csv | `out/<grid_hash>/results.csv`, copied to `evidence/` | Run controller rebuilds it at the end | Rebuilt on every finish | Yes, the copy in `evidence/` |
| grid.lock | `out/<grid_hash>/` | Run controller, written once | Life of the output folder | No |
| runner.pid | `out/<grid_hash>/` | Run controller, created on start and removed on finish | One process | No |
| run_log.txt | `out/<grid_hash>/`, copied to `evidence/` | Run controller, append only | Permanent | Yes, the copy |
| timing.csv | `out/<grid_hash>/` | Run controller, append only, one line per computed setting | Permanent. Never compared, because times differ between runs | Through the evidence files |
| Alibaba file | `data/`, ignored by Git | Me, by hand | Until deleted | No, no license (Section 2) |

Nothing in memory survives a crash, and nothing needs to: a setting is recomputed from grid.json and its seed, so the only state worth protecting is the part files. Section 7.3 explains how they are protected.

### 6.4 Uniqueness and correctness rules

| ID | Rule | Enforced by | Requirement |
|---|---|---|---|
| U1 | `setting_key` is unique within a grid. Two settings with identical fields are one setting | Run controller refuses a grid with a repeated key | F4 |
| U2 | Within a run, at most one envelope per host ID is accepted | Coordinator, `accepted` map | C2 |
| U3 | An envelope whose run ID, host ID and digest match an accepted one changes nothing and returns `ALREADY_ACCEPTED` | Coordinator | C2 |
| U4 | `merged_count` equals the sum of accepted request counts and the merged sketch's own count | Coordinator. Checked by T7 | C2 |
| U5 | Every accepted envelope has the run's α and bin cap | Coordinator | Decision 1 |
| U6 | `hosts_covered` + number of `missing_hosts` = `hosts_expected`, and `complete` is true only when nothing is missing | Coordinator | C3 |
| U7 | (`setting_key`, `method`, `q`) appears once in results.csv. A part file is either complete or absent | Run controller, by renaming a finished temporary file, and by checking every committed part on resume (12 rows, matching key, no repeated pair) | C5 |
| U8 | All rows in one results.csv share one `grid_hash` and one `code_version` | grid.lock check on start | C5, F4 |
| U9 | `kept` + dropped rows = rows read | Data source | F5 |

## 7 Algorithm design and execution

The critical operation is answering a fleet quantile (Section 5.2), and the correctness rule it must protect is **C2: no request is lost or counted twice**, together with C3 (a partial answer says so). The rule is at risk whenever two activities overlap: a resent report arriving after the first one was already merged, a report arriving after the answer was closed, or the program being killed while it saves results. Section 7.1 gives the coordinator, 7.2 the per setting run, 7.3 the protected save, and 7.4 to 7.6 trace the normal and interrupted sequences.

### 7.1 Coordinator: submit, close, answer

```text
constant BYTES_PER_BIN = 16

function digest(summary, alpha, bin_cap, request_count):
    pairs = sorted list of (bin_index, bin_count) for every nonzero bin   # sorted sample for "sample"
    text  = canonical JSON of {alpha, bin_cap, request_count, zero_count, pairs}
    return first 12 hex characters of SHA256(text)

function occupied_bytes(sketch):
    if sketch has no counts: return 0
    return (highest_nonzero_bin - lowest_nonzero_bin + 1) * BYTES_PER_BIN

function summary_bytes(summary):
    if summary is a sketch: return occupied_bytes(summary)
    else:                   return 8 * size(summary)              # 8 bytes per sampled value

class Coordinator:
    create(setting, method):
        run_id   = setting.setting_key + ":" + method
        method   = method                                         # "ddsketch" or "sample"
        expected = setting.expected_hosts
        budget   = setting.budget_bytes
        alpha    = setting.alpha;  bin_cap = setting.bin_cap      # both empty for "sample"
        status   = OPEN
        accepted = empty map host_id -> digest
        if method == "ddsketch": merged = new capped DDSketch(alpha, bin_cap)
        else:                    merged = new empty weighted sample   # (value, weight) pairs
        merged_count = 0
        rejected = empty list;  late = empty list

    submit(env) -> outcome:
        if env.run_id != run_id:            return reject(env, WRONG_RUN)
        if status == CLOSED:                append env.host_id to late; return LATE_AFTER_CLOSE
        if env.host_id not in expected:     return reject(env, UNKNOWN_HOST)
        d = digest(env.summary, env.alpha, env.bin_cap, env.request_count)
        if d != env.digest:                 return reject(env, DIGEST_MISMATCH)
        if env.host_id in accepted:
            if accepted[env.host_id] == d:  return ALREADY_ACCEPTED          # a retry: change nothing
            else:                           return reject(env, DUPLICATE_HOST)
        if env.alpha != alpha or env.bin_cap != bin_cap:
                                            return reject(env, PARAMETER_MISMATCH)
        if method == "ddsketch" and round(env.summary.count) != env.request_count:
                                            return reject(env, COUNT_MISMATCH)
        if method == "sample" and env.request_count < size(env.summary):
                                            return reject(env, COUNT_MISMATCH)
        if summary_bytes(env.summary) > budget:
                                            return reject(env, BUDGET_EXCEEDED)
        # accept step: build the new state aside, then switch to it in one assignment
        candidate = copy of merged
        if method == "ddsketch": candidate.merge(env.summary)     # adds bin counts
        else: add each sampled value with weight env.request_count / size(env.summary)
        # if anything above raises, nothing below runs and the state is unchanged
        merged = candidate
        merged_count = merged_count + env.request_count
        accepted[env.host_id] = d
        return ACCEPTED

    reject(env, code):
        append (env.host_id, code) to rejected       # the only change a rejection makes
        return code

    close():
        status = CLOSED              # from now on no envelope can change the answer. Calling it twice is harmless

    answer(q) -> FleetAnswer or error:
        if not (0 < q < 1):     return error QUANTILE_OUT_OF_RANGE
        if accepted is empty:   return error NO_SUMMARIES
        missing = sorted(expected - keys(accepted))
        return FleetAnswer(estimate_ms = merged.quantile(q),
                           hosts_covered = size(accepted), hosts_expected = size(expected),
                           requests_covered = merged_count, missing_hosts = missing,
                           complete = (missing is empty), status = status,
                           alpha = alpha,
                           lowest_uncollapsed_ms = value of merged's lowest bin (empty for "sample"),
                           rejected = rejected, late_hosts = late)
```

Each check reads only the envelope and the current state, so the order in which hosts arrive does not matter. Merging adds bin counts, which gives the same bins in any order (C1, confirmed in F1). The digest is recomputed by the coordinator, so a host cannot make a different summary look like a retry.

### 7.2 One setting

```text
function run_setting(setting) -> list of 12 result rows:
    if setting.dataset is a fixture:                                       # the Section 2 examples
        parts = the fixture's fixed host partitions;  data = all parts pooled
    else:
        data = data_source.synthetic(setting.dist, setting.N, setting.seed)
        if setting.skew == "slow_small":                                   # added in Assignment 6
            parts, ledger = partitioner.split(data, setting.H, "slow_small", setting.seed)
            data = all parts pooled                  # host H - 1 holds 0.1 % of requests, x 10
            if setting.target_p99_ms is set:         # scale after the slow host changed the data
                f = setting.target_p99_ms / nearest_rank(data, 0.99)
                data = data * f;  parts = [p * f for p in parts]
        else:
            if setting.target_p99_ms is set:                               # Q5 threshold cases
                data = data * (setting.target_p99_ms / nearest_rank(data, 0.99))   # order kept
            parts, ledger = partitioner.split(data, setting.H, setting.skew, setting.seed)
    exact     = {q: nearest_rank(data, q) for q in QUANTILES}              # scoring reference
    bound_ref = {q: package_rank(data, q) for q in QUANTILES}              # bound check reference
    plan = parse(setting.fault_plan)      # sets drop, lose_reply, deliver_late and a map alter
    rows = []
    for method in ["ddsketch", "sample"]:
        env   = {h: host_builder(h, parts[h], method) for h in 0 .. H - 1}
        coord = Coordinator(setting, method)
        for h in 0 .. H - 1:                                               # delivery order
            if h in plan.drop or h in plan.deliver_late: continue
            log(coord.submit(env[h]))              # if h in lose_reply, this reply is lost
            last = env[h]
            if h in plan.lose_reply:
                last = env[h] with attempt + 1
                log(coord.submit(last))                                    # expected ALREADY_ACCEPTED
            if h in plan.alter:
                other = host_builder(h, parts[h] repeated to plan.alter[h] values, method)
                other.attempt = last.attempt + 1
                log(coord.submit(other))                                   # expected DUPLICATE_HOST
        coord.close()
        for h in plan.deliver_late:
            log(coord.submit(env[h]))                                      # expected LATE_AFTER_CLOSE
        for q in QUANTILES:
            rows.append(scorer.row(setting, method, q, coord.answer(q), exact[q], bound_ref[q]))
    delivered = [parts[h] for every h not in plan.drop and not in plan.deliver_late]
    rows += scorer.local_p99_rows(setting, delivered, exact)              # c2_capable = false
    return rows
```

Assignment 5 replaced the three helpers the Assignment 4 version left undefined (`envelopes_in_delivery_order`, `late_envelopes` and `delivered`) with the explicit loop the code in [fleetsim/runner.py](fleetsim/runner.py) uses. `alter(1, requests, 2000)` repeats Host B's 1,000 latencies to 2,000 values, which gives the 1,960 × 100 ms and 40 × 900 ms of T7.

**Host builder, changed in Assignment 6.** Assignment 5 added each latency to its sketch one at a time, which was most of the 6.1 seconds per setting (Section 9.4). The builder now computes every bin key at once and adds each distinct key once with its count:

```text
function build_ddsketch(values, alpha, bin_cap):              # fleetsim/hosts.py
    sketch = new capped DDSketch(alpha, bin_cap)
    keys = ceil(log_gamma(v)) + offset for every value v, computed with numpy
    for every v within 1e-9 of a bin edge:                    # numpy's log may differ in the last bit
        key of v = sketch.mapping.key(v)                      # the package's own rule decides
    for each distinct key k, in ascending order, holding c values:
        sketch.store.add(k, c)                                # the package's capped store
    sketch.count = number of values
    sketch.min = smallest value;  sketch.max = largest value
    return sketch
```

The capped store keeps the window of bins that ends at the largest key and folds everything below into its lowest bin, whatever order the keys arrive in, so the result has the same bins as the one at a time builder. T16 checks this bin for bin, digest for digest and quantile for quantile at all four budgets, and the 25 setting threshold grid gave all 300 rows identical to Assignment 5's (Section 10.13). The one at a time builder is kept in the code as the reference T16 compares against.

### 7.3 Protected save and resume

The second overlap is between the program and the outside world: the laptop can sleep, run out of battery or be killed while results are being written. The rule protected here is **C5**: every setting's rows are saved completely once or not at all.

```text
function run_grid(grid_path, out_root):
    grid       = read_json(grid_path)
    grid_hash  = first 10 hex characters of SHA256(canonical JSON of grid)
    code_ver   = current Git commit, plus "-dirty-" and the first 8 hex characters of
                 SHA256 of the uncommitted changes to the simulator code (fleetsim/ and
                 run_grid.py) if there are any, so two different edits never share a version
    out_dir    = out_root / grid_hash
    create out_dir/parts if missing

    if out_dir/runner.pid exists and the process it names is alive: stop with RUNNER_ACTIVE
    write own process ID to out_dir/runner.pid       # a stale file from a crash is simply replaced
    if out_dir/grid.lock exists:
        if its (grid_hash, code_ver) differs from ours:  stop with VERSION_CHANGED
    else:
        write (grid_hash, code_ver) to grid.lock
    append STARTED with time and package versions to run_log

    for each file f matching out_dir/parts/*.tmp:
        delete f;  append "discarded f" to run_log                 # an unfinished save from a crash
    done = empty set
    for each file f matching out_dir/parts/*.csv:                   # trust, but check, every committed part
        if f has the header and exactly 12 rows, every row's setting_key equals f's name,
           and every (method, q) pair appears once:
            add f's name to done
        else:
            rename f to f + ".invalid";  append "invalid part f, recomputed" to run_log

    for position, setting in expand(grid):                          # fixed order, U1 checked here
        if setting.setting_key in done: continue
        rows = run_setting(setting)
        save_part(out_dir, setting.setting_key, rows, position)

    rebuild out_dir/results.csv from all part files, sorted by (setting_key, method, q),
        written to results.csv.tmp and renamed, like a part
    append FINISHED with time to run_log
    delete out_dir/runner.pid

function save_part(out_dir, key, rows, position):
    tmp   = out_dir/parts/key.csv.tmp
    final = out_dir/parts/key.csv
    write header and rows to tmp;  flush;  fsync(tmp)
    if option kill_before_commit == position: exit immediately       # T15 only
    rename tmp to final            # the commit point: the operating system makes this all or nothing
    fsync(out_dir/parts)           # so the rename itself survives a power loss
```

A part file name exists only after its contents are fully on disk, so a crash leaves either a finished part or a `.tmp` file, never a half written `.csv`. The check on resume is a second line of defense: on macOS, `fsync` does not force the drive's own cache, so a power cut could in rare cases keep a rename but lose the data behind it, and a hand edited part (M2) would also fail the check. Either way the bad part is set aside and recomputed, not trusted. Because every setting is deterministic for its seed, recomputing the interrupted setting gives the same rows it would have saved.

**Changed while writing the code in Assignment 5:** the dirty hash covers only the simulator code, not the whole repository, because evidence files written during a run would otherwise change the code version in the middle of that run. `results.csv` is now saved by rename too, so a kill during the final rebuild cannot leave a half written results file. A grid with a repeated setting key stops with `DUPLICATE_SETTING` before anything is written (U1).

### 7.4 Normal sequence: the ordinary example

| Step | Component | Input | Saved state after | What the caller sees |
|---|---|---|---|---|
| 1 | Run controller | Ordinary example setting `d7bf81687f`, α 0.01, cap 512 | Coordinator OPEN, nothing accepted | Nothing yet |
| 2 | Host builder 0 → Coordinator | Envelope host 0, 1,000,000 requests, 752 bytes, digest `312c07e9e5c0` | accepted {0}, count 1,000,000 | Host 0 gets `ACCEPTED` |
| 3 | Host builder 1 → Coordinator | Envelope host 1, 1,000 requests, 1,776 bytes, digest `c7b6023ff119` | accepted {0, 1}, count 1,001,000 | Host 1 gets `ACCEPTED` |
| 4 | Run controller → Coordinator | `close()`, then `answer(0.99)` | status CLOSED | FleetAnswer 49.90 ms, 2 of 2 hosts, 1,001,000 requests, complete |
| 5 | Scorer | FleetAnswer, exact 50 ms | 12 rows in memory | Error 0.19 percent, no page, same decision as exact |
| 6 | Run controller | 12 rows | `parts/d7bf81687f.csv` committed by rename | Log line "committed d7bf81687f" |

### 7.5 Interrupted sequence 1: the reply is lost and the host resends

![Sequence diagram with five lifelines: run controller, host builder 0, host builder 1, coordinator and scorer. In the normal case band, host 0 submits attempt 1 with digest 312c07e9e5c0 and gets ACCEPTED, leaving the coordinator with count 1,000,000; host 1 submits attempt 1 with digest c7b6023ff119. In the interruption band, the ACCEPTED reply to host 1 is lost, shown as a red dashed line ending in a cross, although the coordinator already holds hosts 0 and 1 and count 1,001,000. Host 1 resends attempt 2 with the same digest and gets ALREADY_ACCEPTED with no change. In the final band the controller calls close and answer for q 0.99, and the coordinator sends the scorer a FleetAnswer of 49.90 ms covering 2 of 2 hosts and 1,001,000 requests; the scorer notes exact 50 ms, error 0.19 percent and no page. A footnote says that without the retry check the count would be 1,002,000.](assets/sequence_retry.png)

**Figure 7.** The ordinary example with the fault plan `lose_reply(1)`. The coordinator saved Host B's report before the reply was lost, so the resend must not be merged again. Digests and the 49.90 ms answer come from the desk check (Section 9.5).

Steps 1 to 3 are as in 7.4, except that Host B never receives `ACCEPTED`. Then:

| Step | Component | Input | Saved state after | What the caller sees |
|---|---|---|---|---|
| 3a | Host builder 1 → Coordinator | The same envelope, attempt 2, digest `c7b6023ff119` | Unchanged: accepted {0, 1}, count 1,001,000 | Host 1 gets `ALREADY_ACCEPTED`, the outcome of its first attempt |
| 3b | Host builder 1 → Coordinator | `alter(1, requests, 2000)`: attempt 3 with different content, digest `feac11a7cc54` | Unchanged, plus (1, DUPLICATE_HOST) in `rejected` | Host 1 gets `DUPLICATE_HOST` |
| 4 to 6 | As in 7.4 | | | The same 49.90 ms, 2 of 2 hosts, 1,001,000 requests. `rejected` lists step 3b |

Without step 3a's check, the resend would be merged a second time and the count would read 1,002,000. In this example the p99 hides the mistake because Host B is tiny, which is why the coordinator checks identity and not accuracy (Section 4.4). In the C2 example of Section 2 the same mistake moves the p99 from 10.07 ms to 198.37 ms, measured in the desk check.

### 7.6 Interrupted sequence 2: killed while saving

![Sequence diagram with four lifelines: researcher, run controller, run_setting and the output folder on disk. In process 1, the researcher starts the threshold grid; the controller checks grid.lock and creates runner.pid, runs settings 0 to 11, and for each writes a temporary file, syncs it and renames it. For setting 12 it writes and syncs 12.csv.tmp and is then killed, shown in red. A note says the disk holds 12 committed parts, one temporary file, no results.csv, and a log without FINISHED. In process 2, the researcher starts the same grid again; the controller finds grid.lock matches and the old runner.pid is dead, deletes 12.csv.tmp and logs it as discarded, skips settings 0 to 11, runs settings 12 to 24, commits each part by rename, rebuilds results.csv from 25 parts and reports FINISHED. A note says 300 rows, no duplicate keys and the same bytes as an uninterrupted run.](assets/sequence_resume.png)

**Figure 8.** The adverse scenario selected for demonstration (Section 8.3), drawn as it is expected to happen with the 25 setting threshold grid. The same sequence ran on a toy grid of 8 settings in the desk check, and Assignment 5 ran it on the real 25 setting grid (Section 10.8).

| Moment | Saved on disk | What the researcher sees |
|---|---|---|
| Killed after `fsync(12.csv.tmp)`, before the rename | 12 committed part files, `12.csv.tmp`, grid.lock, a dead runner.pid, run_log ending without FINISHED | The process is gone and there is no results.csv. No partial results exist to be misread |
| Restart with the same grid and code | grid.lock matches, so the run continues. The stale runner.pid belongs to a dead process and is replaced. Each of the 12 committed parts passes the check of 12 rows with its own key | Log: "discarded 12.csv.tmp", then 12 "skipped" lines |
| Settings 12 to 24 run and commit | 25 part files | Log: 13 "committed" lines |
| Finish | results.csv with 25 × 12 = 300 rows, rebuilt from the parts | FINISHED in the log. The file is identical to an uninterrupted run |

In the figure and this table, `12.csv.tmp` stands for setting 12's part file. Real part files are named by setting key, so in the recorded runs it was `9518908f2a.csv.tmp` (Section 10.8).

### 7.7 Why the correctness rule holds when activities overlap

| Overlap | What could go wrong | What the algorithm does | Why C2, C3 or C5 still holds |
|---|---|---|---|
| Reports from many hosts arrive in any order | The answer depends on timing | Each check looks at one envelope and the state. Merging adds counts | Addition is order free (C1, F1). The count is the sum of accepted counts in any order (U4) |
| A resend arrives after the first copy was merged | The host's requests are counted twice | The digest of a resend matches the stored digest, so it returns `ALREADY_ACCEPTED` and changes nothing | Only the first copy is in `accepted`, so each host is counted once (U2, U3) |
| A different report for an accepted host | Counting a host twice, or silently replacing its data | `DUPLICATE_HOST`, logged in `rejected` | The first accepted report stands, and the conflict is visible in the result row |
| A report arrives after the answer was closed | The answer changes after it was scored, or the late host is silently included | `LATE_AFTER_CLOSE`, listed in `late_hosts`, never merged | A scored answer is a snapshot. It still lists the late host as missing, so C3 keeps it labeled partial |
| A merge fails halfway | Bins merged but the count not added, or the reverse | The new sketch is built aside, then the sketch, count and accepted map change together | Either all three changes happen or none (U4) |
| The program is killed during a save | A half written file read as complete, or rows saved twice after a restart | Write to `.tmp`, sync, rename. On restart, delete `.tmp`, check each committed part, and skip only those that pass | A part exists only when complete, a committed setting is never run again, and a part damaged after its rename is recomputed instead of trusted (U7) |
| Two runners start on the same output folder | Both write the same setting | runner.pid check stops the second with `RUNNER_ACTIVE` | One writer per folder. Even without the check, both would write identical bytes and the rename would leave one whole file |
| A resume with a changed grid or code | Rows from two versions mixed in one results.csv | grid.lock check stops with `VERSION_CHANGED` | All rows share one grid hash and code version (U8) |

The simulator is single threaded, so in this build "together" is automatic: nothing else runs between the three updates of the accept step. If Semester II builds host sketches in parallel processes (the Decision 2 fallback), only the coordinator's accept step needs a lock, because it is the only place where shared state changes.

## 8 Failures and security

The simulator has no real network or users, so every failure below is injected by the fault plan (Section 6.1) or happens to the laptop itself. Each scenario is a real failure of the monitoring system the simulator stands in for, and the design has to show what the caller would see when it happens.

### 8.1 Adverse scenarios

| # | Scenario and how it is caused here | What remains saved | What the caller observes | Recovery or response | Requirements and tests |
|---|---|---|---|---|---|
| S1 | **A host's report never arrives.** The overloaded host is the one most likely to stop reporting. Fault plan `drop(3)` with 16 hosts | Coordinator state with 15 accepted hosts and 9,375,000 requests (even split of 10,000,000). The result row is saved normally | FleetAnswer with 15 of 16 hosts, `missing_hosts` [3], `complete` false. The row has `complete` false, so no analysis can treat it as a full fleet number | No retry in this build: the answer is labeled partial instead of waiting. In a real system the host would be retried until the deadline. If every host is dropped, `NO_SUMMARIES` and no number | C3. T8 |
| S2 | **The reply is lost and the host resends.** Fault plan `lose_reply(1)` in the ordinary example (Figure 7) | First copy accepted and merged. The resend changes nothing | The host gets `ALREADY_ACCEPTED`. The answer is unchanged: 49.90 ms, 2 of 2 hosts, 1,001,000 requests | Automatic: the digest identifies the resend. A different second report gets `DUPLICATE_HOST` and appears in the row's `rejected` field | C2. T7 |
| S3 | **The program is killed while saving results.** Laptop sleep, battery, Ctrl+C or `kill -9` during the grid. The `--fault kill_before_commit=12` option makes it repeatable (Figure 8) | Every committed part file, one `.tmp` file for the setting being written, grid.lock, run_log without FINISHED. No results.csv | The run stops. There is no results.csv, so no partial results can be mistaken for the full grid | Run the same command again. It deletes the `.tmp` file, checks each committed part, skips the valid ones, sets aside any that fail the check as `.invalid`, recomputes the rest and rebuilds results.csv. Identical to an uninterrupted run. If a stale runner.pid names a process number the system has since reused, the run stops with `RUNNER_ACTIVE` and names the file, which I delete by hand | C5. T15. Selected for demonstration (8.3) |
| S4 | **A report arrives after the answer was closed.** Fault plan `deliver_late(1)` in the ordinary example | The answer already scored: Host A only, 1,000,000 requests. The late report is logged and not merged | The host gets `LATE_AFTER_CLOSE`. The answer stays 1 of 2 hosts, `complete` false, with host 1 in both `missing_hosts` and `late_hosts`. Measured in the desk check | None for this answer, which is a snapshot. The next interval would include the host. Changing a scored answer would make two different numbers exist for the same minute | C3. T8 variant |
| S5 | **Values outside the covered range collapse below the asked quantile.** At a small budget, or when real Alibaba latencies span more than the bin cap covers | The merged sketch with its lowest bins collapsed, and `lowest_uncollapsed_ms` in the row | The estimate is still returned, but `bound_applies` is false and `within_bound` is empty, so the number is reported as outside the α bound rather than as a bound failure | Read the row as "no guarantee". Use a larger budget, or revisit Decision 1 if this happens at 8 KiB on real data | C4, Decision 1. T9 |
| S6 | **Disk full or the folder is not writable.** | Committed parts. The failed write leaves at most a `.tmp` file | The run stops with the operating system's write error, logged with the setting key | Free space and rerun. Recovery is the same as S3 | C5 |

### 8.2 Misuse cases

| # | Misuse | Response in the design | What it cannot stop |
|---|---|---|---|
| M1 | **A host report that lies about its traffic.** A buggy or dishonest host builder claims 10,000 requests for Host B's 1,000 request sketch, which would make its slow requests weigh ten times more | If only the count is changed, the recomputed digest differs: `DIGEST_MISMATCH`. If the digest is also recomputed, the count no longer matches the sketch: `COUNT_MISMATCH`. Both were measured in the desk check, and both leave the answer unchanged | A host that builds a whole sketch from invented latencies passes every check, because the coordinator never sees raw data. In a real system that needs authenticated hosts and a comparison with independent request counts. Here, T2 and a code review check that each builder reads only its own partition |
| M2 | **Mixing or editing results.** Resuming a grid after changing a setting or the code, hand editing results.csv, or rerunning until a favourable seed appears | grid.lock refuses to resume with a different grid hash or code version (`VERSION_CHANGED`), so a new folder is needed. Every row carries `grid_hash` and `code_version`. results.csv is rebuilt from the part files, so an edit is undone on the next finish and shows up in `git diff`. A part file edited so that its rows no longer match its key fails the resume check and is recomputed. The seeds are fixed in grid.json, and Q1 and Q5 are judged on all 5 seeds | Someone editing both part files and results.csv by hand. The defense there is the public repository: anyone can rerun the grid and compare |
| M3 | **Committing the raw trace.** The Alibaba repository has no license file | `data/` is listed in `.gitignore`, and only filtered results and the download steps are committed (Section 2 constraints). Assignment 5 found the repository had no `.gitignore` at all and added one, which also keeps `out/` and Python caches out of Git | Copying the file elsewhere on purpose |

### 8.3 Scenario selected for demonstration: S3, killed while saving

**Why this one.** S3 is the only scenario where the process itself dies, so it tests saved state rather than in memory logic, and a mistake there would corrupt every result after it. S1, S2 and S4 are covered by tests T7 and T8.

**How it was demonstrated in Assignments 5 and 6.**

1. Run the 25 setting threshold grid once, uninterrupted, into folder A.
2. Run it into folder B with `--fault kill_before_commit=12`, which ends the process right after setting 12's temporary file is synced. Show the folder: 12 part files, one `.tmp`, no results.csv, and a run log without FINISHED.
3. Run it into folder C and send a real `kill -9` by hand while the grid runs, to show the behavior does not depend on my own fault hook.
4. Rerun the same command on folders B and C. Show the "discarded" and "skipped" log lines.
5. Compare: `cmp` reports no difference between A, B and C, each has 300 data rows, and no (`setting_key`, `method`, `q`) repeats.

The folder listings, run log counts and comparison output are in [evidence/a5_crash_resume.txt](evidence/a5_crash_resume.txt) and, rerun with the Assignment 6 code, [evidence/a6_crash_resume.txt](evidence/a6_crash_resume.txt), produced by [experiments/demo_t15.py](experiments/demo_t15.py). Section 10.8 reports the result.

## 9 Implementation and feasibility

### 9.1 Smallest implementation path

The first goal is still a walking skeleton: the ordinary example passing end to end through every part in Figure 4, with one method and two hosts, before anything is scaled up. Assignment 4 adds the dependencies between steps and two new steps, the retry rule and the protected save, which come from Sections 6 and 7. Each step ends with a check that must pass before the next starts.

| Step | Build | Depends on | Done when | Tests | Status after Assignment 6 |
|---|---|---|---|---|---|
| 1 | Synthetic data source, partitioner with host ledger, exact reference with both rank conventions | numpy | 1,000,000 latencies over 16 hosts sum correctly and the ordinary example's exact p99 is 50 ms | T1 | Built. T1 passes |
| 2 | Host builder for DDSketch with the Decision 1 settings, the envelope and its digest | Step 1, ddsketch 3.0.1 | Every sketch stays within its bin cap at all four budgets, and the ordinary example digests are `312c07e9e5c0` and `c7b6023ff119` | T2 | Built. T2 passes and both digests match the desk check |
| 3 | Coordinator: the checks in Section 5.2, `submit`, `close`, `answer` as in Section 7.1 | Step 2 | Contract examples 1 to 9 give the stated results | T3, T6, T7, T8, T9 | Built. All pass |
| 4 | Scorer and the ResultRow of Section 6.1 | Steps 1 and 3 | The ordinary example writes 12 rows, including 49.90 ms, 0.19 percent, no page | T3, T4 | Built. T3 and T4 pass |
| 5 | Protected save, resume, grid.lock and runner.pid (Section 7.3), and the fault plan hooks | Step 4 | T15 passes on the threshold grid | T15 | Built. T15 passes on the threshold grid and in CI on a small grid |
| 6 | Averaging and uniform sample baselines | Steps 1 and 4 | The ordinary example gives 475 ms for averaging, with `c2_capable` false | T3 | Built |
| 7 | Run controller over the full grid, with timing | Steps 5 and 6 | Grid finishes, or Q3 is reported as missed with the measured time | T12 | Implemented and observed: the slow small host case, the faster builder and the 640 setting grid file ([config/full_grid.json](config/full_grid.json)), run and timed in Section 10.14 |
| 8 | Alibaba loader and HostMap, after the A2 count check | Step 1, the downloaded file | Kept plus dropped rows equal rows read | T5 | Blocked on the download. Deferred to Semester II milestone M1 |

Steps 1 to 5 are the skeleton, and step 5 moved ahead of the baselines because the Assignment 5 demonstration (Section 8.3) needs it. The Alibaba loader stays last because it depends on a download and on A2, and nothing before it needs real data. Assignment 5 completed steps 1 to 6, so the walking skeleton runs end to end (Section 9.6). Assignment 6 completed step 7. Step 8 is the only one left, and it is the first Semester II milestone.

### 9.2 Feasibility experiment F1: DDSketch at the two smallest budgets

**Question.** At 512 bytes (32 bins) and 2 KiB (128 bins) per host, which way of fitting DDSketch keeps the merged fleet p99 closer to the exact value: keeping α = 0.01 and collapsing the lowest bins (option A), or using a coarser α sized to the budget (option B)? Does merging stay independent of order when bins are collapsed?

**Why this uncertainty.** It was the open question from Assignment 2 and it decides the setting used in half of the memory grid. If neither option worked, the grid, Q2 and the Section 3 choice would all have to change. It was also the cheapest way to test assumption A4, that the package's bin cap and merge behave as described.

**Procedure.** Script [experiments/feasibility_budget.py](experiments/feasibility_budget.py), run on my MacBook Air (Apple silicon) with Python 3.12.1, numpy 2.5.5 and ddsketch 3.0.1. The whole experiment took 25 seconds, and its console output is in [evidence/feasibility_run_macbook.txt](evidence/feasibility_run_macbook.txt). An earlier run on a Linux machine with Python 3.13 and numpy 2.5.3 gave identical values in all 70 rows, as expected from the fixed seeds.

1. Generate 1,000,000 synthetic latencies, lognormal (median 20 ms, σ = 1) and Pareto (shape 2.5, minimum 5 ms), seeds 1 to 5.
2. Split them over 64 hosts with skew 1. In seed 1 the busiest host has 21.2 percent of requests and the quietest has 3,276.
3. For each budget, build one sketch per host with option A, and with option B where it differs (α = 0.143 at 32 bins, α = 0.036 at 128 bins). As a reference, also build an uncapped sketch with α = 0.01.
4. Merge the 64 sketches in host order, take p99, and compare with the exact nearest rank p99.
5. For option A and seed 1, merge the same sketches in three shuffled orders and as a pairwise tree, and compare the bins exactly.

**Evidence.** Full rows are in [evidence/feasibility_budget.csv](evidence/feasibility_budget.csv) and [evidence/feasibility_merge_order.csv](evidence/feasibility_merge_order.csv). The exact p99 was 204.1 to 205.3 ms for lognormal and 31.3 to 31.6 ms for Pareto. The table gives the smallest and largest p99 relative error over the 5 seeds.

| Budget per host | Option | α | Lognormal error | Pareto error |
|---|---|---|---|---|
| 512 bytes, 32 bins | A, collapse lowest | 0.01 | 432 to 1,316 % | 2,248 to 15,155 % |
| 512 bytes, 32 bins | B, coarser α | 0.143 | 0.42 to 1.01 % | 13.3 to 14.3 % |
| 2 KiB, 128 bins | A, collapse lowest | 0.01 | 0.56 to 107.5 % | 244 to 2,136 % |
| 2 KiB, 128 bins | B, coarser α | 0.036 | 3.00 to 3.58 % | 2.52 to 3.59 % |
| 8 KiB, 512 bins | A = B | 0.01 | 0.56 to 0.99 % | 0.01 to 0.74 % |
| 32 KiB, 2,048 bins | A = B | 0.01 | 0.56 to 0.99 % | 0.01 to 0.74 % |
| No cap (reference) | Uncapped | 0.01 | 0.56 to 0.99 % | 0.01 to 0.74 % |

![Two bar charts on a log scale, one for lognormal and one for Pareto latencies, showing the worst merged p99 error over 5 seeds at 512 bytes, 2 KiB, 8 KiB and 32 KiB per host. Option A, keeping alpha 0.01 and collapsing the lowest bins, reaches 1,316 percent (lognormal) and 15,155 percent (Pareto) at 512 bytes and 108 and 2,136 percent at 2 KiB. Option B, the chosen coarser alpha, reaches 1.01 and 14.3 percent at 512 bytes and 3.58 and 3.59 percent at 2 KiB. At 8 KiB and 32 KiB both options are the same setting, with 0.99 percent (lognormal) and 0.74 percent (Pareto). A dashed line marks the 1 percent Q1 target.](assets/feasibility_f1.png)

**Figure 5.** Worst p99 error per budget from F1, drawn by [experiments/plot_feasibility.py](experiments/plot_feasibility.py) from the CSV. Option B stays within its own bound everywhere, and only 8 KiB and above meet the 1 percent target.

Merge order: all five orders gave identical bins at every budget for both distributions.

**Represented range and bin use.** At 8 KiB (512 bins, α = 0.01), lognormal values went down to about 0.07 ms, beyond the 1 ms to 10 s range the 461 bin estimate assumes. The cap held at 512 bins, and in some seeds the lowest values collapsed. The lowest uncollapsed bin was 0.10 to 0.21 ms, far below the 204 ms p99, so the bound stayed in force at p99. Pareto values start at 5 ms, used at most 384 bins and never collapsed. At 512 bytes, option A's lowest uncollapsed bin was 743 to 4,771 ms, above every exact p99, which is exactly why its p99 broke the bound. These columns are `merged_bins`, `collapsed` and `lowest_uncollapsed_ms` in the CSV. Bin cap: no capped sketch, on a host or merged, held more bins than its cap. The uncapped reference allocated up to 640 bins on merge, more than the 8 KiB budget, even though far fewer were occupied.

**Finding.** Option A fails at small budgets. With only 32 or 128 bins at α = 0.01, the kept bins cover a narrow band just below the largest latency, so p99 lands in the collapsed lowest bin and the answer tracks the maximum, not the 99th percentile. Option B stays inside its own bound in every run. Its Pareto error sits near 14 percent because that bound is loose, and the lognormal error at 512 bytes is small probably because the exact p99 happened to fall near a bin center (203.2 ms), not because the bound is tighter there. Merging with the cap stayed independent of order, which supports C1 and A4. The allocation result means bytes must be counted over occupied bins, not allocated ones.

**Resulting decisions.** Decision 1 chooses option B. Section 2 now counts DDSketch bytes over the occupied bin range. At 8 KiB and above nothing changes, so Q1 stays as written.

**Limits.** Synthetic data only, 1,000,000 latencies rather than the grid's 10,000,000, one host count and skew, p99 only, and merge order checked for option A only. The 25 second run time covers 1,000,000 latencies per run, so it only projects Q3 (Section 9.4) and does not measure it.

### 9.3 Side check S1: serialized sketches

Script [experiments/serialization_check.py](experiments/serialization_check.py) asked whether a host could send its sketch as bytes in the package's own protobuf format. Output is in [evidence/serialization_check.txt](evidence/serialization_check.txt), and my MacBook run gave the same four lines. Serialized sizes were 277 to 4,118 bytes, about 10 to 13 bytes per occupied bin, and quantiles survived the round trip to within 3 × 10⁻¹⁴. But the decoded sketch has no bin cap, and merging it into a capped sketch failed with an error at all four budgets. This is one of the reasons for Decision 2.

### 9.4 Run time observed so far

On my MacBook Air, F1 built and merged 70 sets of 64 host sketches from 1,000,000 latencies each in 25 seconds, about 0.36 seconds per million latencies including data generation. At that rate the full grid of 640 runs at 10,000,000 latencies would take about 640 × 3.6 ≈ 2,300 seconds, or 38 minutes, for DDSketch alone, against the 30 minute target in Q3. This was a projection, not a measurement of the grid. Step 7 measured it in Assignment 6: with the faster builder the grid took 13.8 minutes in the sandbox (Sections 9.4 and 10.14).

**Observed in Assignment 5.** The 25 setting threshold grid, 10,000,000 latencies and all three methods per setting, ran in 153 seconds in run A of the T15 demonstration ([timing.csv](evidence/a5_threshold_grid/timing.csv)), about 6.1 seconds per setting, in a Linux sandbox with 2 virtual CPUs (Intel Xeon at 2.1 GHz), Python 3.13.18 and numpy 2.5.5. Building the 64 DDSketches one value at a time is most of that time. At the same rate the 640 setting grid would take about 640 × 6.1 ≈ 3,900 seconds, or 65 minutes, against the 30 minute target, worse than the earlier 38 minute projection because it now counts the sample, the sort and the averaging baseline too. This is still a projection, on a different machine from my laptop. Section 10.12 lists the response.

**Observed in Assignment 6.** The numpy builder (Section 7.2) brought the same threshold grid down to 32 seconds, 1.28 seconds per setting, with identical rows (Section 10.13). The full 640 setting grid then ran in 826 seconds, 13.8 minutes, in one process in the same kind of sandbox, against the 30 minute Q3 target (Section 10.14). The laptop timing is still to be done.

### 9.5 Desk check of the Section 7 algorithms

Script [experiments/desk_check_a4.py](experiments/desk_check_a4.py) is a short, throwaway prototype of the coordinator and the protected save, written only to check that the pseudocode in Section 7 is implementable and that its examples are right. Output is in [evidence/desk_check_a4.txt](evidence/desk_check_a4.txt), run in a Linux sandbox with Python 3.13, numpy 2.5.5 and ddsketch 3.0.1, in a few seconds.

| Check | Observed in the prototype |
|---|---|
| Ordinary example, then an identical resend of Host B, then a resend with different content | `ACCEPTED`, `ACCEPTED`, `ALREADY_ACCEPTED`, `DUPLICATE_HOST`. Answer 49.90 ms, 2 of 2 hosts, 1,001,000 requests |
| Host B delivered after `close()` | `LATE_AFTER_CLOSE`. Answer stays 1 of 2 hosts, 1,000,000 requests, `complete` false |
| Section 2 C2 example with a resend of Host B | p99 10.07 ms, count 1,000. Without the check: 198.37 ms, count 1,100 |
| Host B's count changed to 10,000 | `DIGEST_MISMATCH`, and `COUNT_MISMATCH` when the digest is recomputed too |
| Toy grid of 8 settings killed after writing setting 5 and before committing it, then resumed | One `.tmp` file left and discarded, 5 settings skipped, 3 committed. 16 rows, no repeated keys, byte identical to an uninterrupted run |
| One committed part damaged by deleting its last row, then rerun | Part set aside as invalid and recomputed, the other 7 skipped, results byte identical again |

**Limits.** This is not the simulator and not tests T7 or T15: the grid is a toy with 100,000 latencies per setting and 2 rows per setting instead of 12, only the DDSketch method exists, the runner.pid and grid.lock checks are not in it, and the kill comes from my own hook rather than a real `kill -9`. It shows the design works as written, not that the real code will.

### 9.6 Working end to end path

**Requirement it supports.** F3 with C2 and C3: the on call engineer's fleet p99, built from host summaries, says how much of the fleet it covers and never counts a host twice. The path is the ordinary example traced in Section 4.4, now run by code.

**Command.** `python3 run_grid.py config/ordinary_example.json`. Setup and run instructions are in [README.md](README.md#running-the-simulator).

| Step | Component and file | What happens | Saved state after |
|---|---|---|---|
| 1 | Run controller, [fleetsim/runner.py](fleetsim/runner.py) | Reads the grid, derives setting `d7bf81687f` (α 0.01, cap 512), checks runner.pid and grid.lock | grid.lock and runner.pid in `out/093d77d94f/`. STARTED in run_log.txt |
| 2 | Data source, [fleetsim/data.py](fleetsim/data.py) | Returns Host A's 1,000,000 and Host B's 1,000 latencies | None |
| 3 | Exact reference, [fleetsim/exact.py](fleetsim/exact.py) | Sorts all 1,001,000 values: nearest rank p99 50 ms | None |
| 4 | Host builders, [fleetsim/hosts.py](fleetsim/hosts.py) | One DDSketch and one sample per host, each wrapped in an envelope with its digest | None |
| 5 | Coordinator, [fleetsim/coordinator.py](fleetsim/coordinator.py) | Runs the ten checks of Section 5.2 on each envelope, accepts both, closes, answers each quantile | In memory: accepted {0, 1}, count 1,001,000 |
| 6 | Scorer, [fleetsim/scorer.py](fleetsim/scorer.py) | 12 rows: error, bound check, page decision, bytes, provenance | None |
| 7 | Run controller | Writes `parts/d7bf81687f.csv.tmp`, syncs it, renames it, rebuilds results.csv by rename, logs FINISHED, removes runner.pid | One part file, results.csv, run_log.txt, timing.csv |

**Output the caller sees.** The DDSketch row for q = 0.99 reads 49.902961 ms against an exact 50 ms, 2 of 2 hosts, 1,001,000 requests, complete, inside the α bound and no page. The averaging row reads 475 ms and pages, a flip. The saved runs are in [evidence/a5_ordinary_example/](evidence/a5_ordinary_example/) and [evidence/a6_ordinary_example/](evidence/a6_ordinary_example/).

**What is built, reused, simulated, incomplete and blocked.**

| Status | Parts |
|---|---|
| Built | All seven parts of Figure 4 for synthetic data and the two fixtures, as the `fleetsim` package (about 950 lines), the command line entry point `run_grid.py`, 39 tests, the Q4 benchmark, the T15 demonstration script and the CI workflow. Assignment 6 added the slow small host case, the numpy host builder and the full grid file |
| Reused | `ddsketch` 3.0.1 for the sketch and merge, `numpy` for data, sorting and the sample, `pytest` for tests, GitHub Actions for CI |
| Simulated | Hosts are objects in one process and delivery is a function call. Lost replies, resends, conflicting reports, dropped and late hosts come from the fault plan in the grid file. A crash comes from `--fault kill_before_commit=k` or a real `kill -9` |
| Completed in Assignment 6 | The slow small host case, the 640 setting grid and its timing (Q3), and the Q1, Q2 and Q5 judgments (Sections 10.11 and 10.14) |
| Deferred to Semester II | KLL, t digest, my own sketch, the query layer, bursty traffic and hosts as processes (Section 11.9) |
| Blocked | The Alibaba loader, HostMap and T5, because the trace is not downloaded (A2). Milestone M1 |

**Reconciled with Sections 4 to 8 in Assignment 6.** Two code changes, each marked in its section: the slow small host in the partitioner and the setting loader (Sections 2, 6.1 and 7.2) and the numpy host builder (Section 7.2). Neither changed a record, interface or error code. Sections 4.3, 5.2 and 9.1 carry the new statuses.

**Reconciled with Sections 4 to 8 in Assignment 5.** Writing the code changed six things in the design, each marked in its section: the sample quantile read and the bound rule for partial answers (5.2), `merge_seconds` moving to timing.csv (6.1, 6.3), the explicit delivery loop (7.2), the dirty hash and the renamed results.csv (7.3), and the missing `.gitignore` (8.2). No component, record or error code exists in the code without a matching entry in Sections 5 to 8.

### 9.7 Recorded CI check

GitHub Actions runs [.github/workflows/ci-zihad.yml](.github/workflows/ci-zihad.yml) on every push to `zihad-patwary`: it installs [requirements.txt](requirements.txt), runs all tests, runs the ordinary example through the command line, and runs the Q4 benchmark on a small workload.

| Field | Assignment 6 record | Assignment 5 record |
|---|---|---|
| Run | [49221031015](https://github.com/tanviriss/csc59866-fall2026-senior-project-group/actions/runs/49221031015), attempt 1, triggered by the push | [47733916842](https://github.com/tanviriss/csc59866-fall2026-senior-project-group/actions/runs/47733916842) |
| Revision | `a69e7d1b724d`. Its simulator code is identical to `aa7512697d7c`, which produced the Assignment 6 evidence in Section 10: the later commits changed only documents, evidence and scripts outside `fleetsim/` | `733fc81c6ee3`, code identical to `303fe4ec6548` |
| Environment | GitHub hosted `ubuntu-latest` (image ubuntu-26.04), Python 3.12.16, ddsketch 3.0.1, numpy 2.5.5, pytest 9.2.0 | The same image and versions |
| Time | December 14, 2026, 12:39 a.m. New York time, 27 seconds | December 6, 2026, 9:11 p.m., 31 seconds |
| Result | **Success.** Every step passed | **Success** |
| Output | 39 passed in 11.04 s. The ordinary example logged `FINISHED 12 rows from 1 parts`. The benchmark ran 6 of 6 runs under 1 second. At these small sizes (1 and 2 million latencies) the exact sort, at 0.013 and 0.025 s, was faster than the coordinator, at 0.112 and 0.120 s; Section 10.10 shows the coordinator ahead from 10 million latencies | 27 passed in 11.41 s, with the same benchmark pattern |
| Raw evidence | [evidence/a6_ci_run.txt](evidence/a6_ci_run.txt): metadata and the full log from `gh run view --log` | [evidence/a5_ci_run.txt](evidence/a5_ci_run.txt) |

Every push runs the same workflow, including the commit that adds this record. A commit whose run fails is not used for results (Section 11.3).

## 10 Testing and verification

Expected results were fixed in Assignment 4, before any simulator code existed. Assignment 5 ran the tests against the simulator, and Assignment 6 reran all of them at revision `aa7512697d7c`, added T16 and T17, and judged the quality targets. The Status column says what happened. Sections 10.7 to 10.15 report the evidence, and Section 10.16 traces every requirement to it. The desk check in Section 9.5 was a throwaway prototype and is not counted as a test result.

### 10.1 Test list and links to requirements

| Test | Requirement | Kind | Input in short | Expected result | Status after Assignment 6 |
|---|---|---|---|---|---|
| T1 | F1 | Normal | 1,000,000 latencies, 16 hosts, skew 1 | Counts sum to 1,000,000, each share within 0.1 points of target | Passed |
| T2 | F2, M1 | Normal | Each method at all four budgets | No summary over budget. Each builder receives only its own partition | Passed, with the desk check digests reproduced |
| T3 | F3, Q5 | **Normal, specified in 10.2** | Ordinary example end to end | 49.5 to 50.5 ms, 2 of 2 hosts, 1,001,000 requests, 12 rows | Passed (10.7) |
| T4 | F4 | Normal | 8 setting grid (2 host counts × 2 budgets × 2 seeds), run twice | 24 rows for each quantile, 96 in all, identical on rerun | Passed |
| T5 | F5, U9 | Normal | One Alibaba file | Kept plus dropped equals rows read | Blocked: no trace file |
| T6 | C1 | Correctness | 16 sketches, three shuffled orders and a tree | Identical bins | Passed at 2 KiB, 8 KiB and with no cap |
| T7 | C2, U2 to U4 | **Correctness rule, specified in 10.3** | Resend and conflicting report | Resend acknowledged without change, conflict rejected, counts unchanged | Passed, and the sensitivity run fails as it should (10.9) |
| T8 | C3, U6, S1, S4 | Adverse | Drop host 3 of 16. Deliver host 1 late | 15 of 16 hosts, `complete` false. Late host listed and not merged | Passed |
| T9 | C4, S5 | Correctness | DDSketch α 0.01 on 100 random streams | Within 1 percent of the bound check reference whenever `bound_applies` | Passed: 400 answers, all within 1 percent |
| T10 to T12 | Q1 to Q3 | Quality | The full 640 setting grid | As in Section 2, measured as in 10.5 | Measured in the sandbox, 10.14 |
| T13 | Q4 | Quality | 256 hosts at 32 KiB | Every run under 1 second | Met in the sandbox, 10.10 |
| T14 | Q5 | Quality | Threshold cases, two traffic shapes | No flip outside 297 to 303 ms | Judged, 10.11: met by DDSketch only on both shapes |
| T15 | C5, U7, U8, S3 | **Adverse, specified in 10.4** | Threshold grid killed during a save, then resumed | 300 rows, no repeats, identical to an uninterrupted run | Passed and demonstrated again with the Assignment 6 code (10.8) |
| T16 | F2, C1 | Correctness, new in Assignment 6 | The numpy builder against the one at a time builder | Identical bins, digests and quantiles at every budget | Passed (10.9, 10.13) |
| T18 | C3, Section 5.2 | Correctness, added December 14 after the Assignment 3 feedback | Every submit outcome, a partial answer and answers either side of a 50 ms threshold | Each outcome has one caller action; a partial answer gives `INSUFFICIENT_COVERAGE`; decisions as in the Section 5.2 table | Passed (10.9) |
| T17 | F1, Section 1 | Normal, new in Assignment 6 | Slow small host split, and its averaging error | 0.1 percent on the last host at 10 times the latency; averaging more than 100 percent off at 4 hosts | Passed (10.9) |

### 10.2 T3, normal operation: the ordinary example end to end

| Part | Specification |
|---|---|
| Requirement | F3 (one answer with coverage), Q5 (page decision), and the whole Section 7.4 sequence |
| Setup | Fixture setting `d7bf81687f`: Host A 985,000 × 20 ms and 15,000 × 50 ms, Host B 980 × 100 ms and 20 × 900 ms. Budget 8 KiB, α 0.01, cap 512, empty fault plan, fresh output folder |
| Input | `run_grid(config/ordinary_example.json)` with this one setting |
| Expected result | DDSketch: both envelopes `ACCEPTED`. q = 0.99 estimate between 49.5 and 50.5 ms, `hosts_covered` 2 of 2, `requests_covered` 1,001,000, `complete` true, `within_bound` true, `page_estimate` false, matching `page_exact` false. Averaging row: 475 ms, `page_estimate` true, `flip` true, `c2_capable` false. One committed part file with 12 rows and no `.tmp` file. Run log ends with FINISHED |
| Pass if | Every expected value above holds. Any missing row, any extra row or any wrong coverage fails |
| Why it matters | It is the scenario from Section 1 and the request trace in Section 4.4, so it ties the problem to the code |

### 10.3 T7, the correctness rule: no request lost or counted twice

| Part | Specification |
|---|---|
| Requirement | C2, with rules U2, U3 and U4 |
| Setup | Case 1: the ordinary example. Case 2: the Section 2 C2 example, Host A 900 × 10 ms and Host B 90 × 10 ms and 10 × 200 ms. Budget 8 KiB, α 0.01 |
| Input | Case 1 fault plan: `lose_reply(1)` then `alter(1, requests, 2000)`, so Host B sends attempt 1, the identical attempt 2, and attempt 3 built from 1,960 × 100 ms and 40 × 900 ms. Case 2 fault plan: `lose_reply(1)` |
| Expected result | Case 1 outcomes in order: `ACCEPTED`, `ACCEPTED`, `ALREADY_ACCEPTED`, `DUPLICATE_HOST`. `merged_count` 1,001,000, equal to the ledger sum. Merged bins identical to T3's, so the estimate is exactly T3's. `rejected` is [(1, DUPLICATE_HOST)]. Case 2: count 1,000 and p99 within 1 percent of 10 ms |
| Sensitivity check | Rerun case 2 with the retry check switched off by a test only flag. Expected: count 1,100 and p99 near 200 ms. If this run also passes, the test cannot detect the defect it is meant to catch, and the test itself is wrong |
| Pass if | All outcomes, counts and bins match, and the sensitivity run fails as expected |

### 10.4 T15, adverse scenario: killed while saving, then resumed

| Part | Specification |
|---|---|
| Requirement | C5, with rules U7 and U8, and adverse scenario S3 |
| Setup | The 25 setting threshold grid (Section 2), 10,000,000 lognormal latencies per setting, 64 hosts, skew 1, 8 KiB. Three fresh folders A, B and C |
| Input | A: run uninterrupted. B: run with `kill_before_commit=12`, then rerun. C: run and send `kill -9` by hand after about half the settings, then rerun |
| Expected after the kill | B holds exactly 12 part files and `12.csv.tmp`, no results.csv, and a run log without FINISHED. C holds some number k of part files, at most one `.tmp` file, and no half written `.csv` |
| Expected after the rerun | The log shows "discarded" for each `.tmp` file and "skipped" for each committed part. A, B and C each hold 25 part files and a results.csv with 300 data rows. No (`setting_key`, `method`, `q`) appears twice. `cmp` finds A, B and C identical. Rerunning a finished folder skips all 25 settings and leaves results.csv unchanged |
| Negative cases | (1) Add one comment line to the code without committing it, then rerun on B. Expected: stops with `VERSION_CHANGED`, because the code version now ends in a different dirty hash, and writes nothing. A changed grid.json needs no test, because it hashes to a new folder. (2) Delete the last row of one committed part in B and rerun. Expected: log line "invalid part, recomputed", the part is rebuilt, and B still matches A |
| Pass if | Every expected state above holds |

### 10.5 Baseline and measurement method

**Baselines.** For accuracy and decisions, the baseline is today's cheap practice, averaging local p99 values, plus a uniform sample at the same byte budget. Exact pooling is not a competitor but the reference every number is scored against. For answer speed (Q4), the baseline is exact pooling's own cost: sorting every latency and taking the nearest rank value, because that is what a summary has to beat.

| Measure | Workload | Unit and how it is computed | Procedure | Reported as |
|---|---|---|---|---|
| Accuracy (Q1) | 64 hosts, skew 1, 8 KiB, 10,000,000 lognormal and Pareto latencies, seeds 1 to 5 | Relative error in percent against the nearest rank exact value | One run per seed and method | Largest error over the 5 seeds, with the median beside it. Errors are never averaged across settings |
| Memory (Q2) | Same | Bytes: occupied bins × 16 for DDSketch, stored values × 8 for the sample, summed over hosts, then divided by 8 × N | Counted by the coordinator, not taken from the host's claim | Percent of exact storage |
| Page decision (Q5) | Threshold cases 240, 295, 300, 305, 360 ms, seeds 1 to 5 | Count of flips outside 297 to 303 ms | One run per case, seed and method | Flips per method, with estimate and bytes beside each |
| Answer speed (Q4) | 256 hosts at 32 KiB, with 10,000,000 and then 20,000,000 latencies | Seconds, measured with `time.perf_counter`, from the first `submit` to the returned answer, so every merge is included. Exact baseline: from the start of the sort to the returned value | 1 warm up run discarded, then 10 timed runs. Laptop on power, other programs closed, machine and versions written to the run log | Median and largest of the 10 runs, for both latency counts. The summary time should stay flat while the exact time roughly doubles |
| Grid time (Q3) | All 640 settings | Seconds of computation: the sum of STARTED to FINISHED or kill over every process that worked on the folder | One full run | Total minutes against 30, with the number of restarts |

**What would change the design.** A DDSketch error above 1 percent at 8 KiB is first treated as a possible bug, through C4 and T9, before it is reported as a finding. Q3 was at risk after Assignment 5; Sections 10.12 and 10.13 record how the faster builder resolved it.

### 10.6 Traceability from requirements to tests

Each row follows one requirement through the records that hold it, the algorithm step that enforces it, the failure it must survive and the test that checks it. Links go to the sections.

| Requirement | Records and data rules ([6](#6-data-structure-design)) | Algorithm step ([7](#7-algorithm-design-and-execution)) | Failure or misuse ([8](#8-failures-and-security)) | Test |
|---|---|---|---|---|
| F1 split the requests | Partition, HostLedger, HostMap | `partitioner.split` in [7.2](#72-one-setting) | None | T1 |
| F2 own data, within budget | SummaryEnvelope, U5 | `submit` checks 7 to 9 in [7.1](#71-coordinator-submit-close-answer) | M1 | T2 |
| F3 answer with coverage | FleetAnswer, U6 | `answer` in [7.1](#71-coordinator-submit-close-answer), traced in [7.4](#74-normal-sequence-the-ordinary-example) | S1 | [T3](#102-t3-normal-operation-the-ordinary-example-end-to-end) |
| F4 score every run | ResultRow, U7 | scorer rows in [7.2](#72-one-setting) | None | T3, T4 |
| F5 load real data | DropCounts, U9 | `data_source.load` in [7.2](#72-one-setting) | None | T5 |
| C1 order free merge | CoordinatorState `merged` | accept step in [7.1](#71-coordinator-submit-close-answer), first row of [7.7](#77-why-the-correctness-rule-holds-when-activities-overlap) | None | T6 |
| C2 no request lost or counted twice | `accepted` map with digests, U2 to U4 | `submit` checks 4 to 6 and the accept step in [7.1](#71-coordinator-submit-close-answer), Figure 7 in [7.5](#75-interrupted-sequence-1-the-reply-is-lost-and-the-host-resends) | S2, M1 | [T7](#103-t7-the-correctness-rule-no-request-lost-or-counted-twice) |
| C3 partial answers labeled | `missing_hosts`, `late`, U6 | `close` and `answer` in [7.1](#71-coordinator-submit-close-answer) | S1, S4 | T8 |
| C4 promised bound holds | ResultRow `bound_applies`, `within_bound`, `lowest_uncollapsed_ms` | scorer with both references in [7.2](#72-one-setting) | S5 | T9 |
| C5 results survive interruption | Part files, grid.lock, runner.pid, U7, U8 | `run_grid` and `save_part` in [7.3](#73-protected-save-and-resume), Figure 8 in [7.6](#76-interrupted-sequence-2-killed-while-saving) | S3, S6, M2 | [T15](#104-t15-adverse-scenario-killed-while-saving-then-resumed) |
| Q1 to Q5 targets | ResultRow error, bytes, page and time fields | `run_grid` over the full grid and threshold cases | S5 at small budgets | T10 to T14, measured as in [10.5](#105-baseline-and-measurement-method) |

### 10.7 Normal test evidence: T3, the ordinary example

| Part | Record |
|---|---|
| Setup | Fixture setting `d7bf81687f` from [config/ordinary_example.json](config/ordinary_example.json): Host A 985,000 × 20 ms and 15,000 × 50 ms, Host B 980 × 100 ms and 20 × 900 ms, 8 KiB, α 0.01, cap 512, empty fault plan, fresh output folder. Linux sandbox with 2 virtual CPUs (Intel Xeon), Python 3.13.18, numpy 2.5.5, ddsketch 3.0.1 |
| Command | `python3 run_grid.py config/ordinary_example.json`, and the test `test_T3_ordinary_example_end_to_end` |
| Expected (10.2) | Both envelopes `ACCEPTED`. q = 0.99 between 49.5 and 50.5 ms, 2 of 2 hosts, 1,001,000 requests, complete, within bound, no page like the exact value. Averaging 475 ms, pages, flip, `c2_capable` false. One part file of 12 rows, no `.tmp`, log ends with FINISHED |
| Observed, Assignment 6 | Log: `ddsketch: ACCEPTED 2` and `sample: ACCEPTED 2`. DDSketch q = 0.99: 49.902961 ms, exact 50.0, error 0.194078 percent, 2 of 2 hosts, 1,001,000 requests, complete true, `bound_applies` and `within_bound` true, `page_estimate` false and `page_exact` false. Averaging: 475.0 ms, 850 percent, `page_estimate` true, `flip` true, `c2_capable` false. Sample: 50.0 ms. One part file, no `.tmp`, no runner.pid, last log line `FINISHED 12 rows from 1 parts` |
| Code revision | `aa7512697d7c`, recorded in the `code_version` column of every row and in the run log. Assignment 5's run at `303fe4ec6548` gave the same values, so the new host builder did not change this answer |
| Raw evidence | [evidence/a6_ordinary_example/results.csv](evidence/a6_ordinary_example/results.csv), [evidence/a6_ordinary_example/run_log.txt](evidence/a6_ordinary_example/run_log.txt), the passing test in [evidence/a6_tests.txt](evidence/a6_tests.txt), and the Assignment 5 copies in [evidence/a5_ordinary_example/](evidence/a5_ordinary_example/) |
| Result | **Pass.** Every expected value holds, in Assignment 5, in Assignment 6, in CI (Section 9.7) and on my laptop at the Assignment 5 revision (Section 10.15) |

### 10.8 Adverse test evidence: T15, killed while saving, then resumed

Assignment 5 ran this demonstration at revision `303fe4ec6548` ([evidence/a5_crash_resume.txt](evidence/a5_crash_resume.txt)), and every expected state held. Assignment 6 reran it at `aa7512697d7c`, because the host builder changed and the protected save must still give byte identical results with the new code. The record below is the Assignment 6 run.

| Part | Record |
|---|---|
| Setup | The 25 setting threshold grid, [config/threshold_grid.json](config/threshold_grid.json): 10,000,000 lognormal latencies per setting, 64 hosts, skew 1, 8 KiB, seeds 1 to 5, exact p99 scaled to 240, 295, 300, 305 and 360 ms. Three fresh folders A, B and C. Same sandbox as 10.7 |
| Command | `python3 experiments/demo_t15.py /tmp/t15a6`, which runs `run_grid.py` as a separate process for every step |
| Expected (10.4) | B after the kill: 12 part files, one `.tmp`, no results.csv, log without FINISHED. C after `kill -9`: k part files, at most one `.tmp`, no half written `.csv`. After the reruns: discarded and skipped lines, 25 parts and 300 rows in each folder, no repeated key, A, B and C identical, a finished folder rerun changes nothing. A damaged part is recomputed. An uncommitted code edit stops with `VERSION_CHANGED` |
| Observed, A | Uninterrupted: exit code 0, 31 s, 25 settings committed, FINISHED |
| Observed, B (hook) | Exit code 9 after 17 s. Saved state: 12 committed part files, each with 12 rows, and `9518908f2a.csv.tmp`; no results.csv; a stale runner.pid; the last log line is setting 12's sample outcome, with no FINISHED. The caller sees a stopped process and no results file, so nothing partial can be read as the grid |
| Observed, C (real kill) | `SIGKILL` sent 1.0 s after setting 11 committed, while setting 12 was being computed. Exit status −9. Saved state: 12 committed part files of 12 rows each, no `.tmp` file, no results.csv, a stale runner.pid, and a log ending at `setting 11 66b36b9ce2 committed` |
| Observed, reruns | B: 1 discarded, 12 skipped, the other 13 computed and committed, FINISHED. C: 0 discarded, 12 skipped, 13 computed and committed, FINISHED. The script's counts of commit lines cover each folder's whole log, so they show 25: the first process's 12 plus the rerun's 13 |
| Observed, comparison | A against B and A against C: byte identical, `cmp` exit code 0. Each folder holds 25 part files and 300 data rows with 300 distinct (`setting_key`, `method`, `q`). Rerunning finished folder A: 25 skipped, 0 committed, results.csv unchanged |
| Observed, negative cases | Deleting the last row of committed part `5bf7363728.csv` in B and rerunning: log line `invalid part 5bf7363728.csv, set aside and recomputed`, and B is again byte identical to A. The `VERSION_CHANGED` case ran as test `test_T15_negative_version_changed_writes_nothing`, which passed ([evidence/a6_tests.txt](evidence/a6_tests.txt)); the Assignment 5 hand run of it is in [evidence/a5_version_changed.txt](evidence/a5_version_changed.txt) |
| Difference from Assignment 5 | Settings now take about 1.3 s instead of 6.1 s, so the demonstration's kill delay was shortened to 0.2 to 1.0 s after setting 11 commits. In Assignment 5 the 5.8 s delay landed just after setting 12 committed. This time it landed during setting 12, as the script's heading says |
| Raw evidence | [evidence/a6_crash_resume.txt](evidence/a6_crash_resume.txt), [evidence/a6_tests.txt](evidence/a6_tests.txt) for the five T15 tests on the small CI grid, and the run A files in [evidence/a6_threshold_grid/](evidence/a6_threshold_grid/) |
| Result | **Pass.** Every expected state holds with the Assignment 6 code |

### 10.9 Other test results

All 39 tests passed in 7.86 seconds at revision `aa7512697d7c` ([evidence/a6_tests.txt](evidence/a6_tests.txt)), and again in GitHub Actions (Section 9.7). After the Assignment 3 feedback arrived on December 14, T18 added 8 more cases; all 47 pass at the final revision ([evidence/a6_tests_final.txt](evidence/a6_tests_final.txt)). The caller rule is a new module that nothing else imports, so no earlier result changed. The 27 Assignment 5 tests pass unchanged. The 12 new ones are T16, run at four budgets and with no cap for both distributions, and the two T17 tests.

| Test | Observed |
|---|---|
| T1 | 1,000,000 latencies over 16 hosts: counts sum exactly, every share within 0.1 points of its target, and the pooled parts equal the input |
| T2 | No summary over budget at 512 bytes, 2 KiB, 8 KiB or 32 KiB for either method. α is 0.143, 0.036, 0.01 and 0.01 (Decision 1). Digests `312c07e9e5c0`, `c7b6023ff119` and `feac11a7cc54` and byte counts 752 and 1,776 equal the desk check |
| T4 | 96 rows, 24 per quantile, and a second run is byte identical |
| T6 | Four chain orders and a pairwise tree of 16 sketches give identical bins at 2 KiB, 8 KiB and with no cap |
| T7 | Outcomes `ACCEPTED`, `ACCEPTED`, `ALREADY_ACCEPTED`, `DUPLICATE_HOST`; count 1,001,000 and bins identical to a clean merge. Case 2: count 1,000, p99 10.07 ms. **Sensitivity run** with the retry check switched off: count 1,100 and p99 198.37 ms, so the test does catch the defect |
| T8 | Host 3 of 16 dropped: 15 of 16 hosts, 937,500 requests, `complete` false, `missing_hosts` [3], `bound_applies` false. A late host is listed and not merged. No summaries gives `NO_SUMMARIES` and no number |
| T9 | 100 random lognormal and Pareto streams over 4 hosts at 32 KiB, 4 quantiles each: all 400 answers within 1 percent of the bound check reference |
| T16 (new) | The numpy builder and the one at a time builder give the same bins, count, zero count, minimum, maximum, digest and quantiles on 11 partitions per case, including values on exact bin edges and the ordinary example's hosts, at 512 bytes, 2 KiB, 8 KiB, 32 KiB and with no cap, for lognormal and Pareto data. A wider check before the commit compared 1,080 sketches the same way and found no difference |
| T17 (new) | Slow small host split of 1,000,000 latencies over 16 hosts: host 15 gets exactly 1,000 requests, the others differ by at most one, host 15's values are its own latencies times 10 and nothing else changed. On 400,000 latencies over 4 hosts the averaged p99 is more than 100 percent off while DDSketch stays inside its bound and within 1 percent |
| T18 (new) | Every one of the 10 submit outcomes maps to one caller action, and an unknown outcome is refused. The ordinary example gives `NO_PAGE` at 50 ms with the near threshold flag, and `NO_PAGE` at 300 ms. With Host B withheld the answer is 1 of 2 hosts and the caller result is `INSUFFICIENT_COVERAGE` at 10, 50 and 300 ms. No hosts gives `NO_ANSWER`. Complete answers of 49.4, 49.90, 50.0, 50.3, 50.6 and 475 ms at 50 ms give the decisions in the Section 5.2 table |
| Contract | `WRONG_RUN`, `UNKNOWN_HOST`, `DIGEST_MISMATCH`, `COUNT_MISMATCH`, `PARAMETER_MISMATCH` and `BUDGET_EXCEEDED` each returned for its case, and none of them changed the merged bins, count or accepted map |
| Fault grid | [config/fault_cases.json](config/fault_cases.json) runs the lost reply with a conflicting report, the Section 2 C2 example, a dropped host and a late host through the command line. The log lists each outcome ([evidence/a6_fault_cases/](evidence/a6_fault_cases/)) |

### 10.10 Benchmark: answer speed (Q4) against the exact baseline

| Part | Record |
|---|---|
| Question | How long does the coordinator take to check, merge and answer 256 host summaries, compared with pooling every latency and sorting it, and does its time stay flat when traffic doubles (Q4)? |
| Workload | Lognormal latencies, seed 1, 256 hosts, skew 1, 32 KiB per host (α 0.01, cap 2,048), q = 0.99, at 10,000,000 and 20,000,000 latencies. Host sketches are built once before timing |
| Method | `time.perf_counter`. Measured: coordinator creation, all 256 `submit` calls with their digest checks and merges, `close()` and `answer(0.99)`. Baseline: `numpy` concatenation of the 256 partitions, sort, nearest rank p99. One warm up run discarded, then 10 timed runs per size. Script [bench/q4_answer_speed.py](bench/q4_answer_speed.py). Both windows are slightly wider than 10.5 planned: the coordinator time also counts creating the coordinator, and the baseline also counts concatenating the partitions, so neither side is flattered |
| Environment | Linux sandbox, 2 virtual CPUs, Intel Xeon, Python 3.13.18, numpy 2.5.5, ddsketch 3.0.1, revision `aa7512697d7c`, nothing else running |
| Unit | Seconds per complete answer |

| Run | Latencies | Coordinator median | Coordinator max | Exact sort median | Exact sort max | Merged p99 against exact |
|---|---|---|---|---|---|---|
| Assignment 6 | 10,000,000 | 0.107 s | 0.109 s | 0.158 s | 0.164 s | 206.46 ms against 204.64 ms, 0.89 percent |
| Assignment 6 | 20,000,000 | 0.110 s | 0.138 s | 0.331 s | 0.338 s | 206.46 ms against 204.51 ms, 0.96 percent |
| Assignment 5 | 10,000,000 | 0.099 s | 0.115 s | 0.150 s | 0.159 s | the same values |
| Assignment 5 | 20,000,000 | 0.117 s | 0.152 s | 0.334 s | 0.352 s | the same values |

**Observed against the target.** All 20 timed runs answered in under 1 second, so Q4 is met in this environment, in both assignments. No run failed: every run accepted 256 envelopes, returned a complete answer and matched the exact value. When traffic doubled, the coordinator's median time rose 3 percent while the exact sort's rose 2.1 times, which is the shape Q4 expects. The Assignment 6 builder does not touch the timed window, so the two runs agree within run to run noise. What it changed is outside the window: building the 256 host sketches took 0.3 and 0.5 seconds instead of 4.7 and 8.4. The small CI run is in Section 9.7.

**What it does not establish.** It is not my laptop, where Q4 is defined, so the target is met here but not confirmed there. The baseline sorts in the same process, with no cost to ship 80 or 160 MB of raw latencies, so it is the cheapest possible exact answer and the real gap would be larger. At this scale the coordinator is only 1.5 to 3 times faster than the sort, so the stronger case for summaries is memory and transfer (Q2), not computing time. The busiest host occupied 527 of its 2,048 bins, so 32 KiB is far more than this data needs. Raw timings: [evidence/a6_q4_answer_speed.csv](evidence/a6_q4_answer_speed.csv) and [evidence/a6_q4_answer_speed.txt](evidence/a6_q4_answer_speed.txt), and the Assignment 5 run in [evidence/a5_q4_answer_speed.txt](evidence/a5_q4_answer_speed.txt).

### 10.11 T14, the page decision (Q5), on two traffic shapes

T14 is judged here. Both workloads are the Section 2 threshold cases: 10,000,000 lognormal latencies, 64 hosts, 8 KiB, seeds 1 to 5, the exact p99 scaled to 240, 295, 300, 305 and 360 ms. The first workload is skew 1 with every host drawing from the same distribution, run in Assignment 5 and rerun with identical rows in Assignment 6. The second, new in Assignment 6, is the slow small host: host 63 gets 0.1 percent of the requests at 10 times the latency, and the other 63 split the rest evenly. A method meets Q5 when it makes no flip outside 297 to 303 ms in any seed.

| Method | Workload | p99 error, median and largest over 25 settings | Flips outside 297 to 303 ms | Flips inside the band | Bytes for all 64 summaries | Q5 |
|---|---|---|---|---|---|---|
| Merged DDSketch | Skew 1, hosts alike | 0.638 and 0.988 percent | 0 | 5, all at an exact 300 ms | 442,464 to 448,896 | **Met** |
| Merged DDSketch | Slow small host | 0.638 and 0.988 percent | 0 | 5, all at an exact 300 ms | 452,224 to 464,864 | **Met** |
| Merged uniform sample | Skew 1, hosts alike | 1.277 and 1.880 percent | 1: exact 295 ms, seed 4, estimate 300.54 ms | 2 | 524,288 | **Not met** |
| Merged uniform sample | Slow small host | 0.490 and 1.190 percent | 0 | 2 | 524,288 | Met on this workload |
| Average of local p99 | Skew 1, hosts alike | 0.085 and 0.141 percent | 0 | 2 | 512 | Met on this workload |
| Average of local p99 | Slow small host | 11.904 and 12.201 percent | **5: exact 295 ms, all seeds, estimates 328.24 to 330.99 ms** | 5 | 512 | **Not met** |

**What this shows.** Merged DDSketch is the only method that met Q5 on both shapes, and its estimates did not move between them, because a summary that adds bin counts does not care which host a request came from. Averaging is the most accurate method when hosts are alike and the worst when one small host is slow: at an exact 295 ms, which should never page, it reported 328 to 331 ms in every seed, so an on call engineer would have been paged five times for nothing. That is the Section 1 failure, measured at fleet scale. The sample's one flip came from its random noise, not from the traffic shape. DDSketch's byte totals stay at most 0.58 percent of the 80,000,000 bytes of raw latencies, within Q2.

**Limits.** At every seed DDSketch returned the same estimate for a case, because scaling pins the exact p99 to the target and the estimate is then that bin's value. So the threshold cases test where the bin edges fall near 300 ms, not variation between seeds. One host count, one budget, lognormal data only, a slowdown factor of 10 chosen by me, and a sandbox instead of my laptop. Section 10.14 varies the host count and budget. Summaries: [evidence/a5_threshold_grid/summary.txt](evidence/a5_threshold_grid/summary.txt) and [evidence/a6_slow_small_threshold/summary.txt](evidence/a6_slow_small_threshold/summary.txt), from [experiments/summarize_threshold.py](experiments/summarize_threshold.py), with the rows, logs and timings beside them.

### 10.12 Failures, limits and corrections

**Defects found and fixed in Assignment 5.**

| Defect | How it was found | Fix |
|---|---|---|
| `merge_seconds` in the result row would make a resumed grid differ from an uninterrupted one, contradicting C5 | Writing the scorer | Moved to timing.csv (Section 6.1) |
| The repository had no `.gitignore`, although M3 relied on one, and compiled Python caches were committed | Writing the CI setup | Added `.gitignore`, removed the cache files (Section 8.2) |
| My first T8 test compared integers with text and failed, while the coordinator was right | First test run | Test corrected. The final run is in the evidence |
| The first version of the demonstration script counted the words "already committed" in skip lines as commits, so its summary misreported a rerun | Reading the first output | Count corrected and the whole demonstration rerun. Only the rerun is saved |

**The Assignment 5 gaps, and what Assignment 6 did about them.** These were the most important issues the prototype left open.

| Gap at the end of Assignment 5 | Effect | Assignment 6 action | Status |
|---|---|---|---|
| Averaging did not fail when all hosts shared one distribution (10.11) | The central comparison had not shown the error Section 1 describes | Built the slow small host case (Sections 2, 6.1, 7.2), tested it (T17) and ran it on the threshold cases and in the full grid | **Resolved.** Averaging is 11.9 percent off and flips 5 page decisions at 64 hosts (10.11), and the error grows as hosts get fewer (10.14) |
| The grid projected to about 65 minutes against the 30 minute target (9.4) | Every rerun was slow | Built sketches from numpy bin counts, proved the bins identical (T16, 10.13), then ran the full 640 setting grid | **Resolved in the sandbox** (10.14). Not yet timed on my laptop |
| Everything ran in a Linux sandbox and in CI, not on my laptop | Q3 and Q4 are defined on my laptop | Reran the tests, the ordinary example and the crash demonstration on my MacBook Air at the Assignment 5 revision (10.15) | **Partly resolved.** The full grid and the benchmark were not run there. Next action: Semester II milestone M0 |
| Alibaba data (F5, T5, A2) | No real latency result | None possible this week: the download is a manual step on my laptop, and the trace may not be committed | **Deferred** to Semester II milestone M1, with a fallback (11.9). Every Semester I result is labeled synthetic |

No new defect was found in Assignment 6. The one surprise was outside the simulator: a KLL sketch built twice from the same data gave different results, which shapes the planned change in Section 11.5.

### 10.13 Verifying the faster host builder

The builder change (Section 7.2) touches every DDSketch in every result, so it was checked three ways before any new result was used.

| Check | Result |
|---|---|
| T16, in the test suite | Same bins, counts, digests and quantiles as the one at a time builder at all four budgets and with no cap, for both distributions, including values that sit exactly on bin edges |
| A wider check before the commit | 1,080 sketches over two distributions, three seeds, plain and threshold scaled data, five budget cases and 18 partitions each: no difference. The old builder took 7.6 s in total and the new one 0.44 s |
| The 25 setting threshold grid, end to end | All 300 rows identical to Assignment 5's apart from the `code_version` column, which names the new revision. Seconds per setting fell from 6.12 to 1.28 on average, 4.8 times faster ([evidence/a6_threshold_grid/comparison_with_a5.txt](evidence/a6_threshold_grid/comparison_with_a5.txt)) |

So every Assignment 5 result still stands, and Assignment 6 results can be compared with them directly.

### 10.14 Full synthetic grid: T10 to T12 (Q1 to Q3) and the error against memory curve

| Part | Record |
|---|---|
| Question | Does merged DDSketch meet the accuracy and memory targets (Q1, Q2), does the whole grid fit the time target (Q3), and how do all three methods behave across host counts, budgets and traffic shapes? |
| Workload | [config/full_grid.json](config/full_grid.json): 2 distributions × 4 traffic shapes (skew 0, 1, 2 and the slow small host) × 4 host counts (4, 16, 64, 256) × 4 budgets × 5 seeds = 640 settings, 10,000,000 latencies each, 12 rows per setting |
| Command | `python3 run_grid.py config/full_grid.json`, then `python3 experiments/summarize_full_grid.py out/e7b0c516f4` |
| Environment | Linux sandbox, 2 virtual CPUs, Intel Xeon, Python 3.13.18, numpy 2.5.5, ddsketch 3.0.1, revision `aa7512697d7c`, one process with no interruption. A package install and the 2 second KLL check of Section 11.5 ran briefly near its start |
| Raw evidence | [evidence/a6_full_grid/](evidence/a6_full_grid/): results.csv (7,680 rows, every status OK, one code version), run_log.txt, timing.csv and summary.txt |

**Targets.**

| Target | Expected (Section 2) | Observed | Result |
|---|---|---|---|
| Q1, T10 | At least one method within 1 percent at p99 in each of 5 seeds: 64 hosts, skew 1, 8 KiB | Merged DDSketch: largest error 0.943 percent on lognormal data and 0.269 percent on Pareto data. The uniform sample reached 1.880 and 7.352 percent. Averaging stayed within 0.25 percent, because these hosts are alike | **Met** by DDSketch on synthetic data |
| Q2, T11 | All summaries together at most 1 percent of 8 × N bytes in the Q1 setting | DDSketch 442,688 to 448,864 bytes on lognormal and 240,768 to 251,664 on Pareto data, at most 0.561 percent of 80,000,000 bytes. The sample uses 524,288 bytes, 0.655 percent | **Met** |
| Q3, T12 | The whole grid in 30 minutes | 826 seconds, 13.8 minutes, for 640 settings in one process: 1.29 s per setting on average, 3.56 s at most | **Met in the sandbox.** Not yet timed on my laptop, where Q3 is defined. Assignment 5's builder would have taken about 65 minutes |
| C4 across the grid | No DDSketch answer outside its α bound while the bound is in force | All 2,560 DDSketch rows (640 settings × 4 quantiles) had the bound in force and inside it, at every budget, including 512 bytes (α 0.143) and 2 KiB (α 0.036) | **Held** |

![Two line charts. Left, titled error against memory: worst and median p99 error over 160 settings per budget, on a log scale, for merged DDSketch and the merged uniform sample at 512 bytes, 2 KiB, 8 KiB and 32 KiB per host. DDSketch's worst error is 14.2, 3.6, 0.9 and 0.9 percent and sits below the dotted 1 percent target line from 8 KiB on. The sample's worst error is 108.5, 58.3, 20.1 and 8.6 percent. Right, titled averaging local p99 values by traffic shape: median p99 error of averaging against the number of simulated hosts, 4, 16, 64 and 256, on a log scale. Lines for even traffic, skew 1 and skew 2 stay below about 2 percent. The slow small host line falls from 207.7 percent at 4 hosts to 49.7, 10.2 and 1.2 percent at 256 hosts.](assets/full_grid_results.png)

**Figure 9.** The full grid. Left: DDSketch's worst error stays inside its α bound at every budget and drops below 1 percent at 8 KiB, while the sample's worst error is 7.6 to 21 times larger. Right: averaging is nearly exact when hosts are alike, and badly wrong when one small host is slow, by an amount that shrinks as hosts are added because each host gets 1/H of the weight in an average. Drawn by [experiments/plot_full_grid.py](experiments/plot_full_grid.py).

**Error against memory, p99, over all 160 settings at each budget.**

| Budget per host | DDSketch median and worst | Uniform sample median and worst | DDSketch α bound |
|---|---|---|---|
| 512 bytes | 6.21 and 14.20 percent | 8.73 and 108.54 percent | 14.3 percent |
| 2 KiB | 3.26 and 3.55 percent | 4.24 and 58.28 percent | 3.6 percent |
| 8 KiB | 0.53 and 0.95 percent | 2.62 and 20.12 percent | 1 percent |
| 32 KiB | 0.53 and 0.95 percent | 1.47 and 8.56 percent | 1 percent |

**Averaging, median p99 error by traffic shape and host count** (40 settings in each cell: 4 budgets, 2 distributions, 5 seeds).

| Traffic shape | 4 hosts | 16 hosts | 64 hosts | 256 hosts |
|---|---|---|---|---|
| Even (skew 0) | 0.00 percent | 0.00 | 0.01 | 0.02 |
| Skew 1 | 0.06 | 0.06 | 0.08 | 0.06 |
| Skew 2 | 0.09 | 0.13 | 0.60 | 1.83, worst 4.71 |
| Slow small host | **207.67**, worst 220.92 | **49.68** | **10.22** | **1.24** |

**What this shows.**

1. **Merged DDSketch is the method that meets the targets.** It met Q1 and Q2, held its bound in every row, and at every budget both its median and its worst error were below the sample's.
2. **Its error does not depend on how traffic is split.** At 8 KiB its error is the same for skew 0, 1 and 2 (median 0.429 percent, worst 0.943 percent), because merging adds bin counts, so the merged sketch is the one all the data would have built, whichever host each request came from. Only the slow small host case differs, because there the data itself is different.
3. **8 KiB is enough for this data.** 8 KiB and 32 KiB gave identical DDSketch results, because 512 bins already covered every value. The extra memory bought nothing.
4. **Averaging fails exactly where Section 1 said, and only there.** With one slow host holding 0.1 percent of the traffic, averaging is 208 percent off at 4 hosts and 10 percent off at 64. Skew alone hurts it only mildly, at 256 hosts under skew 2, where the smallest hosts hold so few requests that their local p99 values are noisy.
5. **The sample suffers most from skew.** At 8 KiB its median error grows from 1.04 percent with even traffic to 6.50 percent under skew 2, because every host keeps the same 1,024 values while the busiest host serves most requests.

**What it does not establish.** Synthetic lognormal and Pareto data only; real latencies may span more than the covered range (S5, milestone M2). Q3 is defined on my laptop and was measured in a sandbox. One slowdown factor, 10, for the slow host. No time variation, so bursty traffic is untested (milestone M5).

### 10.15 Reproduction on my laptop

On December 7, after the Assignment 5 deadline, I followed the README on my MacBook Air (macOS, Python 3.12.1) at revision `8ca5607`, with a fresh clone and virtual environment.

| Step | Observed on the laptop | Same as the sandbox and CI? |
|---|---|---|
| `python3 -m pytest -v` | 27 passed in 9.02 s | Yes |
| `python3 run_grid.py config/ordinary_example.json` | DDSketch q = 0.99: 49.902961 ms, exact 50, 2 of 2 hosts accepted; averaging 475 ms and pages; `code_version` `8ca56076adb1` | Yes, identical values |
| Crash and resume on the small grid: `--fault kill_before_commit=3`, then the same command, then a clean run and `cmp` | Exit code 9; 3 committed parts and one `.tmp`; the resume logged `discarded` and 3 `skipped` lines and `FINISHED 96 rows from 8 parts`; `cmp` printed IDENTICAL | Yes |

**Limits.** I read these results from my terminal and did not save the output to a file, so there is no raw evidence file for them in the repository. They were run at the Assignment 5 revision, before the Assignment 6 builder. The full grid and the Q4 benchmark were not run on the laptop, so Q3 and Q4 are still unconfirmed there. Next action: run `python3 -m pytest -v`, `config/full_grid.json` and `bench/q4_answer_speed.py` on the laptop at the Assignment 6 revision and commit the output as `evidence/a6_laptop_run.txt`.

### 10.16 Requirement to evidence traceability, final

Section 10.6 traced each requirement through the design. This table adds what was observed. Status uses the labels defined in Section 2: implemented (built in code), observed (a recorded run shows it), blocked and deferred.

| Requirement | Status after Assignment 6 | Operation that supports it | Design decisions and rules | Tests and evidence |
|---|---|---|---|---|
| F1 split the requests | Implemented and observed for synthetic data. Blocked for Alibaba data | `partitioner.split`, including the slow small host ([7.2](#72-one-setting)) | Skew rule and slow small host (Section 2), HostLedger | T1, T17; [a6_tests.txt](evidence/a6_tests.txt) |
| F2 own data, within budget | Implemented and observed | Host builder and `submit` checks 7 to 9 ([7.1](#71-coordinator-submit-close-answer), [7.2](#72-one-setting)) | Decision 1, U5, occupied bin counting | T2, T16; 2,560 DDSketch rows in [a6_full_grid](evidence/a6_full_grid/) with no `BUDGET_EXCEEDED` |
| F3 answer with coverage | Implemented and observed | `answer` ([7.1](#71-coordinator-submit-close-answer)), traced in [7.4](#74-normal-sequence-the-ordinary-example) | FleetAnswer, U6 | T3: 49.902961 ms, 2 of 2 hosts ([10.7](#107-normal-test-evidence-t3-the-ordinary-example)) |
| F4 score every run | Implemented and observed | Scorer rows, run controller | ResultRow, U7, timing outside the row | T3, T4; 7,680 rows in the full grid |
| F5 load real data | **Blocked** | Not built | DropCounts, U9 (designed) | T5 not run. Milestone M1 |
| C1 order free merge | Implemented and observed | Accept step ([7.1](#71-coordinator-submit-close-answer)) | Decision 1 keeps one α per run | T6; F1 merge orders; DDSketch error identical across skews (10.14) |
| C2 no request lost or counted twice | Implemented and observed | `submit` checks 4 to 6 and the accept step, Figure 7 | Digest, U2 to U4 | T7 with its sensitivity run; [a6_fault_cases](evidence/a6_fault_cases/) |
| C3 partial answers labeled | Implemented and observed | `close` and `answer` | `missing_hosts`, `late`, U6 | T8, T18; [a6_fault_cases](evidence/a6_fault_cases/), [a6_caller_rule.txt](evidence/a6_caller_rule.txt) |
| C4 promised bound holds | Implemented and observed | Scorer with both references | Two references (Section 2), `bound_applies` | T9; every DDSketch row in both threshold grids and the full grid |
| C5 results survive interruption | Implemented and observed | `run_grid` and `save_part` ([7.3](#73-protected-save-and-resume)), Figure 8 | Temporary file and rename, grid.lock, runner.pid, U7, U8 | T15 ([10.8](#108-adverse-test-evidence-t15-killed-while-saving-then-resumed)); laptop rerun of the small grid at the Assignment 5 revision (10.15) |
| Q1 accuracy | Observed and met on synthetic data | Full grid | Decision 1 | T10, [10.14](#1014-full-synthetic-grid-t10-to-t12-q1-to-q3-and-the-error-against-memory-curve) |
| Q2 memory | Observed and met | Full grid | Byte counting rule (Section 2) | T11, 10.14 |
| Q3 grid time | Observed and met in the sandbox only | Full grid | Numpy builder (7.2), Decision 2 kept | T12, 10.14 |
| Q4 answer speed | Observed and met in the sandbox only | Coordinator over 256 envelopes | Merge on arrival (Section 5.2) | T13, [10.10](#1010-benchmark-answer-speed-q4-against-the-exact-baseline) |
| Q5 page decision | Observed and met by DDSketch on both traffic shapes | Threshold grids | Scorer decision fields | T14, [10.11](#1011-t14-the-page-decision-q5-on-two-traffic-shapes) |

**Not yet supported, and the work that would establish it.**

| Gap | Why it is unsupported | Concrete work |
|---|---|---|
| F5 and every real data claim (A2, A3, A5) | The Alibaba file is not downloaded | Milestone M1: download one file, count calls per container, build the loader, pass T5. Then M2: run the threshold and full grid shapes on it |
| Q3 and Q4 on my laptop | Both targets name my laptop, and both were measured in a sandbox | Milestone M0: run the full grid and the benchmark on the MacBook Air and commit the output (10.15) |
| Q1 and Q5 on real data | Met on synthetic data only | Milestone M2 |
| Q1 at 512 bytes and 2 KiB | Not expected: α is 14.3 and 3.6 percent there (Decision 1) | None needed. Reported as below target, as Section 3 planned. KLL in milestone M3 may do better at these budgets |
| Bursty traffic and time windows | Not in the Semester I grid | Milestones M5 and M6 |

## 11 Operation maintenance and future work

*Drafted in Assignment 4, startup and recovery written against the code in Assignment 5, completed in Assignment 6. The startup steps, the grids and the worked recovery were run on revision `aa7512697d7c` in the Linux sandbox described in Section 10.7; the recovery ran through [experiments/demo_t15.py](experiments/demo_t15.py), which calls these same commands. In the recovery table, `RUNNER_ACTIVE`, `VERSION_CHANGED` and the damaged part are covered by passing T15 tests. The disk full, reinstall and failing CI rows describe expected behavior and were not run.*

### 11.1 Startup

Every command runs from the repository's top folder. [README.md](README.md#running-the-simulator) has the same steps in short form.

1. **Get the code.** Clone the `zihad-patwary` branch and change into the folder. To reproduce a result exactly, check out the revision named in its rows' `code_version` column, for example `git checkout aa7512697d7c`.
2. **Install.** `python3 -m venv .venv`, then `source .venv/bin/activate`, then `pip install -r requirements.txt`. This pins ddsketch 3.0.1, numpy 2.5.5 and pytest 9.2.0, the versions behind every Assignment 6 result. ddsketch matters most, because the digest and the fast builder read its private fields (11.6).
3. **Check the code.** `python3 -m pytest -v` must report 47 passed. If any test fails, results from this code are not used. The same check runs in CI on every push (Section 9.7).
4. **Check one answer by hand.** `python3 run_grid.py config/ordinary_example.json`. The DDSketch row for q = 0.99 must read 49.902961 ms with 2 of 2 hosts and 1,001,000 requests, and the `local_p99_avg` row must read 475 ms. This takes under 2 seconds.
5. **Run a grid.** `python3 run_grid.py config/<grid>.json`. Output goes to `out/<grid hash>/`, named by the grid's contents, so a changed grid always starts a fresh folder. The README lists each grid file with its run time.
6. **Keep the result.** When the log ends with FINISHED, copy results.csv, run_log.txt and timing.csv to `evidence/` and commit them. Every row names the code revision that produced it.

### 11.2 Diagnosis

The simulator has no dashboard. A problem shows up in one of five places, and each has a specific meaning.

| Where to look | What a problem looks like | What it means | First check |
|---|---|---|---|
| Terminal | `stopped: RUNNER_ACTIVE`, `VERSION_CHANGED` or `DUPLICATE_SETTING`, exit code 3 | The run refused to start and wrote nothing (Section 7.3) | The recovery table in 11.3 |
| `run_log.txt` | No `FINISHED` line, or a `discarded` or `invalid part` line | The run was interrupted, or a saved part failed its check and was recomputed | Rerun the same command. A second `invalid part` line for the same file after a clean rerun means the disk or a hand edit, not the simulator |
| `run_log.txt` | Any outcome other than `ACCEPTED` on a grid with no fault plan, for example `ddsketch: ACCEPTED 63, BUDGET_EXCEEDED 1` | A host builder broke its own budget or count, which is a code defect (F2, C2) | Rerun the single setting with `run_setting` and print the envelope. T2 and T16 should already fail |
| `results.csv` | `status` other than `OK`, `complete` false without a fault plan, or `within_bound` false at 8 KiB or 32 KiB | A missing host, or a DDSketch answer outside its α bound. The second is always treated as a bug before it is treated as a finding (Section 10.5) | Count with `python3 experiments/summarize_full_grid.py out/<hash>`, whose C4 block lists every row where the bound was not in force or failed |
| `timing.csv` and CI | One setting far slower than its neighbours, or a red CI run | Machine load, or a change that broke a test or the ordinary example | Compare with the means in Section 10.14. Open the failing CI step's log |

Every result row carries `code_version`, `grid_hash`, `seed` and `setting_key`, so one suspicious number can be traced to the exact code, grid and setting and recomputed alone. Nothing logs personal data, because there is none: hosts are numbers and latencies are synthetic.

### 11.3 Recovery

Rerunning the same command is the recovery for every interruption. The run controller never overwrites a committed part, so a rerun is always safe.

| Situation | What is preserved | What to do | How recovery is verified |
|---|---|---|---|
| Process killed, laptop asleep, battery empty, Ctrl+C (S3) | Every committed part file, grid.lock, run_log.txt. At most one `.tmp` file and a stale runner.pid | Run the same command | The log shows `discarded` and `skipped` lines, then FINISHED. `cmp` against an uninterrupted run reports no difference (10.8) |
| A part file damaged or edited by hand (M2) | The other parts | Run the same command | The log shows `invalid part ..., set aside and recomputed`, and the file is again identical (10.8) |
| `stopped: RUNNER_ACTIVE` | Everything, nothing was written | Check for a running `run_grid.py`. If none exists, the process number in runner.pid was reused by another program: delete runner.pid and rerun | The rerun starts and its log shows `skipped` for the committed parts |
| `stopped: VERSION_CHANGED` | Everything, nothing was written | Commit or undo the code change and use a new `--out` folder, or move the old folder away on purpose. Never delete grid.lock to force a resume, which would mix two code versions in one results.csv | All rows in the new results.csv share one `code_version` (U8) |
| `DUPLICATE_SETTING` | Everything, nothing was written | Remove the repeated setting from the grid file | The grid starts |
| Disk full or folder not writable (S6) | Committed parts | Free space or fix permissions, then rerun | As for S3 |
| A test fails after a reinstall | Nothing is at risk | Reinstall from requirements.txt. If ddsketch changed, check the adapter functions in `fleetsim/hosts.py` | 47 passed, and the ordinary example reads 49.902961 ms |
| CI fails on a pushed commit | The earlier passing commit | Open the run, read the failing step, fix and push, or revert the commit | The next run is green. Results from a failing commit are not used |

**One recovery procedure, worked through.** This is the T15 demonstration in Section 10.8, written as an operator would follow it.

1. Start `python3 run_grid.py config/threshold_grid.json`. It is killed while setting 12 is being saved.
2. Look before acting: `ls out/5c539cc042/parts` shows 12 `.csv` files and one `.tmp`, there is no results.csv, and the last log line has no FINISHED. Nothing partial exists that could be read as the grid.
3. Run the same command again. Do not delete anything by hand.
4. Verify: the log shows `discarded 9518908f2a.csv.tmp` and 12 `skipped` lines, then FINISHED. results.csv has 300 rows and 300 distinct (`setting_key`, `method`, `q`), and it is byte identical to a run that was never killed.

The preserved state is the committed part files, and the recovered state is checked against an uninterrupted run, not against an empty folder. Starting over in a fresh folder would also give correct results, but it would only show that the simulator is deterministic, not that recovery works.

### 11.4 Update and rollback

**Updating.** Dependencies change only through `requirements.txt`, and a change to it is a code change: it must pass CI and the ordinary example before its results are used. A code change gets a new commit, so its rows carry a new `code_version`, and grid.lock refuses to resume an old folder with new code. Old evidence folders are never rewritten. The Assignment 6 builder change was handled this way: new code, a new commit, a rerun of the threshold grid, and a comparison showing the 300 rows identical to Assignment 5's apart from `code_version` ([evidence/a6_threshold_grid/comparison_with_a5.txt](evidence/a6_threshold_grid/comparison_with_a5.txt)).

**Rolling back.** `git checkout <earlier commit>` and reinstall from that commit's requirements.txt. Every result file is plain CSV with a `schema_version` column, so an older version can still read every row written so far, all of which are schema version 1. If a future change raises the schema version (11.5), an older checkout must not resume a folder written by the newer one, and grid.lock already prevents that, because the two code versions differ.

### 11.5 One likely change: adding the KLL sketch

Semester II adds KLL (Section 1, milestone M3 below), so this is the change most likely to happen first. KLL differs from DDSketch in two ways that reach every layer. Its error guarantee is on rank, not on value: [Apache DataSketches](https://datasketches.apache.org/docs/KLL/KLLAccuracyAndSize.html) states its accuracy as rank error set by a parameter k. And it is randomized. A side check on December 14 built the same KLL sketch twice in two processes with the `datasketches` 5.2.0 Python package and got different bytes and p99 values of 98,998 and 99,003 against an exact 98,999 ([evidence/a6_kll_repeatability.txt](evidence/a6_kll_repeatability.txt), script [experiments/kll_repeatability.py](experiments/kll_repeatability.py)). Byte identical reruns are what F4 and C5 rest on, so this is the part of the change that needs a decision before any code.

| Layer | What changes | What stays |
|---|---|---|
| Components | Host builder: a `kll` method that builds a KLL sketch with k chosen so its serialized size fits the budget. Coordinator: a third merge path that merges KLL sketches. Scorer: a rank error column, because KLL promises rank error, and the C4 bound check written for rank | Run controller, data source, partitioner, exact reference and the protected save. None of them knows which methods exist |
| Interfaces | `SummaryEnvelope.method` gains `"kll"`, and the envelope gets a `k` field. `alpha` and `bin_cap` stay empty for KLL, as they are for the sample. Check 7 (`PARAMETER_MISMATCH`) compares `k`, and check 9 (`BUDGET_EXCEEDED`) uses KLL's own size in bytes. A new digest function hashes the sketch's serialized bytes | `submit`, `close` and `answer` keep their signatures and outcome codes, so every fault plan test still applies |
| Data | ResultRow gains `kll` rows, so a setting has 4 methods × 4 quantiles = 16 rows, and new columns `k` and `rank_error`. `ROWS_PER_SETTING` and the part check change from 12 to 16, and `schema_version` becomes 2. Repeatability needs one of two choices, recorded as a decision before M3 starts: a KLL of my own with a seed taken from the setting seed and host ID, as the sample's is, which keeps C5 byte identical and overlaps M4; or the package's KLL with C5 and F4 compared by value within the rank error for KLL rows only | Setting keys, grid hashes and every existing column |
| Tests | T2 covers KLL bytes, and a new test checks the repeatability choice above; T6 checks merge order with a tolerance, because a randomized merge is equal only in distribution; T7 and T8 run their fault plans with the KLL method; T9 gets a rank error version; T4 and T15 expect 16 rows per setting, and T15's comparison follows the repeatability choice | T1, T3's DDSketch values and every coordinator contract test |
| Old records | Schema 1 folders keep 12 rows and stay readable. The summary scripts read `schema_version` and skip KLL columns when they are absent. A schema 2 run never resumes a schema 1 folder, because its code version differs | Every Assignment 5 and 6 evidence file |
| Rollback | Revert the KLL commit. Schema 2 folders made meanwhile are left as they are, and the older code refuses them through grid.lock | |

The risk in this change is the part check: if `ROWS_PER_SETTING` changed without `schema_version`, a resumed schema 1 folder would mark every committed part as invalid and recompute it. That is safe but wasteful, and the version check stops it before it starts.

### 11.6 Main risks

| Risk | Early sign | Response or fallback | Status after Assignment 6 |
|---|---|---|---|
| No real data result: the Alibaba file is still not downloaded (A2, F5, T5) | Section 9.1 step 8 still blocked at the start of Semester II | Milestone M1 below is the first action. If the 3 minute file has fewer than 1,000 calls per container, use the real latencies with the synthetic traffic splits, labeled as such | Open. The most important unresolved risk |
| The digest and the fast builder read private fields of the ddsketch package (`_store`, `_zero_count`, `_mapping`) | A test failure after an upgrade | ddsketch 3.0.1 is pinned, every private access is in `fleetsim/hosts.py`, and T2 and T16 check exact digests and bins, so CI fails loudly | Mitigated |
| A bug in the coordinator produces believable numbers | Any `within_bound` false at 8 KiB or 32 KiB | C4 bound check, the T7 sensitivity run, the exact reference on every row | Watched. No such row in 640 settings (10.14) |
| Results so far come from a Linux sandbox and CI, not from my laptop | Q3 and Q4 are defined on my laptop | Tests, the ordinary example and the crash demo were reproduced on my MacBook Air at the Assignment 5 revision (10.15). The full grid and the benchmark were not | Partly open. Milestone M0 |
| The grid misses the 30 minute target (Q3) | Seconds per setting in timing.csv | The numpy builder (10.13). Resume lets a grid span sessions | Retired in the sandbox (10.14) |
| Averaging shows no error on synthetic data | Averaging rows close to exact | The slow small host case | Retired: averaging is 11.9 percent off at 64 hosts in that case and flips 5 page decisions (10.11) |
| numpy changes its random number streams | A byte comparison fails across versions while values agree | numpy is pinned to 2.5.5 in requirements.txt, and the run log records every version. Across versions, compare values within a tolerance instead of bytes | Watched |
| The single process design hides real network behavior such as timeouts | Questions in reviews | State it with every result. Late and lost reports are modeled by the fault plan only | Accepted by design (A1, Decision 2) |

### 11.7 Responsible design

| Concern | Who or what is affected | Choice it led to |
|---|---|---|
| A wrong fleet number reaches a person | The on call engineer is woken by a false page or misses a real slowdown (Section 1) | Q5 judges each method by the page decision, not only by percent error. Every answer states its coverage (C3), so a partial number is never shown as the fleet. The results say plainly that averaging is accurate when hosts are alike and wrong when one small host is slow, instead of claiming it is always wrong |
| Overclaiming | Readers of the decision guide | Every result names its scale, data and machine. Simulated hosts are called objects in one process, never servers. No claim of hyperscale (Section 1 exclusions) |
| Data with no license | Alibaba, the trace's owner | The trace is never committed (M3, `.gitignore`). Only the download steps and derived numbers will be |
| Personal data | Nobody | None is collected. Latencies are synthetic and hosts are integers. The Alibaba trace has container IDs, not user data, and HostMap stays on local disk |
| Reuse and credit | Authors of DDSketch, NumPy, the course template and the sources in Section 12 | The packages are pinned and cited: ddsketch is under the Apache license, numpy under BSD and pytest under MIT, according to their package metadata. The Assistance and reuse note in Section 12 lists what came from where |
| Computing resources | My laptop and GitHub's CI runners | The numpy builder cut grid time about 4.8 times. CI runs only the small grid and the small benchmark, about 30 seconds per push. Raw latencies are generated from seeds instead of stored, so no 80 MB data files are committed |

### 11.8 Maintenance considerations

- **Adding a method** follows Section 11.5: one host builder, one digest, one merge path, its checks in the coordinator, and a schema version change if the row layout changes.
- **Changing the result row** means raising `schema_version`, so rows from two layouts are never combined.
- **Changing the grid** creates a new output folder through the grid hash. Old results stay as they were.
- **Figures** are drawn by scripts in `assets/` and `experiments/`, so a changed number is fixed by rerunning the script, not by hand.
- **The design document** changes in the same commit as any code change to a record, a check or an error code, so Sections 5 to 8 never describe behavior the code does not have.

### 11.9 Semester II milestones

The plan keeps the project's question: which mergeable summary gives a fleet answer close enough to act on, at what memory. Essential milestones answer it on real data with a second sketch family. Optional ones widen it.

| Milestone | Depends on | Completion evidence | Essential or optional | Weeks |
|---|---|---|---|---|
| M0 Confirm Q3 and Q4 on my laptop: run the tests, the full grid and the benchmark at the final Semester I revision | Nothing | `evidence/a6_laptop_run.txt` with 39 passed, the full grid finished in under 30 minutes and all 20 benchmark runs under 1 second, or the measured times if not | Essential | 1 |
| M1 Real data: download one 3 minute Alibaba CallGraph file, count calls per container (A2), build the loader and HostMap, pass T5 | Nothing. Needs only the download on my laptop | `evidence/` holds the A2 count table and a T5 run in which kept plus dropped rows equal rows read. The loader is in CI with a small synthetic file in the trace's format | Essential | 1 to 2 |
| M2 Real data runs: the threshold and full grid shapes on the Alibaba latencies, with the containers as hosts or with the synthetic splits if A2 fails | M1 | Result rows with `dataset` "alibaba" for the Q1 and Q5 settings, each judged pass or fail exactly as in Section 2, and the count of rows where S5 flags a quantile below the covered range | Essential | 3 |
| M3 KLL as a fourth method (Section 11.5) | Schema version 2 and the repeatability decision in 11.5 | T2, T6, T7, T8 and T15 pass for KLL. A full grid with KLL rows, and the error against memory chart redrawn with four methods | Essential | 3 to 5 |
| M4 A minimal mergeable sketch of my own, validated against DDSketch | M3's test layout | A passing test that shows bin for bin agreement with DDSketch on T16's inputs at all four budgets. Any difference is a failure until fixed | Essential (Semester II scope in Section 1) | 5 to 6 |
| M5 Bursty traffic: a skew case where host shares change from one time window to the next | Semester I code only: it adds a `window` field to the setting and a bursty split to the partitioner | A grid case in which host shares change in at least 4 windows, with every DDSketch row inside its bound and the averaging and sample errors reported as in Section 10.14 | Essential | 6 to 7 |
| M6 Simple query layer: answer a quantile for a chosen time window and host group from merged summaries | M5 for the windows, M3 so it serves more than one method | A query test that matches the exact answer for 3 windows and 2 groups within each method's bound | Essential | 7 to 9 |
| M7 t digest as a fifth method | M3 | As for M3 | Optional | 9 |
| M8 Hosts as separate processes sending serialized sketches (Decision 2 fallback) | My own encoder, because the package's decoder drops the bin cap (Section 9.3) | Lost and late reports measured with real messages | Optional | 10 |
| M9 Decision guide: which summary for which data shape and accuracy target | M2, M3, M6 | A written guide whose every recommendation links to result rows | Essential | 11 to 12 |

**Fallbacks.** If the Alibaba file cannot be downloaded or fails A2, M2 runs on another public trace with per request latencies, or the guide states that its results are synthetic only. If KLL's Python package cannot meet the budget accounting, M3 uses the classic quantiles sketch from the same package. M7 and M8 are dropped first if time runs short.

**First action.** Download one 3 minute CallGraph file and count calls per container for the five busiest microservices. Done when `evidence/s2_alibaba_a2_count.txt` is committed and says whether at least one microservice has 1,000 or more calls in each of at least 4 containers.

## 12 Revision history and references

| Revision date | Change to my design | Reason and evidence |
|---|---|---|
| November 6, 2026 | First version from the course template: Section 1, progress note and one open question | My earlier [proposal](ZihadPatwaryProposal.md) was too large for six weeks, so I narrowed it to one comparison. Evidence is the scenario in Figures 1 and 2 and the sources below |
| November 14, 2026 | Assignment 2: wrote the Section 2 specification and a first Section 3 comparison. Revised Section 1 to fix the host counts (4 to 256) and memory budgets (512 bytes to 32 KiB) and to name the Alibaba 2022 microservices trace as real data | Tanvir Islam's review asked how many servers I simulate, how much memory I test and for real world data. The Alibaba trace description confirmed a per call response time and serving container. Writing C4 showed that DDSketch at α = 0.01 needs about 461 bins, more than the two smallest budgets allow |
| November 16, 2026 | Added Q4, a proposed target for answer speed, and a matching row in the Section 3 comparison. Rewrote every Design and test reference cell to name the responsible component and its planned test in one or two short sentences. Added the subsection "Why each requirement matters", with the reason and an example for every requirement, and moved the reasons for the 1 percent and 1 second targets into it. Corrected the averaging cell for C1 in Section 3, since averaging in groups changes the result | Added after the Assignment 2 presentation so the specification also covers how fast a fleet answer must be ready, not only how accurate and how small it is |
| November 17, 2026 | Applied the Assignment 1 feedback. Section 1 now lists the full synthetic distribution behind the scenario, so the exact fleet p99 of 50 ms can be recomputed, and cites the GOV.UK dashboard fix and Datadog's statement as documented practice. Added Q5, a page decision tolerance fixed before testing, with five threshold cases from 240 to 360 ms, a matching row in Section 3, and the label changes in Figures 1 and 2 | The feedback on the November 6 version asked for a reproducible worked example, a documented case of the averaging practice or a narrower claim, and an acceptable error tied to the on call decision |
| November 20, 2026 | Assignment 3: selected merged DDSketch with averaging and uniform sampling as baselines, and left the fixed bucket histogram for Semester II. Wrote Decision 1 (coarser α sized to the budget) and Decision 2 (hosts as objects in one process). Added Section 4 with context and architecture views (Figures 3 and 4) and a request trace, Section 5 with the component table and the fleet quantile contract, and Section 9 with the smallest implementation path, experiment F1 and side check S1. Changed the Section 2 memory budget to count DDSketch bins over the occupied range, and updated Q1, the F3 test and the Section 3 DDSketch row to match the selection. Reran F1 and S1 on my laptop and updated the Q3 projection to its run time | F1 showed collapsing the lowest bins at α = 0.01 gives p99 errors up to 15,155 percent at 512 bytes, while a coarser α stayed inside its bound. S1 showed the package's serialized sketch cannot be merged back into a capped sketch. F1 also showed allocated bins can exceed the budget while occupied bins do not |
| November 23, 2026 | Answered the Assignment 2 feedback: F2 and T2 now exempt the exact reference from the budget, Section 2 defines a nearest rank scoring reference and a separate bound check reference used by C4, Section 3 and Decision 1 state the range condition behind the 461 bin estimate and what out of range values do, Section 9.2 reports represented range and bin use and adds Figure 5, and Section 1 marks the real operator impact as assumed. Trimmed the progress note to 100 to 150 words and added the feedback response record below | Professor's Assignment 2 feedback (94/100, November 19) and the Assignment 3 rubric |
| November 30, 2026 | Assignment 4: completed Section 6 (records, relationships, persistence, ownership, rules U1 to U9), Section 7 (pseudocode for the coordinator, one setting and the protected save, with normal and two interrupted sequences, Figures 7 and 8), Section 8 (six adverse scenarios, three misuse cases, S3 selected for demonstration), and drafted Sections 10 and 11. Split the Section 5.2 operation into `submit`, `close` and `answer`, added the digest, `ALREADY_ACCEPTED`, `LATE_AFTER_CLOSE`, `WRONG_RUN` and `DIGEST_MISMATCH`, and resolved the five open items listed there. Added C5 and its reason to Section 2, changed C2's acceptance check so an identical resend is acknowledged rather than rejected, and changed Q4 to time from the first submitted summary. Refined Section 9.1 with dependencies and status, and added the 9.5 desk check, Figure 6, and an updated Figure 4. A final review the same day added the threshold target, Alibaba source and fault plan to the setting key, made the crash hook a run option so resumed results stay comparable, completed the pseudocode for the sample method, checked every committed part on resume, versioned uncommitted code by its diff, added the traceability table in 10.6, and cited the SRE book for the paging steps in Section 1 | Writing the data and algorithm design showed that rejecting every repeated host ID cannot tell a harmless resend after a lost reply from a conflicting report, and that nothing protected results from a crash during the 38 minute grid. Merging on arrival also made the old Q4 timing measure almost nothing. The desk check confirmed every example value used in Sections 5 to 8 |
| December 7, 2026 | Assignment 5: built the simulator as the `fleetsim` package with `run_grid.py`, 27 tests, the Q4 benchmark, the T15 demonstration script, README run instructions and a GitHub Actions workflow. Added Section 9.6 (working path), 9.7 (CI record) and Sections 10.7 to 10.12 (normal and adverse test evidence, other results, benchmark, threshold cases, failures and plan), and rewrote 11.1 as startup and recovery. Reconciled Sections 5 to 8 with the code: the sample quantile read, no bound on a partial answer, `merge_seconds` moved to timing.csv, the explicit delivery loop in 7.2, the narrower dirty hash and the renamed results.csv in 7.3, and the missing `.gitignore`. Narrowed the Section 1 claim to hosts whose latencies differ | The code ran every Section 10 test except T5, and the threshold grid showed that averaging is accurate when all hosts share one distribution. Evidence in `evidence/a5_*` |
| December 14, 2026 | Assignment 6: resolved the three most important prototype gaps. Built the slow small host case (Sections 2, 6.1, 7.2, T17) and ran it on the threshold cases, where averaging failed Q5. Replaced the one value at a time sketch builder with a numpy builder proven identical (T16, Section 10.13), which made the full 640 setting grid fit the 30 minute target, then ran that grid for Q1 to Q3 (Section 10.14, Figure 9). Reran every Assignment 5 test, the T15 demonstration, the benchmark and the CI check at the new revision. Completed Section 11: startup, diagnosis, recovery with a worked procedure, update and rollback, the KLL change analysis with a side check that found KLL builds are not repeatable, risks, responsible design and Semester II milestones. Added status labels to every requirement and the final traceability in Section 10.16, updated Sections 1 to 9, the README, the feedback record and the references | The Assignment 5 correction plan in Section 10.12 named these gaps. Evidence in `evidence/a6_*` |
| December 14, 2026, evening | Answered the Assignment 3 feedback that arrived at 2:06 p.m.: added the caller actions and the page decision rule for partial answers to Section 5.2, `fleetsim/caller.py` and test T18 (8 cases), the checked and untested row in Decision 1, and a specific next action in the progress note. Updated C3, Sections 6.1, 10.1, 10.9, 10.16, 11.1 and the feedback record | Professor's Assignment 3 feedback, 95/100. Existing modules unchanged, so every earlier result stands |
| December 14, 2026, afternoon | Final self check before submission: added a status column to the assumptions table, dated every feedback record entry, pinned numpy and pytest, added milestone M0 for the laptop timing and measurable completion checks for M2, M4 and M5, fixed stale cross references in Sections 6, 8, 9, 10 and 11, and stated which Section 11 procedures were run | A read through of the whole document against the Assignment 6 rubric. No result changed |

### Feedback response record

| Feedback | Source | Response in this design | Status |
|---|---|---|---|
| Say how many servers are simulated | Tanvir Islam, oral peer review at the November 9 presentation, applied November 14 | Sections 1 and 2 fix 4, 16, 64 and 256 simulated hosts, and Section 4 shows they are objects in one process (Decision 2) | Resolved |
| Say how much memory is tested | Tanvir Islam, oral peer review at the November 9 presentation, applied November 14 | Section 2 fixes 512 bytes, 2 KiB, 8 KiB and 32 KiB per host, and experiment F1 (Section 9) tested all four, which led to Decision 1 | Resolved |
| Add real world data | Tanvir Islam, oral peer review at the November 9 presentation, applied November 14 | The Alibaba 2022 microservices trace is named in Sections 1 and 2, has a loader in Sections 4 and 5, and is step 8 of the implementation path | **Deferred, with a plan.** The file is still not downloaded, so A2 is unchecked and the loader is not built. It is Semester II milestone M1 with a completion test and a fallback (Section 11.9), and every Semester I result is labeled synthetic (Sections 1 and 10.16). Not done in Semester I because the download is a manual step on my laptop and the trace has no license to commit |
| Make the worked example reproducible | Professor, written feedback on the November 6 Assignment 1 version, applied November 17 | Section 1 lists every request behind the example. The same example is the request trace in Section 4.4 and contract example 1 in Section 5.2, where the merged answer was run: 49.90 ms against an exact 50 ms | Resolved |
| Show that averaging per host percentiles is real practice, or narrow the claim | Professor, written feedback on the November 6 Assignment 1 version, applied November 17 | Section 1 cites the GOV.UK dashboard fix and Datadog's statement | **Resolved.** Assignment 5 observed that averaging is accurate when all hosts share one distribution, so Section 1 claims the error only for hosts whose latencies differ. Assignment 6 measured that case: 11.9 percent at 64 hosts and 5 false pages (Sections 1 and 10.11) |
| Tie the acceptable error to the on call decision | Professor, written feedback on the November 6 Assignment 1 version, applied November 17 | Q5 sets the 300 ms page decision tolerance before testing, and the scorer in Sections 4 and 5 records decision flips | **Resolved.** T14 was judged in Assignment 6 on two traffic shapes: merged DDSketch met Q5 on both, the sample failed once on one, and averaging failed on the slow small host (Section 10.11) |
| Add evidence for the specific operator workflow (P −1) | Professor, Assignment 2 feedback, November 19, applied November 23 | Section 1 says the arithmetic error is certain for the invented data, while waking a real operator is an assumption. Assignment 4 adds Google's SRE book, which documents paging a human on latency and watching the 99th percentile, so steps 4 and 5 of Figure 1 are now Documented | **Partly resolved, remainder not adopted.** Paging on a latency percentile is documented. An account of an averaged fleet p99 paging someone would need a real team's incident records, which a course project cannot observe, so the link stays labeled Assumed, and the claim is limited to the measured error and the page decision it would cause (Section 1, Section 11.7) |
| Exempt the exact reference from the summary budget in F2 and T2 (R −2) | Professor, Assignment 2 feedback, November 19, applied November 23 | F2 and T2 now budget only the three candidate summaries and state that the exact reference is exempt, matching Section 3 | Resolved |
| Align T3 with the 49.5 to 50.5 ms range and label the rank conventions (V −2) | Professor, Assignment 2 feedback, November 19, applied November 23 | T3 accepts 49.5 to 50.5 ms with 2 of 2 hosts and 1,001,000 requests (measured 49.90 ms in Section 5.2). Section 2 defines the nearest rank scoring reference and the package rank bound check reference, and C4 names which it uses | Resolved |
| Qualify the 8 KiB bin estimate for values outside 1 ms to 10 s (A −1) | Professor, Assignment 2 feedback, November 19, applied November 23 | Section 3 states the 10,000 to 1 range condition. Decision 1 defines what out of range values do to memory and to the bound. Section 9.2 reports the represented range and bin use measured in F1 | Resolved for the synthetic data. Real Alibaba ranges are **deferred** to milestone M2, where S5 flags any quantile below the covered range |
| Show the merge interface and a small feasibility result, keeping simulated hosts distinct from servers | Professor, Assignment 2 next revision note, November 19 | Section 5.2 contract, experiment F1 in Section 9.2, and Section 4.3 labels hosts as objects, not machines | Resolved |
| Use one checked example and a compact comparison graphic, leaving time for architecture and evidence | Professor, feedback on the November 16 presentation | Figure 5 in Section 9.2 summarizes F1 in one chart, and the ordinary example is reused as the single traced request in Sections 4.4, 5.2 and 10.7 | Resolved for this presentation |
| Report the bound check flag and the represented range with the results (follow up to A −1) | Professor, Assignment 2 feedback, November 19, carried as an open question in Assignment 3 | The ResultRow in Section 6.1 has `bound_applies`, `within_bound`, `bound_ref_ms` and `lowest_uncollapsed_ms` on every row, and S5 in Section 8 says how a collapsed quantile is reported | Resolved. Every DDSketch row carries both, and all 100 DDSketch rows of the threshold grid have `bound_applies` and `within_bound` true (Section 10.11) |
| Written feedback on Assignment 3 | Professor, checked November 30 | None had arrived by November 30. It arrived on December 14 and is answered in the next four rows | See below |
| Say what the caller does with an invalid message or a partial answer, and whether an estimate missing a host may support a fleet wide page decision (C −1) | Professor, Assignment 3 feedback, December 14, 2:06 p.m. | Section 5.2 now has a caller action for every outcome and a page decision rule: a partial answer gives `INSUFFICIENT_COVERAGE` and never decides a fleet page. Built in [fleetsim/caller.py](fleetsim/caller.py), checked by T18 (10.1, 10.9), with C3 and Section 6.1 updated | **Resolved** |
| Name one specific next action in the progress note (D −1) | Professor, Assignment 3 feedback, December 14 | The progress note ends with the first check and what it settles: count calls per container in one Alibaba file, which settles A2 | **Resolved** |
| Specify the caller's response to incomplete input; test values either side of the 50 ms boundary, including 49.90 ms; keep the coarse setting's checked cases apart from untested ones | Professor, Assignment 3 next revision and illustrative revision, December 14 | T18 records the decision for 49.4, 49.90, 50.0, 50.3, 50.6 and 475 ms at a 50 ms threshold and for the partial answer (Section 5.2 table). Decision 1 has a new row listing what was checked and what is untested | **Resolved** |
| State the coarse α decision early, show a before and after check, stay within 6 minutes | Professor, Assignment 3 presentation feedback, December 14 | Applied to the December 14 talk: the decision and its accuracy result come first, the partial answer check is shown before and after, and the script is shorter | **Resolved for this presentation** |
| Written feedback on Assignment 4 | Professor, checked December 6 | None received by December 6. Every status above was rechecked against the working code | Nothing new to resolve |
| Written feedback on Assignment 5 | Professor, checked December 14 | None received by December 14. Every status above was rechecked against the Assignment 6 code and evidence | Nothing new to resolve |
| Averaging did not fail on the threshold grid, the grid was too slow, nothing ran on my laptop, no real data | My own Assignment 5 correction plan, December 7 (Section 10.12) | Slow small host case (10.11), numpy builder and full grid (10.13, 10.14), laptop rerun (10.15), Alibaba deferred to M1 | Three resolved or partly resolved, one deferred, each with its status in Section 10.12 |
| Three helpers left undefined in 7.2, and the sample method's quantile read left unspecified | My own review after the Assignment 4 commit | Section 7.2 now spells out the delivery loop, and Section 5.2 defines the weighted nearest rank read. Both match the code | Resolved |

| Open question | Why it matters | Next action |
|---|---|---|
| Does one 3 minute Alibaba file give at least 1,000 calls per container, and is traffic across those containers uneven? | Too few calls make p99 meaningless, and an even split would hide the averaging error | Still open. Semester II milestone M1, the first action in Section 11.9 |
| Does the full grid finish in 30 minutes on my laptop, and does Q4 hold there? | Both targets are defined on my laptop, and both were met only in the sandbox | Milestone M0: run `config/full_grid.json` and the benchmark on my MacBook Air and commit the output |
| How should KLL's randomized builds fit the byte identical rules F4 and C5? | Two builds of the same data differed (Section 11.5) | Decide between a seeded KLL of my own and a value comparison within rank error, before milestone M3 |
| Should the coordinator wait for a missing host before `close()`? | Waiting gives a complete answer more often, but a late answer is an old number (Q4) | Deferred. In the simulator the fault plan decides. Revisit only if milestone M8 adds real network delay |
| Will reading the ddsketch package's private fields survive an upgrade? | Retry detection and the fast builder depend on reading the bins correctly | Pinned to 3.0.1, all access in `fleetsim/hosts.py`, and T2 and T16 check exact digests and bins in CI (Section 11.6) |

**Assistance and reuse:** The document structure comes from the course design document template, and the requirement types and table layouts in Sections 2 and 3 follow Chapters 5 and 6 of the course guide. Figures 1 to 4 were drawn for this document, and their editable sources are listed below. Section 3 decision records, the Section 4 views and the Section 9 feasibility record follow Chapters 6, 7 and 11 of the course guide, and Sections 6 to 8 and 10 follow Chapters 8 to 10 and the test planning guidance in Chapter 12. Figures 6 to 8 were drawn for this document by [assets/make_sequences.py](assets/make_sequences.py). The simulator in `fleetsim/` reuses the ddsketch package and the digest and byte count helpers of my Assignment 4 desk check, and its CI workflow follows the same GitHub Actions layout my group mate Tanvir Islam used on his branch. The Assignment 6 builder calls the ddsketch package's own mapping and store, so the bin rules are the package's, not mine. Section 11 follows Chapter 13 of the course guide, and Figure 9 was drawn with matplotlib by [experiments/plot_full_grid.py](experiments/plot_full_grid.py). Outside sources are cited where they are used and listed in References.

### References

| Source | Claim it supports | Status |
|---|---|---|
| Prometheus Authors, [Histograms and summaries](https://prometheus.io/docs/practices/histograms/), Prometheus documentation, accessed November 6, 2026 | Histogram bucket counts can be added across hosts, while precomputed percentiles from summaries generally cannot be combined. Supports the averaging and fixed bucket histogram rows of Section 3 | Page read and wording checked |
| Charles Masson, Jee E. Rim and Homin K. Lee, [DDSketch: A Fast and Fully-Mergeable Quantile Sketch with Relative-Error Guarantees](https://www.vldb.org/pvldb/vol12/p2195-masson.pdf), PVLDB 12(12), 2019. Also on [arXiv](https://arxiv.org/abs/1908.10693) | DDSketch is fully mergeable and has a relative error guarantee, while rank error sketches can give large relative errors on skewed data. Supports C1, C4 and the DDSketch row of Section 3 | Abstract read and wording checked. Full paper not yet read, so the bin limit behavior stays an assumption (A4) |
| National Science Foundation, [award 2544434, CAREER: Approximation-First Telemetry for Hyperscale Networked Systems](https://www.nsf.gov/awardsearch/show-award?AWD_ID=2544434), University of Maryland, College Park, award period June 1, 2026 to May 31, 2031 | The research motivation and its four thrusts, used to bound my scope | Abstract read from the course handout. The award page itself did not load for me |
| Alibaba Group, [cluster trace program](https://github.com/alibaba/clusterdata) and its [2022 microservices trace description](https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2022), GitHub repository, accessed November 14, 2026 | The real dataset: the call graph table has a response time and the serving container for each call, server side times are negative, times under 1 ms are stored as 0, and the table is about 4 GiB compressed per hour. Supports F5, A2, A3 and the constraints | Description and download script read. No license file in the repository. No data downloaded yet |
| Shutian Luo, Huanle Xu, Kejiang Ye, Guoyao Xu, Liping Zhang, Guodong Yang and Chengzhong Xu, The Power of Prediction: Microservice Auto Scaling via Workload Learning, ACM Symposium on Cloud Computing, 2022 | The paper the 2022 trace asks users to cite | Citation taken from the trace description. Paper not read |
| Darby Huye, Lan Liu and Raja R. Sambasivan, [Systemizing and Mitigating Topological Inconsistencies in Alibaba's Microservice Call-graph Datasets](https://raja.cs.tufts.edu/assets/pdf/huye2024_paper.pdf), ICPE 2024 | The Alibaba call graph data has data loss and other inconsistencies, at a lower rate in 2022 than in 2021. A reason to filter rows carefully and report what was dropped (F5) | Abstract read |
| Giles Winchester, George Parisis, Guoyao Xu and Luc Berthouze, [Complexity at Scale: A Quantitative Analysis of an Alibaba Microservice Deployment](https://arxiv.org/abs/2504.13141), arXiv 2504.13141, 2025 | Workloads and dependencies in Alibaba's deployment follow long tailed distributions. Partial support for the uneven traffic assumption in Section 1 | Abstract read |
| GOV.UK, [Update request rates, errors, durations dashboard, pull request 1302](https://github.com/alphagov/govuk-helm-charts/pull/1302), alphagov/govuk-helm-charts on GitHub, accessed November 17, 2026 | A production Grafana dashboard averaged Prometheus summary quantiles across pods and was changed to use histograms. Supports the claim that the averaging calculation is used in practice | Description read through a search index. The page itself did not load for me, so its date and merge status are not checked |
| Kathy Lin and Colten Woo, [Unlock advanced query functionality with distribution metrics](https://www.datadoghq.com/blog/distribution-metrics/), Datadog blog, January 10, 2025 | Many vendors compute percentiles per host, and combining those values across hosts gives misleading results | Page read and wording checked |
| Pankaj K. Agarwal, Graham Cormode, Zengfeng Huang, Jeff M. Phillips, Zhewei Wei and Ke Yi, [Mergeable Summaries](https://dimacs.rutgers.edu/~graham/pubs/html/AgarwalCormodeHuangPhillipsWeiYi13.html), ACM Transactions on Database Systems 38(4), 2013 | The definition of a mergeable summary used to judge every approach in Section 3, and the basis of C1 and C2 | Abstract read and wording checked |
| Datadog, [ddsketch Python package](https://pypi.org/project/ddsketch/), version 3.0.1, source at [DataDog/sketches-py](https://github.com/DataDog/sketches-py) | The reused sketch: its capped store collapses the lowest bins, merge refuses sketches with different α, quantiles use rank q × (N − 1), and the protobuf decoder returns an uncapped store. Supports Decisions 1 and 2, Section 5.2, F1, and the digest and byte count in Section 6.1, which read the store's bins | Installed version's source read for these behaviors, and each was exercised in F1, S1 or the 9.5 desk check |
| Apple, [fsync(2) manual page](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/fsync.2.html), Mac OS X manual, accessed November 30, 2026 | On macOS, `fsync` does not ask the drive to flush its own cache. Applications that need that guarantee use the `F_FULLFSYNC` fcntl. Supports the resume check in Section 7.3 | Page read. It also warns that after a power loss later writes may survive while earlier ones do not, which is the case the resume check covers |
| Beyer, Jones, Petoff and Murphy (eds.), [Site Reliability Engineering, Chapter 6: Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/), O'Reilly, 2016, accessed November 30, 2026 | Latency is one of four golden signals, teams page a human when one is problematic, the 99th percentile response time is a signal to watch, and latencies should be collected as bucketed counts rather than averaged. Supports steps 4 and 5 of Figure 1 and the evidence table in Section 1 | Chapter read and wording checked |
| Python Software Foundation, [os module documentation](https://docs.python.org/3/library/os.html), Python 3, accessed November 30, 2026 | `os.replace` and `os.rename` are atomic when they succeed, which is a POSIX requirement, and `os.fsync` after `flush` writes a file's buffers to disk. Supports the protected save in Section 7.3 | Entries read and wording checked |
| NumPy Developers, [NumPy](https://numpy.org/), versions 2.5.5 (my laptop) and 2.5.3 | Seeded data generation and sorting for the exact reference, and the bin key computation of the Assignment 6 builder | Used in F1, with identical results on both versions |
| Zohar Karnin, Kevin Lang and Edo Liberty, [Optimal Quantile Approximation in Streams](https://arxiv.org/abs/1603.05346), FOCS 2016 | The KLL sketch: an additive rank error guarantee and a fully mergeable version. Supports the KLL change in Section 11.5 and milestone M3 | Abstract read |
| Ted Dunning and Otmar Ertl, [Computing Extremely Accurate Quantiles Using t-Digests](https://arxiv.org/abs/1902.04023), arXiv 1902.04023, 2019 | The t digest: accuracy relative to the distance from the median, and summaries that can be combined. Supports optional milestone M7 | Abstract read |
| Apache DataSketches, [KLL Sketch Accuracy and Size](https://datasketches.apache.org/docs/KLL/KLLAccuracyAndSize.html), accessed December 14, 2026, and the [datasketches](https://pypi.org/project/datasketches/) Python package, version 5.2.0 | KLL accuracy is stated as rank error set by k (default 200). The package was used for the Section 11.5 repeatability check | Page read. Package installed in a separate environment and run, not added to requirements.txt |
| The Matplotlib development team, [Matplotlib](https://matplotlib.org/) | Draws Figures 5 and 9 | Used by the plotting scripts only, not by the simulator |

### Supporting media and evidence

| Item | Purpose |
|---|---|
| [assets/workflow.png](assets/workflow.png), with editable sources [assets/workflow.svg](assets/workflow.svg) and [assets/workflow.mmd](assets/workflow.mmd) | Figure 1, the current workflow and where it fails |
| [assets/fleet_p99_gap.png](assets/fleet_p99_gap.png), with editable source [assets/fleet_p99_gap.svg](assets/fleet_p99_gap.svg) | Figure 2, the averaging error for two hosts |
| [assets/context_view.svg](assets/context_view.svg) and [assets/architecture_view.svg](assets/architecture_view.svg), with PNG copies and the generator [assets/make_architecture.py](assets/make_architecture.py) | Figures 3 and 4, the context and architecture views |
| [experiments/feasibility_budget.py](experiments/feasibility_budget.py) and [evidence/feasibility_budget.csv](evidence/feasibility_budget.csv), [evidence/feasibility_merge_order.csv](evidence/feasibility_merge_order.csv), [evidence/feasibility_run_macbook.txt](evidence/feasibility_run_macbook.txt) | Experiment F1, Section 9.2, with the console output of my laptop run |
| [experiments/serialization_check.py](experiments/serialization_check.py) and [evidence/serialization_check.txt](evidence/serialization_check.txt) | Side check S1, Section 9.3 |
| [assets/feasibility_f1.png](assets/feasibility_f1.png), with [assets/feasibility_f1.svg](assets/feasibility_f1.svg) and the generator [experiments/plot_feasibility.py](experiments/plot_feasibility.py) | Figure 5, the F1 results by budget |
| [assets/data_records.png](assets/data_records.png), [assets/sequence_retry.png](assets/sequence_retry.png) and [assets/sequence_resume.png](assets/sequence_resume.png), with SVG sources and the generator [assets/make_sequences.py](assets/make_sequences.py) | Figures 6 to 8: records, the lost reply sequence and the killed save sequence |
| [experiments/desk_check_a4.py](experiments/desk_check_a4.py) and [evidence/desk_check_a4.txt](evidence/desk_check_a4.txt) | The Section 9.5 desk check of the Section 7 pseudocode |
| [fleetsim/](fleetsim/), [run_grid.py](run_grid.py), [config/](config/), [requirements.txt](requirements.txt) and [README.md](README.md#running-the-simulator) | The simulator, its grid files and its run instructions (Section 9.6) |
| [tests/test_fleetsim.py](tests/test_fleetsim.py), [evidence/a5_tests.txt](evidence/a5_tests.txt) and [evidence/a6_tests.txt](evidence/a6_tests.txt) | The tests and their output: 27 in Assignment 5, 39 in Assignment 6 (Sections 10.7 to 10.9) |
| [evidence/a5_ordinary_example/](evidence/a5_ordinary_example/) and [evidence/a5_fault_cases/](evidence/a5_fault_cases/) | Normal test T3 and the fault case runs, with result rows and run logs |
| [experiments/demo_t15.py](experiments/demo_t15.py), [evidence/a5_crash_resume.txt](evidence/a5_crash_resume.txt) and [evidence/a5_version_changed.txt](evidence/a5_version_changed.txt) | Adverse test T15 and its negative cases (Section 10.8) |
| [evidence/a5_threshold_grid/](evidence/a5_threshold_grid/) with [experiments/summarize_threshold.py](experiments/summarize_threshold.py) | Run A of the threshold grid: 300 rows, run log, timing and summary (Sections 9.4 and 10.11) |
| [bench/q4_answer_speed.py](bench/q4_answer_speed.py), [evidence/a5_q4_answer_speed.txt](evidence/a5_q4_answer_speed.txt) and [evidence/a5_q4_answer_speed.csv](evidence/a5_q4_answer_speed.csv) | The Q4 benchmark and its raw timings (Section 10.10) |
| [.github/workflows/ci-zihad.yml](.github/workflows/ci-zihad.yml), [evidence/a5_ci_run.txt](evidence/a5_ci_run.txt) and [evidence/a6_ci_run.txt](evidence/a6_ci_run.txt) | The CI workflow and the recorded runs (Section 9.7) |
| [evidence/a6_tests.txt](evidence/a6_tests.txt), [evidence/a6_ordinary_example/](evidence/a6_ordinary_example/), [evidence/a6_fault_cases/](evidence/a6_fault_cases/) and [evidence/a6_crash_resume.txt](evidence/a6_crash_resume.txt) | Assignment 6 reruns of the 39 tests, T3, the fault cases and T15 (Sections 10.7 to 10.9) |
| [evidence/a6_threshold_grid/](evidence/a6_threshold_grid/) with its comparison file, and [evidence/a6_slow_small_threshold/](evidence/a6_slow_small_threshold/) | T14 on both traffic shapes and the builder check (Sections 10.11 and 10.13) |
| [config/full_grid.json](config/full_grid.json), [evidence/a6_full_grid/](evidence/a6_full_grid/), [experiments/summarize_full_grid.py](experiments/summarize_full_grid.py) | The 640 setting grid, its rows, log, timings and summary (Section 10.14) |
| [assets/full_grid_results.png](assets/full_grid_results.png), with [assets/full_grid_results.svg](assets/full_grid_results.svg) and the generator [experiments/plot_full_grid.py](experiments/plot_full_grid.py) | Figure 9 |
| [bench/q4_answer_speed.py](bench/q4_answer_speed.py), [evidence/a6_q4_answer_speed.txt](evidence/a6_q4_answer_speed.txt) and [evidence/a6_q4_answer_speed.csv](evidence/a6_q4_answer_speed.csv) | The Assignment 6 benchmark rerun (Section 10.10) |
| [experiments/kll_repeatability.py](experiments/kll_repeatability.py) and [evidence/a6_kll_repeatability.txt](evidence/a6_kll_repeatability.txt) | The KLL side check (Section 11.5) |
| [fleetsim/caller.py](fleetsim/caller.py), [experiments/caller_rule_demo.py](experiments/caller_rule_demo.py), [evidence/a6_caller_rule.txt](evidence/a6_caller_rule.txt) and [evidence/a6_tests_final.txt](evidence/a6_tests_final.txt) | The caller rule, its demonstration and the final 47 test run (Section 5.2, T18) |

The `evidence/` directory holds the Assignment 3 feasibility results, the Assignment 4 desk check and, from Assignments 5 and 6, simulator output, test output, the crash and resume demonstrations, the benchmarks and the CI records. Files start with `a5_` or `a6_`, and Assignment 5 files are kept unchanged so the two can be compared. Every result row names the code revision that produced it. There is no video.

### Final document check

- [x] Terms and examples make the project understandable to a beginner.
- [x] All twelve sections contain project specific content.
- [x] Requirements connect to design and tests.
- [x] Architecture, components, data, and algorithms agree.
- [x] Targets and plans are separate from observations.
- [x] Tables, images, pseudocode, references, and evidence links render correctly.
- [x] Images have alternative text, captions, and readable labels.
- [x] Run instructions and evidence support reproduction.
- [ ] I am prepared to present my work and orally review the same selected group mate.
- [x] Remaining work and maintenance needs are explicit.
- [x] Instructional placeholders are removed from the final submission.
