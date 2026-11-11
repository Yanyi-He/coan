from apps.forum.ranking import REDDIT_EPOCH, controversy, hot, wilson_lower_bound


def test_hot_rank_favours_recent_posts_with_equal_votes():
    t = REDDIT_EPOCH + 10_000_000
    assert hot(10, t + 3600) > hot(10, t)


def test_ten_times_the_votes_is_worth_12_5_hours():
    t = REDDIT_EPOCH + 10_000_000
    assert abs(hot(100, t) - hot(10, t + 45_000)) < 1e-6


def test_wilson_prefers_confidence_over_raw_ratio():
    assert wilson_lower_bound(90, 10) > wilson_lower_bound(1, 0)
    assert wilson_lower_bound(0, 0) == 0.0


def test_controversy_needs_both_sides():
    assert controversy(50, 50) > controversy(90, 10) > 0
    assert controversy(10, 0) == 0
