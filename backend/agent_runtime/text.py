"""Bilingual tokenisation without external NLP dependencies.

English: lower-cased word tokens with light suffix stripping.
Chinese: character bigrams (plus unigrams for single characters), which is the
standard dependency-free baseline for CJK retrieval and works well with BM25.
"""

from __future__ import annotations

import re

_CJK_RANGE = "\u3400-\u4dbf\u4e00-\u9fff"
_TOKEN = re.compile(rf"[a-z0-9]+(?:'[a-z]+)?|[{_CJK_RANGE}]+", re.IGNORECASE)
_CJK = re.compile(rf"[{_CJK_RANGE}]")
_SENTENCE = re.compile(r"(?<=[.!?。！？])\s+|(?<=[。！？])|\n{2,}")

EN_STOP = frozenset(
    (
        "a an the and or but if then of to in on for with at by from as is are was were be been being it its "
        "this that these those i you he she we they me my your our their do does did can could should would "
        "will shall may might must have has had not no so than too very just about into over after before "
        "what which who whom how when where why there here also any all some more most such only own same "
        "get got"
    ).split()
)
ZH_STOP = frozenset(
    (
        "的 了 是 在 和 与 及 或 我 你 他 她 它 我们 你们 他们 这 那 吗 呢 吧 啊 也 都 就 还 "
        "要 会 能 可以 一个 什么 怎么 如何"
    ).split()
)


def _stem(word: str) -> str:
    for suffix in ("ing", "ies", "ied", "es", "ed", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            if suffix in ("ies", "ied"):
                return word[: -len(suffix)] + "y"
            return word[: -len(suffix)]
    return word


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    tokens: list[str] = []
    for match in _TOKEN.finditer(text or ""):
        chunk = match.group(0)
        if _CJK.match(chunk):
            if chunk in ZH_STOP and not keep_stopwords:
                continue
            if len(chunk) == 1:
                tokens.append(chunk)
            else:
                tokens.extend(chunk[i : i + 2] for i in range(len(chunk) - 1))
        else:
            word = chunk.lower()
            if not keep_stopwords and word in EN_STOP:
                continue
            tokens.append(_stem(word))
    return tokens


def sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE.split(text or "")]
    return [p for p in parts if p]


def is_chinese(text: str) -> bool:
    cjk = len(_CJK.findall(text or ""))
    letters = sum(1 for ch in text or "" if ch.isalpha())
    return bool(letters) and cjk / letters >= 0.2


def jaccard(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)
