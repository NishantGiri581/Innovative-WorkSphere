from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from performance.models import PerformanceGoal, PerformanceReview


class PerformanceWorkflowTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="performance-admin@example.com", password="Strong-pass-2026!")
        self.manager = users.objects.create_user(email="performance-manager@example.com", password="Strong-pass-2026!")
        self.employee_user = users.objects.create_user(email="performance-employee@example.com", password="Strong-pass-2026!")
        self.other_user = users.objects.create_user(email="performance-other@example.com", password="Strong-pass-2026!")
        self.client.force_authenticate(self.admin)
        org = self.client.post(reverse("organization-list"), {"name": "Performance Org", "timezone": "UTC"}, format="json")
        self.org_id = org.data["id"]
        for user, role in ((self.manager, OrganizationMembership.Role.MANAGER), (self.employee_user, OrganizationMembership.Role.EMPLOYEE), (self.other_user, OrganizationMembership.Role.EMPLOYEE)):
            OrganizationMembership.objects.create(organization_id=self.org_id, user=user, role=role)
        self.manager_employee = Employee.objects.create(organization_id=self.org_id, user=self.manager, employee_code="PR-M")
        self.employee = Employee.objects.create(organization_id=self.org_id, user=self.employee_user, employee_code="PR-E")
        self.other = Employee.objects.create(organization_id=self.org_id, user=self.other_user, employee_code="PR-O")
        team = Team.objects.create(organization_id=self.org_id, name="Performance team", manager=self.manager_employee)
        TeamMembership.objects.create(team=team, employee=self.employee)
        self.reviews_url = f"/api/v1/organizations/{self.org_id}/performance/reviews/"
        self.goals_url = f"/api/v1/organizations/{self.org_id}/performance/goals/"
        self.review_data = {"employee_id": str(self.employee.id), "period_start": "2026-01-01", "period_end": "2026-06-30", "rating": 4, "summary": "Strong delivery across the review period.", "strengths": "Reliable delivery", "development_areas": "Delegation"}

    def test_manager_creates_shares_and_employee_acknowledges_review(self):
        self.client.force_authenticate(self.manager)
        created = self.client.post(self.reviews_url, self.review_data, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["status"], PerformanceReview.Status.DRAFT)
        action_url = f"{self.reviews_url}{created.data['id']}/actions/"

        self.client.force_authenticate(self.employee_user)
        self.assertEqual(self.client.get(self.reviews_url).data["count"], 0)
        self.assertEqual(self.client.post(action_url, {"action": "acknowledge"}, format="json").status_code, status.HTTP_404_NOT_FOUND)

        self.client.force_authenticate(self.manager)
        shared = self.client.post(action_url, {"action": "share"}, format="json")
        self.assertEqual(shared.status_code, status.HTTP_200_OK, getattr(shared, "data", None))
        self.assertIsNotNone(shared.data["shared_at"])
        self.client.force_authenticate(self.employee_user)
        self.assertEqual(self.client.get(self.reviews_url).data["count"], 1)
        acknowledged = self.client.post(action_url, {"action": "acknowledge"}, format="json")
        self.assertEqual(acknowledged.status_code, status.HTTP_200_OK, getattr(acknowledged, "data", None))
        self.assertEqual(acknowledged.data["status"], PerformanceReview.Status.ACKNOWLEDGED)
        self.assertIsNotNone(acknowledged.data["acknowledged_at"])
        events = AuditEvent.objects.filter(organization_id=self.org_id, action__startswith="performance.review_")
        self.assertEqual(events.count(), 3)
        self.assertNotIn("strengths", str(list(events.values_list("metadata", flat=True))))

    def test_employee_cannot_create_review_and_manager_cannot_review_outside_team(self):
        self.client.force_authenticate(self.employee_user)
        self.assertEqual(self.client.post(self.reviews_url, self.review_data, format="json").status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.manager)
        outside_data = {**self.review_data, "employee_id": str(self.other.id)}
        denied = self.client.post(self.reviews_url, outside_data, format="json")
        self.assertEqual(denied.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_creates_and_updates_own_goal_but_cannot_create_for_another_employee(self):
        self.client.force_authenticate(self.employee_user)
        payload = {"employee_id": str(self.employee.id), "title": "Complete product training", "description": "Finish the approved training path.", "start_date": "2026-01-01", "due_date": "2026-03-31"}
        created = self.client.post(self.goals_url, payload, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        updated = self.client.patch(f"{self.goals_url}{created.data['id']}/", {"progress": 100}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK, getattr(updated, "data", None))
        self.assertEqual(updated.data["status"], PerformanceGoal.Status.COMPLETED)
        outside = self.client.post(self.goals_url, {**payload, "employee_id": str(self.other.id)}, format="json")
        self.assertEqual(outside.status_code, status.HTTP_400_BAD_REQUEST)
        reassigned = self.client.patch(f"{self.goals_url}{created.data['id']}/", {"employee_id": str(self.other.id)}, format="json")
        self.assertEqual(reassigned.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(AuditEvent.objects.filter(organization_id=self.org_id, action="performance.goal_updated").count(), 1)

    def test_goal_and_review_period_validation(self):
        self.client.force_authenticate(self.admin)
        invalid_review = self.client.post(self.reviews_url, {**self.review_data, "period_start": "2026-07-01", "period_end": "2026-06-30"}, format="json")
        self.assertEqual(invalid_review.status_code, status.HTTP_400_BAD_REQUEST)
        invalid_goal = self.client.post(self.goals_url, {"employee_id": str(self.employee.id), "title": "Invalid dates", "start_date": "2026-03-01", "due_date": "2026-02-01"}, format="json")
        self.assertEqual(invalid_goal.status_code, status.HTTP_400_BAD_REQUEST)
