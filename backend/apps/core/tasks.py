from __future__ import annotations

from typing import Any

from celery import shared_task
from django.core.cache import cache

from . import emails

SENT_MARK_SECONDS = 7 * 24 * 3600


def task_header(request: Any, name: str) -> Any:
    """A custom message header: Celery exposes them on the request, or under request.headers."""
    return getattr(request, name, None) or (getattr(request, "headers", None) or {}).get(name)


@shared_task(
    bind=True,
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=6,
    name="core.send_email",
)
def send_email_task(
    self: Any,
    template: str,
    to: list[str],
    lang: str = "en",
    context: dict[str, Any] | None = None,
    attachments: list[dict[str, str]] | None = None,
) -> int:
    # The outbox delivers at least once; its message id makes a second delivery of the same email a no-op.
    outbox_id = task_header(self.request, "outbox_id")
    mark = f"email:sent:{outbox_id}" if outbox_id else None
    if mark and cache.get(mark):
        return 0
    message = emails.EmailMessage(
        template=template,
        to=to,
        lang=lang,
        context=context or {},
        attachments=[emails.Attachment(**a) for a in (attachments or [])],
    )
    sent = emails.send(message)
    if mark:
        cache.set(mark, 1, SENT_MARK_SECONDS)
    return sent


def queue_email(
    template: str, to: str, lang: str, context: dict[str, Any], attachments: list[dict[str, str]] | None = None
) -> None:
    """Send through the transactional outbox: the email goes out if and only if the surrounding transaction commits."""
    from . import outbox

    outbox.publish("core.send_email", template, [to], lang, context, attachments or [])


@shared_task(name="core.outbox_relay")
def outbox_relay() -> dict[str, int]:
    from . import outbox

    return outbox.relay()


@shared_task(bind=True, name="core.translate_item", max_retries=3)
def translate_item(self: Any, label: str, pk: int, lang: str) -> str:
    """Translate one member-written item into `lang` (apps.core.translate). A model outage is retried
    with backoff; after that the backlog sweep picks the item up again."""
    from agent_runtime.gateway import ModelUnavailable

    from . import translate

    try:
        return translate.run(label, pk, lang)
    except ModelUnavailable as exc:
        if self.request.retries >= self.max_retries:
            return "unavailable"
        raise self.retry(exc=exc, countdown=60 * 4**self.request.retries) from exc


@shared_task(name="core.translate_backlog")
def translate_backlog(limit: int = 100) -> int:
    from . import translate

    return translate.backlog(limit)


ALIVE_FILE = "/tmp/worker-alive"


@shared_task(name="core.ping", ignore_result=True)
def ping() -> None:
    """Beat sends one to every queue each minute; a worker's healthcheck reads this file's age."""
    from pathlib import Path

    Path(ALIVE_FILE).touch()
