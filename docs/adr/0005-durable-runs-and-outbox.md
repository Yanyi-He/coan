# ADR 0005 — Durable review runs and a transactional outbox

**Status:** accepted (2026-12-09)

## Context
A résumé review runs for 30–60 seconds, makes about eight model requests and costs real money. Before this change it was started with `transaction.on_commit(run_review.delay)` and ran on the shared `celery` queue next to email. Four failure modes were open:

1. **Lost publish.** If Redis was unreachable, or the web process stopped, between the commit and the publish, the review row existed but no message did. Nothing could retry a message that was never sent; a nightly sweep failed the run an hour later.
2. **Lost worker.** A worker that died mid-run left the review `running`. The sweep failed it after 15 minutes, and the member's money was spent for nothing.
3. **Zombie writes.** Nothing stopped a worker that was presumed dead, but was only slow, from writing over a run that had been handed to someone else.
4. **Head-of-line blocking.** Two long reviews could occupy both slots of the shared worker, so password-reset and event emails waited minutes.

Email, assistant reward updates and reviews all used the same `on_commit(...delay)` pattern, so (1) applied to all three.

## Decision
**Transactional outbox** (`apps/core/outbox.py`). `outbox.publish(task, *args)` inserts an `OutboxMessage` row in the caller's transaction. After the commit it is sent at once (the fast path). Anything still pending 15 seconds later is sent by `core.outbox_relay`, a beat task every 30 seconds that locks due rows with `SELECT … FOR UPDATE SKIP LOCKED`, so relays can run side by side. Failed sends back off exponentially (5 s × 2ⁿ, capped at 10 minutes); after 10 attempts a message is marked `dead` and shows on the `coan_outbox_dead` metric. Sent rows are deleted after 7 days. Each message carries the publishing request's id into the task's logs.

Delivery is at least once, so every consumer is idempotent:
- a review is claimed only while it is `queued` (a duplicate message claims nothing);
- an email remembers its outbox id in the cache for 7 days and skips a second delivery;
- an assistant reward is recomputed from all signals, so running it twice changes nothing.

**Fenced, heartbeated runs** (`apps/career/services.py`, `store.py`).
- *Claim:* `QUEUED → RUNNING` under a row lock, incrementing `attempt`. `attempt` is the fencing token.
- *Fenced writes:* every write a worker makes (artifacts, usage, events, the final status) is an `UPDATE … WHERE id = ? AND attempt = ?`. A write that matches no row raises `LeaseLost` and the worker stops. A worker that lost its lease cannot change the run, however late it wakes up.
- *Heartbeat:* a daemon thread updates `heartbeat_at` every 15 seconds while the worker holds the run.
- *Reconciler* (`career.reconcile`, every two minutes):
  - a `running` review whose heartbeat is older than 90 seconds is requeued once, with `attempt` bumped at that moment, if its carried-over budget has room; otherwise it fails with `stalled`;
  - a review `queued` for more than 5 minutes is published again (the claim makes duplicates harmless);
  - after an hour in the queue it fails.
- *Resume from the last stage:* artifacts are checkpointed per stage (ADR 0004). A resumed run skips finished stages and starts from the budget the run had already spent (`Budget.restore`), so a crash can never double a run's cost cap.
- *Own queue:* reviews go to `agents`, served by `worker-agents` (concurrency 2, prefetch 1). Its concurrency is the site-wide cap on reviews running at once.

`acks_late` stays off for reviews. Redelivering a review to a new worker would repeat whatever the dead worker spent on its unfinished stage, and the reconciler already decides the outcome from the database: resume, retry the publish, or fail.

## Consequences
- A broker outage delays tasks instead of losing them. A dead worker costs one stage, not the whole run, and the member gets a result about two minutes later instead of an error.
- Writes are fenced, so the rule for a new stage is simple: write only through the store.
- Cost: one extra insert per published task, one heartbeat `UPDATE` per running review every 15 seconds, and two cheap beat tasks.
- A worker that dies between reserving model spend and settling it leaves that reservation held until the day's spend row rolls over (ADR 0006). The daily cap therefore errs on the safe side.
- Not exactly-once: a stage that was running when its worker died runs again on resume. Stages are pure functions of their inputs, so the only cost is that stage's requests.

## Alternatives considered
- **`acks_late` + `reject_on_worker_lost`.** This recovers lost workers but not lost publishes, and it repeats paid work blindly. Fencing would still be needed.
- **Temporal / a workflow engine.** It provides durable execution properly, but adds a server and a database to run on a 4 GB machine, for one workflow of six stages.
- **Debezium / CDC.** The usual outbox relay at scale. Here it would be a JVM service next to a 3 GiB budget. A polling relay is fine at this volume and can be replaced without touching publishers.
