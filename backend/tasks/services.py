from django.db import transaction
from rest_framework.exceptions import APIException, PermissionDenied

from audit.services import record_audit_event
from organizations.models import OrganizationMembership
from people.models import Employee, TeamMembership
from people.permissions import managed_teams_for
from notifications.models import Notification
from notifications.services import create_notification
from tasks.models import Task, TaskSubmission, TaskTransition


class InvalidTransition(APIException):
    status_code = 409
    default_detail = "This task cannot make that transition from its current status."
    default_code = "invalid_transition"


MANAGER_ROLES = {OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN,
                 OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}
LEAD_ROLES = {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}


def can_manage_task(user, membership, task):
    if membership.role in {OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN}:
        return True
    if membership.role in {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}:
        return TeamMembership.objects.filter(
            employee=task.assigned_to, team__in=managed_teams_for(user).filter(organization=task.organization)
        ).exists()
    return False


def responsible_manager_ids(task, organization):
    manager_ids = set(OrganizationMembership.objects.filter(
        organization=organization,
        is_active=True,
        role__in=(OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN),
    ).values_list("user_id", flat=True))
    team_ids = TeamMembership.objects.filter(
        employee=task.assigned_to, team__organization=organization
    ).values_list("team_id", flat=True)
    manager_ids.update(TeamMembership.objects.filter(
        employee=task.assigned_to, team_id__in=team_ids, team__manager__isnull=False
    ).values_list("team__manager__user_id", flat=True))
    manager_ids.update(TeamMembership.objects.filter(
        employee=task.assigned_to, team_id__in=team_ids, team__team_lead__isnull=False
    ).values_list("team__team_lead__user_id", flat=True))
    creator_is_lead = OrganizationMembership.objects.filter(
        organization=organization, user_id=task.created_by_id, is_active=True, role__in=LEAD_ROLES
    ).exists()
    if creator_is_lead:
        manager_ids.add(task.created_by_id)
    manager_ids.discard(task.assigned_to.user_id)
    return manager_ids


@transaction.atomic
def transition_task(*, task_id, organization, actor, membership, action, comment="", evidence=None):
    task = Task.objects.select_for_update().select_related("assigned_to").get(
        id=task_id, organization=organization
    )
    assignee = task.assigned_to.user_id == actor.id
    if action in {"accept", "start", "submit"}:
        if not assignee:
            raise PermissionDenied("Only the assigned employee can perform this action.")
    elif not can_manage_task(actor, membership, task):
        raise PermissionDenied("You cannot review this task.")
    elif task.assigned_to.user_id == actor.id:
        raise PermissionDenied("An assignee cannot approve or reject their own task.")

    allowed = {
        "accept": (Task.Status.ASSIGNED, Task.Status.ACCEPTED),
        "start": (Task.Status.ACCEPTED, Task.Status.IN_PROGRESS),
        "submit": (Task.Status.IN_PROGRESS, Task.Status.SUBMITTED_FOR_REVIEW),
        "approve": (Task.Status.SUBMITTED_FOR_REVIEW, Task.Status.APPROVED),
        "reject": (Task.Status.SUBMITTED_FOR_REVIEW, Task.Status.REJECTED),
    }
    from_status, to_status = allowed[action]
    if action == "submit" and task.status == Task.Status.REJECTED:
        from_status = Task.Status.REJECTED
    elif task.status != from_status:
        raise InvalidTransition()
    if action == "start" and task.dependencies.exclude(depends_on__status=Task.Status.APPROVED).exists():
        raise InvalidTransition("This task is blocked until its prerequisite tasks are approved.")
    if action == "submit" and task.checklist_items.filter(is_completed=False).exists():
        raise InvalidTransition("Complete all checklist items before submitting this task.")
    submission = None
    if action == "submit":
        if not evidence or not evidence.strip():
            raise ValueError("Evidence is required.")
        submission = TaskSubmission.objects.create(task=task, submitted_by=task.assigned_to, evidence=evidence.strip())
    task.status = to_status
    task.save(update_fields=["status", "updated_at"])
    transition = TaskTransition.objects.create(
        task=task, actor=actor, from_status=from_status, to_status=to_status,
        comment=comment.strip(), submission=submission,
    )
    record_audit_event(
        organization=organization,
        actor=actor,
        action=f"task.{action}",
        target_type="Task",
        target_id=task.id,
        metadata={"from_status": from_status, "to_status": to_status},
    )
    if action in {"accept", "start"}:
        title = "Employee accepted a task" if action == "accept" else "Employee started work"
        for manager_id in responsible_manager_ids(task, organization):
            create_notification(
                organization=organization,
                recipient_id=manager_id,
                kind=Notification.Kind.TASK_PROGRESS,
                event_key=f"task-{action}:{transition.id}",
                title=title,
                body=task.title,
            )
    elif action == "submit":
        for manager_id in responsible_manager_ids(task, organization):
            create_notification(
                organization=organization,
                recipient_id=manager_id,
                kind=Notification.Kind.TASK_SUBMITTED,
                event_key=f"task-submitted:{transition.id}",
                title="A task is ready for review",
                body=task.title,
            )
    elif action in {"approve", "reject"}:
        kind = Notification.Kind.TASK_APPROVED if action == "approve" else Notification.Kind.TASK_CHANGES_REQUESTED
        message = "Your task was approved." if action == "approve" else "Your task needs changes."
        create_notification(
            organization=organization,
            recipient=task.assigned_to.user,
            kind=kind,
            event_key=f"task-{action}:{transition.id}",
            title="Task update",
            body=f"{task.title} — {message}",
        )
    if action in {"start", "submit", "approve", "reject"}:
        from automation.models import AutomationRule
        from automation.services import execute_task_event

        trigger = {
            "start": AutomationRule.Trigger.TASK_STARTED,
            "submit": AutomationRule.Trigger.TASK_SUBMITTED,
            "approve": AutomationRule.Trigger.TASK_APPROVED,
            "reject": AutomationRule.Trigger.TASK_REJECTED,
        }[action]
        execute_task_event(task=task, trigger=trigger, source_event_key=transition.id)
    return task
