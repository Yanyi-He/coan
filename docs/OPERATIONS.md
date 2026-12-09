# Operations

How COAN is watched and kept running on one server: the service levels, the signals behind them, the alerts, measured capacity, how to scale, and what to do when something breaks. Installing, releasing, rolling back and the rehearsal are in [DEPLOY.md](DEPLOY.md).

## Service levels

| Promise | Objective | Measured by |
| --- | --- | --- |
| The site answers | 99.5% of minutes in a month (about 3.6 hours down) | An external check on `/healthz` every minute |
| API requests succeed | Under 1% of requests answer 5xx over 30 days | `coan_http_request_duration_seconds{status="5xx"}` |
| API requests are quick | p95 under 300 ms, streams excluded | The same histogram |
| Background tasks start | No task waits more than 5 minutes to reach the broker | `coan_outbox_oldest_pending_seconds` |
| Reviews finish | 95% finish within 2 minutes of being queued; under 5% fail | `coan_review_queue_wait_seconds`, `coan_review_duration_seconds`, `coan_review_finished_24h` |
| Model spend stays inside the day's limit | Never above `LLM_DAILY_SPEND_LIMIT` | Enforced in Postgres before each request (ADR 0006); `coan_llm_spend_today` |

99.5% fits one server with no standby: every release restarts the app containers (38–49 s without service on two CPUs in the rehearsal), and host maintenance takes the whole site down. A higher target needs a second server (see "Scaling").

## Signals

**Metrics** are served at `GET /api/v1/metrics` on the admin host only, with `Authorization: Bearer $METRICS_TOKEN`. Gauges are read from Postgres and Redis when scraped, so any process answers for the whole site. The request histogram is merged across the gunicorn processes. A source that fails reports `coan_metrics_source_up{source="…"} 0` and the rest of the scrape still succeeds.

| Metric | Labels | Meaning |
| --- | --- | --- |
| `coan_http_request_duration_seconds` | method, route, status class | Time to response headers (streams: to the first byte) |
| `coan_db_connections`, `coan_db_max_connections` | state | Postgres connections in use, and the limit (60) |
| `coan_queue_length` | queue | Messages waiting in `celery`, `crawl`, `agents` |
| `coan_outbox_pending`, `coan_outbox_oldest_pending_seconds`, `coan_outbox_dead` | | Tasks written but not yet handed to the broker; ones the relay gave up on |
| `coan_review_active` | status | Reviews queued, running or resuming |
| `coan_review_oldest_queued_seconds` | | Age of the oldest review waiting for a worker |
| `coan_review_queue_wait_seconds`, `coan_review_duration_seconds` | quantile | Over reviews of the last hour |
| `coan_review_finished_24h` | status, error | Outcomes of the last 24 hours, by error code |
| `coan_llm_spend_today`, `coan_llm_requests_today`, `coan_llm_cached_input_tokens_today` | feature | Model use today; `feature="*"` is the site total |
| `coan_llm_spend_limit`, `coan_llm_reserved` | | The day's limit, and spend held by requests in flight |
| `coan_disk_free_bytes`, `coan_disk_size_bytes` | | The disk that holds every Docker volume, the database's included |
| `coan_metrics_source_up` | source | 0 when a source failed during the scrape |

**Logs** are JSON lines on each container's stdout, kept by Docker as 3 files of 10 MB per container. Every line written while handling a request carries its `request_id`. Caddy puts the id in the `X-Request-Id` response header, the BFF forwards it to Django, and Celery tasks published during the request log under the same id. To follow one request:

```bash
docker compose -f compose.prod.yml --env-file .env logs --since 1h backend worker worker-agents | grep <request id>
```

**Containers:** `docker compose ps` shows health; `docker stats` shows CPU and memory against the limits.

**Not wired yet.** Nothing scrapes the metrics or ships logs off the server. The plan is Grafana Alloy on the VPS pushing to Grafana Cloud's free tier, with `deploy/alerts.yml` imported there. Until then the external uptime check is the only alert, and the state metrics are read by hand on the server:

```bash
docker compose -f compose.prod.yml --env-file .env exec backend python manage.py ops_status
```

## Alerts

Defined in [`deploy/alerts.yml`](../deploy/alerts.yml) (Prometheus rule format, checked with `promtool`). "page" means look now; "ticket" means look today.

| Alert | Fires when | Severity | Look first at |
| --- | --- | --- | --- |
| CoanErrorRate | Over 2% of API requests answer 5xx for 10 minutes | page | Backend logs at level ERROR, by route |
| CoanSlowRequests | p95 over 1 s for 15 minutes (streams excluded) | ticket | `docker stats`, then `coan_db_connections` |
| CoanOutboxStuck | A task has waited over 5 minutes to reach the broker | page | Redis health; beat and worker logs for `core.outbox_relay` |
| CoanOutboxDead | The relay gave up on a task | ticket | Admin → Outbox messages |
| CoanQueueBacklog | Over 50 in `celery` or 10 in `agents` for 10 minutes | ticket | The worker for that queue |
| CoanReviewsWaiting | A review has waited over 5 minutes for a worker | page | `worker-agents` health and logs |
| CoanReviewsFailing | Over 20% of reviews failed in 24 hours (at least 5 finished) | ticket | `coan_review_finished_24h` by error |
| CoanSpendNearLimit | Model spend passed 80% of the day's limit | ticket | `coan_llm_spend_today` by feature |
| CoanDatabaseConnections | Over 80% of `max_connections` for 5 minutes | page | `pg_stat_activity` (see runbook) |
| CoanDiskLow | Under 15% of the disk free for 10 minutes | page | `docker system df`, then the Disk runbook |
| CoanMetricsSourceDown | A metrics source has failed for 10 minutes | ticket | Backend logs; the alerts that read that source are blind |

