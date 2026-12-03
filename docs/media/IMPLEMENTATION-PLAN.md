> **Superseded (2026-12-03).** The media backend now lives in the separate Shortloop service; COAN keeps only the identity bridge and the `/media` pages. See `docs/DESIGN.md` §4.7. This document is kept as the original design record.

# Community Media — implementation plan

Status: proposed implementation baseline, 2026-11-30. Base: origin/main
`f491c240d39a5d694d03f8e73aabdad400ecf5ed`. Development branch: `feature/media`.

## Outcome and boundaries

A real community-video product in the existing COAN application: a navigation entry,
short-video browsing with categories and following, creator uploads and processing status,
likes, comments, follows, reports, and a moderated publication workflow. Both interface
languages remain equivalent. This extends COAN's existing lake/red visual system.
Video generation and autonomous publication are **contracts only** in this release.

The supplied GPT proposal is a multi-project, eight-week roadmap, not evidence of an
existing system. This release completes the upload → process → review → watch vertical
slice and its recovery/measurement tooling. Live/RTMP, a learned recommender, hybrid
fan-out, Flink/ClickHouse analytics, and BeaverKV integration are separately staged work;
none are labelled implemented or needed for the first usable release. Kafka telemetry
contracts deliberately support those later consumers. No performance figures are borrowed
from TikTok or invented for this project.

## Existing integration points

- Next.js App Router / next-intl / TanStack Query; Redis-backed BFF session keeps JWTs out
  of the browser. Keep existing account and permissions instead of creating another identity.
- Django/DRF owns metadata and transitions; PostgreSQL owns constraints and durability.
  Existing applications and migrations remain intact. No edits to the existing Agent runtime.
- Add `backend/apps/community_media`, `services/media-worker` (Go), a versioned contract
  directory, media UI components/routes and an isolated Compose stack. Separate CPU-heavy
  processing from web requests; do not rewrite the whole application in Go.

## Architecture

```mermaid
flowchart LR
  Web[Next.js media / creator pages] --> BFF[Existing session BFF]
  BFF --> API[Django media control plane]
  Web -->|presigned multipart parts| S3[Private S3-compatible storage]
  API --> PG[(PostgreSQL metadata / jobs / outbox)]
  Relay[Outbox relay + recovery sweep] --> PG
  Relay --> Kafka[(Kafka jobs / lifecycle / playback / dead letters)]
  Kafka --> Worker[Bounded Go worker processes]
  Worker -->|claim / heartbeat / fenced completion| API
  Worker -->|stream source / upload versioned HLS| S3
  API -->|manifest + short-lived redirects| Web
  Web -->|segments directly| S3
  Web -->|bounded telemetry batches| BFF
```

Kafka contains identifiers and small metadata, never video bytes. Storage remains private;
knowing a draft object key does not grant playback. HLS manifests use a small authorization
endpoint; video segments redirect to short-lived S3 URLs rather than traverse API workers.
A production CDN can sit in front of the output origin using the same immutable paths.

## Data model and invariants

- `Video`: UUID; creator; title/description; category/language; visibility state;
  source key/ETag/declared bytes; duration/dimensions; current processing generation;
  publication time; moderation notes. Original filenames never form object paths.
- `UploadSession`: creator-scoped idempotency key + request fingerprint, upload ID,
  part size, expiry, initialization/finalization lease, state. Reusing a key with a
  different body returns 409. Unknown/foreign uploads are not discoverable.
- `ProcessingJob`: UUID, video generation, attempt count, next attempt, state,
  monotonically increasing lease version, expiry, sanitized failure code, output manifest,
  quality results. Enforce one job per video generation and bounded attempts.
- `OutboxEvent`: UUID/schema/topic/key/payload, available time, claim token/expiry,
  delivery attempts, acknowledgement time. Insert alongside the domain change.
- `VideoLike`, `CreatorFollow`, `VideoComment`, `VideoReport`: database uniqueness,
  author ownership, moderation visibility. Like uses PUT/DELETE desired-state semantics,
  never a race-prone toggle. Comments use creator-scoped idempotency keys.
