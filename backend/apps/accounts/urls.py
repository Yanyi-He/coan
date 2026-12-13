from django.urls import path

from . import views

urlpatterns = [
    path("auth/register", views.RegisterView.as_view(), name="auth-register"),
    path("auth/login", views.LoginView.as_view(), name="auth-login"),
    path("auth/refresh", views.RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout", views.LogoutView.as_view(), name="auth-logout"),
    path("auth/verify-email", views.VerifyEmailView.as_view(), name="auth-verify-email"),
    path("auth/verify-email/resend", views.ResendVerificationView.as_view(), name="auth-verify-resend"),
    path("auth/password/reset", views.PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path("auth/password/reset/confirm", views.PasswordResetConfirmView.as_view(), name="auth-password-reset-confirm"),
    path("auth/password/change", views.ChangePasswordView.as_view(), name="auth-password-change"),
    path("me", views.MeView.as_view(), name="me"),
    path("me/avatar", views.AvatarView.as_view(), name="me-avatar"),
    path("me/dashboard", views.DashboardView.as_view(), name="me-dashboard"),
    path("me/export", views.ExportView.as_view(), name="me-export"),
    path("me/delete", views.DeleteAccountView.as_view(), name="me-delete"),
    path("users/<str:username>", views.PublicProfileView.as_view(), name="user-profile"),
]
