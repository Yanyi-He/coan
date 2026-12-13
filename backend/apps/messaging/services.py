from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.exceptions import DomainError
from apps.core.permissions import ensure_verified
from apps.notifications.models import Notification
from apps.notifications.services import notify

from .models import Block, Conversation, Message, Participant


def _pair_key(a: int, b: int) -> str:
    low, high = sorted((a, b))
    return f"{low}:{high}"


def is_blocked(a: Any, b: Any) -> bool:
    return Block.objects.filter(Q(blocker=a, blocked=b) | Q(blocker=b, blocked=a)).exists()


def get_or_create_conversation(user: Any, other: Any) -> Conversation:
    if user.pk == other.pk:
        raise DomainError("You can't message yourself.", code="self_message")
    if is_blocked(user, other):
        raise DomainError("You can't message this member.", code="blocked", status_code=403)
    key = _pair_key(user.pk, other.pk)
    try:
        with transaction.atomic():
            convo = Conversation.objects.create(pair_key=key)
            Participant.objects.bulk_create(
                [
                    Participant(conversation=convo, user=user),
                    Participant(conversation=convo, user=other),
                ]
            )
            return convo
    except IntegrityError:
        return Conversation.objects.get(pair_key=key)


@transaction.atomic
def send_message(sender: Any, conversation: Conversation, body: str) -> Message:
    ensure_verified(sender)
    participants = list(conversation.participants.select_related("user"))
    if sender.pk not in {p.user_id for p in participants}:
        raise DomainError("Not a participant.", code="forbidden", status_code=403)
    recipient = next(p.user for p in participants if p.user_id != sender.pk)
    if is_blocked(sender, recipient):
        raise DomainError("You can't message this member.", code="blocked", status_code=403)
    message = Message.objects.create(conversation=conversation, sender=sender, body=body.strip())
    now = timezone.now()
    Conversation.objects.filter(pk=conversation.pk).update(last_message_at=now)
    Participant.objects.filter(conversation=conversation, user=sender).update(last_read_at=now)

    recipient_link = next(p for p in participants if p.user_id == recipient.pk)
    already_unread = (
        Message.objects.filter(
            conversation=conversation,
            sender=sender,
            created_at__gt=recipient_link.last_read_at or conversation.created_at,
        )
        .exclude(pk=message.pk)
        .exists()
    )
    if not recipient_link.is_muted and not already_unread:  # one notification per unread burst
        notify(
            recipient,
            Notification.Verb.NEW_MESSAGE,
            actor=sender,
            target_type="conversation",
            target_id=conversation.pk,
            data={"excerpt": message.body[:120]},
        )
    return message


def mark_read(user: Any, conversation: Conversation) -> None:
    Participant.objects.filter(conversation=conversation, user=user).update(last_read_at=timezone.now())


def toggle_block(user: Any, other: Any) -> bool:
    deleted, _ = Block.objects.filter(blocker=user, blocked=other).delete()
    if deleted:
        return False
    Block.objects.get_or_create(blocker=user, blocked=other)
    return True
