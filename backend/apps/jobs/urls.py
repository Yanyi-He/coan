from django.urls import path

from . import views

# Mounted at "jobs/". The list itself is routed in config/urls.py as "jobs" (no trailing slash,
# like the rest of the API), so these two are /jobs/summary and /jobs/<id>.
urlpatterns = [
    path("summary", views.JobSummaryView.as_view(), name="job-summary"),
    path("<int:pk>", views.JobDetailView.as_view(), name="job-detail"),
]
