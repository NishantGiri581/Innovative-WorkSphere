from datetime import date, datetime, time, timezone as datetime_timezone

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from attendance.models import AttendanceRecord, ShiftAssignment, ShiftPattern
from people.models import Employee, Team, TeamMembership


class ShiftScheduleApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="shift-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="shift-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="shift-employee@example.com", password="Valid-passphrase-743!")
        self.outside = users.objects.create_user(email="shift-outside@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/v1/organizations/", {"name": "Shift Org", "timezone": "UTC"}, format="json")
        self.organization_id = response.data["id"]
        for user, role in ((self.manager, OrganizationMembership.Role.MANAGER), (self.employee, OrganizationMembership.Role.EMPLOYEE), (self.outside, OrganizationMembership.Role.EMPLOYEE)):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="SM-1")
        self.employee_profile = Employee.objects.create(organization_id=self.organization_id, user=self.employee, employee_code="SE-1")
        self.outside_profile = Employee.objects.create(organization_id=self.organization_id, user=self.outside, employee_code="SE-2")
        team = Team.objects.create(organization_id=self.organization_id, name="Delivery", manager=self.manager_profile)
        TeamMembership.objects.create(team=team, employee=self.employee_profile)
        self.patterns = f"/api/v1/organizations/{self.organization_id}/shift-patterns/"
        self.assignments = f"/api/v1/organizations/{self.organization_id}/shift-assignments/"
        self.payload = {"name": "Early shift", "start_time": "08:30", "end_time": "17:00", "crosses_midnight": False, "break_minutes": 45, "workdays": [0, 1, 2, 3, 4]}

    def test_admin_configures_shift_manager_assigns_and_employee_reads_schedule(self):
        pattern = self.client.post(self.patterns, self.payload, format="json")
        self.assertEqual(pattern.status_code, status.HTTP_201_CREATED, getattr(pattern, "data", None))
        self.client.force_authenticate(self.manager)
        assigned = self.client.post(self.assignments, {"employee_id": str(self.employee_profile.id), "shift_pattern_id": pattern.data["id"], "effective_from": str(date.today())}, format="json")
        self.assertEqual(assigned.status_code, status.HTTP_201_CREATED, getattr(assigned, "data", None))
        self.client.force_authenticate(self.employee)
        listed = self.client.get(self.assignments)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["count"], 1)
        self.assertEqual(listed.data["results"][0]["shift_name"], "Early shift")
        self.assertEqual(listed.data["results"][0]["workdays"], [0, 1, 2, 3, 4])

    def test_employee_cannot_configure_shift_pattern_and_manager_cannot_assign_outside_team(self):
        self.client.force_authenticate(self.employee)
        denied = self.client.post(self.patterns, self.payload, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.admin)
        pattern = self.client.post(self.patterns, self.payload, format="json")
        self.client.force_authenticate(self.manager)
        denied_assignment = self.client.post(self.assignments, {"employee_id": str(self.outside_profile.id), "shift_pattern_id": pattern.data["id"], "effective_from": str(date.today())}, format="json")
        self.assertEqual(denied_assignment.status_code, status.HTTP_400_BAD_REQUEST)

    def test_monthly_reconciliation_includes_scheduled_absence_and_shortfall(self):
        today = date.today()
        previous_day = today.fromordinal(today.toordinal() - 1)
        organization = self.employee_profile.organization
        pattern = ShiftPattern.objects.create(
            organization=organization, name="Reconciliation shift", start_time=time(8), end_time=time(16),
            break_minutes=60, workdays=[previous_day.weekday(), today.weekday()], created_by=self.admin,
        )
        ShiftAssignment.objects.create(
            organization=organization, employee=self.employee_profile, shift_pattern=pattern,
            effective_from=previous_day, assigned_by=self.admin,
        )
        AttendanceRecord.objects.create(
            organization=organization, employee=self.employee_profile,
            started_at=datetime.combine(previous_day, time(9), tzinfo=datetime_timezone.utc),
            ended_at=datetime.combine(previous_day, time(14), tzinfo=datetime_timezone.utc),
        )
        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/attendance/monthly-summary/?month={today:%Y-%m}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, getattr(response, "data", None))
        employee_row = next(row for row in response.data["results"] if row["employee_code"] == "SE-1")
        self.assertEqual(employee_row["scheduled_days"], 2)
        self.assertEqual(employee_row["attended_scheduled_days"], 1)
        self.assertEqual(employee_row["missed_scheduled_days"], 1)
        self.assertEqual(employee_row["shortfall_seconds"], 9 * 60 * 60)
