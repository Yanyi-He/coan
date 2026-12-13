#!/usr/bin/env bash
# Run the production stack on this machine (docs/DEPLOY.md): build both images, deploy them with
# deploy.sh exactly as on the server, then print container memory. Needs only Docker.
set -Eeuo pipefail
cd "$(dirname "$0")"
TAG=${TAG:-rehearsal}
ENV_FILE=rehearsal.env

secret() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "${1:-40}"; }
if [[ ! -f $ENV_FILE ]]; then
  fernet=$(docker run --rm python:3.12-slim python -c "import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
  cat > "$ENV_FILE" <<ENV
SITE_HOST=localhost
ADMIN_HOST=admin.localhost
TUNNEL_TOKEN=unused-in-rehearsal
POSTGRES_PASSWORD=$(secret)
REDIS_PASSWORD=$(secret)
DJANGO_SECRET_KEY=$(secret 60)
JWT_SIGNING_KEY=$(secret 60)
DJANGO_ALLOWED_HOSTS=backend,admin.localhost,localhost
DJANGO_CSRF_TRUSTED_ORIGINS=https://admin.localhost
SITE_URL=https://localhost
SITE_DOMAIN=coan.example
WAGTAILADMIN_BASE_URL=https://admin.localhost
FIELD_ENCRYPTION_KEYS=$fernet
METRICS_TOKEN=$(secret)
EMAIL_HOST=mailpit
EMAIL_PORT=1025
EMAIL_USE_TLS=0
DEFAULT_FROM_EMAIL="COAN <noreply@coan.example>"
LLM_PROVIDER=offline
# Cloudflare's published Turnstile test keys: the widget always passes and siteverify accepts its token
TURNSTILE_SITE_KEY=1x00000000000000000000AA
TURNSTILE_SECRET_KEY=1x0000000000000000000000000000000AA
ENV
  echo "wrote $ENV_FILE"
fi

# Its own project name, so nothing here touches the development stack's containers or volumes.
# PIN_CPUS=1 runs every container on CPUs 0 and 1, like the 2-vCPU server (compose.two-cpus.yml).
EXTRA="-f compose.rehearsal.yml${PIN_CPUS:+ -f compose.two-cpus.yml} -p coan-rehearsal"
COMPOSE=(docker compose -f compose.prod.yml $EXTRA --env-file "$ENV_FILE")
TAG=$TAG "${COMPOSE[@]}" build backend frontend
TAG=$TAG "${COMPOSE[@]}" up -d mailpit
TAG=$TAG ENV_FILE=$ENV_FILE COMPOSE_EXTRA="$EXTRA" SKIP_GIT=1 SKIP_PULL=1 ./deploy.sh "$TAG"
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' | grep -E 'NAME|coan-rehearsal'
