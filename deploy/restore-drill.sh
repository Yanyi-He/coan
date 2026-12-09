#!/usr/bin/env bash
# Prove the pre-migration dump can be restored, and time it (docs/OPERATIONS.md, "Recovery").
# Dumps the live database, restores it into a scratch database next to it, compares every table's
# row count, then drops the scratch database. Read-only for the live database.
#   ./restore-drill.sh                 on the server
#   ENV_FILE=rehearsal.env COMPOSE_EXTRA="-f compose.rehearsal.yml -p coan-rehearsal" TAG=rehearsal ./restore-drill.sh
set -Eeuo pipefail
cd "$(dirname "$0")"
ENV_FILE=${ENV_FILE:-.env}
COMPOSE=(docker compose -f compose.prod.yml ${COMPOSE_EXTRA:-} --env-file "$ENV_FILE")
export TAG=${TAG:-$(cat .deployed-tag 2>/dev/null || echo unknown)}
psql() { "${COMPOSE[@]}" exec -T postgres psql -U coan -v ON_ERROR_STOP=1 -qAt "$@"; }
counts() {
  psql -d "$1" -c "SELECT format('SELECT %L, count(*) FROM %I.%I', tablename, schemaname, tablename)
                   FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename" | sed 's/$/;/' | psql -d "$1"
}

mkdir -p dumps
start=$(date +%s)
"${COMPOSE[@]}" exec -T postgres pg_dump -U coan -Fc coan > dumps/drill.dump
dumped=$(date +%s)
psql -d postgres -c "DROP DATABASE IF EXISTS coan_drill" -c "CREATE DATABASE coan_drill OWNER coan"
"${COMPOSE[@]}" exec -T postgres pg_restore -U coan -d coan_drill --no-owner --exit-on-error < dumps/drill.dump
restored=$(date +%s)
if diff <(counts coan) <(counts coan_drill) > dumps/drill.diff; then result=identical; else result="DIFFERENT (dumps/drill.diff)"; fi
tables=$(counts coan | wc -l | tr -d ' ')
rows=$(counts coan | awk -F'|' '{s += $2} END {print s}')
psql -d postgres -c "DROP DATABASE coan_drill"
echo "dump $(du -h dumps/drill.dump | cut -f1) in $((dumped - start)) s; restore in $((restored - dumped)) s;" \
     "$tables tables, $rows rows: $result"
rm -f dumps/drill.dump
[[ $result == identical ]]
