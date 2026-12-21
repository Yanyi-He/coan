"""Small text utilities shared by forum, agent and translation."""

from __future__ import annotations

import re

_CJK = re.compile("[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_PHONE = re.compile(r"(?<!\d)(?:\+?1[\s-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_SIN = re.compile(r"(?<!\d)\d{3}[\s-]?\d{3}[\s-]?\d{3}(?!\d)")


def has_han(text: str) -> bool:
    return bool(_CJK.search(text or ""))


def detect_lang(text: str) -> str:
    """Return 'zh' when CJK characters make up a meaningful share of letters."""
    if not text:
        return "en"
    cjk = len(_CJK.findall(text))
    letters = sum(1 for ch in text if ch.isalpha())
    return "zh" if letters and cjk / letters >= 0.2 else "en"


def redact_pii(text: str) -> str:
    """Mask phone numbers, emails and SIN-like numbers before logging."""
    text = _EMAIL.sub("[email]", text)
    text = _PHONE.sub("[phone]", text)
    return _SIN.sub("[number]", text)


def excerpt(text: str, length: int = 180) -> str:
    plain = re.sub(r"[#*_>`\[\]()!-]+", " ", text or "")
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain if len(plain) <= length else plain[: length - 1].rstrip() + "…"
