from django.urls import path

from . import views

urlpatterns = [
    path("messages", views.ContactMessageCreateView.as_view(), name="contact-message"),
]
