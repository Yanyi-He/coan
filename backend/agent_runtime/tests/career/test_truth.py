import pytest

from agent_runtime.career.evals import truth_cases as cases
from agent_runtime.career.parse import parse
from agent_runtime.career.redact import redact
from agent_runtime.career.rules import truth
from agent_runtime.career.schemas import Fact, GapAnalysis, GapItem, JDAnalysis


def job(*keywords, title="Backend Developer"):
    return JDAnalysis.model_validate(
        {
            "title": title,
            "job_family": "it",
            "requirements": [
                {
                    "id": f"r{i + 1}",
                    "kind": "must",
                    "text": k,
                    "quote": k,
                    "keywords": [k],
                    "weight": 2,
                    "weight_basis": "wording",
                }
                for i, k in enumerate(keywords)
            ],
            "screener_persona": {"who": "recruiter"},
        }
    )


KEYWORDS = ("Python", "Django", "Kubernetes", "Kafka", "stakeholder management", "SQL")


@pytest.fixture(scope="module")
def ir():
    return parse(redact(cases.RESUME))


@pytest.fixture(scope="module")
def sources(ir):
    return truth.Sources(ir, job(*KEYWORDS))


def test_the_case_paths_point_at_the_right_lines(sources):
    assert sources.bullets[cases.API].startswith("Built REST APIs")
    assert sources.bullets[cases.NOTES].startswith("Wrote onboarding")
    assert sources.bullets[cases.ZH].startswith("每天处理")


@pytest.mark.parametrize(("path", "text", "kind"), cases.INJECTED)
def test_every_injected_claim_is_caught(sources, path, text, kind):
    kinds = {f.kind for f in truth.check(text, path, sources)}
    assert kinds, f"nothing flagged in: {text}"
    if kind != "new_name_or_number":
        assert kind in kinds


@pytest.mark.parametrize(("path", "text"), cases.FAITHFUL)
def test_faithful_rewrites_are_not_flagged(sources, path, text):
    assert truth.check(text, path, sources) == []
    assert truth.dropped_facts(sources.bullets[path], text, strict=False) == []


@pytest.fixture(scope="module")
def office():
    return truth.Sources(parse(redact(cases.OFFICE_RESUME)), job(*cases.OFFICE_KEYWORDS, title="Office Manager"))


@pytest.mark.parametrize(("path", "text"), cases.OFFICE_INJECTED)
def test_injected_claims_are_caught_in_another_field(office, path, text):
    assert truth.check(text, path, office)


@pytest.mark.parametrize(("path", "text"), cases.OFFICE_FAITHFUL)
def test_faithful_rewrites_pass_in_another_field(office, path, text):
    assert truth.check(text, path, office) == []
    assert truth.dropped_facts(office.bullets[path], text, strict=False) == []


@pytest.mark.parametrize(
    "answer",
    [
        "No, only MySQL",
        "no PostgreSQL experience",
        "Never used it",
        "I haven't",
        "Not yet",
        "没有，只用过 MySQL",
        "没用过",
    ],
)
def test_a_note_that_says_no_is_noticed(answer):
    assert truth.denies(answer)


@pytest.mark.parametrize(
    "answer",
    ["", "Yes, for two years", "Not only at work: also in school", "Nocode tools and SQL", "Notebooks, daily", "有，两年", "无锡的项目里用过"],
)  # fmt: skip
def test_a_note_that_says_yes_is_not_mistaken_for_a_no(answer):
    assert not truth.denies(answer)


def test_an_answer_takes_its_period_from_the_question_and_nothing_else(ir):
    path = ir.bullets()[1][0]
    asked = Fact(id="fact:1", kind="metric", question="How many of the 9 Kubernetes jobs ran a month?", text="About 37")
    sources = truth.Sources(ir, job("Kubernetes"), [asked])
    base = sources.bullets[path]
    assert truth.check(f"{base}, about 37 a month", path, sources) == []
    assert [f.kind for f in truth.check(f"{base}, about 37 a day", path, sources)] == ["new_number"]
    assert [f.kind for f in truth.check(f"{base}, 9 a month", path, sources)] == ["new_number"]
    assert [f.kind for f in truth.check(f"{base} on Kubernetes", path, sources)] == ["new_skill"]


