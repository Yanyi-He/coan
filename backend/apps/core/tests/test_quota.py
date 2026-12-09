import threading

import pytest
from django.db import connection

from apps.core import quota


@pytest.mark.django_db
def test_take_stops_at_the_limit():
    assert [quota.take("k", limit=2) for _ in range(3)] == [True, True, False]
    assert quota.used("k") == 2
    assert quota.take("k", limit=0) is False


@pytest.mark.slow
@pytest.mark.django_db(transaction=True)
def test_take_never_oversells_under_concurrency():
    barrier = threading.Barrier(30)
    results = []

    def attempt():
        try:
            barrier.wait()
            results.append(quota.take("career.reviews", limit=7))
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt) for _ in range(30)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(True) == 7 and quota.used("career.reviews") == 7
