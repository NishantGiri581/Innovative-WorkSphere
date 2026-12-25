from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from audit.services import record_audit_event
from helpdesk.models import TicketAttachment


def prune_expired_helpdesk_attachments(*, now=None, dry_run=False, limit=500):
    current = now or timezone.now()
    attachments = TicketAttachment.objects.filter(
        ticket__organization__helpdesk_sla_policy__attachment_retention_days__isnull=False,
        created_at__lte=current - timedelta(days=1),
    ).select_related("ticket__organization", "ticket__organization__helpdesk_sla_policy")
    cutoff_by_org = {}
    # Per-organization retention values are small and the queryset is bounded.
    expired_ids = []
    for item in attachments.order_by("created_at").iterator(chunk_size=limit):
        retention_days = item.ticket.organization.helpdesk_sla_policy.attachment_retention_days
        if retention_days is None:
            continue
        cutoff = cutoff_by_org.setdefault(item.ticket.organization_id, current - timedelta(days=retention_days))
        if item.created_at <= cutoff:
            expired_ids.append(item.id)
            if len(expired_ids) >= limit:
                break
    if dry_run or not expired_ids:
        return len(expired_ids)

    removed = 0
    for item in TicketAttachment.objects.filter(id__in=expired_ids).select_related("ticket__organization"):
        filename = item.file.name
        with transaction.atomic():
            record_audit_event(organization=item.ticket.organization, actor=None, action="helpdesk.attachment_expired", target_type="SupportTicket", target_id=item.ticket_id, metadata={"attachment_id": str(item.id)})
            item.delete()
            transaction.on_commit(lambda file_name=filename, storage=item.file.storage: storage.delete(file_name))
        removed += 1
    return removed
