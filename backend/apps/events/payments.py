"""Payment provider seam.

Paid events go through ``get_payment_provider().create_payment(...)``. The
default provider records the fee as payable at the door; a Stripe provider only
needs to implement the same protocol plus a webhook that calls
``services.mark_paid``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class PaymentResult:
    status: Literal["succeeded", "requires_action", "deferred"]
    reference: str = ""
    redirect_url: str = ""


class PaymentProvider(Protocol):
    def create_payment(
        self, *, registration_id: int, amount_cents: int, currency: str, description: str, customer_email: str
    ) -> PaymentResult: ...

    def refund(self, *, reference: str, amount_cents: int) -> bool: ...


class PayAtDoorProvider:
    """No online payment yet: attendees pay at the venue."""

    def create_payment(
        self, *, registration_id: int, amount_cents: int, currency: str, description: str, customer_email: str
    ) -> PaymentResult:
        return PaymentResult(status="deferred", reference=f"door-{registration_id}")

    def refund(self, *, reference: str, amount_cents: int) -> bool:
        return True


def get_payment_provider() -> PaymentProvider:
    path = getattr(settings, "PAYMENT_PROVIDER", "apps.events.payments.PayAtDoorProvider")
    return import_string(path)()
