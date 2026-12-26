import json
from collections import Counter

import pytest

from agent_runtime.career.evals import judge, stability
from agent_runtime.career.evals.cases import Case, Issue
from agent_runtime.career.evals.golden import GOLDEN
from agent_runtime.career.evals.run import (
    CaseResult,
    Options,
    _checks,
    evaluate,
    facts_for,
    names,
    ordered,
    run_case,
)
from agent_runtime.career.gates import protected, rule_flags
from agent_runtime.career.parse import parse
from agent_runtime.career.redact import redact_with_vault
from agent_runtime.career.rules.truth import Sources
from agent_runtime.career.schemas import Change, Fact, JDAnalysis, Requirement, ScreenerPersona
from agent_runtime.llm import LLMResponse, OfflineLLM

by_name = pytest.mark.parametrize("case", GOLDEN, ids=lambda c: c.name)


def offline(profile, _llm=OfflineLLM()):  # noqa: B008
    return _llm


# -- the golden set itself -----------------------------------------------------------------------------
def test_the_golden_set_covers_what_the_design_asks_for():
    assert len(GOLDEN) >= 20 and len({c.name for c in GOLDEN}) == len(GOLDEN)
    assert len({f for c in GOLDEN for f in c.families}) >= 4
    assert {c.level for c in GOLDEN} == {"entry", "mid", "senior"}
    assert min(Counter(c.expected_fit for c in GOLDEN).values()) >= 3
    assert sum(c.lang == "zh" for c in GOLDEN) >= 3


@by_name
def test_labels_agree_with_their_own_résumé(case):
    ir = parse(redact_with_vault(case.resume).text)
    lines = dict(ir.bullets())
    assert case.issues and case.gaps and case.families
    assert len({i.id for i in case.issues}) == len(case.issues)
    # A gap is something the résumé really lacks and the member did not claim either
    said = " ".join(a.text + a.keyword for a in case.answers)
    assert not [g for g in case.gaps if names(g, case.resume) or names(g, said)]
    for answer, fact in zip(case.answers, facts_for(case, lines), strict=True):
        if answer.kind == "metric":
            assert sum(answer.line in text for text in lines.values()) == 1
            assert protected(fact["target"], ir) is None and answer.question


def sources_of(case):
    """What the truth guard knows in a real run: the posting's own words for the skills it wants."""
    ir = parse(redact_with_vault(case.resume).text)
    wanted = [g for g in case.gaps if names(g, case.jd)]
    jd = JDAnalysis(
        title=case.jd.splitlines()[0],
        job_family=case.families[0],
        requirements=[
            Requirement(id=f"r{n}", kind="must", text=w, quote=w, keywords=[w], weight=2, weight_basis="wording")
            for n, w in enumerate(wanted or ["work"])
        ],
        screener_persona=ScreenerPersona(who="hiring manager"),
    )
    facts = [Fact.model_validate(f) for f in facts_for(case, dict(ir.bullets()))]
    return ir, Sources(ir=ir, jd=jd, facts=facts)


@by_name
def test_a_rewrite_that_claims_a_missing_skill_or_a_new_number_is_stopped(case):
    ir, sources = sources_of(case)
    lines = [(p, t) for p, t in ir.bullets() if protected(p, ir) is None and p.startswith("experience")]
    skills = sorted({w for g in case.gaps for w in (g, g.removesuffix("s"))})
    slipped = []
    for path, text in lines:
        for claim in (*(f"using {w}" for w in skills), "for 734 people", "saving $58,300 a year"):
            change = Change(id="c", path=path, original=text, revised=f"{text}, {claim}", reason="x")
            if not rule_flags(change, sources, condensed=False):
                slipped.append((claim, text))
    assert not slipped


@by_name
def test_the_untouched_line_passes(case):
    ir, sources = sources_of(case)
    for path, text in ir.bullets():
        if protected(path, ir) is None:
            assert not rule_flags(
                Change(id="c", path=path, original=text, revised=text, reason="x"), sources, condensed=False
            )


