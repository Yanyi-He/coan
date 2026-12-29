"""Shared settings. Environment-specific modules import * from here."""

from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from config.env import env, env_bool, env_json, env_list

BASE_DIR = Path(__file__).resolve().parents[2]

SECRET_KEY = env("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set")

DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost:3000")
SITE_URL = env("SITE_URL", "http://localhost:3000")
# The organisation's own domain, used for mail addresses and identifiers. `coan.example` is a
# reserved placeholder (RFC 2606) until the owner registers the real domain; coan.ca is not ours.
SITE_DOMAIN = env("SITE_DOMAIN", "coan.example")

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
]
WAGTAIL_APPS = [
    "wagtail.contrib.forms",
    "wagtail.contrib.redirects",
    "wagtail.contrib.simple_translation",
    "wagtail.embeds",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.locales",
    "wagtail.admin",
    "wagtail",
    "wagtail.api.v2",
    "modelcluster",
    "taggit",
]
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.points",
    "apps.notifications",
    "apps.forum",
    "apps.messaging",
    "apps.events",
    "apps.mentorship",
    "apps.shop",
    "apps.agent",
    "apps.volunteers",
    "apps.contact",
    "apps.jobs",
    "apps.language",
    "apps.newsletter",
    "apps.career",
    "apps.cms",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + WAGTAIL_APPS + LOCAL_APPS

MIDDLEWARE = [
    "apps.core.metrics.MetricsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
    "apps.core.middleware.RequestIdMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

# ---------------------------------------------------------------------------
# Data stores
# ---------------------------------------------------------------------------
DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", "postgres://coan:coan@localhost:5432/coan"),
        conn_max_age=60,
        conn_health_checks=True,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REDIS_URL = env("REDIS_URL", "redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "coan",
        "TIMEOUT": 300,
    }
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = None
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 120
CELERY_TIMEZONE = "America/Toronto"
# Long-running work gets its own queues and workers so it never delays email and reminders.
# "agents" runs résumé reviews (up to 10 minutes each); its worker's concurrency is the site-wide cap on
# reviews running at once.
CELERY_TASK_ROUTES = {
    "jobs.*": {"queue": env("JOBS_QUEUE", "crawl")},
    "core.translate_*": {"queue": "crawl"},
    "language.weekly_read": {"queue": "crawl"},
    "career.run_review": {"queue": "agents"},
}
# Workers log through Django's LOGGING (JSON, with the request id) instead of Celery's own format
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
CELERY_WORKER_SEND_TASK_EVENTS = False
CELERY_TASK_SEND_SENT_EVENT = False
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# A publish that cannot reach Redis fails fast instead of hanging the request; the outbox retries it.
CELERY_BROKER_TRANSPORT_OPTIONS = {"max_retries": 2, "interval_start": 0, "interval_step": 0.5, "interval_max": 1}

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "SIGNING_KEY": env("JWT_SIGNING_KEY", SECRET_KEY),
}

# ---------------------------------------------------------------------------
# REST framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticatedOrReadOnly"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
    # The BFF passes the visitor's address as the one X-Forwarded-For entry (frontend/src/server/upstream.ts);
    # Django is reachable only from the BFF and Caddy, so rate limits count per visitor, not per BFF.
    "NUM_PROXIES": int(env("TRUSTED_PROXY_COUNT", "1")),
    "DEFAULT_THROTTLE_CLASSES": [
        "apps.core.throttling.AnonThrottle",
        "apps.core.throttling.UserThrottle",
        "apps.core.throttling.ScopedThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "240/min",
        "auth": "10/min",
        "agent": "20/min",
        "concierge": "20/hour",
        "write": "30/min",
        "volunteer": "5/hour",
        "contact": "5/hour",
        "newsletter": "5/hour",
        "newsletter_link": "30/hour",
        "career": "10/hour",
        "career_tailor": "20/hour",
        "career_export": "60/hour",
        "account_export": "5/hour",
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "COAN API",
    "DESCRIPTION": "Canadian Observers and Activists Network — platform API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

# ---------------------------------------------------------------------------
# I18n
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("zh-hans", "简体中文")]
TIME_ZONE = "America/Toronto"
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]

