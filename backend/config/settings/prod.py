from django.core.exceptions import ImproperlyConfigured

from config.env import env

from .base import *  # noqa: F403

DEBUG = False

if not FIELD_ENCRYPTION_KEYS:  # noqa: F405
    raise ImproperlyConfigured("Set FIELD_ENCRYPTION_KEYS: production never derives the field key from SECRET_KEY.")

# TLS ends at Cloudflare; the only way in is the tunnel, and Caddy sets X-Forwarded-Proto for it
# (deploy/Caddyfile). The BFF reaches Django over the internal network, so Django itself never
# redirects to HTTPS: a redirect there would send the BFF and health checks to a port nobody serves.
# In-container probes (the Docker healthcheck, deploy.sh) call 127.0.0.1; nothing outside the host can.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "127.0.0.1"]  # noqa: F405
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env("DJANGO_SSL_REDIRECT", "0") == "1"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

if not TURNSTILE_SECRET_KEY and env("TURNSTILE_DISABLED", "0") != "1":  # noqa: F405
    raise ImproperlyConfigured(
        "Set TURNSTILE_SECRET_KEY (Cloudflare's test secret works for rehearsals) or TURNSTILE_DISABLED=1."
    )

if dsn := env("SENTRY_DSN"):
    import sentry_sdk

    # Request bodies carry questions, résumés and form text: never send them with error reports
    sentry_sdk.init(dsn=dsn, traces_sample_rate=0.1, send_default_pii=False, max_request_body_size="never")
