# Deploying COAN

The site runs on one fixed-price VPS (2 vCPU, 4 GB RAM, 40 GB disk) with Docker Compose. Cloudflare ends TLS and reaches the server through an outbound tunnel, so the server publishes no ports at all. Nothing in the setup bills by usage. Operating the running site (signals, alerts, capacity, incidents) is in [OPERATIONS.md](OPERATIONS.md).

## Topology

```
visitor ──HTTPS──▶ Cloudflare ── TLS, WAF, Access (owner only) on the admin host
                       │  outbound tunnel, started from the server
┌──────────────────────┼──────────── VPS · compose project coan-prod · no published ports ───┐
│  network edge        ▼                                                                    │
│                 cloudflared ──▶ caddy :80   headers · 8 MB body cap · client address        │
│  network app                      │                                                       │
│                ┌──────────────────┼────────────────────┬──────────────┐                   │
│                ▼                  ▼                    ▼              ▼                   │
│        frontend :3000      backend :8000          /media files    /healthz                 │
│        Next.js BFF  ─────▶ gunicorn 3 × 8         (read-only)     (readiness)              │
│                            (admin host only from outside)                                 │
│        worker (celery) · worker-crawl (crawl) · worker-agents (agents) · beat             │
│  network data (internal: no route out)                                                    │
│        postgres 16 · redis 7                                                              │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

- **No published ports.** cloudflared dials out to Cloudflare, so the firewall can drop every inbound packet except SSH.
- **One way in.** Caddy is the only service on both `edge` and `app`. It takes the visitor's address from `CF-Connecting-IP`, and only from cloudflared (a private address). It overwrites `X-Forwarded-For`, `X-Real-IP`, `X-Forwarded-Proto` and `X-Request-Id` before anything reaches the apps. The BFF forwards the address to Django, which counts one proxy (`TRUSTED_PROXY_COUNT=1`). Per-visitor rate limits therefore apply per visitor, not per BFF.
- **Admin isolation.** `/django-admin`, `/cms` and `/api/v1/metrics` answer 404 on the public host. They exist only on the admin host, which Cloudflare Access restricts to the owner.
- **Data stores have no route out.** `data` is an internal network: Postgres and Redis cannot reach the internet, and only the app containers can reach them.
- **Containers are locked down.** Root filesystems are read-only, except Postgres (its data directory) and the frontend (Next.js writes its ISR cache). Every capability is dropped, and `/tmp` is a small tmpfs.

## Services and limits

The limits add up to 3,088 MiB, which leaves about 1 GB of the 4 GB for the OS, Docker and the page cache. Limits are caps, not reservations. "Idle" is measured right after a deploy in the rehearsal, on two pinned CPUs (2026-12-09).

| Service | Role | CPU | Memory limit | Idle |
| --- | --- | --- | --- | --- |
| postgres | `max_connections=60`, `shared_buffers=128MB` | 1.0 | 512 MiB | 42 MiB |
| redis | broker, cache, BFF sessions; `maxmemory 128mb`, `volatile-lru` | 0.5 | 160 MiB | 13 MiB |
| backend | gunicorn, app preloaded, 3 workers × 8 threads, recycled every ~2,000 requests | 1.0 | 576 MiB | 327 MiB |
| worker | queue `celery`: email, outbox relay, reconciler; 2 processes | 0.75 | 320 MiB | 209 MiB |
| worker-crawl | queue `crawl`: job boards; 2 processes | 0.5 | 320 MiB | 209 MiB |
| worker-agents | queue `agents`: résumé reviews; 2 processes (the site-wide cap on reviews running at once) | 0.75 | 400 MiB | 224 MiB |
| beat | schedules | 0.25 | 160 MiB | 121 MiB |
| frontend | Next.js standalone server (BFF) | 1.0 | 448 MiB | 76 MiB |
| caddy | edge, compression; `GOMEMLIMIT=100MiB` | 0.5 | 128 MiB | 12 MiB |
| cloudflared | tunnel | 0.25 | 64 MiB | — |

`volatile-lru` evicts only keys that have a TTL (cache entries and sessions), never the broker's queues. Each Celery process starts by sharing most of its memory with its parent and copies pages as it works. Children are therefore replaced every 200 / 50 / 10 tasks (`celery` / `crawl` / `agents`), before that growth reaches the limit.

## Files

| File | What it is |
| --- | --- |
| `deploy/compose.prod.yml` | The production stack |
| `deploy/Caddyfile` | Routing, compression, security headers, body cap, admin isolation, client address |
| `deploy/.env.example` | Every setting, no values. The server's `deploy/.env` is never committed. |
| `deploy/deploy.sh` | Deploy one image tag, with automatic rollback |
| `deploy/smoke.sh` | Checks run after every deploy, from the outside |
| `deploy/restore-drill.sh` | Proves the database dump restores, and times it |
| `deploy/rehearse.sh`, `compose.rehearsal.yml` | The same stack on a laptop |
| `deploy/loadtest.py`, `compose.two-cpus.yml` | Load test against the rehearsal, pinned to two CPUs like the VPS |
| `deploy/alerts.yml` | Alert rules for the backend's metrics ([OPERATIONS.md](OPERATIONS.md)) |
| `.github/workflows/images.yml` | Builds both images on every push to `main`, tagged with the commit |

## First install

These steps need the owner's accounts and are done by hand once.

1. **Server.** Install Ubuntu LTS with Docker Engine and the compose plugin. Log in with SSH keys only, enable unattended security upgrades, and drop every inbound port except SSH.
2. **Code and settings.** Clone the repository to `/srv/coan`, then `cp deploy/.env.example deploy/.env` and fill in every value. Commands that generate secrets and the field encryption key are at the top of the file. Keep a copy of `.env` in the owner's password manager: it is the one thing git cannot rebuild.
3. **Cloudflare.**
   - Create a tunnel and put its token in `TUNNEL_TOKEN`.
   - Point two public hostnames, the site host and the admin host, at `http://caddy:80`.
   - Add an Access application on the admin host that allows only the owner's address.
