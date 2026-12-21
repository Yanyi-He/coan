from django.urls import path, re_path

from . import views

urlpatterns = [
    path("reviews", views.ReviewListCreateView.as_view(), name="career-reviews"),
    path("reviews/<uuid:pk>", views.ReviewDetailView.as_view(), name="career-review"),
    path("reviews/<uuid:pk>/continue", views.ReviewContinueView.as_view(), name="career-review-continue"),
    path("reviews/<uuid:pk>/tailor", views.ReviewTailorView.as_view(), name="career-review-tailor"),
    path("reviews/<uuid:pk>/decisions", views.ReviewDecisionsView.as_view(), name="career-review-decisions"),
    re_path(
        r"^reviews/(?P<pk>[0-9a-f-]{36})/export/(?P<kind>pdf|docx|report)$",
        views.ReviewExportView.as_view(),
        name="career-review-export",
    ),
    path("reviews/<uuid:pk>/readback", views.ReviewReadbackView.as_view(), name="career-review-readback"),
    path("reviews/<uuid:pk>/feedback", views.ReviewFeedbackView.as_view(), name="career-review-feedback"),
    path("facts", views.FactListView.as_view(), name="career-facts"),
    path("facts/<int:pk>", views.FactDetailView.as_view(), name="career-fact"),
]
