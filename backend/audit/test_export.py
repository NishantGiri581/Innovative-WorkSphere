import uuid

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership


class AuditEventExportTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="audit-export-admin@example.com", password="Secure-passphrase-382!")
        self.manager = users.objects.create_user(email="audit-export-manager@example.com", password="Secure-passphrase-382!")
        self.organization = Organization.objects.create(name="Audit Export Org", timezone="UTC")
        OrganizationMembership.objects.create(organization=self.organization, user=self.admin, role=OrganizationMembership.Role.COMPANY_ADMIN)
        OrganizationMembership.objects.create(organization=self.organization, user=self.manager, role=OrganizationMembership.Role.MANAGER)
        self.url = f"/api/v1/organizations/{self.organization.id}/audit-events/export/"

    def test_admin_can_export_filtered_audit_events_as_formula_safe_csv(self):
        record_audit_event(
            organization=self.organization, actor=self.admin, action="=HYPERLINK(\"x\")",
            target_type="Employee", target_id=uuid.uuid4(), metadata={"status": "ACTIVE"},
        )
        record_audit_event(
            organization=self.organization, actor=self.admin, action="employee.updated",
            target_type="Employee", target_id=uuid.uuid4(),
        )
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.url, {"action": '=HYPERLINK("x")'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertIn(b"'=HYPERLINK", response.content)
        self.assertNotIn(b"employee.updated", response.content)

    def test_manager_cannot_export_organization_audit_history(self):
        self.client.force_authenticate(self.manager)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
