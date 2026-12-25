import csv
from datetime import datetime, timedelta, timezone as datetime_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.http import HttpResponse
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from attendance.serializers import AttendanceRecordSerializer
from attendance.services import clock_in, clock_out
from attendance.models import AttendanceRecord, OrganizationHoliday, ShiftAssignment
from organizations.models import Organization, OrganizationMembership
from people.models import Employee
from people.permissions import managed_teams_for
from rest_framework.exceptions import NotFound


class AttendanceMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(
            Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE
        )
        try:
            self.membership = OrganizationMembership.objects.get(
                organization=self.organization, user=request.user, is_active=True
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None

    def get_queryset(self):
        records = AttendanceRecord.objects.filter(organization=self.organization).select_related(
            "employee__user", "organization"
        )
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return records.filter(employee__user=self.request.user)
        if self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            return records.filter(
                Q(employee__user=self.request.user)
                | Q(employee__team_memberships__team__in=managed_teams_for(self.request.user))
            ).distinct()
        return records

    def get_serializer_context(self):
        return {"request": self.request, "view": self}


class AttendanceListView(AttendanceMixin, generics.ListAPIView):
    serializer_class = AttendanceRecordSerializer


class AttendanceClockInView(AttendanceMixin, APIView):
    def post(self, request, organization_id):
        record = clock_in(organization=self.organization, user=request.user)
        return Response(AttendanceRecordSerializer(record, context=self.get_serializer_context()).data, status=201)


class AttendanceClockOutView(AttendanceMixin, APIView):
    def post(self, request, organization_id):
        record = clock_out(organization=self.organization, user=request.user)
        return Response(AttendanceRecordSerializer(record, context=self.get_serializer_context()).data)


from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError

from attendance.models import Timesheet
from attendance.timesheet_serializers import TimesheetSerializer, TimesheetWriteSerializer
from attendance.timesheet_services import TimesheetConflict, create_timesheet, transition_timesheet, update_timesheet
from people.models import Employee
from organizations.models import OrganizationMembership


class TimesheetMixin(AttendanceMixin):
    def get_timesheets(self):
        queryset = Timesheet.objects.filter(organization=self.organization).select_related("employee__user", "reviewed_by").prefetch_related("entries")
        role = self.membership.role
        if role == OrganizationMembership.Role.EMPLOYEE:
            queryset = queryset.filter(employee__user=self.request.user)
        elif role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            queryset = queryset.filter(
                Q(employee__user=self.request.user)
                | Q(employee__team_memberships__team__in=managed_teams_for(self.request.user))
            ).distinct()
        return queryset

    def get_timesheet(self, timesheet_id):
        return get_object_or_404(self.get_timesheets(), id=timesheet_id)


class TimesheetListCreateView(TimesheetMixin, APIView):
    def get(self, request, organization_id):
        records = self.get_timesheets()
        if request.query_params.get("status"):
            records = records.filter(status=request.query_params["status"])
        if request.query_params.get("from"):
            records = records.filter(period_end__gte=request.query_params["from"])
        if request.query_params.get("to"):
            records = records.filter(period_start__lte=request.query_params["to"])
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(records, request, view=self)
        serializer = TimesheetSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def post(self, request, organization_id):
        serializer = TimesheetWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee = get_object_or_404(Employee, organization=self.organization, user=request.user, status=Employee.Status.ACTIVE)
        entries = serializer.resolve_entries(employee)
        timesheet = create_timesheet(organization=self.organization, user=request.user, period_start=serializer.validated_data["period_start"], period_end=serializer.validated_data["period_end"], entries=entries)
        return Response(TimesheetSerializer(timesheet).data, status=status.HTTP_201_CREATED)


class TimesheetDetailView(TimesheetMixin, APIView):
    def patch(self, request, organization_id, timesheet_id):
        timesheet = self.get_timesheet(timesheet_id)
        if timesheet.employee.user_id != request.user.id:
            raise PermissionDenied("Only the employee can correct their own timesheet.")
        if timesheet.status not in (Timesheet.Status.DRAFT, Timesheet.Status.REJECTED):
            raise TimesheetConflict("Approved or submitted timesheets are locked.")
        serializer = TimesheetWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        entries = serializer.resolve_entries(timesheet.employee) if "entries" in serializer.validated_data else [
            {"work_date": item.work_date, "task": item.task, "project": item.project, "description": item.description, "duration_minutes": item.duration_minutes, "billable": item.billable}
            for item in timesheet.entries.all()
        ]
        updated = update_timesheet(timesheet=timesheet, user=request.user, period_start=serializer.validated_data.get("period_start", timesheet.period_start), period_end=serializer.validated_data.get("period_end", timesheet.period_end), entries=entries)
        return Response(TimesheetSerializer(updated).data)


class TimesheetTransitionView(TimesheetMixin, APIView):
    def post(self, request, organization_id, timesheet_id, action):
        timesheet = self.get_timesheet(timesheet_id)
        if action in ("approve", "reject"):
            if timesheet.employee.user_id == request.user.id or self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN, OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
                raise PermissionDenied("You cannot review this timesheet.")
            if self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD) and not timesheet.employee.team_memberships.filter(team__in=managed_teams_for(request.user)).exists():
                raise PermissionDenied("You can review timesheets only for your managed teams.")
            comment = request.data.get("comment", "")
            if not isinstance(comment, str) or len(comment) > 2000:
                raise ValidationError({"comment": "Comment must be text up to 2000 characters."})
            if action == "reject" and not comment.strip():
                raise ValidationError({"comment": "A reason is required when rejecting a timesheet."})
        updated = transition_timesheet(timesheet=timesheet, user=request.user, action=action, comment=request.data.get("comment", ""))
        return Response(TimesheetSerializer(updated).data)


