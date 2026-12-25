from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership


class ManualAttendanceApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="attendance-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="attendance-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="attendance-employee@example.com", password="Valid-passphrase-743!")
        self.outside = users.objects.create_user(email="attendance-outside@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        response = self.client.post(reverse("organization-list"), {"name": "Attendance Org", "timezone": "UTC"}, format="json")
        self.organization_id = response.data["id"]
        for user, role in (
            (self.manager, OrganizationMembership.Role.MANAGER),
            (self.employee, OrganizationMembership.Role.EMPLOYEE),
            (self.outside, OrganizationMembership.Role.EMPLOYEE),
        ):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="AM-1")
        self.employee_profile = Employee.objects.create(organization_id=self.organization_id, user=self.employee, employee_code="AE-1")
        self.outside_profile = Employee.objects.create(organization_id=self.organization_id, user=self.outside, employee_code="AE-2")
        self.team = Team.objects.create(organization_id=self.organization_id, name="Delivery", manager=self.manager_profile)
        TeamMembership.objects.create(team=self.team, employee=self.employee_profile)
        self.base = f"/api/v1/organizations/{self.organization_id}/attendance/"

    def test_employee_manually_starts_and_ends_attendance_and_sees_only_own_records(self):
        self.client.force_authenticate(self.employee)
        started = self.client.post(f"{self.base}clock-in/", {}, format="json")
        self.assertEqual(started.status_code, status.HTTP_201_CREATED, getattr(started, "data", None))
        self.assertIsNone(started.data["ended_at"])
        self.assertTrue(started.data["is_mine"])

        duplicate = self.client.post(f"{self.base}clock-in/", {}, format="json")
        self.assertEqual(duplicate.status_code, status.HTTP_409_CONFLICT)
        ended = self.client.post(f"{self.base}clock-out/", {}, format="json")
        self.assertEqual(ended.status_code, status.HTTP_200_OK, getattr(ended, "data", None))
        self.assertIsNotNone(ended.data["ended_at"])
        self.assertGreaterEqual(ended.data["duration_seconds"], 0)

        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(len(listed.data["results"]), 1)
        self.assertEqual(listed.data["results"][0]["employee_code"], "AE-1")

    def test_manager_sees_managed_team_attendance_and_can_clock_self_manually(self):
        self.client.force_authenticate(self.employee)
        self.client.post(f"{self.base}clock-in/", {}, format="json")
        self.client.force_authenticate(self.outside)
        self.client.post(f"{self.base}clock-in/", {}, format="json")

        self.client.force_authenticate(self.manager)
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        visible_codes = {item["employee_code"] for item in listed.data["results"]}
        self.assertIn("AE-1", visible_codes)
        self.assertNotIn("AE-2", visible_codes)
        self.assertNotIn("AE-2", visible_codes)

        started = self.client.post(f"{self.base}clock-in/", {}, format="json")
        self.assertEqual(started.status_code, status.HTTP_201_CREATED, getattr(started, "data", None))
        self.assertEqual(started.data["employee_code"], "AM-1")

    def test_clock_out_requires_an_open_manual_attendance_record(self):
        self.client.force_authenticate(self.employee)
        response = self.client.post(f"{self.base}clock-out/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_employee_requests_attendance_correction_and_manager_approval_updates_record(self):
        self.client.force_authenticate(self.employee)
        started = self.client.post(f"{self.base}clock-in/", {}, format="json")
        ended = self.client.post(f"{self.base}clock-out/", {}, format="json")
        requested_start = ended.data["started_at"]
        requested_end = ended.data["ended_at"]
        correction_url = f"/api/v1/organizations/{self.organization_id}/attendance-corrections/"
        correction = self.client.post(correction_url, {
            "attendance_record_id": ended.data["id"],
            "requested_started_at": (timezone.datetime.fromisoformat(requested_start.replace("Z", "+00:00")) - timedelta(minutes=15)).isoformat(),
            "requested_ended_at": (timezone.datetime.fromisoformat(requested_end.replace("Z", "+00:00")) - timedelta(minutes=5)).isoformat(),
            "reason": "I forgot to record the start and end time correctly.",
        }, format="json")
        self.assertEqual(correction.status_code, status.HTTP_201_CREATED, getattr(correction, "data", None))
        self.assertEqual(correction.data["status"], "PENDING")
        self.client.force_authenticate(self.manager)
        approved = self.client.post(f"{correction_url}{correction.data['id']}/approve/", {}, format="json")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, getattr(approved, "data", None))
        self.assertEqual(approved.data["status"], "APPROVED")
        self.assertNotEqual(approved.data["attendance_started_at"], requested_start)

    def test_employee_cannot_request_correction_for_another_employee_attendance(self):
        self.client.force_authenticate(self.outside)
        started = self.client.post(f"{self.base}clock-in/", {}, format="json")
        ended = self.client.post(f"{self.base}clock-out/", {}, format="json")
        self.client.force_authenticate(self.employee)
        correction_url = f"/api/v1/organizations/{self.organization_id}/attendance-corrections/"
        response = self.client.post(correction_url, {"attendance_record_id": started.data["id"], "requested_started_at": started.data["started_at"], "requested_ended_at": ended.data["ended_at"], "reason": "Wrong record"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_manager_monthly_attendance_summary_is_limited_to_managed_team(self):
        self.client.force_authenticate(self.employee)
        self.client.post(f"{self.base}clock-in/", {}, format="json")
        self.client.post(f"{self.base}clock-out/", {}, format="json")
        self.client.force_authenticate(self.outside)
        self.client.post(f"{self.base}clock-in/", {}, format="json")
        self.client.post(f"{self.base}clock-out/", {}, format="json")
        self.client.force_authenticate(self.manager)
        response = self.client.get(f"{self.base}monthly-summary/?month={timezone.now().strftime('%Y-%m')}")
        self.assertEqual(response.status_code, status.HTTP_200_OK, getattr(response, "data", None))
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["employee_code"], "AE-1")
        self.assertEqual(response.data["results"][0]["record_count"], 1)
        self.assertGreaterEqual(response.data["results"][0]["total_seconds"], 0)

    def test_monthly_attendance_summary_rejects_invalid_month(self):
        self.client.force_authenticate(self.employee)
        response = self.client.get(f"{self.base}monthly-summary/?month=2026-13")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
