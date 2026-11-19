from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.core.exceptions import Conflict
from apps.core.tasks import queue_email
from apps.notifications.models import Notification
from apps.notifications.services import notify

from .models import Role, VolunteerApplication


def reviewers() -> list[Any]:
    """Active staff who may read volunteer applications in the admin."""
    staff = get_user_model().objects.filter(is_active=True, is_staff=True)
    return [u for u in staff if u.is_superuser or u.has_perm("volunteers.view_volunteerapplication")]


def admin_url(application: VolunteerApplication) -> str:
    path = reverse("admin:volunteers_volunteerapplication_change", args=[application.pk])
    return f"{settings.WAGTAILADMIN_BASE_URL.rstrip('/')}{path}"


@transaction.atomic
def submit_application(*, user: Any | None, lang: str, **data: Any) -> VolunteerApplication:
    """Store an application, tell the reviewers, and acknowledge it by email (sent after commit).

    The partial unique index enforces "one open application per email" even under
    concurrent double-submits; the losing request gets a 409 instead of a duplicate row.
    """
    data["roles"] = sorted(set(data["roles"]), key=[r.value for r in Role].index)
    application = VolunteerApplication(
        user=user if user and user.is_authenticated else None,
        lang="en" if lang == "en" else "zh",
        **data,
    )
    try:
        with transaction.atomic():
            application.save()
    except IntegrityError as exc:
        if application.resume:
            application.resume.delete(save=False)  # the file was written before the insert failed
        raise Conflict(
            "We already have an open application from this email address. We'll be in touch soon.",
            code="already_applied",
        ) from exc

    role_names = ", ".join(Role(r).label for r in application.roles)
    link = admin_url(application)
    resume_kind = "attached file" if application.resume else ("typed in" if application.resume_text else "none")

    # In-site notice for everyone who reviews applications (shown under Notifications).
    for reviewer in reviewers():
        notify(
            reviewer,
            Notification.Verb.VOLUNTEER_APPLICATION,
            target_type="volunteer_application",
            target_id=application.pk,
            data={"name": application.name, "roles": application.roles, "admin_url": link},
        )

    queue_email(
        "volunteer_received",
        application.email,
        application.lang,
        {"name": application.name, "roles": role_names},
    )
    team_inbox = getattr(settings, "VOLUNTEER_INBOX", "")
    if team_inbox:
        queue_email(
            "volunteer_new_application",
            team_inbox,
            "en",
            {
                "name": application.name,
                "email": application.email,
                "roles": role_names,
                "id": application.pk,
                "resume": resume_kind,
                "admin_url": link,
            },
        )
    return application