## Capacity

Measured on 2026-12-09 in the rehearsal: the production images and Compose file, every container pinned to two CPUs like the server (`PIN_CPUS=1`), the load generator on other CPUs. [`deploy/loadtest.py`](../deploy/loadtest.py) keeps a fixed number of visitors busy through Caddy. Each request claims a different visitor address and asks for gzip, as Cloudflare does. CPU per request is how much each container's cgroup CPU time grew during a 20-second run, divided by the requests served. Every run started with the machine's load average under 4; the machine also ran other projects, so repeated runs differ by up to about 15%.

**Per request, 8 visitors at a time:**

| Request | Served as | Requests/s | p95 | CPU ms per request: frontend · Caddy · backend · Postgres |
| --- | --- | --- | --- | --- |
| `/zh/about` | Prerendered at build | 271 | 71 ms | 2.5 · 1.8 · 0.1 · 0.0 |
| `/zh` | ISR, regenerated every 60 s | 209 | 77 ms | 3.6 · 2.2 · 0.1 · 0.0 |
| `/zh/forum` | Rendered per request (query string, session) | 21 | 958 ms | 45.8 · 2.7 · 15.7 · 3.0 |
| `/api/bff/home` | JSON through the BFF; Django answers from Redis | 389 | 56 ms | 2.2 · 0.3 · 1.9 · 0.0 |
| `/healthz` | Caddy to Django: one query, one Redis ping | 814 | 41 ms | 0.0 · 0.2 · 1.2 · 0.1 |

At 32 visitors `/zh` holds 210–239 requests/s (p95 201–265 ms) and `/zh/forum` 19 (p95 3.3 s). `/zh/events` costs the same as the forum. 12 of the 39 page routes without an id in the path are prerendered, in both languages; the other 27 and all 10 routes with an id render per request. The last two rows were measured before compression moved to Caddy.

**What the two fixes changed**, same method:

| | `/zh` requests/s | `/zh` frontend CPU | `/zh/forum` requests/s | `/zh/forum` frontend CPU |
| --- | --- | --- | --- | --- |
| Pages without request data prerendered | 111 | 10.2 ms | 16.9 | 57.7 ms |
| Compression moved from Next to Caddy | 209 | 3.6 ms | 21.4 | 45.8 ms |

Before the first fix every page rendered per request; on a busier run of the same rehearsal `/zh` answered 10 requests/s. Without compression at all, a cached `/zh` cost the frontend 2.4 ms, so 7.8 of its 10.2 ms had been gzip inside the single Node process.

**Where two CPUs run out:**

- **Cached pages: Caddy.** Compression costs it about 2 ms per page, and at 0.5 CPU it was throttled about half the time at 239 requests/s. Its limit stays at half a CPU so that a flood of cached pages cannot starve the API. Under that load Caddy peaked at 54 MiB; with the old 80 MiB limit it had reached 74 MiB, close to being killed, so it now has 128 MiB and `GOMEMLIMIT=100MiB`.
- **Rendered pages: the frontend.** Node renders in one process, so it never uses more than one core, whatever the server has: about 46–51 ms per page, 19–21 pages/s. The time goes to React rendering and to serialising the page, which carries the whole message catalogue. All 93 KB of `messages/zh.json` is embedded in every page, 51% of the HTML of `/zh/about`.
- **Backend:** reaches its 1-CPU limit at about 800 `/healthz`/s (1.2 ms each). A rendered forum page costs it 16 ms, so the frontend runs out first for every page measured.
- **Postgres:** 3–4 ms per rendered page, far from its limit.
- **Memory** is not a limit. Under load the frontend peaked at 281 MiB (limit 448) and the backend stayed near 340 MiB (limit 576). More memory would not raise throughput.
- **One client** sending about 20 rendered pages a second fills the frontend. Django's per-visitor limits throttle the data those pages ask for, but each page is still rendered. A Cloudflare rate-limiting rule on page paths is the guard (the free plan includes one rule).

## Scaling

In order of cost:

