"""Inspect the local promotional ceiling. Never call a provider or print credentials."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.agent.models import PromoGrant
from apps.agent.promotion import CUTOFF, MODEL, is_deepseek
from apps.agent.runtime_factory import PROFILES, get_client, site_governor


class Command(BaseCommand):
    help = "Inspect or switch between DeepSeek and a confirmed grant without making API calls."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--use", choices=["deepseek", "openai-promo"], help="Change the shared provider preference."
        )

    @transaction.atomic
    def switch(self, target: str) -> None:
        if target == "deepseek":
            PromoGrant.objects.filter(enabled=True).update(enabled=False)
            return
        promos = [getattr(get_client(profile), "promotion", None) for profile in (None, *PROFILES)]
        if not all(promos):
            raise CommandError("Keep DeepSeek. Verify promo-only billing and configure every backend profile first.")
        promo = promos[0]
        if promo.expires <= timezone.now() + CUTOFF:
            raise CommandError("The grant is too close to expiry.")
        row, _ = PromoGrant.objects.select_for_update().get_or_create(
            organization=promo.organization, expires_at=promo.expires, defaults={"cap_micros": promo.cap}
        )
        if row.stopped or row.used_micros >= min(promo.cap, row.cap_micros):
            raise CommandError("This grant is stopped or spent. Switching cannot reset it.")
        PromoGrant.objects.filter(enabled=True).exclude(pk=row.pk).update(enabled=False)
        row.enabled = True
        row.cap_micros = min(row.cap_micros, promo.cap)
        row.save(update_fields=["enabled", "cap_micros"])

    def handle(self, *args: Any, **opts: Any) -> None:
        if target := opts.get("use"):
            self.switch(target)
            # Keep the stop committed even if the operator changed the base configuration.
            if target == "deepseek" and not all(is_deepseek(get_client(p)) for p in (None, *PROFILES)):
                raise CommandError("Promotions disabled. Some base profiles are not configured for DeepSeek.")
        self.stdout.write("Local estimates only. No provider requests or balance checks.")
        for profile in (None, *PROFILES):
            client = get_client(profile)
            promo = getattr(client, "promotion", None)
            state = "disabled or incomplete"
            active = "DeepSeek" if is_deepseek(client) else "configured base"
            if promo:
                row = PromoGrant.objects.filter(organization=promo.organization, expires_at=promo.expires).first()
                cap = min(promo.cap, row.cap_micros) if row else promo.cap
                left = cap - (row.used_micros if row else 0)
                until = promo.expires - CUTOFF
                enabled = row and row.enabled and left > 0 and until > timezone.now() and not row.stopped
                if enabled:
                    active = "OpenAI promo"
                status = MODEL if enabled else ("stopped" if row and row.stopped else "off")
                state = f"{status}, local room USD {max(0, left) / 1e6:.6f}"
                state += f", cutoff {until.isoformat()}"
            self.stdout.write(f"{profile or 'default'} | preferred {active} | base {client.model} | promo {state}")
        self.stdout.write(f"Site room today USD {site_governor().headroom():.6f}")
