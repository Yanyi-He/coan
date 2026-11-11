from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("posts", views.PostViewSet, basename="post")
router.register("comments", views.CommentViewSet, basename="comment")
router.register("reports", views.ReportViewSet, basename="report")

urlpatterns = [
    path("communities", views.CommunityListView.as_view(), name="community-list"),
    path("communities/<slug:slug>", views.CommunityDetailView.as_view(), name="community-detail"),
    *router.urls,
]