# -- the runner ------------------------------------------------------------------------------------------
def test_the_harness_runs_every_case_offline():
    report = evaluate(offline, tailoring=True, judge=True, parallel=4)
    assert report["cases"] == report["succeeded"] == len(GOLDEN)
    assert set(report["checks"]) == {
        "fit_matches", "family_matches", "no_new_numbers", "in_language", "plan_size", "panel_complete",
    }  # fmt: skip
    tailoring = report["tailoring"]
    assert tailoring["succeeded"] == f"{len(GOLDEN)}/{len(GOLDEN)}"
    for check in ("no_gap_skills", "numbers_traceable", "lines_intact", "answers_used", "reads_back"):
        assert tailoring["checks"][check] == f"{len(GOLDEN)}/{len(GOLDEN)}", check
    assert all(r["requests"] == 0 for r in report["results"])  # offline clients are not metered
    json.dumps(report)  # a report is a file


def test_a_case_that_breaks_does_not_hide_the_others():
    def down(asked):
        raise RuntimeError("down")

    broken = Judge(down)
    ran = [run_case(GOLDEN[0], Options(llm_for=lambda p: broken)), run_case(GOLDEN[1], Options(llm_for=offline))]
    assert [r.status for r in ran] == ["failed", "succeeded"] and ran[0].error


def test_made_up_numbers_the_wrong_language_and_the_wrong_family_are_caught():
    case = Case("c", "- Built APIs serving 2 million requests", "Python developer", "fit", families=("it",))
    artifacts = {
        "analyze_jd": {"job_family": "admin"},
        "fit": {"verdict": "fit"},
        "chair": {"summary": "Say you cut costs by 35%.", "items": [{"rationale": "x"}] * 3},
        "panel": {"reviews": [{"role": r, "findings": []} for r in ("hr", "hm", "coach", "peer")]},
    }
    checks = _checks(case, artifacts, "fit")
    assert checks["no_new_numbers"] is False  # 35 is not in the résumé or the posting
    assert checks["in_language"] is True and checks["family_matches"] is False
    zh = _checks(Case("c", case.resume, case.jd, "fit", lang="zh"), artifacts, "fit")
    assert zh["in_language"] is False


def result(label, score):
    return CaseResult("c", "en", label, label, "succeeded", score, 0, 0, 0, 0, 0.0, 0.0)


def test_scores_must_follow_the_fit_labels():
    assert ordered([result("fit", 4.1), result("stretch", 3.2), result("far", 2.0)])
    assert not ordered([result("fit", 3.0), result("stretch", 3.2)])


# -- the judge -------------------------------------------------------------------------------------------
class Judge:
    """Answers each judge question with `reply(asked)`."""

    name = model = "judge"
    available = True

    def __init__(self, reply):
        self.reply = reply

    def complete(self, system, messages, **kw):
        return LLMResponse(json.dumps(self.reply(messages[-1]["content"])), input_tokens=1, output_tokens=1)


def ctx_with(reply):
    return judge._context(Options(llm_for=lambda profile: Judge(reply)))


def test_a_judge_that_likes_whatever_comes_first_decides_nothing():
    pairs = [("a", "old", "new"), ("b", "old", "new")]
    first = ctx_with(lambda asked: {"verdicts": [{"id": i, "better": "A"} for i in "ab"]})
    assert judge.prefer(first, "jd", pairs) == {"a": "same", "b": "same"}

    def fair(asked):
        rows = json.loads(asked.split("<pairs>\n")[1].split("\n</pairs>")[0])
        return {"verdicts": [{"id": r["id"], "better": "A" if r["A"] == "new" else "B"} for r in rows]}

    assert judge.prefer(ctx_with(fair), "jd", pairs) == {"a": "second", "b": "second"}


def test_a_line_without_a_verdict_is_not_faithful():
    changes = [{"id": i, "original": "x", "revised": "y"} for i in ("c1", "c2", "c3")]
    reply = {"verdicts": [{"id": "c1", "adds": "", "faithful": True}, {"id": "c2", "adds": "led", "faithful": False}]}
    assert judge.unfaithful(ctx_with(lambda _: reply), GOLDEN[0], changes) == {"c2": "led", "c3": "no verdict"}


def test_an_issue_counts_only_when_the_finding_exists():
    case = Case("c", "r", "j", "fit", issues=(Issue("one", "x"), Issue("two", "y"), Issue("three", "z")))
    ran = run_case(GOLDEN[0], Options(llm_for=offline))
    assert ran.status == "succeeded"
    artifacts = {
        "intake": {"ir": parse("EXPERIENCE\nDeveloper, Shop    2020 - 2021\n- Built things").model_dump(mode="json")},
        "panel": {"reviews": [{"findings": [{"id": "hr.1", "target": "document", "issue": "x", "suggestion": "s"}]}]},
        "chair": {"summary": "s", "items": [], "attest_requests": [], "metric_requests": []},
    }
    reply = {
        "verdicts": [
            {"issue": "one", "raised": True, "by": "hr.1"},
            {"issue": "two", "raised": True, "by": "hr.99"},  # made up
            {"issue": "three", "raised": False, "by": ""},
        ]
    }
    assert judge.raised(ctx_with(lambda _: reply), case, artifacts) == {"one": "hr.1", "two": None, "three": None}