4. **Deploy:** `deploy/deploy.sh <commit sha>`, then `BASE=https://<site host> ENV_FILE=.env deploy/smoke.sh`.
5. **First admin:** `export TAG=$(cat deploy/.deployed-tag)`, then `docker compose -f deploy/compose.prod.yml --env-file deploy/.env exec backend python manage.py createsuperuser`.

## Releasing

Every push to `main` builds `coan-backend:<sha>` and `coan-frontend:<sha>` (`images.yml`). On the server, run:

```bash
deploy/deploy.sh <sha>
```

1. Check that at least 3 GB are free on the filesystem under the database volume (`MIN_FREE_GB`). If not, stop before changing anything.
2. Pull both images.
3. Dump the database to `deploy/dumps/pre-migrate.dump`. The dump stays on the server, only the latest one is kept, and it exists to undo a migration.
4. Migrate in a one-off container, while the previous release keeps serving.
5. Start the new release with `up -d`: Compose replaces only the containers whose image or settings changed.
6. Wait until `/api/v1/readyz` answers from inside the backend (up to 90 seconds), then record the tag in `deploy/.deployed-tag`.
7. Request every ISR page, then poll every 2 seconds (at most 30) until all of them answer from the cache. The image was built without a backend, so these pages start from an "unavailable" snapshot. A page whose revalidate period has passed since the build regenerates with real data on that first request. A page built less than its period ago keeps the snapshot until the period ends, at most 5 minutes after the build.

**Any failure rolls back automatically.** The previous tag comes back up. If the migration had already run, the dump is restored first, because old code must not run against a new schema.

Measured in the rehearsal (2026-12-09):

| Run | Steps | Total |
| --- | --- | --- |
| Upgrade, no new migrations | dump 2 s → migrate 33 s → start and ready 60 s | 96 s |
| The same on two pinned CPUs, like the server (`PIN_CPUS=1`), two runs | dump 1 s → migrate 8–19 s → start and ready 38–49 s → ISR warm-up 3 s | 51–70 s |
| Migration that fails half-way (first statement committed, second fails) | dump 1 s → migrate fails after 8 s → restore 12 s → previous release ready 20 s | 41 s |

After the failed migration, the table the half-applied migration had created was gone, and users, posts and migration records matched the counts from before the deploy.

Start-up needs the CPUs. One pinned run on a machine busy with other projects took 3 min 51 s, 2 minutes of it the backend loading Django while four other Python containers did the same. Release when the server is quiet.

**Writes between the dump and a rollback are lost:** the window is the migration plus the start-up, typically under a minute. Deploy when the site is quiet.

### Rolling back by hand

If no migration ran between two releases, `deploy/deploy.sh <older sha>` is enough. If one did, restore the dump taken before it, then start the older release:

```bash
export TAG=<older sha>
C="docker compose -f deploy/compose.prod.yml --env-file deploy/.env"
$C stop backend worker worker-crawl worker-agents beat frontend
$C exec -T postgres psql -U coan -d postgres -c "DROP DATABASE coan WITH (FORCE)" -c "CREATE DATABASE coan OWNER coan"
$C exec -T postgres pg_restore -U coan -d coan --no-owner --exit-on-error < deploy/dumps/pre-migrate.dump
deploy/deploy.sh <older sha>
```

## Rehearsal on a laptop

`deploy/rehearse.sh` builds both images from the working tree and deploys them with `deploy.sh`, exactly as on the server. It runs under its own Compose project (`coan-rehearsal`), so it never touches the development stack.

