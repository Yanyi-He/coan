from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("", views.EventViewSet, basename="event")

urlpatterns = [
    path("checkin", views.CheckInView.as_view(), name="event-checkin"),
    path("registrations", views.MyRegistrationsView.as_view(), name="my-registrations"),
    path("registrations/<int:pk>/qr.svg", views.RegistrationQRView.as_view(), name="registration-qr"),
    *router.urls,
]
