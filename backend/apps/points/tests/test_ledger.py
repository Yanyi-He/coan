import pytest

from apps.core.exceptions import Conflict
from apps.points import services
from apps.points.models import PointAccount, PointTransaction

pytestmark = pytest.mark.django_db


def balance(user):
    return PointAccount.objects.get(user=user).balance


def test_signup_bonus_is_awarded_once(make_user):
    user = make_user()
    assert balance(user) == 100
    assert services.award(user, "signup", ref_type="user", ref_id=user.pk) is None
    assert balance(user) == 100


def test_daily_cap_limits_farming(make_user):
    user = make_user()
    awarded = [services.award(user, "post_created", ref_type="post", ref_id=i) for i in range(15)]
    assert sum(1 for t in awarded if t) == 10
    assert balance(user) == 100 + 10 * 5


def test_spend_is_guarded_and_idempotent(make_user):
    user = make_user()
    txn = services.spend(user, 60, idempotency_key="order-1")
    assert services.spend(user, 60, idempotency_key="order-1").pk == txn.pk  # retried request
    assert balance(user) == 40
    with pytest.raises(services.InsufficientPoints):
        services.spend(user, 41, idempotency_key="order-2")
    assert balance(user) == 40


def test_reversal_compensates_and_never_goes_negative(make_user):
    user = make_user()
    services.award(user, "post_created", ref_type="post", ref_id=1)
    services.spend(user, 104, idempotency_key="drain")
    services.reverse(user, "post_created", ref_type="post", ref_id=1)
    assert balance(user) == 0
    assert services.reconcile(user)[0] == services.reconcile(user)[1]


def test_checkin_once_per_day(make_user):
    user = make_user()
    services.daily_checkin(user)
    with pytest.raises(Conflict):
        services.daily_checkin(user)
    assert PointTransaction.objects.filter(user=user, rule_code="daily_checkin").count() == 1
