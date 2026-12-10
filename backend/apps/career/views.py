from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.i18n import get_request_lang

from . import services
from .models import ResumeReview
from .serializers import CreateReviewSerializer, ReviewDetailSerializer, ReviewListSerializer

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