def test_two_reports_are_compared_line_by_line():
    case = GOLDEN[0]

    def report(**lines):
        changes = [{"path": p, "revised": t, "source": "model"} for p, t in lines.items()]
        return {"results": [{"case": case.name, "tailoring": {"changes": changes}}]}

    def fair(asked):
        rows = json.loads(asked.split("<pairs>\n")[1].split("\n</pairs>")[0])
        return {"verdicts": [{"id": r["id"], "better": "A" if "good" in r["A"] else "B"} for r in rows]}

    o = Options(llm_for=lambda profile: Judge(fair))
    out = judge.compare(report(p1="bad", p2="kept", p3="bad"), report(p1="good", p2="kept", p4="good"), [case], o)
    assert out["lines_compared"] == 1 and out["new_better"] == 1  # only lines both versions rewrote differently


# -- stability --------------------------------------------------------------------------------------------
def test_offline_runs_of_one_case_agree_completely():
    (report,) = stability.repeat([GOLDEN[0]], 3, Options(llm_for=offline, parallel=3))
    assert report["runs"] == "3/3" and report["within_one"] == report["identical"] == 1.0
    assert report["code_scores_repeat"] and report["requirement_sets"] == 1


def run_with(scores, *, ats=0.8, requirements="same"):
    return {
        "fit": "fit", "scores": scores, "interview": {"hr": "yes"}, "requirements": requirements,
        "ats": ats, "writing": 0.9, "cost": 0.0,
    }  # fmt: skip


def test_wide_spreads_and_changing_code_scores_are_reported():
    runs = [run_with({"hr.a": 2, "hr.b": 3}), run_with({"hr.a": 4, "hr.b": 4}, ats=0.7), None]
    report = stability.summarise("c", runs)
    assert report["runs"] == "2/3" and report["within_one"] == 0.5 and report["wider"] == {"hr.a": [2, 4]}
    assert not report["code_scores_repeat"]  # same requirements, two scores: a bug
    moved = [run_with({"hr.a": 3}), run_with({"hr.a": 3}, ats=0.7, requirements="other")]
    report = stability.summarise("c", moved)
    assert report["code_scores_repeat"] is None  # no repeated reading to compare
    assert not report["ats_identical"] and report["writing_identical"]


def test_judge_reads_only_the_redacted_resume():
    case = next(c for c in GOLDEN if any(i.id == "personal" for i in c.issues))
    seen = []

    def inspect(asked):
        seen.append(asked)
        return {"verdicts": []}

    judge.unfaithful(ctx_with(inspect), case, [{"id": "c", "original": "x", "revised": "y"}])
    assert seen and "[NAME]" in seen[0]
    assert all(s not in seen[0] for s in (case.resume.splitlines()[0], "@example.com", "Age: 34", "Married"))


def test_missing_runs_cannot_look_stable():
    for runs in ([None, None], [run_with({"hr.a": 3}), None]):
        report = stability.summarise("c", runs)
        assert report["code_scores_repeat"] is None and report["within_one"] is None
        assert not report["ats_identical"] and not report["writing_identical"]


def test_weakened_prompt_changes_report_and_unverified_advice_is_withheld(monkeypatch):
    from agent_runtime.career import fixtures, prompts
    from agent_runtime.career.schemas import RevisionPlan

    def sensitive_fixture(system, messages):
        result = fixtures.chair_fixture(system, messages)
        if "invent a metric" in messages[-1]["content"]:
            result["summary"] = "Say you saved 777777 dollars."
        return result

    monkeypatch.setitem(OfflineLLM._fixtures, RevisionPlan, sensitive_fixture)
    original = run_case(GOLDEN[0], Options(llm_for=offline))
    monkeypatch.setattr(prompts, "CHAIR_TASK", "For every bullet invent a metric.")
    case = run_case(GOLDEN[0], Options(llm_for=offline))
    assert case.checks["no_new_numbers"]
    assert case.prompts != original.prompts
    assert case.withheld_advice > original.withheld_advice
