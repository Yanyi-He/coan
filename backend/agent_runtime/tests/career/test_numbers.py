import pytest

from agent_runtime.career.rules.numbers import lost, quantities, unsupported

SAME = [
    ("serving 1.2 million requests per day", "serving 1,200,000 requests a day"),
    ("1.2 million requests per day", "1.2M requests daily"),
    ("cut release time by half", "cut release time by 50%"),
    ("cut p95 latency from 900 ms to 180 ms", "cut p95 latency by 80%"),
    ("cut p95 latency from 900 ms to 180 ms", "made p95 latency 5x faster, 0.9 s to 0.18 s"),
    ("saving 6 hours a month", "saving 72 hours a year"),
    ("handled 1.2 million users", "handled over 1 million users"),
    ("3+ years of Python", "3 years of Python"),
    ("doubled sign-ups", "increased sign-ups by 100%"),
    ("used by 40 managers", "used by forty managers"),
    ("每天处理 120 万次请求", "serves 1.2 million requests per day"),
    ("将延迟降低 30%", "将延迟降低三成"),
    ("budget of $1.5M", "budget of $1,500,000"),
    ("2,500 users", "thousands of users"),
    ("1,180,000 visits", "about 1.2 million visits"),
    ("Reduced cost from $40K to $30K", "Reduced cost by 25%"),
    ("36 months of support", "3 years of support"),
]
DIFFERENT = [
    ("used by 40 managers", "used by 40% of managers"),
    ("2 million requests per day", "2 million requests per month"),
    ("2 million requests", "2 million requests per day"),
    ("3 years of Python", "3+ years of Python"),
    ("1.2 million users", "1.5 million users"),
    ("cut p95 latency from 900 ms to 180 ms", "cut p95 latency by 90%"),
    ("Built APIs", "Built 12 APIs"),
    ("Built APIs", "Doubled API throughput"),
    ("saved 6 hours a month", "saved 6 hours a week"),
    ("1,180,000 visits", "1.2 million visits"),
    ("1.2 million users", "over 1.2 million users"),
    ("about 40 stores", "40 stores"),
    ("since 2019", "since 2018"),
    ("$40K budget", "40K users"),
    ("a few users", "hundreds of users"),
    ("将延迟降低 30%", "将延迟降低四成"),
    ("900 ms", "900 s"),
]


@pytest.mark.parametrize(("source", "claim"), SAME)
def test_the_same_quantity_in_other_words_follows(source, claim):
    assert unsupported(claim, [], source) == []


@pytest.mark.parametrize(("source", "claim"), DIFFERENT)
def test_a_different_quantity_does_not_follow(source, claim):
    assert unsupported(claim, [], source)


def test_a_percentage_counts_only_from_the_lines_own_figures():
    assert unsupported("cut cost by 80%", ["cut latency from 900 ms to 180 ms"], "cut cost")


def test_digits_inside_names_are_not_quantities():
    assert quantities("Used S3, EC2, p95, Python3 and HTTP/2") == []


def test_numbers_that_went_missing_are_reported():
    original = "cut latency from 900 ms to 180 ms for 40 users"
    assert [q.raw for q in lost(original, "cut latency by 80% for 40 users")] == []
    assert [q.raw for q in lost(original, "cut latency for 40 users")] == ["900 ms", "180 ms"]
    assert [q.raw for q in lost(original, "cut latency from 900 ms to 180 ms")] == ["40"]
