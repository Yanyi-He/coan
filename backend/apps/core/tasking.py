"""Celery hooks: request ids follow work into tasks, and every task logs how long it waited.

A task published while serving a request carries that request's id (the outbox stores it with the
message), so one id ties the page view, the API call and the work it caused together in the logs.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from celery.signals import before_task_publish, task_postrun, task_prerun

from .logging import request_id_var
from .tasks import task_header

log = logging.getLogger("apps.core.tasks")
_tokens: dict[str, Any] = {}


@before_task_publish.connect
def stamp(headers: dict[str, Any] | None = None, **_: Any) -> None:
    if headers is None:
        return
    rid = request_id_var.get()
    if rid and rid != "-":
        headers.setdefault("request_id", rid)
    headers.setdefault("published_at", time.time())


@task_prerun.connect
def bind(task_id: str | None = None, task: Any = None, **_: Any) -> None:
    if task is None or task_id is None:
        return
    rid = task_header(task.request, "request_id") or f"task-{task_id[:12]}"
    _tokens[task_id] = request_id_var.set(str(rid)[:64])
    published = task_header(task.request, "published_at")
    if published:
        wait_ms = max(0, int((time.time() - float(published)) * 1000))
        queue = (getattr(task.request, "delivery_info", None) or {}).get("routing_key", "")
        log.info("task.started", extra={"task": task.name, "queue": queue, "queue_wait_ms": wait_ms})


@task_postrun.connect
def unbind(task_id: str | None = None, **_: Any) -> None:
    token = _tokens.pop(task_id or "", None)
    if token is not None:
        request_id_var.reset(token)
