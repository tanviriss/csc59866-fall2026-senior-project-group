# Highway image inference pipeline — final design

## Progress note

December 14 final revision: Reconstructed the local synthetic harness because only DESIGN.md was supplied. Executed normal, pre-commit exit, post-commit exit and synthetic invalid-input tests; recorded a new benchmark and local CI check. Real inference, broker/database integration, hosted CI and repository commit remain blocked. The target architecture remains proposed. See Sections 9–12.

December 7 revision: Implemented and executed a local SQLite/process-worker feasibility prototype with synthetic inference. Normal and simulated lost-ack tests passed locally. One/two-worker synthetic benchmarks are recorded below. RabbitMQ, PostgreSQL, real inference and hosted CI remain unverified. See [README](README.md) and [raw local check](evidence/ci-local.txt).

November 29 revision: Added records and keys, transaction pseudocode, normal and interrupted sequences, adverse/misuse cases, test specifications, baseline measurements and maintenance risks. Defined a proposed three-attempt policy and dead-letter handling. PostgreSQL concurrency, RabbitMQ recovery, actual workload and timing remain unverified.

This revision makes the image-pipeline developer the primary user of the first prototype, rather than treating the driver map as an immediate deliverable. I narrowed the scope to reliable inference on a fixed highway-image batch, with an inspectable result viewer; external reports are deferred. In response to instructor feedback, I specified a saved-result/lost-acknowledgment retry, invalid-image outcomes, stable image/model keys, and a fair single-versus-two-worker comparison. I retained RabbitMQ with two workers as a provisional architecture, subject to measured completion and recovery benefits. The SQLite uniqueness experiment supports the database constraint only; it does not establish broker redelivery or PostgreSQL concurrency. Remaining risks include the actual crash-recovery behavior, timing on the chosen machine, and defining bounded retries. Next I will connect the model to the worker, record the exact workload and environment, and run baseline and failure tests.

## 1 Problem research and scope

**Primary user and immediate need:** The first prototype serves **the developer operating the existing highway-image classifier**. The developer needs to run inference on a batch, know which images completed or failed, and recover from a stopped worker without missing images or storing duplicate authoritative predictions. Without durable job tracking, a failed process can leave uncertain progress and require manual checking or rerunning. **Impact is a design hypothesis**, not a measured user study; the local tests assess feasibility but do not quantify developer impact.

**Secondary, later user:** A driver might eventually view predicted roadway features and separately labeled crowdsourced reports. That map is a potential use of the pipeline's output, not the first prototype's user workflow. Driver demand has not been established; personal opinions about speed limits are not evidence of demand.

| Stakeholder | Immediate need | Evidence status |
|---|---|---|
| Pipeline developer (primary) | Complete and inspect fixed inference batches; recover interrupted jobs; avoid duplicate authoritative results | Existing classifier and dataset establish a real workload; failure frequency/cost not yet measured |
| Driver (future) | Understand potential locations versus time-sensitive reports | User need and report integration unverified |

**Concrete first-prototype scenario:** The developer submits 20 readable images from one highway region using model `M1`. Image `IMG-017` is processed and its result committed, but its worker stops before acknowledging the queue message. Another worker receives the message and finds the saved result. The developer sees **one** authoritative `IMG-017/M1` prediction and an attempt history showing a retry. An unreadable `IMG-018` is marked `failed` with a reason rather than incorrectly shown as completed.

**Why investigate distributed processing:** Multiple workers might reduce batch completion time and let one worker continue after another fails, but queue overhead and model memory use could erase the benefit. The design must compare outcomes against a single-worker baseline rather than treat “uses two workers” as proof of improvement. The work distributed here is **image inference**, not model training.

**Evidence and limitations:** The existing highway-image model and labeled images supply the inference workload. RabbitMQ documents manual acknowledgments and redelivery of unacknowledged messages; this does not establish this project's performance. The precise image source/API used to collect the original dataset must be verified against project records before asserting provenance. WzSabre is a possible later report source; its integration interface and freshness rules are unverified.

**This semester's bounded contribution:** Implement and assess a local batch-inference pipeline for one fixed region: producer, one- and two-worker configurations, durable queue, persistent result/status storage, inspection CLI, and one worker-process crash test. Compare the same workload under both configurations.

**Semester II initial scope:** Deliver a usable **result viewer for one highway region**, showing image identifiers, predictions, statuses, and errors. Consider a driver map or external reports only after validating the viewer and documenting source interfaces, freshness, and user need; those are not committed Semester II deliverables.

**Out of scope for this prototype:** Nationwide coverage, live WzSabre integration, full navigation, new model training, and recovery from broker/database/whole-machine failure. Predictions do not establish actual officer presence.