- Sharded per-video interaction counters distribute counter writes over 16 rows. Counter
  deltas and interaction rows commit together; counts remain nonnegative and cannot double
  increment under repeated requests. Do not lock the video metadata row for every like.
- `PlaybackEvent`: unique event UUID, minimal session/video/timing fields and retention
  index. Acceptance and telemetry outbox write are atomic; conflicting duplicate IDs fail.
  These are client observations, not verified unique people or billing measurements.

State machine: initializing → uploading → queued → processing → ready → pending_review
→ published. Failed processing can retry within its attempt budget, then becomes failed.
Owner withdrawal / moderator rejection or removal revokes discovery and playback. Processing
quality checks are not content moderation. Only staff/moderators approve publication.

## Upload protocol

1. Authenticated member starts an upload with `Idempotency-Key`, metadata, MIME and size.
   Allow MP4/MOV/WebM; cap source bytes and per-creator active uploads in server settings.
2. Create metadata durably, initialize multipart outside long-lived DB transactions, then
   persist its storage handle with an initialization token. Concurrent start retries reuse
   the record or receive an explicit in-progress response. Expired attempts are recoverable.
3. Return narrowly scoped, short-lived URLs for requested part numbers. Browser uploads at
   most three parts concurrently; failed parts retry independently with bounded backoff.
   Resume lists parts from storage, not untrusted browser state. Abort is idempotent.
4. Completion claims a short finalization lease, validates expected part numbers, asks S3
   to assemble them, then checks actual size and ETag. ETag is **not** called an MD5 checksum.
   If S3 completion succeeded but the API crashed, HEAD permits safe recovery. Repeated
   completion must create neither a second job nor a second logical upload-complete event.
5. Commit queued job + outbox together; no Kafka connection in the upload transaction.
   Abandoned multipart uploads have a bucket lifecycle rule and an explicit cleanup command.

## Reliable processing and concurrency

- Outbox relay claims batches with PostgreSQL `FOR UPDATE SKIP LOCKED`, releases locks
  before network I/O, and marks delivery only after broker acknowledgement. A crash between
  acknowledgement and marking can redeliver; consumers must tolerate it.
- Bounded Go workers consume with explicit acknowledgements. Durable job state is the source
  of truth. Claims return a monotonic lease version, source locator and deadline; heartbeat
  failures cancel processing. A recovery sweep republishes expired/incomplete work.
- Every artifact lives under video/job/lease-version paths. An old worker may leave orphan
  files but cannot overwrite a new worker's outputs or commit its result. Completion checks
  lease version, expiry, generation and state inside a transaction.
- FFprobe validates actual container, dimensions and duration. FFmpeg receives argument
  arrays (no shell), local input only, bounded threads, process timeout, and a restricted
  protocol list. Source bytes stream to a capped temporary file; output bytes/count and
  temporary workspace are bounded and cleaned. Worker containers run without root or
  additional capabilities. Production network policies isolate processing from credentials.
- Generate H.264/AAC HLS at supported 360/720/1080 heights, without upscaling; align keyframes
  and segment boundaries. Generate a JPEG poster. Black-frame/silence checks are review
  warnings; no-audio clips are supported. Upload all artifacts before committing ready.
- Retries use durable next-attempt timestamps and exponential backoff. Exhaustion creates
  failed state and a dead-letter event. Poison broker messages go to a bounded dead-letter
  payload before acknowledgement. Operator replay is explicit and audited.
- Independent replicas may run relay/sweep/worker safely. Kafka partitions limit useful
  consumer parallelism; increasing goroutines does not imply linear throughput.

## Read path and player

- Latest and following use signed keyset cursors over `(published_at, id)`, a snapshot cutoff,
  and filter/viewer binding. Invalid, expired or mismatched cursors return a recoverable 400.
  Do not use mutable like counts as a keyset sort or offset pagination for the browsing feed.
- Public cache contains IDs only, separated by filters. Always recheck publication status
  and load current viewer relations before serialization; never cache private viewer flags
  into an anonymous response. Following remains an indexed read model, not an unmeasured
  million-follower push fan-out.
