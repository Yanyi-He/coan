from django.urls import path

from . import views

urlpatterns = [
    path("sessions", views.SessionListView.as_view(), name="agent-sessions"),
    path("sessions/<int:pk>", views.SessionDetailView.as_view(), name="agent-session"),
    path("sessions/<int:pk>/ask", views.AskView.as_view(), name="agent-ask"),
    path("turns/<int:pk>/feedback", views.FeedbackView.as_view(), name="agent-feedback"),
    path("turns/<int:pk>/signal", views.SignalView.as_view(), name="agent-signal"),
    path("concierge", views.ConciergeView.as_view(), name="agent-concierge"),
    path("checklist", views.ChecklistView.as_view(), name="agent-checklist"),
    path("insights", views.InsightsView.as_view(), name="agent-insights"),
]