**Navigation:** [Requirements](#2-system-specification) · [Decisions](#3-selected-solution-and-decision-records) · [Architecture](#4-initial-architecture) · [Operation](#5-components-and-critical-interface) · [Experiment](#9-smallest-implementation-path-and-feasibility-experiment) · [Feedback](#12-revision-history-feedback-response-and-references)

## 2 System specification

**Scope of this specification:** These requirements apply to this semester's fixed-batch image-processing experiment, not the full driver-facing application planned for Semester II. The existing highway-image model supplies predictions; the experiment evaluates job processing and recovery rather than model accuracy.

### Functional requirements

| ID | Requirement | Concrete acceptance check |
|---|---|---|
| FR-1 | The system must accept a fixed batch of highway images and identify each image and model version. | Submit a test batch of 10 valid images; verify that all 10 appear in the processing record with their image identifiers and model version. |
| FR-2 | The system must run the existing prediction model on each valid image in the batch. | Process a batch and verify that every completed image has a prediction associated with its image identifier and model version. |
| FR-3 | The system must support a configurable one-worker baseline and two-worker candidate. | Run the identical batch and model in both modes; record completion time, successful/failed/missing counts, and per-worker assignments. |
| FR-4 | The queued configuration must recover a job when a worker stops before acknowledgment, including after a successful database commit. | Commit IMG-017/M1, stop its worker before acknowledgment, and verify redelivery, a logged retry, one final authoritative result, and completion by the surviving worker. |
| FR-5 | The system must make saved results and processing status available for inspection. | After processing, inspect the result view or records and identify completed, pending, or failed images and their saved predictions. |

### Correctness and quality requirements

| ID | Rule or target | Concrete acceptance check |
|---|---|---|
| CR-1 | For each image identifier and model version, the system must retain **at most one authoritative stored prediction**, even if processing is attempted more than once. | Save IMG-017/M1, simulate loss of its acknowledgment, redeliver it, and verify exactly one authoritative result plus a visible second attempt. |
| QT-1 | **Proposed:** Complete at least 19 of the same 20 valid images within 120 seconds using two workers, without failures; compare elapsed time and completeness against one worker. | Record image IDs, source/format, resolution, model checkpoint/version, preprocessing, CPU/GPU, RAM, runtime, and whether weights are loaded once per worker; run the identical 20 valid images with one and two workers and compare time, completion rate, and errors. |
| QT-2 | **Proposed:** After one worker crashes, complete its interrupted image within 60 seconds while the other worker remains available. | Kill one worker during processing, measure time until the interrupted image completes, and report the observed recovery time. |

These targets are preliminary and may need adjustment after measuring the single-worker baseline and the existing model's inference time. The targets are not current results or real-time guarantees.

### Assumptions and constraints

- **Assumptions:** The existing model can run inference on the selected images; the test images have stable identifiers; the two workers can access the same image inputs and saved results; a worker failure can be simulated by stopping one worker process.
- **Constraints:** Use a fixed image batch from one highway area and the existing model; limit the experiment to two workers and one simulated worker crash. A simple result view is sufficient. Live WzSabre integration, new model training, and recovery from broker, database, or whole-machine failures are outside this semester's experiment.
- **Unresolved:** Exact workload file list/checksums, model checkpoint identifier, preprocessing settings, machine specifications, retry/dead-letter implementation, and real timing results must be recorded before the full benchmark. Future map demand and report interfaces remain separate questions.

### Example outcomes

**Success:** `IMG-001/M1` is readable, inference succeeds, and one `completed` prediction is stored. The operator can inspect the prediction and completion time. Example labels are illustrative, not a measured model output.

**Saved result, lost acknowledgment (CR-1, FR-4):** Worker 1 commits `IMG-017/M1` but stops before acknowledging. RabbitMQ redelivers the job. Worker 2 observes the existing authoritative row, records the retry attempt, and acknowledges without overwriting it. Final state: exactly one authoritative prediction and at least two visible delivery/attempt records. Actual broker behavior remains to be verified.

**Invalid input (FR-5):** `IMG-018/M1` points to an unreadable/corrupt image. The producer rejects it if detectable at submission; otherwise the worker records `failed` with a concrete reason such as `IMAGE_DECODE_ERROR`, and no prediction is stored. The message is acknowledged only after the terminal failure is committed; it is not retried indefinitely. See Sections 7–8 for the proposed failure policy.

## 3 Selected solution and decision records

**Selected solution: Approach B, a RabbitMQ work queue with two model workers and one shared persistent result store.** Approach A, a sequential single-worker pipeline, remains the baseline. Both reuse the existing highway-image model and fixed image batch. Approach B directly addresses [FR-3](#functional-requirements) and creates a testable recovery mechanism for [FR-4](#functional-requirements); it adds broker and concurrency complexity. The selection is provisional until measured against [QT-1 and QT-2](#correctness-and-quality-requirements).

| Criterion | A: sequential baseline | B: queue + two workers (selected) |
|---|---|---|
| Inference | One process handles images in order | Two processes consume jobs independently |
| Worker crash | Restart/resume logic must be added | Unacknowledged delivery can be reassigned |
| Duplicate protection | Unique database key | Same unique key is essential for retries |
| Operational cost | Smallest setup | Broker, workers, database, monitoring |
| Evidence needed | Baseline elapsed time | Throughput and actual kill-worker recovery |

### Decision record DR-1 — Processing topology (November 22, 2026)

- **Context:** The same fixed inference batch must be measurable with one and two workers, and queued work must survive one worker-process crash (FR-2–FR-4).
- **Options:** A single sequential worker; or RabbitMQ with two independent consumers.
- **Choice:** RabbitMQ and two consumers, compared with a sequential baseline.
- **Reasons:** Explicit work distribution, manual acknowledgments, and redelivery of unacknowledged jobs support the required experiment. Two workers also allow one to continue after the other exits; whether this improves actual completion and recovery is unverified.
- **Consequences:** Need broker setup, durable queue/messages, idempotent storage, worker logs, and failure tests. Queueing does not guarantee faster processing or a 60-second recovery.
- **Reconsider if:** Two-worker throughput is consistently worse for the batch, worker recovery fails the proposed threshold, or deployment complexity outweighs the benefit. Retain the baseline even if B is rejected.

### Decision record DR-2 — Authoritative result storage (November 22, 2026)

- **Context:** RabbitMQ may redeliver a job after a worker crashes, including after the database commit but before acknowledgment (CR-1).
- **Options:** Rely on queue acknowledgments alone; or enforce a unique `(image_id, model_version)` database key and use conflict-safe writes.
- **Choice:** Shared PostgreSQL result table with a composite unique key; commit before acknowledging the message.
- **Reasons:** The database, not the queue, must decide whether an authoritative prediction already exists. A retry should not create a second authoritative row.
- **Consequences:** Inference may execute more than once; this is **at-least-once processing with idempotent authoritative storage**, not exactly-once execution. Status and failed-attempt tracking need separate handling.
- **Reconsider if:** Model versions cannot be uniquely identified, results need intentional revisions, or concurrency tests reveal incorrect status transitions. In that case, introduce a revision/attempt schema while preserving one authoritative result per key.

## 4 Initial architecture

**Implementation reconciliation:** The implemented slice uses a local SQLite job table instead of RabbitMQ/PostgreSQL, two Python processes and a synthetic inference function. The diagrams below describe the target architecture, not the running prototype.

![Local prototype: operator launches workers, workers claim jobs and save results in SQLite, supervisor resets claims after exit.](assets/local-workflow.svg)

Figure 1. Implemented local synthetic workflow; no broker or real inference.

### Context view

The **pipeline developer / batch operator (primary user)** submits a fixed set of local highway image references and inspects status/results. The system runs the existing ML classifier and persists predictions. **WzSabre** and a possible driver-facing map are deferred, unvalidated integrations, not dependencies of the prototype or the initial Semester II result viewer.

```mermaid
flowchart LR
  O[Batch operator] -->|Submit fixed batch| S[Image processing system]
  S -->|Status and predictions| O
  M[Existing highway model and images] -->|Reused local assets| S
  W[External reports - deferred] -.-> F[Possible driver map - later]
  S -.->|Predictions - later| F
```

### Running-parts / container view

```mermaid
flowchart TB
  O[Operator / CLI] -->|submit: image_id, model_version, path| P[Batch producer / validator]
  P -->|durable job messages| Q[(RabbitMQ durable queue)]
  Q -->|deliver job| W1[Worker 1 / Python model inference]
  Q -->|deliver job| W2[Worker 2 / Python model inference]
  W1 -->|transaction: result + status| D[(PostgreSQL shared state)]
  W2 -->|transaction: result + status| D
  W1 -->|ack only after commit| Q
  W2 -->|ack only after commit| Q
  O -->|query statuses| R[Result inspection CLI]
  R -->|read| D
  I[(Shared fixed image files + model weights)] -->|read| W1
  I -->|read| W2
```

**Responsibilities and deployment:** The producer validates identifiers and accessible file paths, creates pending records, and publishes jobs. RabbitMQ stores/delivers pending messages; each worker loads the **reused** existing model, reads the image, performs inference, and writes to PostgreSQL. The database stores image ID, model version, processing status, prediction, timestamps, and attempt/error metadata (final schema still under design). The inspection CLI reads saved state. For the initial experiment, the producer, RabbitMQ, PostgreSQL, and two Python worker **processes run on one development computer** (separate processes/containers as needed); this tests worker-process failure, not machine-level availability. Both workers must access the same local image files and weights. The target producer, real model adapter, PostgreSQL schema, and CLI are **planned**; RabbitMQ, PostgreSQL, and trained model are **reused**. A synthetic delay or forced worker termination may be **simulated** for a reproducible crash test, but any simulation must be labeled and real model inference must be tested separately.

**Communication and recovery:** Publish persistent messages to a durable queue; workers use manual acknowledgment and prefetch of one. A worker writes and commits a result before `basic_ack`. If a process dies before acknowledgment, RabbitMQ can redeliver its unacknowledged message to the surviving consumer. On retry, the database unique key prevents another authoritative row. If the DB is unavailable, do not acknowledge; record/observe the failure and stop the consumer and restart after database restoration. RabbitMQ alone does not track application-level completion status.

## 5 Components and critical interface

**Implementation reconciliation:** The implemented interfaces are init, worker, recover and snapshot in [pipeline.py](pipeline.py). The harness prints inspection output; no standalone CLI or real model adapter exists. The table below describes target interfaces.

| Component | Responsibility | Input / output | Saved state / location |
|---|---|---|---|
| Batch producer | Validate fixed batch; register jobs; publish messages | Image IDs, version, paths → accepted/rejected | Pending jobs in PostgreSQL; local CLI |
| RabbitMQ broker | Hold and deliver jobs; redeliver unacknowledged jobs | Durable job messages → worker deliveries | Queue messages; local service/container |
| Worker 1 / Worker 2 | Read image, run model, commit result, acknowledge | Job → prediction or failure | Reads shared files; writes PostgreSQL; local Python processes |
| Existing model adapter | Load weights, normalize image, produce labels | Image → shoulder/gore-area/viable predictions | Reused weights, in worker memory |
| PostgreSQL store | Enforce uniqueness, retain result/status | Insert/upsert/query → records | Persistent tables; local service/container |
| Inspection CLI | Show pending/completed/failed work | Batch ID → statuses/results | Read-only database access; local process |

### Critical operation: `process_image_job` — FR-2, FR-4, CR-1

**Input (queue message, proposed JSON):**

```json
{"batch_id":"batch-001","image_id":"highway-001","model_version":"v1","image_path":"images/highway-001.jpg"}
```

**Preconditions:** Registered identifiers and model `v1` available; path must match registered metadata. Readability is checked during processing. The producer has registered the job. Message delivery can occur more than once.

**Processing contract:** (1) Consumer receives message without auto-ack. (2) Register an attempt and check whether an authoritative result already exists for `(image_id, model_version)`; if yes, acknowledge without replacing it. (3) Otherwise read the image and run the existing model. (4) Within a database transaction, insert one authoritative prediction with the composite unique key and mark completion; if a concurrent insert already won, preserve the existing result. (5) Commit, then acknowledge. The database is the authority for completion, not a worker's memory.

**Successful output (persisted record, illustrative prediction only):**

```json
{"image_id":"highway-001","model_version":"v1","status":"completed","prediction":{"shoulder":true,"gore_area":false,"viable":true}}
```

**Return / observation:** The consumer acknowledges the message; the inspection CLI reports `completed` and the stored prediction. A duplicate delivery returns the already stored result and does not add another authoritative record.

**Unsuccessful example:** Worker 1 receives `highway-001`, then is killed before commit/ack. Its delivery remains unacknowledged and is eligible for redelivery; Worker 2 may run inference and commit. If it succeeds, exactly one authoritative row exists. If the image is missing or cannot be decoded, the operation records a terminal `failed` status and a reason, without a prediction. Acknowledgment occurs after the failure record is committed; an unrecordable failure must not be silently acknowledged. Retry/dead-letter policy is specified in Sections 7–8; implementation remains pending.

| Error / condition | Expected handling | Open detail |
|---|---|---|
| Malformed job / missing or corrupt image | Reject at submission if detectable; otherwise persist terminal failed status with error code and no prediction | Proposed codes: INVALID_JOB, FILE_NOT_FOUND, IMAGE_DECODE_ERROR; Malformed envelopes routed to dead-letter queue (proposed) |
| Model inference exception | Do not save a completed prediction; log failure | Three attempts; brief delay before requeue (proposed) |
| Database unavailable | Do not acknowledge before commit; retry later | Stop consumer; operator restores DB and restarts |
| Crash after commit, before ack | Redelivery sees existing key and acknowledges | Verify with integration test |
| Duplicate simultaneous attempts | Unique key allows only one authoritative row | PostgreSQL concurrency test pending |

**Earlier schema sketch (superseded by Section 6):** `jobs(batch_id, image_id, model_version, image_path, status, attempt_count, last_error, updated_at)`, `attempts(job_id, delivery_number, worker_id, started_at, outcome, error_code)`, and `results(image_id, model_version, prediction_json, completed_at, UNIQUE(image_id, model_version))`. Exact DDL remains to be implemented; Sections 6–7 define transitions and transaction boundaries. The uniqueness scope intentionally spans batches; image IDs must be stable for the underlying image content (e.g., a dataset ID plus content checksum), and model versions must identify immutable weights and preprocessing. Changing that scope requires updating CR-1.

## 6 Data design

**Implementation reconciliation:** The implemented SQLite schema has jobs(id,state,owner,error), results(id,model,prediction) with a composite primary key, and attempts(id,worker,outcome). Each run uses a fresh database. Full batch metadata, foreign keys and immutable image/model hashes are not implemented. The following is the target schema.

All records below are proposed PostgreSQL records unless otherwise stated. Sample values are illustrative, not measured predictions.

| Record / owner | Fields (type and example) | Key / relationship |
|---|---|---|
| Batch / producer | batch_id text `batch-001`, created_at timestamptz, manifest_hash text | PK batch_id |
| Image / producer | image_id text `IMG-017`, path text `images/017.jpg`, sha256 text | PK image_id; immutable content identity |
| Model / operator | model_version text `M1`, weights_hash text, preprocessing_hash text | PK model_version; immutable configuration |
| Job / producer and workers | batch_id, image_id, model_version, status text `pending`, last_error nullable text, updated_at timestamptz | Composite PK (batch_id,image_id,model_version); FKs to batch, image, model |
| Attempt / worker | attempt_id UUID, job key, worker_id text `W1`, started_at, ended_at nullable, outcome text `started`, error_code nullable | PK attempt_id; FK to job; many attempts per job |
| Result / worker | image_id, model_version, prediction_json jsonb `{"shoulder":true,"gore_area":false,"viable":true}`, completed_at timestamptz | Composite PK (image_id,model_version); FKs to image and model |

Images and weights persist as read-only local files; PostgreSQL persists metadata, jobs, attempts and results. RabbitMQ persists job messages until acknowledged. The inspection CLI is read-only. The producer registers the batch and jobs before publishing, uses publisher confirms, and can republish pending jobs after an interrupted submission. Duplicate publication is permitted.

**Rules:** CR-1 is enforced across batches by the result primary key. Never overwrite a result on retry. A changed image or model configuration requires a new identity. Jobs transition from pending to processing to completed or failed; processing can be retried. A completed job cannot be downgraded. A failed job is terminal for that batch; an explicit new batch may retry it. A completed job must reference an existing result; a failed job need not have one (another batch may independently succeed). Attempt rows are append-only except for their outcome and end time; an unfinished attempt is not proof of a live worker. Attempt count is derived from rows, not independently incremented. All timestamps use UTC. See [T2 and T3](#10-test-plan).

## 7 Algorithm and sequences

**Implementation reconciliation:** The implemented worker claims a pending job in a SQLite transaction, checks for a saved result, simulates inference, commits the result and then marks the job completed as a simulated acknowledgment. The supervisor resets claims after confirmed worker exit. Unlike the target algorithm, completion and result commit are separate; bounded retries and real image validation are not implemented; a synthetic invalid-input flag is handled. The sequences below are target behavior.

### Critical operation: process_image_job

```text
receive message (manual acknowledgment)
validate message against registered job and immutable metadata
if invalid envelope: reject to dead-letter queue; stop
transaction:
    lock job row
    insert attempt with unique attempt_id
    if job is terminal:
        mark attempt terminal_replay (or reused if completed)
    else if result exists:
        mark job completed; mark attempt reused
    else if prior attempt count >= 3:
        mark job failed (RETRY_LIMIT); mark attempt exhausted
    else:
        mark job processing
commit
if terminal outcome: acknowledge; stop

try:
    read and verify image; run model outside transaction
    validate prediction fields
    transaction:
        lock job row
        if job is not terminal:
            INSERT result ON CONFLICT (image_id, model_version) DO NOTHING
            read authoritative result; mark job completed
        mark attempt saved, reused or terminal_replay as appropriate
    commit
    acknowledge
on missing/corrupt image or invalid prediction:
    transaction: lock job; check existing result first
        if result exists and job not terminal: mark job completed
        else if job not terminal: mark job failed with error code
        finish attempt
    commit; acknowledge
on transient inference error:
    transaction: lock job; check existing result and terminal status
        if result exists and job not terminal: mark completed
        else if job not terminal and attempt count >= 3: mark failed
        else if job not terminal: mark pending
        finish attempt with error
    commit
    if terminal: acknowledge
    else: wait briefly; negatively acknowledge and requeue
on database error or uncertain commit:
    do not acknowledge; close consumer connection and stop worker
    operator restores database and restarts worker
```

The three-attempt limit is a proposed per-job policy, including interrupted attempts; terminal replays do not rerun inference. Database outages pause processing rather than cause an infinite rapid retry loop. The database exception handler applies to every transaction above. A failed terminal job is not reopened by a late inference attempt; an existing authoritative result may be reused by a subsequent delivery. The job lock serializes status changes for the same job; the result primary key protects concurrent inserts even across different batches. Inference is deliberately outside the lock. Two workers can compute the same prediction, but only the winning committed row is authoritative. Acknowledgment is always after durable terminal state. This is not exactly-once inference.

### Normal sequence (FR-2, FR-5; T1)

```mermaid
sequenceDiagram
    participant Q as RabbitMQ
    participant W as Worker 1
    participant D as PostgreSQL
    participant O as Operator CLI
    Q->>W: Deliver IMG-017/M1
    W->>D: Register attempt and check result
    W->>W: Read image and infer
    W->>D: Insert result and complete job atomically
    D-->>W: Commit succeeds
    W->>Q: Acknowledge
    O->>D: Inspect batch
    D-->>O: Completed and prediction
```

### Interrupted sequence (FR-4, CR-1; T3)

```mermaid
sequenceDiagram
    participant Q as RabbitMQ
    participant A as Worker 1
    participant D as PostgreSQL
    participant B as Worker 2
    Q->>A: Deliver IMG-017/M1
    A->>D: Register attempt
    A->>A: Infer
    A->>D: Commit result and completed status
    Note over A: Process killed before acknowledgment
    Q->>B: Redeliver unacknowledged job
    B->>D: Register retry and read existing result
    D-->>B: Existing authoritative prediction
    B->>D: Commit reused attempt
    B->>Q: Acknowledge
```

## 8 Adverse scenarios and misuse

**Implementation reconciliation:** A1, A2 and a synthetic invalid-input variant of A3 are exercised in the local simulation: W1 exits after result commit, the supervisor resets its claim, and W2 starts and reuses the result. Actual broker redelivery, a continuously available W2, real image decoding and other adverse cases remain untested.

| Scenario | What remains saved | Caller observation | Recovery / response |
|---|---|---|---|
| A1: Worker killed before result commit | Job and started attempt; no new result | Processing until redelivery | Surviving worker retries; T4 |
| A2: Worker killed after commit, before ack | Result, completed job and first attempt | Completed; later retry appears | Reuse result, log retry, acknowledge; T3 (selected demonstration) |
| A3: Corrupt or missing image | Job, attempt and terminal error; no new prediction | Failed with FILE_NOT_FOUND or IMAGE_DECODE_ERROR | Acknowledge after failure commit; repair input and submit new batch; T5 |
| A4: Database unavailable | Last committed state only | Inspection unavailable or stale until restored | Stop consumer without ack; restore DB and restart; outside crash benchmark |
| M1: Submit same job repeatedly | One job per batch/key and one authoritative result | Existing status/result | Idempotent registration and conflict-safe result write; T2 |
| M2: Reuse image ID for changed content or supply an arbitrary path | Existing registered metadata unchanged | Submission rejected | Verify checksum and restrict paths to approved dataset root; reject mismatched metadata |

Malformed envelopes that cannot be linked to a registered job go to a configured dead-letter queue; they must not create invented job records. Operator inspects that queue separately. The proposed integration demonstration uses a controlled post-commit/pre-ack pause and kills Worker 1 while Worker 2 is available. Local deliberate process exits are observed; the target broker crash test is not yet executed.

## 9 Smallest implementation path and feasibility experiment

### Working local vertical slice — December 14

Run `python pipeline.py test` from the repository root. The harness registers jobs in SQLite, launches worker processes, stores synthetic predictions, marks jobs completed and prints persisted state. See [README](README.md), [implementation](pipeline.py) and [local CI output](evidence/ci-local.txt).

| Part | Status |
|---|---|
| Job registration, process workers, result uniqueness, inspection snapshots | Implemented and locally tested |
| Python multiprocessing and SQLite | Reused standard-library components |
| Inference and acknowledgment | Simulated: deterministic synthetic output after 20 ms sleep; completion flag substitutes for ack |
| Crash recovery | Actual deliberate process exit; supervisor resets claim and starts replacement worker |
| RabbitMQ, PostgreSQL, trained model, real images | Not implemented; services and model assets unavailable in this environment |
| Hosted CI | Bitbucket configuration supplied; remote execution blocked by lack of repository access |
| Real validation, retry limits, dead-letter queue, durable restart CLI | Incomplete; synthetic invalid flag handled |

Local CI-equivalent check: `sh ci.sh` compiled the source and ran four local tests, exit 0. [Raw output](evidence/ci-local.txt), [source revision hashes](evidence/revision.txt), [Bitbucket configuration](bitbucket-pipelines.yml). No hosted CI run or Git commit is claimed.

The earlier November 22 FE-1 SQLite uniqueness experiment reported a duplicate insert rejection and final count of one. The new prototype exercises conflict-safe storage and saved-result reuse but does not establish PostgreSQL concurrent-write behavior.

## 10 Test plan and execution results

Observed December 14 on the reconstructed local harness. [Raw CI output](evidence/ci-local.txt) and [source hashes](evidence/revision.txt) identify the tested revision. No Git revision or hosted CI result is available.

| Test | Expected | Observed / status |
|---|---|---|
| T1 normal | 10 completed jobs, 10 unique results | Passed locally: 10/10; synthetic inference only |
| T2 concurrent duplicate inserts | One authoritative result across batches | Deferred: PostgreSQL integration not available |
| T3 post-commit exit | One unchanged result, two attempts, completed job | Passed locally: exit 17; W1 saved, W2 reused; recovery interval 0.018055 s |
| T4 pre-commit exit | No result before recovery; one afterward | Passed locally: exit 16; W1 started, W2 saved; recovery interval 0.033217 s |
| T5 invalid input | Failed job without prediction; other jobs complete | Passed for injected invalid flag: one failed, two completed, two results; real corrupt-image decoding untested |
| T6 benchmark | Compare identical workloads | Passed synthetic comparison below; real workload blocked |

T3/T4 start W2 only after W1 exits and the supervisor resets its claim. These intervals measure local reset-to-replacement completion, not RabbitMQ redelivery or recovery with a continuously available consumer. FR-4 and QT-2 remain open.

### T6 — measured synthetic benchmark

20 synthetic jobs per run, 20 ms sleep per job, fresh SQLite database, three alternating runs per worker count. Wall-clock time includes setup, startup and inspection. The one-worker mode is the local baseline, not the real-model sequential baseline.

| Workers | Run 1 (s) | Run 2 (s) | Run 3 (s) | Median (s) |
|---|---:|---:|---:|---:|
| 1 | 0.610915 | 0.583025 | 0.694563 | 0.610915 |
| 2 | 0.297466 | 0.308137 | 0.333287 | 0.308137 |

Observed speedup: 1.98x; all six runs completed 20/20 with no failed or missing jobs. Python 3.13.5, Linux x86-64, five reported CPUs, SQLite 3.46.1. [Raw benchmark](evidence/benchmark.txt). Sleep overlaps readily; these results do not establish real CPU inference throughput. QT-1 remains open. Repeat with actual manifest, model hashes, preprocessing, RAM/CPU and sequential versus queued modes.

## 11 Risks and maintenance

### Startup and recovery

From the repository root run `python pipeline.py test`, `python pipeline.py benchmark`, and `sh ci.sh`. See [README](README.md). The local supervisor confirms worker exit before resetting its claimed job; a replacement worker checks the saved result before inference. For a hung run, stop the harness and rerun with fresh state; persistent restart recovery is not implemented. For the target deployment, start PostgreSQL and RabbitMQ, initialize schema and queue, verify shared image/model paths, start consumers, then submit the manifest. If a worker fails, inspect unacknowledged messages and attempts; restore dependencies before restarting consumers. These target startup steps are not yet executable commands.

| Risk | Mitigation / maintenance |
|---|---|
| Duplicate or overlapping deliveries | Preserve composite key and conflict-safe writes; rerun T2/T3 after schema or broker changes |
| CPU/RAM contention from two model copies | Measure resource usage and throughput; retain one-worker mode |
| Image or model identity drift | Version immutable weights/preprocessing; validate checksums; maintain manifest |
| Stalled jobs or repeated failures | Inspect unfinished attempts and dead-letter queue; document restart procedure and retry limits |
| Database/broker/host failure | Back up persistent data and configuration; full outage recovery is outside prototype scope |
| Model prediction errors | Keep model quality evaluation separate from pipeline correctness; do not treat predictions as verified officer presence |

Maintain pinned dependency versions, schema migrations, structured logs, and a reproducible test manifest. Review attempt history and storage growth; define retention before long-running deployment. Keep credentials outside source control.

### Diagnosis and likely future change

Inspect the CI output for assertion failures, worker exit codes, job states, saved results and attempt outcomes. A claimed job with a saved result indicates a possible post-commit interruption; a claimed job without a result requires recomputation. Only reset a claim after confirming its owner exited. Local temporary databases are discarded after each run; do not treat rerunning as durable recovery. For the proposed deployment, inspect broker unacknowledged counts, database connectivity and worker logs before restarting; preserve committed rows.

A likely Semester II change is adding a read-only result viewer with filtering by batch and status. The viewer adds a UI and query API, while workers and broker remain unchanged. The API returns job identity, status, prediction and error; batch/job relationships and indexes support filtering. Add tests for empty batches, failed jobs, pagination, and consistent results during retries. Do not expose arbitrary filesystem paths or credentials.

### Semester II milestones (proposed; owner: project developer)

| Milestone | Dependency | Completion criteria |
|---|---|---|
| 1. Reproducible workload | Access to model and images | Fixed manifest, hashes, preprocessing and documented provenance |
| 2. Real inference adapter | 1 | Valid images produce expected schema; corrupt images fail explicitly |
| 3. Broker and database integration | 2 | T2–T5 pass with actual services; bounded retries and dead-letter handling demonstrated |
| 4. Benchmark and CI | 3 | Real sequential and queued runs recorded; hosted CI passes at identified revision; QT targets assessed |
| 5. One-region viewer | 3 | Operator can filter and inspect completed, failed and pending jobs; viewer tests pass |
| 6. Handoff | 4, 5 | Startup/recovery guide reproduced and limitations documented |

Responsible design: verify image licensing and retention, restrict access to local assets, avoid exposing personal information, and distinguish predicted road features from actual officer presence. A future driver-facing feature requires separate safety and user-need evaluation; it must not encourage unsafe driving. The developer owns these checks before expanding scope.

## 12 Revision history, feedback response, and references

| Revision date | Change | Reason / affected sections |
|---|---|---|
| November 6, 2026 | Initial problem and scope | Assignment 1; Section 1 |
| November 13, 2026 | Testable requirements and baseline comparison | Assignment 2; Sections 2–3 |
| November 22, 2026 | Selected queue architecture, added two decision records, diagrams, components, interface, and feasibility evidence | Assignment 3; Sections 3–5 and 9 |
| November 23, 2026 | Re-centered primary user, revised tests and failure outcomes, incorporated instructor feedback | Sections 1–5, 9, 12 |

| November 29, 2026 | Added data design, algorithm, failure handling, tests and maintenance plan | Sections 5–12 |

| December 7, 2026 | Local prototype, tests, benchmark, startup/recovery instructions | Sections 4–11; feedback record unchanged |

| December 14, 2026 | Reconstructed harness, added adverse tests, reran benchmark, added diagram and Semester II milestones | Sections 4–12; final reconciliation |

### Feedback and response record

The following items are from actual instructor feedback on the previous assignments, supplied November 23, 2026. These are not fabricated peer comments.

| Source | Feedback received | Substantive response | Sections | Status |
|---|---|---|---|---|
| Instructor, earlier review | Driver map scenario did not match the worker-crash experiment; identify the first stakeholder and reduce Semester II scope | Made the pipeline developer the primary user and made a one-region result viewer the initial Semester II goal; driver map and external reports deferred | 1, 4, 9 | Revised; developer impact still needs measurement |
| Instructor, requirements review | CR-1 omitted the saved-result/lost-acknowledgment case; invalid images had no terminal outcomes | Added IMG-017/M1 commit-before-crash retry and IMG-018/M1 corrupt-image failure examples; expanded FR-4/CR-1 and interface errors | 2, 5, 9 | Local saved-result and invalid-flag tests passed; RabbitMQ and actual decoding pending |
| Instructor, requirements review | Two-worker requirement favored the candidate by construction; timing lacked workload/environment details | Reframed FR-3 as one-versus-two comparison on the same 20 images; identified model, input, and hardware measurements to record | 2, 3, 9 | Synthetic timing measured; real workload timing blocked |
| Instructor, presentation review | Clarify inference versus training and do not use personal speed-limit views as user evidence | Explicitly scoped distributed work to inference and separated unverified driver demand from the first user | 1, 4 | Revised |
| Instructor, document review | Missing workflow asset and incorrect filename | Removed dependency on missing workflow PNG; architecture diagrams are embedded as Mermaid. Submit exact `DESIGN.md` | 1, 4, 12 | Embedded SVG added; remote rendering/access unverified |

**November 29 follow-up:** The lost-ack feedback is now traced through Sections 6–8 and T3; invalid-image feedback through A3/T5; fair comparison through T6. These are design revisions, not completed integration tests.

**December 14 response:** Added T4 and synthetic T5, refreshed T1/T3/T6 evidence, and added the local diagram. No feedback was declined; integration-dependent responses remain partial.

**Unresolved:** Real worker redelivery, PostgreSQL concurrent-write behavior, real-model timing results, stable dataset/model provenance, and bounded retry/dead-letter implementation are not yet verified. The earlier oral peer-review score was 0/10; this written revision does not claim that review was completed. Mermaid diagrams are embedded; if Bitbucket does not render them, export and commit PNG/SVG versions before submission.

**Assistance and reuse:** ChatGPT helped revise the design, create diagrams, reconstruct the local harness and execute the local tests and benchmark. The project reuses the author's existing highway-image model and dataset. This file is an edited deliverable, **not evidence of a Git commit**.

### References

1. WzSabre. [Plugin homepage](https://wzsabre.rocks/). Describes the proposed future crowdsourced report source; integration not verified.
2. RabbitMQ. [Work Queues — Python tutorial](https://www.rabbitmq.com/tutorials/tutorial-two-python). Manual acknowledgments and worker distribution.
3. RabbitMQ. [Publisher confirms and consumer acknowledgements](https://www.rabbitmq.com/docs/confirms). Delivery and acknowledgment behavior.
4. PostgreSQL. [Unique constraints](https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-UNIQUE-CONSTRAINTS). Planned database correctness mechanism.
5. SQLite. [UPSERT](https://www.sqlite.org/lang_upsert.html). FE-1 conflict-safe insert behavior.
6. CSC 59866. [Design document template](https://bitbucket.org/ccny_kbrown6/csc59866_fall2026/src/main/design_document/DESIGN_DOCUMENT_TEMPLATE.md). Course document structure.

**Diagram note:** Figure 1 is a bundled SVG; target architecture and sequence diagrams are embedded Mermaid source. Remote Bitbucket rendering and access were not verified.
