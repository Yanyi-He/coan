from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.db import connection
from django.db.models import Sum
from django.utils import timezone

from apps.community_media import interactions, selectors
from apps.community_media.models import CounterShard, CreatorFollow, Video, VideoComment, VideoLike
from apps.core.exceptions import Conflict, DomainError


@pytest.mark.django_db
def test_feed_cursor_ties_insertions_and_filter_binding(make_video, make_user):
    user = make_user()
    timestamp = timezone.now() - timedelta(minutes=1)
    for _ in range(7):
        make_video(published_at=timestamp)
    first, cursor = selectors.feed(user, page_size=3)
    make_video(published_at=timezone.now())
    second, cursor2 = selectors.feed(user, page_size=3, cursor=cursor)
    third, _ = selectors.feed(user, page_size=3, cursor=cursor2)
    assert len({v.id for v in first + second + third}) == 7
    with pytest.raises(DomainError):
        selectors.feed(user, page_size=3, cursor=cursor, category="careers")
    with pytest.raises(DomainError):
        selectors.feed(user, cursor=cursor + "tampered")


@pytest.mark.django_db
def test_shared_cache_does_not_share_likes_or_hidden_videos(make_video, make_user):
    video = make_video()
    a, b = make_user(), make_user()
    interactions.set_like(a, video.id, True)
    assert selectors.feed(a)[0][0].viewer_liked
    assert not selectors.feed(b)[0][0].viewer_liked
    assert not selectors.feed(AnonymousUser())[0][0].viewer_liked
    Video.objects.filter(pk=video.id).update(state="withdrawn")
    assert selectors.feed(a)[0] == []


@pytest.mark.django_db
def test_following_and_idempotent_comment(make_video, make_user):
    user = make_user()
    followed = make_video()
    make_video()
    interactions.set_follow(user, followed.creator_id, True)
    interactions.set_follow(user, followed.creator_id, True)
    assert CreatorFollow.objects.count() == 1
    assert [v.id for v in selectors.feed(user, mode="following")[0]] == [followed.id]
    first = interactions.add_comment(user, followed.id, "comment-request-1", "Hello neighbour")
    again = interactions.add_comment(user, followed.id, "comment-request-1", "Hello neighbour")
    assert first.id == again.id
    with pytest.raises(Conflict):
        interactions.add_comment(user, followed.id, "comment-request-1", "Changed text")
    interactions.remove_comment(user, first.id)
    interactions.remove_comment(user, first.id)
    assert VideoComment.objects.count() == 1
    assert CounterShard.objects.aggregate(n=Sum("comments"))["n"] == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_likes_and_unlikes_are_exact(make_video, make_user):
    user = make_user()
    video = make_video()

    def attempt(liked):
        try:
            interactions.set_like(user, video.id, liked)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(attempt, [True] * 48))
    assert VideoLike.objects.filter(video=video).count() == 1
    assert CounterShard.objects.filter(video=video).aggregate(n=Sum("likes"))["n"] == 1
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(attempt, [False] * 48))
    assert VideoLike.objects.filter(video=video).count() == 0
    assert CounterShard.objects.filter(video=video).aggregate(n=Sum("likes"))["n"] == 0
