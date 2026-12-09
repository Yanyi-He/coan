from django.urls import path

from . import views

urlpatterns = [
    path("reviews", views.ReviewListCreateView.as_view(), name="career-reviews"),
    path("reviews/<uuid:pk>", views.ReviewDetailView.as_view(), name="career-review"),
    path("reviews/<uuid:pk>/continue", views.ReviewContinueView.as_view(), name="career-review-continue"),
]
