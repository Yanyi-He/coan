from __future__ import annotations

from django.core.cache import cache
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, permissions
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.i18n import get_request_lang
from apps.core.pagination import StandardPagination

from . import selectors
from .serializers import JobCardSerializer, JobDetailSerializer, JobSummarySerializer
from .services import summary_cache_key

SUMMARY_TTL = 60 * 30

FILTERS = [
    OpenApiParameter("category", str, enum=["it", "engineering", "business", "admin", "other"]),
    OpenApiParameter("q", str, description="Searches titles and employers"),
    OpenApiParameter("country", str, enum=["CA", "US", "ALL"], description="Default CA; ALL includes the US."),
    OpenApiParameter("province", str, description="Two-letter province or state code"),
    OpenApiParameter("city", str),
    OpenApiParameter("remote", str, enum=["onsite", "hybrid", "remote", "unknown"]),
    OpenApiParameter("posted_within", int, description="Days, 1–90"),
]


class JobListView(generics.ListAPIView):
    """Public list of active job postings, pinned first, newest first."""

    permission_classes = [permissions.AllowAny]
    serializer_class = JobCardSerializer
    pagination_class = StandardPagination

    @extend_schema(parameters=FILTERS)
    def get(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        return super().get(request, *args, **kwargs)

    def get_queryset(self):  # type: ignore[no-untyped-def]
        return selectors.search(self.request.query_params, get_request_lang(self.request))


class JobSummaryView(APIView):
    """Counts per category and the newest six in each, for the employment page."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(responses=JobSummarySerializer)
    def get(self, request: Request) -> Response:
        # Serialised data is cached; every crawl that changes postings clears it
        lang = get_request_lang(request)
        data = cache.get(summary_cache_key(lang))
        if data is None:
            data = JobSummarySerializer(selectors.summary(lang), context={"request": request}).data
            cache.set(summary_cache_key(lang), data, SUMMARY_TTL)
        return Response(data)


class JobDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = JobDetailSerializer

    def get_queryset(self):  # type: ignore[no-untyped-def]
        return selectors.visible()
