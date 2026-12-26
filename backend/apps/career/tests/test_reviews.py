from __future__ import annotations

from datetime import timedelta
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from agent_runtime.tests.career.conftest import JD, make_pdf
from apps.career import services
from apps.career.models import ResumeReview
from apps.career.store import DjangoRunStore, LeaseLost

URL = "/api/v1/career/reviews"

LINES = [
    "Alex Sample",
    "alex.sample@example.com | (416) 555-0100",
    "EXPERIENCE",
    "Software Developer, Example Corp    Jan 2023 - Present",
    "- Built REST APIs in Python and Django serving 2 million requests per day",
    "- Deployed services to AWS with Docker and cut release time by half",
    "- Wrote SQL reports in PostgreSQL for the finance team every month",
    "EDUCATION",
    "BSc Computer Science, Sample University    2016 - 2020",
    "SKILLS",
    "Python, Django, SQL, Docker, AWS, Git",
]


def pdf_upload(lines=LINES) -> SimpleUploadedFile:
    runs = [(line, 11, "0 g", 740 - i * 18) for i, line in enumerate(lines)]
    return SimpleUploadedFile("Alex Sample CV.pdf", make_pdf(runs), content_type="application/pdf")


@pytest.fixture(autouse=True)
def private_media(tmp_path, settings):
    settings.PRIVATE_MEDIA_ROOT = tmp_path


@pytest.fixture
def member(make_user):
    return make_user(email_verified_at=timezone.now())


def client_for(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user)
    return c


def start(client, **extra):
    data = {
        "resume": pdf_upload(),
        "jd_text": JD + "\n" + "We value clear communication. " * 6,
        "consent": "true",
        **extra,
    }
    return client.post(URL, data, format="multipart", HTTP_ACCEPT_LANGUAGE="en")


@pytest.mark.django_db(transaction=True)
def test_a_review_runs_end_to_end_offline(member):
    c = client_for(member)
    res = start(c)
    assert res.status_code == 201, res.content
    review = ResumeReview.objects.get(pk=res.data["id"])
    assert review.status == ResumeReview.Status.SUCCEEDED
    assert review.is_sample is True
    assert not review.resume_file  # the upload is deleted once parsed

    detail = c.get(f"{URL}/{review.pk}").data
    assert detail["fit"] in {"fit", "stretch"}
    assert all(s["done"] for s in detail["stages"])
    result = detail["result"]
    assert {r["role"] for r in result["panel"]["reviews"]} == {"hr", "hm", "coach", "peer"}
    assert result["plan"]["summary"].startswith("Sample")
    assert "usage" not in detail  # model names and token counts stay on the server
    text = str(result)
    assert "Alex Sample" not in text and "alex.sample@example.com" not in text
    assert sorted(detail["progress"]["reviewers_done"]) == ["coach", "hm", "hr", "peer"]

    listed = c.get(URL).data["results"]
    assert [r["id"] for r in listed] == [str(review.pk)]


@pytest.mark.django_db
def test_login_consent_and_verified_email_are_required(make_user):
    assert APIClient().post(URL, {}, format="multipart").status_code in (401, 403)
    unverified = client_for(make_user(email_verified_at=None))
    assert start(unverified).data["error"]["code"] == "email_unverified"
    verified = client_for(make_user(email_verified_at=timezone.now()))
    with mock.patch("apps.career.services._enqueue"):
        res = start(verified, consent="false")
    assert res.status_code == 400


@pytest.mark.django_db
def test_upload_is_checked_by_content(member):
    fake = SimpleUploadedFile("cv.pdf", b"not a pdf at all", content_type="application/pdf")
    res = client_for(member).post(URL, {"resume": fake, "jd_text": JD * 3, "consent": "true"}, format="multipart")
    assert res.status_code == 400
    assert ResumeReview.objects.count() == 0


@pytest.mark.django_db
def test_short_job_description_is_rejected(member):
    with mock.patch("apps.career.services._enqueue"):
        res = start(client_for(member), jd_text="Python developer")
    assert res.status_code == 400


@pytest.mark.django_db
def test_one_active_review_and_a_daily_quota(member):
    c = client_for(member)
    with mock.patch("apps.career.services._enqueue"):
        assert start(c).status_code == 201
        res = start(c)
        assert res.status_code == 409 and res.data["error"]["code"] == "review_in_progress"
        ResumeReview.objects.update(status=ResumeReview.Status.SUCCEEDED)
        with override_settings(CAREER_REVIEWS={**services.cfg(), "PER_DAY": 1}):
            res = start(c)
    assert res.status_code == 429 and res.data["error"]["code"] == "quota_exceeded"


