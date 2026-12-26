"""The tailored version, from the answers to the exported file. The model is the offline one."""

from __future__ import annotations

import json
from datetime import timedelta
from unittest import mock

import pytest
from django.db import connection
from django.test import override_settings
from django.utils import timezone

from agent_runtime.career.extract import extract
from agent_runtime.career.schemas import AttestRequest, MetricRequest, RevisionPlan
from apps.accounts.lifecycle import delete_account, export_account
from apps.career import services, tailoring
from apps.career.models import AttestedFact, ResumeReview, ReviewOutcome

from .test_reviews import LINES, URL, client_for, start
from .test_reviews import member as member
from .test_reviews import private_media as private_media

pytestmark = pytest.mark.django_db(transaction=True)

RESPONSIBLE = [line.replace("- Deployed services", "- Responsible for deploying services") for line in LINES]


@pytest.fixture
def reviewed(member):
    """A finished review whose chair asked about one skill and two numbers on the same line."""
    from .test_reviews import pdf_upload

    client = client_for(member)
    res = start(client, resume=pdf_upload(RESPONSIBLE))
    review = ResumeReview.objects.get(pk=res.data["id"])
    assert review.status == ResumeReview.Status.SUCCEEDED
    plan = RevisionPlan.model_validate(review.artifacts["chair"])
    line = services.artifacts_of(review)["intake"].ir.bullets()[2][0]
    plan.attest_requests = [
        AttestRequest(id="a1", requirement_id="r1", keyword="Kubernetes", question="Have you used Kubernetes?")
    ]
    plan.metric_requests = [
        MetricRequest(id="m1", target=line, question="How many reports a month?"),
        MetricRequest(id="m2", target=line, question="How many people used them?"),
    ]
    review.artifacts["chair"] = plan.model_dump(mode="json")
    review.save(update_fields=["artifacts"])
    return client, review


def tailor(client, review, **data):
    return client.post(f"{URL}/{review.pk}/tailor", data, format="json", HTTP_ACCEPT_LANGUAGE="en")


def decide(client, review, action="accept", **data):
    review.refresh_from_db()
    offered = client.get(f"{URL}/{review.pk}").data["result"]["tailored"]["changes"]
    changes = [{"change_id": c["id"], "action": action} for c in offered]
    return client.post(f"{URL}/{review.pk}/decisions", {"changes": changes, **data}, format="json")


YES = {
    "attestations": [{"id": "a1", "has": True, "detail": "Ran the staging cluster at Example Corp"}],
    "metrics": [{"id": "m1", "text": "About 40"}, {"id": "m2", "text": "12 people"}],
}


# -- start to export ----------------------------------------------------------------------------------
def test_from_answers_to_an_exported_file(reviewed):
    client, review = reviewed
    before = client.get(f"{URL}/{review.pk}").data["tailoring"]
    assert before["available"] and not before["can_decide"]

    res = tailor(client, review, **YES)
    assert res.status_code == 202, res.content
    detail = client.get(f"{URL}/{review.pk}").data
    assert detail["status"] == "awaiting_user" and detail["awaiting"]["reason"] == "changes"
    assert detail["tailoring"]["header"]["name"] == "Alex Sample"
    changes = detail["result"]["tailored"]["changes"]
    assert any("Kubernetes" in c["revised"] and c["path"].startswith("skills") for c in changes)
    assert client.get(f"{URL}/{review.pk}/export/pdf").data["error"]["code"] == "not_ready"

    res = decide(client, review)
    assert res.status_code == 200 and res.data["status"] == "succeeded"
    assert res.data["result"]["final"]["accepted"] == len(changes)
    assert "new_facts" not in res.data["result"]["final"] and "reward" not in res.data

    for kind in ("pdf", "docx"):
        file = client.get(f"{URL}/{review.pk}/export/{kind}")
        assert file.status_code == 200 and file["Cache-Control"] == "private, no-store"
        assert file["Content-Disposition"] == f'attachment; filename="Alex-Sample-Resume.{kind}"'
        text = extract(file.content, f"cv.{kind}").text
        assert "Alex Sample" in text and "alex.sample@example.com" in text and "(416) 555-0100" in text
        assert "Kubernetes" in text and "Responsible for" not in text and "[" not in text
    report = extract(client.get(f"{URL}/{review.pk}/export/report").content, "r.pdf").text
    assert "Changes in the tailored version" in report and "alex.sample@example.com" not in report

    read = client.get(f"{URL}/{review.pk}/readback").data
    assert read["recovered"] == 1.0 and read["in_order"] and "alex.sample@example.com" in read["text"]


