from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse

from apps.core.tasks import queue_email
from apps.notifications.models import Notification
from apps.notifications.services import notify

from .models import ContactMessage


def reviewers() -> list[Any]:
    """Active staff who may read contact messages in the admin."""
    staff = get_user_model().objects.filter(is_active=True, is_staff=True)
    return [u for u in staff if u.is_superuser or u.has_perm("contact.view_contactmessage")]


def admin_url(message: ContactMessage) -> str:
    path = reverse("admin:contact_contactmessage_change", args=[message.pk])
    return f"{settings.WAGTAILADMIN_BASE_URL.rstrip('/')}{path}"


def team_inbox() -> str:
    return getattr(settings, "CONTACT_INBOX", "") or getattr(settings, "VOLUNTEER_INBOX", "")


@transaction.atomic
def submit_message(*, user: Any | None, lang: str, name: str, email: str, topic: str, message: str) -> ContactMessage:
    """Store the message, tell the staff who handle it, and acknowledge it by email (sent after commit)."""
    obj = ContactMessage.objects.create(
        user=user if user and user.is_authenticated else None,
        name=name,
        email=email,
        topic=topic,
        message=message,
        lang="en" if lang == "en" else "zh",
    )
    link = admin_url(obj)
    for reviewer in reviewers():
        notify(
            reviewer,
            Notification.Verb.CONTACT_MESSAGE,
            target_type="contact_message",
            target_id=obj.pk,
            data={"name": obj.name, "topic": obj.topic, "admin_url": link},
        )

    queue_email("contact_received", obj.email, obj.lang, {"name": obj.name})
    inbox = team_inbox()
    if inbox:
        queue_email(
            "contact_new_message",
            inbox,
            "en",
            {
                "id": obj.pk,
                "name": obj.name,
                "email": obj.email,
                "topic": obj.get_topic_display(),
                "message": obj.message,
                "admin_url": link,
            },
        )
    return obj
