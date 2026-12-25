from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import TruncDate
from django.utils import timezone

from attendance.models import AttendanceRecord, LeaveRequest, Timesheet
from audit.models import AuditEvent
from tasks.models import Task, TaskTransition


class Command(BaseCommand):
    help = "Capture representative read-query plans for one organization on PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument("organization_id", help="Organization UUID whose query plans should be captured.")

    def handle(self, *args, organization_id, **options):
        if connection.vendor != "postgresql":
            raise CommandError("Query-plan capture requires the PostgreSQL deployment database.")
        period_start = timezone.now() - timedelta(days=30)
        scoped_tasks = Task.objects.filter(organization_id=organization_id)
        latest_submission = TaskTransition.objects.filter(
            task_id=OuterRef("task_id"),
            to_status=Task.Status.SUBMITTED_FOR_REVIEW,
            created_at__lt=OuterRef("created_at"),
        ).order_by("-created_at").values("created_at")[:1]
        queries = {
            "recent audit events": AuditEvent.objects.filter(organization_id=organization_id).order_by("-created_at", "-id")[:100],
            "attendance history": AttendanceRecord.objects.filter(organization_id=organization_id).order_by("-started_at", "id")[:100],
            "attendance month aggregation": AttendanceRecord.objects.filter(
                organization_id=organization_id, started_at__gte=period_start,
            ).annotate(day=TruncDate("started_at")).values("employee_id", "day").annotate(count=Count("id")),
            "pending leave approvals": LeaveRequest.objects.filter(
                organization_id=organization_id, status=LeaveRequest.Status.PENDING,
            ).order_by("-created_at", "id")[:100],
            "recent submitted timesheets": Timesheet.objects.filter(
                organization_id=organization_id,
                status__in=(Timesheet.Status.SUBMITTED, Timesheet.Status.APPROVED),
            ).order_by("-period_start", "employee__employee_code", "id")[:100],
            "task report status aggregation": scoped_tasks.filter(
                created_at__gte=period_start,
            ).values("status").annotate(count=Count("id")),
            "task report daily trend": scoped_tasks.filter(
                created_at__gte=period_start,
            ).annotate(day=TruncDate("created_at")).values("day").annotate(count=Count("id")),
            "review turnaround submission lookup": TaskTransition.objects.filter(
                task__organization_id=organization_id,
                to_status__in=(Task.Status.APPROVED, Task.Status.REJECTED),
                created_at__gte=period_start,
            ).annotate(submitted_at=Subquery(latest_submission)).values("to_status", "created_at", "submitted_at"),
        }
        for label, queryset in queries.items():
            self.stdout.write(f"\n## {label}\n")
            self.stdout.write(queryset.explain(analyze=True, buffers=True, verbose=True))
