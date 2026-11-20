from django.urls import path

from . import views

# Mounted at "language/"
urlpatterns = [
    path("expressions/today", views.TodaysExpressionsView.as_view(), name="language-expressions-today"),
    path("weekly", views.LatestWeeklyView.as_view(), name="language-weekly-latest"),
    path("weekly/archive", views.WeeklyArchiveView.as_view(), name="language-weekly-archive"),
    path("weekly/<str:week>", views.WeeklyDetailView.as_view(), name="language-weekly-detail"),
    path("speaking/slots", views.SpeakingSlotsView.as_view(), name="language-speaking-slots"),
    path("speaking/requests", views.SpeakingRequestCreateView.as_view(), name="language-speaking-request"),
    path("speaking/requests/<int:pk>", views.SpeakingRequestCancelView.as_view(), name="language-speaking-cancel"),
]
