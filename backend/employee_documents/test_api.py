import tempfile

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.core.files.storage import default_storage
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from employee_documents.models import EmployeeDocument
from organizations.models import OrganizationMembership
from people.models import Employee, Team


class EmployeeDocumentApiTests(APITestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.storage_dir = tempfile.TemporaryDirectory()
        cls.settings_override = override_settings(MEDIA_ROOT=cls.storage_dir.name)
        cls.settings_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.settings_override.disable()
        cls.storage_dir.cleanup()
        super().tearDownClass()

    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="documents-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="documents-manager@example.com", password="Valid-passphrase-743!")
        self.employee_user = users.objects.create_user(email="documents-employee@example.com", password="Valid-passphrase-743!")
        self.other_user = users.objects.create_user(email="documents-other@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        organization = self.client.post(reverse("organization-list"), {"name": "Document Org", "timezone": "UTC"}, format="json")
        self.organization_id = organization.data["id"]
        for user, role in (
            (self.manager, OrganizationMembership.Role.MANAGER),
            (self.employee_user, OrganizationMembership.Role.EMPLOYEE),
            (self.other_user, OrganizationMembership.Role.EMPLOYEE),
        ):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="DOC-M")
        self.employee = Employee.objects.create(organization_id=self.organization_id, user=self.employee_user, employee_code="DOC-E1")
        self.other = Employee.objects.create(organization_id=self.organization_id, user=self.other_user, employee_code="DOC-E2")
        Team.objects.create(organization_id=self.organization_id, name="Documents team", manager=self.manager_profile)
        self.base = f"/api/v1/organizations/{self.organization_id}/employee-documents/"
        self.valid_pdf = lambda name="proof.pdf": SimpleUploadedFile(name, b"%PDF-1.7\nprivate employee document", content_type="application/pdf")

    def test_employee_uploads_own_pdf_and_only_owner_can_download_or_delete(self):
        self.client.force_authenticate(self.employee_user)
        created = self.client.post(self.base, {"title": "My certificate", "category": "CERTIFICATION", "file": self.valid_pdf()}, format="multipart")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertTrue(created.data["is_mine"])
        self.assertNotIn("file", created.data)
        download_url = f"{self.base}{created.data['id']}/download/"

        response = self.client.get(download_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        download_event = AuditEvent.objects.get(
            organization_id=self.organization_id,
            action="employee_document.downloaded",
        )
        self.assertEqual(download_event.metadata, {"employee_id": str(self.employee.id)})
        self.assertNotIn("proof.pdf", str(download_event.metadata))

        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.get(download_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.delete(f"{self.base}{created.data['id']}/").status_code, status.HTTP_404_NOT_FOUND)

        self.client.force_authenticate(self.employee_user)
        document = self.client.get(self.base).data["results"][0]
        document_id = document["id"]
        # The file exists before deletion and is removed only after the record deletion commits.
        record = EmployeeDocument.objects.get(id=document_id)
        stored_path = record.file.name
        self.assertTrue(default_storage.exists(stored_path))
        with self.captureOnCommitCallbacks(execute=True):
            deleted = self.client.delete(f"{self.base}{document_id}/")
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(default_storage.exists(stored_path))

    def test_manager_can_list_download_and_upload_employee_documents(self):
        self.client.force_authenticate(self.employee_user)
        created = self.client.post(self.base, {"title": "Private certificate", "category": "CERTIFICATION", "file": self.valid_pdf()}, format="multipart")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.client.force_authenticate(self.manager)
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["count"], 1)
        downloaded = self.client.get(f"{self.base}{created.data['id']}/download/")
        self.assertEqual(downloaded.status_code, status.HTTP_200_OK)
        uploaded = self.client.post(self.base, {
            "employee_id": str(self.employee.id), "title": "Manager upload", "category": "OTHER", "file": self.valid_pdf(),
        }, format="multipart")
        self.assertEqual(uploaded.status_code, status.HTTP_201_CREATED, getattr(uploaded, "data", None))

    def test_hr_can_upload_for_employee_but_employee_cannot_impersonate_another_profile(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post(self.base, {
            "employee_id": str(self.employee.id), "title": "Employment agreement", "category": "CONTRACT", "file": self.valid_pdf("agreement.pdf"),
        }, format="multipart")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["employee_code"], self.employee.employee_code)

        self.client.force_authenticate(self.employee_user)
        denied = self.client.post(self.base, {
            "employee_id": str(self.other.id), "title": "Spoofed", "category": "OTHER", "file": self.valid_pdf(),
        }, format="multipart")
        self.assertEqual(denied.status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_pdf_and_oversized_uploads_are_rejected_without_publishing_private_text_to_audit(self):
        self.client.force_authenticate(self.employee_user)
        invalid = self.client.post(self.base, {
            "title": "Fake PDF", "category": "OTHER", "file": SimpleUploadedFile("fake.pdf", b"not a pdf", content_type="application/pdf"),
        }, format="multipart")
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)
        large = self.client.post(self.base, {
            "title": "Large PDF", "category": "OTHER", "file": SimpleUploadedFile("large.pdf", b"%PDF-1.7\n" + b"x" * (10 * 1024 * 1024), content_type="application/pdf"),
        }, format="multipart")
        self.assertEqual(large.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.force_authenticate(self.admin)
        created = self.client.post(self.base, {
            "employee_id": str(self.employee.id), "title": "Private contract", "category": "CONTRACT", "file": self.valid_pdf("private-contract.pdf"),
        }, format="multipart")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        event = AuditEvent.objects.get(organization_id=self.organization_id, action="employee_document.uploaded")
        self.assertNotIn("title", event.metadata)
        self.assertNotIn("private-contract.pdf", str(event.metadata))
