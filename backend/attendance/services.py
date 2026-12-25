from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound

from audit.services import record_audit_event
from people.models import Employee

from attendance.models import AttendanceRecord


class AttendanceConflict(APIException):
    status_code = 409
    default_detail = "Attendance state does not allow this action."
    default_code = "attendance_conflict"


@transaction.atomic
def clock_in(*, organization, user):
    employee = Employee.objects.select_for_update().filter(
        organization=organization, user=user, status=Employee.Status.ACTIVE
    ).first()
    if not employee:
        raise NotFound("An active employee profile was not found in this organization.")
    if AttendanceRecord.objects.filter(employee=employee, ended_at__isnull=True).exists():
        raise AttendanceConflict("You are already clocked in. Clock out before starting another attendance record.")
    record = AttendanceRecord.objects.create(organization=organization, employee=employee, started_at=timezone.now())
    record_audit_event(
        organization=organization, actor=user, action="attendance.clocked_in", target_type="AttendanceRecord",
        target_id=record.id, metadata={"employee_id": str(employee.id)},
    )
    return record


@transaction.atomic
def clock_out(*, organization, user):
    employee = Employee.objects.select_for_update().filter(
        organization=organization, user=user, status=Employee.Status.ACTIVE
    ).first()
    if not employee:
        raise NotFound("An active employee profile was not found in this organization.")
    record = AttendanceRecord.objects.select_for_update().filter(
        organization=organization, employee=employee, ended_at__isnull=True
    ).order_by("-started_at").first()
    if not record:
        raise AttendanceConflict("You are not clocked in.")
    record.ended_at = timezone.now()
    record.save(update_fields=["ended_at", "updated_at"])
    record_audit_event(
        organization=organization, actor=user, action="attendance.clocked_out", target_type="AttendanceRecord",
        target_id=record.id, metadata={"employee_id": str(employee.id)},
    )
    return record
