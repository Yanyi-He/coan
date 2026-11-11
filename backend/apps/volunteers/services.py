from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.core.exceptions import Conflict
from apps.core.tasks import queue_email

from .models import Role, VolunteerApplication


@transaction.atomic
def submit_application(*, user: Any | None, lang: str, **data: Any) -> VolunteerApplication:
    """Store an application and acknowledge it by email (sent after commit).

    The partial unique index enforces "one open application per email" even under
    concurrent double-submits; the losing request gets a 409 instead of a duplicate row.
    """
    data["roles"] = sorted(set(data["roles"]), key=[r.value for r in Role].index)
    try:
        with transaction.atomic():
            application = VolunteerApplication.objects.create(
                user=user if user and user.is_authenticated else None,
                lang="en" if lang == "en" else "zh",
                **data,
            )
    except IntegrityError as exc:
        raise Conflict(
            "We already have an open application from this email address. We'll be in touch soon.",
            code="already_applied",
        ) from exc

    role_names = ", ".join(Role(r).label for r in application.roles)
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
            {"name": application.name, "email": application.email, "roles": role_names, "id": application.pk},
        )
    return application
