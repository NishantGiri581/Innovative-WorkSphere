from rest_framework import status
from rest_framework.test import APITestCase
from django.test import override_settings


class HealthEndpointTests(APITestCase):
    def test_deployment_readiness_endpoint_is_public_and_confirms_database_access(self):
        response = self.client.get("/api/v1/health/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"status": "ok"})


class ScheduledWorkEndpointTests(APITestCase):
    @override_settings(CRON_SECRET="cron-test-secret")
    def test_scheduled_work_requires_the_bearer_secret(self):
        response = self.client.get("/api/v1/internal/scheduled-work/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @override_settings(CRON_SECRET="cron-test-secret")
    def test_scheduled_work_runs_configured_idempotent_jobs(self):
        from unittest.mock import patch

        with (
            patch("automation.services.run_due_deadline_rules", return_value=2),
            patch("automation.services.dispatch_pending_automation_emails", return_value=5),
            patch("helpdesk.management.commands.dispatch_helpdesk_sla_reminders.dispatch_due_helpdesk_sla_reminders", return_value=3),
            patch("helpdesk.retention.prune_expired_helpdesk_attachments", return_value=1),
            patch("notifications.outbox.dispatch_pending_notifications", return_value=4),
        ):
            response = self.client.get(
                "/api/v1/internal/scheduled-work/",
                HTTP_AUTHORIZATION="Bearer cron-test-secret",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["jobs"], {
            "deadline_rules": 2,
            "automation_emails": 5,
            "helpdesk_reminders": 3,
            "helpdesk_attachments_pruned": 1,
            "notification_deliveries": 4,
        })
