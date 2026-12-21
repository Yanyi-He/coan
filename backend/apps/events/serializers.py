from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.core.i18n import get_request_lang
from apps.core.places import city_in
from apps.core.serializers import I18nTextField, UserSummarySerializer

from .models import Event, Registration


class EventListSerializer(serializers.ModelSerializer):
    title = I18nTextField()
    summary = I18nTextField()
    cover = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    spots_left = serializers.IntegerField(read_only=True)
    my_status = serializers.CharField(read_only=True, default=None)
    organizer = UserSummarySerializer(read_only=True)

    class Meta:
        model = Event
        fields = [
            "slug",
            "title",
            "summary",
            "cover",
            "category",
            "origin",
            "status",
            "language",
            "starts_at",
            "ends_at",
            "venue_name",
            "city",
            "is_online",
            "capacity",
            "registered_count",
            "spots_left",
            "waitlist_enabled",
            "price_cents",
            "currency",
            "organizer",
            "my_status",
        ]

    def get_cover(self, obj: Event) -> str | None:
        return obj.cover.url if obj.cover else None

    def get_city(self, obj: Event) -> str:
        return city_in(obj.city, get_request_lang(self.context.get("request")))


class EventDetailSerializer(EventListSerializer):
    body = I18nTextField()
    address = serializers.CharField(read_only=True)
    online_url = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()
    machine_translated = serializers.SerializerMethodField()

    class Meta(EventListSerializer.Meta):
        fields = [
            *EventListSerializer.Meta.fields,
            "body",
            "address",
            "online_url",
            "contact",
            "approved_at",
            "can_manage",
            "machine_translated",
        ]

    def get_machine_translated(self, obj: Event) -> bool:
        return obj.machine_translated(get_request_lang(self.context.get("request")))

    def _viewer_is_in(self, obj: Event) -> bool:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated):
            return False
        if obj.organizer_id == user.pk or user.is_staff:
            return True
        return getattr(obj, "my_status", None) == Registration.Status.CONFIRMED

    def get_online_url(self, obj: Event) -> str | None:
        return obj.online_url if obj.is_online and self._viewer_is_in(obj) else None

    def get_contact(self, obj: Event) -> dict[str, str]:
        contact = {"name": obj.contact_name}
        request = self.context.get("request")
        if request and request.user.is_authenticated:  # contact details are for members only
            contact.update(email=obj.contact_email, phone=obj.contact_phone)
        return contact

    def get_can_manage(self, obj: Event) -> bool:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and (obj.organizer_id == user.pk or user.is_staff))


class EventWriteSerializer(serializers.Serializer):
    title = I18nTextField()
    summary = I18nTextField()
    body = I18nTextField(required=False)
    category = serializers.ChoiceField(choices=Event.Category.choices)
    language = serializers.ChoiceField(choices=Event.Language.choices, default=Event.Language.BILINGUAL)
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    venue_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    address = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    is_online = serializers.BooleanField(default=False)
    online_url = serializers.URLField(required=False, allow_blank=True, default="")
    capacity = serializers.IntegerField(min_value=1, max_value=2000)
    waitlist_enabled = serializers.BooleanField(default=True)
    price_cents = serializers.IntegerField(min_value=0, max_value=100_000, default=0)
    contact_name = serializers.CharField(max_length=80)
    contact_email = serializers.EmailField(required=False, allow_blank=True, default="")
    contact_phone = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        has_venue = attrs.get("address") or attrs.get("venue_name")
        if not self.partial and not attrs.get("is_online") and not has_venue:
            raise serializers.ValidationError({"address": "Add a venue or mark the event as online."})
        if not (attrs.get("contact_email") or attrs.get("contact_phone")) and not self.partial:
            raise serializers.ValidationError({"contact_email": "Add an email or phone number for the contact."})
        return attrs


class RegistrationSerializer(serializers.ModelSerializer):
    event = EventListSerializer(read_only=True)
    waitlist_position = serializers.SerializerMethodField()
    checkin_token = serializers.SerializerMethodField()

    class Meta:
        model = Registration
        fields = [
            "id",
            "event",
            "status",
            "payment_status",
            "waitlist_position",
            "checkin_token",
            "checked_in_at",
            "created_at",
        ]

    def get_waitlist_position(self, obj: Registration) -> int | None:
        from .services import waitlist_position

        return waitlist_position(obj)

    def get_checkin_token(self, obj: Registration) -> str | None:
        request = self.context.get("request")
        if request and request.user.pk == obj.user_id and obj.status == Registration.Status.CONFIRMED:
            return obj.checkin_token
        return None


class AttendeeSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Registration
        fields = ["id", "user", "email", "status", "payment_status", "checked_in_at", "note", "created_at"]
