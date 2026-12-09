# ADR 0006 — One metered gateway for every model request

**Status:** accepted (2026-12-09)

## Context
COAN pays per token from a prepaid provider account, and the owner's first risk is financial loss through abuse. Before this change:

- Only the résumé review counted its calls, and only against its own run. The assistant, translation, job classification and the weekly reading pipeline were not metered at all. No limit applied to the whole site.
- The site-wide review cap was a `count()` followed by an insert, so two requests could both take the last slot.
- A run's budget counted successful calls. Schema repairs and provider retries were free as far as the budget knew, and a resumed run started again from zero.
- The OpenAI-compatible client had no retries and no timeout tied to the run's deadline.
- Each reviewer re-sent the full résumé and posting in a prompt of its own, so the provider's prefix cache never matched. Each reviewer also scored three times at temperature 0. The first real runs measured 15 requests and about 0.035 per review (in the account's currency), and 19 of 22 repeated scores were identical.

## Decision
**Every request goes through `agent_runtime.gateway.Meter`** (wrapped as `MeteredLLM`). Django code gets clients from `runtime_factory.get_llm(profile, feature=...)` only; agent runs wrap the raw client in a meter of their own.

For each attempt, including schema repairs and retries:
1. **Estimate** an upper bound: prompt tokens from the characters (0.3 tokens per Latin character, 0.6 per CJK character, plus overhead), and `max_tokens` for the output. Price it with the model's price table (`AGENT["PRICES"]`; unknown models get a deliberately high default).
2. **Hold** that amount from the run's budget (requests, tokens, seconds), then **reserve** it from the site-wide governor. If either says no, the request is never sent (`BudgetExceeded`).
3. **Send** with a timeout capped by the run's remaining time. Transient failures (timeouts, 408/409/425/429/5xx) are retried with full-jitter exponential backoff, honouring `Retry-After`. Each retry is another metered attempt. When retries run out, `ModelUnavailable` is raised and shown to the member as "busy, try again in a few minutes".
4. **Settle** with the real usage the provider reports, including prompt-cache hits, which are priced at the cache rate.

**The site-wide governor** (`apps/agent/spend.py`) is one row per day and feature in Postgres (`SpendDay`). A reservation is a single conditional update on the day's total row:

```sql
UPDATE agent_spendday SET reserved_micros = reserved_micros + :x
WHERE day = :today AND feature = '*' AND spent_micros + reserved_micros + :x <= :limit
```

No pair of processes can both pass the limit: the row lock serialises them, and the condition is checked against committed state. Settlement swaps the reservation for the real cost and adds tokens and cache hits to the feature's row. The limit is `LLM_DAILY_SPEND_LIMIT` (default 1.00); at 0 every feature runs offline.

**Atomic daily counters** (`apps/core/quota.py`) replace count-then-insert caps: `INSERT … ON CONFLICT DO NOTHING`, then `UPDATE … SET count = count + 1 WHERE count < :limit`.

**Fewer, cheaper requests for the panel:**
- The panel's long, shared material (system prompt, posting, requirements, redacted résumé) is one prefix, identical for the gap analysis, all four reviewers and the chair. Each role's instructions come after it.
- One 8-token warm-up request writes that prefix into DeepSeek's disk cache before the reviewers fan out. Cached input costs 2% of the uncached rate.
- Each reviewer scores once. More samples, at temperature 0.7, are an evaluation setting (`CAREER_REVIEWS_SCORING_RUNS`), not a production default.
- The analysis of a job posting on the site is memoised for 7 days, keyed by the prompt's fingerprint, model and posting text. Members' pasted postings are never shared.

## Consequences
- Abuse can cost at most the daily limit plus the estimation error of requests in flight. The estimates are upper bounds, so in practice the cost stays under the limit.
- When the cap is reached, features degrade instead of failing: the assistant answers from the knowledge base with a notice, translation shows the original text, job classification resumes tomorrow, and new reviews are refused with a clear message.
- Every request leaves a usage row: prompt fingerprint, model, tokens, cache hits, cost, repair errors and attempts. That is enough to see where money goes, per feature and per prompt version.
- Measured on 2026-12-09: see `docs/evals/` and docs/AGENT-PLATFORM.md §7.10.

## Alternatives considered
- **Provider-side spend limits.** DeepSeek is prepaid, which already bounds the worst case, but it has no per-day cap and no per-feature view. Topping up a small balance often would turn the owner into the rate limiter.
- **Redis counters (`INCRBY` + Lua).** Fast, but the governor would then depend on the store that also holds the broker and the cache, and evicting a counter under memory pressure would reset spend to zero. One indexed Postgres row per request is well within this site's volume.
- **An LLM gateway service (LiteLLM proxy, Portkey).** These offer budgets, retries and caching as a separate process. That is another service to run and secure inside a 3 GiB budget, for features that are about 400 lines here and are tested with the rest of the code.
