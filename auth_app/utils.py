"""Helper functions for setting, deleting and revoking auth cookies."""

from django.conf import settings
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

ACCESS_COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"


def set_auth_cookie(response, name, value):
    """Attach a single HTTP-only auth cookie to the response."""
    response.set_cookie(
        key=name,
        value=value,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )


def set_auth_cookies(response, access_token, refresh_token):
    """Attach the access and refresh token cookies to the response."""
    set_auth_cookie(response, ACCESS_COOKIE_NAME, access_token)
    set_auth_cookie(response, REFRESH_COOKIE_NAME, refresh_token)


def delete_auth_cookies(response):
    """Remove both auth cookies from the client."""
    for cookie_name in (ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME):
        response.delete_cookie(cookie_name, samesite=settings.AUTH_COOKIE_SAMESITE)


def blacklist_refresh_token(raw_refresh_token):
    """Blacklist the given refresh token so it can never be used again."""
    if not raw_refresh_token:
        return
    try:
        RefreshToken(raw_refresh_token).blacklist()
    except TokenError:
        pass
