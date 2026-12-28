from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from notifications.models import Notification
from organizations.models import Organization, OrganizationMembership
from people.models import Employee, Team, TeamMembership
from tasks.models import Task, TaskTransition


class DeadlineAutomationCommandTests(TestCase):
    def test_one_shot_command_runs_a_deadline_scan(self):
        from io import StringIO
        from unittest.mock import patch

        output = StringIO()
        with (
            patch("automation.management.commands.run_task_deadline_automation.run_due_deadline_rules", return_value=2) as scan,
            patch("automation.management.commands.run_task_deadline_automation.dispatch_pending_automation_emails", return_value=1),
        ):
            call_command("run_task_deadline_automation", stdout=output)

        scan.assert_called_once_with()
        self.assertIn("Created 2 task deadline automation execution(s); sent 1 automation email(s).", output.getvalue())

    def test_command_rejects_a_negative_poll_interval(self):
        with self.assertRaises(CommandError):
            call_command("run_task_deadline_automation", poll_interval=-1)


class TaskAutomationApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.manager = user_model.objects.create_user(
            email="automation-manager@example.test", password="Valid-passphrase-123!"
        )
        self.employee = user_model.objects.create_user(
            email="automation-employee@example.test", password="Valid-passphrase-123!"
        )
        self.org = Organization.objects.create(name="Automation Org", slug="automation-org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.org, user=self.manager, role=OrganizationMembership.Role.MANAGER
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.employee, role=OrganizationMembership.Role.EMPLOYEE
        )
        self.manager_profile = Employee.objects.create(
            organization=self.org, user=self.manager, employee_code="M-1"
        )
        self.employee_profile = Employee.objects.create(
            organization=self.org, user=self.employee, employee_code="E-1"
        )
        self.team = Team.objects.create(
            organization=self.org, name="Delivery", manager=self.manager_profile
        )
        TeamMembership.objects.create(team=self.team, employee=self.employee_profile)
        self.task = Task.objects.create(
            organization=self.org, title="Ship the release", assigned_to=self.employee_profile,
            created_by=self.manager, status=Task.Status.IN_PROGRESS,
        )
        self.rules_url = reverse("automation-rule-list", args=[self.org.id])
        self.executions_url = reverse("automation-execution-list", args=[self.org.id])
        self.client = APIClient()

    def create_rule(self, **overrides):
        payload = {
            "name": "Submission update",
            "team_id": str(self.team.id),
            "trigger": "TASK_SUBMITTED",
            "recipient": "EMPLOYEE",
            "message": "Your submission is ready for manager review.",
            "is_enabled": True,
        }
        payload.update(overrides)
        self.client.force_authenticate(self.manager)
        response = self.client.post(self.rules_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data

    def test_manager_can_create_a_team_scoped_task_notification_rule(self):
        rule = self.create_rule()

        self.assertEqual(rule["trigger"], "TASK_SUBMITTED")
        self.assertEqual(rule["recipient"], "EMPLOYEE")
        self.assertEqual(str(rule["team_id"]), str(self.team.id))
        self.assertTrue(rule["is_enabled"])

    def test_employee_cannot_read_or_manage_automation_rules(self):
        self.client.force_authenticate(self.employee)

        response = self.client.get(self.rules_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_manager_can_create_a_rule_for_any_organization_team(self):
        other_manager = get_user_model().objects.create_user(
            email="other-manager@example.test", password="Valid-passphrase-123!"
        )
        other_profile = Employee.objects.create(
            organization=self.org, user=other_manager, employee_code="M-2"
        )
        other_team = Team.objects.create(
            organization=self.org, name="Other", manager=other_profile
        )

        self.client.force_authenticate(self.manager)
        response = self.client.post(
            self.rules_url,
            {"name": "Foreign team", "team_id": str(other_team.id), "trigger": "TASK_SUBMITTED",
             "recipient": "EMPLOYEE", "message": "Submitted."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(str(response.data["team_id"]), str(other_team.id))

    def test_rule_rejects_unsupported_triggers_and_nonmembers_cannot_read_it(self):
        self.client.force_authenticate(self.manager)
        invalid = self.client.post(
            self.rules_url,
            {"name": "Unsupported", "team_id": str(self.team.id), "trigger": "EMPLOYEE_INVITED",
             "recipient": "EMPLOYEE", "message": "Overdue."},
            format="json",
        )
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)

        outsider = get_user_model().objects.create_user(
            email="outsider@example.test", password="Valid-passphrase-123!"
        )
        self.client.force_authenticate(outsider)
        self.assertEqual(self.client.get(self.rules_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_task_submission_executes_matching_rule_once(self):
        self.create_rule()
        self.client.force_authenticate(self.employee)

        response = self.client.post(
            reverse("task-submit", args=[self.org.id, self.task.id]),
            {"evidence": "Release checklist completed."}, format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        from automation.models import AutomationExecution

        execution = AutomationExecution.objects.get(rule__name="Submission update")
        notification = Notification.objects.get(event_key__startswith=f"automation:{execution.rule_id}:{execution.source_event_key}:")
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)
        self.assertEqual(notification.recipient, self.employee)
        self.assertEqual(notification.body, "Ship the release — Your submission is ready for manager review.")
        self.assertEqual(AutomationExecution.objects.filter(rule=execution.rule).count(), 1)
        from automation.services import execute_task_event
        from automation.models import AutomationRule

        execute_task_event(
            task=self.task, trigger=AutomationRule.Trigger.TASK_SUBMITTED,
            source_event_key=execution.source_event_key,
        )
        self.assertEqual(Notification.objects.filter(event_key__startswith=f"automation:{execution.rule_id}:").count(), 1)

    def test_task_assignment_executes_a_configured_employee_notification_rule(self):
        self.create_rule(trigger="TASK_ASSIGNED")
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            reverse("task-list", args=[self.org.id]),
            {"title": "Prepare the demo", "assigned_to_id": str(self.employee_profile.id), "priority": "HIGH"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        from automation.models import AutomationExecution

        execution = AutomationExecution.objects.get(rule__name="Submission update")
        self.assertEqual(str(execution.task_id), response.data["id"])
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)

    def test_starting_a_task_executes_configured_manager_notification_rule(self):
        from automation.models import AutomationExecution

        self.create_rule(
            name="Work started update", trigger="TASK_STARTED", recipient="MANAGER",
            message="The employee started this task.",
        )
        self.task.status = Task.Status.ACCEPTED
        self.task.save(update_fields=("status",))
        self.client.force_authenticate(self.employee)

        response = self.client.post(
            reverse("task-start", args=[self.org.id, self.task.id]), {}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        execution = AutomationExecution.objects.get(rule__name="Work started update")
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)
        self.assertEqual(execution.recipient_count, 1)
        notice = Notification.objects.get(event_key__startswith=f"automation:{execution.rule_id}:")
        self.assertEqual(notice.recipient, self.manager)

    def test_leave_event_uses_idempotent_resource_automation(self):
        from automation.models import AutomationExecution, AutomationRule
        from automation.services import execute_resource_event

        self.create_rule(name="Leave request update", trigger="LEAVE_REQUESTED")
        event_key = "leave-requested:leave-123"
        for _ in range(2):
            execute_resource_event(
                organization=self.org,
                trigger=AutomationRule.Trigger.LEAVE_REQUESTED,
                source_event_key=event_key,
                event_label="Leave requested: Annual leave (2026-12-28 to 2026-12-29)",
                employee=self.employee_profile,
            )

        execution = AutomationExecution.objects.get(rule__name="Leave request update")
        notification = Notification.objects.get(kind=Notification.Kind.WORKFLOW)
        self.assertIsNone(execution.task_id)
        self.assertEqual(execution.employee, self.employee_profile)
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)
        self.assertEqual(notification.recipient, self.employee)
        self.assertEqual(AutomationExecution.objects.filter(rule=execution.rule).count(), 1)

    def test_resource_event_can_notify_responsible_manager(self):
        from automation.models import AutomationExecution
        from automation.services import execute_resource_event

        self.create_rule(name="Asset assigned update", trigger="ASSET_ASSIGNED", recipient="MANAGER")
        execute_resource_event(
            organization=self.org,
            trigger="ASSET_ASSIGNED",
            source_event_key="asset-assigned:asset-1",
            event_label="Asset assigned: Laptop",
            employee=self.employee_profile,
            team=self.team,
        )

        execution = AutomationExecution.objects.get(rule__name="Asset assigned update")
        notification = Notification.objects.get(kind=Notification.Kind.WORKFLOW)
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)
        self.assertEqual(execution.recipient_count, 1)
        self.assertEqual(notification.recipient, self.manager)

    def test_email_action_queues_delivery_and_dispatches_with_configured_backend(self):
        from django.core import mail
        from automation.models import AutomationEmailDelivery
        from automation.services import dispatch_pending_automation_emails, execute_resource_event
        from automation.models import AutomationRule

        self.create_rule(name="Leave email", trigger="LEAVE_REQUESTED", action="EMAIL")
        execute_resource_event(
            organization=self.org,
            trigger=AutomationRule.Trigger.LEAVE_REQUESTED,
            source_event_key="leave-requested:email-123",
            event_label="Leave requested: Annual leave",
            employee=self.employee_profile,
        )
        delivery = AutomationEmailDelivery.objects.get(execution__rule__name="Leave email")
        self.assertEqual(delivery.status, AutomationEmailDelivery.Status.PENDING)
        self.assertFalse(Notification.objects.filter(kind=Notification.Kind.WORKFLOW).exists())

        with self.settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", DEFAULT_FROM_EMAIL="accounts@example.test"):
            self.assertEqual(dispatch_pending_automation_emails(), 1)

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AutomationEmailDelivery.Status.SENT)
        self.assertEqual(mail.outbox[-1].to, [self.employee.email])
        self.assertIn("Leave requested: Annual leave", mail.outbox[-1].body)

    def test_email_delivery_does_not_report_console_backend_as_sent(self):
        from automation.models import AutomationEmailDelivery, AutomationRule
        from automation.services import dispatch_pending_automation_emails, execute_resource_event

        self.create_rule(name="Leave email", trigger="LEAVE_REQUESTED", action="EMAIL")
        execute_resource_event(
            organization=self.org,
            trigger=AutomationRule.Trigger.LEAVE_REQUESTED,
            source_event_key="leave-requested:no-email-123",
            event_label="Leave requested: Annual leave",
            employee=self.employee_profile,
        )
        with self.settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"):
            self.assertEqual(dispatch_pending_automation_emails(), 0)

        delivery = AutomationEmailDelivery.objects.get(execution__rule__name="Leave email")
        self.assertEqual(delivery.status, AutomationEmailDelivery.Status.FAILED)
        self.assertIn("not configured", delivery.last_error)

    def test_disabled_rule_is_not_executed(self):
        self.create_rule(is_enabled=False)
        self.client.force_authenticate(self.employee)
        response = self.client.post(
            reverse("task-submit", args=[self.org.id, self.task.id]),
            {"evidence": "Release checklist completed."}, format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        from automation.models import AutomationExecution

        self.assertFalse(AutomationExecution.objects.exists())

    def test_team_rule_does_not_run_for_an_employee_outside_that_team(self):
        from automation.models import AutomationRule
        from automation.services import execute_task_event

        rule_data = self.create_rule()
        outsider = get_user_model().objects.create_user(
            email="outside-team@example.test", password="Valid-passphrase-123!"
        )
        outsider_profile = Employee.objects.create(
            organization=self.org, user=outsider, employee_code="E-2"
        )
        task = Task.objects.create(
            organization=self.org, title="Outside team task", assigned_to=outsider_profile,
            created_by=self.manager, status=Task.Status.IN_PROGRESS,
        )

        executed = execute_task_event(
            task=task, trigger=AutomationRule.Trigger.TASK_SUBMITTED, source_event_key="event-outside"
        )

        self.assertEqual(executed, [])
        self.assertEqual(rule_data["team_id"], str(self.team.id))

    def test_execution_history_is_visible_only_to_management(self):
        self.create_rule()
        self.client.force_authenticate(self.employee)
        self.client.post(
            reverse("task-submit", args=[self.org.id, self.task.id]),
            {"evidence": "Release checklist completed."}, format="json",
        )
        self.client.force_authenticate(self.manager)

        manager_response = self.client.get(self.executions_url)
        self.client.force_authenticate(self.employee)
        employee_response = self.client.get(self.executions_url)

        self.assertEqual(manager_response.status_code, status.HTTP_200_OK)
        self.assertEqual(manager_response.data["count"], 1)
        self.assertEqual(employee_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_failed_execution_can_be_retried_from_management_api(self):
        from unittest.mock import patch

        from automation.models import AutomationExecution

        self.create_rule()
        self.client.force_authenticate(self.employee)
        with patch("automation.services.create_notification", side_effect=RuntimeError("temporary failure")):
            response = self.client.post(
                reverse("task-submit", args=[self.org.id, self.task.id]),
                {"evidence": "Release checklist completed."}, format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        execution = AutomationExecution.objects.get()
        self.assertEqual(execution.status, AutomationExecution.Status.FAILED)
        self.client.force_authenticate(self.manager)
        retried = self.client.post(
            reverse("automation-execution-retry", args=[self.org.id, execution.id]), {}, format="json"
        )

        self.assertEqual(retried.status_code, status.HTTP_200_OK, retried.data)
        execution.refresh_from_db()
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)
        self.assertEqual(execution.attempts, 2)

    def test_archiving_rule_keeps_its_execution_history(self):
        from automation.models import AutomationExecution, AutomationRule

        rule = self.create_rule()
        self.client.force_authenticate(self.employee)
        self.client.post(
            reverse("task-submit", args=[self.org.id, self.task.id]),
            {"evidence": "Release checklist completed."}, format="json",
        )
        self.client.force_authenticate(self.manager)

        response = self.client.delete(reverse("automation-rule-detail", args=[self.org.id, rule["id"]]))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(AutomationExecution.objects.filter(rule_id=rule["id"], status="SUCCEEDED").exists())
        self.assertTrue(AutomationRule.objects.get(id=rule["id"]).is_archived)
        self.assertEqual(self.client.get(self.rules_url).data["count"], 0)

    def test_deadline_approaching_rule_runs_once_inside_configured_lead_window(self):
        from datetime import timedelta

        from automation.models import AutomationExecution
        from automation.services import run_due_deadline_rules

        self.create_rule(trigger="TASK_DEADLINE_APPROACHING", lead_time_hours=6)
        now = timezone.now()
        self.task.deadline = now + timedelta(hours=5)
        self.task.save(update_fields=("deadline",))

        run_due_deadline_rules(now=now)
        run_due_deadline_rules(now=now + timedelta(minutes=5))

        execution = AutomationExecution.objects.get()
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)
        self.assertEqual(execution.recipient_count, 1)
        self.assertEqual(AutomationExecution.objects.count(), 1)

    def test_overdue_rule_repeats_once_per_configured_interval_and_ignores_closed_tasks(self):
        from datetime import timedelta

        from automation.models import AutomationExecution
        from automation.services import run_due_deadline_rules

        self.create_rule(trigger="TASK_OVERDUE", repeat_every_hours=4)
        now = timezone.now()
        self.task.deadline = now - timedelta(hours=9)
        self.task.save(update_fields=("deadline",))

        run_due_deadline_rules(now=now)
        run_due_deadline_rules(now=now + timedelta(hours=1))
        self.assertEqual(AutomationExecution.objects.count(), 1)

        run_due_deadline_rules(now=now + timedelta(hours=3))
        self.assertEqual(AutomationExecution.objects.count(), 2)
        self.task.status = Task.Status.APPROVED
        self.task.save(update_fields=("status",))
        run_due_deadline_rules(now=now + timedelta(hours=7))
        self.assertEqual(AutomationExecution.objects.count(), 2)

    def test_deadline_rule_rejects_out_of_range_cadence(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            self.rules_url,
            {"name": "Too frequent", "team_id": str(self.team.id),
             "trigger": "TASK_OVERDUE", "recipient": "EMPLOYEE", "message": "Due.",
             "repeat_every_hours": 0},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_scheduled_failure_uses_backoff_then_retries_automatically(self):
        from datetime import timedelta
        from unittest.mock import patch

        from automation.models import AutomationExecution
        from automation.services import run_due_deadline_rules

        self.create_rule(trigger="TASK_OVERDUE", repeat_every_hours=24)
        now = timezone.now()
        self.task.deadline = now - timedelta(hours=1)
        self.task.save(update_fields=("deadline",))
        with patch("automation.services.create_notification", side_effect=RuntimeError("temporary")):
            run_due_deadline_rules(now=now)
            run_due_deadline_rules(now=now + timedelta(seconds=30))
        execution = AutomationExecution.objects.get()
        self.assertEqual(execution.status, AutomationExecution.Status.FAILED)
        self.assertEqual(execution.attempts, 1)

        run_due_deadline_rules(now=now + timedelta(seconds=61))
        execution.refresh_from_db()
        self.assertEqual(execution.status, AutomationExecution.Status.SUCCEEDED)
        self.assertEqual(execution.attempts, 2)
