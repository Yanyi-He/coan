#!/usr/bin/env bash
# Deploy one image tag on the server (docs/DEPLOY.md):   ./deploy.sh <git sha>
#
# 1. check the free disk   2. pull the images   3. dump the database (kept locally, latest only: it exists
# to undo a migration)   4. migrate in a one-off container   5. start the new tag   6. wait for /readyz.
# Any failure puts the previous tag back; a failure after the migration also restores the dump.
set -Eeuo pipefail
cd "$(dirname "$0")"

NEW_TAG=${1:?usage: deploy.sh <image tag>}
STATE=.deployed-tag
OLD_TAG=$(cat "$STATE" 2>/dev/null || true)
DUMP=dumps/pre-migrate.dump
MIGRATED=0
ENV_FILE=${ENV_FILE:-.env}
COMPOSE=(docker compose -f compose.prod.yml ${COMPOSE_EXTRA:-} --env-file "$ENV_FILE")
APP_SERVICES=(backend worker worker-crawl worker-agents beat frontend)

log() { printf '%s  %s\n' "$(date -u +%H:%M:%S)" "$*"; }
tag() { TAG=$1 "${COMPOSE[@]}" "${@:2}"; }

wait_ready() {
  for _ in $(seq 1 45); do
    if tag "$1" exec -T backend python -c \
      "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/readyz', timeout=3)" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  return 1
}

restore_dump() {
  log "restoring the database from $DUMP"
  tag "$NEW_TAG" stop "${APP_SERVICES[@]}"
  tag "$NEW_TAG" exec -T postgres psql -q -v ON_ERROR_STOP=1 -U coan -d postgres \
    -c "DROP DATABASE IF EXISTS coan WITH (FORCE)" -c "CREATE DATABASE coan OWNER coan"
  tag "$NEW_TAG" exec -T postgres pg_restore -U coan -d coan --no-owner --exit-on-error < "$DUMP"
}

rollback() {
  trap - ERR
  log "deploy of $NEW_TAG failed"
  if [[ $MIGRATED == 1 && -n $OLD_TAG && -s $DUMP ]]; then restore_dump; fi
  if [[ -n $OLD_TAG ]]; then
    log "starting the previous tag $OLD_TAG"
    tag "$OLD_TAG" up -d --remove-orphans
    wait_ready "$OLD_TAG" && log "rolled back to $OLD_TAG" || log "previous tag is not ready either: check the logs"
  fi
  exit 1
}
trap rollback ERR

[[ -f $ENV_FILE ]] || { echo "deploy/$ENV_FILE is missing (copy .env.example)"; exit 1; }
[[ ${SKIP_GIT:-0} == 1 ]] || git pull --ff-only

# A full disk stops Postgres mid-deploy, and then the rollback cannot start the stack either (seen in
# the rehearsal). Check the filesystem under the database volume before changing anything.
free_gb=$(tag "$NEW_TAG" run --rm --no-deps -T --entrypoint df postgres -Pk /var/lib/postgresql/data |
  awk 'NR == 2 { print int($4 / 1048576) }') || free_gb=0
if (( free_gb < ${MIN_FREE_GB:-3} )); then
  log "only ${free_gb} GB free under the database volume; need ${MIN_FREE_GB:-3} (docs/OPERATIONS.md, Disk)"
  exit 1
fi

log "pulling $NEW_TAG"
[[ ${SKIP_PULL:-0} == 1 ]] || tag "$NEW_TAG" pull --quiet "${APP_SERVICES[@]}" caddy cloudflared postgres redis
tag "$NEW_TAG" up -d postgres redis

mkdir -p dumps
if [[ -n $OLD_TAG ]]; then
  log "dumping the database"
  tag "$NEW_TAG" exec -T postgres pg_dump -U coan -Fc coan > "$DUMP.tmp"
  mv "$DUMP.tmp" "$DUMP"
fi

log "migrating"
MIGRATED=1
tag "$NEW_TAG" run --rm --no-deps backend python manage.py migrate --noinput

log "starting $NEW_TAG"
tag "$NEW_TAG" up -d --remove-orphans
wait_ready "$NEW_TAG"
echo "$NEW_TAG" > "$STATE"
log "deployed $NEW_TAG"

# ISR pages were prerendered when the image was built, without a backend. Request each one and poll
# until all answer from the cache: a page whose revalidate period has passed since the build
# regenerates with real data on the first request. A page built less than its period ago (5 minutes
# at most) keeps the build snapshot until the period ends (docs/DESIGN.md §2.2). Best effort.
tag "$NEW_TAG" exec -T frontend node -e '
  const routes = require("./.next/prerender-manifest.json").routes;
  const paths = Object.keys(routes).filter((p) => routes[p].initialRevalidateSeconds);
  // A new connection per request: a pooled one may already have been closed by the server
  const get = (p) => new Promise((resolve) => {
    require("http").get({ host: "127.0.0.1", port: 3000, path: p, agent: false }, (res) => {
      res.resume().on("end", () => resolve(res.headers["x-nextjs-cache"]));
    }).on("error", () => resolve("error"));
  });
  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
  (async () => {
    let states = await Promise.all(paths.map(get));
    for (let i = 0; i < 15 && !states.every((s) => s === "HIT"); i++) {
      await sleep(2000);
      states = await Promise.all(paths.map(get));
    }
    console.log(`ISR pages answering from the cache: ${states.filter((s) => s === "HIT").length} of ${paths.length}`);
  })();
' | while read -r line; do log "$line"; done || log "ISR warm-up failed; those pages regenerate on their first visit"
