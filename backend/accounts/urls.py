from django.urls import path
from accounts.views import (
    CookieTokenRefreshView,
    CsrfTokenView,
    DesktopLoginView,
    DesktopTokenRefreshView,
    EmailVerificationView,
    LoginView,
    LogoutView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegistrationView,
    SessionView,
)


urlpatterns = [
    path("register/", RegistrationView.as_view(), name="register"),
    path("verify-email/", EmailVerificationView.as_view(), name="verify_email"),
    path("password-reset/", PasswordResetRequestView.as_view(), name="password_reset_request"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("csrf/", CsrfTokenView.as_view(), name="csrf-token"),
    path("session/", SessionView.as_view(), name="session-check"),
    path("token/", LoginView.as_view(), name="token_obtain_pair"),
    path("token/desktop/", DesktopLoginView.as_view(), name="desktop_token_obtain_pair"),
    path("token/refresh/", CookieTokenRefreshView.as_view(), name="token_refresh"),
    path("token/refresh/desktop/", DesktopTokenRefreshView.as_view(), name="desktop_token_refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
