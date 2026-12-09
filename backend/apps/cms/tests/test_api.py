import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
@pytest.mark.parametrize("locale", ["en", "zh-hans"])
def test_the_story_list_query_from_the_frontend_is_accepted(locale):
    # The same query as listStoriesState in frontend/src/server/cms.ts. Wagtail answers 400 when the
    # limit is above WAGTAILAPI_LIMIT_MAX, and the page then shows its "unavailable" state.
    response = APIClient().get(
        "/cms/api/v2/pages/",
        {
            "type": "cms.StoryPage",
            "fields": "published_on,excerpt,cover_thumb",
            "locale": locale,
            "order": "-published_on",
            "limit": "24",
        },
    )
    assert response.status_code == 200, response.content
    assert response.json()["items"] == []
