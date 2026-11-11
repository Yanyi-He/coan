import pytest
from rest_framework.test import APIClient

from apps.volunteers.models import VolunteerApplication

pytestmark = pytest.mark.django_db

URL = "/api/v1/volunteers/applications"


def payload(**overrides):
    data = {
        "name": "Lin Wei",
        "email": "Lin@Example.com",
        "roles": ["translator", "visual_designer", "translator"],
        "languages": "both",
        "availability": "3to6",
        "message": "I translate policy explainers and would like to help.",
        "consent": True,
    }
    data.update(overrides)
    return data


def test_visitor_can_apply_and_roles_are_normalised():
    res = APIClient().post(URL, payload(), format="json", HTTP_ACCEPT_LANGUAGE="en")
    assert res.status_code == 201, res.content
    app = VolunteerApplication.objects.get()
    assert app.email == "lin@example.com"
    assert app.roles == ["visual_designer", "translator"]  # de-duplicated, in role order
    assert app.lang == "en"


def test_second_open_application_from_same_email_is_a_conflict():
    client = APIClient()
    assert client.post(URL, payload(), format="json").status_code == 201
    res = client.post(URL, payload(email="lin@example.com"), format="json")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "already_applied"
    assert VolunteerApplication.objects.count() == 1


def test_can_reapply_after_being_declined():
    client = APIClient()
    client.post(URL, payload(), format="json")
    VolunteerApplication.objects.update(status=VolunteerApplication.Status.DECLINED)
    assert client.post(URL, payload(), format="json").status_code == 201


@pytest.mark.parametrize(
    "field,value",
    [("roles", []), ("roles", ["astronaut"]), ("consent", False), ("message", "too short"), ("email", "nope")],
)
def test_invalid_input_is_rejected(field, value):
    res = APIClient().post(URL, payload(**{field: value}), format="json")
    assert res.status_code == 400
    assert field in res.json()["error"]["fields"]
