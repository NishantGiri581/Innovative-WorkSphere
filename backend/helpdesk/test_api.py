from django.contrib.auth import get_user_model
from datetime import timedelta
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from organizations.models import OrganizationMembership
from helpdesk.models import HelpdeskSlaPolicy, TicketAttachment
from helpdesk.retention import prune_expired_helpdesk_attachments
from people.models import Employee, Team, TeamMembership


class HelpdeskApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="help-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="help-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="help-employee@example.com", password="Valid-passphrase-743!")
        self.outside = users.objects.create_user(email="help-outside@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        response = self.client.post(reverse("organization-list"), {"name": "Helpdesk Org", "timezone": "UTC"}, format="json")
        self.organization_id = response.data["id"]
        for user, role in (
            (self.manager, OrganizationMembership.Role.MANAGER),
            (self.employee, OrganizationMembership.Role.EMPLOYEE),
            (self.outside, OrganizationMembership.Role.EMPLOYEE),
        ):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="HM-1")
        self.employee_profile = Employee.objects.create(organization_id=self.organization_id, user=self.employee, employee_code="HE-1")
        Employee.objects.create(organization_id=self.organization_id, user=self.outside, employee_code="HE-2")
        team = Team.objects.create(organization_id=self.organization_id, name="Support", manager=self.manager_profile)
        TeamMembership.objects.create(team=team, employee=self.employee_profile)
        self.base = f"/api/v1/organizations/{self.organization_id}/helpdesk/tickets/"

    def create_ticket(self, user, subject, description):
        self.client.force_authenticate(user)
        return self.client.post(self.base, {"subject": subject, "description": description}, format="json")

    def test_employee_creates_and_reads_only_own_tickets(self):
        created = self.create_ticket(self.employee, "Cannot open reports", "Reports page returns an error.")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["status"], "OPEN")
        self.assertTrue(created.data["is_mine"])

        own_list = self.client.get(self.base)
        self.assertEqual(own_list.status_code, status.HTTP_200_OK)
        self.assertEqual([item["subject"] for item in own_list.data["results"]], ["Cannot open reports"])

        self.client.force_authenticate(self.outside)
        self.assertEqual(self.client.get(self.base).data["count"], 0)
        hidden = self.client.get(f"{self.base}{created.data['id']}/")
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_manager_sees_managed_team_tickets_and_changes_status_but_employee_cannot(self):
        managed = self.create_ticket(self.employee, "Access request", "Need access to a team folder.")
        outside = self.create_ticket(self.outside, "Other request", "Private request.")
        self.client.force_authenticate(self.manager)
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual([item["subject"] for item in listed.data["results"]], ["Access request"])

        detail = f"{self.base}{managed.data['id']}/"
        updated = self.client.patch(detail, {"status": "IN_PROGRESS"}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK, getattr(updated, "data", None))
        self.assertEqual(updated.data["status"], "IN_PROGRESS")
        self.assertEqual(self.client.get(f"{self.base}{outside.data['id']}/").status_code, status.HTTP_404_NOT_FOUND)

        self.client.force_authenticate(self.employee)
        denied = self.client.patch(detail, {"status": "RESOLVED"}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_ticket_replies_are_visible_only_to_ticket_audience_and_text_is_not_audited(self):
        created = self.create_ticket(self.employee, "Login problem", "The sign-in page fails.")
        messages = f"{self.base}{created.data['id']}/messages/"
        self.client.force_authenticate(self.manager)
        reply = self.client.post(messages, {"body": "We are checking the account configuration."}, format="json")
        self.assertEqual(reply.status_code, status.HTTP_201_CREATED, getattr(reply, "data", None))

        self.client.force_authenticate(self.employee)
        listed = self.client.get(messages)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["results"][0]["body"], "We are checking the account configuration.")
        self.client.force_authenticate(self.outside)
        self.assertEqual(self.client.get(messages).status_code, status.HTTP_404_NOT_FOUND)
        events = AuditEvent.objects.filter(organization_id=self.organization_id, action="helpdesk.message_added")
        self.assertEqual(events.count(), 1)
        self.assertNotIn("body", events.get().metadata)
        self.assertNotIn("We are checking the account configuration.", str(events.get().metadata))

    def test_admin_configures_sla_and_staff_reply_and_resolution_timestamps_are_recorded(self):
        sla_url = f"/api/v1/organizations/{self.organization_id}/helpdesk/sla/"
        self.client.force_authenticate(self.employee)
        denied = self.client.put(sla_url, {"first_response_hours": 4, "resolution_hours": 24}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.admin)
        policy = self.client.put(sla_url, {"first_response_hours": 4, "resolution_hours": 24}, format="json")
        self.assertEqual(policy.status_code, status.HTTP_200_OK, getattr(policy, "data", None))
        self.assertEqual(policy.data["first_response_hours"], 4)

        created = self.create_ticket(self.employee, "Payroll access", "Need a payroll access review.")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertIsNotNone(created.data["first_response_due_at"])
        self.assertIsNotNone(created.data["resolution_due_at"])
        ticket_url = f"{self.base}{created.data['id']}/"
        self.client.force_authenticate(self.manager)
        replied = self.client.post(f"{ticket_url}messages/", {"body": "We are reviewing the request."}, format="json")
        self.assertEqual(replied.status_code, status.HTTP_201_CREATED, getattr(replied, "data", None))
        self.assertIsNotNone(self.client.get(ticket_url).data["first_responded_at"])
        resolved = self.client.patch(ticket_url, {"status": "RESOLVED"}, format="json")
        self.assertEqual(resolved.status_code, status.HTTP_200_OK, getattr(resolved, "data", None))
        self.assertIsNotNone(resolved.data["resolved_at"])

    def test_ticket_attachment_is_private_and_downloaded_only_by_ticket_audience(self):
        created = self.create_ticket(self.employee, "Screenshot issue", "The form rejects my upload.")
        attachment_url = f"{self.base}{created.data['id']}/attachments/"
        self.client.force_authenticate(self.employee)
        upload = self.client.post(attachment_url, {"file": SimpleUploadedFile("issue.pdf", b"%PDF-1.4 test", content_type="application/pdf")}, format="multipart")
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED, getattr(upload, "data", None))
        self.assertEqual(self.client.get(f"{self.base}{created.data['id']}/").data["attachments"][0]["original_filename"], "issue.pdf")
        download_url = f"{attachment_url}{upload.data['id']}/download/"
        self.client.force_authenticate(self.manager)
        downloaded = self.client.get(download_url)
        self.assertEqual(downloaded.status_code, status.HTTP_200_OK)
        self.assertEqual(b"".join(downloaded.streaming_content), b"%PDF-1.4 test")
        self.client.force_authenticate(self.outside)
        self.assertEqual(self.client.get(download_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_configured_helpdesk_attachment_retention_prunes_expired_only(self):
        created = self.create_ticket(self.employee, "Retention", "Attachment retention test.")
        self.client.force_authenticate(self.employee)
        attachment_url = f"{self.base}{created.data['id']}/attachments/"
        saved = self.client.post(attachment_url, {"file": SimpleUploadedFile("issue.pdf", b"%PDF-1.4 test", content_type="application/pdf")}, format="multipart")
        self.assertEqual(saved.status_code, status.HTTP_201_CREATED, getattr(saved, "data", None))
        self.client.force_authenticate(self.admin)
        sla = f"/api/v1/organizations/{self.organization_id}/helpdesk/sla/"
        policy = self.client.put(sla, {"first_response_hours": 8, "resolution_hours": 48, "attachment_retention_days": 1}, format="json")
        self.assertEqual(policy.status_code, status.HTTP_200_OK, getattr(policy, "data", None))
        TicketAttachment.objects.filter(id=saved.data["id"]).update(created_at=timezone.now() - timedelta(days=2))
        self.assertEqual(prune_expired_helpdesk_attachments(), 1)
        self.assertFalse(TicketAttachment.objects.filter(id=saved.data["id"]).exists())
