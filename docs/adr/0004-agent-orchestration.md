# ADR 0004 — Agent orchestration as a Postgres-persisted stage machine

**Status:** proposed (2026-11-13; becomes accepted when sprint S3a lands)

## Context
The résumé review panel is the first long-running, multi-agent flow in COAN. One run makes roughly 20–40 model calls over a few minutes, fans out to four independent model reviewers (each scored three times) alongside two code-only reviewers, loops at most twice between rewriting and its gates, and pauses up to three times for the member: to decide whether to continue on a weak fit, to attest skills and supply missing numbers, and to accept or reject each change. Each wait can last minutes or days. The run must survive a worker crash, stream progress to the browser, stay within a cost budget, and work end to end without an API key in CI.

The backend is synchronous Django on gunicorn (3 workers × 8 threads) with Celery (no result backend, 120 s default task limit). `agent_runtime` is a framework-free Python library with its own `LLM` protocol, an offline provider and its own test suite.

## Decision
Implement orchestration ourselves as an explicit stage machine:
- A run is an ordered list of named stages. Each stage produces one pydantic-validated artifact, stored in Postgres (`AgentRunStage`) before the stage counts as complete.
- A Celery task executes stages in order and skips any that already have an artifact, so a retried or restarted task resumes at the first incomplete stage.
- Parallel reviewers run in a thread pool inside one stage.
- Human-in-the-loop is a run status (`awaiting_user`); a second task continues once the member submits decisions.
- Progress is an append-only `AgentRunEvent` log, served over SSE in segments of about 55 seconds with `Last-Event-ID` resume, plus a polling fallback.

The kernel lives in `agent_runtime/harness/` and depends on a small `RunStore` interface, implemented with the Django ORM in `apps/agent` and in memory for tests.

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