def test_decisions_can_be_changed_and_the_header_corrected(reviewed):
    client, review = reviewed
    tailor(client, review)
    assert decide(client, review).data["result"]["final"]["accepted"] > 0
    res = decide(client, review, action="reject", header={"name": "Alex S. Sample", "lines": ["Toronto, ON", ""]})
    assert res.status_code == 200 and res.data["result"]["final"]["accepted"] == 0
    text = extract(client.get(f"{URL}/{review.pk}/export/docx").content, "cv.docx").text
    assert text.startswith("Alex S. Sample\nToronto, ON") and "555-0100" not in text
    assert "Responsible for deploying" in text  # rejected lines keep the original


def test_the_contact_details_are_encrypted_and_reach_no_model_or_event(reviewed):
    client, review = reviewed
    tailor(client, review, **YES)
    review.refresh_from_db()
    assert "alex.sample@example.com" in review.contacts
    with connection.cursor() as cur:
        cur.execute("SELECT contacts FROM career_resumereview WHERE id = %s", [review.pk])
        assert "alex" not in cur.fetchone()[0].lower()
    kept = json.dumps([review.artifacts, review.usage, review.inputs, list(review.events.values("payload"))])
    assert "alex" not in kept.lower() and "555-0100" not in kept


# -- answers and facts ----------------------------------------------------------------------------------
def test_answers_become_facts_that_the_member_can_see_and_delete(reviewed):
    client, review = reviewed
    tailor(client, review, **YES)
    facts = client.get("/api/v1/career/facts").data["results"]
    assert {(f["kind"], f["keyword"], f["text"]) for f in facts} == {
        ("skill", "Kubernetes", "Ran the staging cluster at Example Corp"),
        ("metric", "", "About 40"),
        ("metric", "", "12 people"),  # two questions about one line: both answers stay
    }
    review.refresh_from_db()
    assert {f["target"] for f in review.inputs["facts"] if f["kind"] == "metric"} == {
        services.artifacts_of(review)["intake"].ir.bullets()[2][0]
    }
    pk = facts[0]["id"]
    assert client.delete(f"/api/v1/career/facts/{pk}").status_code == 204
    assert not AttestedFact.objects.filter(pk=pk).exists()


def test_only_yes_answers_to_questions_we_asked_count(reviewed):
    client, review = reviewed
    res = tailor(
        client,
        review,
        attestations=[{"id": "a1", "has": False, "detail": "no"}, {"id": "zz", "has": True, "detail": "Rust"}],
        metrics=[{"id": "m9", "text": "900%"}, {"id": "m1", "text": "  "}],
    )
    assert res.status_code == 202
    assert AttestedFact.objects.count() == 0


def test_a_yes_with_a_note_that_says_no_is_sent_back(reviewed):
    client, review = reviewed
    res = tailor(client, review, attestations=[{"id": "a1", "has": True, "detail": "No, only Docker"}])
    assert res.status_code == 400 and "answer_conflict" in str(res.data)
    review.refresh_from_db()
    assert review.phase == "review" and AttestedFact.objects.count() == 0


def test_contact_details_in_an_answer_do_not_reach_the_model(reviewed):
    client, review = reviewed
    tailor(client, review, attestations=[{"id": "a1", "has": True, "detail": "Ask my boss at boss@example.com"}])
    review.refresh_from_db()
    assert review.inputs["facts"][0]["text"] == "Ask my boss at [email]"


def test_an_edit_adds_a_fact_and_taking_it_back_removes_it(reviewed):
    client, review = reviewed
    tailor(client, review)
    offered = client.get(f"{URL}/{review.pk}").data["result"]["tailored"]["changes"][0]
    edit = {
        "change_id": offered["id"],
        "action": "edit",
        "text": "Deployed 14 services to AWS with Docker and Terraform",
    }
    res = client.post(f"{URL}/{review.pk}/decisions", {"changes": [edit]}, format="json")
    assert {w["kind"] for w in res.data["result"]["final"]["warnings"]} >= {"new_number"}
    assert set(AttestedFact.objects.values_list("source", flat=True)) == {"edit"}
    count = AttestedFact.objects.count()
    client.post(f"{URL}/{review.pk}/decisions", {"changes": [edit]}, format="json")
    assert AttestedFact.objects.count() == count  # deciding twice does not store it twice
    client.post(f"{URL}/{review.pk}/decisions", {"changes": []}, format="json")
    assert AttestedFact.objects.count() == 0


def test_an_edit_never_replaces_an_answer(reviewed):
    client, review = reviewed
    tailor(client, review, **YES)
    change = next(c for c in client.get(f"{URL}/{review.pk}").data["result"]["tailored"]["changes"])
    edit = {"change_id": change["id"], "action": "edit", "text": "Deployed 9 services with Kubernetes"}
    client.post(f"{URL}/{review.pk}/decisions", {"changes": [edit]}, format="json")
    assert AttestedFact.objects.get(kind="skill").text == "Ran the staging cluster at Example Corp"


