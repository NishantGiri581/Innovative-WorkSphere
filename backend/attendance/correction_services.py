from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from attendance.models import AttendanceCorrectionRequest, AttendanceRecord
from audit.services import record_audit_event


class AttendanceCorrectionConflict(APIException):
    status_code = 409
    default_detail = "Attendance correction state does not allow this action."
    default_code = "attendance_correction_conflict"


@transaction.atomic
def create_attendance_correction(*, organization, user, record, started_at, ended_at, reason):
    record = AttendanceRecord.objects.select_for_update().get(pk=record.pk, organization=organization)
    if record.correction_requests.filter(status=AttendanceCorrectionRequest.Status.PENDING).exists():
        raise AttendanceCorrectionConflict("A correction for this record is already pending.")
    correction = AttendanceCorrectionRequest.objects.create(
        organization=organization, attendance_record=record, requested_started_at=started_at,
        requested_ended_at=ended_at, reason=reason,
    )
    record_audit_event(organization=organization, actor=user, action="attendance.correction_requested", target_type="AttendanceCorrectionRequest", target_id=correction.id)
    return correction


@transaction.atomic
def transition_attendance_correction(*, correction, actor, action, comment=""):
    correction = AttendanceCorrectionRequest.objects.select_for_update().select_related("attendance_record").get(pk=correction.pk)
    if correction.status != AttendanceCorrectionRequest.Status.PENDING:
        raise AttendanceCorrectionConflict("Only pending attendance corrections can be reviewed.")
    if action == "approve":
        record = correction.attendance_record
        record.started_at = correction.requested_started_at
        record.ended_at = correction.requested_ended_at
        record.save(update_fields=["started_at", "ended_at", "updated_at"])
        correction.status = AttendanceCorrectionRequest.Status.APPROVED
        audit_action = "attendance.correction_approved"
    elif action == "reject":
        correction.status = AttendanceCorrectionRequest.Status.REJECTED
        audit_action = "attendance.correction_rejected"
    elif action == "cancel":
        if correction.attendance_record.employee.user_id != actor.id:
            raise AttendanceCorrectionConflict("Only the employee can cancel their correction request.")
        correction.status = AttendanceCorrectionRequest.Status.CANCELLED
        audit_action = "attendance.correction_cancelled"
    else:
        raise AttendanceCorrectionConflict("Unknown attendance correction action.")
    correction.reviewed_by = actor if action in ("approve", "reject") else None
    correction.reviewed_at = timezone.now() if action in ("approve", "reject") else None
    correction.review_comment = comment
    correction.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])
    record_audit_event(organization=correction.organization, actor=actor, action=audit_action, target_type="AttendanceCorrectionRequest", target_id=correction.id)
    return correction