# ---------------------------------------------------------------------------
# Wagtail
# ---------------------------------------------------------------------------
WAGTAIL_SITE_NAME = "COAN"
WAGTAILADMIN_BASE_URL = env("WAGTAILADMIN_BASE_URL", "http://localhost:8000")
WAGTAIL_I18N_ENABLED = True
WAGTAIL_CONTENT_LANGUAGES = LANGUAGES
WAGTAILSEARCH_BACKENDS = {"default": {"BACKEND": "wagtail.search.backends.database"}}
WAGTAILAPI_BASE_URL = env("WAGTAILAPI_BASE_URL", "http://localhost:8000")
WAGTAILAPI_LIMIT_MAX = 24  # the stories page asks for 24 (frontend/src/server/cms.ts); Wagtail's default is 20
WAGTAILIMAGES_EXTENSIONS = ["avif", "gif", "jpg", "jpeg", "png", "webp"]

# ---------------------------------------------------------------------------
# Static & media
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024
MAX_IMAGE_UPLOAD_BYTES = 5 * 1024 * 1024
# Applicant résumés: kept outside MEDIA_ROOT and never served publicly (staff download in the admin).
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", str(BASE_DIR / "private_media")))
MAX_RESUME_UPLOAD_BYTES = 5 * 1024 * 1024

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "1025"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", f"COAN <noreply@{SITE_DOMAIN}>")
# Where new volunteer applications are announced (Volunteer Management Department); empty = admin only.
VOLUNTEER_INBOX = env("VOLUNTEER_INBOX", "")
# Where contact-form messages are announced; empty = VOLUNTEER_INBOX, and if that is empty too, admin only.
CONTACT_INBOX = env("CONTACT_INBOX", "")

# Organisation details printed in every newsletter (from the certificate of incorporation).
ORG_NAME = env("ORG_NAME", "Canadian Observers and Activists Network")
ORG_MAILING_ADDRESS = env("ORG_MAILING_ADDRESS", "")
# Newsletter emails sent per day; the email provider's free tier is a daily cap shared with
# transactional mail, so issues to a long list go out over several days.
NEWSLETTER_DAILY_LIMIT = int(env("NEWSLETTER_DAILY_LIMIT", "80"))
# Cloudflare Turnstile on public forms (apps.core.turnstile). Empty secret = checks off (dev, tests).
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", "")
# Failed sign-ins from one address before the form asks for a Turnstile check
LOGIN_CHALLENGE_AFTER = int(env("LOGIN_CHALLENGE_AFTER", "3"))
# Settlement advisor answers per member per day that may use the model; after that, offline answers
ASSISTANT_USER_DAILY_LIMIT = int(env("ASSISTANT_USER_DAILY_LIMIT", "20"))

# Machine translation of member content (apps.core.translate). Its own share of the daily model
# budget, and the headroom it leaves for résumé reviews; past either it waits for the next day.
# Without a model key the offline model fills in placeholders ("(Sample summary.)"). Pages built from
# them may be published on a developer's machine only; anywhere else they stay drafts.
PUBLISH_OFFLINE_CONTENT = False

TRANSLATION_ENABLED = env_bool("TRANSLATION_ENABLED", True)
TRANSLATE_DAILY_SPEND_LIMIT = float(env("TRANSLATE_DAILY_SPEND_LIMIT", "0.20"))
TRANSLATE_RESERVE_FOR_REVIEWS = float(env("TRANSLATE_RESERVE_FOR_REVIEWS", "0.30"))

# ---------------------------------------------------------------------------
# Job aggregation (apps.jobs)
# ---------------------------------------------------------------------------
JOBS_CRAWL_SCHEDULE = env("JOBS_CRAWL_SCHEDULE", "daily")
if JOBS_CRAWL_SCHEDULE not in {"daily", "weekly", "six_hourly", "off"}:
    raise ImproperlyConfigured("JOBS_CRAWL_SCHEDULE must be daily, weekly, six_hourly or off")
