from django.urls import path

from . import views

urlpatterns = [
    path("health", views.HealthView.as_view(), name="health"),
    path("home", views.HomeView.as_view(), name="home"),
    path("translate", views.TranslateView.as_view(), name="translate"),
]
