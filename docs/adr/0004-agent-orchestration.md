# ADR 0004 — Agent orchestration as a Postgres-persisted stage machine

**Status:** accepted (2026-12-26)

## Context
The résumé review panel is the first long-running, multi-agent flow in COAN. Reviewers run in parallel. A member may request tailoring after the review, supply evidence and decide which revisions to accept. Each wait can last minutes or days. The run must survive a worker crash, report progress, stay within a cost budget and work end to end in CI without an API key.

The backend is synchronous Django on gunicorn (3 workers × 8 threads) with Celery (no result backend, 120 s default task limit). `agent_runtime` is a framework-free Python library with its own `LLM` protocol, an offline provider and its own test suite.

## Decision
Implement orchestration ourselves as an explicit stage machine:
- A run is an ordered list of named stages. Each stage produces one pydantic-validated artifact, stored in Postgres (`ResumeReview.artifacts`) before the stage counts as complete.
- A Celery task executes stages in order and skips any that already have an artifact, so a retried or restarted task resumes at the first incomplete stage.
- Parallel reviewers run in a thread pool inside one stage.
- Human-in-the-loop is a run status (`awaiting_user`); a second task continues once the member submits decisions.
- Progress is an ordered `ReviewEvent` log. The browser polls review status every 2.5 seconds.

The kernel lives in `agent_runtime/harness/` and depends on a small `RunStore` interface, implemented with the Django ORM in `apps/career` and in memory for tests.

## Alternatives considered
- **LangGraph with a Postgres checkpointer.** It provides checkpointing, interrupts and fan-out out of the box. We did not adopt it because the pipeline's shape is fixed, so the graph engine adds little; it would sit beside (or replace) the existing `LLM` abstraction, offline provider and tests; and it adds a dependency whose API we would need to track. The concepts are borrowed: checkpoint per stage, interrupt as a status, fan-out as a thread pool.
- **Conversation-style multi-agent frameworks (AutoGen, CrewAI).** Agents talk to each other in free-form turns. That makes cost and control flow hard to bound and results hard to reproduce, which this product cannot accept.
- **A workflow engine (Temporal).** Durable execution is its core strength, but it means another service to run for one pipeline.
- **One long SSE request that runs the pipeline inline**, like the existing `agent/sessions/{id}/ask`. It cannot survive a dropped connection or a pause for user input, and it ties up a gunicorn thread for minutes.

## Consequences
+ Control flow, context and cost are fully visible and testable; the offline path covers the whole pipeline.
+ No new runtime service and no framework dependency; the pattern matches how the rest of the backend handles consistency (Postgres rows, conditional updates, idempotency).
+ The kernel is reusable for the language coach and later agents.
− We own recovery, idempotency and concurrency tests that a framework would have provided.
− If a future agent needs dynamic graphs or heavy branching, revisit this decision; the `Stage` / `RunStore` interfaces are the seam for a migration.
