from django.urls import path

from . import views

urlpatterns = [
    path("profile/<str:role>", views.ProfileView.as_view(), name="mentorship-profile"),
    path("people", views.PublicDirectoryView.as_view(), name="mentorship-people"),
    path("mentors", views.MentorDirectoryView.as_view(), name="mentorship-mentors"),
    path("mentors/recommended", views.RecommendedMentorsView.as_view(), name="mentorship-recommended"),
    path("requests", views.RequestListView.as_view(), name="mentorship-requests"),
    path("requests/<int:pk>/<str:op>", views.RequestActionView.as_view(), name="mentorship-request-action"),
    path("matches", views.MatchListView.as_view(), name="mentorship-matches"),
    path("matches/<int:pk>/<str:op>", views.MatchActionView.as_view(), name="mentorship-match-action"),
    path("stats", views.StatsView.as_view(), name="mentorship-stats"),
]
