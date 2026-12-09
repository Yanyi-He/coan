import json
import logging
from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from apps.core import tasking
from apps.core.logging import JsonFormatter, request_id_var


@pytest.mark.django_db
def test_metrics_need_the_token_and_cover_requests_and_state(settings):
    client = APIClient()
    settings.METRICS_TOKEN = ""
    assert client.get("/api/v1/metrics").status_code == 404  # off unless a token is configured
    settings.METRICS_TOKEN = "scrape-token"
    assert client.get("/api/v1/metrics", HTTP_AUTHORIZATION="Bearer wrong").status_code == 404
    client.get("/api/v1/home")
    body = client.get("/api/v1/metrics", HTTP_AUTHORIZATION="Bearer scrape-token").content.decode()
    assert 'route="api/v1/home",status="2xx"}' in body
    assert "api/v1/healthz" not in body  # probes are not traffic
    for source in ("reviews", "outbox", "spend", "database", "disk"):
        assert f'coan_metrics_source_up{{source="{source}"}} 1.0' in body
    for name in (
        "coan_review_active",
        "coan_review_queue_wait_seconds",
        "coan_outbox_pending",
        "coan_llm_spend_limit",
        "coan_db_connections",
        "coan_disk_free_bytes",
    ):
        assert name in body


def test_a_task_runs_under_the_request_id_that_published_it():
    token = request_id_var.set("req-abcdef12")
    headers: dict = {}
    tasking.stamp(headers=headers)
    request_id_var.reset(token)
    assert headers["request_id"] == "req-abcdef12" and headers["published_at"] > 0

    task = SimpleNamespace(name="core.send_email", request=SimpleNamespace(headers=headers, delivery_info={}))
    tasking.bind(task_id="task-1", task=task)
    assert request_id_var.get() == "req-abcdef12"
    tasking.unbind(task_id="task-1")
    assert request_id_var.get() == "-"


def test_log_extras_become_json_fields():
    record = logging.LogRecord("career", logging.INFO, __file__, 1, "career.run_finished", None, None)
    record.review, record.cost = "r-1", 0.0123
    payload = json.loads(JsonFormatter().format(record))
    assert payload["msg"] == "career.run_finished" and payload["review"] == "r-1" and payload["cost"] == 0.0123
