"""Take products off the shop and refund their open orders.

    python manage.py retire_products presto-25 grocery-50 --dry-run
    python manage.py retire_products presto-25 grocery-50

Members get their points back and a notification. Running it again changes nothing.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from apps.shop import services
from apps.shop.models import Product, Redemption


class Command(BaseCommand):
    help = "Deactivate products and cancel their open orders, refunding the points."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("slugs", nargs="+", help="product slugs")
        parser.add_argument("--dry-run", action="store_true", help="only report what would change")

    def handle(self, *args: Any, **opts: Any) -> None:
        slugs: list[str] = opts["slugs"]
        known = set(Product.objects.filter(slug__in=slugs).values_list("slug", flat=True))
        for slug in sorted(set(slugs) - known):
            self.stderr.write(f"unknown product: {slug}")
        if opts["dry_run"]:
            active = Product.objects.filter(slug__in=slugs, is_active=True).count()
            orders = Redemption.objects.filter(product__slug__in=slugs, status__in=services.OPEN_STATUSES).count()
            self.stdout.write(f"would retire {active} products and cancel {orders} open orders")
            return
        retired, cancelled = services.retire_products(slugs)
        self.stdout.write(self.style.SUCCESS(f"retired {retired} products, cancelled and refunded {cancelled} orders"))
