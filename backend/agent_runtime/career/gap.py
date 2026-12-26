"""Gap (stage 3) and fit (stage 4).

First pass, no model: each requirement's keywords are matched against the résumé after
normalisation (case, punctuation, common aliases, simple plurals), and a few skills are implied by
more specific ones (MySQL shows SQL). A requirement whose keywords all appear is `has`, some appear
`partial`, none `gap`.
Second pass, model (fast profile): only for partial and gap items, the model may point at bullets
that support a requirement semantically. `apply_semantic` enforces the rules: upgrades only, every
upgrade must cite bullets that exist, and the cited bullet must share at least one content word
with the requirement or its quote, so an upgrade cannot rest on an unrelated line.
Fit is decided in code from coverage of the must-have requirements.
"""

from __future__ import annotations

import re

from .schemas import Fact, FitVerdict, GapAnalysis, GapItem, JDAnalysis, ResumeIR, SemanticMatches
from .skills import SKILL_TERMS

ALIASES: dict[str, tuple[str, ...]] = {
    "javascript": ("js", "ecmascript"),
    "typescript": ("ts",),
    "kubernetes": ("k8s",),
    "postgresql": ("postgres",),
    "machine learning": ("ml",),
    "artificial intelligence": ("ai",),
    "user experience": ("ux",),
    "customer service": ("customer support", "client service"),
    "microsoft excel": ("excel", "ms excel"),
    "microsoft office": ("ms office", "office 365", "microsoft 365"),
    "project management": ("pmp", "project manager"),
    "continuous integration": ("ci/cd", "ci"),
    "amazon web services": ("aws",),
    "google cloud": ("gcp",),
    "bilingual": ("english and mandarin", "english and french", "english and chinese"),
}
_CANON = {alias: canon for canon, aliases in ALIASES.items() for alias in (*aliases, canon)}

# One-way: a résumé that names a term on the right shows the skill on the left ("MySQL" shows SQL), but a
# posting that asks for MySQL is not met by "SQL". Used by the gap analysis only; ATS matching stays literal.
IMPLIED_BY: dict[str, tuple[str, ...]] = {
    "sql": ("mysql", "postgresql", "postgres", "sql server", "sqlite", "mariadb", "t-sql", "pl/sql"),
}
# "BEng Mechanical Engineering" shows a degree without the word. Case matters: "bed" and "ma" are words too.
_BACHELOR = re.compile(r"\b(?:[Bb]achelor|B\.?Sc|B\.?A|B\.?Eng|B\.?ASc|B\.?Com|BBA|B\.?Ed|LL\.?B)\b|学士|本科")
_HIGHER = re.compile(r"\b(?:[Mm]aster(?:'s|’s)?|M\.?Sc|M\.?A|M\.?Eng|MBA|Ph\.?D|[Dd]octorate)\b|硕士|博士")

_STOP = frozenset(
    "a an and the of for to in on with at by from or as is are be experience years year skills ability "
    "strong excellent good knowledge working work using use team teams".split()
)

# Words that name the same industry. Used only by the semantic check below, so that "fintech company"
# can support "background in financial services"; keyword matching (ATS) stays literal.
INDUSTRY_WORDS: tuple[frozenset[str], ...] = (
    frozenset(
        "financial finance fintech bank banks banking insurance insurer lending loan loans credit payments "
        "payment trading brokerage wealth investment investments capital".split()
    ),
    frozenset("health healthcare hospital hospitals clinical clinic medical patient patients pharmacy".split()),
    frozenset("government public sector ministry municipal federal provincial".split()),
    frozenset("retail ecommerce e-commerce store stores merchandising".split()),
)

FIT_THRESHOLDS = {"fit": 0.75, "stretch": 0.4}  # share of must-haves covered (has = 1, partial = 0.5)


