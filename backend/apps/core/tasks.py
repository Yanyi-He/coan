from __future__ import annotations

from typing import Any

from celery import shared_task

from . import emails


@shared_task(
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=6,
    name="core.send_email",
)
def send_email_task(
    template: str,
    to: list[str],
    lang: str = "en",
    context: dict[str, Any] | None = None,
    attachments: list[dict[str, str]] | None = None,
) -> int:
    message = emails.EmailMessage(
        template=template,
        to=to,
        lang=lang,
        context=context or {},
        attachments=[emails.Attachment(**a) for a in (attachments or [])],
    )
    return emails.send(message)


def queue_email(
    template: str, to: str, lang: str, context: dict[str, Any], attachments: list[dict[str, str]] | None = None
) -> None:
    """Enqueue after the surrounding transaction commits."""
    from django.db import transaction

    transaction.on_commit(lambda: send_email_task.delay(template, [to], lang, context, attachments or []))
