from __future__ import annotations

import os
from typing import Any

from django.conf import settings
from rest_framework import serializers

from agent_runtime.career.rules.truth import denies
from apps.jobs.models import JobPosting
from apps.volunteers.resume import _looks_like

from . import learning
from .models import AttestedFact, ResumeReview

JD_MIN, JD_MAX = 200, 12_000
EXTENSIONS = (".pdf", ".docx")


class CreateReviewSerializer(serializers.Serializer):
    resume = serializers.FileField()
    jd_text = serializers.CharField(required=False, allow_blank=True, max_length=JD_MAX, trim_whitespace=True)
    job = serializers.IntegerField(required=False, min_value=1)
    consent = serializers.BooleanField()

    def validate_resume(self, f: Any) -> Any:
        ext = os.path.splitext(os.path.basename(f.name or ""))[1].lower()
        if ext not in EXTENSIONS:
            raise serializers.ValidationError("Upload a PDF or Word (.docx) file.", code="resume_type")
        if f.size > settings.MAX_RESUME_UPLOAD_BYTES:
            raise serializers.ValidationError("The file is too large.", code="resume_size")
        if not _looks_like(ext, f):
            raise serializers.ValidationError("This file doesn't look like a valid résumé.", code="resume_type")
        return f

    def validate_consent(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("Please agree before continuing.", code="consent_required")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        job = None
        if attrs.get("job"):
            job = JobPosting.objects.filter(
                pk=attrs["job"], status=JobPosting.Status.ACTIVE, canonical__isnull=True
            ).first()
            if job is None:
                raise serializers.ValidationError({"job": "This job is no longer listed."}, code="job_missing")
        jd_text = (attrs.get("jd_text") or "").strip()
        if not jd_text and job is not None:
            jd_text = job.description_text.strip()
        if len(jd_text) < JD_MIN:
            raise serializers.ValidationError({"jd_text": "Paste the full job description."}, code="jd_too_short")
        attrs["jd_text"], attrs["job"] = jd_text[:JD_MAX], job
        return attrs


def _fit(review: ResumeReview) -> str | None:
    fit = review.artifacts.get("fit") or review.awaiting.get("fit") or {}
    return fit.get("verdict")


class ReviewListSerializer(serializers.ModelSerializer):
    fit = serializers.SerializerMethodField()

    class Meta:
        model = ResumeReview
        fields = [
            "id", "status", "phase", "job_title", "job", "fit", "is_sample", "error_code",
            "created_at", "expires_at", "lang",
        ]  # fmt: skip

    def get_fit(self, obj: ResumeReview) -> str | None:
        return _fit(obj)


class ReviewDetailSerializer(ReviewListSerializer):
    stages = serializers.SerializerMethodField()
    result = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()
    tailoring = serializers.SerializerMethodField()

    class Meta(ReviewListSerializer.Meta):
        fields = [
            *ReviewListSerializer.Meta.fields,
            "awaiting", "finished_at", "stages", "progress", "result", "tailoring", "rating",
        ]  # fmt: skip

    def get_stages(self, obj: ResumeReview) -> list[dict[str, Any]]:
        from agent_runtime.career.pipeline import STAGE_NAMES

        return [{"name": n, "done": n in obj.artifacts} for n in STAGE_NAMES]

    def get_tailoring(self, obj: ResumeReview) -> dict[str, Any]:
        """Where the second part stands. The header holds the member's own contact details, for the export form."""
        from . import tailoring

        out: dict[str, Any] = {
            "available": tailoring.can_start(obj),
            "can_decide": tailoring.can_decide(obj),
            "ready": "confirm" in obj.artifacts,
            "rounds_done": sum(1 for k in obj.artifacts if k.startswith("round_")),
            "max_rounds": learning.preset_of(obj).loops + 1,
            "selected": "select" in obj.artifacts,
        }
        if out["can_decide"]:
            header = tailoring.vault_of(obj).header
            out["header"] = {"name": header[0] if header else "", "lines": header[1:]}
        return out

    def get_progress(self, obj: ResumeReview) -> dict[str, Any]:
        reviewers = obj.events.filter(type="reviewer.completed").values_list("payload", flat=True)
        guardrails = obj.events.filter(type="guardrail").values_list("payload", flat=True)
        return {
            "reviewers_done": [p.get("role") for p in reviewers],
            "hidden_text": any(p.get("rule") == "hidden_text" for p in guardrails),
        }

    def get_result(self, obj: ResumeReview) -> dict[str, Any]:
        from .services import result_for

        return result_for(obj) if obj.artifacts else {}


# -- the tailored version -----------------------------------------------------------------------------
class AttestationSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=20)
    has = serializers.BooleanField()
    detail = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["has"] and denies(attrs["detail"]):
            raise serializers.ValidationError(
                {"detail": "You chose yes, but your note says no."}, code="answer_conflict"
            )
        return attrs


class MetricAnswerSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=20)
    text = serializers.CharField(max_length=300, allow_blank=True)


class TailorSerializer(serializers.Serializer):
    attestations = AttestationSerializer(many=True, required=False, default=list, max_length=12)
    metrics = MetricAnswerSerializer(many=True, required=False, default=list, max_length=12)
    allow_improvement = serializers.BooleanField(required=False, default=False)


class ChangeDecisionSerializer(serializers.Serializer):
    change_id = serializers.CharField(max_length=20)
    action = serializers.ChoiceField(choices=["accept", "reject", "edit"])
    text = serializers.CharField(max_length=400, allow_blank=True, required=False, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["action"] == "edit" and not attrs["text"].strip():
            raise serializers.ValidationError({"text": "Write the line, or reject the change."}, code="required")
        return attrs


class TitleDecisionSerializer(serializers.Serializer):
    path = serializers.CharField(max_length=80)
    keep = serializers.BooleanField()


class HeaderSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, allow_blank=True)
    lines = serializers.ListField(child=serializers.CharField(max_length=200, allow_blank=True), max_length=6)


class DecisionsSerializer(serializers.Serializer):
    changes = ChangeDecisionSerializer(many=True, max_length=80)
    restored = serializers.ListField(
        child=serializers.CharField(max_length=80), required=False, default=list, max_length=200
    )
    title_changes = TitleDecisionSerializer(many=True, required=False, default=list, max_length=20)
    header = HeaderSerializer(required=False)


class FeedbackSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")


class FactSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttestedFact
        fields = ["id", "kind", "keyword", "question", "about", "text", "source", "updated_at"]
