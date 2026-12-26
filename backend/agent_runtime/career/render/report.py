"""The review as a PDF: the panel's findings, the plan and, once decided, what was changed and why.

Built from the same data the review page shows (pipeline.report after text.for_member), so it holds no
contact details, no model names and no internal scores.
"""

from __future__ import annotations

from typing import Any

from .layout import MUTED, Page, Style

TITLE = Style(18, 23, bold=True)
SUB = Style(10, 14, color=MUTED, after=4)
SECTION = Style(12.5, 17, bold=True, before=14)
LABEL = Style(10, 13.6, bold=True, before=6)
BODY = Style(10, 13.8, before=1)
QUIET = Style(9.5, 13, color=MUTED, before=1)
BEFORE = Style(9.5, 13, color=MUTED, before=7)
INDENTED = Style(9.5, 13, color=MUTED, indent=13)
BULLET = Style(10, 13.8, before=1.5, indent=13)

TEXT: dict[str, dict[str, Any]] = {
    "en": {
        "title": "Résumé review",
        "personal": "We removed personal details from the résumé before review. Check the contact lines before export.",
        "made": "Written by AI reviewers at COAN. Check it against your own judgement before you apply.",
        "sample": "Sample: no language model was connected, so this only shows the format.",
        "fit": {"fit": "Good match", "stretch": "A stretch", "far": "Far from this job"},
        "requirements": "Requirements of the job",
        "buckets": {"has": "Shown", "partial": "Partly shown", "gap": "Not found"},
        "must": "required",
        "nice": "nice to have",
        "panel": "The panel",
        "roles": {
            "hr": "Recruiter",
            "hm": "Hiring manager",
            "coach": "Newcomer career coach",
            "peer": "Peer practitioner",
        },
        "interview": {"yes": "Would interview", "maybe": "Might interview", "no": "Would not interview"},
        "plan": "What to change",
        "questions": "Questions to answer first",
        "changes": "Changes in the tailored version",
        "before": "Before",
        "after": "After",
        "why": "Why",
        "hidden": "Lines left out to keep it within two pages",
        "dropped": "Rewrites that were turned down because the résumé does not support them",
        "readers": "Final read",
        "verdicts": {"advance": "Would move it forward", "maybe": "Undecided", "reject": "Would not move it forward"},
        "probe": "Expect to be asked",
        "keywords": "Share of the posting's keywords: {before} before, {after} after",
        "none": "No line was changed.",
    },
    "zh": {
        "title": "简历评审报告",
        "personal": "评审前已去除识别到的个人资料。导出前请核对姓名和联系方式。",
        "made": "由 COAN 的 AI 评审团撰写。投递之前，请自己再核对一遍。",
        "sample": "示例：没有接入语言模型，内容只用来展示格式。",
        "fit": {"fit": "匹配", "stretch": "需要够一够", "far": "差距较大"},
        "requirements": "岗位要求",
        "buckets": {"has": "已体现", "partial": "部分体现", "gap": "没有找到"},
        "must": "必须",
        "nice": "加分",
        "panel": "评审团",
        "roles": {"hr": "招聘官", "hm": "用人经理", "coach": "新移民职业教练", "peer": "同行从业者"},
        "interview": {"yes": "会约面试", "maybe": "可能约面试", "no": "不会约面试"},
        "plan": "修改计划",
        "questions": "先回答这些问题",
        "changes": "修改版改了什么",
        "before": "原文",
        "after": "改后",
        "why": "原因",
        "hidden": "为控制在两页内而省去的内容",
        "dropped": "因为简历里没有依据而没有采用的改写",
        "readers": "终审",
        "verdicts": {"advance": "会推进到下一轮", "maybe": "还在犹豫", "reject": "不会推进"},
        "probe": "面试时可能会问",
        "keywords": "岗位关键词覆盖：修改前 {before}，修改后 {after}",
        "none": "没有修改任何内容。",
    },
}


