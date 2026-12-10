from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Exists, IntegerField, OuterRef, Q, QuerySet, Subquery, Value
from django.utils import timezone

from apps.core.translation import available_in

from . import ranking
from .models import Comment, ContentStatus, Post, SavedPost, Vote

TIME_WINDOWS = {"day": 1, "week": 7, "month": 30, "year": 365}


def with_viewer_state(qs: QuerySet[Post], user: Any) -> QuerySet[Post]:
    if not (user and user.is_authenticated):
        return qs.annotate(my_vote=Value(0, output_field=IntegerField()), is_saved=Value(False))
    vote = Vote.objects.filter(post=OuterRef("pk"), user=user).values("value")[:1]
    saved = SavedPost.objects.filter(post=OuterRef("pk"), user=user)
    return qs.annotate(my_vote=Subquery(vote, output_field=IntegerField()), is_saved=Exists(saved))


def post_feed(
    *,
    user: Any = None,
    community: str | None = None,
    sort: str = "hot",
    window: str = "week",
    q: str | None = None,
    author: str | None = None,
    saved: bool = False,
    flair: str | None = None,
    lang: str = "en",
) -> QuerySet[Post]:
    # Only posts that can be shown in the interface language (plus the viewer's own), filtered before
    # pagination so counts and pages are right
    qs = Post.objects.filter(available_in(lang, user=user), status=ContentStatus.PUBLISHED).select_related(
        "author", "author__point_account", "community"
    )
    if community:
        qs = qs.filter(community__slug=community)
    if author:
        qs = qs.filter(author__username__iexact=author)
    if flair:
        qs = qs.filter(flair=flair)
    if saved and user and user.is_authenticated:
        qs = qs.filter(saves__user=user)
    if q:
        q = q.strip()[:100]
        # The original text and, for posts written in the other language, their translation
        translated = Q(**{f"translations__{lang}__f__title__icontains": q}) | Q(
            **{f"translations__{lang}__f__body__icontains": q}
        )
        qs = qs.annotate(sim=TrigramSimilarity("title", q)).filter(
            Q(sim__gt=0.1) | Q(title__icontains=q) | Q(body__icontains=q) | translated
        )

    if sort == "new":
        order = ["-created_at"]
    elif sort == "top":
        days = TIME_WINDOWS.get(window)
        if days:
            qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=days))
        order = ["-score", "-created_at"]
    elif sort == "active":
        order = ["-last_activity_at"]
    elif sort == "relevance" and q:
        order = ["-sim", "-hot_rank"]
    else:
        order = ["-hot_rank"]
    if community and sort in {"hot", "new"}:
        order = ["-is_pinned", *order]
    return with_viewer_state(qs.order_by(*order), user)


def hot_posts(limit: int = 4, *, lang: str = "en") -> list[Post]:
    return list(
        Post.objects.filter(available_in(lang), status=ContentStatus.PUBLISHED, is_pinned=False)
        .select_related("author", "community")
        .order_by("-hot_rank")[:limit]
    )


def comment_tree(post: Post, *, user: Any = None, sort: str = "best") -> list[dict[str, Any]]:
    """Fetch all comments in one query and assemble the tree in Python.

    Removed/deleted comments that still have replies stay as tombstones so the
    conversation keeps its shape (as on Reddit).
    """
    comments = list(
        Comment.objects.filter(post=post).select_related("author", "author__point_account").order_by("created_at")
    )
    my_votes: dict[int, int] = {}
    if user and user.is_authenticated:
        my_votes = dict(Vote.objects.filter(user=user, comment__post=post).values_list("comment_id", "value"))

    nodes: dict[int, dict[str, Any]] = {}
    roots: list[dict[str, Any]] = []
    for c in comments:
        nodes[c.pk] = {"obj": c, "my_vote": my_votes.get(c.pk, 0), "children": []}
    for c in comments:
        node = nodes[c.pk]
        (nodes[c.parent_id]["children"] if c.parent_id in nodes else roots).append(node)

    def key(node: dict[str, Any]) -> Any:
        c: Comment = node["obj"]
        if sort == "new":
            return -c.created_at.timestamp()
        if sort == "top":
            return -c.score
        if sort == "old":
            return c.created_at.timestamp()
        return -ranking.wilson_lower_bound(c.upvotes + 1, c.downvotes)  # +1: author's implicit upvote

    def prune_and_sort(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        kept = []
        for node in items:
            node["children"] = prune_and_sort(node["children"])
            if node["obj"].status != ContentStatus.PUBLISHED and not node["children"]:
                continue
            kept.append(node)
        accepted_id = post.accepted_comment_id
        return sorted(kept, key=lambda n: (n["obj"].pk != accepted_id, key(n)))

    return prune_and_sort(roots)