def test_confirmed_skills_carry_over_to_the_next_review(reviewed):
    client, review = reviewed
    tailor(client, review, **YES)
    decide(client, review)
    with mock.patch("apps.career.services._enqueue"):
        res = start(client)
    following = ResumeReview.objects.get(pk=res.data["id"])
    assert [f["keyword"] for f in following.inputs["facts"]] == ["Kubernetes"]  # numbers belong to one résumé line


# -- who may do what, and when -----------------------------------------------------------------------------
def test_another_member_cannot_reach_any_of_it(reviewed, make_user):
    client, review = reviewed
    tailor(client, review, **YES)
    other = client_for(make_user(email_verified_at=timezone.now()))
    fact = AttestedFact.objects.first()
    base = f"{URL}/{review.pk}"
    calls = [
        other.post(f"{base}/tailor", {}, format="json"),
        other.post(f"{base}/decisions", {"changes": []}, format="json"),
        other.post(f"{base}/feedback", {"rating": 5}, format="json"),
        other.get(f"{base}/export/pdf"),
        other.get(f"{base}/export/report"),
        other.get(f"{base}/readback"),
        other.delete(f"/api/v1/career/facts/{fact.pk}"),
    ]
    assert {r.status_code for r in calls} == {404}
    assert other.get("/api/v1/career/facts").data["results"] == []


def test_tailoring_starts_once_and_only_after_a_finished_review(reviewed):
    client, review = reviewed
    ResumeReview.objects.filter(pk=review.pk).update(status=ResumeReview.Status.AWAITING_USER)
    assert tailor(client, review).status_code == 409
    ResumeReview.objects.filter(pk=review.pk).update(status=ResumeReview.Status.SUCCEEDED)
    assert decide_without_offer(client, review).status_code == 409
    assert tailor(client, review).status_code == 202
    assert tailor(client, review).data["error"]["code"] == "cannot_tailor"


def decide_without_offer(client, review):
    return client.post(f"{URL}/{review.pk}/decisions", {"changes": []}, format="json")


def test_the_site_limit_and_the_kill_switch(reviewed):
    client, review = reviewed
    with override_settings(CAREER_TAILORING={**tailoring.cfg(), "ENABLED": False}):
        assert client.get(f"{URL}/{review.pk}").data["tailoring"]["available"] is False
        assert tailor(client, review).status_code == 503
    with override_settings(CAREER_TAILORING={**tailoring.cfg(), "SITE_PER_DAY": 0}):
        assert tailor(client, review, **YES).status_code == 503
    assert AttestedFact.objects.count() == 0  # nothing is half done
    review.refresh_from_db()
    assert review.phase == "review" and "tailor_tries" not in review.inputs


# -- failure ---------------------------------------------------------------------------------------------------
def test_a_failed_attempt_keeps_the_review_and_can_be_repeated(reviewed):
    from agent_runtime.harness import ModelUnavailable

    client, review = reviewed
    with mock.patch("agent_runtime.career.pipeline.tailor", side_effect=ModelUnavailable("down", attempts=3)):
        tailor(client, review)
    detail = client.get(f"{URL}/{review.pk}").data
    assert detail["status"] == "succeeded" and detail["error_code"] == "model_unavailable"
    assert detail["result"]["plan"] and detail["tailoring"]["available"]
    assert client.get(f"{URL}/{review.pk}/export/report").status_code == 200

    review.refresh_from_db()
    original = review.usage["review_budget"]
    review.usage["budget"]["requests"] = 7
    review.save(update_fields=["usage"])
    assert tailor(client, review).status_code == 202
    review.refresh_from_db()
    assert review.usage["review_budget"] == original
    assert review.usage["budget"]["requests"] == 7
    detail = client.get(f"{URL}/{review.pk}").data
    assert detail["status"] == "awaiting_user" and detail["error_code"] == ""


def test_attempts_are_limited(reviewed):
    client, review = reviewed
    with mock.patch("agent_runtime.career.pipeline.tailor", side_effect=RuntimeError("bug")):
        for _ in range(tailoring.cfg()["MAX_TRIES"]):
            assert tailor(client, review).status_code == 202
    assert tailor(client, review).data["error"]["code"] == "cannot_tailor"


def test_a_silent_worker_leaves_the_review_readable(reviewed):
    client, review = reviewed
    with mock.patch("apps.career.services._enqueue"):
        tailor(client, review)
    long_ago = timezone.now() - timedelta(minutes=10)
    ResumeReview.objects.filter(pk=review.pk).update(
        status=ResumeReview.Status.RUNNING, heartbeat_at=long_ago, started_at=long_ago, recoveries=9
    )
    assert services.reconcile()["failed"] == 1
    review.refresh_from_db()
    assert (review.status, review.error_code) == ("succeeded", "stalled")


