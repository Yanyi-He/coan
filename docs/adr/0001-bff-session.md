# ADR 0001 — Next.js BFF with server-side token storage

**Status:** accepted

## Context
The Django API issues JWTs. Storing them in `localStorage` exposes them to any XSS; storing them in cookies directly sends them to every route and couples the browser to the token format.

## Decision
Next.js acts as a Backend-for-Frontend. On login it calls Django, stores `{access, refresh, user}` in Redis under a random 256-bit session id, and sets only `coan_sid` (HttpOnly, Secure, SameSite=Lax) on the browser. All browser calls go to same-origin `/api/bff/*`, which attaches the bearer token server-side and refreshes it transparently (with a Redis lock so parallel requests refresh once).

## Consequences
+ Tokens never reach JavaScript; rotation is invisible to the client.
+ One place to aggregate calls (home page, dashboard).
− Redis becomes a dependency of the web tier; sessions are lost if Redis is flushed (users log in again).
