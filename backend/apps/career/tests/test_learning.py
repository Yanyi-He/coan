"""Tailoring presets in the running site: the choice, what is learned from it, and the usage page."""

from __future__ import annotations

import json
from io import StringIO

import numpy as np
import pytest
from django.core.management import CommandError, call_command
from django.test import Client, override_settings
from django.urls import reverse

from agent_runtime.career.presets import FEATURES, PRESETS, SPACE
from apps.agent.models import BanditState
from apps.career import learning, usage
from apps.career.models import ResumeReview, ReviewOutcome

from .test_reviews import member as member
from .test_reviews import private_media as private_media
from .test_tailoring import YES, decide, expire, tailor
from .test_tailoring import reviewed as reviewed

pytestmark = pytest.mark.django_db(transaction=True)


def real(review):
    """Offline runs are samples, and nothing is learned from a sample: make this one count."""
    ResumeReview.objects.filter(pk=review.pk).update(is_sample=False)
    review.refresh_from_db()
    return review


def policy_is(name):
    from django.conf import settings

    return override_settings(CAREER_TAILORING={**settings.CAREER_TAILORING, "POLICY": name})


def statistics():
    row = BanditState.objects.get(policy_name=SPACE.name)
    return learning.policy("uniform", row.state)


# -- choosing -----------------------------------------------------------------------------------------------
def test_a_run_records_its_preset_and_the_probability_it_had(reviewed):
    client, review = reviewed
    tailor(client, review, **YES)
    review.refresh_from_db()
    choice = review.inputs["choice"]
    assert choice["preset"] in PRESETS and choice["propensity"] == 1 / len(PRESETS) and choice["policy"] == "uniform"
    assert len(choice["x"]) == len(FEATURES) and all(0 <= v <= 1 for v in choice["x"])
    rounds = client.get(f"/api/v1/career/reviews/{review.pk}").data["tailoring"]["max_rounds"]
    assert rounds == PRESETS[choice["preset"]].loops + 1
    assert "choice" not in json.dumps(client.get(f"/api/v1/career/reviews/{review.pk}").data)


@pytest.mark.parametrize("name", PRESETS)
def test_a_preset_can_be_pinned_and_reaches_the_run(reviewed, name):
    client, review = reviewed
    with policy_is(name):
        tailor(client, review, **YES)
    review.refresh_from_db()
    assert review.inputs["choice"]["preset"] == name and review.inputs["choice"]["policy"] == "pinned"
    assert "rewrite" in review.artifacts and learning.preset_of(review) == PRESETS[name]
    assert len([k for k in review.artifacts if k.startswith("round_")]) <= PRESETS[name].loops + 1


def test_runs_from_before_presets_count_as_standard(reviewed):
    _, review = reviewed
    assert learning.preset_of(review) == PRESETS["standard"]
    review.inputs = {"choice": {"preset": "since_removed"}}
    assert learning.preset_of(review) == PRESETS["standard"]


# -- learning ------------------------------------------------------------------------------------------------
def test_a_decision_updates_the_statistics_once(reviewed):
    client, review = reviewed
    tailor(client, review, allow_improvement=True, **YES)
    real(review)
    decide(client, review)
    review.refresh_from_db()
    choice, stats = review.inputs["choice"], statistics()
    assert stats.n_updates == 1 and choice["learned"] == review.reward["value"]
    x = np.array(choice["x"])
    assert np.allclose(stats.arms[choice["preset"]].b, x * review.reward["value"])
    assert not learning.learn(str(review.pk)) and statistics().n_updates == 1  # delivered twice: no effect


def test_a_changed_decision_replaces_the_reward(reviewed):
    client, review = reviewed
    tailor(client, review, allow_improvement=True, **YES)
    real(review)
    decide(client, review)
    decide(client, review, "reject")
    review.refresh_from_db()
    choice, stats = review.inputs["choice"], statistics()
    assert stats.n_updates == 1 and choice["learned"] == review.reward["value"]
    assert np.allclose(stats.arms[choice["preset"]].b, np.array(choice["x"]) * review.reward["value"])


def test_nothing_is_learned_without_consent_or_from_a_sample(reviewed):
    client, review = reviewed
    tailor(client, review, allow_improvement=True, **YES)
    decide(client, review)  # a sample: no model was used
    assert not learning.learn(str(review.pk)) and not BanditState.objects.exists()
    real(review)
    ResumeReview.objects.filter(pk=review.pk).update(allow_improvement=False)
    decide(client, review)
    assert not learning.learn(str(review.pk)) and not BanditState.objects.exists()
    assert not list(learning.records())


def test_records_survive_the_review_as_numbers_only(reviewed, member):
    client, review = reviewed
    tailor(client, review, allow_improvement=True, **YES)
    real(review)
    decide(client, review)
    (before,) = learning.records()
    expire(review)
    (after,) = learning.records()
    assert before == after and set(after) == {
        "preset", "propensity", "policy", "version", "x", "reward", "rating", "month",
    }  # fmt: skip
    (step,) = learning.logged_steps()
    assert step.arm == after["preset"] and step.propensity == 0.25


# -- the commands --------------------------------------------------------------------------------------------
def outcomes(n, best="single"):
    rng = np.random.default_rng(3)
    rows = []
    for i in range(n):
        x = [1.0, *(rng.random(SPACE.dim - 1) * 0.5).round(3).tolist()]
        preset = SPACE.arms[i % len(SPACE.arms)]
        choice = {"preset": preset, "propensity": 0.25, "policy": "uniform", "version": 0, "x": x}
        reward = float(np.clip((0.8 if preset == best else 0.4) + rng.normal(0, 0.05), 0, 1))
        rows.append(ReviewOutcome(config={"choice": choice}, reward=reward, month="2026-12-01"))
    ReviewOutcome.objects.bulk_create(rows)


