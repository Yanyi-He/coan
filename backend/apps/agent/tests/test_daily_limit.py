import pytest

from apps.agent import services
from apps.agent.models import AgentSession, AgentTurn


@pytest.mark.django_db
def test_the_assistant_answers_offline_once_the_daily_budget_is_spent(make_user, settings):
    settings.AGENT = {**settings.AGENT, "DAILY_SPEND_LIMIT": 0}
    user = make_user()
    session = AgentSession.objects.create(user=user, lang="en")
    frames = list(services.stream_turn(user, session, "How do I apply for a SIN?"))
    assert frames[0].startswith("event: notice") and "daily_limit" in frames[0]
    assert any(f.startswith("event: done") for f in frames)
    assert AgentTurn.objects.filter(session=session).count() == 1
