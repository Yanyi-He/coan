# ADR 0002 — Append-only points ledger with idempotency keys

**Status:** accepted

## Context
Points are awarded from many places (forum, events, mentorship, shop, agent). Signals can fire twice, HTTP requests are retried, and moderators remove content after points were granted.

## Decision
- `PointTransaction` is append-only. Every award carries `idempotency_key = "{rule}:{ref_type}:{ref_id}"` with `UNIQUE(user, idempotency_key)`.
- `PointAccount.balance` is a cached sum guarded by `CHECK (balance >= 0)`; debits use a conditional `UPDATE ... WHERE balance >= n`.
- Awards lock the account row (`SELECT ... FOR UPDATE`) only to enforce daily caps; the uniqueness constraint alone guarantees idempotency.
- Removals create a compensating transaction keyed `reversal:{original_key}`; history is never edited.
- Domain apps publish signals; only the points app knows the rules.

## Consequences
+ Exactly-once accounting under retries; auditable history; rules editable in admin.
− Balance and ledger can diverge only through manual SQL; `manage.py points_reconcile` detects it.
