"""Shared pieces for job-board adapters: the raw record, a polite HTTP client, errors.

Each adapter has two layers: `parse_*` functions that turn one recorded response into
`RawJob`s (pure, tested with fixtures), and `fetch` which requests the pages through
`PoliteClient` and calls the parser.
"""

from __future__ import annotations

import random
import time
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

USER_AGENT = "COANJobsBot/1.0 (+https://coan.ca/contact; aggregates public job boards for newcomers)"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class SourceSkipped(Exception):
    """Not an error: the source is switched off by configuration (e.g. no API key)."""


class SourceBlocked(Exception):
    """robots.txt or the site's terms disallow automated access to this source."""


class RobotsUnavailable(Exception):
    """robots.txt couldn't be read (rate limit, server error): treat as a failed run, not a block."""


@dataclass
class RawJob:
    external_id: str
    title: str
    company: str
    location_raw: str
    url: str
    posted_at: datetime | None = None
    description_html: str = ""
    employment_type: str = ""
    remote_hint: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceSpec:
    """What an adapter needs from a JobSource row (kept free of Django for testing)."""

    key: str
    kind: str
    company: str
    config: dict[str, Any]


class Adapter(Protocol):
    kind: str

    def fetch(self, client: PoliteClient, source: SourceSpec) -> list[RawJob]: ...


class PoliteClient:
    """httpx client that honours robots.txt, spaces requests per host and retries politely.

    * robots.txt is read once per host; a path it disallows raises SourceBlocked.
    * Requests to the same host are at least `min_interval` seconds apart (Lever asks for 1s).
    * 429 and 5xx responses and network errors are retried with jittered exponential backoff,
      honouring Retry-After; anything else raises immediately.
    """

    def __init__(
        self,
        *,
        min_interval: float = 1.0,
        max_attempts: int = 3,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Any = time.sleep,
        check_robots: bool = True,
    ) -> None:
        self.http = httpx.Client(
            timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True, transport=transport
        )
        self.min_interval = min_interval
        self.max_attempts = max_attempts
        self.sleep = sleep
        self.check_robots = check_robots
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def close(self) -> None:
        self.http.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- robots ---------------------------------------------------------------------------
    def allowed(self, url: str) -> bool:
        """robots.txt check following RFC 9309.

        Missing or forbidden robots.txt (4xx other than 429): no rules, allowed.
        Unreachable (429, 5xx, network error, even after retries): raise RobotsUnavailable so the
        run fails and is retried next time; nothing is fetched without a readable answer.
        """
        if not self.check_robots:
            return True
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser()
            try:
                res = self.request("GET", f"{origin}/robots.txt", raise_for_status=False)
            except httpx.HTTPError as exc:
                raise RobotsUnavailable(f"{origin}/robots.txt could not be read: {exc!r}") from exc
            if res.status_code in RETRY_STATUSES:
                raise RobotsUnavailable(f"{origin}/robots.txt answered {res.status_code}")
            if res.status_code >= 400:
                parser = None
            else:
                parser.parse(res.text.splitlines())
            self._robots[origin] = parser
        parser = self._robots[origin]
        return True if parser is None else parser.can_fetch(USER_AGENT, url)

    def ensure_allowed(self, *urls: str) -> None:
        for url in urls:
            if not self.allowed(url):
                raise SourceBlocked(f"robots.txt disallows {url}")

    # -- requests -------------------------------------------------------------------------
    def _pace(self, host: str) -> None:
        wait = self._last.get(host, 0) + self.min_interval - time.monotonic()
        if wait > 0:
            self.sleep(wait)
        self._last[host] = time.monotonic()

    def request(self, method: str, url: str, *, raise_for_status: bool = True, **kwargs: Any) -> httpx.Response:
        host = urlsplit(url).netloc
        for attempt in range(1, self.max_attempts + 1):
            self._pace(host)
            try:
                res = self.http.request(method, url, **kwargs)
            except httpx.TransportError:
                if attempt == self.max_attempts:
                    raise
                self.sleep(min(30.0, 2**attempt + random.random()))
                continue
            if res.status_code in RETRY_STATUSES and attempt < self.max_attempts:
                retry_after = res.headers.get("retry-after", "")
                delay = float(retry_after) if retry_after.isdigit() else 2**attempt + random.random()
                self.sleep(min(60.0, delay))
                continue
            if raise_for_status:
                res.raise_for_status()
            return res
        raise RuntimeError("unreachable")  # pragma: no cover

    def get_json(self, url: str, **kwargs: Any) -> Any:
        return self.request("GET", url, **kwargs).json()

    def post_json(self, url: str, payload: Any, **kwargs: Any) -> Any:
        return self.request("POST", url, json=payload, **kwargs).json()


def parse_iso(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
