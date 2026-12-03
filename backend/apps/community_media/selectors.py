"""Stable, indexed read models. Shared cache contains IDs, never viewer-private flags."""

import uuid
from datetime import datetime

from django.core import signing
from django.core.cache import cache
from django.db.models import BigIntegerField, Exists, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from redis.exceptions import RedisError

from apps.core.exceptions import DomainError

from .models import CounterShard, CreatorFollow, Video, VideoLike, VideoState

SALT = "coan.media.feed.v1"


def with_viewer(query, user):
    totals = CounterShard.objects.filter(video_id=OuterRef("pk")).values("video_id")
    query = query.select_related("creator").annotate(
        like_count=Coalesce(
            Subquery(totals.annotate(n=Sum("likes")).values("n")), Value(0), output_field=BigIntegerField()
        ),
        comment_count=Coalesce(
            Subquery(totals.annotate(n=Sum("comments")).values("n")), Value(0), output_field=BigIntegerField()
        ),
    )
    if user.is_authenticated:
        return query.annotate(
            viewer_liked=Exists(VideoLike.objects.filter(video_id=OuterRef("pk"), user=user)),
            viewer_following=Exists(CreatorFollow.objects.filter(creator_id=OuterRef("creator_id"), user=user)),
        )
    return query.annotate(viewer_liked=Value(False), viewer_following=Value(False))


def feed(user, *, mode="latest", category="", cursor="", page_size=8):
    binding = {"mode": mode, "category": category, "viewer": user.pk if mode == "following" else None}
    cutoff = timezone.now()
    after = None
    if cursor:
        try:
            decoded = signing.loads(cursor, salt=SALT, max_age=3600)
            if any(decoded.get(k) != v for k, v in binding.items()) or decoded.get("v") != 1:
                raise ValueError("cursor binding")
            cutoff = datetime.fromisoformat(decoded["cutoff"])
            after = (datetime.fromisoformat(decoded["after_at"]), uuid.UUID(decoded["after_id"]))
            if cutoff.tzinfo is None or after[0].tzinfo is None or cutoff > timezone.now():
                raise ValueError("cursor timestamp")
        except (signing.BadSignature, ValueError, KeyError, TypeError) as exc:
            raise DomainError("Refresh the feed to continue.", code="invalid_cursor") from exc
    query = Video.objects.filter(state=VideoState.PUBLISHED, published_at__lte=cutoff)
    if category:
        query = query.filter(category=category)
    if mode == "following":
        query = query.filter(Exists(CreatorFollow.objects.filter(user=user, creator_id=OuterRef("creator_id"))))
    if after:
        query = query.filter(Q(published_at__lt=after[0]) | Q(published_at=after[0], id__lt=after[1]))
    ordered = query.order_by("-published_at", "-id")
    # Cache only the first anonymous/public candidate page. Visibility and relations are read again below.
    cache_key = f"media:feed:v1:{category}:{page_size}"
    cached = None
    if not cursor and mode == "latest":
        try:
            cached = cache.get(cache_key)
        except (RedisError, OSError):
            pass
    if cached:
        ids, cutoff = cached["ids"], datetime.fromisoformat(cached["cutoff"])
    else:
        ids = list(ordered.values_list("id", flat=True)[: page_size + 1])
        if not cursor and mode == "latest":
            try:
                cache.set(cache_key, {"ids": ids, "cutoff": cutoff.isoformat()}, timeout=5)
            except (RedisError, OSError):
                pass
    # A removal must be respected immediately even when candidate IDs are cached.
    rows = list(
        with_viewer(Video.objects.filter(pk__in=ids, state=VideoState.PUBLISHED), user).order_by("-published_at", "-id")
    )
    if cached and len(rows) != len(ids):
        # A cached candidate may have been removed. Refill instead of truncating pagination.
        rows = list(with_viewer(ordered.filter(published_at__lte=cutoff), user)[:page_size + 1])
    has_more = len(rows) > page_size
    rows = rows[:page_size]
    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = signing.dumps(
            {
                "v": 1,
                **binding,
                "cutoff": cutoff.isoformat(),
                "after_at": last.published_at.isoformat(),
                "after_id": str(last.id),
            },
            salt=SALT,
            compress=True,
        )
    return rows, next_cursor
