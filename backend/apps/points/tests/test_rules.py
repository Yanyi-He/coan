from apps.points.rules import DEFAULT_RULES, RULES_BY_CODE, donation_rule_for, level_for, next_level_threshold


def test_levels_progress_with_lifetime_points():
    assert level_for(0) == "newcomer"
    assert level_for(299) == "newcomer"
    assert level_for(300) == "settler"
    assert level_for(10_000) == "ambassador"
    assert next_level_threshold(120) == 300
    assert next_level_threshold(9_000) is None


def test_rule_catalogue_matches_product_spec():
    spec = {
        "signup": 100,
        "event_attended": 20,
        "event_proposed": 40,
        "event_hosted": 100,
        "post_created": 5,
        "comment_created": 2,
        "mentor_registered": 50,
        "mentee_registered": 20,
        "mentorship_matched": 50,
        "profile_updated": 2,
    }
    for code, amount in spec.items():
        assert RULES_BY_CODE[code].amount == amount
    assert len({r.code for r in DEFAULT_RULES}) == len(DEFAULT_RULES)
    assert donation_rule_for("l") == "donation_large"