class TimesheetExportView(TimesheetMixin, APIView):
    def get(self, request, organization_id):
        records = self.get_timesheets().order_by("period_start", "employee__employee_code")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="worksphere-timesheets.csv"'
        writer = csv.writer(response)
        def safe_cell(value):
            value = "" if value is None else str(value)
            return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value
        writer.writerow(["employee_id", "period_start", "period_end", "status", "work_date", "project_id", "task_id", "description", "duration_minutes", "billable", "review_comment"])
        for sheet in records:
            for entry in sheet.entries.all():
                writer.writerow([safe_cell(sheet.employee.employee_code), sheet.period_start.isoformat(), sheet.period_end.isoformat(), sheet.status, entry.work_date.isoformat(), entry.project_id or "", entry.task_id or "", safe_cell(entry.description), entry.duration_minutes, "yes" if entry.billable else "no", safe_cell(sheet.review_comment)])
        return response


from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework.exceptions import ValidationError


class AttendanceMonthlySummaryView(AttendanceMixin, APIView):
    def get(self, request, organization_id):
        month = request.query_params.get("month") or timezone.localdate().strftime("%Y-%m")
        try:
            year, month_number = (int(part) for part in month.split("-", 1))
            if not 1 <= month_number <= 12 or not 2000 <= year <= 2100:
                raise ValueError
            zone = ZoneInfo(self.organization.timezone)
            start = datetime(year, month_number, 1, tzinfo=zone)
            next_year = year + (1 if month_number == 12 else 0)
            next_month = 1 if month_number == 12 else month_number + 1
            end = datetime(next_year, next_month, 1, tzinfo=zone)
        except (ValueError, AttributeError, ZoneInfoNotFoundError):
            raise ValidationError({"month": "Use a valid YYYY-MM month and organization time zone."}) from None
        now = timezone.now()
        local_today = now.astimezone(zone).date()
        month_start_date = start.date()
        month_end_date = end.date() - timedelta(days=1)
        evaluated_end_date = min(month_end_date, local_today)
        summaries = {}
        actual_seconds_by_day = {}
        records = self.get_queryset().filter(started_at__lt=end).filter(Q(ended_at__isnull=True) | Q(ended_at__gte=start))
        for record in records:
            beginning = max(record.started_at, start)
            finish = min(record.ended_at or now, end)
            if finish <= beginning:
                continue
            item = summaries.setdefault(record.employee_id, {
                "employee_id": str(record.employee_id),
                "employee_name": record.employee.user.get_full_name() or record.employee.user.email,
                "employee_code": record.employee.employee_code,
                "record_count": 0,
                "total_seconds": 0,
                "workdays": set(),
            })
            item["record_count"] += 1
            item["total_seconds"] += int((finish - beginning).total_seconds())
            local_start = beginning.astimezone(zone).date()
            local_end = finish.astimezone(zone).date()
            days = (local_end - local_start).days + 1
            item["workdays"].update(local_start.fromordinal(local_start.toordinal() + offset) for offset in range(days))
            cursor = beginning
            while cursor < finish:
                local_cursor = cursor.astimezone(zone)
                next_midnight = datetime.combine(local_cursor.date() + timedelta(days=1), datetime.min.time(), tzinfo=zone)
                segment_end = min(finish, next_midnight)
                local_day = local_cursor.date()
                actual_seconds_by_day[(record.employee_id, local_day)] = (
                    actual_seconds_by_day.get((record.employee_id, local_day), 0)
                    + int((segment_end.astimezone(datetime_timezone.utc) - cursor.astimezone(datetime_timezone.utc)).total_seconds())
                )
                cursor = segment_end

        scheduled_seconds_by_employee = {}
        overtime_seconds_by_employee = {}
        shortfall_seconds_by_employee = {}
        scheduled_days_by_employee = {}
        attended_days_by_employee = {}
        missed_days_by_employee = {}
        holidays = set(OrganizationHoliday.objects.filter(
            organization=self.organization,
            date__gte=month_start_date,
            date__lte=evaluated_end_date,
        ).values_list("date", flat=True)) if evaluated_end_date >= month_start_date else set()
        visible_employees = Employee.objects.filter(organization=self.organization)
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            visible_employees = visible_employees.filter(user=request.user)
        elif self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            visible_employees = visible_employees.filter(
                Q(user=request.user) | Q(team_memberships__team__in=managed_teams_for(request.user))
            ).distinct()
        assignments = ShiftAssignment.objects.filter(
            organization=self.organization,
            employee__in=visible_employees,
            effective_from__lte=evaluated_end_date,
        ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=month_start_date)).select_related("shift_pattern")
        assignments_by_employee = {}
        for assignment in assignments:
            assignments_by_employee.setdefault(assignment.employee_id, []).append(assignment)
        employee_ids = set(summaries) | set(assignments_by_employee)
        employee_profiles = {
            employee.id: employee
            for employee in visible_employees.filter(id__in=employee_ids).select_related("user")
        }
        for employee_id in employee_ids:
            if employee_id not in summaries:
                employee = employee_profiles[employee_id]
                summaries[employee_id] = {
                    "employee_id": str(employee.id),
                    "employee_name": employee.user.get_full_name() or employee.user.email,
                    "employee_code": employee.employee_code,
                    "record_count": 0,
                    "total_seconds": 0,
                    "workdays": set(),
                }
            assignment_history = assignments_by_employee.get(employee_id, [])
            expected_by_day = {}
            day = month_start_date
            while day <= evaluated_end_date:
                assignment = next((entry for entry in assignment_history if entry.effective_from <= day and (entry.effective_to is None or entry.effective_to >= day) and entry.shift_pattern.is_active), None)
                if assignment and day.weekday() in assignment.shift_pattern.workdays and day not in holidays:
                    pattern = assignment.shift_pattern
                    scheduled_end = datetime.combine(day, pattern.end_time)
                    scheduled_start = datetime.combine(day, pattern.start_time)
                    if pattern.crosses_midnight:
                        scheduled_end += timedelta(days=1)
                    expected_seconds = max(
                        0,
                        int((scheduled_end - scheduled_start).total_seconds()) - pattern.break_minutes * 60,
                    )
                    expected_by_day[day] = expected_seconds
                day += timedelta(days=1)
            scheduled_seconds_by_employee[employee_id] = sum(expected_by_day.values())
            scheduled_days_by_employee[employee_id] = len(expected_by_day)
            attended_days = sum(1 for schedule_day in expected_by_day if actual_seconds_by_day.get((employee_id, schedule_day), 0) > 0)
            attended_days_by_employee[employee_id] = attended_days
            missed_days_by_employee[employee_id] = len(expected_by_day) - attended_days
            overtime_seconds_by_employee[employee_id] = sum(
                max(0, actual_seconds_by_day.get((employee_id, day), 0) - expected_seconds)
                for day, expected_seconds in expected_by_day.items()
            )
            shortfall_seconds_by_employee[employee_id] = sum(
                max(0, expected_seconds - actual_seconds_by_day.get((employee_id, day), 0))
                for day, expected_seconds in expected_by_day.items()
            )
        results = [
            {
                **item,
                "workdays": len(item["workdays"]),
                "scheduled_seconds": scheduled_seconds_by_employee.get(employee_id, 0),
                "scheduled_days": scheduled_days_by_employee.get(employee_id, 0),
                "attended_scheduled_days": attended_days_by_employee.get(employee_id, 0),
                "missed_scheduled_days": missed_days_by_employee.get(employee_id, 0),
                "shortfall_seconds": shortfall_seconds_by_employee.get(employee_id, 0),
                "overtime_seconds": overtime_seconds_by_employee.get(employee_id, 0),
            }
            for employee_id, item in sorted(summaries.items(), key=lambda pair: pair[1]["employee_code"])
        ]
        return Response({"month": month, "count": len(results), "results": results})
