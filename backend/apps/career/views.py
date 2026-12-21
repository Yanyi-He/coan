from __future__ import annotations

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from agent_runtime.career.schemas import Decisions
from apps.core.i18n import get_request_lang

from . import services, tailoring
from .models import AttestedFact, ResumeReview
from .serializers import (
    CreateReviewSerializer,
    DecisionsSerializer,
    FactSerializer,
    FeedbackSerializer,
    ReviewDetailSerializer,
    ReviewListSerializer,
    TailorSerializer,
)

LIST_LIMIT = 20


class ReviewListCreateView(APIView):
    """GET the member's reviews; POST a résumé (multipart) and a job to start one."""

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser]
    throttle_scope = "career"

    def get_throttles(self):
        # Only starting a review counts against the "career" scope; reading the list (every visit to
        # the page) must not use up the hourly allowance for new reviews.
        throttles = super().get_throttles()
        if self.request.method == "POST":
            return throttles
        return [t for t in throttles if not isinstance(t, ScopedRateThrottle)]

    def get(self, request: Request) -> Response:
        rows = ResumeReview.objects.filter(user=request.user)[:LIST_LIMIT]
        return Response({"results": ReviewListSerializer(rows, many=True).data})

    def post(self, request: Request) -> Response:
        ser = CreateReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        review = services.create_review(
            user=request.user, upload=d["resume"], jd_text=d["jd_text"], job=d["job"], lang=get_request_lang(request)
        )
        review.refresh_from_db()
        return Response(ReviewDetailSerializer(review).data, status=status.HTTP_201_CREATED)


class ReviewDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        review = get_object_or_404(ResumeReview, pk=pk, user=request.user)
        return Response(ReviewDetailSerializer(review).data)

    def delete(self, request: Request, pk: str) -> Response:
        services.delete_review(get_object_or_404(ResumeReview, pk=pk, user=request.user))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReviewContinueView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        review = services.continue_review(get_object_or_404(ResumeReview, pk=pk, user=request.user))
        return Response(ReviewDetailSerializer(review).data, status=status.HTTP_202_ACCEPTED)


class _ReviewAction(APIView):
    """One member's review; anyone else gets a 404."""

    permission_classes = [permissions.IsAuthenticated]

    def review(self, request: Request, pk: str) -> ResumeReview:
        return get_object_or_404(ResumeReview, pk=pk, user=request.user)


class ReviewTailorView(_ReviewAction):
    """Answer the chair's questions and start the tailored version."""

    throttle_scope = "career_tailor"

    def post(self, request: Request, pk: str) -> Response:
        ser = TailorSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        review = tailoring.start(self.review(request, pk), **ser.validated_data)
        review.refresh_from_db()
        return Response(ReviewDetailSerializer(review).data, status=status.HTTP_202_ACCEPTED)


class ReviewDecisionsView(_ReviewAction):
    throttle_scope = "career_export"

    def post(self, request: Request, pk: str) -> Response:
        ser = DecisionsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        header = data.pop("header", None)
        review = tailoring.decide(self.review(request, pk), Decisions.model_validate(data), header)
        return Response(ReviewDetailSerializer(review).data)


class ReviewExportView(_ReviewAction):
    """The finished résumé as PDF or Word, or the review itself as a PDF. Made on request, never stored."""

    throttle_scope = "career_export"

    def get(self, request: Request, pk: str, kind: str) -> HttpResponse:
        file = tailoring.export(self.review(request, pk), kind)
        response = HttpResponse(file.data, content_type=file.content_type)
        response["Content-Disposition"] = f'attachment; filename="{file.filename}"'
        response["Cache-Control"] = "private, no-store"
        return response


class ReviewReadbackView(_ReviewAction):
    throttle_scope = "career_export"

    def get(self, request: Request, pk: str) -> Response:
        response = Response(tailoring.read_as_hiring_system(self.review(request, pk)))
        response["Cache-Control"] = "private, no-store"
        return response


class ReviewFeedbackView(_ReviewAction):
    def post(self, request: Request, pk: str) -> Response:
        ser = FeedbackSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        tailoring.rate(self.review(request, pk), **ser.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FactListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response({"results": FactSerializer(AttestedFact.objects.filter(user=request.user), many=True).data})


class FactDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request: Request, pk: int) -> Response:
        get_object_or_404(AttestedFact, pk=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
