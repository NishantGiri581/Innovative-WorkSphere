from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from people.models import Employee
from work_sessions.models import ActivityEvent, Device, WorkSession

class Conflict(APIException):
    status_code = 409
    default_detail = "The requested desktop operation conflicts with the current state."
    default_code = "desktop_state_conflict"

def register_device(*, organization, employee, installation_id, name, platform):
    try:
        with transaction.atomic():
            device = Device.objects.select_for_update().filter(organization=organization, installation_id=installation_id).first()
            if device is not None:
                if device.employee_id != employee.id:
                    raise Conflict("This desktop installation is already registered to another employee.")
                if device.is_revoked:
                    raise Conflict("This desktop installation has been revoked and cannot be reactivated by the client.")
                device.name, device.platform = name, platform
                device.save(update_fields=("name", "platform", "last_seen_at"))
                return device, False
            return Device.objects.create(organization=organization, employee=employee, installation_id=installation_id,
                                         name=name, platform=platform), True
    except IntegrityError:
        device = Device.objects.get(organization=organization, installation_id=installation_id)
        if device.employee_id != employee.id:
            raise Conflict("This desktop installation is already registered to another employee.") from None
        if device.is_revoked:
            raise Conflict("This desktop installation has been revoked and cannot be reactivated by the client.") from None
        return device, False

@transaction.atomic
def start_work_session(*, organization, employee, device):
    locked_employee = Employee.objects.select_for_update().get(id=employee.id, organization=organization)
    if device.organization_id != organization.id or device.employee_id != locked_employee.id or device.is_revoked:
        raise NotFound("Registered desktop device not found.")
    if WorkSession.objects.filter(organization=organization, employee=locked_employee, ended_at__isnull=True).exists():
        raise Conflict("An active work session already exists for this employee.")
    try:
        return WorkSession.objects.create(organization=organization, employee=locked_employee, device=device)
    except IntegrityError:
        raise Conflict("An active work session already exists for this employee.") from None

@transaction.atomic
def stop_work_session(*, organization, employee, session_id):
    try:
        session = WorkSession.objects.select_for_update().get(id=session_id, organization=organization, employee=employee)
    except WorkSession.DoesNotExist:
        raise NotFound("Work session not found.") from None
    if session.ended_at is not None:
        raise Conflict("This work session has already ended.")
    session.ended_at = timezone.now()
    session.save(update_fields=("ended_at",))
    return session


@transaction.atomic
def save_activity_batch(*, organization, employee, device_id, session_id, events):
    device = Device.objects.select_for_update().filter(
        organization=organization, employee=employee, pk=device_id
    ).first()
    if device is None:
        raise NotFound("Device not found.")
    if device.is_revoked:
        raise PermissionDenied("This device has been revoked and cannot synchronize activity.")

    session = WorkSession.objects.select_for_update().filter(
        organization=organization, employee=employee, device=device, pk=session_id
    ).first()
    if session is None:
        raise NotFound("Work session not found for this employee and device.")
    for event in events:
        occurred_at = event["occurred_at"]
        if occurred_at < session.started_at or (session.ended_at is not None and occurred_at > session.ended_at):
            raise ValidationError({"events": "Every event timestamp must fall within its linked work session."})

    event_ids = [event["event_id"] for event in events]
    existing = set(ActivityEvent.objects.filter(
        device=device, client_event_id__in=event_ids
    ).values_list("client_event_id", flat=True))
    pending = [event for event in events if event["event_id"] not in existing]
    rows = [ActivityEvent(
        organization=organization,
        employee=employee,
        device=device,
        work_session=session,
        client_event_id=event["event_id"],
        event_type=event["event_type"],
        application_id=event.get("application_id", ""),
        category=event.get("category", ""),
        duration_seconds=event["duration_seconds"],
        occurred_at=event["occurred_at"],
    ) for event in pending]
    ActivityEvent.objects.bulk_create(rows, ignore_conflicts=True)
    acknowledged_ids = list(ActivityEvent.objects.filter(
        device=device, client_event_id__in=event_ids
    ).values_list("client_event_id", flat=True))
    new_count = len(set(acknowledged_ids) - existing)
    device.save(update_fields=("last_seen_at",))
    return {
        "accepted_count": new_count,
        "duplicate_count": len(acknowledged_ids) - new_count,
        "acknowledged_event_ids": acknowledged_ids,
    }
