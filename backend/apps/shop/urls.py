from django.urls import path

from . import views

urlpatterns = [
    path("products", views.ProductListView.as_view(), name="shop-products"),
    path("products/<slug:slug>", views.ProductDetailView.as_view(), name="shop-product"),
    path("redemptions", views.RedemptionListView.as_view(), name="shop-redemptions"),
    path("redemptions/<int:pk>/cancel", views.RedemptionCancelView.as_view(), name="shop-redemption-cancel"),
    path("donations", views.DonationListView.as_view(), name="shop-donations"),
]