def norm(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^\w+#./ ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _variants(keyword: str) -> set[str]:
    k = norm(keyword)
    out = {k}
    canon = _CANON.get(k)
    if canon:
        out |= {canon, *ALIASES[canon]}
    if k.endswith("s") and len(k) > 3:
        out.add(k[:-1])
    else:
        out.add(k + "s")
    return {norm(v) for v in out}


def _present(keyword: str, haystack: str) -> tuple[bool, str]:
    exact = norm(keyword)
    for v in sorted(_variants(keyword), key=lambda v: (v != exact, -len(v))):
        if re.search(rf"(?<![\w+#]){re.escape(v)}(?![\w+#])", haystack):
            return True, "exact" if v == exact else "alias"
    # Another form of the same words ("data engineering" in the posting, "data engineer" in the résumé)
    stemmed = _stem_phrase(exact)
    if re.search(rf"(?<![\w+#]){re.escape(stemmed)}(?![\w+#])", _stem_phrase(haystack)):
        return True, "alias"
    return False, ""


def _implied(keyword: str, haystack: str) -> bool:
    terms = IMPLIED_BY.get(_CANON.get(norm(keyword), norm(keyword)), ())
    return any(re.search(rf"(?<![\w+#]){re.escape(norm(t))}(?![\w+#])", haystack) for t in terms)


def _shows(keyword: str, haystack: str) -> tuple[bool, str]:
    ok, by = _present(keyword, haystack)
    return (ok, by) if ok else (True, "alias") if _implied(keyword, haystack) else (False, "")


def _whole(ir: ResumeIR) -> str:
    """The résumé as one searchable text, with the degree it states spelled out."""
    schools = " ".join(f"{e.heading} {e.org}" for s in ir.sections if s.kind == "education" for e in s.entries)
    held = []
    if _HIGHER.search(schools):
        held = ["university degree", "bachelor's degree", "master's degree"]
    elif _BACHELOR.search(schools):
        held = ["university degree", "bachelor's degree"]
    return norm(" ".join([ir.text(), *held]))


def keyword_gap(ir: ResumeIR, jd: JDAnalysis) -> GapAnalysis:
    bullets = ir.bullets()
    whole = _whole(ir)
    items = []
    for req in jd.requirements:
        keywords = req.keywords or [req.text]
        found, how, support = 0, "none", []
        for kw in keywords:
            ok, by = _shows(kw, whole)
            if ok:
                found += 1
                how = "exact" if how in ("none", "exact") and by == "exact" else "alias"
                support += [p for p, t in bullets if _shows(kw, norm(t))[0] and p not in support]
        bucket = "has" if found == len(keywords) else "partial" if found else "gap"
        items.append(
            GapItem(requirement_id=req.id, bucket=bucket, support=support[:5], matched_by=how if found else "none")
        )
    return GapAnalysis(items=items)


def _known_texts(ir: ResumeIR, facts: list[Fact] | None) -> list[str]:
    return [_whole(ir), *(norm(f"{f.keyword} {f.text}") for f in facts or [])]


def open_requirements(
    gap: GapAnalysis, ir: ResumeIR, jd: JDAnalysis, facts: list[Fact] | None = None
) -> list[dict[str, object]]:
    """What the keyword pass left open, for the model: which words it found and which it did not."""
    texts, reqs = _known_texts(ir, facts), {r.id: r for r in jd.requirements}
    out: list[dict[str, object]] = []
    for item in gap.items:
        if item.bucket != "has":
            req = reqs[item.requirement_id]
            keywords = req.keywords or [req.text]
            found = [k for k in keywords if any(_shows(k, text)[0] for text in texts)]
            out.append(
                {
                    "id": item.requirement_id,
                    "words_found": found,
                    "words_not_found": [k for k in keywords if k not in found],
                }
            )
    return out


def apply_attested(gap: GapAnalysis, ir: ResumeIR, jd: JDAnalysis, facts: list[Fact]) -> GapAnalysis:
    """Skills the member confirmed in an earlier review count, so they are not asked about twice."""
    if not facts:
        return gap
    whole = _whole(ir)
    confirmed = {f.id: norm(f"{f.keyword} {f.text}") for f in facts}
    reqs = {r.id: r for r in jd.requirements}
    for item in gap.items:
        req = reqs[item.requirement_id]
        keywords = req.keywords or [req.text]
        missing = [k for k in keywords if not _shows(k, whole)[0]]
        cited = [fid for fid, text in confirmed.items() if any(_shows(k, text)[0] for k in missing)]
        if missing and cited:
            left = [k for k in missing if not any(_shows(k, confirmed[fid])[0] for fid in cited)]
            item.bucket = "partial" if left else "has"
            item.matched_by = "attested"
            item.support = list(dict.fromkeys([*item.support, *cited]))[:5]
    return gap


def _stem(word: str) -> str:
    """A light English stem: engineering/engineer, pipelines/pipeline, managed/manage end up equal."""
    if word.endswith("ies") and len(word) >= 5:  # queries/query: without this they never matched
        word = word[:-3] + "y"
    elif word.endswith("ing") and len(word) >= 7:
        word = word[:-3]
    elif word.endswith("ed") and len(word) >= 6:
        word = word[:-2]
    elif word.endswith("s") and not word.endswith("ss") and len(word) >= 5:
        word = word[:-1]
    if word.endswith("e") and len(word) >= 5:
        word = word[:-1]
    return word


def _stem_phrase(text: str) -> str:
    return " ".join(_stem(w) for w in text.split())


def _content_words(text: str) -> set[str]:
    return {_stem(w) for w in norm(text).split() if len(w) > 2 and w not in _STOP}


def _with_industry(words: set[str]) -> set[str]:
    out = set(words)
    for group in INDUSTRY_WORDS:
        stems = {_stem(w) for w in group}
        if stems & words:
            out |= stems
    return out


def apply_semantic(
    gap: GapAnalysis, matches: SemanticMatches, ir: ResumeIR, jd: JDAnalysis, facts: list[Fact] | None = None
) -> tuple[GapAnalysis, list[str]]:
    """Apply model upgrades that pass the rules; returns the new analysis and the reasons for rejections."""
    rank = {"gap": 0, "partial": 1, "has": 2}
    bullets = dict(ir.bullets())
    reqs = {r.id: r for r in jd.requirements}
    by_id = {i.requirement_id: i for i in gap.items}
    texts = _known_texts(ir, facts)
    rejected = []
    for m in matches.matches:
        item = by_id.get(m.requirement_id)
        req = reqs.get(m.requirement_id)
        if item is None or req is None:
            rejected.append(f"{m.requirement_id}: unknown requirement")
            continue
        if rank[m.bucket] <= rank[item.bucket]:
            continue  # the model restated what the keyword pass already found: nothing to apply
        cited = [p for p in m.support if p in bullets]
        if not cited:
            rejected.append(f"{m.requirement_id}: cites no existing bullet")
            continue
        want = _with_industry(_content_words(req.text + " " + req.quote + " " + " ".join(req.keywords)))
        related = [p for p in cited if _content_words(bullets[p]) & want]
        if not related:
            rejected.append(f"{m.requirement_id}: cited bullets share no words with the requirement")
            continue
        # A citation that only repeats the known half of a requirement cannot fill the other half.
        # Related tools may support a partial match, but never stand in for a specific missing tool.
        missing = [k for k in req.keywords if not any(_shows(k, text)[0] for text in texts)]
        if m.bucket == "has" and missing:
            evidence = _content_words(" ".join(bullets[p] for p in related))
            named = any(norm(k) in SKILL_TERMS for k in missing)
            if named or (
                item.bucket == "partial" and any(not _with_industry(_content_words(k)) & evidence for k in missing)
            ):
                rejected.append(f"{m.requirement_id}: no evidence for the missing keyword")
                continue
        item.bucket = m.bucket
        item.support = list(dict.fromkeys(item.support + related))[:5]
        item.matched_by = "semantic"
    return gap, rejected


def fit(gap: GapAnalysis, jd: JDAnalysis) -> FitVerdict:
    musts = [r.id for r in jd.requirements if r.kind == "must"]
    if not musts:
        return FitVerdict(verdict="fit", must_covered=0, must_total=0)
    by_id = {i.requirement_id: i for i in gap.items}
    score = sum(1.0 if by_id[m].bucket == "has" else 0.5 if by_id[m].bucket == "partial" else 0.0 for m in musts)
    share = score / len(musts)
    verdict = "fit" if share >= FIT_THRESHOLDS["fit"] else "stretch" if share >= FIT_THRESHOLDS["stretch"] else "far"
    return FitVerdict(
        verdict=verdict,  # type: ignore[arg-type]
        must_covered=sum(1 for m in musts if by_id[m].bucket != "gap"),
        must_total=len(musts),
        missing_must=[m for m in musts if by_id[m].bucket == "gap"],
    )