- **Endpoints:** Caddy on `127.0.0.1:8080` (admin host: send `Host: admin.localhost`) and Mailpit on `127.0.0.1:8026`.
- **Settings and model:** settings are generated into `deploy/rehearsal.env`, and the model provider is offline, so nothing is spent.

```bash
deploy/rehearse.sh                     # build and deploy (TAG=rehearsal-2 deploy/rehearse.sh for a second release)
PIN_CPUS=1 deploy/rehearse.sh          # the same with every container on two CPUs, like the server (CI does this)
deploy/smoke.sh                        # 31 checks: pages and caching, headers, limits, one review through the outbox
ENV_FILE=rehearsal.env COMPOSE_EXTRA="-f compose.rehearsal.yml -p coan-rehearsal" deploy/restore-drill.sh
docker compose -f deploy/compose.prod.yml -f deploy/compose.rehearsal.yml -p coan-rehearsal \
  --env-file deploy/rehearsal.env down  # add -v to delete the rehearsal's data
```

CI runs the same three scripts on every pull request (`ci.yml`, job `stack`).

The rehearsal and the load test found eleven problems that unit tests could not have found. All are fixed:

| What the rehearsal showed | Cause | Fix |
| --- | --- | --- |
| Backend never became healthy | The health probe calls `127.0.0.1`, which was not an allowed host | `127.0.0.1` allowed in production settings (reachable only from inside the container) |
| Workers crashed at start | `kombu`'s Redis transport needs `packaging`, which is declared only under the `redis` extra | Depend on `celery[redis]`; lock files regenerated |
| The backend image was 1.59 GB and held the developer's `.venv` | No `.dockerignore`; `COPY . .` took everything, including `private_media/`, where uploaded résumés live | `.dockerignore` for both images: 750 MB, and builds no longer depend on the build machine |
| `robots.txt` and `sitemap.xml` pointed at `http://localhost:3000` | Both were prerendered at build time from the developer's `.env.local` | Rendered per request from the runtime `SITE_URL` |
| Page responses had no `X-Request-Id` | Only Django echoed the id | Caddy sets it on any response that lacks one |
| `/healthz` answered 400 to the load test | A probe inside the server sends its own host name, which Django rejected | Caddy sends health checks to Django as host `backend` |
| Every page was rendered on every request (`Cache-Control: private, no-store`), even pages with no data | `loading.tsx`, `not-found.tsx` and most `generateMetadata` functions asked next-intl for translations without a locale, so next-intl read the request headers. Next renders the two boundaries with every page | Metadata passes the locale; the two boundaries are client components. Pages without request data are now prerendered, and the home page is regenerated every 60 s ([OPERATIONS.md](OPERATIONS.md), Capacity) |
| On two pinned CPUs a release failed: Compose gave up on the backend's health check | Each gunicorn worker imported every view on its first request, 6 to 16 seconds while all containers were starting | `preload_app`: the views are imported once, before the workers are forked; the health check's start period is 60 s |
| The Docker disk filled up during a release: Postgres stopped, the dump failed, and the rollback could not start the stack | Image builds and their cache filled the disk | The free-space check above, the `coan_disk_free_bytes` metric and the `CoanDiskLow` alert |
| A cached page cost the frontend 10.2 ms of CPU, 7.8 of them in gzip | Next compressed every response inside its single Node process; Caddy then passed the compressed body through | Next no longer compresses and Caddy does: cached pages went from 111 to 209 requests/s. Caddy then peaked at 74 MiB of its 80, so it has 128 MiB and `GOMEMLIMIT` ([OPERATIONS.md](OPERATIONS.md), Capacity) |
| Stories published in the CMS never reached the stories page, which showed only its built-in stories | The page asks Wagtail for 24 stories, and Wagtail refuses more than 20 unless told otherwise (400) | `WAGTAILAPI_LIMIT_MAX = 24`, and a test that sends the page's exact query |

## Data and recovery

- **No off-server backups.** This is the owner's decision, made 2026-12-08 for cost and account-risk reasons. The database and uploads live in named volumes on the VPS disk.
  - If the VPS is lost, data since launch is lost.
  - The site itself rebuilds from git and `deploy/.env`. The target is 30 minutes; this has not yet been rehearsed on a fresh server.
- **The pre-migration dump.** Each deploy overwrites it; it exists to undo a failed migration. `restore-drill.sh` restores it into a scratch database and compares every table's row count with the live one. Rehearsal result: 106 tables and 1,083 rows identical; the dump took under a second and the restore 2 seconds.
- **Encrypted fields** (mentorship contact details) use `FIELD_ENCRYPTION_KEYS`, newest key first. To rotate the key:
  1. Put a new key in front of the old one and deploy.
  2. Run `python manage.py rotate_field_key` in the backend container.
  3. Remove the old key and deploy again.

  A value that no key can decrypt is shown as unreadable and saved back unchanged; it is never overwritten with an empty string.
