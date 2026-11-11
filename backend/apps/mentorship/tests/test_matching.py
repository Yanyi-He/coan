from apps.mentorship.matching import MentorCandidate, Seeker, score


def seeker(**kw):
    base = {
        "needs": frozenset({"resume", "interview"}),
        "city": "Toronto",
        "province": "ON",
        "languages": frozenset({"zh"}),
        "industry": "tech",
    }
    return Seeker(**{**base, **kw})


def mentor(**kw):
    base = {
        "offers": frozenset({"resume", "interview", "networking"}),
        "city": "Toronto",
        "province": "ON",
        "languages": frozenset({"zh", "en"}),
        "industry": "tech",
        "capacity": 2,
        "active_matches": 0,
    }
    return MentorCandidate(**{**base, **kw})


def test_perfect_fit_scores_high_and_is_explained():
    total, parts = score(seeker(), mentor())
    assert total > 0.85
    assert set(parts) == {"needs", "city", "language", "industry", "availability"}


def test_full_mentor_is_never_recommended():
    assert score(seeker(), mentor(active_matches=2))[0] == 0


def test_same_province_counts_half_of_same_city():
    city = score(seeker(), mentor())[1]["city"]
    province = score(seeker(), mentor(city="Ottawa"))[1]["city"]
    assert (city, province) == (1.0, 0.5)


def test_needs_coverage_dominates_ranking():
    helpful = score(seeker(), mentor(city="Vancouver", province="BC"))[0]
    nearby_but_unhelpful = score(seeker(), mentor(offers=frozenset({"tax"})))[0]
    assert helpful > nearby_but_unhelpful
