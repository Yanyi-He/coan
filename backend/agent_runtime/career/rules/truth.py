"""The rule layer of the truth guard (docs/AGENT-PLATFORM.md §7.7): what does a rewritten line say that the
sources do not? No model is involved, so the same line always gets the same answer.

Sources are the member's résumé and the facts they confirmed, never the job posting: a word that is only in
the posting is exactly what a rewriter is tempted to add. Checked here: quantities (rules/numbers.py), names
(employers, products, places: capitalised or digit-bearing words), and skills (the posting's keywords plus a
list of common tools). Whether a sentence as a whole follows from its sources is a judgement; the entailment
check (gates.py) makes it for every line that passes here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..gap import ALIASES, _present, _shows, norm
from ..schemas import Fact, FlagKind, GapAnalysis, JDAnalysis, ResumeIR
from .numbers import lost, periods_in, unsupported

# Tools and credentials a rewriter might slip in. The posting's own keywords are added for each run.
SKILL_TERMS = tuple(
    term.strip()
    for term in """
    python, java, javascript, typescript, golang, go, rust, kotlin, swift, scala, ruby, php, c++, c#, matlab, sql,
    nosql, mysql, postgresql, mongodb, redis, cassandra, dynamodb, oracle, snowflake, databricks, bigquery, redshift,
    elasticsearch, opensearch, kafka, rabbitmq, spark, hadoop, airflow, dbt, tableau, looker, power bi, qlik, pandas,
    numpy, scikit-learn, pytorch, tensorflow, keras, langchain, langgraph, llm, rag, machine learning, deep learning,
    computer vision, nlp, react, angular, vue, next.js, node.js, express, django, flask, fastapi, spring boot, .net,
    graphql, grpc, docker, kubernetes, helm, terraform, ansible, jenkins, github actions, gitlab, aws, azure, gcp,
    lambda, ecs, eks, s3, ec2, cloudformation, linux, bash, git, jira, confluence, agile, scrum, kanban, ci/cd, devops,
    microservices, figma, photoshop, illustrator, autocad, solidworks, revit, catia, ansys, plc, salesforce, hubspot,
    sap, quickbooks, xero, netsuite, sharepoint, servicenow, zendesk, google analytics, seo, cpa, cfa, pmp, p.eng, eit,
    cissp, itil, six sigma, red seal, whmis, first aid, forklift, bilingual, french, mandarin, cantonese, spanish
    """.split(",")
)
# Words that are also ordinary English: only the capitalised form is the tool
_CASED = {"go": "Go", "rest": "REST", "excel": "Excel", "express": "Express", "spark": "Spark", "swift": "Swift",
          "ruby": "Ruby", "rust": "Rust", "oracle": "Oracle", "helm": "Helm", "keras": "Keras",
          "bash": "Bash", "scala": "Scala", "agile": "Agile", "lambda": "Lambda", "word": "Word"}  # fmt: skip

_TOKEN = re.compile(r"[A-Za-z0-9][\w+#./&'’-]*[\w+#]|[A-Za-z]")
_SENTENCE_END = re.compile(r"(?:^|[.;:!?。；：！？•(（“\"]\s*)$")
_CJK_ORG = re.compile(r"[\u4e00-\u9fff]{2,12}(?:公司|集团|银行|大学|学院|医院|研究院|事务所)")
_ORDINARY = frozenset(
    "I A An The And Or In On At To Of For With By From As Mr Ms Dr Inc Ltd Corp Co LLC St Ave No".split()
)


@dataclass(frozen=True)
class Flag:
    kind: FlagKind
    detail: str


@dataclass
class Sources:
    """Everything a rewrite may draw on, prepared once per run."""

    ir: ResumeIR
    jd: JDAnalysis
    facts: list[Fact] = field(default_factory=list)
    gap: GapAnalysis | None = None

    def __post_init__(self) -> None:
        self.bullets = dict(self.ir.bullets())
        self.resume = self.ir.text()
        self.facts_text = "\n".join(f"{f.keyword} {f.text}" for f in self.facts)
        self.everything = f"{self.resume}\n{self.facts_text}"
        # For numbers, one text per answer, with the period its question names
        self.figures = [f"{f.text} {periods_in(f.question)}".strip() for f in self.facts]
        self.everything_norm = norm(self.everything)
        self.resume_norm = norm(self.resume)
        self.by_id = {f.id: f for f in self.facts}
        wanted = [k.strip() for r in self.jd.requirements for k in r.keywords if k.strip()]
        self.terms = tuple({t.lower(): t for t in (*SKILL_TERMS, *wanted)}.values())
        # Every spelling of a skill the sources name: "Microsoft Excel" is not a new name when they say "Excel"
        groups = [(canon, *aliases) for canon, aliases in ALIASES.items()]
        spellings = [w for g in groups if any(_present(w, self.everything_norm)[0] for w in g) for w in g]
        spellings.sort(key=len, reverse=True)
        known = "|".join(map(re.escape, spellings)) or "(?!)"
        self.spellings = re.compile(rf"(?<![\w-])(?:{known})(?![\w-])", re.I)
        # The gap analysis tied some lines to requirements. A line that shows a requirement in other words may use
        # its keywords; one that shows part of it may use the ordinary phrases ("automated tests" for a line
        # about pytest) but no tool or name, and the entailment check then judges the sentence.
        self.same_meaning: dict[str, set[str]] = {}
        requirements = {r.id: r for r in self.jd.requirements}
        for item in self.gap.items if self.gap else []:
            if item.bucket == "gap" or item.requirement_id not in requirements:
                continue
            words = requirements[item.requirement_id].keywords
            if not (item.bucket == "has" and item.matched_by == "semantic"):
                words = [w for w in words if not names(f"a {w}") and not any(mentions(t, w) for t in SKILL_TERMS)]
            for path in item.support:
                self.same_meaning.setdefault(path, set()).update(words)

    def confirmed(self) -> list[Fact]:
        """Skills the member confirmed that the résumé does not mention yet."""
        return [f for f in self.facts if f.kind == "skill" and f.keyword and not self.in_resume(f.keyword)]

    def in_resume(self, term: str) -> bool:
        return mentions(term, self.resume, self.resume_norm)

    def support_text(self, refs: list[str]) -> list[str]:
        out = [self.bullets[r] for r in refs if r in self.bullets]
        return out + [f"{self.by_id[r].keyword} {self.by_id[r].text}" for r in refs if r in self.by_id]


def mentions(term: str, text: str, normed: str | None = None) -> bool:
    cased = _CASED.get(term.lower())
    if cased is not None:
        return bool(re.search(rf"(?<![\w+#]){re.escape(cased)}(?![\w+#])", text))
    return _present(term, normed if normed is not None else norm(text))[0]


def _known(term: str, sources: Sources) -> bool:
    """The sources name the skill, an alias of it, or something that implies it (MySQL shows SQL)."""
    if term.lower() in _CASED:
        return mentions(term, sources.everything)
    return _shows(term, sources.everything_norm)[0]


def new_skills(text: str, path: str, sources: Sources) -> list[str]:
    allowed = sources.same_meaning.get(path, set())
    normed = norm(text)
    found = []
    for term in sources.terms:
        if term in allowed or not mentions(term, text, normed):
            continue
        if not _known(term, sources):
            found.append(term)
    # "machine learning" already covers "ml": report each skill once
    canon = {a: c for c, aliases in ALIASES.items() for a in aliases}
    return list(dict.fromkeys(canon.get(t.lower(), t) for t in found))


_DENIAL = re.compile(
    r"^\W*(?:nope|never|none|no|not(?!\s+only)|(?:i\s+)?(?:haven['’]?t|have\s+not|have\s+never|don['’]?t|do\s+not|"
    r"didn['’]?t|did\s+not))\b|^\W*(?:没有|没用过|没做过|没接触过|从未|从没|不会|暂无|无经验|否)",
    re.I,
)


def denies(answer: str) -> bool:
    """ "No, only MySQL" as the note to a "yes": the skill must not end up on the résumé."""
    return bool(_DENIAL.search(answer))


def names(text: str) -> list[str]:
    """Words that look like names: capitalised inside a sentence, or carrying capitals or digits anywhere."""
    out = []
    for m in _TOKEN.finditer(text):
        word = m.group(0).rstrip(".'’-")
        if word in _ORDINARY or word.isdigit() or re.fullmatch(r"[\d.,]+[kKmMbBx%+]?", word):
            continue
        inner = any(c.isupper() for c in word[1:]) or (word[0].isalpha() and any(c.isdigit() for c in word))
        opens = bool(_SENTENCE_END.search(text[: m.start()]))
        if inner or (word[0].isupper() and not opens):
            out.append(word)
    out.extend(_CJK_ORG.findall(text))
    return list(dict.fromkeys(out))


def new_names(text: str, path: str, sources: Sources) -> list[str]:
    allowed = norm(" ".join(sources.same_meaning.get(path, set())))
    out = []
    for word in names(sources.spellings.sub(lambda m: m.group(0).lower(), text)):
        if _CJK_ORG.fullmatch(word):
            if word not in sources.everything:
                out.append(word)
            continue
        parts = [p for p in re.split(r"[/&-]", word) if len(p) > 1] or [word]
        if all(_present(p, sources.everything_norm)[0] or _present(p, allowed)[0] for p in parts):
            continue
        stem = re.sub(r"ful$", "", word)  # RESTful for REST
        if _shows(word, sources.everything_norm)[0] or _present(stem, sources.everything_norm)[0]:
            continue
        out.append(word)
    return out


def check(text: str, path: str, sources: Sources, support: list[str] | None = None) -> list[Flag]:
    """What `text` adds that no source states. `support` are the lines and facts the change says it draws on."""
    original = sources.bullets.get(path, "")
    drawn_on = [*sources.support_text(support or []), *sources.figures]
    flags = [Flag("new_number", q.raw) for q in unsupported(text, drawn_on, original, elsewhere=sources.resume)]
    skills = new_skills(text, path, sources)
    flags += [Flag("new_skill", s) for s in skills]
    covered = norm(" ".join(skills))
    flags += [Flag("new_entity", n) for n in new_names(text, path, sources) if not _present(n, covered)[0]]
    return flags


def dropped_facts(original: str, revised: str, *, strict: bool) -> list[Flag]:
    """What the original states and the revision lost: numbers always, and with `strict` (lines that take in a
    confirmed skill) names and tools as well."""
    flags = [Flag("lost_fact", q.raw) for q in lost(original, revised)]
    if strict:
        normed = norm(revised)
        flags += [Flag("lost_fact", n) for n in names(original) if not _present(n, normed)[0]]
        old = norm(original)
        flags += [
            Flag("lost_fact", t) for t in SKILL_TERMS if mentions(t, original, old) and not mentions(t, revised, normed)
        ]
    return list(dict.fromkeys(flags))


def job_titles(ir: ResumeIR) -> list[str]:
    return [
        re.split(r"\s{2,}|[,|·–—]| at ", e.heading)[0].strip()
        for s in ir.sections
        if s.kind == "experience"
        for e in s.entries
        if e.heading
    ]


def new_title(text: str, original: str, sources: Sources) -> str | None:
    """The posting's job title used in a line whose original did not have it, when no past job carried it."""
    title = re.split(r"[,(|–—]| - ", sources.jd.title)[0].strip()
    if len(title.split()) < 2 or not _present(title, norm(text))[0] or _present(title, norm(original))[0]:
        return None
    held = norm(" ; ".join(job_titles(sources.ir)))
    return None if _present(title, held)[0] else title
