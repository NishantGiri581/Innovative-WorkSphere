from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound

from attendance.models import Timesheet, TimesheetEntry
from audit.services import record_audit_event
from people.models import Employee


class TimesheetConflict(APIException):
    status_code = 409
    default_detail = "Timesheet state does not allow this action."
    default_code = "timesheet_conflict"


@transaction.atomic
def create_timesheet(*, organization, user, period_start, period_end, entries):
    employee = Employee.objects.select_for_update().filter(organization=organization, user=user, status=Employee.Status.ACTIVE).first()
    if not employee:
        raise NotFound("An active employee profile was not found in this organization.")
    if Timesheet.objects.filter(employee=employee, period_start=period_start, period_end=period_end).exists():
        raise TimesheetConflict("A timesheet already exists for this period.")
    timesheet = Timesheet.objects.create(organization=organization, employee=employee, period_start=period_start, period_end=period_end)
    TimesheetEntry.objects.bulk_create([TimesheetEntry(timesheet=timesheet, **entry) for entry in entries])
    record_audit_event(organization=organization, actor=user, action="timesheet.created", target_type="Timesheet", target_id=timesheet.id)
    return timesheet


@transaction.atomic
def update_timesheet(*, timesheet, user, period_start, period_end, entries):
    timesheet = Timesheet.objects.select_for_update().get(pk=timesheet.pk)
    if timesheet.employee.user_id != user.id or timesheet.status not in (Timesheet.Status.DRAFT, Timesheet.Status.REJECTED):
        raise TimesheetConflict("Only draft or rejected timesheets can be edited by their employee.")
    if Timesheet.objects.filter(employee=timesheet.employee, period_start=period_start, period_end=period_end).exclude(pk=timesheet.pk).exists():
        raise TimesheetConflict("Another timesheet already exists for this period.")
    timesheet.period_start = period_start
    timesheet.period_end = period_end
    timesheet.status = Timesheet.Status.DRAFT
    timesheet.review_comment = ""
    timesheet.reviewed_by = None
    timesheet.reviewed_at = None
    timesheet.save()
    timesheet.entries.all().delete()
    TimesheetEntry.objects.bulk_create([TimesheetEntry(timesheet=timesheet, **entry) for entry in entries])
    record_audit_event(organization=timesheet.organization, actor=user, action="timesheet.corrected", target_type="Timesheet", target_id=timesheet.id)
    return timesheet


@transaction.atomic
def transition_timesheet(*, timesheet, user, action, comment=""):
    timesheet = Timesheet.objects.select_for_update().get(pk=timesheet.pk)
    if action == "submit":
        if timesheet.employee.user_id != user.id or timesheet.status not in (Timesheet.Status.DRAFT, Timesheet.Status.REJECTED):
            raise TimesheetConflict("Only your draft or corrected timesheet can be submitted.")
        timesheet.status = Timesheet.Status.SUBMITTED
        timesheet.submitted_at = timezone.now()
        timesheet.review_comment = ""
    elif action in ("approve", "reject"):
        if timesheet.status != Timesheet.Status.SUBMITTED:
            raise TimesheetConflict("Only submitted timesheets can be reviewed.")
        timesheet.status = Timesheet.Status.APPROVED if action == "approve" else Timesheet.Status.REJECTED
        timesheet.reviewed_by = user
        timesheet.reviewed_at = timezone.now()
        timesheet.review_comment = comment
    else:
        raise TimesheetConflict("Unknown timesheet action.")
    timesheet.save(update_fields=["status", "submitted_at", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])
    record_audit_event(
        organization=timesheet.organization,
        actor=user,
        action=f"timesheet.{action}d" if action == "approve" else f"timesheet.{action}ted" if action == "submit" else "timesheet.rejected",
        target_type="Timesheet",
        target_id=timesheet.id,
        metadata={"status": timesheet.status},
    )
    return timesheet
