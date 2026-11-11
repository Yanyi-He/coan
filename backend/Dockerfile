# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends libjpeg62-turbo zlib1g libwebp7 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app

FROM base AS deps
COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install ".[dev]"

FROM deps AS runtime
COPY . .
RUN DJANGO_SECRET_KEY=build python manage.py collectstatic --noinput --settings=config.settings.prod \
    && useradd --create-home app && chown -R app /app
USER app
EXPOSE 8000
# Production: gthread workers so the assistant's SSE streams don't block other requests.
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "8", "--worker-class", "gthread", "--timeout", "120"]
