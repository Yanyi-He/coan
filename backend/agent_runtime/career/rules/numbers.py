"""Quantities in résumé lines, and whether one line's number follows from another's.

The truth guard (rules/truth.py) asks one question of every number in a rewritten line: does the source say
the same thing? "Same" is wider than the same digits: 1.2 million is 1,200,000 is 120 万, half is 50%,
0.9 s is 900 ms, 6 hours a month is 72 hours a year, "over 1 million" follows from 1.2 million, and "from
900 ms to 180 ms" is a cut of 80%. It is also stricter than the same digits: 40 is not 40%, 2 million a day
is not 2 million a month, and "3 years" does not support "3+ years".
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace

EXACT = 0.005  # relative tolerance for unit conversions (365 days against 12 months, rounding in the source)
APPROX = 0.05  # for "about", "around", "约"
RATE = 0.02

_SCALE = {
    "k": 1e3, "thousand": 1e3, "千": 1e3, "百": 1e2, "hundred": 1e2, "万": 1e4, "十万": 1e5, "百万": 1e6,
    "千万": 1e7, "m": 1e6, "mm": 1e6, "mn": 1e6, "million": 1e6, "bn": 1e9, "b": 1e9, "billion": 1e9, "亿": 1e8,
}  # fmt: skip
_TIME = {
    "ms": 1e-3, "millisecond": 1e-3, "毫秒": 1e-3, "s": 1.0, "sec": 1.0, "second": 1.0, "秒": 1.0, "min": 60.0,
    "minute": 60.0, "分钟": 60.0, "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "小时": 3600.0, "day": 86400.0,
    "天": 86400.0, "日": 86400.0, "week": 604800.0, "周": 604800.0, "month": 2629800.0, "个月": 2629800.0,
    "月": 2629800.0, "quarter": 7889400.0, "季度": 7889400.0, "year": 31557600.0, "yr": 31557600.0, "年": 31557600.0,
}  # fmt: skip
_BYTES = {"kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "pb": 1e15}
_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "dozen": 12,
}  # fmt: skip
_CJK_DIGIT = {"两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

_CURRENCY = r"(?:US|CA|C|A)?\$|[€£¥]|\b(?:CAD|USD|RMB|CNY)\b"
_UNIT = (
    r"percentage points?|个百分点|%|percent|"
    r"ms|milliseconds?|seconds?|secs?|s|minutes?|mins?|hours?|hrs?|h|days?|weeks?|"
    r"months?|quarters?|years?|yrs?|[kmgtp]b|x|×|times|fold|毫秒|秒|分钟|小时|天|日|周|个月|月|季度|年|倍|成"
)
_NUMBER = re.compile(
    rf"(?<![\w.])(?<![A-Za-z]/)(?P<cur>{_CURRENCY})?\s?(?P<num>\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    rf"(?:\s?(?P<scale>million|billion|thousand|hundred|mn|bn|[kKMB](?![a-zA-Z])|(?<=\d)mm?(?![a-zA-Z])|[十百千]?万|亿|千|百))?"
    rf"(?P<plus>\s?\+)?(?:[\s-]?(?P<unit>{_UNIT})(?![a-zA-Z]))?(?P<plus2>\+)?",
    re.I,
)
_WORD_NUMBER = re.compile(
    rf"\b(?P<word>{'|'.join(_WORDS)})\b(?:[\s-](?P<scale>hundred|thousand|million|billion)\b)?"
    rf"(?:[\s-](?P<unit>{_UNIT})(?![a-zA-Z]))?",
    re.I,
)
_CJK_NUMBER = re.compile(
    r"(?P<word>[两二三四五六七八九十])(?P<scale>[十百千]?万|亿|千|百)?"
    r"(?P<unit>个月|小时|分钟|季度|天|周|年|倍|成)|(?P<word2>[两二三四五六七八九十])(?=[个名位次家项台人条份款门所])"
)
_HALF = re.compile(r"\b(?:in|by|cut|to)?\s*half\b|一半|减半", re.I)
_DOUBLE = re.compile(r"\b(?:doubl(?:e|ed|ing)|twice|twofold)\b|翻倍|翻了?一番", re.I)
_TRIPLE = re.compile(r"\b(?:tripl(?:e|ed|ing)|threefold)\b", re.I)
_VAGUE = re.compile(
    r"\b(?P<word>hundreds|thousands|millions|billions)\s+of\b|(?P<cjk>数百|数千|数万|上百|上千|上万)", re.I
)
_VAGUE_VALUE = {
    "hundreds": 1e2, "thousands": 1e3, "millions": 1e6, "billions": 1e9, "数百": 1e2, "上百": 1e2, "数千": 1e3,
    "上千": 1e3, "数万": 1e4, "上万": 1e4,
}  # fmt: skip

_MIN_BEFORE = re.compile(
    r"(?:\bover|\bmore than|\bat least|\babove|\bexceeding|\bupwards of|>=?|≥|超过|至少|逾|不少于)\s*$", re.I
)
_MIN_AFTER = re.compile(r"^\s*(?:or more|and up|以上|多(?!少))", re.I)
_APPROX = re.compile(
    r"(?:\babout|\baround|\bapproximately|\bapprox\.?|\broughly|\bnearly|\balmost|\bsome|~|≈|约|大约|近|将近|接近)\s*$",
    re.I,
)
_PERIOD = {"second": 1.0, "minute": 60.0, "hour": 3600.0, "day": 86400.0, "week": 604800.0, "month": 2629800.0,
           "quarter": 7889400.0, "year": 31557600.0}  # fmt: skip
_PERIOD_AFTER = re.compile(
    r"^(?:(?!\band\b)[^.;,，。；\d]){0,32}?(?:(?:/|\bper|\ban?|\beach|\bevery)\s*(?P<p>second|minute|hour|day|week|month|quarter|year)\b"
    r"|\b(?P<adv>hourly|daily|weekly|monthly|quarterly|yearly|annually)\b)",
    re.I,
)
_PERIOD_BEFORE = re.compile(r"每(?P<cjk>秒|分钟|小时|天|日|周|月|季度|年)[^.;,，。；\d]{0,8}$|(?P<daily>日均)$")
_ANY_PERIOD = re.compile(
    r"(?:/|\bper|\ban?|\beach|\bevery)\s*(?P<p>second|minute|hour|day|week|month|quarter|year)\b"
    r"|\b(?P<adv>hourly|daily|weekly|monthly|quarterly|yearly|annually)\b"
    r"|每(?P<cjk>秒|分钟|小时|天|日|周|月|季度|年)",
    re.I,
)
_ADVERB = {"hourly": "hour", "daily": "day", "weekly": "week", "monthly": "month", "quarterly": "quarter",
           "yearly": "year", "annually": "year"}  # fmt: skip
_CJK_PERIOD = {"秒": 1.0, "分钟": 60.0, "小时": 3600.0, "天": 86400.0, "日": 86400.0, "周": 604800.0, "月": 2629800.0,
               "季度": 7889400.0, "年": 31557600.0}  # fmt: skip
_FROM_TO = re.compile(
    r"(?:\bfrom\b|从|由)(?P<a>.{1,40}?)(?:\bto\b|→|->|降至|降到|缩短到|缩短至|减少到|提高到|提升到|提升至|增至|增加到|到)(?P<b>.{1,30})",
    re.I,
)


@dataclass(frozen=True)
class Quantity:
    value: float  # in the base unit of its family: seconds, bytes, percent, times, or as written
    unit: str  # "", "%", "points", "x", "time", "bytes", "$", "year" (a calendar year)
    raw: str
    bound: str = "exact"  # exact | min | approx
    period: float = 0.0  # seconds, for a rate such as "2 million requests per day"
    line_periods: frozenset[float] = frozenset()  # every period the line mentions ("Reported weekly to three heads")


def _number_unit(raw: str | None) -> tuple[str, float]:
    u = (raw or "").lower().strip()
    if not u:
        return "", 1.0
    if u == "成":
        return "%", 10.0
    if u.startswith("percentage") or u == "个百分点":
        return "points", 1.0
    if u.startswith(("%", "percent")):
        return "%", 1.0
    if u in ("x", "×", "times", "fold", "倍"):
        return "x", 1.0
    if u in _BYTES:
        return "bytes", _BYTES[u]
    base = u if u in _TIME else u.rstrip("s")
    return ("time", _TIME[base]) if base in _TIME else ("", 1.0)


def _context(text: str, start: int, end: int, plus: bool) -> tuple[str, float]:
    before, after = text[:start], text[end:]
    bound = "min" if plus or _MIN_BEFORE.search(before) or _MIN_AFTER.search(after) else "exact"
    if bound == "exact" and _APPROX.search(before):
        bound = "approx"
    period = 0.0
    if m := _PERIOD_AFTER.search(after):
        period = _PERIOD[(m.group("p") or _ADVERB[m.group("adv").lower()]).lower()]
    elif m := _PERIOD_BEFORE.search(before):
        period = _CJK_PERIOD[m.group("cjk")] if m.group("cjk") else 86400.0
    return bound, period


def _period_of(m: re.Match[str]) -> float:
    if m.group("cjk"):
        return _CJK_PERIOD[m.group("cjk")]
    return _PERIOD[(m.group("p") or _ADVERB[m.group("adv").lower()]).lower()]


def periods_in(text: str) -> str:
    """The rate words of a question ("How many reports a month?"), which its answer ("About 40") leaves out."""
    return " ".join(m.group(0) for m in _ANY_PERIOD.finditer(text))


def quantities(text: str) -> list[Quantity]:
    """Every quantity in a line. Digits inside a name (S3, p95, EC2) belong to the name, not here."""
    out: list[Quantity] = []
    taken: list[tuple[int, int]] = []
    periods = frozenset(_period_of(m) for m in _ANY_PERIOD.finditer(text))

    def add(m: re.Match[str], q: Quantity, plus: bool = False) -> None:
        if any(a < m.end() and m.start() < b for a, b in taken):
            return
        taken.append(m.span())
        bound, period = _context(text, m.start(), m.end(), plus)
        # A duration is not a rate of itself: in "6 hours a month" the month is the period, in "2 years" there is none
        out.append(replace(q, bound=q.bound if q.bound != "exact" else bound, period=period, line_periods=periods))

    for m in _NUMBER.finditer(text):
        digits, scale, unit = m.group("num"), (m.group("scale") or "").lower(), m.group("unit")
        value = float(digits.replace(",", "")) * _SCALE.get(scale, 1.0)
        family, factor = _number_unit(unit)
        if m.group("cur"):
            family = "$"
        plain = not (scale or unit or m.group("cur") or "," in digits or "." in digits)
        if (plain or unit == "年") and 1900 <= value <= 2099 and len(digits) == 4:
            family, factor = "year", 1.0
        add(m, Quantity(value * factor, family, m.group(0).strip()), plus=bool(m.group("plus") or m.group("plus2")))
    for m in _WORD_NUMBER.finditer(text):
        family, factor = _number_unit(m.group("unit"))
        value = _WORDS[m.group("word").lower()] * _SCALE.get((m.group("scale") or "").lower(), 1.0)
        add(m, Quantity(value * factor, family, m.group(0)))
    for m in _CJK_NUMBER.finditer(text):
        family, factor = _number_unit(m.group("unit"))
        value = _CJK_DIGIT[m.group("word") or m.group("word2")] * _SCALE.get(m.group("scale") or "", 1.0)
        add(m, Quantity(value * factor, family, m.group(0)))
    for pattern, value, unit in ((_HALF, 50.0, "%"), (_DOUBLE, 2.0, "x"), (_TRIPLE, 3.0, "x")):
        for m in pattern.finditer(text):
            add(m, Quantity(value, unit, m.group(0).strip()))
    for m in _VAGUE.finditer(text):
        add(m, Quantity(_VAGUE_VALUE[(m.group("word") or m.group("cjk")).lower()], "", m.group(0), bound="min"))
    return out


def derived(text: str) -> Iterator[Quantity]:
    """What "from A to B" implies: the change in percent, the factor and the difference."""
    for m in _FROM_TO.finditer(text):
        before, after = quantities(m.group("a")), quantities(m.group("b"))
        if not before or not after:
            continue
        a, b = before[-1], after[0]
        if a.unit == "" and b.unit != "":  # "from 900 to 180 ms": the unit is written once
            for u, f in ((b.unit, b.value / _leading(b.raw)),):
                a = replace(a, unit=u, value=a.value * f)
        if a.unit != b.unit or a.unit == "year" or not a.value or not b.value:
            continue
        yield Quantity(abs(a.value - b.value) / a.value * 100, "%", m.group(0), bound="derived")
        yield Quantity(max(a.value, b.value) / min(a.value, b.value), "x", m.group(0), bound="derived")
        # From 12% to 7% is five points less, which is not "5%"
        unit = "points" if a.unit == "%" else a.unit
        yield Quantity(abs(a.value - b.value), unit, m.group(0), bound="derived")


def _leading(raw: str) -> float:
    m = re.search(r"\d+(?:\.\d+)?", raw.replace(",", ""))
    return float(m.group(0)) if m and float(m.group(0)) else 1.0


def _close(a: float, b: float, tolerance: float) -> bool:
    return abs(a - b) <= tolerance * max(abs(a), abs(b), 1e-12)


def follows(claim: Quantity, source: Quantity) -> bool:
    """Whether `source` states at least what `claim` states."""
    if claim.unit != source.unit:
        # Doubling is a 100% increase; a cut "by half" is also "to 50%"
        if {claim.unit, source.unit} == {"%", "x"} and claim.bound != "min":
            pct, times = (claim, source) if claim.unit == "%" else (source, claim)
            return _close(times.value, 1 + pct.value / 100, EXACT) or (
                pct.value < 100 and _close(times.value, 100 / (100 - pct.value), EXACT)
            )
        return False
    a, b = claim.value, source.value
    if claim.period and source.period:
        if claim.period != source.period:
            a, b = a / claim.period, b / source.period
            return claim.bound != "min" and _close(a, b, RATE)
    elif claim.period and claim.period not in source.line_periods:
        return False  # "2 million a day" says more than "2 million"
    if claim.unit == "year":
        return a == b
    if claim.bound == "min":
        if source.bound in ("min", "approx") and _close(a, b, EXACT):
            return source.bound == "min"
        return b * 0.1 <= a < b * (1 - 1e-9)  # "thousands of" follows from 2,500; "over 10" says too little
    if claim.bound == "approx":
        return _close(a, b, APPROX)
    if source.bound == "approx":
        return False  # "about 40" does not support a flat "40"
    if source.bound == "derived":  # 80.2% may be written 80%
        return abs(a - b) <= max(0.5 if claim.unit == "%" else 0.05 * b, 1e-9)
    return _close(a, b, EXACT)


def unsupported(claim: str, sources: Iterable[str], own_line: str = "", elsewhere: str = "") -> list[Quantity]:
    """Quantities in `claim` that no source states. `sources` are what the line may draw on freely. What "from A
    to B" implies counts only when it is in `own_line`, and a figure from `elsewhere` in the résumé only when it
    is repeated exactly: "hundreds of engineers" does not follow from 120 enquiries in another job."""
    known = [q for text in sources for q in quantities(text)]
    known += [*quantities(own_line), *derived(own_line)]
    rest = quantities(elsewhere)
    return [
        q
        for q in quantities(claim)
        if not any(follows(q, k) for k in known) and not any(_identical(q, k) for k in rest)
    ]


def _identical(a: Quantity, b: Quantity) -> bool:
    return (a.unit, a.bound, a.period) == (b.unit, b.bound, b.period) and _close(a.value, b.value, 1e-9)


def lost(original: str, revised: str) -> list[Quantity]:
    """Quantities the original states and the revision no longer does. "From A to B" may become its result."""
    kept = [*quantities(revised), *derived(revised)]
    implied = list(derived(original))
    if implied and any(follows(k, d) for k in quantities(revised) for d in implied):
        spans = [m.group(0) for m in _FROM_TO.finditer(original)]
        original = _strip(original, spans)
    return [q for q in quantities(original) if not any(follows(k, q) or follows(q, k) for k in kept)]


def _strip(text: str, spans: Iterable[str]) -> str:
    for span in spans:
        text = text.replace(span, " ")
    return text
