"""Selection, gates, the loop and the member's decisions, with a scripted model."""

import json
import re

import pytest

from agent_runtime.career import finalize as fin
from agent_runtime.career import gates, shortlist
from agent_runtime.career.pipeline import STAGES, TAILOR_STAGES, report, sources_from
from agent_runtime.career.reward import reward
from agent_runtime.career.schemas import (
    AuditNote,
    ChangeDecision,
    Decisions,
    Fact,
    Round,
    TitleDecision,
)
from agent_runtime.career.tailor import feedback_of
from agent_runtime.harness import Budget, MemoryStore, RunContext, StageFailed, execute
from agent_runtime.llm import OfflineLLM
from agent_runtime.types import LLMResponse

B0 = "experience[1].entries[0].bullets[0]"  # Built REST APIs ... 2 million requests per day
B1 = "experience[1].entries[0].bullets[1]"  # Responsible for deploying services to AWS with Docker
B2 = "experience[1].entries[0].bullets[2]"  # Helped with code reviews for the team
B3 = "experience[1].entries[1].bullets[0]"  # Wrote SQL reports in PostgreSQL ...
B4 = "experience[1].entries[1].bullets[1]"  # Reported weekly to three department heads ...
SKILLS = "skills[3].entries[0].bullets[0]"
K8S = {"id": "fact:1", "kind": "skill", "keyword": "Kubernetes", "text": "Ran the staging cluster at Example Corp"}


class Client:
    """A model that plays scripted replies for the tailoring calls and the offline samples for all others."""

    name = model = "scripted"
    available = True

    def __init__(self, **scripts):
        self.scripts = {k: list(v) for k, v in scripts.items()}
        self.calls = []

    def _role(self, title, text):
        if title == "AuditReply":
            return "hr" if "the recruiter who screens" in text else "hm"
        if title == "RewriteReply":
            return "retry" if "<turned_down>" in text and "Task: some of your" in text else "rewrite"
        return {"EntailmentReply": "judge", "RelevanceReply": "select"}.get(title, title)

    def complete(self, system, messages, **kw):
        asked = next((m["content"] for m in reversed(messages) if "JSON Schema:\n" in m["content"]), None)
        if asked is None:  # the prompt-cache warm-up
            return LLMResponse("Ready.", input_tokens=10, output_tokens=1)
        title = json.loads(asked.split("JSON Schema:\n", 1)[1])["title"]
        role = self._role(title, asked)
        if role in ROLES:
            self.calls.append((role, system, asked))
        script = self.scripts.get(role)
        if script:
            reply = script.pop(0) if len(script) > 1 else script[0]
            reply = reply(asked) if callable(reply) else reply
        else:
            schema = next(k for k in OfflineLLM._fixtures if k.__name__ == title)
            reply = OfflineLLM.fixture_for(schema)(system, messages)
        return LLMResponse(reply if isinstance(reply, str) else json.dumps(reply), input_tokens=10, output_tokens=5)


ROLES = ("select", "rewrite", "retry", "judge", "hr", "hm")


def change(path, revised, **extra):
    return {"path": path, "revised": revised, "reason": "WHY-MARKER clearer verb", **extra}


def audit(verdict, notes=()):
    return {"verdict": verdict, "summary": "ok", "notes": [{"target": t, "issue": i} for t, i in notes]}


def run(jd_text, resume_text, llm, *, store=None, facts=(), budget=None, **inputs):
    store = store or MemoryStore()
    ctx = RunContext(
        store=store,
        llm_for=lambda profile: llm,
        budget=budget or Budget(max_calls=80, max_tokens=10**6),
        lang="en",
        inputs={"jd_text": jd_text, "resume_text": resume_text, "facts": list(facts), **inputs},
    )
    outcome = execute(ctx, (*STAGES, *TAILOR_STAGES))
    return ctx, outcome


def tailored(ctx):
    return ctx.artifacts["rewrite"]