def _percent(value: float) -> str:
    return f"{round(value * 100)}%"


def report_pdf(result: dict[str, Any], *, lang: str, job_title: str = "", sample: bool = False) -> bytes:
    t = TEXT["zh" if lang == "zh" else "en"]
    lines: dict[str, str] = (result.get("resume") or {}).get("bullets") or {}
    page = Page(t["title"])
    page.paragraph(t["title"], TITLE)
    job = result.get("job") or {}
    fit = t["fit"].get((result.get("fit") or {}).get("verdict"), "")
    page.paragraph(" · ".join(x for x in (job_title or job.get("title", ""), fit) if x), LABEL)
    page.paragraph(t["sample"] if sample else t["made"], SUB)

    if (result.get("resume") or {}).get("personal"):
        page.paragraph(t["personal"], BODY)
    plan = result.get("plan") or {}
    if plan:
        page.paragraph(plan["summary"], BODY)
        page.paragraph(t["plan"], SECTION, keep=30)
        for item in plan["items"]:
            page.bullet(item["rationale"], BULLET)
            page.paragraph(lines.get(item["target"], ""), INDENTED)
        questions = [q["question"] for q in (*plan["attest_requests"], *plan["metric_requests"])]
        if questions and "final" not in result:
            page.paragraph(t["questions"], SECTION, keep=30)
            for q in questions:
                page.bullet(q, BULLET)

    if "final" in result:
        _changes(page, t, result)

    if job.get("requirements"):
        page.paragraph(t["requirements"], SECTION, keep=30)
        for r in job["requirements"]:
            state = t["buckets"].get(r["bucket"], "")
            page.bullet(f"{state} ({t['must' if r['kind'] == 'must' else 'nice']}): {r['text']}", BULLET)

    panel = result.get("panel") or {}
    if panel.get("reviews"):
        page.paragraph(t["panel"], SECTION, keep=40)
        for review in panel["reviews"]:
            verdict = t["interview"].get(review.get("would_interview") or "", "")
            page.runs([(t["roles"][review["role"]], LABEL), (verdict, QUIET)], keep=28)
            for f in review["findings"]:
                page.bullet(f"{f['issue']} {f['suggestion']}".strip(), BULLET)
    return page.finish()


def _changes(page: Page, t: dict[str, Any], result: dict[str, Any]) -> None:
    final, tailored = result["final"], result["tailored"]
    page.paragraph(t["changes"], SECTION, keep=30)
    kept = [c for c in tailored["changes"] if c["path"] in final["texts"]]
    if not kept and not final["hidden"]:
        page.paragraph(t["none"], BODY)
    for c in kept:
        page.paragraph(f"{t['before']}: {c['original']}", BEFORE)
        page.paragraph(f"{t['after']}: {final['texts'][c['path']]}", BODY)
        if c["reason"] and final["texts"][c["path"]] == c["revised"]:  # the reason was written for that wording
            page.paragraph(f"{t['why']}: {c['reason']}", QUIET)
    page.paragraph(
        t["keywords"].format(before=_percent(tailored["ats_before"]), after=_percent(final["ats"]["overall"])), LABEL
    )
    bullets = (result.get("resume") or {}).get("bullets") or {}
    if final["hidden"]:
        page.paragraph(t["hidden"], LABEL, keep=20)
        for path in final["hidden"]:
            page.bullet(bullets.get(path, ""), BULLET)
    if tailored["dropped"]:
        page.paragraph(t["dropped"], LABEL, keep=20)
        for d in tailored["dropped"]:
            page.bullet(d["revised"], BULLET)
    if tailored["audits"]:
        page.paragraph(t["readers"], SECTION, keep=40)
        for a in tailored["audits"]:
            page.runs([(t["roles"][a["role"]], LABEL), (t["verdicts"][a["verdict"]], QUIET)], keep=28)
            page.paragraph(a["summary"], BODY)
            for q in a["would_probe"]:
                page.bullet(f"{t['probe']}: {q}", BULLET)