@pytest.mark.django_db
def test_site_cap_and_kill_switch(member, make_user):
    with mock.patch("apps.career.services._enqueue"):
        with override_settings(CAREER_REVIEWS={**services.cfg(), "ENABLED": False}):
            assert start(client_for(member)).status_code == 503
        with override_settings(CAREER_REVIEWS={**services.cfg(), "SITE_PER_DAY": 1}):
            assert start(client_for(member)).status_code == 201
            other = make_user(email_verified_at=timezone.now())
            res = start(client_for(other))
    assert res.status_code == 503 and res.data["error"]["code"] == "reviews_paused"


@pytest.mark.django_db(transaction=True)
def test_far_fit_waits_then_continues(member):
    jd = (
        "Welder\nRequirements\n- Red Seal welder certification with AutoCAD\n- SolidWorks modelling for fixtures\n- Salesforce administration\n"
        + "Shifts rotate weekly. " * 12
    )
    c = client_for(member)
    res = start(c, jd_text=jd)
    review = ResumeReview.objects.get(pk=res.data["id"])
    assert review.status == ResumeReview.Status.AWAITING_USER
    assert review.awaiting["reason"] == "far_fit"
    assert c.get(f"{URL}/{review.pk}").data["fit"] == "far"
    res = c.post(f"{URL}/{review.pk}/continue")
    assert res.status_code == 202
    review.refresh_from_db()
    assert review.status == ResumeReview.Status.SUCCEEDED
    assert c.post(f"{URL}/{review.pk}/continue").status_code == 409


@pytest.mark.django_db(transaction=True)
def test_members_only_see_and_delete_their_own(member, make_user):
    res = start(client_for(member))
    other = client_for(make_user(email_verified_at=timezone.now()))
    assert other.get(f"{URL}/{res.data['id']}").status_code == 404
    assert other.delete(f"{URL}/{res.data['id']}").status_code == 404
    assert client_for(member).delete(f"{URL}/{res.data['id']}").status_code == 204
    assert not ResumeReview.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_unreadable_file_fails_cleanly_and_is_deleted(member):
    tiny = [(line, 11, "0 g", 740 - i * 18) for i, line in enumerate(["Hello"])]
    upload = SimpleUploadedFile("cv.pdf", make_pdf(tiny), content_type="application/pdf")
    res = client_for(member).post(URL, {"resume": upload, "jd_text": JD * 3, "consent": "true"}, format="multipart")
    review = ResumeReview.objects.get(pk=res.data["id"])
    assert review.status == ResumeReview.Status.FAILED and review.error_code == "no_text"
    assert not review.resume_file


@pytest.mark.django_db
def test_purge_removes_expired_reviews(member):
    with mock.patch("apps.career.services._enqueue"):
        start(client_for(member))
    assert services.purge() == {"expired": 0, "outcomes": 0}
    ResumeReview.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert services.purge() == {"expired": 1, "outcomes": 0}
    assert not ResumeReview.objects.exists()


@pytest.mark.django_db
def test_a_run_is_claimed_once(member):
    with mock.patch("apps.career.services._enqueue"):
        start(client_for(member))
    review = ResumeReview.objects.get()
    ResumeReview.objects.update(status=ResumeReview.Status.RUNNING)
    assert services.run_review(str(review.pk)) is None


def silent_run(review, minutes=5, **extra):
    ResumeReview.objects.filter(pk=review.pk).update(
        status=ResumeReview.Status.RUNNING,
        started_at=timezone.now() - timedelta(minutes=minutes + 1),
        heartbeat_at=timezone.now() - timedelta(minutes=minutes),
        **extra,
    )


@pytest.mark.django_db
def test_reconcile_resumes_a_silent_run_once_then_fails_it(member):
    with mock.patch("apps.career.services._enqueue") as enqueue:
        start(client_for(member))
        review = ResumeReview.objects.get()
        silent_run(review, attempt=1, usage={"budget": {"requests": 6, "seconds": 40.0}})
        assert services.reconcile() == {"resumed": 1, "failed": 0, "republished": 0}
        review.refresh_from_db()
        assert review.status == ResumeReview.Status.QUEUED
        assert (review.attempt, review.recoveries) == (2, 1)  # the silent worker is fenced off at once
        enqueue.assert_called_with(review.pk)

        silent_run(review)  # the second worker went silent too
        assert services.reconcile() == {"resumed": 0, "failed": 1, "republished": 0}
    review.refresh_from_db()
    assert review.status == ResumeReview.Status.FAILED and review.error_code == "stalled"
    with pytest.raises(LeaseLost):
        DjangoRunStore(review, attempt=2).save_artifact("intake", {})
    assert not review.resume_file


