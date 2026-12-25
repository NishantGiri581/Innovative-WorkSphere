from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, OuterRef, Subquery
from django.utils import timezone
from django.db.models.functions import TruncDate

from organizations.models import OrganizationMembership
from people.permissions import managed_teams_for
from people.models import Employee
from tasks.models import Task, TaskTransition


MANAGEMENT_ROLES = {
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
}
TEAM_ROLES = {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}


def scoped_employees(*, organization, membership, user):
    employees = Employee.objects.filter(organization=organization, status=Employee.Status.ACTIVE)
    if membership.role in MANAGEMENT_ROLES:
        return employees
    if membership.role in TEAM_ROLES:
        return employees.filter(team_memberships__team__in=managed_teams_for(user)).distinct()
    return employees.filter(user=user)


def organization_summary(
    *, organization, membership, user, period_days=30, start_date=None, end_date=None,
    department_id=None, team_id=None, employee_id=None, project_id=None, task_status=None,
):
    organization_timezone = ZoneInfo(organization.timezone)
    last_day = end_date or timezone.localdate(timezone=organization_timezone)
    first_day = start_date or (last_day - timedelta(days=period_days - 1))
    period_days = (last_day - first_day).days + 1
    period_start = timezone.make_aware(datetime.combine(first_day, time.min), organization_timezone)
    period_end = timezone.make_aware(
        datetime.combine(last_day + timedelta(days=1), time.min), organization_timezone
    )
    employees = scoped_employees(organization=organization, membership=membership, user=user)
    if department_id:
        employees = employees.filter(department_id=department_id)
    if team_id:
        employees = employees.filter(team_memberships__team_id=team_id).distinct()
    if employee_id:
        employees = employees.filter(id=employee_id)
    employee_ids = employees.values("id")
    scoped_tasks = Task.objects.filter(organization=organization, assigned_to_id__in=employee_ids)
    if project_id:
        scoped_tasks = scoped_tasks.filter(project_id=project_id)
    if task_status:
        scoped_tasks = scoped_tasks.filter(status=task_status)
    tasks = scoped_tasks.filter(created_at__gte=period_start, created_at__lt=period_end)
    task_rows = tasks.values("status").annotate(count=Count("id"))
    task_counts = {status: 0 for status, _label in Task.Status.choices}
    task_counts.update({row["status"]: row["count"] for row in task_rows})
    daily_counts = {
        row["day"]: row["count"]
        for row in tasks.annotate(day=TruncDate("created_at", tzinfo=organization_timezone)).values("day").annotate(count=Count("id"))
    }
    daily_task_counts = [
        {"date": (first_day + timedelta(days=offset)).isoformat(), "count": daily_counts.get(first_day + timedelta(days=offset), 0)}
        for offset in range(period_days)
    ]

    approvals = TaskTransition.objects.filter(
        task__in=scoped_tasks,
        to_status=Task.Status.APPROVED,
        created_at__gte=period_start,
        created_at__lt=period_end,
    ).select_related("task")
    latest_submission = TaskTransition.objects.filter(
        task_id=OuterRef("task_id"),
        to_status=Task.Status.SUBMITTED_FOR_REVIEW,
        created_at__lt=OuterRef("created_at"),
    ).order_by("-created_at").values("created_at")[:1]
    review_decisions = list(
        TaskTransition.objects.filter(
            task__in=scoped_tasks,
            to_status__in=(Task.Status.APPROVED, Task.Status.REJECTED),
            created_at__gte=period_start,
            created_at__lt=period_end,
        ).annotate(submitted_at=Subquery(latest_submission)).values(
            "to_status", "created_at", "submitted_at"
        )
    )
    approved_by_day = {
        row["day"]: row["count"]
        for row in approvals.annotate(day=TruncDate("created_at", tzinfo=organization_timezone)).values("day").annotate(count=Count("id"))
    }
    daily_completed_task_counts = [
        {"date": (first_day + timedelta(days=offset)).isoformat(), "count": approved_by_day.get(first_day + timedelta(days=offset), 0)}
        for offset in range(period_days)
    ]
    approval_rows = list(approvals)
    on_time_completion_count = sum(
        1 for transition in approval_rows
        if transition.task.deadline and transition.created_at <= transition.task.deadline
    )
    deadline_approvals = sum(1 for transition in approval_rows if transition.task.deadline)
    on_time_completion_rate = round(on_time_completion_count * 100 / deadline_approvals, 1) if deadline_approvals else None
    overdue_task_count = scoped_tasks.filter(
        deadline__lt=timezone.now(),
        status__in=(Task.Status.ASSIGNED, Task.Status.ACCEPTED, Task.Status.IN_PROGRESS, Task.Status.SUBMITTED_FOR_REVIEW, Task.Status.REJECTED),
    ).count()
    turnaround_hours = [
        (decision["created_at"] - decision["submitted_at"]).total_seconds() / 3600
        for decision in review_decisions
        if decision["submitted_at"] is not None
    ]
    average_review_turnaround_hours = (
        round(sum(turnaround_hours) / len(turnaround_hours), 1) if turnaround_hours else None
    )

    return {
        "period_days": period_days,
        "period_start": period_start,
        "daily_task_counts": daily_task_counts,
        "people_count": employees.count(),
        "task_counts": task_counts,
        "total_tasks": sum(task_counts.values()),
        "pending_approvals": task_counts[Task.Status.SUBMITTED_FOR_REVIEW],
        "overdue_task_count": overdue_task_count,
        "completed_task_count": len(approval_rows),
        "daily_completed_task_counts": daily_completed_task_counts,
        "on_time_completion_count": on_time_completion_count,
        "on_time_completion_rate": on_time_completion_rate,
        "review_decision_count": len(review_decisions),
        "average_review_turnaround_hours": average_review_turnaround_hours,
        "rework_count": sum(
            1 for decision in review_decisions if decision["to_status"] == Task.Status.REJECTED
        ),
        "start_date": first_day.isoformat(),
        "end_date": last_day.isoformat(),
        "filters": {
            "department_id": str(department_id) if department_id else "",
            "team_id": str(team_id) if team_id else "",
            "employee_id": str(employee_id) if employee_id else "",
            "project_id": str(project_id) if project_id else "",
            "task_status": task_status or "",
        },
    }
