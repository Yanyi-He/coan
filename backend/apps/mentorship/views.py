from __future__ import annotations

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.i18n import get_request_lang

from . import selectors, services
from . import serializers as s
from .models import MentorshipProfile


class ProfileView(APIView):
    """GET/PUT /mentorship/profile/<mentor|mentee> for the signed-in member."""

    permission_classes = [permissions.IsAuthenticated]

    def _check_role(self, role: str) -> None:
        if role not in MentorshipProfile.Role.values:
            from rest_framework.exceptions import NotFound

            raise NotFound()

    def get(self, request: Request, role: str) -> Response:
        self._check_role(role)
        profile = get_object_or_404(MentorshipProfile, user=request.user, role=role)
        return Response(s.OwnProfileSerializer(profile).data)

    @extend_schema(request=s.ProfileWriteSerializer, responses=s.OwnProfileSerializer)
    def put(self, request: Request, role: str) -> Response:
        self._check_role(role)
        ser = s.ProfileWriteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        profile, created = services.upsert_profile(request.user, role, ser.validated_data)
        return Response(
            s.OwnProfileSerializer(profile).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class MentorDirectoryView(ListAPIView):
    serializer_class = s.MentorCardSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):  # type: ignore[override]
        p = self.request.GET
        return selectors.mentor_directory(
            industry=p.get("industry"),
            city=p.get("city"),
            topic=p.get("topic"),
            language=p.get("language"),
            q=p.get("q"),
            ui_lang=get_request_lang(self.request),
        )


class PublicDirectoryView(ListAPIView):
    """GET /mentorship/people?role=mentor|mentee: public cards of everyone who agreed to be listed."""

    serializer_class = s.PublicProfileSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):  # type: ignore[override]
        p = self.request.GET
        role = p.get("role") if p.get("role") in MentorshipProfile.Role.values else MentorshipProfile.Role.MENTOR
        return selectors.public_directory(
            role=role,
            topic=p.get("topic"),
            language=p.get("language"),
            city=p.get("city"),
            q=p.get("q"),
            ui_lang=get_request_lang(self.request),
        )


class RecommendedMentorsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        ranked = selectors.recommended_mentors(request.user)
        ser = s.RecommendedMentorSerializer(ranked, many=True, context={"request": request})
        return Response({"results": ser.data})


class RequestListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        groups = selectors.requests_for_user(request.user)
        return Response({k: s.MatchRequestSerializer(v, many=True).data for k, v in groups.items()})

    def post(self, request: Request) -> Response:
        mentor = get_object_or_404(MentorshipProfile, pk=request.data.get("mentor_id"), role="mentor")
        req = services.request_mentor(request.user, mentor, str(request.data.get("message", ""))[:1000])
        return Response(s.MatchRequestSerializer(req).data, status=status.HTTP_201_CREATED)


class RequestActionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request, pk: int, op: str) -> Response:
        if op in {"accept", "decline"}:
            req = services.respond(request.user, pk, accept=op == "accept")
            return Response(s.MatchRequestSerializer(req).data)
        if op == "withdraw":
            services.withdraw_request(request.user, pk)
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(status=status.HTTP_404_NOT_FOUND)


class MatchListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        matches = selectors.matches_for_user(request.user)
        return Response({"results": s.MatchSerializer(matches, many=True, context={"request": request}).data})


class MatchActionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request, pk: int, op: str) -> Response:
        if op == "end":
            match = services.end_match(request.user, pk, str(request.data.get("reason", "")))
        elif op == "complete":
            match = services.confirm_completion(request.user, pk)
        else:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(s.MatchSerializer(match, context={"request": request}).data)


class StatsView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        return Response(selectors.public_stats())
