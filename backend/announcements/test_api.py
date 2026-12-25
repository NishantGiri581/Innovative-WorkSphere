from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from organizations.models import OrganizationMembership


class AnnouncementApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="announce-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="announce-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="announce-employee@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        response = self.client.post(reverse("organization-list"), {"name": "Announcements Org", "timezone": "UTC"}, format="json")
        self.organization_id = response.data["id"]
        self.base = f"/api/v1/organizations/{self.organization_id}/announcements/"
        OrganizationMembership.objects.create(organization_id=self.organization_id, user=self.manager, role=OrganizationMembership.Role.MANAGER)
        OrganizationMembership.objects.create(organization_id=self.organization_id, user=self.employee, role=OrganizationMembership.Role.EMPLOYEE)

    def test_management_publishes_and_members_read_announcements(self):
        self.client.force_authenticate(self.employee)
        denied = self.client.post(self.base, {"title": "Team update", "body": "Planning starts Monday."}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.manager)
        created = self.client.post(self.base, {"title": "Team update", "body": "Planning starts Monday."}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["title"], "Team update")

        self.client.force_authenticate(self.employee)
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual([row["body"] for row in listed.data["results"]], ["Planning starts Monday."])

    def test_announcement_audit_does_not_copy_private_body(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(self.base, {"title": "Maintenance", "body": "Service pauses at 18:00."}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, getattr(response, "data", None))
        event = AuditEvent.objects.get(organization_id=self.organization_id, action="announcement.published")
        self.assertNotIn("body", event.metadata)
        self.assertNotIn("Service pauses at 18:00.", str(event.metadata))

    def test_inactive_member_cannot_read_announcements(self):
        membership = OrganizationMembership.objects.get(organization_id=self.organization_id, user=self.employee)
        membership.is_active = False
        membership.save(update_fields=["is_active"])
        self.client.force_authenticate(self.employee)
        response = self.client.get(self.base)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
