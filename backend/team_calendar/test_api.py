from django.contrib.auth import get_user_model
from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership


class TeamCalendarApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="calendar-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="calendar-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="calendar-employee@example.com", password="Valid-passphrase-743!")
        self.outside = users.objects.create_user(email="calendar-outside@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        created = self.client.post(reverse("organization-list"), {"name": "Calendar Org", "timezone": "UTC"}, format="json")
        self.organization_id = created.data["id"]
        for user, role in (
            (self.manager, OrganizationMembership.Role.MANAGER),
            (self.employee, OrganizationMembership.Role.EMPLOYEE),
            (self.outside, OrganizationMembership.Role.EMPLOYEE),
        ):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="CM-1")
        self.employee_profile = Employee.objects.create(organization_id=self.organization_id, user=self.employee, employee_code="CE-1")
        Employee.objects.create(organization_id=self.organization_id, user=self.outside, employee_code="CE-2")
        self.team = Team.objects.create(organization_id=self.organization_id, name="Delivery", manager=self.manager_profile)
        self.other_team = Team.objects.create(organization_id=self.organization_id, name="Support")
        TeamMembership.objects.create(team=self.team, employee=self.employee_profile)
        self.base = f"/api/v1/organizations/{self.organization_id}/calendar/events/"

    def event_payload(self, team_id=None):
        return {
            "team_id": str(team_id or self.team.id),
            "title": "Release planning",
            "description": "Review the release plan.",
            "starts_at": "2027-01-15T10:00:00Z",
            "ends_at": "2027-01-15T11:00:00Z",
        }

    def test_manager_creates_team_event_visible_to_team_members_only(self):
        self.client.force_authenticate(self.manager)
        created = self.client.post(self.base, self.event_payload(), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["title"], "Release planning")
        self.assertEqual(created.data["team_name"], "Delivery")

        self.client.force_authenticate(self.employee)
        visible = self.client.get(self.base)
        self.assertEqual(visible.status_code, status.HTTP_200_OK)
        self.assertEqual(visible.data["results"][0]["id"], created.data["id"])
        self.client.force_authenticate(self.outside)
        self.assertEqual(self.client.get(self.base).data["count"], 0)
        self.assertEqual(self.client.get(f"{self.base}{created.data['id']}/").status_code, status.HTTP_404_NOT_FOUND)

    def test_manager_can_create_event_for_any_org_team_and_employee_is_read_only(self):
        self.client.force_authenticate(self.manager)
        allowed_team = self.client.post(self.base, self.event_payload(self.other_team.id), format="json")
        self.assertEqual(allowed_team.status_code, status.HTTP_201_CREATED, allowed_team.data)
        self.client.force_authenticate(self.employee)
        denied_write = self.client.post(self.base, self.event_payload(), format="json")
        self.assertEqual(denied_write.status_code, status.HTTP_403_FORBIDDEN)

    def test_event_end_must_be_after_start(self):
        self.client.force_authenticate(self.manager)
        payload = self.event_payload()
        payload["ends_at"] = payload["starts_at"]
        response = self.client.post(self.base, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ends_at", response.data)

    def test_private_calendar_subscription_is_scoped_and_revocable(self):
        self.client.force_authenticate(self.manager)
        event = self.client.post(self.base, self.event_payload(), format="json")
        self.assertEqual(event.status_code, status.HTTP_201_CREATED)
        self.client.force_authenticate(self.employee)
        token_response = self.client.post(f"/api/v1/organizations/{self.organization_id}/calendar/feed-token/", {}, format="json")
        self.assertEqual(token_response.status_code, status.HTTP_201_CREATED, getattr(token_response, "data", None))
        self.assertIn(".ics", token_response.data["url"])
        feed = self.client.get(token_response.data["url"].replace("http://testserver", ""))
        self.assertEqual(feed.status_code, status.HTTP_200_OK)
        self.assertTrue(feed["Content-Type"].startswith("text/calendar"))
        self.assertIn("SUMMARY:Release planning", feed.content.decode())

        self.client.force_authenticate(self.outside)
        hidden_token = self.client.post(f"/api/v1/organizations/{self.organization_id}/calendar/feed-token/", {}, format="json")
        empty_feed = self.client.get(hidden_token.data["url"].replace("http://testserver", ""))
        self.assertEqual(empty_feed.status_code, status.HTTP_200_OK)
        self.assertNotIn("SUMMARY:Release planning", empty_feed.content.decode())

        self.client.force_authenticate(self.employee)
        self.client.delete(f"/api/v1/organizations/{self.organization_id}/calendar/feed-token/")
        self.assertEqual(self.client.get(token_response.data["url"].replace("http://testserver", "")).status_code, status.HTTP_404_NOT_FOUND)

    def test_google_calendar_connection_is_user_scoped_and_oauth_configuration_is_required(self):
        self.client.force_authenticate(self.employee)
        connection_url = f"/api/v1/organizations/{self.organization_id}/calendar/google/connection/"
        self.assertEqual(self.client.get(connection_url).data, {"connected": False})
        self.assertEqual(self.client.post(connection_url, {}, format="json").status_code, status.HTTP_400_BAD_REQUEST)

        with override_settings(
            GOOGLE_CALENDAR_CLIENT_ID="client-id",
            GOOGLE_CALENDAR_CLIENT_SECRET="client-secret",
            GOOGLE_CALENDAR_REDIRECT_URI="https://worksphere.example/api/v1/calendar/google/callback/",
        ):
            response = self.client.post(connection_url, {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access_type=offline", response.data["authorization_url"])
        self.assertIn("calendar.events", response.data["authorization_url"])

    @override_settings(
        DOCUMENT_ENCRYPTION_KEYS=["MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="],
        GOOGLE_CALENDAR_CLIENT_ID="client-id",
        GOOGLE_CALENDAR_CLIENT_SECRET="client-secret",
        GOOGLE_CALENDAR_REDIRECT_URI="https://worksphere.example/api/v1/calendar/google/callback/",
    )
    def test_google_oauth_callback_encrypts_refresh_token_at_rest(self):
        from unittest.mock import patch
        from cryptography.fernet import Fernet, MultiFernet
        from django.core import signing
        from team_calendar.google_calendar import complete_authorization
        from team_calendar.models import GoogleCalendarConnection

        state = signing.dumps({"organization": str(self.organization_id), "user": str(self.employee.id)}, salt="team-calendar.google-oauth")
        with patch("team_calendar.google_calendar._request_json", return_value={"refresh_token": "test-refresh-token"}):
            connection = complete_authorization(code="auth-code", state=state)

        key = settings.DOCUMENT_ENCRYPTION_KEYS[0].encode("ascii")
        plaintext = MultiFernet([Fernet(key)]).decrypt(bytes(connection.refresh_token_encrypted))
        self.assertEqual(plaintext, b"test-refresh-token")
        self.assertEqual(GoogleCalendarConnection.objects.filter(organization_id=self.organization_id, user=self.employee).count(), 1)

    @override_settings(DOCUMENT_ENCRYPTION_KEYS=["MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="])
    def test_google_sync_creates_then_updates_visible_team_events(self):
        from unittest.mock import patch
        from cryptography.fernet import Fernet
        from team_calendar.google_calendar import sync_google_calendar
        from team_calendar.models import GoogleCalendarConnection

        event = self.client.post(self.base, self.event_payload(), format="json")
        self.assertEqual(event.status_code, status.HTTP_201_CREATED)
        key = settings.DOCUMENT_ENCRYPTION_KEYS[0].encode("ascii")
        connection = GoogleCalendarConnection.objects.create(
            organization_id=self.organization_id,
            user=self.employee,
            refresh_token_encrypted=Fernet(key).encrypt(b"test-refresh-token"),
        )
        with patch("team_calendar.google_calendar._access_token", return_value="test-access-token"), patch(
            "team_calendar.google_calendar._request_json", return_value={"id": "google-event-1"}
        ):
            first = sync_google_calendar(connection=connection)
        self.assertEqual(first, {"created": 1, "updated": 0, "deleted": 0})

        with patch("team_calendar.google_calendar._access_token", return_value="test-access-token"), patch(
            "team_calendar.google_calendar._request_json", return_value={"id": "google-event-1"}
        ) as request:
            second = sync_google_calendar(connection=connection)
        self.assertEqual(second, {"created": 0, "updated": 1, "deleted": 0})
        self.assertEqual(request.call_args.kwargs["method"], "PATCH")
