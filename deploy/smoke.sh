#!/usr/bin/env bash
# Check a deployed stack the way visitors, crawlers and the operator reach it (docs/DEPLOY.md).
# Exits non-zero if any check fails.
#   rehearsal or CI:  ./smoke.sh                                    (Caddy on 127.0.0.1:8080)
#   production:       BASE=https://<site host> ENV_FILE=.env ./smoke.sh
# Against production it skips the checks that need direct access to Caddy (forged client addresses,
# the admin host, metrics) and never starts a review.
set -Euo pipefail
cd "$(dirname "$0")"

BASE=${BASE:-http://127.0.0.1:8080}
if [[ $BASE == http://127.0.0.1* || $BASE == http://localhost* ]]; then
  LOCAL=1 ENV_FILE=${ENV_FILE:-rehearsal.env} COMPOSE_EXTRA=${COMPOSE_EXTRA--f compose.rehearsal.yml -p coan-rehearsal}
else
  LOCAL=0 ENV_FILE=${ENV_FILE:-.env} COMPOSE_EXTRA=${COMPOSE_EXTRA-}
fi
COMPOSE=(docker compose -f compose.prod.yml ${COMPOSE_EXTRA} --env-file "$ENV_FILE")
export TAG=${TAG:-$(cat .deployed-tag 2>/dev/null || echo unknown)}

setting() { sed -n "s/^$1=//p" "$ENV_FILE" | head -1 | sed -e 's/^"//' -e 's/"$//'; }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
is() { [[ $1 == "$2" ]]; }
has() { grep -qiE -- "$2" <<<"$1"; }
lacks() { ! grep -qiE -- "$2" <<<"$1"; }
failures=0
check() {
  local name=$1
  shift
  if "$@"; then printf '  ok    %s\n' "$name"; else printf '  FAIL  %s\n' "$name"; failures=$((failures + 1)); fi
}

echo "edge: $BASE"
check "/healthz reports the database and the cache" has "$(curl -s "$BASE/healthz")" '"db": ?"ok".*"cache": ?"ok"'
if [[ $LOCAL == 1 ]]; then  # probes inside the server (load tests, a local uptime agent) send their own host
  check "/healthz answers whatever host the probe sends" is "$(code -H "Host: probe.invalid" "$BASE/healthz")" 200
fi
for page in /en /zh /en/about /en/forum /en/events /en/employment /en/language /zh/mentorship /zh/shop; do
  check "page $page answers 200" is "$(code "$BASE$page")" 200
done
check "a page without data is served from the cache" has "$(curl -sI "$BASE/en/about")" '^x-nextjs-cache: (HIT|STALE)'
headers=$(curl -sI "$BASE/zh")
for h in "strict-transport-security: max-age" "x-content-type-options: nosniff" "x-frame-options: deny" \
  "referrer-policy:" "permissions-policy:" "x-request-id:"; do
  check "header $h" has "$headers" "^$h"
done
check "no x-powered-by header" lacks "$headers" "^x-powered-by"
site=$(setting SITE_URL)
check "robots.txt points at SITE_URL ($site)" has "$(curl -s "$BASE/robots.txt")" "^Sitemap: $site/sitemap.xml"
for path in /django-admin/ /cms/ /api/v1/metrics; do
  check "$path is not served on the public host" is "$(code "$BASE$path")" 404
done
big=$(mktemp)
head -c 9000000 /dev/zero >"$big"
check "a 9 MB upload is refused (413)" is "$(code -X POST -H "Origin: $BASE" -H 'Content-Type: application/octet-stream' \
  --data-binary @"$big" "$BASE/api/bff/career/reviews")" 413
rm -f "$big"

if [[ $LOCAL == 1 ]]; then
  # Caddy takes the visitor's address from CF-Connecting-IP (set by Cloudflare in production).
  a="203.0.113.$((RANDOM % 254 + 1))" b="198.51.100.$((RANDOM % 254 + 1))"
  codes=$(for _ in $(seq 1 65); do code -H "CF-Connecting-IP: $a" "$BASE/api/bff/home"; echo; done)
  check "one visitor over 60 requests a minute is limited (429)" has "$codes" "^429$"
  check "another visitor is not affected" is "$(code -H "CF-Connecting-IP: $b" "$BASE/api/bff/home")" 200

  admin=(-H "Host: $(setting ADMIN_HOST)")
  check "the admin host serves the Django admin" is "$(code "${admin[@]}" "$BASE/django-admin/login/")" 200
  check "metrics refuse a request without the token" is "$(code "${admin[@]}" "$BASE/api/v1/metrics")" 404
  metrics=$(curl -s "${admin[@]}" -H "Authorization: Bearer $(setting METRICS_TOKEN)" "$BASE/api/v1/metrics")
  check "metrics include the request histogram" has "$metrics" "^coan_http_request_duration_seconds_bucket"
  check "metrics: every state source answered" lacks "$metrics" '^coan_metrics_source_up\{.*\} 0'

  if [[ $(setting LLM_PROVIDER) == offline ]]; then
    echo "review: offline model, through the outbox, the agents queue and worker-agents"
    result=$("${COMPOSE[@]}" exec -T backend python manage.py shell -c "$(cat <<'PY'
import io, time, uuid
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from docx import Document
from apps.career import services
from apps.career.models import ResumeReview

LINES = [
    "Alex Sample", "alex.sample@example.com | (416) 555-0100", "EXPERIENCE",
    "Software Developer, Example Corp    Jan 2023 - Present",
    "- Built REST APIs in Python and Django serving 2 million requests per day",
    "- Deployed services to AWS with Docker and cut release time by half",
    "- Wrote SQL reports in PostgreSQL for the finance team every month",
    "EDUCATION", "BSc Computer Science, Sample University    2016 - 2020",
    "SKILLS", "Python, Django, SQL, Docker, AWS, Git",
]
JD = """Backend Developer
Requirements
- 3+ years of experience with Python and Django
- Experience with AWS and Docker
- Strong SQL skills (PostgreSQL)
- Experience with Kubernetes in production
Nice to have
- Familiarity with Kafka
"""
tag = uuid.uuid4().hex[:8]
user = get_user_model().objects.create_user(
    username=f"smoke-{tag}", email=f"smoke-{tag}@example.com", password=None, email_verified_at=timezone.now()
)
doc = Document()
for line in LINES:
    doc.add_paragraph(line)
buf = io.BytesIO()
doc.save(buf)
start = time.monotonic()
try:
    review = services.create_review(
        user=user, upload=SimpleUploadedFile("Sample CV.docx", buf.getvalue()), jd_text=JD, job=None, lang="en"
    )
    while review.status in ResumeReview.ACTIVE and time.monotonic() - start < 120:
        time.sleep(1)
        review.refresh_from_db()
    print("SMOKE", review.status, review.error_code or "-", f"{time.monotonic() - start:.1f}s", len(review.artifacts), "stages")
    services.delete_review(review)
finally:
    user.delete()
PY
)" 2>&1 | sed -n 's/^SMOKE //p')
    check "a review runs end to end ($result)" has "$result" "^succeeded"
  fi
fi

echo
if ((failures)); then
  echo "$failures check(s) failed"
  exit 1
fi
echo "all checks passed"
