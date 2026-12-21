"""Offline fixtures: deterministic replies for every schema the panel asks a model for.

They read the same tagged blocks the real prompts send, so offline runs are self-consistent: the job
analysis quotes the posting, reviewers cite bullets that exist, the chair plans from real finding ids.
Every sentence they write says it is a sample, so an offline run can never pass for a real review.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from typing import Any

from ..llm import OfflineLLM
from .schemas import (
    AuditReply,
    EntailmentReply,
    JDAnalysis,
    RelevanceReply,
    RevisionPlan,
    RewriteReply,
    SemanticMatches,
)

BULLET_ID = re.compile(r"^\[([a-z]+\[\d+\]\.entries\[\d+\]\.bullets\[\d+\])\]", re.M)
LIST_MARK = re.compile(r"^\s*(?:[•●▪◦‣∙·\-–—*]|\d+[.)])\s+")
NICE_HEADING = re.compile(r"nice to have|assets?\b|preferred|bonus|加分", re.I)
MUST_HEADING = re.compile(r"requirements?|qualifications?|must have|what you bring|you have|you bring|要求|任职", re.I)
SINGLE = tuple(
    "python java javascript typescript go golang c# c++ sql postgresql mysql react node.js django aws azure gcp "
    "docker kubernetes terraform linux git rest graphql kafka spark airflow tableau excel cpa autocad "
    "solidworks p.eng eit salesforce sap quickbooks bilingual french mandarin agile scrum".split()
)
MULTI = ("power bi", "machine learning", "data analysis", "customer service", "microsoft office", "project management")
IT_TERMS = {"python", "java", "javascript", "typescript", "sql", "react", "aws", "docker", "kubernetes", "django", "go"}


def _block(name: str, text: str) -> str:
    m = re.search(rf"<{name}>\n?(.*?)\n?</{name}>", text, re.S)
    return m.group(1) if m else ""


def _user(convo: Sequence[Any]) -> str:
    """Every user turn: panel calls carry the résumé in the shared first turn and the task in the last."""
    turns = [m for m in convo if (m["role"] if isinstance(m, dict) else m.role) == "user"]
    return "\n\n".join(m["content"] if isinstance(m, dict) else m.content for m in turns)


def _terms_in(line: str) -> list[str]:
    low = f" {line.lower()} "
    found = [t for t in MULTI if t in low]
    found += [t for t in SINGLE if re.search(rf"(?<![\w+#.]){re.escape(t)}(?![\w+#])", low)]
    return list(dict.fromkeys(found))[:5]


def _short(text: str, limit: int = 80) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def jd_fixture(system: str, convo: Sequence[Any]) -> dict:
    jd = _block("job_description", _user(convo))
    lines = [ln.strip() for ln in jd.splitlines() if ln.strip()]
    title = (lines[0] if lines else "Sample job")[:80]
    kind, reqs, all_terms = "must", [], set()
    for line in lines[1:]:
        body = LIST_MARK.sub("", line)
        if len(body) < 60 and not LIST_MARK.match(line):
            if NICE_HEADING.search(body):
                kind = "nice"
            elif MUST_HEADING.search(body):
                kind = "must"
        terms = _terms_in(body)
        if not terms or len(reqs) >= 12:
            continue
        all_terms |= set(terms)
        reqs.append(
            {
                "id": f"r{len(reqs) + 1}",
                "kind": kind,
                "text": _short(body),
                "quote": body,
                "keywords": terms,
                "weight": 2 if kind == "must" else 1,
                "weight_basis": "structure",
            }
        )
    if not reqs:
        body = LIST_MARK.sub("", max(lines[1:] or lines or ["Sample requirement"], key=len))
        words = [w for w in re.findall(r"[A-Za-z][\w+#.-]{3,}", body)][:2] or ["experience"]
        reqs = [
            {
                "id": "r1",
                "kind": "must",
                "text": _short(body),
                "quote": body,
                "keywords": words,
                "weight": 2,
                "weight_basis": "structure",
            }
        ]
    return {
        "title": title,
        "seniority": "",
        "job_family": "it" if all_terms & IT_TERMS else "other",
        "requirements": reqs,
        "screener_persona": {"who": "Sample: recruiter", "team_focus": "", "seniority": ""},
    }


def semantic_fixture(system: str, convo: Sequence[Any]) -> dict:
    return {"matches": []}


def _sample(system: str) -> tuple[bool, str]:
    zh = "Simplified Chinese" in system
    return zh, (
        "示例：未接入语言模型时生成的占位内容。" if zh else "Sample: placeholder written without a language model."
    )


def review_fixture(dimensions: tuple[str, ...], role: str) -> Callable[[str, Sequence[Any]], dict]:
    def factory(system: str, convo: Sequence[Any]) -> dict:
        zh, sample = _sample(system)
        bullets = BULLET_ID.findall(_user(convo))
        findings = []
        if bullets:
            findings.append(
                {
                    "id": "f1",
                    "severity": "medium",
                    "target": bullets[0],
                    "issue": sample,
                    "suggestion": "示例：补充这条经历的结果和规模。"
                    if zh
                    else "Sample: add the result and scale of this work.",
                    "evidence_quote": "",
                }
            )
        return {
            "scores": [{"dimension": d, "value": 3, "rationale": sample, "refs": bullets[:1]} for d in dimensions],
            "findings": findings,
            "would_interview": "maybe" if role == "hm" else None,
        }

    return factory


def chair_fixture(system: str, convo: Sequence[Any]) -> dict:
    zh, sample = _sample(system)
    user = _user(convo)
    panel = json.loads(_block("panel", user) or "{}")
    gaps = json.loads(_block("gaps", user) or "[]")
    items = [
        {
            "id": f"p{i + 1}",
            "priority": min(i + 1, 5),
            "target": f["target"],
            "action": "rewrite" if "bullets[" in f["target"] else "add_detail",
            "rationale": sample,
            "finding_ids": [f["id"]],
        }
        for i, f in enumerate(panel.get("findings", [])[:5])
    ]
    attest = [
        {
            "id": f"a{i + 1}",
            "requirement_id": g["requirement_id"],
            "keyword": (g.get("keywords") or [g.get("text", "")])[0],
            "question": (
                f"示例：你有 {(g.get('keywords') or [''])[0]} 方面的经验吗？"
                if zh
                else f"Sample: do you have experience with {(g.get('keywords') or [''])[0]}?"
            ),
        }
        for i, g in enumerate(gaps[:3])
    ]
    return {"summary": sample, "items": items, "attest_requests": attest, "metric_requests": []}


def _ids(user: str, tag: str = "lines") -> list[dict]:
    return json.loads(_block(tag, user) or "[]")


def relevance_fixture(system: str, convo: Sequence[Any]) -> dict:
    return {"scores": [{"path": row["id"], "relevance": 0.5} for row in _ids(_user(convo))]}


# Changes of wording only: an offline run must stay as true as a real one, and pass the same checks
_REWORD = (
    (re.compile(r"^Responsible for (\w)", re.I), lambda m: m.group(1).upper()),
    (re.compile(r"^Helped with (\w)", re.I), lambda m: "Supported " + m.group(1)),
    (re.compile(r"^Built\b"), lambda m: "Created"),
    (re.compile(r"^Wrote\b"), lambda m: "Produced"),
    (re.compile(r"^负责"), lambda m: "承担"),
)


def rewrite_fixture(system: str, convo: Sequence[Any]) -> dict:
    _, sample = _sample(system)
    user = _user(convo)
    lines = dict(
        re.findall(r"^\[([a-z]+\[\d+\]\.entries\[\d+\]\.bullets\[\d+\])\] (.*)$", _block("resume", user), re.M)
    )
    changes = []
    for row in _ids(user):
        text = lines.get(row["id"], "")
        for pattern, change in _REWORD:
            revised = pattern.sub(change, text)
            if revised != text:
                changes.append({"path": row["id"], "revised": revised, "reason": sample})
                break
    return {"changes": changes[:8]}


def entailment_fixture(system: str, convo: Sequence[Any]) -> dict:
    items = json.loads(_block("items", _user(convo)) or "[]")
    return {"items": [{"change_id": i["change_id"], "supported": True, "unsupported": ""} for i in items]}


def audit_fixture(system: str, convo: Sequence[Any]) -> dict:
    zh, sample = _sample(system)
    bullets = BULLET_ID.findall(_user(convo))
    return {
        "verdict": "maybe",
        "summary": sample,
        "strongest": bullets[:2],
        "weakest": bullets[-1:],
        "would_probe": ["示例：这项工作的规模有多大？" if zh else "Sample: how large was this work?"],
        "notes": [],
    }


def register() -> None:
    OfflineLLM.register_fixture(JDAnalysis, jd_fixture)
    OfflineLLM.register_fixture(SemanticMatches, semantic_fixture)
    OfflineLLM.register_fixture(RevisionPlan, chair_fixture)
    OfflineLLM.register_fixture(RelevanceReply, relevance_fixture)
    OfflineLLM.register_fixture(RewriteReply, rewrite_fixture)
    OfflineLLM.register_fixture(EntailmentReply, entailment_fixture)
    OfflineLLM.register_fixture(AuditReply, audit_fixture)


register()
