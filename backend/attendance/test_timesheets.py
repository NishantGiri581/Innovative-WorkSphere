from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from projects.models import Project


class ManualTimesheetApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="timesheet-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="timesheet-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="timesheet-employee@example.com", password="Valid-passphrase-743!")
        self.outside = users.objects.create_user(email="timesheet-outside@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        response = self.client.post(reverse("organization-list"), {"name": "Timesheet Org", "timezone": "UTC"}, format="json")
        self.organization_id = response.data["id"]
        for user, role in ((self.manager, OrganizationMembership.Role.MANAGER), (self.employee, OrganizationMembership.Role.EMPLOYEE), (self.outside, OrganizationMembership.Role.EMPLOYEE)):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="TM-1")
        self.employee_profile = Employee.objects.create(organization_id=self.organization_id, user=self.employee, employee_code="TE-1")
        self.outside_profile = Employee.objects.create(organization_id=self.organization_id, user=self.outside, employee_code="TE-2")
        self.team = Team.objects.create(organization_id=self.organization_id, name="Delivery", manager=self.manager_profile)
        TeamMembership.objects.create(team=self.team, employee=self.employee_profile)
        self.project = Project.objects.create(team=self.team, name="Website", created_by=self.manager)
        self.base = f"/api/v1/organizations/{self.organization_id}/timesheets/"
        self.payload = {"period_start": "2026-12-21", "period_end": "2026-12-27", "entries": [{"work_date": "2026-12-22", "project_id": str(self.project.id), "description": "UI implementation", "duration_minutes": 90, "billable": True}]}

    def test_employee_creates_submits_timesheet_and_manager_approves_then_locked(self):
        self.client.force_authenticate(self.employee)
        created = self.client.post(self.base, self.payload, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["status"], "DRAFT")
        self.assertEqual(created.data["entries"][0]["duration_minutes"], 90)
        submitted = self.client.post(f"{self.base}{created.data['id']}/submit/", {}, format="json")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, getattr(submitted, "data", None))
        self.assertEqual(submitted.data["status"], "SUBMITTED")
        self.client.force_authenticate(self.manager)
        approved = self.client.post(f"{self.base}{created.data['id']}/approve/", {}, format="json")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, getattr(approved, "data", None))
        self.assertEqual(approved.data["status"], "APPROVED")
        self.client.force_authenticate(self.employee)
        locked = self.client.patch(f"{self.base}{created.data['id']}/", {"entries": []}, format="json")
        self.assertEqual(locked.status_code, status.HTTP_409_CONFLICT)

    def test_manager_rejection_allows_employee_correction_and_resubmission(self):
        self.client.force_authenticate(self.employee)
        created = self.client.post(self.base, self.payload, format="json")
        self.client.post(f"{self.base}{created.data['id']}/submit/", {}, format="json")
        self.client.force_authenticate(self.manager)
        rejected = self.client.post(f"{self.base}{created.data['id']}/reject/", {"comment": "Please correct the duration."}, format="json")
        self.assertEqual(rejected.status_code, status.HTTP_200_OK, getattr(rejected, "data", None))
        self.assertEqual(rejected.data["status"], "REJECTED")
        self.assertEqual(rejected.data["review_comment"], "Please correct the duration.")
        self.client.force_authenticate(self.employee)
        corrected = self.client.patch(f"{self.base}{created.data['id']}/", {"entries": [{**self.payload["entries"][0], "duration_minutes": 120}]}, format="json")
        self.assertEqual(corrected.status_code, status.HTTP_200_OK, getattr(corrected, "data", None))
        self.assertEqual(corrected.data["status"], "DRAFT")
        resubmitted = self.client.post(f"{self.base}{created.data['id']}/submit/", {}, format="json")
        self.assertEqual(resubmitted.status_code, status.HTTP_200_OK)
        self.assertEqual(resubmitted.data["status"], "SUBMITTED")

    def test_employee_cannot_view_other_timesheets_or_log_another_teams_project(self):
        self.client.force_authenticate(self.employee)
        self.client.post(self.base, self.payload, format="json")
        self.client.force_authenticate(self.outside)
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["count"], 0)
        other_team = Team.objects.create(organization_id=self.organization_id, name="Other", manager=self.manager_profile)
        other_project = Project.objects.create(team=other_team, name="Private", created_by=self.manager)
        payload = {**self.payload, "entries": [{**self.payload["entries"][0], "project_id": str(other_project.id)}]}
        denied = self.client.post(self.base, payload, format="json")
        self.assertEqual(denied.status_code, status.HTTP_400_BAD_REQUEST)

    def test_timesheet_csv_export_uses_the_same_employee_scope(self):
        self.client.force_authenticate(self.employee)
        self.client.post(self.base, self.payload, format="json")
        response = self.client.get(f"{self.base}export.csv")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn(b"TE-1", response.content)
        self.assertNotIn(b"TE-2", response.content)

    def test_csv_export_neutralizes_spreadsheet_formulas_in_user_text(self):
        payload = {**self.payload, "entries": [{**self.payload["entries"][0], "description": "=HYPERLINK(\"https://example.invalid\")"}]}
        self.client.force_authenticate(self.employee)
        self.client.post(self.base, payload, format="json")
        response = self.client.get(f"{self.base}export.csv")
        self.assertIn(b"'=HYPERLINK", response.content)

    def test_employee_cannot_create_duplicate_timesheet_for_same_period(self):
        self.client.force_authenticate(self.employee)
        created = self.client.post(self.base, self.payload, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        duplicate = self.client.post(self.base, self.payload, format="json")
        self.assertEqual(duplicate.status_code, status.HTTP_409_CONFLICT)
