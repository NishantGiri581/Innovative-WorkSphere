from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership


class AssetApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="asset-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="asset-manager@example.com", password="Valid-passphrase-743!")
        self.employee_user = users.objects.create_user(email="asset-employee@example.com", password="Valid-passphrase-743!")
        self.other_user = users.objects.create_user(email="asset-other@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        response = self.client.post(reverse("organization-list"), {"name": "Assets Org", "timezone": "UTC"}, format="json")
        self.organization_id = response.data["id"]
        for user, role in ((self.manager, OrganizationMembership.Role.MANAGER), (self.employee_user, OrganizationMembership.Role.EMPLOYEE), (self.other_user, OrganizationMembership.Role.EMPLOYEE)):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="AM-1")
        self.employee = Employee.objects.create(organization_id=self.organization_id, user=self.employee_user, employee_code="AE-1")
        self.other = Employee.objects.create(organization_id=self.organization_id, user=self.other_user, employee_code="AE-2")
        self.team = Team.objects.create(organization_id=self.organization_id, name="Operations", manager=self.manager_profile)
        TeamMembership.objects.create(team=self.team, employee=self.employee)
        self.base = f"/api/v1/organizations/{self.organization_id}/assets/"
        self.client.force_authenticate(self.manager)

    def payload(self, **overrides):
        return {"asset_code": "LAP-01", "name": "Work laptop", "category": "Computer", "serial_number": "SER-PRIVATE-001", "team_id": str(self.team.id), **overrides}

    def test_manager_registers_team_asset_and_employee_sees_only_assigned_assets(self):
        created = self.client.post(self.base, self.payload(employee_id=str(self.employee.id)), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["status"], "ASSIGNED")

        self.client.force_authenticate(self.employee_user)
        visible = self.client.get(self.base)
        self.assertEqual(visible.status_code, status.HTTP_200_OK)
        self.assertEqual([asset["asset_code"] for asset in visible.data["results"]], ["LAP-01"])
        denied = self.client.post(self.base, self.payload(asset_code="LAP-02"), format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_duplicate_asset_code_and_cross_team_assignment_are_rejected(self):
        first = self.client.post(self.base, self.payload(), format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, getattr(first, "data", None))
        duplicate = self.client.post(self.base, self.payload(name="Second laptop"), format="json")
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST)

        unassigned_team = Team.objects.create(organization_id=self.organization_id, name="Other team")
        outside_response = self.client.post(
            self.base, self.payload(asset_code="LAP-03", team_id=str(unassigned_team.id), employee_id=str(self.other.id)), format="json"
        )
        self.assertIn(outside_response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_400_BAD_REQUEST))

    def test_asset_audit_does_not_copy_serial_number(self):
        response = self.client.post(self.base, self.payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, getattr(response, "data", None))
        event = AuditEvent.objects.get(organization_id=self.organization_id, action="asset.created")
        self.assertNotIn("serial_number", event.metadata)
        self.assertNotIn("SER-PRIVATE-001", str(event.metadata))
