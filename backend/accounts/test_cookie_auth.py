from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from organizations.models import Organization, OrganizationMembership


class CookieAuthenticationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = get_user_model().objects.create_user(
            email="cookie-user@example.com", password="Secure-passphrase-382!"
        )
        self.organization = Organization.objects.create(name="Cookie Org", slug="cookie-org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.organization, user=self.user, role=OrganizationMembership.Role.COMPANY_ADMIN
        )

    def get_csrf(self):
        response = self.client.get(reverse("csrf-token"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_X_CSRFTOKEN=response.data["csrfToken"])

    def login(self):
        self.get_csrf()
        return self.client.post(
            reverse("token_obtain_pair"),
            {"email": self.user.email, "password": "Secure-passphrase-382!"},
            format="json",
        )

    @override_settings(DEBUG=False)
    def test_browser_login_sets_secure_httponly_cookies_and_returns_no_tokens(self):
        response = self.login()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        for cookie_name in ("worksphere_access", "worksphere_refresh"):
            cookie = response.cookies[cookie_name]
            self.assertTrue(cookie["httponly"])
            self.assertTrue(cookie["secure"])
            self.assertEqual(cookie["samesite"], "Lax")

    def test_browser_login_requires_csrf_and_cookie_auth_requires_csrf_for_mutations(self):
        rejected_login = self.client.post(
            reverse("token_obtain_pair"),
            {"email": self.user.email, "password": "Secure-passphrase-382!"},
            format="json",
        )
        self.assertEqual(rejected_login.status_code, status.HTTP_403_FORBIDDEN)

        self.assertEqual(self.login().status_code, status.HTTP_200_OK)
        self.client.credentials()
        rejected_write = self.client.post(
            reverse("organization-list"), {"name": "Blocked", "timezone": "UTC"}, format="json"
        )
        self.assertEqual(rejected_write.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(DEBUG=True, CSRF_TRUSTED_ORIGINS=["http://127.0.0.1:5174"])
    def test_browser_login_accepts_the_vite_development_origin(self):
        csrf = self.client.get(reverse("csrf-token")).data["csrfToken"]
        self.client.credentials(
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_ORIGIN="http://127.0.0.1:5174",
        )

        response = self.client.post(
            reverse("token_obtain_pair"),
            {"email": self.user.email, "password": "Secure-passphrase-382!"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_cookie_session_authenticates_reads_and_rotates_refresh_cookie(self):
        self.assertEqual(self.login().status_code, status.HTTP_200_OK)
        initial_refresh = self.client.cookies["worksphere_refresh"].value

        organizations = self.client.get(reverse("organization-list"))
        refreshed = self.client.post(reverse("token_refresh"), {}, format="json")

        self.assertEqual(organizations.status_code, status.HTTP_200_OK)
        self.assertEqual(refreshed.status_code, status.HTTP_200_OK)
        self.assertNotIn("access", refreshed.data)
        self.assertNotIn("refresh", refreshed.data)
        self.assertNotEqual(self.client.cookies["worksphere_refresh"].value, initial_refresh)

    def test_api_does_not_authenticate_legacy_bearer_jwt_headers(self):
        access_token = str(RefreshToken.for_user(self.user).access_token)
        client = APIClient()

        response = client.get(
            reverse("organization-list"),
            HTTP_AUTHORIZATION=f"Bearer {access_token}",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_clears_cookie_tokens_and_legacy_bearer_routes_are_removed(self):
        self.assertEqual(self.login().status_code, status.HTTP_200_OK)
        old_refresh = self.client.cookies["worksphere_refresh"].value
        csrf = self.client.get(reverse("csrf-token")).data["csrfToken"]
        self.client.credentials(HTTP_X_CSRFTOKEN=csrf)

        logged_out = self.client.post(reverse("logout"), {}, format="json")
        csrf = self.client.get(reverse("csrf-token")).data["csrfToken"]
        self.client.credentials(HTTP_X_CSRFTOKEN=csrf)
        replayed = self.client.post(reverse("token_refresh"), {}, format="json")
        cache.clear()
        desktop_login = self.client.post("/api/v1/auth/token/desktop/", format="json")
        desktop_refresh = self.client.post("/api/v1/auth/token/refresh/desktop/", format="json")

        self.assertEqual(logged_out.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.client.cookies["worksphere_access"].value, "")
        self.assertEqual(replayed.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(desktop_login.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(desktop_refresh.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(old_refresh)