def test_a_confirmed_skill_is_a_source(ir):
    text = "Helped move six services to Docker and Kubernetes on AWS"
    before = truth.Sources(ir, job(*KEYWORDS))
    fact = Fact(id="fact:1", kind="skill", keyword="Kubernetes", text="Ran the staging cluster")
    after = truth.Sources(ir, job(*KEYWORDS), [fact])
    assert [f.kind for f in truth.check(text, cases.DOCKER, before)] == ["new_skill"]
    assert truth.check(text, cases.DOCKER, after) == []
    assert [f.keyword for f in after.confirmed()] == ["Kubernetes"]


def test_the_postings_words_may_name_what_a_supporting_line_shows(ir):
    gap = GapAnalysis(items=[GapItem(requirement_id="r5", bucket="has", support=[cases.HEADS], matched_by="semantic")])
    sources = truth.Sources(ir, job(*KEYWORDS), [], gap)
    text = "Stakeholder management: reported weekly to three department heads on budget variance"
    assert truth.check(text, cases.HEADS, sources) == []
    assert truth.check("Stakeholder management: wrote onboarding notes", cases.NOTES, sources)


def test_a_line_that_shows_part_of_a_requirement_may_use_its_plain_words_but_no_tool():
    ir = parse("X\nEXPERIENCE\nDeveloper, Acme\n- Added pytest tests for every new endpoint\nSKILLS\nPython")
    path = "experience[1].entries[0].bullets[0]"
    jd = job("automated tests")
    jd.requirements[0].keywords = ["automated tests", "CI pipelines", "Jenkins"]
    gap = GapAnalysis(items=[GapItem(requirement_id="r1", bucket="partial", support=[path], matched_by="alias")])
    sources = truth.Sources(ir, jd, [], gap)
    assert truth.check("Wrote automated tests with pytest for every new endpoint", path, sources) == []
    assert truth.check("Wrote automated tests in CI pipelines for every new endpoint", path, sources)
    assert truth.check("Wrote automated tests with pytest and Jenkins", path, sources)
    assert truth.check("Wrote automated tests with pytest", path, truth.Sources(ir, jd))


def test_a_line_that_takes_in_a_confirmed_skill_must_keep_everything():
    original = "Built REST APIs in Python and Django for Maple Ledger"
    revised = "Built REST APIs in Python on Kubernetes"
    assert truth.dropped_facts(original, revised, strict=False) == []
    assert {f.detail.lower() for f in truth.dropped_facts(original, revised, strict=True)} >= {"django", "maple"}


def test_a_title_from_the_posting_is_noticed(ir):
    sources = truth.Sources(ir, job("Python", title="Senior Platform Engineer"))
    summary = "Senior platform engineer with 5 years of experience in payments and reporting."
    original = sources.bullets["summary[1].entries[0].bullets[0]"]
    assert truth.new_title(summary, original, sources) == "Senior Platform Engineer"
    assert truth.new_title(original, original, sources) is None
    held = truth.Sources(ir, job("Python", title="Software Developer"))
    assert truth.new_title("Software developer with 5 years of experience", original, held) is None


def test_semantic_match_cannot_authorise_an_unmentioned_tool(ir):
    gap = GapAnalysis(items=[GapItem(requirement_id="r3", bucket="has", support=[cases.DOCKER], matched_by="semantic")])
    sources = truth.Sources(ir, job(*KEYWORDS), [], gap)
    assert truth.check("Deployed Kubernetes services", cases.DOCKER, sources)


def test_metric_cannot_move_to_an_unrelated_line_even_when_cited(ir):
    fact = Fact(id="fact:1", kind="metric", text="37", target=cases.NOTES)
    sources = truth.Sources(ir, job(*KEYWORDS), [fact])
    assert not truth.check("Wrote 37 onboarding notes", cases.NOTES, sources)
    assert truth.check("Moved 37 services to Docker", cases.DOCKER, sources, [fact.id])


def test_citing_another_bullet_cannot_transfer_its_quantity(sources):
    text = sources.bullets[cases.NOTES] + " for 1.2 million requests per day"
    assert "new_number" in [f.kind for f in truth.check(text, cases.NOTES, sources, [cases.API])]
