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
# Long-running work gets its own queues and workers so it never delays email and reminders
CELERY_TASK_ROUTES = {
    "jobs.*": {"queue": "crawl"},
    "language.weekly_read": {"queue": "crawl"},
}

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
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "240/min",
        "auth": "10/min",
        "agent": "20/min",
        "write": "30/min",
        "translate": "30/min",
        "volunteer": "5/hour",
        "contact": "5/hour",
        "newsletter": "5/hour",
        "newsletter_link": "30/hour",
        "career": "10/hour",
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

# ---------------------------------------------------------------------------
# Job aggregation (apps.jobs)
# ---------------------------------------------------------------------------
# Adzuna API keys; the Adzuna source stays inactive until COAN has agreed Adzuna's terms
ADZUNA_APP_ID = env("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = env("ADZUNA_APP_KEY", "")

# Language learning (apps.language): speaking practice with a local partner, slots per week
LANGUAGE_SPEAKING_WEEKLY_SLOTS = int(env("LANGUAGE_SPEAKING_WEEKLY_SLOTS", "2"))

# ---------------------------------------------------------------------------
# Domain configuration
# ---------------------------------------------------------------------------
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", "")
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
    # Extra request fields for OpenAI-compatible endpoints, as JSON (e.g. DeepSeek's thinking switch)
    "EXTRA_BODY": env_json("LLM_EXTRA_BODY", {}),
    # Named model profiles, chosen per call: fast (classification, scoring), strong (writing, review),
    # judge (verification). Each falls back to LLM_MODEL / LLM_EXTRA_BODY when not set.
    "PROFILES": {
        name: {
            "model": env(f"LLM_MODEL_{name.upper()}", "") or env("LLM_MODEL", "claude-sonnet-5-5"),
            "extra_body": env_json(f"LLM_EXTRA_BODY_{name.upper()}", None),
        }
        for name in ("fast", "strong", "judge")
    },
    "POLICY": env("AGENT_POLICY", "linear_ts"),  # linear_ts | linucb | epsilon_greedy
    "CRITIC_THRESHOLD": float(env("AGENT_CRITIC_THRESHOLD", "0.55")),
    "KNOWLEDGE_STALE_DAYS": 180,
}

# Résumé review panel (apps.career). Every limit exists to cap what a run, a member and the whole
# site can spend on model calls; CAREER_REVIEWS_ENABLED=0 stops new reviews at once.
CAREER_REVIEWS = {
    "ENABLED": env_bool("CAREER_REVIEWS_ENABLED", True),
    "PER_DAY": int(env("CAREER_REVIEWS_PER_DAY", "3")),
    "SITE_PER_DAY": int(env("CAREER_REVIEWS_SITE_PER_DAY", "30")),
    "RETENTION_DAYS": 30,
    "SCORING_RUNS": int(env("CAREER_REVIEWS_SCORING_RUNS", "3")),
    "PARALLELISM": 4,
    "MAX_CALLS": 40,
    "MAX_TOKENS": 200_000,
    "MAX_SECONDS": 480,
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
    "loggers": {"django.db.backends": {"level": "WARNING"}},
}