1. **Cloudflare edge cache (free).** Prerendered and ISR pages already send `s-maxage`. A Cache Rule that makes `/zh/*` and `/en/*` eligible for caching and follows the origin's `Cache-Control` would answer them at the edge; pages that read the session send `private, no-store` and still reach the server. Leave out `/`, which redirects by language, and purge the cache after each release, because cached pages name the old release's script files.
2. **Smaller pages (code).** Give each route only the message namespaces its client components use, with a `NextIntlClientProvider` per layout. That removes most of the 51%, cutting rendering, serialising and compression for every page.
3. **A 4-vCPU server.** Two frontend containers behind Caddy, Caddy at a full CPU, five gunicorn processes: roughly twice the rendered pages. Each frontend container keeps its own ISR cache, so a page can differ between them until its revalidate period ends; a shared cache handler in Redis removes that.
4. **A second server.** Move Postgres and media off the app server first. cloudflared on both servers can join the same tunnel, which gives failover; an even split between them needs Cloudflare Load Balancing, which is paid. This is also what availability above 99.5% needs.

## Runbooks

Commands run in `/srv/coan/deploy` on the server. `C` stands for `docker compose -f compose.prod.yml --env-file .env`.

**The site is down.**
1. `curl -sS https://<site host>/healthz`. A Cloudflare error page (530, 1033) means the tunnel is down: `C ps cloudflared`, `C logs --tail 50 cloudflared`, then `C restart cloudflared`.
2. `C ps`: restart the service that is not healthy, after reading its last log lines.
3. On the host: `df -h` (Postgres stops when the disk fills), `free -m`, `dmesg | grep -i oom` (a container that hit its memory limit is restarted; frequent restarts mean the limit or the process is wrong).

**Errors (CoanErrorRate).** Find the route in the histogram or in the ERROR log lines, take a `request_id` and follow it through the logs. If the errors started with a release, roll back first and investigate after ([DEPLOY.md](DEPLOY.md), "Rolling back by hand").

**Slow responses (CoanSlowRequests).** `docker stats`: a container at its CPU limit is the bottleneck (see "Where it saturates"). For the database, list what is running:

```bash
C exec postgres psql -U coan -c "SELECT pid, now() - query_start AS age, state, left(query, 80) FROM pg_stat_activity WHERE state <> 'idle' ORDER BY age DESC LIMIT 10;"
```

**Tasks not leaving the outbox (CoanOutboxStuck).** The relay runs every 30 seconds from beat on the `celery` queue, so check all three: `C ps redis beat worker`, then `C logs --since 15m worker | grep outbox`. Messages wait safely in Postgres; once the cause is fixed the relay sends them in order.

**Tasks the relay gave up on (CoanOutboxDead).** Admin → Core → Outbox messages, filter by status "Gave up", read `last_error`. Fix the cause, select the messages and run "Send again". Consumers are idempotent, so a message that did arrive once is not applied twice.

**Reviews waiting or failing.** `C ps worker-agents` and its logs. The reconciler (`career.reconcile`, every 2 minutes) resumes a review whose heartbeat stopped for 90 seconds, republishes one queued for 5 minutes, and fails one queued for an hour. Error codes: `model_unavailable` (the provider), `budget_spend` (the site's daily limit), `budget_call`, `budget_token`, `budget_time` (the run's limits), `stalled` (no worker finished it).

**Spend near the limit.** `coan_llm_spend_today` by feature shows who is spending. Member quotas cap each person, so a sudden rise is usually real use. To change the limit, set `LLM_DAILY_SPEND_LIMIT` in `.env` and run `C up -d backend worker worker-agents`. At the limit, features degrade until midnight Toronto time (ADR 0006).

**Database connections.** The budget for `max_connections=60`: gunicorn 3 processes × 8 threads = 24; the three Celery workers 2 processes each = 6; review fan-out up to 4 threads × 2 reviews = 8; beat 1. That leaves about 20 for migrations, the admin shell and the restore drill. Connections are kept for 60 seconds (`CONN_MAX_AGE`). If the alert fires, look for a pile of `idle in transaction` sessions in `pg_stat_activity`.

**Disk (CoanDiskLow).** The Postgres volume, uploaded media and Docker images grow; logs are capped. When the disk fills, Postgres stops accepting writes, so `deploy.sh` refuses to start with less than 3 GB free. `docker system df` shows where the space went. Remove images of old releases (`docker image ls | grep coan`, then `docker image rm` all but the current and previous tag; the previous one is the rollback) and build cache (`docker builder prune`). Never prune volumes: they hold the database and the uploads.

**A release went wrong.** [DEPLOY.md](DEPLOY.md): the deploy script rolls back on its own when the migration or the health check fails; "Rolling back by hand" covers a problem found later.

## Recovery objectives

| Event | Data lost | Time to recover |
| --- | --- | --- |
| A release fails its migration or health check | None: the pre-migration dump is restored | 41 s, automatic (rehearsal) |
| A bad release found later | None if the schema did not change; otherwise writes since the release, when the pre-migration dump is restored by hand | Minutes, by hand |
| A container or worker crashes | None. A running review resumes from its last finished stage | Seconds (restart policy); reviews within about 2 minutes (reconciler) |
| The server or its disk is lost | Everything | Hours: a new server, the first install, an empty database |

There are no backups, by the owner's decision, so the last row is an accepted risk. `deploy/restore-drill.sh` proves that a dump of the live database restores with identical row counts. That is the procedure a backup would use, if one is added later.
