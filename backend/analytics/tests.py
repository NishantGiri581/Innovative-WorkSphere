from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from tasks.models import Task


class ManagerAnalyticsApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.manager_user = users.objects.create_user(email="analytics-manager@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.manager_user)
        organization_response = self.client.post(
            reverse("organization-list"), {"name": "Analytics Org", "timezone": "UTC"}, format="json"
        )
        self.organization_id = organization_response.data["id"]
        self.membership = OrganizationMembership.objects.get(organization_id=self.organization_id, user=self.manager_user)
        self.membership.role = OrganizationMembership.Role.MANAGER
        self.membership.save(update_fields=["role"])
        self.manager = Employee.objects.create(
            organization_id=self.organization_id, user=self.manager_user, employee_code="MGR-ANALYTICS"
        )
        team = Team.objects.create(organization_id=self.organization_id, name="Managed team", manager=self.manager)
        self.employee_user = users.objects.create_user(email="team-employee@example.com", password="Valid-passphrase-741!")
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=self.employee_user, role=OrganizationMembership.Role.EMPLOYEE
        )
        self.employee = Employee.objects.create(
            organization_id=self.organization_id, user=self.employee_user, employee_code="TEAM-1"
        )
        TeamMembership.objects.create(team=team, employee=self.employee)
        self.outsider_user = users.objects.create_user(email="outside@example.com", password="Valid-passphrase-742!")
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=self.outsider_user, role=OrganizationMembership.Role.EMPLOYEE
        )
        self.outsider = Employee.objects.create(
            organization_id=self.organization_id, user=self.outsider_user, employee_code="OUT-1"
        )
        self.client.force_authenticate(self.manager_user)

    def test_manager_report_uses_real_data_and_only_managed_team_scope(self):
        included = Task.objects.create(
            organization_id=self.organization_id, title="Managed task", assigned_to=self.employee, created_by=self.manager_user
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Private task", assigned_to=self.outsider, created_by=self.manager_user
        )
        self.assertEqual(included.status, Task.Status.ASSIGNED)

        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/")

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["people_count"], 1)
        self.assertEqual(response.data["task_counts"]["ASSIGNED"], 1)
        self.assertFalse({"active_sessions", "completed_session_seconds"} & response.data.keys())
        self.assertFalse({"application_seconds", "idle_seconds", "application_categories"} & response.data.keys())

    def test_employee_summary_is_limited_to_their_own_records(self):
        self.client.force_authenticate(self.employee_user)

        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["people_count"], 1)

    def test_report_period_filters_tasks_and_returns_daily_trend(self):
        recent = Task.objects.create(
            organization_id=self.organization_id, title="Recent task", assigned_to=self.employee, created_by=self.manager_user
        )
        older = Task.objects.create(
            organization_id=self.organization_id, title="Older task", assigned_to=self.employee, created_by=self.manager_user
        )
        Task.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(days=40))

        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/?period_days=7")

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["period_days"], 7)
        self.assertEqual(response.data["total_tasks"], 1)
        self.assertEqual(response.data["task_counts"][Task.Status.ASSIGNED], 1)
        self.assertEqual(sum(day["count"] for day in response.data["daily_task_counts"]), 1)
        self.assertEqual(response.data["daily_task_counts"][-1]["date"], timezone.localdate().isoformat())

    def test_report_rejects_unsupported_period(self):
        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/?period_days=14")

        self.assertEqual(response.status_code, 400)
