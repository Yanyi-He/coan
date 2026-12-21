from __future__ import annotations

from typing import Any

from django.conf import settings
from rest_framework import serializers

from apps.core.i18n import get_request_lang
from apps.core.images import clean_image
from apps.core.serializers import I18nTextField, UserSummarySerializer

from .models import Donation, Product, Redemption


class ProductListSerializer(serializers.ModelSerializer):
    name = I18nTextField()
    cover = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "slug",
            "name",
            "category",
            "fulfillment",
            "points_price",
            "stock",
            "in_stock",
            "badge",
            "cover",
            "redeemed_count",
            "min_level",
        ]

    def get_cover(self, obj: Product) -> str | None:
        return obj.cover.url if obj.cover else None

    def get_in_stock(self, obj: Product) -> bool:
        return obj.stock > 0


class ProductDetailSerializer(ProductListSerializer):
    description = I18nTextField()
    donated_by = UserSummarySerializer(read_only=True)
    machine_translated = serializers.SerializerMethodField()

    class Meta(ProductListSerializer.Meta):
        fields = [
            *ProductListSerializer.Meta.fields,
            "description",
            "gallery",
            "per_user_limit",
            "donated_by",
            "machine_translated",
        ]

    def get_machine_translated(self, obj: Product) -> bool:
        return obj.machine_translated(get_request_lang(self.context.get("request")))


class RedeemSerializer(serializers.Serializer):
    product = serializers.SlugRelatedField(slug_field="slug", queryset=Product.objects.filter(is_active=True))
    quantity = serializers.IntegerField(min_value=1, max_value=5, default=1)
    shipping = serializers.DictField(child=serializers.CharField(max_length=200), required=False)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class RedemptionSerializer(serializers.ModelSerializer):
    product = ProductListSerializer(read_only=True)
    order_number = serializers.SerializerMethodField()

    class Meta:
        model = Redemption
        fields = [
            "id",
            "order_number",
            "product",
            "quantity",
            "points_spent",
            "status",
            "shipping",
            "note",
            "created_at",
            "fulfilled_at",
        ]

    def get_order_number(self, obj: Redemption) -> str:
        return f"R{obj.pk:06d}"


class DonationWriteSerializer(serializers.ModelSerializer):
    photos = serializers.ListField(child=serializers.ImageField(), required=False, max_length=6, write_only=True)

    class Meta:
        model = Donation
        fields = ["title", "description", "category", "condition", "value_band", "handover", "pickup_area", "photos"]

    def validate_photos(self, photos: list[Any]) -> list[Any]:
        for photo in photos:
            if photo.size > settings.MAX_IMAGE_UPLOAD_BYTES:
                raise serializers.ValidationError("Each photo must be 5 MB or smaller.")
        # Donated items are photographed at home: location data must not survive the upload
        return [clean_image(photo, max_side=2048) for photo in photos]


class DonationSerializer(serializers.ModelSerializer):
    photos = serializers.SerializerMethodField()

    class Meta:
        model = Donation
        fields = [
            "id",
            "title",
            "description",
            "category",
            "condition",
            "value_band",
            "handover",
            "pickup_area",
            "status",
            "review_note",
            "points_awarded",
            "photos",
            "created_at",
            "reviewed_at",
        ]

    def get_photos(self, obj: Donation) -> list[str]:
        return [p.image.url for p in obj.photos.all()]
