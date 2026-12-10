from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet

from apps.core.fields import has_text_in

from .models import Donation, Product, Redemption

SORTS = {
    "popular": ["-redeemed_count", "-created_at"],
    "newest": ["-created_at"],
    "price_asc": ["points_price"],
    "price_desc": ["-points_price"],
    "featured": ["-sort_weight", "-redeemed_count"],
}


def product_list(
    *,
    category: str | None = None,
    sort: str = "featured",
    max_points: int | None = None,
    in_stock: bool = False,
    q: str | None = None,
    lang: str = "en",
) -> QuerySet[Product]:
    qs = Product.objects.filter(has_text_in("name", lang), is_active=True)
    if category:
        qs = qs.filter(category=category)
    if max_points is not None:
        qs = qs.filter(points_price__lte=max_points)
    if in_stock:
        qs = qs.filter(stock__gt=0)
    if q:
        q = q.strip()[:80]
        qs = qs.filter(Q(name__en__icontains=q) | Q(name__zh__icontains=q))
    return qs.order_by(*SORTS.get(sort, SORTS["featured"]))


def featured_products(limit: int = 4, *, lang: str = "en") -> list[Product]:
    qs = Product.objects.filter(has_text_in("name", lang), is_active=True, stock__gt=0)
    return list(qs.order_by("-sort_weight", "-redeemed_count")[:limit])


def redemptions_for_user(user: Any) -> QuerySet[Redemption]:
    return Redemption.objects.filter(user=user).select_related("product").order_by("-created_at")


def donations_for_user(user: Any) -> QuerySet[Donation]:
    return Donation.objects.filter(donor=user).prefetch_related("photos").order_by("-created_at")