# -- the happy path ------------------------------------------------------------------------------
def test_offline_run_pauses_for_the_member(jd_text, resume_text):
    ctx, outcome = run(jd_text, resume_text, OfflineLLM(), facts=[K8S])
    assert (outcome.status, outcome.reason) == ("awaiting_user", "changes")
    result = tailored(ctx)
    by_path = {c.path: c for c in result.changes}
    assert by_path[B1].revised == "Deploying services to AWS with Docker"
    assert by_path[SKILLS].revised.endswith(", Kubernetes") and by_path[SKILLS].source == "code"
    assert result.gates.ats_after.overall > result.gates.ats_before.overall
    assert "tailored" in report(ctx.artifacts) and "final" not in report(ctx.artifacts)
    assert all("Sample" in c.reason for c in result.changes if c.source == "model")


# -- gate 1: protected fields -----------------------------------------------------------------------
@pytest.mark.parametrize(
    "path",
    [
        "experience[1].entries[0].heading",  # title and employer
        "experience[1].entries[0].org",
        "experience[1].entries[0].start",
        "experience[1].entries[0]",
        "education[2].entries[0].heading",  # degree and school
        "education[2].entries[0].bullets[0]",
        "header[0].entries[0].heading",
        "experience[1].entries[9].bullets[0]",
        "projects[1].entries[0].bullets[0]",
        "summary",
        "document",
        "",
    ],
)
def test_changes_to_protected_fields_are_dropped(jd_text, resume_text, path):
    llm = Client(
        rewrite=[{"changes": [change(path, "Staff Engineer, Better Corp")]}],
        hr=[audit("advance")],
        hm=[audit("advance")],
    )
    ctx, _ = run(jd_text, resume_text, llm)
    result = tailored(ctx)
    assert result.changes == []
    assert [d.kind for d in result.dropped] == ["protected"]
    assert "retry" not in [c[0] for c in llm.calls]  # a protected field is never tried again


def test_certificates_and_placeholders_are_protected(jd_text):
    resume = (
        "Alex Sample\nalex@example.com\nEXPERIENCE\nDeveloper, Example Corp  2020 - 2023\n"
        "- Built a claims API, code at https://example.com/claims\n- Wrote tests in Python\n"
        "CERTIFICATIONS\nAWS Certified Developer, 2022\n"
    )
    cert = "skills[2].entries[0].bullets[0]"
    link = "experience[1].entries[0].bullets[0]"
    llm = Client(
        rewrite=[{"changes": [change(cert, "AWS Certified Architect, 2022"), change(link, "Built a claims API")]}],
        hr=[audit("advance")],
        hm=[audit("advance")],
    )
    ctx, _ = run(jd_text, resume, llm, continue_if_far=True)
    assert {(d.path, d.kind) for d in tailored(ctx).dropped} == {(cert, "protected"), (link, "protected")}


# -- gate 2: truth ---------------------------------------------------------------------------------
def test_a_skill_from_the_gap_never_appears_until_it_is_confirmed(jd_text, resume_text):
    line = "Deployed services to AWS with Docker and Kubernetes"
    script = dict(rewrite=[{"changes": [change(B1, line)]}], hr=[audit("advance")], hm=[audit("advance")])
    ctx, _ = run(jd_text, resume_text, Client(**script))
    assert [d.kind for d in tailored(ctx).dropped] == ["new_skill"]
    assert "Kubernetes" not in " ".join(c.revised for c in tailored(ctx).changes)

    ctx, _ = run(jd_text, resume_text, Client(**script), facts=[K8S])
    assert {c.path for c in tailored(ctx).changes} == {B1, SKILLS}


def test_a_confirmed_skill_takes_at_most_two_lines_and_the_skills_list(jd_text, resume_text):
    lines = {
        B0: "Built REST APIs in Python and Django serving 2 million requests per day on Kubernetes",
        B1: "Deployed services to AWS with Docker and Kubernetes",
        B2: "Supported code reviews for the team, Kubernetes manifests included",
    }
    llm = Client(
        rewrite=[{"changes": [change(p, t) for p, t in lines.items()]}], hr=[audit("advance")], hm=[audit("advance")]
    )
    ctx, _ = run(jd_text, resume_text, llm, facts=[K8S])
    result = tailored(ctx)
    assert {c.path for c in result.changes} == {B0, B1, SKILLS}
    assert [(d.path, d.kind) for d in result.dropped] == [(B2, "placement")]
    assert result.unplaced_keywords == []


