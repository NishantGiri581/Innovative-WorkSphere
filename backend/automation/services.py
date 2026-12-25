import uuid
from datetime import timedelta, timezone as datetime_timezone

from django.db import transaction
from django.utils import timezone

from notifications.models import Notification
from notifications.services import create_notification
from organizations.models import OrganizationMembership
from people.models import TeamMembership
from tasks.models import Task
from tasks.services import responsible_manager_ids

from automation.models import AutomationExecution, AutomationRule


OPEN_TASK_STATUSES = (
    Task.Status.ASSIGNED,
    Task.Status.ACCEPTED,
    Task.Status.IN_PROGRESS,
    Task.Status.REJECTED,
)
MAX_AUTOMATION_ATTEMPTS = 8
MAX_RETRY_DELAY = timedelta(hours=1)


def execute_rule_event(*, rule, task, source_event_key, force_retry=False, now=None):
    current = now or timezone.now()
    execution, created = AutomationExecution.objects.get_or_create(
        rule=rule,
        source_event_key=str(source_event_key),
        defaults={
            "task": task,
            "status": AutomationExecution.Status.FAILED,
            "error": "Execution did not finish.",
        },
    )
    if not created and execution.status == AutomationExecution.Status.SUCCEEDED:
        return execution, False
    if not created and execution.status == AutomationExecution.Status.FAILED and not force_retry:
        if execution.attempts >= MAX_AUTOMATION_ATTEMPTS:
            return execution, False
        if execution.finished_at:
            retry_seconds = min(60 * (2 ** max(execution.attempts - 1, 0)), int(MAX_RETRY_DELAY.total_seconds()))
            if current < execution.finished_at + timedelta(seconds=retry_seconds):
                return execution, False

    try:
        with transaction.atomic():
            if rule.recipient == AutomationRule.Recipient.EMPLOYEE:
                recipients = list(OrganizationMembership.objects.filter(
                    organization=task.organization, user_id=task.assigned_to.user_id, is_active=True,
                    role=OrganizationMembership.Role.EMPLOYEE,
                ).values_list("user_id", flat=True))
            else:
                candidates = responsible_manager_ids(task, task.organization)
                recipients = list(OrganizationMembership.objects.filter(
                    organization=task.organization, user_id__in=candidates, is_active=True,
                    role__in=(OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN,
                              OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD),
                ).order_by("user_id").values_list("user_id", flat=True))
            if not recipients:
                raise ValueError("No active automation recipient is available for this task.")
            for recipient_id in recipients:
                create_notification(
                    organization=task.organization,
                    recipient_id=recipient_id,
                    kind=Notification.Kind.TASK_PROGRESS,
                    event_key=f"automation:{rule.id}:{source_event_key}:{recipient_id}",
                    title=f"Automation: {rule.name}",
                    body=f"{task.title} — {rule.message}"[:400],
                )
        execution.status = AutomationExecution.Status.SUCCEEDED
        execution.recipient_count = len(recipients)
        execution.error = ""
        execution.finished_at = timezone.now()
        execution.attempts += 0 if created else 1
        execution.save(update_fields=("status", "recipient_count", "error", "finished_at", "attempts"))
    except Exception as exc:  # Preserve the task transition and make the rule failure visible for retry.
        execution.status = AutomationExecution.Status.FAILED
        execution.error = f"Execution failed ({exc.__class__.__name__})."
        execution.finished_at = timezone.now()
        execution.attempts += 0 if created else 1
        execution.save(update_fields=("status", "error", "finished_at", "attempts"))
    return execution, created


def execute_task_event(*, task, trigger, source_event_key, rule=None, force_retry=False):
    rules = AutomationRule.objects.filter(
        organization=task.organization,
        is_enabled=True,
        is_archived=False,
        trigger=trigger,
    ).select_related("team")
    if rule is not None:
        rules = rules.filter(id=rule.id)

    executed = []
    for matching_rule in rules:
        if matching_rule.team_id and not TeamMembership.objects.filter(
            team_id=matching_rule.team_id, employee=task.assigned_to
        ).exists():
            continue
        execution, _created = execute_rule_event(
            rule=matching_rule, task=task, source_event_key=source_event_key, force_retry=force_retry
        )
        executed.append(execution)
    return executed


def _deadline_event_key(*, rule, task, trigger, bucket):
    deadline_stamp = task.deadline.astimezone(datetime_timezone.utc).isoformat()
    event_name = f"{trigger}:{task.id}:{deadline_stamp}:{bucket}"
    return str(uuid.uuid5(rule.id, event_name))


def run_due_deadline_rules(*, now=None):
    current = now or timezone.now()
    if not timezone.is_aware(current):
        raise ValueError("Deadline automation requires a timezone-aware current time.")

    rules = AutomationRule.objects.filter(
        is_enabled=True,
        is_archived=False,
        trigger__in=(AutomationRule.Trigger.TASK_DEADLINE_APPROACHING, AutomationRule.Trigger.TASK_OVERDUE),
    ).select_related("organization", "team")
    created_count = 0
    for rule in rules:
        tasks = Task.objects.filter(
            organization=rule.organization,
            deadline__isnull=False,
            status__in=OPEN_TASK_STATUSES,
        ).select_related("assigned_to", "assigned_to__user", "organization")
        if rule.team_id:
            tasks = tasks.filter(assigned_to__team_memberships__team_id=rule.team_id).distinct()

        for task in tasks.iterator(chunk_size=200):
            if rule.trigger == AutomationRule.Trigger.TASK_DEADLINE_APPROACHING:
                if not current < task.deadline <= current + timedelta(hours=rule.lead_time_hours):
                    continue
                bucket = "approaching"
            else:
                if task.deadline > current:
                    continue
                elapsed_hours = (current - task.deadline).total_seconds() / 3600
                bucket = str(int(elapsed_hours // rule.repeat_every_hours))
            event_key = _deadline_event_key(
                rule=rule, task=task, trigger=rule.trigger, bucket=bucket
            )
            _execution, created = execute_rule_event(
                rule=rule, task=task, source_event_key=event_key, now=current
            )
            created_count += int(created)
    return created_count


def retry_execution(execution):
    return execute_task_event(
        task=execution.task,
        trigger=execution.rule.trigger,
        source_event_key=execution.source_event_key,
        rule=execution.rule,
        force_retry=True,
    )
