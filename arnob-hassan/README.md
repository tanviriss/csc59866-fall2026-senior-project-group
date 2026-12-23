# Highway inference pipeline — local feasibility prototype

Requires Python 3.13 (standard library only). From the repository root:

```sh
python pipeline.py test
python pipeline.py benchmark
sh ci.sh
```

The test creates temporary SQLite databases, submits synthetic jobs, starts worker processes, and prints stored results and attempts. The benchmark alternates one and two workers on 20 synthetic jobs, three runs each. Each job sleeps 20 ms to simulate inference. No images or model weights are used. Temporary databases are removed after each run; raw snapshots are in `evidence/`.

The adverse test deliberately exits W1 after committing a result but before marking the job completed. The supervisor waits for W1 to exit, resets its claim, and starts W2. W2 reuses the saved result. This is manual/supervisor recovery, not RabbitMQ redelivery or a continuously running surviving worker.

To reproduce CI locally, run `sh ci.sh`. The GitHub Actions workflow is supplied but has not run remotely. For Bitbucket, a pipeline configuration is also supplied; enable Pipelines after committing. The local check is recorded in `evidence/ci-local.txt`. Source hashes are in `evidence/revision.txt`; no Git commit is claimed.

## Recovery and limitations

Do not reset claims belonging to live workers. In this harness the supervisor confirms exit before resetting. If a run hangs, stop the run and rerun with a fresh temporary database; this does not provide production restart/resume. Real model inference, RabbitMQ, PostgreSQL, input validation, bounded retries, dead-letter routing, and persistent operator CLI remain unimplemented. See DESIGN.md for the integration plan.
