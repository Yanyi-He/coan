import io
import zipfile

import pytest
from django.contrib.auth.models import Permission
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from rest_framework.test import APIClient

from apps.notifications.models import Notification
from apps.volunteers.models import VolunteerApplication

pytestmark = pytest.mark.django_db

URL = "/api/v1/volunteers/applications"
RESUME_TEXT = "Five years running community social accounts in Chinese and English. " * 2


@pytest.fixture(autouse=True)
def private_media(settings, tmp_path):
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"
    settings.VOLUNTEER_INBOX = "volunteers@example.org"
    return settings.PRIVATE_MEDIA_ROOT


def payload(**overrides):
    data = {
        "name": "Lin Wei",
        "email": "Lin@Example.com",
        "roles": ["web_developer", "platform_operator", "web_developer"],
        "languages": "both",
        "availability": "3to6",
        "resume_text": RESUME_TEXT,
        "consent": True,
    }
    data.update(overrides)
    return data


def pdf(name="resume.pdf", body=b"%PDF-1.7\n1 0 obj<<>>endobj\n%%EOF"):
    return SimpleUploadedFile(name, body, content_type="application/pdf")


def docx(name="cv.docx"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    return SimpleUploadedFile(name, buf.getvalue())


def multipart(**overrides):
    data = payload(**overrides)
    data["consent"] = "true"
    return {k: v for k, v in data.items() if v is not None}


def test_visitor_can_apply_and_roles_are_normalised():
    res = APIClient().post(URL, payload(), format="json", HTTP_ACCEPT_LANGUAGE="en")
    assert res.status_code == 201, res.content
    app = VolunteerApplication.objects.get()
    assert app.email == "lin@example.com"
    assert app.roles == ["platform_operator", "web_developer"]  # de-duplicated, in role order
    assert app.lang == "en"
    assert res.json()["has_resume"] is True
    assert "resume_text" not in res.json()  # write-only: never echoed back


def test_resume_file_is_stored_privately(private_media):
    res = APIClient().post(URL, multipart(resume=pdf("Lin Wei CV.pdf"), resume_text=None), format="multipart")
    assert res.status_code == 201, res.content
    app = VolunteerApplication.objects.get()
    assert app.resume_name == "Lin Wei CV.pdf"
    assert app.resume.name.startswith("resumes/") and app.resume.name.endswith(".pdf")
    assert "Lin" not in app.resume.name  # random name on disk
    assert (private_media / app.resume.name).read_bytes().startswith(b"%PDF-")
    with pytest.raises(ValueError):
        app.resume.url  # noqa: B018 - no public URL exists


def test_docx_resume_is_accepted():
    res = APIClient().post(URL, multipart(resume=docx(), resume_text=None), format="multipart")
    assert res.status_code == 201, res.content


@pytest.mark.parametrize(
    "upload",
    [
        SimpleUploadedFile("cv.exe", b"MZ\x90\x00"),
        SimpleUploadedFile("cv.pdf", b"<html>not a pdf</html>"),  # extension lies about the contents
        SimpleUploadedFile("cv.docx", b"PK\x03\x04garbage"),
    ],
)
def test_unsafe_or_fake_files_are_rejected(upload):
    res = APIClient().post(URL, multipart(resume=upload, resume_text=None), format="multipart")
    assert res.status_code == 400
    assert "resume" in res.json()["error"]["fields"]
    assert not VolunteerApplication.objects.exists()


def test_oversized_resume_is_rejected(settings):
    settings.MAX_RESUME_UPLOAD_BYTES = 1024
    res = APIClient().post(
        URL, multipart(resume=pdf(body=b"%PDF-" + b"0" * 2048), resume_text=None), format="multipart"
    )
    assert res.status_code == 400
    assert "resume" in res.json()["error"]["fields"]


def test_resume_is_required():
    res = APIClient().post(URL, payload(resume_text="too short"), format="json")
    assert res.status_code == 400
    assert "resume" in res.json()["error"]["fields"]


def test_closed_roles_are_no_longer_accepted():
    res = APIClient().post(URL, payload(roles=["translator"]), format="json")
    assert res.status_code == 400
    assert "roles" in res.json()["error"]["fields"]


def test_reviewers_are_notified_and_inbox_emailed(make_user, staff, django_capture_on_commit_callbacks):
    admin = make_user(is_staff=True, is_superuser=True)
    reviewer = make_user(is_staff=True)
    reviewer.user_permissions.add(Permission.objects.get(codename="view_volunteerapplication"))
    bystander = make_user(is_staff=True)  # staff without access to applications
    member = make_user()

    with django_capture_on_commit_callbacks(execute=True):
        res = APIClient().post(URL, payload(), format="json")
    assert res.status_code == 201, res.content
    app_id = res.json()["id"]

    notified = set(Notification.objects.filter(verb="volunteer_application").values_list("recipient_id", flat=True))
    assert notified == {admin.pk, reviewer.pk}
    assert staff.pk not in notified and bystander.pk not in notified and member.pk not in notified
    notice = Notification.objects.filter(recipient=admin).get()
    assert notice.target_id == str(app_id)
    assert notice.data["admin_url"].endswith(f"/django-admin/volunteers/volunteerapplication/{app_id}/change/")

    inbox = [m for m in mail.outbox if m.to == ["volunteers@example.org"]]
    assert len(inbox) == 1 and notice.data["admin_url"] in inbox[0].body


def test_second_open_application_from_same_email_is_a_conflict(private_media):
    client = APIClient()
    assert client.post(URL, payload(), format="json").status_code == 201
    res = client.post(URL, multipart(email="lin@example.com", resume=pdf()), format="multipart")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "already_applied"
    assert VolunteerApplication.objects.count() == 1
    assert not list((private_media / "resumes").rglob("*.pdf"))  # the losing upload is cleaned up


def test_can_reapply_after_being_declined():
    client = APIClient()
    client.post(URL, payload(), format="json")
    VolunteerApplication.objects.update(status=VolunteerApplication.Status.DECLINED)
    assert client.post(URL, payload(), format="json").status_code == 201


@pytest.mark.parametrize(
    "field,value",
    [
        ("roles", []),
        ("roles", ["astronaut"]),
        ("consent", False),
        ("availability", "always"),
        ("email", "nope"),
        ("phone", "call me"),
    ],
)
def test_invalid_input_is_rejected(field, value):
    res = APIClient().post(URL, payload(**{field: value}), format="json")
    assert res.status_code == 400
    assert field in res.json()["error"]["fields"]


def test_only_reviewers_can_download_the_resume(make_user, private_media):
    APIClient().post(URL, multipart(resume=pdf("Lin CV.pdf"), resume_text=None), format="multipart")
    app = VolunteerApplication.objects.get()
    url = f"/django-admin/volunteers/volunteerapplication/{app.pk}/resume/"

    outsider = Client()
    outsider.force_login(make_user(is_staff=True))
    assert outsider.get(url).status_code in (403, 404)

    admin = Client()
    admin.force_login(make_user(is_staff=True, is_superuser=True))
    res = admin.get(url)
    assert res.status_code == 200
    assert 'attachment; filename="Lin CV.pdf"' in res["Content-Disposition"]
    assert "no-store" in res["Cache-Control"]
    assert b"".join(res.streaming_content).startswith(b"%PDF-")

    app.delete()
    assert not list((private_media / "resumes").rglob("*.pdf"))  # file goes with the application
