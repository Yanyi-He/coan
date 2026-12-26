"""Personal details that do not belong on a Canadian résumé: age, marital status, religion and the like.

They are common on résumés written for other countries. The Government of Canada's Job Bank advises leaving
them out, because they invite bias (https://www.jobbank.gc.ca/findajob/resources/write-good-resume). Here they
are taken out before any model sees the text, stay out of the tailored version, and the member is told which
kinds were found. The values are not kept anywhere; whether someone may work in Canada is not one of them.

A detail has to fill a whole segment of a line ("Toronto, ON | Age: 34 | Married" has three). Above the first
section heading a bare word such as "Married" counts; further down only labelled details do.
"""

from __future__ import annotations

import re
from typing import Literal, get_args

Kind = Literal["age", "marital", "children", "gender", "origin", "beliefs", "body", "id_number"]
KINDS: tuple[Kind, ...] = get_args(Kind)

_C = r"\s*[:：]\s*"
_COUNT = r"(?:\d+|one|two|three|four|no)"
_NUMBER = rf"(?:{_C}|\s*#\s*|\s+)[\dA-Z][\dA-Z -]{{5,20}}"
_STATUS = r"(?:married|single|divorced|widowed|separated|engaged|已婚|未婚|离异|离婚|丧偶)"

# kind -> labels, and what may follow them
LABELLED: dict[Kind, tuple[tuple[str, str], ...]] = {
    "age": (
        (r"age|年龄|年齡", rf"{_C}\d{{1,2}}.{{0,12}}"),
        (r"date of birth|birth ?date|birthday|d\.?o\.?b\.?|出生日期|出生年月|生日", rf"{_C}.+"),
    ),
    "marital": ((r"marital status|婚姻状况|婚姻狀況|婚姻|婚否", rf"{_C}.+"),),
    "children": ((r"children|kids|dependants?|dependents?|子女|生育状况", rf"{_C}.+"),),
    "gender": ((r"gender|sex|性别|性別", rf"{_C}\S+"),),
    "origin": (
        (r"nationality|ethnicity|race|place of birth", rf"{_C}.+"),
        (r"国籍|國籍|民族|籍贯|籍貫|户口|户籍|出生地", rf"{_C}.+"),
    ),
    "beliefs": ((r"religion|political (?:status|affiliation|views?|party)|政治面貌|宗教(?:信仰)?", rf"{_C}.+"),),
    "body": ((r"height|weight|身高|体重|體重", rf"{_C}\d.{{0,12}}"),),
    "id_number": (
        (r"s\.?i\.?n\.?(?: number)?|social insurance (?:number|no\.?)|passport (?:number|no\.?)", _NUMBER),
        (r"身份证(?:号码?)?|护照(?:号码?)?", _NUMBER),
    ),
}
BARE: dict[Kind, tuple[str, ...]] = {
    "age": (
        r"(?:age|aged)\s+\d{1,2}",
        r"\d{1,2}[\s-]*(?:years?|yrs?)[\s-]*old",
        r"\d{1,2}\s*[岁歲]",
        r"born\b(?=.{0,22}\d).{4,26}",
        r"\d{4}\s*年.{0,8}(?:出生|生)",
    ),
    "marital": (_STATUS,),
    "children": (
        rf"{_COUNT}\s+(?:children|child|kids?|dependants?)",
        rf"(?:married|已婚)\s*(?:with\s+)?(?:{_COUNT}\s+(?:children|child|kids?)|已育)",
        r"已育|未育",
    ),
    "gender": (r"male|female|[男女]性?",),
    "origin": (r"[一-鿿]{1,5}族", r"[一-鿿]{2,8}(?:省|市)人"),
    "beliefs": (r"中共党员|中共预备党员|共青团员|群众",),
    "body": (r"\d{3}\s*cm|\d{2,3}\s*kg",),
}
_LABELLED = {
    k: re.compile("|".join(f"(?:{label}){rest}" for label, rest in rows), re.I) for k, rows in LABELLED.items()
}
_BARE = {k: re.compile("|".join(patterns), re.I) for k, patterns in BARE.items()}
_MARK = re.compile(r"^\s*(?:[•●▪◦‣∙·\-–—*]\s+)?")
# In extracted PDFs even labelled columns may be separated by just one space.
_LABELS = "|".join(label for rows in LABELLED.values() for label, _ in rows)
_CONTACT = r"phone|tel|e-?mail|address|location|work permit|姓名|电话|手机|邮箱|地址|工作许可"
_STRONG = re.compile(rf"(\s*[|｜;；·•\t]\s*|\s{{2,}}|\s+/\s+|\s+(?=(?:{_LABELS}|{_CONTACT}){_C}))", re.I)
_COMMA = re.compile(r"(\s*[,，、]\s*)")
_BIRTH = re.compile(r"^(?:date of birth|birth ?date|birthday|d\.?o\.?b\.?|born)\b", re.I)
_YEAR = re.compile(r"(?:19|20)\d{2}\.?")
# A title over the contact lines, not a section of its own
TITLE = re.compile(
    r"(?:personal|contact) (?:information|details|data|particulars)|个人(?:信息|资料|简历)|基本(?:信息|资料)", re.I
)


def kind_of(segment: str, *, bare: bool) -> Kind | None:
    text = segment.strip(" .。()（）")
    for patterns in (_LABELLED, _BARE) if bare else (_LABELLED,):
        for kind, pattern in patterns.items():
            if pattern.fullmatch(text):
                return kind
    return None


def _without(text: str, separator: re.Pattern[str], bare: bool, kinds: list[Kind]) -> str:
    pieces = separator.split(text)  # segments at even places, the separators between them at odd ones
    kept: list[str] = []
    for i in range(0, len(pieces), 2):
        piece = pieces[i]
        if not piece:
            continue
        if separator is _STRONG:
            # Split before matching broad labels so "Marital status: single, Toronto" keeps the city.
            piece = _without(piece, _COMMA, bare, kinds)
            if not piece:
                continue
        elif i and _YEAR.fullmatch(piece) and _BIRTH.match(pieces[i - 2]) and kinds and kinds[-1] == "age":
            continue  # the year in "DOB: May 1, 1990"
        elif (kind := kind_of(piece, bare=bare)) is not None:
            kinds.append(kind)
            continue
        if kept:
            kept.append(pieces[i - 1])
        kept.append(piece)
    return "".join(kept)


def strip(line: str, *, bare: bool) -> tuple[str, list[Kind]]:
    """The line without its personal details, and which kinds there were. A line of nothing else becomes empty."""
    mark = _MARK.match(line).group(0)  # type: ignore[union-attr]
    kinds: list[Kind] = []
    left = _without(line[len(mark) :], _STRONG, bare, kinds).strip()
    if not kinds:
        return line, []
    return (mark + left if left else ""), list(dict.fromkeys(kinds))