def test_the_second_part_has_a_budget_of_its_own(reviewed):
    client, review = reviewed
    review.usage = {"budget": {"requests": 9999, "input_tokens": 0, "output_tokens": 0, "seconds": 1}, "rows": []}
    review.save(update_fields=["usage"])
    tailor(client, review)
    review.refresh_from_db()
    assert review.status == "awaiting_user"
    assert review.usage["review_budget"]["requests"] == 9999 and review.usage["budget"]["requests"] < 40


def test_a_file_that_does_not_read_back_is_not_handed_over(reviewed):
    from agent_runtime.career.render import ExportFailed, Readback

    client, review = reviewed
    tailor(client, review)
    decide(client, review)
    with mock.patch("apps.career.tailoring.export_pdf", side_effect=ExportFailed(Readback(0.4, ["x"], False))):
        res = client.get(f"{URL}/{review.pk}/export/pdf")
    assert res.status_code == 422 and res.data["error"]["code"] == "export_failed"


# -- rating, consent and the end of the retention period --------------------------------------------------------
def test_rating(reviewed):
    client, review = reviewed
    assert client.post(f"{URL}/{review.pk}/feedback", {"rating": 6}, format="json").status_code == 400
    assert client.post(f"{URL}/{review.pk}/feedback", {"rating": 4, "comment": "ok"}, format="json").status_code == 204
    assert client.get(f"{URL}/{review.pk}").data["rating"] == 4


def expire(review, **fields):
    ResumeReview.objects.filter(pk=review.pk).update(
        expires_at=timezone.now() - timedelta(days=1), is_sample=False, **fields
    )
    return services.purge()


def test_nothing_stays_of_an_expired_review_without_consent(reviewed):
    client, review = reviewed
    tailor(client, review, **YES)
    decide(client, review)
    assert expire(review) == {"expired": 1, "outcomes": 0}
    assert not ResumeReview.objects.exists() and not ReviewOutcome.objects.exists()
    assert AttestedFact.objects.count() == 3  # these stay until the member deletes them


def test_with_consent_only_counts_and_scores_stay(reviewed, member):
    client, review = reviewed
    tailor(client, review, allow_improvement=True, **YES)
    decide(client, review)
    client.post(f"{URL}/{review.pk}/feedback", {"rating": 5, "comment": "Alex says thanks"}, format="json")
    assert expire(review) == {"expired": 1, "outcomes": 1}
    outcome = ReviewOutcome.objects.get()
    assert outcome.rating == 5 and 0 <= outcome.reward <= 1 and outcome.month.day == 1
    kept = json.dumps([outcome.features, outcome.config, outcome.results]).lower()
    for text in ("alex", "example corp", "rest apis", "kubernetes", "staging", member.username.lower(), str(review.pk)):
        assert text not in kept


def test_a_review_is_deleted_on_time_even_when_its_record_cannot_be_made(reviewed):
    client, review = reviewed
    tailor(client, review, allow_improvement=True)
    decide(client, review)
    with mock.patch("apps.career.tailoring.record_outcome", side_effect=ValueError("old format")):
        assert expire(review) == {"expired": 1, "outcomes": 0}
    assert not ResumeReview.objects.exists()


def test_account_export_and_deletion_cover_the_new_data(reviewed, member):
    client, review = reviewed
    tailor(client, review, **YES)
    data = export_account(member)
    assert "alex.sample@example.com" in data["resume_reviews"][0]["contacts"]
    assert {f["text"] for f in data["career_facts"]} >= {"About 40"}
    member.set_password("a-long-test-password")
    member.save()
    delete_account(member, password="a-long-test-password")
    assert not ResumeReview.objects.exists() and not AttestedFact.objects.exists()


def test_personal_details_stay_out_of_review_and_both_files(member):
    from .test_reviews import pdf_upload

    client = client_for(member)
    lines = [*RESPONSIBLE[:2], "Age: 34, Married, Toronto, ON", *RESPONSIBLE[2:]]
    review = ResumeReview.objects.get(pk=start(client, resume=pdf_upload(lines)).data["id"])
    base = f"{URL}/{review.pk}"
    assert client.get(base).data["result"]["resume"]["personal"] == ["age", "marital"]
    assert "Married" not in str(review.artifacts) + review.contacts
    assert tailor(client, review).status_code == 202
    decide(client, review)
    for kind in ("pdf", "docx", "report"):
        data = client.get(f"{base}/export/{kind}").content
        text = extract(data, "cv.docx" if kind == "docx" else "cv.pdf").text
        assert "Married" not in text and "Age: 34" not in text
        if kind == "report":
            assert "removed personal details" in text
        else:
            assert "Toronto, ON" in text and "alex.sample@example.com" in text
