"""API views for registration, login, logout and token refresh."""

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer

from auth_app.api.serializers import RegistrationSerializer, UserSerializer
from auth_app.utils import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    blacklist_refresh_token,
    delete_auth_cookies,
    set_auth_cookie,
    set_auth_cookies,
)


class PublicAPIView(APIView):
    """Base view for public endpoints that ignore existing auth cookies."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get_authenticate_header(self, request):
        """Return a WWW-Authenticate header so auth failures stay 401."""
        return 'Bearer realm="api"'


class RegistrationView(PublicAPIView):
    """Register a new user account."""

    def post(self, request):
        """Validate the payload and create the user."""
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": "User created successfully!"}, status=status.HTTP_201_CREATED)


class LoginView(PublicAPIView):
    """Authenticate a user and set JWT access and refresh cookies."""

    def post(self, request):
        """Validate credentials and return the user with auth cookies."""
        serializer = TokenObtainPairSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = {"detail": "Login successfully!", "user": UserSerializer(serializer.user).data}
        response = Response(payload, status=status.HTTP_200_OK)
        tokens = serializer.validated_data
        set_auth_cookies(response, tokens["access"], tokens["refresh"])
        return response


class LogoutView(APIView):
    """Log out the current user, blacklist the refresh token and delete cookies."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """Revoke the refresh token and remove both auth cookies."""
        blacklist_refresh_token(request.COOKIES.get(REFRESH_COOKIE_NAME))
        detail = "Log-Out successfully! All Tokens will be deleted. Refresh token is now invalid."
        response = Response({"detail": detail}, status=status.HTTP_200_OK)
        delete_auth_cookies(response)
        return response


class CookieTokenRefreshView(PublicAPIView):
    """Issue a new access token cookie using the refresh token cookie."""

    def post(self, request):
        """Validate the refresh cookie and set a fresh access cookie."""
        refresh_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        serializer = TokenRefreshSerializer(data={"refresh": refresh_token})
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, ValidationError):
            detail = {"detail": "Refresh token invalid or missing."}
            return Response(detail, status=status.HTTP_401_UNAUTHORIZED)
        response = Response({"detail": "Token refreshed"}, status=status.HTTP_200_OK)
        set_auth_cookie(response, ACCESS_COOKIE_NAME, serializer.validated_data["access"])
        return response
