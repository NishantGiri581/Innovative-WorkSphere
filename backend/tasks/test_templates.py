from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from tasks.models import Task


class TaskTemplateApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.manager = users.objects.create_user(email="template-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="template-employee@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.manager)
        response = self.client.post(reverse("organization-list"), {"name": "Template Org", "timezone": "UTC"}, format="json")
        self.organization_id = response.data["id"]
        owner_membership = OrganizationMembership.objects.get(organization_id=self.organization_id, user=self.manager)
        owner_membership.role = OrganizationMembership.Role.MANAGER
        owner_membership.save(update_fields=["role"])
        OrganizationMembership.objects.create(organization_id=self.organization_id, user=self.employee, role="EMPLOYEE")
        self.manager_employee = Employee.objects.create(
            organization_id=self.organization_id, user=self.manager, employee_code="TM-1"
        )
        self.employee_profile = Employee.objects.create(
            organization_id=self.organization_id, user=self.employee, employee_code="TE-1"
        )
        self.team = Team.objects.create(
            organization_id=self.organization_id, name="Delivery", manager=self.manager_employee
        )
        TeamMembership.objects.create(team=self.team, employee=self.employee_profile)
        self.base = f"/api/v1/organizations/{self.organization_id}/task-templates/"

    def test_manager_creates_team_scoped_template_and_assigns_task_from_it(self):
        created = self.client.post(self.base, {
            "name": "Release checklist",
            "team_id": str(self.team.id),
            "title": "Prepare release",
            "description": "Complete the release steps.",
            "priority": "HIGH",
            "estimated_hours": "2.50",
            "approval_required": True,
            "checklist_titles": ["Run tests", "Confirm deployment"],
        }, format="json")

        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual([item["title"] for item in created.data["checklist_items"]], ["Run tests", "Confirm deployment"])
        template_id = created.data["id"]
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["results"][0]["name"], "Release checklist")

        assigned = self.client.post(f"/api/v1/organizations/{self.organization_id}/tasks/", {
            "template_id": template_id,
            "assigned_to_id": str(self.employee_profile.id),
        }, format="json")

        self.assertEqual(assigned.status_code, status.HTTP_201_CREATED, getattr(assigned, "data", None))
        self.assertEqual(assigned.data["title"], "Prepare release")
        self.assertEqual(assigned.data["priority"], "HIGH")
        self.assertEqual([item["title"] for item in assigned.data["checklist_items"]], ["Run tests", "Confirm deployment"])
        self.assertEqual(Task.objects.get(id=assigned.data["id"]).estimated_hours, Decimal("2.50"))

        detail = f"{self.base}{template_id}/"
        updated = self.client.patch(detail, {"name": "Release runbook", "checklist_titles": ["Package build"]}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK, getattr(updated, "data", None))
        self.assertEqual([item["title"] for item in updated.data["checklist_items"]], ["Package build"])
        self.assertEqual(list(Task.objects.get(id=assigned.data["id"]).checklist_items.values_list("title", flat=True)), ["Run tests", "Confirm deployment"])
        removed = self.client.delete(detail)
        self.assertEqual(removed.status_code, status.HTTP_204_NO_CONTENT)
        task = Task.objects.get(id=assigned.data["id"])
        self.assertIsNone(task.template_id)

    def test_employee_cannot_manage_or_view_manager_task_templates(self):
        self.client.force_authenticate(self.employee)
        response = self.client.get(self.base)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_manager_can_create_template_for_any_organization_team(self):
        other_team = Team.objects.create(organization_id=self.organization_id, name="Support")
        response = self.client.post(self.base, {
            "name": "Other team's template",
            "team_id": str(other_team.id),
            "title": "Support task",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(str(response.data["team_id"]), str(other_team.id))