def test_the_entailment_check_drops_what_the_rules_cannot_see(jd_text, resume_text):
    line = "Led code reviews for the team"

    def judge(text):
        items = json.loads(re.search(r"<items>\n(.*)\n</items>", text, re.S).group(1))
        return {"items": [{"change_id": i["change_id"], "supported": False, "unsupported": "Led"} for i in items]}

    llm = Client(rewrite=[{"changes": [change(B2, line)]}], judge=[judge], hr=[audit("advance")], hm=[audit("advance")])
    ctx, _ = run(jd_text, resume_text, llm)
    assert [(d.kind, d.detail) for d in tailored(ctx).dropped] == [("unsupported_claim", "Led")]


def test_a_line_without_a_verdict_is_not_let_through(jd_text, resume_text):
    llm = Client(
        rewrite=[{"changes": [change(B2, "Supported code reviews for the team")]}],
        judge=[{"items": []}],
        hr=[audit("advance")],
        hm=[audit("advance")],
    )
    ctx, _ = run(jd_text, resume_text, llm)
    assert tailored(ctx).changes == []
    llm.scripts["judge"] = ["not json"]
    with pytest.raises(StageFailed) as failed:
        run(jd_text, resume_text, Client(rewrite=[{"changes": [change(B2, "Supported code reviews")]}], judge=["nope"]))
    assert failed.value.code == "truth_check_failed"


# -- gate 3: writing ---------------------------------------------------------------------------------
def test_a_retry_for_writing_still_passes_the_truth_guard(jd_text, resume_text):
    weak = change(B0, "Responsible for REST APIs in Python and Django serving 2 million requests per day")
    lie = change(B0, "Built 12 REST APIs in Python and Django serving 2 million requests per day")
    good = change(B0, "Developed REST APIs in Python and Django serving 2 million requests per day")
    readers = dict(hr=[audit("advance")], hm=[audit("advance")])

    ctx, _ = run(jd_text, resume_text, Client(rewrite=[{"changes": [weak]}], retry=[{"changes": [lie]}], **readers))
    assert tailored(ctx).changes == []
    flags = [f.kind for f in tailored(ctx).gates.flags]
    assert flags == ["writing", "new_number"]

    ctx, _ = run(jd_text, resume_text, Client(rewrite=[{"changes": [weak]}], retry=[{"changes": [good]}], **readers))
    assert [c.revised for c in tailored(ctx).changes] == [good["revised"]]
    assert [f.action for f in tailored(ctx).gates.flags] == ["regenerated"]
    assert tailored(ctx).dropped == []


def test_a_rewrite_cannot_smuggle_in_lines_or_controls():
    assert gates.clean_line("• Built\nEDUCATION\u202e\nPhD, Big School") == "Built EDUCATION PhD, Big School"


# -- the final readers -------------------------------------------------------------------------------
def test_final_readers_never_see_the_rewriters_reasons_or_the_plan(jd_text, resume_text):
    llm = Client(
        rewrite=[{"changes": [change(B2, "Supported code reviews for the team")]}],
        hr=[audit("advance")],
        hm=[audit("advance")],
    )
    run(jd_text, resume_text, llm)
    seen = [system + text for role, system, text in llm.calls if role in ("hr", "hm")]
    assert len(seen) == 2
    for text in seen:
        assert "Supported code reviews for the team" in text
        assert "Helped with code reviews" not in text  # not the original line either
        for hidden in ("WHY-MARKER", "<plan>", "<feedback>", "<panel>"):
            assert hidden not in text


# -- the loop ------------------------------------------------------------------------------------------
NOTE = [(B2, "Says little about your part")]


def rounds_of(ctx):
    return [r.number for r in tailored(ctx).rounds]


