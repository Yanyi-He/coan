"""Opening the review page must not use up the hourly allowance for starting reviews."""

from types import SimpleNamespace

from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle

from apps.career.views import ReviewListCreateView


def _throttles(method: str) -> list[type]:
    view = ReviewListCreateView()
    view.throttle_classes = [UserRateThrottle, ScopedRateThrottle]  # production defaults; tests disable them
    view.request = SimpleNamespace(method=method)
    return [type(t) for t in view.get_throttles()]


def test_listing_reviews_is_not_counted_against_the_career_scope():
    assert _throttles("GET") == [UserRateThrottle]


def test_starting_a_review_is_counted_against_both_limits():
    assert _throttles("POST") == [UserRateThrottle, ScopedRateThrottle]
