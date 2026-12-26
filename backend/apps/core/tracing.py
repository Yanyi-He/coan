"""Traces for an OpenTelemetry collector, off unless OTEL_EXPORTER_OTLP_ENDPOINT is set.

Sent as OTLP over HTTP in its JSON form (https://opentelemetry.io/docs/specs/otlp/#otlphttp), which any
collector and Langfuse accept, so the site needs no SDK for one kind of trace. Spans are built from rows that
are saved anyway; they carry names, times, counts and costs, never what a member wrote.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
from django.conf import settings

INTERNAL, CLIENT = 1, 3  # SpanKind
ERROR = 2  # StatusCode


def span_id(*parts: object) -> str:
    """The same span gets the same id each time, so a task that is delivered twice adds nothing."""
    return hashlib.sha256("\x1f".join(map(str, parts)).encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Span:
    trace_id: str  # 32 hex digits
    id: str  # 16 hex digits
    name: str
    start: datetime
    end: datetime
    parent: str = ""
    kind: int = INTERNAL
    attributes: dict[str, str | int | float | bool] = field(default_factory=dict)
    error: str = ""

    def as_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "traceId": self.trace_id,
            "spanId": self.id,
            "name": self.name,
            "kind": self.kind,
            "startTimeUnixNano": _nanos(self.start),
            "endTimeUnixNano": _nanos(max(self.start, self.end)),
            "attributes": _attributes(self.attributes | ({"error.type": self.error} if self.error else {})),
        }
        if self.parent:
            out["parentSpanId"] = self.parent
        if self.error:
            out["status"] = {"code": ERROR, "message": self.error}
        return out


def _nanos(at: datetime) -> str:
    elapsed = at - datetime(1970, 1, 1, tzinfo=UTC)
    micros = (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds
    return str(micros * 1000)  # 64-bit integers travel as strings


def _attributes(values: dict[str, Any]) -> list[dict[str, Any]]:
    def value(v: Any) -> dict[str, Any]:
        if isinstance(v, bool):
            return {"boolValue": v}
        if isinstance(v, int):
            return {"intValue": str(v)}
        return {"doubleValue": v} if isinstance(v, float) else {"stringValue": str(v)}

    return [{"key": k, "value": value(v)} for k, v in values.items()]


def enabled() -> bool:
    return bool(settings.OTEL_EXPORTER_OTLP_ENDPOINT)


def headers() -> dict[str, str]:
    """OTEL_EXPORTER_OTLP_HEADERS, in the standard form: key=value,key=value."""
    pairs = (h.split("=", 1) for h in settings.OTEL_EXPORTER_OTLP_HEADERS.split(",") if "=" in h)
    return {k.strip(): v.strip() for k, v in pairs}


def send(spans: Sequence[Span]) -> None:
    body = {
        "resourceSpans": [
            {
                "resource": {"attributes": _attributes({"service.name": "coan"})},
                "scopeSpans": [{"scope": {"name": "coan.career"}, "spans": [s.as_json() for s in spans]}],
            }
        ]
    }
    url = settings.OTEL_EXPORTER_OTLP_ENDPOINT.rstrip("/") + "/v1/traces"
    httpx.post(url, json=body, headers=headers(), timeout=10).raise_for_status()