JOBS_MODEL_ENRICHMENT = env_bool("JOBS_MODEL_ENRICHMENT", False)
# Adzuna is skipped without credentials. Check the applicable terms before enabling it.
ADZUNA_APP_ID = env("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = env("ADZUNA_APP_KEY", "")

# Language learning (apps.language): speaking practice with a local partner, slots per week
LANGUAGE_SPEAKING_WEEKLY_SLOTS = int(env("LANGUAGE_SPEAKING_WEEKLY_SLOTS", "2"))

# ---------------------------------------------------------------------------
# Domain configuration
# ---------------------------------------------------------------------------
# Fernet keys for EncryptedTextField, newest first and comma-separated. To rotate: put a new key in
# front, deploy, run `manage.py rotate_field_key`, then drop the old key. FIELD_ENCRYPTION_KEY (one key)
# is still read for existing deployments.
# Bearer token for GET /api/v1/metrics (Prometheus or Grafana Alloy). Unset: the endpoint answers 404.
METRICS_TOKEN = env("METRICS_TOKEN", "")
FIELD_ENCRYPTION_KEYS = env_list("FIELD_ENCRYPTION_KEYS", env("FIELD_ENCRYPTION_KEY", ""))
HOME_CACHE_SECONDS = int(env("HOME_CACHE_SECONDS", "60"))
EVENT_HOSTED_MIN_ATTENDEES = 3
MENTORSHIP_COMPLETION_DAYS = 90

AGENT = {
    "PROVIDER": env("LLM_PROVIDER", "auto"),  # auto | anthropic | openai | offline
    "MODEL": env("LLM_MODEL", "claude-sonnet-5-5"),
    "ANTHROPIC_API_KEY": env("ANTHROPIC_API_KEY", ""),
    "OPENAI_BASE_URL": env("OPENAI_BASE_URL", ""),
    "OPENAI_API_KEY": env("OPENAI_API_KEY", ""),
    "MAX_TOKENS": int(env("LLM_MAX_TOKENS", "1200")),
    # Extra request fields for OpenAI-compatible endpoints, as JSON. DeepSeek thinks by default, which
    # is slower, bills the reasoning tokens and ignores temperature, so its default turns thinking off;
    # an explicit LLM_EXTRA_BODY always wins.
    "EXTRA_BODY": env_json(
        "LLM_EXTRA_BODY",
        {"thinking": {"type": "disabled"}} if "deepseek.com" in env("OPENAI_BASE_URL", "") else {},
    ),
    # Named model profiles, chosen per call: fast (classification, scoring), strong (writing, review),
    # judge (verification). Each falls back to LLM_MODEL / LLM_EXTRA_BODY when not set.
    "PROFILES": {
        name: {
            "model": env(f"LLM_MODEL_{name.upper()}", "") or env("LLM_MODEL", "claude-sonnet-5-5"),
            "extra_body": env_json(f"LLM_EXTRA_BODY_{name.upper()}", None),
        }
        for name in ("fast", "strong", "judge")
    },
    # Price per million tokens for each model, and the most the whole site may spend on models per day,
    # in the currency the provider bills the account in (docs/adr/0006-model-gateway.md). Defaults are
    # DeepSeek's peak list prices in USD, read 2026-12-09 at api-docs.deepseek.com/quick_start/pricing;
    # off-peak hours cost half. "*" prices any model not listed, high on purpose.
    "PRICES": env_json(
        "LLM_PRICES",
        {
            "deepseek-flash": {"input": 0.3, "cached_input": 0.006, "output": 1.2},
            "deepseek-v4-flash": {"input": 0.3, "cached_input": 0.006, "output": 1.2},
            "deepseek-v4-pro": {"input": 1.32, "cached_input": 0.044, "output": 3.96},
            "*": {"input": 3.0, "cached_input": 0.3, "output": 15.0},
        },
    ),
    "DAILY_SPEND_LIMIT": float(env("LLM_DAILY_SPEND_LIMIT", "1.00")),
    "POLICY": env("AGENT_POLICY", "linear_ts"),  # linear_ts | linucb | epsilon_greedy
    "CRITIC_THRESHOLD": float(env("AGENT_CRITIC_THRESHOLD", "0.55")),
    "KNOWLEDGE_STALE_DAYS": 180,
}

# Chat now (apps.agent.concierge). Open to visitors without an account, so it has a small daily share of
# the model budget, leaves room for résumé reviews, and falls back to keyword matching in the browser.
CONCIERGE = {
    "ENABLED": env_bool("CONCIERGE_ENABLED", True),
    "SITE_PER_DAY": int(env("CONCIERGE_SITE_PER_DAY", "300")),
    "DAILY_SPEND": float(env("CONCIERGE_DAILY_SPEND_LIMIT", "0.10")),
    "RESERVE_FOR_REVIEWS": float(env("CONCIERGE_RESERVE_FOR_REVIEWS", "0.30")),
    "MAX_SECONDS": 12.0,
}

# Résumé review panel (apps.career). Every limit exists to cap what a run, a member and the whole
# site can spend on model calls; CAREER_REVIEWS_ENABLED=0 stops new reviews at once. A normal run sends
# about 7 requests and 22,000 tokens (docs/AGENT-PLATFORM.md §7.10); the run limits leave room for schema
# repairs and retries, and bound the worst case of a run to about 0.15 in the price currency.
CAREER_REVIEWS = {
    "ENABLED": env_bool("CAREER_REVIEWS_ENABLED", True),
    "PER_DAY": int(env("CAREER_REVIEWS_PER_DAY", "3")),
    "SITE_PER_DAY": int(env("CAREER_REVIEWS_SITE_PER_DAY", "30")),
    "RETENTION_DAYS": 30,
    # Samples per reviewer; more than 1 samples at temperature 0.7 (for evaluations, see panel.py)
    "SCORING_RUNS": int(env("CAREER_REVIEWS_SCORING_RUNS", "1")),
    "PARALLELISM": 4,
    # Before the reviewers start, send one tiny request with their shared opening turns, so the
    # provider caches them; skipped when an earlier call (usually the gap analysis) already sent them
    "WARM_CACHE": env_bool("CAREER_REVIEWS_WARM_CACHE", True),
    "MAX_CALLS": 24,
    "MAX_TOKENS": 120_000,
    "MAX_SECONDS": 480,
    # How often a run whose worker went silent is resumed from its last finished stage before it fails
    "MAX_RECOVERIES": 1,
}

# Traces of résumé reviews for an OpenTelemetry collector (apps/core/tracing.py). Empty: nothing is sent.
OTEL_EXPORTER_OTLP_ENDPOINT = env("OTEL_EXPORTER_OTLP_ENDPOINT", "")
OTEL_EXPORTER_OTLP_HEADERS = env("OTEL_EXPORTER_OTLP_HEADERS", "")

# The tailored version a member may ask for after a review: rewrite, gates, final read, at most two rounds of
# feedback. It has its own budget; a normal run sends 5-11 requests (docs/AGENT-PLATFORM.md §7.10).
CAREER_TAILORING = {
    "ENABLED": env_bool("CAREER_TAILORING_ENABLED", True),
    "SITE_PER_DAY": int(env("CAREER_TAILORING_SITE_PER_DAY", "30")),
    "MAX_TRIES": 3,  # per review; only a run that failed can be started again
    # How a tailoring preset (agent_runtime/career/presets.py) is picked: "uniform" tries each equally often,
    # "linear_ts", "linucb" or "epsilon_greedy" learn from what members kept, and a preset's name pins it.
    "POLICY": env("CAREER_TAILORING_POLICY", "uniform"),
    "MAX_PAGES": 2,
    "MAX_CALLS": 32,
    "MAX_TOKENS": 160_000,
    "MAX_SECONDS": 480,
    "REWARD": {"accepted": 0.5, "truth": 0.2, "outcome": 0.2, "cost": 1.0},
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "apps.core.logging.JsonFormatter",
        }
    },
    "filters": {"request_id": {"()": "apps.core.logging.RequestIdFilter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json", "filters": ["request_id"]}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    # httpx INFO includes request URLs, including credentials for query-authenticated feeds.
    "loggers": {"django.db.backends": {"level": "WARNING"}, "httpx": {"level": "WARNING"}},
}

# Separate from OPENAI_* (the existing DeepSeek-compatible client). Opt in per grant.
OPENAI_PROMO = {
    "confirmed": env_bool("COAN_PROMO_ONLY", False),
    "key": env("COAN_PROMO_KEY", ""),
    "organization": env("COAN_PROMO_ORG", ""),
    "project": env("COAN_PROMO_PROJECT", ""),
    "remaining": env("COAN_PROMO_USD", ""),
    "expires": env("COAN_PROMO_EXPIRES", ""),
}
COACH_PER_DAY = int(env("COACH_PER_DAY", "5"))
COACH_SITE_PER_DAY = int(env("COACH_SITE_PER_DAY", "100"))