def run(command, **options):
    out = StringIO()
    call_command(command, stdout=out, **options)
    return out.getvalue()


def test_the_report_finds_the_better_preset():
    outcomes(20)
    assert "Only 20" in run("agent_ope_report", kind="resume_panel")
    outcomes(300)
    lines = run("agent_ope_report", kind="resume_panel").splitlines()
    value = {line[:28].strip(): float(line[28:].split()[2]) for line in lines[2:]}
    assert value["always single"] > 0.7 > 0.5 > value["always standard"]
    assert value["linear_ts (greedy)"] > 0.7


def test_pinned_runs_are_no_evidence_about_the_others():
    outcomes(8)
    row = ReviewOutcome.objects.first()
    row.config["choice"]["policy"] = "pinned"
    row.save()
    assert len(learning.logged_steps()) == 7


def test_the_export_has_one_line_per_run_and_no_text():
    outcomes(3)
    lines = [json.loads(line) for line in run("agent_export", kind="resume_panel").splitlines()]
    assert len(lines) == 3 and lines[0]["preset"] == "standard" and lines[0]["propensity"] == 0.25
    with pytest.raises(CommandError):
        run("agent_export", kind="resume_panel", format="dpo")


# -- the usage page ------------------------------------------------------------------------------------------
def test_the_numbers_are_those_in_the_database(reviewed, member):
    client, review = reviewed
    tailor(client, review, **YES)
    real(review)
    decide(client, review)
    review.refresh_from_db()
    ResumeReview.objects.filter(pk=review.pk).update(rating=4, usage={**review.usage, "cost": 0.02})
    copy = ResumeReview.objects.get(pk=review.pk)
    # A second run that failed before the review was done, and a sample that must not count
    for fields in ({"status": "failed", "error_code": "budget_requests"}, {"is_sample": True}):
        ResumeReview.objects.create(
            user=member, jd_text="x", file_ext=".pdf", expires_at=copy.expires_at, **{"is_sample": False, **fields}
        )
    report = usage.report()
    totals, quality = report["totals"], report["quality"]
    assert totals["started"] == 2 and report["samples"] == 1 and report["errors"] == [("budget_requests", 1)]
    assert totals["reviewed"] == 0.5 and totals["tailoring_started"] == totals["tailored"] == totals["decided"] == 1
    assert totals["cost_per_run"] == 0.01 and totals["rating"] == 4
    final = copy.artifacts["confirm"]
    offered = final["accepted"] + final["edited"] + final["rejected"]
    assert offered and quality["accepted"] == round(final["accepted"] / offered, 3)
    rounds = [v["gates"] for k, v in copy.artifacts.items() if k.startswith("round_")]
    assert quality["first_pass"] == round(sum(g["first_pass"] for g in rounds) / sum(g["checked"] for g in rounds), 3)
    assert report["answers"] == {
        "asked": 1, "yes": 1, "no": 0, "skipped": 0, "numbers_asked": 2, "numbers": 1,
    }  # fmt: skip
    (day,) = report["daily"]
    assert (day["started"], day["reviewed"], day["tailored"], day["failed"], day["cost"]) == (2, 1, 1, 1, 0.02)
    assert day["review_rate"] == 0.5 and day["mean_cost"] == 0.01
    assert day["review_seconds"] == totals["review_seconds"] and day["tailoring_seconds"] == totals["tailoring_seconds"]
    (preset,) = report["presets"]
    assert preset["preset"] == copy.inputs["choice"]["preset"] and preset["reward"] == round(copy.reward["value"], 4)


def test_only_staff_with_the_permission_see_the_page(reviewed, member, admin_user):
    client, review = reviewed
    tailor(client, review, **YES)
    ResumeReview.objects.filter(pk=review.pk).update(job_title="A title that stays out")
    real(review)
    decide(client, review)
    url = reverse("admin:career_resumereview_usage")
    browser = Client()
    assert browser.get(url).status_code == 302
    member.is_staff = True
    member.save(update_fields=["is_staff"])
    browser.force_login(member)
    assert browser.get(url).status_code == 403
    browser.force_login(admin_user)
    page = browser.get(url)
    html = page.content.decode()
    assert page.status_code == 200 and "Suggested changes accepted" in html and "100%" in html
    assert member.username not in html.lower() and review.job_title not in html
    assert url.removeprefix("/") in browser.get(reverse("admin:career_resumereview_changelist")).content.decode()


def test_the_page_works_with_nothing_to_show(admin_client):
    html = admin_client.get(reverse("admin:career_resumereview_usage")).content.decode()
    assert "No reviews in this period." in html and "–" in html


def test_exports_reject_invalid_probabilities_and_ignore_extra_fields():
    outcomes(2)
    a, b = ReviewOutcome.objects.order_by("pk")
    a.config["choice"]["propensity"] = 0
    b.config["choice"]["note"] = "private text"
    for row in (a, b):
        row.save(update_fields=["config"])
    (record,) = learning.records()
    assert record["preset"] == "single" and "note" not in record


def test_duplicate_flags_count_affected_lines_only_once():
    gates = {"checked": 1, "first_pass": 0, "flags": [{"kind": "new_number", "path": "p"}] * 2}
    run = ResumeReview(artifacts={"round_1": {"gates": gates}, "rewrite": {"audits": []}})
    assert usage._quality([run], [])["flags"] == [("new_number", 1, 1.0)]