def test_the_loop_stops_when_both_readers_would_advance_it(jd_text, resume_text):
    llm = Client(rewrite=[{"changes": []}], hr=[audit("advance")], hm=[audit("advance")])
    ctx, _ = run(jd_text, resume_text, llm)
    assert (rounds_of(ctx), tailored(ctx).stop) == ([1], "passed")


def test_the_loop_stops_at_its_limit(jd_text, resume_text):
    # A little better every round, never good enough
    texts = ["Supported code reviews for the team", "Deployed services to AWS with Docker", "Wrote SQL for finance"]
    llm = Client(
        rewrite=[{"changes": [change(B2, texts[0])]}, {"changes": [change(B1, texts[1])]}, {"changes": []}],
        hr=[audit("reject", [(B1, "vague")]), audit("maybe", NOTE), audit("advance", NOTE)],
        hm=[audit("reject", NOTE), audit("maybe", NOTE), audit("maybe", NOTE)],
    )
    ctx, _ = run(jd_text, resume_text, llm)
    assert (rounds_of(ctx), tailored(ctx).stop) == ([1, 2, 3], "max_rounds")
    assert {c.path for c in tailored(ctx).changes} == {B1, B2}  # later rounds build on earlier ones


def test_the_loop_stops_without_gain_and_keeps_the_best_round(jd_text, resume_text):
    llm = Client(
        rewrite=[{"changes": [change(B2, "Supported code reviews for the team")]}, {"changes": []}],
        hr=[audit("maybe", NOTE), audit("reject", NOTE)],
        hm=[audit("maybe", NOTE), audit("reject", NOTE)],
    )
    ctx, _ = run(jd_text, resume_text, llm)
    assert (rounds_of(ctx), tailored(ctx).stop) == ([1, 2], "no_gain")
    assert {a.verdict for a in tailored(ctx).audits} == {"maybe"}


def test_feedback_reaches_the_next_round(jd_text, resume_text):
    llm = Client(
        rewrite=[{"changes": [change(B2, "Supported 9 code reviews")]}, {"changes": []}],
        hr=[audit("maybe", [(B4, "buried at the bottom")])],
        hm=[audit("advance")],
    )
    run(jd_text, resume_text, llm)
    second = [text for role, _, text in llm.calls if role == "rewrite"][1]
    assert "buried at the bottom" in second and "new_number: 9" in second
    assert f'"id": "{B0}"' not in second  # only the lines somebody commented on


def test_an_interrupted_run_continues_with_the_next_round(jd_text, resume_text):
    store = MemoryStore()
    script = dict(
        rewrite=[{"changes": [change(B2, "Supported code reviews for the team")]}, {"changes": []}],
        hr=[audit("maybe", NOTE), audit("advance")],
        hm=[audit("maybe", NOTE), audit("advance")],
    )
    run(jd_text, resume_text, Client(**script), store=store)
    assert {"round_1", "round_2"} <= set(store.artifacts)
    del store.artifacts["round_2"], store.artifacts["rewrite"]  # the worker died in round 2
    resumed = Client(rewrite=[{"changes": []}], hr=[audit("advance")], hm=[audit("advance")])
    ctx, outcome = run(jd_text, resume_text, resumed, store=store)
    assert outcome.reason == "changes" and rounds_of(ctx) == [1, 2]
    assert [role for role, *_ in resumed.calls] == ["rewrite", "hr", "hm"]  # round 1 was not paid for again


# -- which lines stay --------------------------------------------------------------------------------------
def long_resume(jobs=9, lines=7):
    out = ["Alex Sample", "alex@example.com", "EXPERIENCE"]
    for j in range(jobs):
        out.append(f"Developer {j}, Example Corp {j}  20{10 + j} - 20{11 + j}")
        out += [
            f"- Project {j}.{n}: maintained an internal reporting tool for the finance and operations teams, "
            "answered questions and wrote notes for the people who took it over"
            for n in range(lines)
        ]
    return "\n".join([*out, "EDUCATION", "BSc, Sample University  2006 - 2010", "SKILLS", "Python"])


