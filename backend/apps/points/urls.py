from django.urls import path

from . import views

urlpatterns = [
    path("rules", views.RulesView.as_view(), name="points-rules"),
    path("ledger", views.LedgerView.as_view(), name="points-ledger"),
    path("checkin", views.CheckInView.as_view(), name="points-checkin"),
    path("leaderboard", views.LeaderboardView.as_view(), name="points-leaderboard"),
]
