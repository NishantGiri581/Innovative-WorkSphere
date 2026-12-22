from django.conf import settings
from rest_framework_simplejwt.settings import api_settings


def set_auth_cookies(response, *, access, refresh=None):
    response.set_cookie(
        settings.JWT_ACCESS_COOKIE_NAME,
        access,
        max_age=int(api_settings.ACCESS_TOKEN_LIFETIME.total_seconds()),
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Lax",
        path="/",
    )
    if refresh:
        response.set_cookie(
            settings.JWT_REFRESH_COOKIE_NAME,
            refresh,
            max_age=int(api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
            httponly=True,
            secure=not settings.DEBUG,
            samesite="Lax",
            path="/api/v1/auth/",
        )


def clear_auth_cookies(response):
    for name, path in (
        (settings.JWT_ACCESS_COOKIE_NAME, "/"),
        (settings.JWT_REFRESH_COOKIE_NAME, "/api/v1/auth/"),
    ):
        response.set_cookie(
            name,
            "",
            max_age=0,
            httponly=True,
            secure=not settings.DEBUG,
            samesite="Lax",
            path=path,
        )
