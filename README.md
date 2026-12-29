<p align="center"><img src="frontend/public/brand/mark.svg" width="72" alt="COAN"></p>

# COAN — Canadian Observers and Activists Network

A bilingual (中文 / English) mutual-aid community for newcomers to Canada from every background: practical settlement guides, employment support, a community forum, events, a settlement assistant, one-to-one mentorship, and a points-based shop with item donations.

| | |
| --- | --- |
| **Backend** | Django 5.2 · Django REST Framework · Wagtail 7 (headless CMS) · Celery · PostgreSQL 16 · Redis 7 |
| **Frontend** | Next.js 15 (App Router, React 19, Server Actions) · next-intl · TanStack Query · token-driven CSS design system |
| **AI** | Contextual-bandit strategy policy (Linear Thompson Sampling) · hybrid BM25/dense retrieval with RRF · groundedness critic + self-revision · IPS / SNIPS / Doubly-Robust off-policy evaluation · DPO preference export |
| **Infra** | Docker Compose · GitHub Actions · structured JSON logs with request IDs · Sentry hook |

Design rationale: [`docs/DESIGN.md`](docs/DESIGN.md) · plan: [`docs/PLAN.md`](docs/PLAN.md) · decisions: [`docs/adr/`](docs/adr/).

---

## Quick start

```bash
cp .env.example .env            # set DJANGO_SECRET_KEY; optionally ANTHROPIC_API_KEY
make bootstrap                  # build, generate + apply migrations, seed demo content
```

| URL | What |
| --- | --- |
| http://localhost:3000 | Website (redirects to `/zh`; switch to `/en` in the header) |
| http://localhost:8000/api/docs/ | OpenAPI / Swagger |
| http://localhost:8000/cms/ | Wagtail CMS (home page copy, stories) |
| http://localhost:8000/django-admin/ | Moderation: events, donations, orders, points rules, agent logs |
| http://localhost:8025 | Mailpit — every confirmation and reminder email lands here |

Seeded accounts: `coan_admin` / `$SEED_ADMIN_PASSWORD` (staff), and members `lin_wei`, `chen_yu`, `zhang_hao`, `li_na`, `wang_jie` with password `demo-password-123`.

Placeholder photography (Ontario landscapes from Wikimedia Commons under CC BY / CC BY-SA, and from Unsplash under the Unsplash License) is downloaded into `frontend/public/images/ontario/` by `npm run photos`, which also runs automatically before `npm run dev` and `npm run build`. Credits are on `/credits`; to swap in COAN's own photos, edit `frontend/src/content/photos.json` (see the README in that folder).

**Mentorship directory.** `/mentorship` and `/mentorship/people` list everyone who signed up as a mentor or mentee and agreed, on the application form, to a public card: nickname, avatar, headline, introduction, the help they offer or need, occupation, city, languages and years in Canada (`GET /api/v1/mentorship/people?role=mentor|mentee`). Contact details, registered emails, age, gender, education and status in Canada are never returned. A match is made when a mentor accepts a request, or when a coordinator selects one mentor and one mentee in the Django admin (*Mentorship profiles → Match the selected mentor and mentee*); either way both people are emailed at their registered address with the other's preferred contact details. While nobody is listed, `DEMO_DATA=1` in `frontend/.env.local` shows twelve sample cards, each labelled *Sample / 示例*. `make seed` also creates them as `demo_*` accounts whose profiles are flagged `is_sample`: they carry the same badge and refuse requests.

**Avatars.** Members pick a cartoon avatar at sign-up, in settings or on the mentorship form (or upload a photo); anyone who skips it gets one assigned. The 24 avatars are Open Peeps by Pablo Stanley (CC0), generated into `frontend/public/avatars/` by `npm run avatars` and credited on `/credits`. The ids must match `backend/apps/accounts/avatars.py`.

Volunteer applications from `/volunteer` are stored by the `volunteers` app (`POST /api/v1/volunteers/applications`, 5 per hour per visitor, one open application per email) and appear in the Django admin under *Volunteer recruitment*; set `VOLUNTEER_INBOX` to also email the team.

**Job postings.** [How collection and scheduling work](docs/JOBS.md). The default daily refresh uses cached translations and the employer's original title when needed. Check each source with `python manage.py jobs_status`.

