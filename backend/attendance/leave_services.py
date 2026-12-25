from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from attendance.models import LeaveRequest, LeaveType, OrganizationHoliday
from people.models import Employee
from audit.services import record_audit_event


class LeaveConflict(APIException):
    status_code = 409
    default_detail = "Leave request state does not allow this action."
    default_code = "leave_conflict"


def leave_year_bounds(leave_type, today=None):
    today = today or timezone.localdate()
    month = leave_type.leave_year_start_month
    start_year = today.year if today.month >= month else today.year - 1
    start = today.replace(year=start_year, month=month, day=1)
    next_year = start_year + 1
    end = start.replace(year=next_year) - timedelta(days=1)
    return start, end


def leave_days_for_period(*, organization, leave_type, start_date, end_date, half_day=False):
    holiday_dates = set(OrganizationHoliday.objects.filter(
        organization=organization, date__gte=start_date, date__lte=end_date
    ).values_list("date", flat=True))
    weekdays = set(leave_type.working_weekdays)
    if half_day:
        return Decimal("0.5") if start_date.weekday() in weekdays and start_date not in holiday_dates else Decimal("0")
    days = Decimal("0")
    current = start_date
    while current <= end_date:
        if current.weekday() in weekdays and current not in holiday_dates:
            days += Decimal("1")
        current += timedelta(days=1)
    return days


def accrued_allowance(*, leave_type, employee, leave_year_start, as_of):
    allowance = leave_type.annual_allowance_days
    monthly = leave_type.accrual_days_per_month
    if allowance is None or monthly is None:
        return allowance
    accrual_start = max(leave_year_start, employee.joining_date or leave_year_start)
    if as_of < accrual_start:
        return Decimal("0")
    months = (as_of.year - accrual_start.year) * 12 + as_of.month - accrual_start.month
    if as_of.day < accrual_start.day:
        months -= 1
    completed_months = max(0, months)
    return min(allowance, monthly * completed_months)


@transaction.atomic
def create_leave_request(*, organization, user, leave_type, start_date, end_date, half_day, reason):
    employee = Employee.objects.select_for_update().filter(organization=organization, user=user, status=Employee.Status.ACTIVE).first()
    if not employee:
        raise LeaveConflict("An active employee profile is required to request leave.")
    overlap = LeaveRequest.objects.filter(
        employee=employee,
        status__in=(LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED),
        start_date__lte=end_date,
        end_date__gte=start_date,
    ).exists()
    if overlap:
        raise LeaveConflict("This period overlaps an existing pending or approved leave request.")
    return LeaveRequest.objects.create(
        organization=organization, employee=employee, leave_type=leave_type,
        start_date=start_date, end_date=end_date, half_day=half_day, reason=reason,
    )


@transaction.atomic
def review_leave_request(*, leave, actor, action, comment=""):
    leave = LeaveRequest.objects.select_for_update().select_related("employee").get(pk=leave.pk)
    leave.leave_type = LeaveType.objects.select_for_update().get(pk=leave.leave_type_id)
    if leave.status != LeaveRequest.Status.PENDING:
        raise LeaveConflict("Only pending leave requests can be reviewed.")
    if action == "approve" and leave.leave_type.annual_allowance_days is not None:
        start, end = leave_year_bounds(leave.leave_type, leave.start_date)
        approved = LeaveRequest.objects.filter(
            employee=leave.employee, leave_type=leave.leave_type, status=LeaveRequest.Status.APPROVED,
            start_date__gte=start, start_date__lte=end,
        ).exclude(pk=leave.pk)
        used = sum((leave_days_for_period(organization=leave.organization, leave_type=leave.leave_type, start_date=item.start_date, end_date=item.end_date, half_day=item.half_day) for item in approved), Decimal("0"))
        allowance = accrued_allowance(leave_type=leave.leave_type, employee=leave.employee, leave_year_start=start, as_of=leave.start_date)
        requested = leave_days_for_period(organization=leave.organization, leave_type=leave.leave_type, start_date=leave.start_date, end_date=leave.end_date, half_day=leave.half_day)
        if used + requested > allowance:
            raise LeaveConflict("Approval would exceed the configured leave allowance.")
        if leave.start_date < start or leave.end_date > end:
            raise LeaveConflict("Request dates do not fit in the configured leave year.")
        action_label = "approved"
        leave.status = LeaveRequest.Status.APPROVED
    elif action == "reject":
        action_label = "rejected"
        leave.status = LeaveRequest.Status.REJECTED
    else:
        raise LeaveConflict("Unknown leave review action.")
    leave.reviewed_by = actor
    leave.reviewed_at = timezone.now()
    leave.review_comment = comment
    leave.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])
    record_audit_event(organization=leave.organization, actor=actor, action=f"leave.{action_label}", target_type="LeaveRequest", target_id=leave.id)
    return leave


@transaction.atomic
def cancel_leave_request(*, leave, actor):
    leave = LeaveRequest.objects.select_for_update().get(pk=leave.pk)
    if leave.employee.user_id != actor.id or leave.status not in (LeaveRequest.Status.PENDING, LeaveRequest.Status.REJECTED):
        raise LeaveConflict("Only your pending or rejected leave request can be cancelled.")
    leave.status = LeaveRequest.Status.CANCELLED
    leave.save(update_fields=["status", "updated_at"])
    record_audit_event(organization=leave.organization, actor=actor, action="leave.cancelled", target_type="LeaveRequest", target_id=leave.id)
    return leave
