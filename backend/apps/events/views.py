from __future__ import annotations

import io

import segno
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.fields import require_text_in
from apps.core.i18n import get_request_lang
from apps.core.permissions import IsStaff, is_moderator

from . import selectors, services
from . import serializers as s
from .models import Event, Registration


class EventViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Official and community events.

    Filters: origin=official|community, when=upcoming|past|all, category, city, online=1|0, q, mine=1.
    """

    lookup_field = "slug"
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    http_method_names = ["get", "post", "patch", "delete"]

    def retrieve(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        event = self.get_object()
        if event.organizer_id != getattr(request.user, "pk", None) and not is_moderator(request.user):
            require_text_in(event.title, get_request_lang(request))
        return Response(self.get_serializer(event).data)

    def get_queryset(self):  # type: ignore[override]
        p = self.request.GET
        if self.action in {"list"}:
            return selectors.event_list(
                user=self.request.user,
                origin=p.get("origin"),
                when=p.get("when", "upcoming"),
                category=p.get("category"),
                city=p.get("city"),
                online=p.get("online"),
                q=p.get("q"),
                mine=p.get("mine") == "1",
                lang=get_request_lang(self.request),
            )
        qs = Event.objects.select_related("organizer").exclude(status=Event.Status.REMOVED)
        return selectors.with_my_registration(qs, self.request.user)

    def get_serializer_class(self):  # type: ignore[no-untyped-def]
        return s.EventDetailSerializer if self.action == "retrieve" else s.EventListSerializer

    @extend_schema(request=s.EventWriteSerializer, responses={201: s.EventDetailSerializer})
    def create(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        ser = s.EventWriteSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        event = services.create_event(request.user, ser.validated_data)
        return Response(
            s.EventDetailSerializer(event, context={"request": request}).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=s.EventWriteSerializer, responses=s.EventDetailSerializer)
    def partial_update(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        event = self.get_object()
        ser = s.EventWriteSerializer(data=request.data, partial=True, context={"request": request})
        ser.is_valid(raise_exception=True)
        event = services.update_event(event, request.user, ser.validated_data)
        return Response(s.EventDetailSerializer(event, context={"request": request}).data)

    def destroy(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        """Moderators remove any event (e.g. spam community events)."""
        services.remove_event(request.user, self.get_object(), reason=request.data.get("reason", ""))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post", "delete"], permission_classes=[permissions.IsAuthenticated])
    def register(self, request: Request, slug: str) -> Response:
        event = get_object_or_404(Event, slug=slug)
        if request.method == "DELETE":
            reg = services.cancel_registration(request.user, event)
            return Response(s.RegistrationSerializer(reg, context={"request": request}).data)
        reg = services.register(request.user, event, note=str(request.data.get("note", ""))[:300])
        return Response(
            s.RegistrationSerializer(reg, context={"request": request}).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"], permission_classes=[IsStaff])
    def approve(self, request: Request, slug: str) -> Response:
        event = services.approve_event(request.user, get_object_or_404(Event, slug=slug))
        return Response(s.EventDetailSerializer(event, context={"request": request}).data)

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def cancel(self, request: Request, slug: str) -> Response:
        services.cancel_event(
            request.user, get_object_or_404(Event, slug=slug), reason=str(request.data.get("reason", ""))[:300]
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def attendees(self, request: Request, slug: str) -> Response:
        event = get_object_or_404(Event, slug=slug)
        if event.organizer_id != request.user.pk and not request.user.is_staff:
            return Response(status=status.HTTP_403_FORBIDDEN)
        data = s.AttendeeSerializer(selectors.attendees(event), many=True).data
        return Response({"results": data})


class CheckInView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request) -> Response:
        reg = services.check_in(request.user, str(request.data.get("token", "")))
        return Response(s.AttendeeSerializer(reg).data)


class MyRegistrationsView(ListAPIView):
    serializer_class = s.RegistrationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):  # type: ignore[override]
        return selectors.registrations_for_user(
            self.request.user, upcoming_only=self.request.GET.get("upcoming") == "1"
        )


class RegistrationQRView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request, pk: int) -> HttpResponse:
        reg = get_object_or_404(Registration, pk=pk, user=request.user, status=Registration.Status.CONFIRMED)
        buf = io.BytesIO()
        segno.make(reg.checkin_token, error="m").save(buf, kind="svg", scale=6, border=2, dark="#0C2533")
        return HttpResponse(buf.getvalue(), content_type="image/svg+xml")