**Software engineering English.** `/{locale}/language/words` offers 1,000 terms in 20 topics, bilingual examples, two practice modes and locally served audio. See [vocabulary sources](docs/CONTENT-SOURCES.md#software-engineering-vocabulary).

**Provider selection for DeepSeek deployments.** Run `make api-status` to see all model profiles without making inference calls. `make api-deepseek` disables the promotional route across workers. `make api-openai` requires the [separate promotional configuration and billing checks](docs/OPENAI-CREDITS.md), plus an unspent grant. The default is off. Switching preserves usage and the site-wide daily limit.

Without an LLM key the assistant runs in **offline mode**: it still chooses strategies, retrieves, cites and logs rewards, but writes answers extractively from the knowledge base. Set `ANTHROPIC_API_KEY` (or any OpenAI-compatible endpoint) for generated answers and translation of forum posts.

## Architecture

```
Browser ──▶ Next.js (RSC + Server Actions + /api/bff proxy) ──▶ Django REST API ──▶ PostgreSQL
              │  HttpOnly session id only                         │ Celery (email, reminders,
              └──▶ Redis (sid → JWTs)                             │ bandit updates) ◀─▶ Redis
                                                                  └──▶ LLM provider
```

- **BFF sessions** — the browser never sees a JWT. Next.js stores tokens in Redis under a random session id, refreshes them under a per-session lock, and proxies client calls (including the assistant's SSE stream) same-origin. [ADR 0001](docs/adr/0001-bff-session.md)
- **Service / selector layers** — views are thin; writes live in `services.py` with explicit transactions; reads live in `selectors.py`.
- **Domain events** — apps publish signals (`post_created`, `attendee_checked_in`, `matched`…); only the points app knows what they're worth.

### Correctness under concurrency

| Invariant | Mechanism |
| --- | --- |
| Events never oversell | conditional `UPDATE … WHERE registered_count < capacity` + `CHECK (registered_count <= capacity)` |
| No duplicate registrations | partial unique index on active `(event, user)`; waitlist auto-promotion with `SKIP LOCKED` |
| Points awarded exactly once | append-only ledger, `UNIQUE (user, idempotency_key)`, compensating reversals — [ADR 0002](docs/adr/0002-points-ledger.md) |
| Balance and stock never negative | conditional decrements in one transaction; `CHECK (balance >= 0)` |
| A mentee has one active mentor | partial unique index `WHERE status = 'active'`; mentor capacity under row lock |
| Double-clicked orders | `Idempotency-Key` header → `UNIQUE (user, idempotency_key)` |

`apps/events/tests/test_registration.py` fires 40 concurrent registrations at a 10-seat event and asserts exactly 10 confirmations.

## The settlement assistant

`backend/agent_runtime/` is framework-free (Python + NumPy) and fully unit-tested without a database.

1. **Featurise** the question into 16 named signals (9 intent lexicons in both languages, language, length, multi-part, first turn, profile, small talk).
2. **Choose a strategy** with a contextual bandit — `direct`, `clarify`, `rag`, `rag_tools` (guides + live COAN events/forum/mentors), `decompose` (plan sub-questions, retrieve each, fuse). Linear Thompson Sampling with informative priors; propensities estimated by posterior sampling and logged. [ADR 0003](docs/adr/0003-agent-bandit.md)
3. **Retrieve** with BM25 (CJK bigrams + English stemming), optional dense vectors, Reciprocal Rank Fusion and per-document diversification.
4. **Answer and self-check** — sentence-level groundedness critic; drafts below threshold are revised (Reflexion-style) before the final version replaces the stream.
5. **Learn** — explicit ratings, citation clicks, re-asking and latency become a reward in [0, 1]; a Celery task updates the posterior, and late signals *revise* the earlier reward exactly.
6. **Evaluate offline** — `make ope` compares candidate policies with IPS, SNIPS and Doubly-Robust estimates (bootstrap CIs, effective sample size); `manage.py agent_export --format dpo` emits preference pairs for fine-tuning.

Members see a "How this answer was made" trace (chosen strategy, probabilities, sources, tools, critic score), and `/assistant/how-it-works` shows live aggregate statistics.

## Points

Signup 100 · verify email 10 · complete profile 20 · update profile 2/day · daily check-in 1 (+10 every 7-day streak) · post 5 (≤10/day) · reply 2 (≤20/day) · post reaches 10 upvotes 10 · answer accepted 15 · confirmed report 5 · attend event 20 · propose event 40 · event endorsed 30 · host a successful event 100 · mentor 50 · mentee 20 · match 50 each · completed mentorship 80/30 · donation 20/50/100 · rate an assistant answer 1 (≤5/day) · referral 30 · content violation −20. Levels by lifetime points: Newcomer → Settler (300) → Neighbour (1,000) → Pathfinder (3,000) → Maple Ambassador (8,000). Amounts and caps are editable in the admin.

## Bilingual by design

- UI copy: `frontend/messages/{zh,en}.json`; `npm run check:i18n` fails CI if a key is missing in either language or a key used in code doesn't exist.
- One language per interface: the English site shows no Chinese, and the Chinese site shows Chinese interface text only.
- Content: bilingual JSONB fields (`{"en": …, "zh": …}`) are read in the interface language only; lists leave out items without it. Wagtail pages use native localisation.
- Member posts, comments and profiles are shown in the language they were written in, and in the other language once translated (`apps/core/translation.py`). Authors always see their own.
- Emails follow each member's language preference.

## Tests

```bash
make test-agent      # 20 agent tests: bandits learn, OPE is unbiased, retrieval, critic, end-to-end turns
make test-backend    # services against PostgreSQL, incl. concurrency
make test-frontend   # vitest + i18n completeness
```

## Repository layout

```
backend/
  agent_runtime/      framework-free agent: policy, retrieval, critic, reward, OPE, DPO
  apps/<domain>/      models · services · selectors · serializers · views · signals · tasks · tests
  config/             settings (base/dev/test/prod), urls, celery
  templates/emails/   bilingual transactional emails
frontend/
  src/app/[locale]/   pages (RSC) · src/app/api/ BFF routes
  src/server/         session store, backend client, server actions
  src/components/     ui · layout · home · forum · events · assistant · mentorship · shop · account
  src/styles/         tokens · base · components · chrome · pages
  messages/           zh.json · en.json
docs/                 design, plan, ADRs
```
