import uuid

from django.db import transaction

from audit.context import current_correlation_id
from audit.models import AuditEvent


@transaction.atomic
def record_audit_event(
    *,
    organization,
    actor,
    action,
    target_type,
    target_id,
    metadata=None,
    correlation_id=None,
):
    if correlation_id is None:
        correlation_id = current_correlation_id.get() or uuid.uuid4()
    elif not isinstance(correlation_id, uuid.UUID):
        try:
            correlation_id = uuid.UUID(str(correlation_id))
        except (TypeError, ValueError, AttributeError):
            correlation_id = uuid.uuid4()

    safe_metadata = metadata if isinstance(metadata, dict) else {}
    return AuditEvent.objects.create(
        organization=organization,
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=safe_metadata,
        correlation_id=correlation_id,
    )
