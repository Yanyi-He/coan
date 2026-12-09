# syntax=docker/dockerfile:1.7
# Stages: deps (production packages) → runtime (the production image, gunicorn)
#         deps → dev (adds test tools; docker-compose.yml mounts the source over /app)
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends libjpeg62-turbo zlib1g libwebp7 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# Exact versions with hashes (requirements/*.lock, made by `make lock`): every build installs the same files.
FROM base AS deps
COPY requirements/base.lock requirements/
RUN pip install --require-hashes --no-deps -r requirements/base.lock

FROM deps AS dev
COPY requirements/dev.lock requirements/
RUN pip install --require-hashes --no-deps -r requirements/dev.lock
COPY . .

FROM deps AS runtime
COPY . .
# The media directories exist in the image so named volumes mounted there start out owned by `app`.
RUN DJANGO_SECRET_KEY=build FIELD_ENCRYPTION_KEYS=build-only-placeholder-key-not-used-at-runtime=== \
    python manage.py collectstatic --noinput --settings=config.settings.prod \
    && mkdir -p /app/media /app/private_media \
    && useradd --create-home --uid 10001 app && chown -R app /app
USER app
EXPOSE 8000
# gthread workers so the assistant's SSE streams don't block other requests. Settings live in gunicorn.conf.py.
CMD ["gunicorn", "config.wsgi", "-c", "config/gunicorn.conf.py"]
