from agent_runtime.career.gap import _content_words, _stem


def test_plural_ies_shares_a_stem_with_its_singular():
    assert _stem("queries") == _stem("query") == "query"
    assert _stem("technologies") == _stem("technology")


def test_a_bullet_about_queries_can_support_a_requirement_about_query_tuning():
    # Found by the real-model evaluation (docs/evals): the semantic guard rejected this support
    requirement = _content_words("Strong SQL and PostgreSQL, including query tuning")
    bullet = _content_words("Wrote MySQL queries and reports for the billing team")
    assert requirement & bullet == {"query"}
