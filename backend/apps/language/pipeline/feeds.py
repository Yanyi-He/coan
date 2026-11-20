"""RSS reading for the weekly article (standard library XML; no feed library needed)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime

NS = {
    "content": "http://purl.org/rss/1.0/modules/content/",
    "dc": "http://purl.org/dc/elements/1.1/",
}


@dataclass
class Candidate:
    title: str
    url: str
    author: str
    published_at: datetime | None
    body_html: str  # full article HTML when the feed carries it, else the summary
    summary_html: str
    categories: list[str]


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None


def parse_rss(xml: bytes) -> list[Candidate]:
    root = ET.fromstring(xml)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        url = (item.findtext("link") or "").strip()
        if not title or not url:
            continue
        summary = item.findtext("description") or ""
        full = item.findtext("content:encoded", namespaces=NS) or ""
        out.append(
            Candidate(
                title=title,
                url=url,
                author=(item.findtext("dc:creator", namespaces=NS) or item.findtext("author") or "").strip(),
                published_at=_date(item.findtext("pubDate")),
                body_html=full or summary,
                summary_html=summary,
                categories=[(c.text or "").strip() for c in item.findall("category") if c.text],
            )
        )
    return out
