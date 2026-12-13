"""Tests for registration, login, logout and token refresh."""

from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

PASSWORD = "Secret123"


class AuthTests(APITestCase):
    """End-to-end tests of the cookie based JWT authentication flow."""

    def setUp(self):
        """Create a user that can log in."""
        self.user = User.objects.create_user("tester", "tester@example.com", PASSWORD)

    def login(self):
        """Log in the test user and return the response."""
        payload = {"username": "tester", "password": PASSWORD}
        return self.client.post(reverse("login"), payload, format="json")

    def test_register_creates_user(self):
        """A valid registration returns 201 and stores the user."""
        payload = {"username": "new", "email": "new@example.com",
                   "password": PASSWORD, "confirmed_password": PASSWORD}
        response = self.client.post(reverse("register"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data, {"detail": "User created successfully!"})

    def test_register_rejects_duplicate_email(self):
        """An already used e-mail address returns 400."""
        payload = {"username": "other", "email": "tester@example.com",
                   "password": PASSWORD, "confirmed_password": PASSWORD}
        response = self.client.post(reverse("register"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_rejects_password_mismatch(self):
        """Different passwords return 400."""
        payload = {"username": "other", "email": "o@example.com",
                   "password": PASSWORD, "confirmed_password": "Other123"}
        response = self.client.post(reverse("register"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_sets_http_only_cookies(self):
        """A valid login returns the user and sets both HTTP-only cookies."""
        response = self.login()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["username"], "tester")
        self.assertTrue(response.cookies["access_token"]["httponly"])
        self.assertTrue(response.cookies["refresh_token"]["httponly"])

    def test_login_with_wrong_password_returns_401(self):
        """Invalid credentials return a generic 401 error."""
        payload = {"username": "tester", "password": "wrong"}
        response = self.client.post(reverse("login"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_sets_new_access_cookie(self):
        """The refresh endpoint issues a new access cookie."""
        self.login()
        response = self.client.post(reverse("token-refresh"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access_token", response.cookies)

    def test_refresh_without_cookie_returns_401(self):
        """Refreshing without a refresh cookie returns 401."""
        response = self.client.post(reverse("token-refresh"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_refresh_token(self):
        """After logout the old refresh token can no longer be used."""
        old_refresh = self.login().cookies["refresh_token"].value
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.cookies["refresh_token"] = old_refresh
        refresh_response = self.client.post(reverse("token-refresh"))
        self.assertEqual(refresh_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_requires_authentication(self):
        """Logout without cookies returns 401."""
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
