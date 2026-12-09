from django.urls import path

from . import views
from .metrics import metrics_view

urlpatterns = [
    path("healthz", views.HealthView.as_view(), name="healthz"),
    path("readyz", views.ReadyView.as_view(), name="readyz"),
    path("metrics", metrics_view, name="metrics"),
    path("health", views.ReadyView.as_view(), name="health"),  # the old name, kept for existing monitors
    path("home", views.HomeView.as_view(), name="home"),
    path("translate", views.TranslateView.as_view(), name="translate"),
]
