import uuid
from datetime import timedelta, timezone as datetime_timezone

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from notifications.models import Notification
from notifications.services import create_notification
from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from tasks.models import Task
from tasks.services import responsible_manager_ids

from automation.models import AutomationEmailDelivery, AutomationExecution, AutomationRule


OPEN_TASK_STATUSES = (
    Task.Status.ASSIGNED,
    Task.Status.ACCEPTED,
    Task.Status.IN_PROGRESS,
    Task.Status.REJECTED,
)
MAX_AUTOMATION_ATTEMPTS = 8
MAX_RETRY_DELAY = timedelta(hours=1)


def execute_rule_event(*, rule, task=None, employee=None, team=None, event_label="", source_event_key, force_retry=False, now=None):
    current = now or timezone.now()
    source_event_key = str(source_event_key)
    if len(source_event_key) > 64:
        source_event_key = str(uuid.uuid5(rule.id, source_event_key))
    execution, created = AutomationExecution.objects.get_or_create(
        rule=rule,
        source_event_key=source_event_key,
        defaults={
            "task": task,
            "employee": employee or (task.assigned_to if task else None),
            "team": team,
            "event_label": event_label or (task.title if task else ""),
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
            organization = task.organization if task else employee.organization
            if rule.recipient == AutomationRule.Recipient.EMPLOYEE:
                target_employee = task.assigned_to if task else employee
                if target_employee is None:
                    raise ValueError("This event has no employee recipient.")
                recipients = list(OrganizationMembership.objects.filter(
                    organization=organization, user_id=target_employee.user_id, is_active=True,
                    role=OrganizationMembership.Role.EMPLOYEE,
                ).values_list("user_id", flat=True))
            else:
                if task:
                    candidates = responsible_manager_ids(task, organization)
                else:
                    team_ids = TeamMembership.objects.filter(employee=employee).values_list("team_id", flat=True)
                    if team:
                        team_ids = [team.id]
                    candidates = set(OrganizationMembership.objects.filter(
                        organization=organization,
                        is_active=True,
                        role__in=(OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN),
                    ).values_list("user_id", flat=True))
                    candidates.update(Team.objects.filter(id__in=team_ids).exclude(manager__user_id__isnull=True).values_list("manager__user_id", flat=True))
                    candidates.update(Team.objects.filter(id__in=team_ids).values_list("team_lead__user_id", flat=True))
                recipients = list(OrganizationMembership.objects.filter(
                    organization=organization, user_id__in=candidates, is_active=True,
                    role__in=(OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN,
                              OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD),
                ).order_by("user_id").values_list("user_id", flat=True))
            if not recipients:
                raise ValueError("No active automation recipient is available for this task.")
            for recipient_id in recipients:
                if rule.action in (AutomationRule.Action.IN_APP, AutomationRule.Action.IN_APP_AND_EMAIL):
                    create_notification(
                        organization=organization,
                        recipient_id=recipient_id,
                        kind=Notification.Kind.TASK_PROGRESS if task else Notification.Kind.WORKFLOW,
                        event_key=f"automation:{rule.id}:{source_event_key}:{recipient_id}",
                        title=f"Automation: {rule.name}",
                        body=f"{task.title if task else event_label} — {rule.message}"[:400],
                    )
                if rule.action in (AutomationRule.Action.EMAIL, AutomationRule.Action.IN_APP_AND_EMAIL):
                    AutomationEmailDelivery.objects.get_or_create(
                        execution=execution, recipient_id=recipient_id,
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


def dispatch_pending_automation_emails(*, now=None, limit=100):
    current = now or timezone.now()
    with transaction.atomic():
        deliveries = list(
            AutomationEmailDelivery.objects.select_for_update(skip_locked=True)
            .filter(
                Q(status=AutomationEmailDelivery.Status.PENDING) | Q(status=AutomationEmailDelivery.Status.SENDING),
                available_at__lte=current,
            ).select_related("recipient", "execution__rule")
            .order_by("created_at", "id")[:limit]
        )
        if deliveries:
            AutomationEmailDelivery.objects.filter(pk__in=[item.pk for item in deliveries]).update(
                status=AutomationEmailDelivery.Status.SENDING,
                available_at=current + timedelta(minutes=2),
                attempts=F("attempts") + 1,
            )
            for item in deliveries:
                item.attempts += 1

    sent_count = 0
    for delivery in deliveries:
        if settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
            delivery.status = AutomationEmailDelivery.Status.FAILED
            delivery.last_error = "Email backend is not configured for delivery."
            delivery.save(update_fields=("status", "last_error"))
            continue
        execution = delivery.execution
        subject = f"WorkSphere: {execution.rule.name}"
        context = execution.task.title if execution.task_id else execution.event_label
        body = f"{context}\n\n{execution.rule.message}"[:4000]
        try:
            count = send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [delivery.recipient.email], fail_silently=False)
            if count != 1:
                raise RuntimeError("Email backend did not accept the message.")
        except Exception as exc:
            if delivery.attempts >= 8:
                delivery.status = AutomationEmailDelivery.Status.FAILED
            else:
                delivery.status = AutomationEmailDelivery.Status.PENDING
                delivery.available_at = current + timedelta(seconds=min(60 * (2 ** delivery.attempts), 3600))
            delivery.last_error = f"Delivery failed ({exc.__class__.__name__})."
            delivery.save(update_fields=("status", "available_at", "last_error"))
            continue
        delivery.status = AutomationEmailDelivery.Status.SENT
        delivery.sent_at = timezone.now()
        delivery.last_error = ""
        delivery.save(update_fields=("status", "sent_at", "last_error"))
        sent_count += 1
    return sent_count


def execute_resource_event(*, organization, trigger, source_event_key, event_label, employee=None, team=None,
                           rule=None, force_retry=False):
    """Execute idempotent in-app rules for non-task employee workflow events."""
    rules = AutomationRule.objects.filter(
        organization=organization, is_enabled=True, is_archived=False, trigger=trigger,
    ).select_related("team")
    if rule is not None:
        rules = rules.filter(id=rule.id)

    executed = []
    for matching_rule in rules:
        if matching_rule.team_id:
            if team and team.id != matching_rule.team_id:
                continue
            if employee and not TeamMembership.objects.filter(
                team_id=matching_rule.team_id, employee=employee
            ).exists():
                continue
            rule_team = matching_rule.team
        else:
            rule_team = team
        execution, _created = execute_rule_event(
            rule=matching_rule,
            employee=employee,
            team=rule_team,
            event_label=event_label,
            source_event_key=source_event_key,
            force_retry=force_retry,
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
    if execution.task_id is None:
        return execute_resource_event(
            organization=execution.rule.organization,
            trigger=execution.rule.trigger,
            source_event_key=execution.source_event_key,
            event_label=execution.event_label,
            employee=execution.employee,
            team=execution.team,
            rule=execution.rule,
            force_retry=True,
        )
    return execute_task_event(
        task=execution.task,
        trigger=execution.rule.trigger,
        source_event_key=execution.source_event_key,
        rule=execution.rule,
        force_retry=True,
    )
