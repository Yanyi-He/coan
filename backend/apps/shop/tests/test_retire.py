import pytest
from django.core.management import call_command

from apps.core.exceptions import Conflict
from apps.notifications.models import Notification
from apps.points.models import PointAccount
from apps.shop import services
from apps.shop.models import Product, Redemption

pytestmark = pytest.mark.django_db


@pytest.fixture
def card():
    return Product.objects.create(
        slug="gift-card", name={"en": "Card"}, description={"en": "x"}, category="essentials", points_price=50, stock=5
    )


def test_retire_refunds_open_orders_and_hides_product(make_user, card):
    placed_by, ready_by, done_by = make_user(), make_user(), make_user()
    services.redeem(placed_by, card, idempotency_key="a")
    ready = services.redeem(ready_by, card, idempotency_key="b")
    done = services.redeem(done_by, card, idempotency_key="c")
    Redemption.objects.filter(pk=ready.pk).update(status=Redemption.Status.READY)
    Redemption.objects.filter(pk=done.pk).update(status=Redemption.Status.FULFILLED)

    assert services.retire_products(["gift-card"]) == (1, 2)

    card.refresh_from_db()
    assert card.is_active is False
    assert card.stock == 4  # the two cancelled orders went back on the shelf; the fulfilled one did not
    for user in (placed_by, ready_by):
        assert PointAccount.objects.get(user=user).balance == 100
        assert Notification.objects.filter(recipient=user, verb=Notification.Verb.ORDER_UPDATED).count() == 1
    assert PointAccount.objects.get(user=done_by).balance == 50
    assert Redemption.objects.get(pk=done.pk).status == Redemption.Status.FULFILLED


def test_retire_twice_changes_nothing(make_user, card):
    user = make_user()
    services.redeem(user, card, idempotency_key="a")
    services.retire_products(["gift-card"])
    assert services.retire_products(["gift-card"]) == (0, 0)
    assert PointAccount.objects.get(user=user).balance == 100


def test_member_cannot_cancel_prepared_order_but_staff_can(make_user, card):
    user, staff = make_user(), make_user(is_staff=True)
    order = services.redeem(user, card, idempotency_key="a")
    Redemption.objects.filter(pk=order.pk).update(status=Redemption.Status.READY)
    with pytest.raises(Conflict):
        services.cancel_redemption(user, order)
    services.cancel_redemption(staff, order)
    assert PointAccount.objects.get(user=user).balance == 100


def test_command_dry_run_reports_without_changing(make_user, card, capsys):
    services.redeem(make_user(), card, idempotency_key="a")
    call_command("retire_products", "gift-card", "missing-slug", "--dry-run")
    out = capsys.readouterr()
    assert "would retire 1 products and cancel 1 open orders" in out.out
    assert "unknown product: missing-slug" in out.err
    card.refresh_from_db()
    assert card.is_active is True
