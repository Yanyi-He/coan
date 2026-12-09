from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from apps.cms.api import api_router
from apps.jobs.views import JobListView

api_v1 = [
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.urls")),
    path("points/", include("apps.points.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("forum/", include("apps.forum.urls")),
    path("messages/", include("apps.messaging.urls")),
    path("events/", include("apps.events.urls")),
    path("mentorship/", include("apps.mentorship.urls")),
    path("shop/", include("apps.shop.urls")),
    path("agent/", include("apps.agent.urls")),
    path("volunteers/", include("apps.volunteers.urls")),
    path("contact/", include("apps.contact.urls")),
    path("jobs", JobListView.as_view(), name="job-list"),
    path("jobs/", include("apps.jobs.urls")),
    path("language/", include("apps.language.urls")),
    path("newsletter/", include("apps.newsletter.urls")),
    path("career/", include("apps.career.urls")),
]

urlpatterns = [
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger"),
    path("cms/api/v2/", api_router.urls),
    path("cms/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("django-admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
