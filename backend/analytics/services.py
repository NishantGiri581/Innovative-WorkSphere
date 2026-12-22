from datetime import datetime, time, timedelta

from django.db.models import Count, DurationField, ExpressionWrapper, F, Sum
from django.utils import timezone
from django.db.models.functions import TruncDate

from organizations.models import OrganizationMembership
from people.models import Employee
from tasks.models import Task
from work_sessions.models import ActivityEvent, WorkSession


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
        return employees.filter(team_memberships__team__manager__user=user).distinct()
    return employees.filter(user=user)


def organization_summary(*, organization, membership, user, period_days=30):
    first_day = timezone.localdate() - timedelta(days=period_days - 1)
    period_start = timezone.make_aware(datetime.combine(first_day, time.min), timezone.get_current_timezone())
    employee_ids = scoped_employees(organization=organization, membership=membership, user=user).values("id")
    tasks = Task.objects.filter(organization=organization, assigned_to_id__in=employee_ids, created_at__gte=period_start)
    task_rows = tasks.values("status").annotate(count=Count("id"))
    task_counts = {status: 0 for status, _label in Task.Status.choices}
    task_counts.update({row["status"]: row["count"] for row in task_rows})
    daily_counts = {
        row["day"]: row["count"]
        for row in tasks.annotate(day=TruncDate("created_at")).values("day").annotate(count=Count("id"))
    }
    daily_task_counts = [
        {"date": (first_day + timedelta(days=offset)).isoformat(), "count": daily_counts.get(first_day + timedelta(days=offset), 0)}
        for offset in range(period_days)
    ]

    sessions = WorkSession.objects.filter(
        organization=organization, employee_id__in=employee_ids, started_at__gte=period_start
    )
    completed_duration = sessions.filter(ended_at__isnull=False, ended_at__gte=F("started_at")).aggregate(
        value=Sum(ExpressionWrapper(F("ended_at") - F("started_at"), output_field=DurationField()))
    )["value"] or timedelta(0)
    event_rows = ActivityEvent.objects.filter(
        organization=organization, employee_id__in=employee_ids, occurred_at__gte=period_start
    ).values("event_type", "category").annotate(seconds=Sum("duration_seconds"))
    application_seconds = sum(row["seconds"] for row in event_rows if row["event_type"] == ActivityEvent.EventType.APP_USAGE)
    idle_seconds = sum(row["seconds"] for row in event_rows if row["event_type"] == ActivityEvent.EventType.IDLE)
    application_categories = {
        row["category"]: row["seconds"] for row in event_rows
        if row["event_type"] == ActivityEvent.EventType.APP_USAGE
    }
    return {
        "period_days": period_days,
        "period_start": period_start,
        "daily_task_counts": daily_task_counts,
        "people_count": scoped_employees(organization=organization, membership=membership, user=user).count(),
        "task_counts": task_counts,
        "total_tasks": sum(task_counts.values()),
        "pending_approvals": task_counts[Task.Status.SUBMITTED_FOR_REVIEW],
        "active_sessions": sessions.filter(ended_at__isnull=True).count(),
        "completed_session_seconds": int(completed_duration.total_seconds()),
        "application_seconds": application_seconds,
        "idle_seconds": idle_seconds,
        "application_categories": application_categories,
    }
