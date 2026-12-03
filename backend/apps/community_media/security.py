import secrets

from django.conf import settings
from redis import Redis
from redis.exceptions import RedisError
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework.permissions import BasePermission

from apps.core.exceptions import DomainError

from .config import option

# Atomic fixed-window limits. Redis executes INCR + expiry as one operation across web replicas.
LIMIT_SCRIPT = """
local n = redis.call('INCRBY', KEYS[1], ARGV[1])
if n == tonumber(ARGV[1]) then redis.call('EXPIRE', KEYS[1], ARGV[2]) end
return {n, redis.call('TTL', KEYS[1])}
"""


def enforce_limit(request, scope, maximum, *, cost=1):
    if not option("RATE_LIMIT_ENABLED"):
        return
    actor = (
        f"user:{request.user.pk}"
        if request.user.is_authenticated
        else f"ip:{request.META.get('REMOTE_ADDR', 'unknown')}"
    )
    # Request addresses are rate-limit keys only, never playback analytics or application logs.
    import hashlib

    actor = hashlib.sha256(actor.encode()).hexdigest()[:32]
    try:
        client = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.5, socket_timeout=0.5)
        count, ttl = client.eval(LIMIT_SCRIPT, 1, f"coan:media:limit:{scope}:{actor}", cost, 60)
    except RedisError as exc:
        raise DomainError("Please try again shortly.", code="media_limit_unavailable", status_code=503) from exc
    finally:
        if "client" in locals():
            client.close()
    if count > maximum:
        raise Throttled(wait=max(1, ttl))


class WorkerAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "MediaWorker"

    def authenticate(self, request):
        expected = option("WORKER_SECRET")
        supplied = request.headers.get("X-Media-Worker-Key", "")
        if not expected or not supplied or not secrets.compare_digest(expected, supplied):
            raise AuthenticationFailed("Invalid media worker credential.")
        return None, "media-worker"


class IsMediaWorker(BasePermission):
    def has_permission(self, request, view):
        return request.auth == "media-worker"