def test_nothing_is_hidden_while_the_resume_fits(jd_text, resume_text):
    ctx, _ = run(jd_text, resume_text, OfflineLLM())
    selection = ctx.artifacts["select"]
    assert selection.pages_before == selection.pages_after == 1
    assert {b.decision for b in selection.bullets} == {"keep"}


def test_a_long_resume_is_cut_to_two_pages_and_every_job_keeps_a_line():
    from agent_runtime.career.parse import parse
    from agent_runtime.career.redact import redact

    ir = parse(redact(long_resume()))
    lines = [p for p, _ in shortlist.candidates(ir)]
    scores = {p: (i % 7) / 10 for i, p in enumerate(lines)}
    result = shortlist.decide(ir, scores, dict.fromkeys(lines, "llm"))
    assert result.pages_before > 2 and result.pages_after == 2
    hidden = set(result.with_decision("hide"))
    kept = {p.rsplit(".bullets", 1)[0] for p in lines if p not in hidden}
    assert len(kept) == 9
    lowest_kept = min(scores[p] for p in lines if p not in hidden and p.endswith(tuple(f"[{n}]" for n in range(1, 7))))
    assert lowest_kept >= max(scores[p] for p in hidden) - 0.1


def test_relevance_falls_back_to_keywords(jd_text, resume_text):
    ctx, _ = run(jd_text, resume_text, Client(select=["not json"]))
    bullets = {b.path: b for b in ctx.artifacts["select"].bullets}
    assert {b.source for b in bullets.values()} == {"keyword_fallback"}
    assert bullets[B0].relevance > bullets[B2].relevance


# -- the member's decisions --------------------------------------------------------------------------------
@pytest.fixture
def offered(jd_text, resume_text):
    llm = Client(
        rewrite=[
            {
                "changes": [
                    change(B0, "Developed REST APIs in Python and Django serving 2 million requests per day"),
                    change(B2, "Supported code reviews for the team"),
                    change(
                        B3,
                        "Backend developer work: SQL reports in PostgreSQL the finance team used for month-end close",
                    ),
                ]
            }
        ],
        hr=[audit("advance")],
        hm=[audit("maybe")],
    )
    ctx, _ = run(jd_text, resume_text, llm)
    a = ctx.artifacts

    def decide(**kw):
        sources = sources_from(a, [])
        return fin.finalize(a["intake"].ir, a["analyze_jd"], a["select"], a["rewrite"], sources, Decisions(**kw))

    ids = {c.path: c.id for c in tailored(ctx).changes}
    return ctx, ids, decide


def test_only_accepted_changes_reach_the_final_version(offered):
    _, ids, decide = offered
    final = decide(
        changes=[ChangeDecision(change_id=ids[B0], action="accept"), ChangeDecision(change_id=ids[B2], action="reject")]
    )
    assert set(final.texts) == {B0}
    assert (final.accepted, final.edited, final.rejected) == (1, 0, 2)


def test_an_edit_is_kept_and_what_it_adds_becomes_a_fact(offered):
    _, ids, decide = offered
    text = "Reviewed 40 pull requests a month with GitLab"
    final = decide(changes=[ChangeDecision(change_id=ids[B2], action="edit", text=f"  {text}\n")])
    assert final.texts == {B2: text} and final.edited == 1
    assert {w.kind for w in final.warnings} >= {"new_number", "new_skill"}
    # Named the way the member wrote it, not the way the word list has it
    assert [(f.kind, f.keyword) for f in final.new_facts] == [("skill", "GitLab"), ("metric", "")]
    assert "GitLab" in {w.detail for w in final.warnings}


def test_a_title_change_can_be_turned_back(offered):
    ctx, ids, decide = offered
    assert [t.revised for t in tailored(ctx).gates.title_changes] == ["Backend Developer"]
    accept = [ChangeDecision(change_id=ids[B3], action="accept")]
    assert B3 in decide(changes=accept).texts
    assert B3 not in decide(changes=accept, title_changes=[TitleDecision(path=B3, keep=False)]).texts