@pytest.mark.django_db
def test_a_run_without_budget_left_is_not_resumed(member):
    with mock.patch("apps.career.services._enqueue"):
        start(client_for(member))
        review = ResumeReview.objects.get()
        silent_run(review, usage={"budget": {"requests": services.cfg()["MAX_CALLS"]}})
        assert services.reconcile()["failed"] == 1


@pytest.mark.django_db
def test_a_live_run_is_left_alone(member):
    with mock.patch("apps.career.services._enqueue"):
        start(client_for(member))
        review = ResumeReview.objects.get()
        ResumeReview.objects.filter(pk=review.pk).update(
            status=ResumeReview.Status.RUNNING, started_at=timezone.now(), heartbeat_at=timezone.now()
        )
        assert services.reconcile() == {"resumed": 0, "failed": 0, "republished": 0}


@pytest.mark.django_db
def test_reconcile_republishes_a_lost_message_and_gives_up_after_an_hour(member):
    with mock.patch("apps.career.services._enqueue") as enqueue:
        start(client_for(member))
        review = ResumeReview.objects.get()
        enqueue.reset_mock()
        assert services.reconcile()["republished"] == 0  # just queued
        ResumeReview.objects.update(queued_at=timezone.now() - timedelta(minutes=10))
        assert services.reconcile()["republished"] == 1
        enqueue.assert_called_once_with(review.pk)
        ResumeReview.objects.update(queued_at=timezone.now() - timedelta(hours=2))
        assert services.reconcile()["failed"] == 1
    review.refresh_from_db()
    assert review.error_code == "stalled"


@pytest.mark.django_db
def test_a_worker_that_lost_its_lease_cannot_write(member):
    with mock.patch("apps.career.services._enqueue"):
        start(client_for(member))
    review = ResumeReview.objects.get()
    ResumeReview.objects.filter(pk=review.pk).update(attempt=1)
    review.refresh_from_db()
    store = DjangoRunStore(review, attempt=1)
    store.emit("stage.started", {"name": "intake"})
    ResumeReview.objects.filter(pk=review.pk).update(attempt=2)  # the reconciler gave the run away
    with pytest.raises(LeaseLost):
        store.save_artifact("intake", {"bullets": []})
    review.refresh_from_db()
    assert review.artifacts == {} and not review.events.exists()


@pytest.mark.django_db(transaction=True)
def test_a_resumed_run_skips_finished_stages_and_keeps_its_budget(member):
    finished = ResumeReview.objects.get(pk=start(client_for(member)).data["id"])
    assert finished.status == ResumeReview.Status.SUCCEEDED
    # A second run that stopped after "fit", with what it had spent so far.
    done = ["intake", "analyze_jd", "gap", "fit"]
    spent = {"requests": 5, "input_tokens": 9000, "output_tokens": 1500, "cost": 0.004, "seconds": 30.0}
    review = ResumeReview.objects.create(
        user=member,
        lang="en",
        jd_text=finished.jd_text,
        file_ext=".pdf",
        expires_at=finished.expires_at,
        status=ResumeReview.Status.QUEUED,
        artifacts={k: finished.artifacts[k] for k in done},
        usage={"budget": spent},
        attempt=2,
        recoveries=1,
    )
    assert services.run_review(str(review.pk)) == ResumeReview.Status.SUCCEEDED
    review.refresh_from_db()
    started = [e.payload["name"] for e in review.events.filter(type="stage.started").order_by("seq")]
    assert started == ["panel", "chair"]
    assert review.attempt == 3
    budget = review.usage["budget"]
    assert budget["requests"] == 5 and budget["seconds"] >= 30.0  # offline calls are free; spent carries over


@pytest.mark.django_db
def test_the_site_spend_cap_refuses_new_reviews(member, settings):
    settings.AGENT = {**settings.AGENT, "DAILY_SPEND_LIMIT": 0.01}
    res = start(client_for(member))
    assert res.status_code == 503 and res.data["error"]["code"] == "reviews_paused"
    assert not ResumeReview.objects.exists()
