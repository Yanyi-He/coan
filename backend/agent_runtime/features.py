"""Context features for the strategy bandit.

Deliberately small and human-readable: each dimension has a name, so learned
per-arm weights can be inspected in the admin and explained in reviews.
"""

from __future__ import annotations

import re

import numpy as np

from .text import is_chinese, tokenize
from .types import ChatMessage, UserContext

INTENTS: dict[str, tuple[str, ...]] = {
    "immigration": (
        "pr",
        "permanent",
        "resident",
        "citizenship",
        "visa",
        "permit",
        "ircc",
        "express",
        "entry",
        "refugee",
        "status",
        "sponsor",
        "移民",
        "枫叶卡",
        "公民",
        "签证",
        "工签",
        "学签",
        "身份",
        "担保",
        "入籍",
        "难民",
        "快速通道",
        "省提名",
    ),
    "health": (
        "ohip",
        "msp",
        "health",
        "doctor",
        "clinic",
        "hospital",
        "insurance",
        "dental",
        "pharmacy",
        "family",
        "医疗",
        "医生",
        "看病",
        "医保",
        "保险",
        "医院",
        "牙医",
        "药",
        "家庭医生",
        "健康卡",
    ),
    "banking": (
        "bank",
        "account",
        "credit",
        "card",
        "score",
        "loan",
        "mortgage",
        "tfsa",
        "rrsp",
        "银行",
        "信用",
        "信用卡",
        "账户",
        "贷款",
        "开户",
        "分数",
    ),
    "housing": (
        "rent",
        "lease",
        "landlord",
        "tenant",
        "apartment",
        "condo",
        "deposit",
        "housing",
        "租房",
        "房东",
        "租客",
        "押金",
        "公寓",
        "合同",
        "住房",
        "买房",
    ),
    "employment": (
        "job",
        "work",
        "resume",
        "interview",
        "employer",
        "salary",
        "linkedin",
        "career",
        "wes",
        "credential",
        "工作",
        "找工",
        "简历",
        "面试",
        "工资",
        "职业",
        "学历认证",
        "求职",
    ),
    "tax": (
        "tax",
        "cra",
        "return",
        "benefit",
        "gst",
        "hst",
        "ccb",
        "t4",
        "deduction",
        "税",
        "报税",
        "退税",
        "福利",
        "牛奶金",
        "税务局",
    ),
    "education": (
        "school",
        "college",
        "university",
        "esl",
        "linc",
        "kids",
        "children",
        "daycare",
        "学校",
        "大学",
        "孩子",
        "上学",
        "托儿",
        "语言课",
        "英语课",
    ),
    "driving": (
        "driver",
        "licence",
        "license",
        "g1",
        "g2",
        "road",
        "car",
        "insurance",
        "drive",
        "驾照",
        "考驾照",
        "开车",
        "车险",
        "路考",
        "换驾照",
    ),
    "daily_life": (
        "sin",
        "phone",
        "transit",
        "presto",
        "grocery",
        "winter",
        "community",
        "volunteer",
        "event",
        "社会保险号",
        "手机",
        "交通",
        "超市",
        "冬天",
        "社区",
        "活动",
        "义工",
        "生活",
    ),
}
INTENT_NAMES = tuple(INTENTS)
SMALLTALK = ("hi", "hello", "hey", "thanks", "thank", "bye", "你好", "您好", "谢谢", "再见", "哈喽", "嗨")
MULTI_MARKERS = re.compile(r"[?？].+[?？]|\b(?:and also|as well as|both)\b|以及|同时|还有|另外")

FEATURE_NAMES: tuple[str, ...] = (
    "bias",
    *(f"intent_{name}" for name in INTENT_NAMES),
    "lang_zh",
    "length",
    "multi_question",
    "first_turn",
    "has_location",
    "smalltalk",
)
DIM = len(FEATURE_NAMES)


def intent_scores(query: str) -> dict[str, float]:
    lowered = query.lower()
    words = set(tokenize(query, keep_stopwords=True)) | set(re.findall(r"[a-z0-9]+", lowered))
    scores = {}
    for name, keywords in INTENTS.items():
        hits = 0
        for kw in keywords:
            if (kw.isascii() and kw in words) or (not kw.isascii() and kw in query):
                hits += 1
        scores[name] = min(hits / 2.0, 1.0)
    return scores


def featurize(query: str, history: list[ChatMessage], ctx: UserContext) -> np.ndarray:
    scores = intent_scores(query)
    tokens = tokenize(query, keep_stopwords=True)
    lowered = query.strip().lower()
    smalltalk = 1.0 if len(tokens) <= 6 and any(lowered.startswith(s) or s in query for s in SMALLTALK) else 0.0
    vec = [
        1.0,
        *(scores[name] for name in INTENT_NAMES),
        1.0 if is_chinese(query) else 0.0,
        min(len(tokens) / 40.0, 1.0),
        1.0 if MULTI_MARKERS.search(query) else 0.0,
        1.0 if not any(m.role == "user" for m in history) else 0.0,
        1.0 if (ctx.province or ctx.city) else 0.0,
        smalltalk,
    ]
    return np.asarray(vec, dtype=float)


def top_intents(x: np.ndarray, n: int = 2) -> list[str]:
    pairs = [(x[1 + i], name) for i, name in enumerate(INTENT_NAMES) if x[1 + i] > 0]
    return [name for _, name in sorted(pairs, reverse=True)[:n]]
