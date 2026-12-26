"""The optional trace export: what is sent, in which form, and what never is."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from unittest import mock

import httpx
import pytest
from django.test import override_settings

from apps.career import tasks, trace
from apps.career.models import ResumeReview
from apps.core import tracing
from apps.core.models import OutboxMessage

from .test_reviews import member as member
from .test_reviews import private_media as private_media
from .test_tailoring import YES, tailor
from .test_tailoring import reviewed as reviewed

pytestmark = pytest.mark.django_db(transaction=True)
COLLECTOR = override_settings(
    OTEL_EXPORTER_OTLP_ENDPOINT="http://collector:4318/", OTEL_EXPORTER_OTLP_HEADERS="authorization=Basic x, a=b"
)


def test_nothing_is_sent_unless_a_collector_is_set(reviewed):
    _, review = reviewed
    assert not OutboxMessage.objects.filter(task="career.export_trace").exists()
    with mock.patch("httpx.post") as post:
        assert tasks.export_trace(str(review.pk)) == 0
    post.assert_not_called()


def with_calls(review):
    """Offline runs make no model calls: add one good and one failed row under the panel."""
    at = int(review.events.first().created_at.timestamp() * 1000)
    row = {
        "at": at, "stage": "panel", "agent": "hr", "profile": "strong", "model": "some-model", "prompt": "abc",
        "input_tokens": 900, "cached_input_tokens": 700, "output_tokens": 80, "cost": 0.001, "attempts": 1,
        "ok": True, "latency_ms": 1200,
    }  # fmt: skip
    old = {k: v for k, v in row.items() if k != "at"}  # written before rows had a time
    review.usage = {"rows": [row, row | {"agent": "hm", "ok": False}, old]}
    review.save(update_fields=["usage"])


def test_a_run_becomes_a_tree_of_stages_and_calls(reviewed):
    _, review = reviewed
    with_calls(review)
    spans = {s.name: s for s in trace.spans(review)}
    root = spans["resume_review"]
    assert root.parent == "" and root.trace_id == review.pk.hex and len(root.id) == 16
    assert {"intake", "analyze_jd", "gap", "fit", "panel", "chair"} <= set(spans)
    assert all(s.parent == root.id for n, s in spans.items() if n in ("intake", "panel", "chair"))
    assert root.start <= spans["intake"].start <= spans["intake"].end <= spans["chair"].end <= root.end
    calls = [s for s in trace.spans(review) if s.kind == tracing.CLIENT]
    assert [c.error for c in calls] == ["", "invalid_output"]
    assert all(c.parent == spans["panel"].id and c.end - c.start == timedelta(seconds=1.2) for c in calls)
    assert calls[0].attributes["gen_ai.usage.cache_read.input_tokens"] == 700
    assert [s.id for s in trace.spans(review)] == [s.id for s in trace.spans(review)]  # sent twice: same spans


def test_the_second_part_is_a_run_of_its_own_in_the_same_trace(reviewed):
    client, review = reviewed
    first = trace.spans(review)[0]
    tailor(client, review, **YES)
    review.refresh_from_db()
    spans = trace.spans(review)
    assert spans[0].name == "resume_tailor" and spans[0].trace_id == first.trace_id and spans[0].id != first.id
    assert "rewrite" in {s.name for s in spans} and "panel" not in {s.name for s in spans}
    assert spans[0].attributes["coan.preset"] == review.inputs["choice"]["preset"]


@COLLECTOR
def test_the_request_follows_the_protocol_and_holds_no_text(reviewed, member):
    _, review = reviewed
    with_calls(review)
    ok = httpx.Response(200, request=httpx.Request("POST", "http://collector"))
    with mock.patch("httpx.post", return_value=ok) as post:
        assert tasks.export_trace(str(review.pk)) == len(trace.spans(review))
    (url,), sent = post.call_args
    assert url == "http://collector:4318/v1/traces"
    assert sent["headers"] == {"authorization": "Basic x", "a": "b"}
    span = sent["json"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    assert set(span) >= {"traceId", "spanId", "name", "kind", "startTimeUnixNano", "endTimeUnixNano", "attributes"}
    assert isinstance(span["startTimeUnixNano"], str) and span["startTimeUnixNano"].isdigit()
    text = json.dumps(sent["json"]).lower()
    lines = [line for _, line in ResumeReview.objects.get(pk=review.pk).artifacts["intake"]["ir"].items() if line]
    assert lines and member.username.lower() not in text and "rest api" not in text and "kubernetes" not in text


@COLLECTOR
def test_a_finished_run_publishes_its_trace(reviewed):
    client, review = reviewed
    with mock.patch("apps.career.tasks.tracing.send") as send:
        tailor(client, review, **YES)
    assert OutboxMessage.objects.filter(task="career.export_trace", args=[str(review.pk)]).count() == 1
    assert send.call_count == 1


def test_times_and_values_are_encoded_exactly():
    at = datetime(2026, 12, 21, 12, 0, 0, 123456, tzinfo=UTC)
    span = tracing.Span(
        "0" * 32, "1" * 16, "x", at, at - timedelta(seconds=1), attributes={"n": 3, "f": 0.5, "b": True}
    )
    out = span.as_json()
    assert out["startTimeUnixNano"] == out["endTimeUnixNano"]  # a clock that went back never gives a negative span
    assert out["startTimeUnixNano"].endswith("123456000")
    assert [a["value"] for a in out["attributes"]] == [{"intValue": "3"}, {"doubleValue": 0.5}, {"boolValue": True}]


@COLLECTOR
def test_a_delayed_export_uses_the_original_phase_and_event_times(reviewed):
    client, review = reviewed
    last = review.events.last()
    assert last.payload["phase"] == "review"
    with mock.patch("apps.career.tasks.tracing.send") as send:
        tailor(client, review, **YES)
        tasks.export_trace(str(review.pk), first_seq=1, last_seq=last.seq)
    (spans,) = send.call_args.args
    assert spans[0].name == "resume_review" and spans[0].end == last.created_at
    assert spans[0].attributes["coan.preset"] == "" and spans[0].attributes["coan.status"] == "succeeded"
    assert spans[0].attributes["coan.attempt"] == last.payload["attempt"]
    assert "rewrite" not in {s.name for s in spans}


def test_trace_distinguishes_models_using_the_same_adapter(reviewed):
    _, review = reviewed
    with_calls(review)
    review.usage["rows"][0]["model"] = "deepseek-flash"
    review.usage["rows"][1]["model"] = "gpt-5.4-mini-2026-03-17"
    calls = [s for s in trace.spans(review) if s.kind == tracing.CLIENT]
    assert [s.attributes["gen_ai.provider.name"] for s in calls] == ["deepseek", "openai"]