def test_reward_follows_the_formula(offered):
    ctx, ids, decide = offered
    rounds = [Round.model_validate(ctx.store.artifacts["round_1"])]
    accept_all = decide(changes=[ChangeDecision(change_id=i, action="accept") for i in ids.values()])
    none = decide()
    high = reward(tailored(ctx), accept_all, rounds, cost=0.02)
    low = reward(tailored(ctx), none, rounds, cost=0.02)
    assert high.accepted == 1.0 and low.accepted == 0.0 and high.truth == low.truth == 1.0
    assert high.value > low.value and 0 <= low.value <= high.value <= 1
    expected = (0.5 * 1 + 0.2 * 1 + 0.2 * high.outcome) / 0.9 - 0.02
    assert high.value == pytest.approx(expected, abs=1e-4)


def test_confirmed_facts_count_in_the_next_review(jd_text, resume_text):
    ctx, _ = run(jd_text, resume_text, OfflineLLM(), facts=[K8S])
    item = next(i for i in ctx.artifacts["gap"].items if "fact:1" in i.support)
    assert (item.bucket, item.matched_by) == ("has", "attested")


def test_turned_down_lines_become_questions(jd_text, resume_text):
    llm = Client(
        rewrite=[
            {"changes": [change(B0, "Built 12 REST APIs in Python and Django serving 2 million requests per day")]}
        ],
        hr=[audit("advance")],
        hm=[audit("advance")],
    )
    ctx, _ = run(jd_text, resume_text, llm)
    questions = tailored(ctx).questions
    assert [q.target for q in questions] == [B0] and "“12”" in questions[0].question


def test_feedback_leaves_out_protected_and_hidden_lines(offered):
    ctx, _, _ = offered
    last = Round.model_validate(ctx.store.artifacts["round_1"])
    last.audits[1].notes = [AuditNote(target=B1, issue="vague")]
    assert [f["target"] for f in feedback_of(last, set())] == [B1]
    assert feedback_of(last, {B1}) == []


def test_facts_must_name_their_kind():
    with pytest.raises(ValueError):
        Fact(id="fact:1", kind="wish")  # type: ignore[arg-type]


def test_an_answer_is_checked_together_with_its_question(jd_text, resume_text):
    """ "About 40" alone supports nothing: the check needs to know what was counted."""
    asked = "How many reports a month did you write?"
    fact = {"id": "fact:2", "kind": "metric", "question": asked, "text": "About 40", "target": B3}
    line = "Wrote about 40 SQL reports a month in PostgreSQL that the finance team used for month-end close"
    llm = Client(rewrite=[{"changes": [change(B3, line)]}], hr=[audit("advance")], hm=[audit("advance")])
    ctx, _ = run(jd_text, resume_text, llm, facts=[fact])
    assert [c.revised for c in tailored(ctx).changes] == [line]
    judged = next(text for role, _, text in llm.calls if role == "judge")
    assert f"asked “{asked}”, they answered “About 40”" in judged
    assert asked in next(text for role, _, text in llm.calls if role == "rewrite")


def test_duplicate_fact_verdicts_are_not_an_approval(jd_text, resume_text):
    replies = [{"change_id": "c1.1", "supported": ok, "unsupported": ""} for ok in (False, True)]
    llm = Client(
        rewrite=[{"changes": [change(B2, "Supported code reviews for the team")]}],
        judge=[{"items": replies}],
        hr=[audit("advance")],
        hm=[audit("advance")],
    )
    ctx, _ = run(jd_text, resume_text, llm)
    assert [(d.kind, d.detail) for d in tailored(ctx).dropped] == [("unsupported_claim", "not_checked")]


def test_unrelated_tasks_cannot_be_cited_as_evidence(jd_text, resume_text):
    draft = change(B2, "Supported code reviews for the team")
    draft["support"] = [B3]
    llm = Client(rewrite=[{"changes": [draft]}], hr=[audit("advance")], hm=[audit("advance")])
    run(jd_text, resume_text, llm)
    judged = next(text for role, _, text in llm.calls if role == "judge")
    assert "other_lines" not in judged and '"cited"' not in judged
