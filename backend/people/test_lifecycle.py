from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import Organization, OrganizationMembership
from people.models import Employee, EmployeeLifecycleChecklist, EmployeeLifecycleChecklistItem


class EmployeeLifecycleApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="hr-lifecycle@example.com", password="Secure-passphrase-382!")
        self.employee_user = users.objects.create_user(email="offboard-lifecycle@example.com", password="Secure-passphrase-382!")
        self.organization = Organization.objects.create(name="Lifecycle Org", timezone="UTC")
        OrganizationMembership.objects.create(organization=self.organization, user=self.admin, role=OrganizationMembership.Role.HR_ADMIN)
        self.employee_membership = OrganizationMembership.objects.create(
            organization=self.organization, user=self.employee_user, role=OrganizationMembership.Role.EMPLOYEE,
        )
        self.employee = Employee.objects.create(
            organization=self.organization, user=self.employee_user, employee_code="EMP-1001",
        )
        self.client.force_authenticate(self.admin)
        self.base = f"/api/v1/organizations/{self.organization.id}"

    def test_saved_template_is_copied_into_employee_checklist(self):
        template_response = self.client.post(
            f"{self.base}/employee-lifecycle-checklist-templates/",
            {"name": "Standard exit", "kind": "OFFBOARDING", "checklist_titles": ["Return badge", "Transfer work"]},
            format="json",
        )
        self.assertEqual(template_response.status_code, status.HTTP_201_CREATED, template_response.data)
        created = self.client.post(
            f"{self.base}/employee-lifecycle-checklists/",
            {"employee": str(self.employee.id), "kind": "OFFBOARDING", "template": template_response.data["id"]},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertEqual([item["title"] for item in created.data["items"]], ["Return badge", "Transfer work"])

    def test_offboarding_requires_completed_checklist_then_deactivates_access(self):
        checklist = EmployeeLifecycleChecklist.objects.create(
            organization=self.organization, employee=self.employee,
            kind=EmployeeLifecycleChecklist.Kind.OFFBOARDING, created_by=self.admin,
        )
        item = EmployeeLifecycleChecklistItem.objects.create(checklist=checklist, title="Return access badge")
        url = f"{self.base}/employees/{self.employee.id}/offboard/"
        blocked = self.client.post(url, {"checklist_id": str(checklist.id)}, format="json")
        self.assertEqual(blocked.status_code, status.HTTP_400_BAD_REQUEST)

        completed = self.client.patch(
            f"{self.base}/employee-lifecycle-checklists/{checklist.id}/items/{item.id}/",
            {"is_complete": True}, format="json",
        )
        self.assertEqual(completed.status_code, status.HTTP_200_OK)
        response = self.client.post(url, {"checklist_id": str(checklist.id)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], Employee.Status.INACTIVE)
        self.assertIsNotNone(response.data["offboarded_at"])
        self.employee_membership.refresh_from_db()
        self.assertFalse(self.employee_membership.is_active)

    def test_employee_cannot_offboard_an_employee(self):
        self.client.force_authenticate(self.employee_user)
        response = self.client.post(
            f"{self.base}/employees/{self.employee.id}/offboard/", {"checklist_id": "bad"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