- One active player, intersection-based pause, native controls and keyboard navigation;
  muted autoplay only where permitted. Native HLS when available, HLS.js fallback otherwise.
  Bounded preloading, explicit buffering/playback errors and retry. No fake view counts.
- Feed pagination retains existing videos on a later failure. Distinguish empty following,
  no results, API failure and unavailable media. Upload has cancellation, retry, recovery,
  processing, review and terminal failure states. Avoid publishing empty demo statistics.

## Security and operational contracts

- Member identity comes from existing BFF/JWT; worker endpoints use a separate server-only
  secret and constant-time authentication, never a browser-provided user ID. Fail closed
  when the worker credential or storage configuration is absent.
- Redis atomic rate limits on expensive writes; explicit 429 / Retry-After. Storage/broker
  outages return 503 with no false success. Tight JSON/body, caption, event batch and part
  bounds. Django object permissions protect every mutation. Escape descriptions/comments.
- No arbitrary URL ingestion: generation output later enters the same controlled upload,
  processing and moderation workflow. Never let future Agents bypass review or execution
  limits. Versioned generation contract returns an explicit disabled capability now.
- Prometheus-compatible worker counters/timings and queue/lease health, structured logs,
  readiness/liveness, correlation IDs and bounded shutdown. Keep pprof internal and opt-in.
- Pin deployable infrastructure images and dependencies, provide startup checks, private
  bucket/CORS/lifecycle bootstrap, resource limits and production configuration guidance.
  Local single-broker Compose is integration infrastructure, not a highly available cluster.

## Implementation order

1. This plan, followed by a separate failure/security/concurrency audit and recorded fixes.
2. Domain models, migrations, storage adapter, service transitions and permission tests.
3. Feed/interactions/telemetry API, outbox relay, lease recovery and generation contracts.
4. Go processing worker + real Kafka/S3 adapters, unit/race and integration tests.
5. Navigation, bilingual media browser, player, creator studio and upload recovery UI.
6. Isolated-stack smoke test with a real short fixture, duplicate delivery, crash/recovery,
   concurrent interaction and backpressure tests; reproducible load harness and report.
7. CI, operator runbook, architecture notes, desktop/mobile UI verification and final audit.

## Acceptance and measurement

- Migrations checked/committed; existing tests stay green. PostgreSQL transaction tests
  establish concurrent upload completion, like idempotency, outbox claims, stale-worker
  rejection and cursor correctness with insertions/timestamp ties and hidden videos.
- Go `test -race` and cancellation/timeout/output-cap tests. Real FFmpeg fixture verifies HLS
  renditions, no upscaling, poster and warning fields. Integration proves private S3 upload,
  Kafka → claim → artifact commit → review → authorized playback, and interrupted recovery.
- Browser tests cover both locales, desktop/mobile, empty/error states and creator controls.
  Generation remains unavailable; no live-stream control is presented as implemented.
- Benchmark harness records hardware/runtime, dataset, process counts, concurrency, duration,
  throughput, p50/p95/p99, errors and correctness assertions. Initial **targets**, not claims:
  100 concurrent feed clients; p95 <250ms for warm metadata reads on documented hardware;
  zero duplicate likes/jobs under retry; memory bounded by worker count and configured caps.
  Report actual results, including misses. No 100K QPS, production HA or exactly-once claims.

## Research references

- BytePlus VOD [workflows](https://docs.byteplus.com/en/docs/byteplus-vod/docs-workflow):
  upload-triggered processing and explicit workflow status informed the state separation.
  This is public BytePlus documentation, not a claim about private TikTok implementation.
- [Kafka delivery semantics](https://kafka.apache.org/41/design/design/): external database
  effects require application idempotency; broker transactions alone do not cover them.
- [S3 multipart](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html) and
  [integrity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html).
- [FFmpeg HLS](https://ffmpeg.org/ffmpeg-formats.html#hls-2) and
  [quality filters](https://ffmpeg.org/ffmpeg-filters.html).
- [Django row locking](https://docs.djangoproject.com/en/5.2/ref/models/querysets/#select-for-update).
