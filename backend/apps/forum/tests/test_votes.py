import pytest

from apps.core.exceptions import DomainError
from apps.forum import services
from apps.forum.models import Community, Post
from apps.points.models import PointAccount

pytestmark = pytest.mark.django_db


@pytest.fixture
def community():
    return Community.objects.create(slug="life", name={"en": "Life", "zh": "生活"})


def test_vote_changes_are_counted_once(make_user, community):
    author, voter = make_user(), make_user()
    post = services.create_post(author, community=community, title="Winter tips", body="Layers.")
    services.vote(voter, post=post, value=1)
    services.vote(voter, post=post, value=1)
    assert services.vote(voter, post=post, value=-1) == {"score": -1, "upvotes": 0, "downvotes": 1, "my_vote": -1}
    services.vote(voter, post=post, value=0)
    post.refresh_from_db()
    assert (post.score, post.upvotes, post.downvotes) == (0, 0, 0)


def test_cannot_vote_own_post(make_user, community):
    author = make_user()
    post = services.create_post(author, community=community, title="My post", body="")
    with pytest.raises(DomainError):
        services.vote(author, post=post, value=1)


def test_removal_reverses_points_and_applies_penalty(make_user, community, staff):
    author = make_user()
    post = services.create_post(author, community=community, title="Spammy post", body="buy now")
    assert PointAccount.objects.get(user=author).balance == 105
    services.moderate_remove(staff, post=post, violation=True)
    assert PointAccount.objects.get(user=author).balance == 80  # 105 − 5 reversal − 20 penalty
    assert Post.objects.get(pk=post.pk).status == "removed"


def test_reply_notifies_and_counts(make_user, community):
    author, replier = make_user(), make_user()
    post = services.create_post(author, community=community, title="Question about rent", body="?")
    services.create_comment(replier, post=post, body="Ask for the Ontario Standard Lease.")
    post.refresh_from_db()
    assert post.comment_count == 1
    assert author.notifications.count() == 1
