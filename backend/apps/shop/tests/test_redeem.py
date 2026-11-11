import pytest

from apps.core.exceptions import Conflict
from apps.points.models import PointAccount
from apps.points.services import InsufficientPoints
from apps.shop import services
from apps.shop.models import Product

pytestmark = pytest.mark.django_db


@pytest.fixture
def tote():
    return Product.objects.create(
        slug="tote",
        name={"en": "Tote"},
        description={"en": "Bag"},
        category="merch",
        points_price=40,
        stock=1,
        per_user_limit=1,
    )


def test_redeem_debits_points_and_stock(make_user, tote):
    user = make_user()
    order = services.redeem(user, tote, idempotency_key="k1")
    assert order.points_spent == 40
    assert PointAccount.objects.get(user=user).balance == 60
    tote.refresh_from_db()
    assert tote.stock == 0
    assert services.redeem(user, tote, idempotency_key="k1").pk == order.pk  # double click


def test_out_of_stock_rolls_back_points(make_user, tote):
    services.redeem(make_user(), tote, idempotency_key="a")
    late = make_user()
    with pytest.raises(Conflict):
        services.redeem(late, tote, idempotency_key="b")
    assert PointAccount.objects.get(user=late).balance == 100


def test_insufficient_points_rolls_back_stock(make_user):
    pricey = Product.objects.create(
        slug="pass", name={"en": "Pass"}, description={"en": "x"}, category="experience", points_price=500, stock=3
    )
    with pytest.raises(InsufficientPoints):
        services.redeem(make_user(), pricey, idempotency_key="z")
    pricey.refresh_from_db()
    assert pricey.stock == 3


def test_cancel_refunds(make_user, tote):
    user = make_user()
    order = services.redeem(user, tote, idempotency_key="c")
    services.cancel_redemption(user, order)
    assert PointAccount.objects.get(user=user).balance == 100
    tote.refresh_from_db()
    assert tote.stock == 1
