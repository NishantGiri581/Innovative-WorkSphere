import uuid
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent, AuditRetentionPolicy
from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership


class AuditEventTests(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_user(
            email="admin@audit.test", password="Secure-passphrase-382!"
        )
        self.organization = Organization.objects.create(name="Audit Org", timezone="UTC")

    def test_records_minimal_tenant_and_actor_scoped_event_metadata(self):
        target_id = uuid.uuid4()

        event = record_audit_event(
            organization=self.organization,
            actor=self.actor,
            action="employee.created",
            target_type="Employee",
            target_id=target_id,
            metadata={"status": "ACTIVE"},
        )

        self.assertEqual(event.organization, self.organization)
        self.assertEqual(event.actor, self.actor)
        self.assertEqual(event.action, "employee.created")
        self.assertEqual(event.target_id, str(target_id))
        self.assertEqual(event.metadata, {"status": "ACTIVE"})
        self.assertIsInstance(event.correlation_id, uuid.UUID)

    def test_persisted_audit_event_cannot_be_updated_or_deleted(self):
        event = record_audit_event(
            organization=self.organization,
            actor=self.actor,
            action="employee.created",
            target_type="Employee",
            target_id=uuid.uuid4(),
        )
        event.action = "employee.deleted"

        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_audit_queryset_rejects_bulk_update_and_delete(self):
        event = record_audit_event(
            organization=self.organization,
            actor=self.actor,
            action="employee.created",
            target_type="Employee",
            target_id=uuid.uuid4(),
        )

        with self.assertRaises(ValidationError):
            AuditEvent.objects.filter(pk=event.pk).update(action="employee.deleted")
        with self.assertRaises(ValidationError):
            AuditEvent.objects.filter(pk=event.pk).delete()

    def test_postgresql_guard_rejects_raw_mutation_outside_retention(self):
        if connection.vendor != "postgresql":
            self.skipTest("Database trigger is PostgreSQL-specific.")
        event = record_audit_event(
            organization=self.organization, actor=self.actor, action="employee.created",
            target_type="Employee", target_id=uuid.uuid4(),
        )
        table = connection.ops.quote_name(AuditEvent._meta.db_table)
        for sql in (
            f"UPDATE {table} SET action = 'employee.updated' WHERE id = %s",
            f"DELETE FROM {table} WHERE id = %s",
        ):
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute(sql, [event.id])
        self.assertTrue(AuditEvent.objects.filter(pk=event.pk).exists())


class AuditEventApiTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            email="admin@audit.test", password="Secure-passphrase-382!"
        )
        self.organization = Organization.objects.create(name="Audit Org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.admin,
            role=OrganizationMembership.Role.COMPANY_ADMIN,
        )
        self.manager = get_user_model().objects.create_user(
            email="manager@audit.test", password="Secure-passphrase-382!"
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.manager,
            role=OrganizationMembership.Role.MANAGER,
        )
        self.base_url = f"/api/v1/organizations/{self.organization.id}/audit-events/"

    def test_company_admin_reads_only_current_organization_audit_events(self):
        record_audit_event(
            organization=self.organization,
            actor=self.admin,
            action="employee.created",
            target_type="Employee",
            target_id=uuid.uuid4(),
        )
        self.client.force_authenticate(self.admin)

        response = self.client.get(self.base_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["action"], "employee.created")

    def test_manager_cannot_read_organization_audit_events(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(self.base_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_nonmember_cannot_read_organization_audit_events(self):
        outsider = get_user_model().objects.create_user(
            email="outsider@audit.test", password="Secure-passphrase-382!"
        )
        self.client.force_authenticate(outsider)

        response = self.client.get(self.base_url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class AuditRetentionApiTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            email="retention-admin@audit.test", password="Secure-passphrase-382!"
        )
        self.manager = get_user_model().objects.create_user(
            email="retention-manager@audit.test", password="Secure-passphrase-382!"
        )
        self.organization = Organization.objects.create(name="Retention Org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.admin,
            role=OrganizationMembership.Role.COMPANY_ADMIN,
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.manager,
            role=OrganizationMembership.Role.MANAGER,
        )
        self.url = f"/api/v1/organizations/{self.organization.id}/audit-retention/"

    def test_retention_is_unconfigured_until_admin_sets_policy_and_can_be_disabled(self):
        self.client.force_authenticate(self.admin)
        unset = self.client.get(self.url)
        self.assertEqual(unset.data, {"retention_days": None, "updated_at": None})

        configured = self.client.put(self.url, {"retention_days": 365}, format="json")
        self.assertEqual(configured.status_code, status.HTTP_201_CREATED)
        self.assertEqual(configured.data["retention_days"], 365)
        self.assertEqual(AuditRetentionPolicy.objects.get(organization=self.organization).retention_days, 365)

        disabled = self.client.delete(self.url)
        self.assertEqual(disabled.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(AuditRetentionPolicy.objects.filter(organization=self.organization).exists())
        self.assertTrue(AuditEvent.objects.filter(action="audit.retention_policy_disabled").exists())

    def test_only_company_admin_and_hr_admin_can_configure_retention(self):
        self.client.force_authenticate(self.manager)
        denied = self.client.put(self.url, {"retention_days": 365}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)


class AuditRetentionCommandTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Retention Command Org", timezone="UTC")
        AuditRetentionPolicy.objects.create(
            organization=self.organization,
            retention_days=30,
            updated_by=get_user_model().objects.create_user(
                email="retention-owner@audit.test", password="Secure-passphrase-382!"
            ),
        )
        old_created_at = timezone.now() - timedelta(days=31)
        with patch("django.db.models.fields.timezone.now", return_value=old_created_at):
            event = AuditEvent(
                organization=self.organization,
                actor=None,
                action="task.approved",
                target_type="Task",
                target_id=uuid.uuid4().hex,
            )
            event.save(force_insert=True)
        self.event = event

    def test_retention_command_defaults_to_dry_run(self):
        output = StringIO()

        call_command("prune_audit_events", stdout=output)

        self.assertIn("Would delete 1 event(s)", output.getvalue())
        self.assertTrue(AuditEvent.objects.filter(pk=self.event.pk).exists())

    def test_retention_execution_removes_expired_rows_and_keeps_prune_record(self):
        output = StringIO()

        call_command("prune_audit_events", execute=True, stdout=output)

        self.assertFalse(AuditEvent.objects.filter(pk=self.event.pk).exists())
        prune_event = AuditEvent.objects.get(action="audit.retention_pruned")
        self.assertEqual(prune_event.metadata["deleted_count"], 1)
