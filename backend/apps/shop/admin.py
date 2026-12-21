from django import forms
from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.core.admin import BilingualAdmin

from . import services
from .models import Donation, DonationPhoto, Product, Redemption


@admin.register(Product)
class ProductAdmin(BilingualAdmin):
    list_display = ("slug", "category", "points_price", "stock", "redeemed_count", "is_active", "sort_weight")
    list_editable = ("stock", "is_active", "sort_weight")
    list_filter = ("category", "fulfillment", "is_active")
    search_fields = ("slug", "name")


@admin.register(Redemption)
class RedemptionAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "product", "quantity", "points_spent", "status", "created_at")
    list_filter = ("status", "product__category")
    raw_id_fields = ("user", "product")
    actions = ["mark_ready", "mark_fulfilled", "cancel_and_refund"]

    def _advance(self, request: HttpRequest, qs: QuerySet[Redemption], status: str) -> None:
        for order in qs:
            try:
                services.advance_redemption(request.user, order, status)
            except Exception as exc:
                self.message_user(request, f"R{order.pk:06d}: {exc}", messages.WARNING)

    @admin.action(description="Mark ready for pickup")
    def mark_ready(self, request: HttpRequest, queryset: QuerySet[Redemption]) -> None:
        self._advance(request, queryset, Redemption.Status.READY)

    @admin.action(description="Mark fulfilled")
    def mark_fulfilled(self, request: HttpRequest, queryset: QuerySet[Redemption]) -> None:
        self._advance(request, queryset, Redemption.Status.FULFILLED)

    @admin.action(description="Cancel and refund points")
    def cancel_and_refund(self, request: HttpRequest, queryset: QuerySet[Redemption]) -> None:
        for order in queryset:
            services.cancel_redemption(request.user, order)


class DonationPhotoInline(admin.TabularInline):
    model = DonationPhoto
    extra = 0


class ReviewForm(forms.Form):
    value_band = forms.ChoiceField(choices=Donation.ValueBand.choices)


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "donor",
        "category",
        "condition",
        "value_band",
        "status",
        "points_awarded",
        "created_at",
    )
    list_filter = ("status", "category", "value_band")
    raw_id_fields = ("donor", "reviewer", "listed_product")
    inlines = [DonationPhotoInline]
    actions = ["accept", "accept_and_list", "reject"]

    @admin.action(description="Accept (award points by value band)")
    def accept(self, request: HttpRequest, queryset: QuerySet[Donation]) -> None:
        for donation in queryset.filter(status=Donation.Status.SUBMITTED):
            services.review_donation(request.user, donation, accept=True)

    @admin.action(description="Accept and list in the shop (100 points)")
    def accept_and_list(self, request: HttpRequest, queryset: QuerySet[Donation]) -> None:
        for donation in queryset.filter(status=Donation.Status.SUBMITTED):
            services.review_donation(request.user, donation, accept=True, list_points_price=100)

    @admin.action(description="Reject")
    def reject(self, request: HttpRequest, queryset: QuerySet[Donation]) -> None:
        for donation in queryset.filter(status=Donation.Status.SUBMITTED):
            services.review_donation(request.user, donation, accept=False)
