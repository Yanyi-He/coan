from django.urls import path

from . import views

# Mounted at "jobs" (no trailing slash, like the rest of the API): /jobs, /jobs/summary, /jobs/<id>
urlpatterns = [
    path("", views.JobListView.as_view(), name="job-list"),
    path("/summary", views.JobSummaryView.as_view(), name="job-summary"),
    path("/<int:pk>", views.JobDetailView.as_view(), name="job-detail"),
]
