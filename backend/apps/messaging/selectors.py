from __future__ import annotations

from typing import Any

from django.db.models import Count, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce

from .models import Conversation, Message, Participant


def conversations_for(user: Any) -> QuerySet[Conversation]:
    my_read = Participant.objects.filter(conversation=OuterRef("pk"), user=user).values("last_read_at")[:1]
    last_body = Message.objects.filter(conversation=OuterRef("pk")).order_by("-created_at").values("body")[:1]
    return (
        Conversation.objects.filter(participants__user=user)
        .annotate(my_last_read=Subquery(my_read), last_body=Subquery(last_body))
        .annotate(
            unread=Count(
                "messages",
                filter=Q(messages__created_at__gt=Coalesce(F("my_last_read"), F("created_at")))
                & ~Q(messages__sender=user),
                distinct=True,
            )
        )
        .prefetch_related("participants__user")
        .order_by(F("last_message_at").desc(nulls_last=True))
    )


def unread_message_count(user: Any) -> int:
    # Conditions in a single filter() share one join on participants, so the
    # read marker compared here is the viewer's own.
    return (
        Message.objects.exclude(sender=user)
        .filter(
            Q(conversation__participants__user=user)
            & (
                Q(conversation__participants__last_read_at__isnull=True)
                | Q(created_at__gt=F("conversation__participants__last_read_at"))
            )
        )
        .count()
    )
