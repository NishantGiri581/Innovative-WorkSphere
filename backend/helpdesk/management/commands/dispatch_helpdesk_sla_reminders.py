import time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from helpdesk.models import SupportTicket
from helpdesk.retention import prune_expired_helpdesk_attachments
from notifications.models import Notification, NotificationOutbox
from organizations.models import OrganizationMembership
from people.models import TeamMembership


ADMIN_ROLES = (
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
)
MANAGER_ROLES = (
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.TEAM_LEAD,
)


def dispatch_due_helpdesk_sla_reminders(*, now=None):
    current = now or timezone.now()
    if not timezone.is_aware(current):
        raise ValueError("Helpdesk SLA reminders require a timezone-aware current time.")

    due_tickets = SupportTicket.objects.filter(organization__status="ACTIVE").filter(
        Q(first_responded_at__isnull=True, first_response_due_at__lte=current)
        | Q(resolved_at__isnull=True, resolution_due_at__lte=current)
    ).select_related("organization", "requester")

    created_count = 0
    for ticket in due_tickets.iterator(chunk_size=200):
        memberships = TeamMembership.objects.filter(employee=ticket.requester)
        team_manager_ids = set(memberships.exclude(team__manager__user_id__isnull=True).values_list("team__manager__user_id", flat=True))
        team_manager_ids.update(memberships.exclude(team__team_lead__user_id__isnull=True).values_list("team__team_lead__user_id", flat=True))
        recipients = OrganizationMembership.objects.filter(
            organization=ticket.organization,
            is_active=True,
        ).filter(
            Q(role__in=ADMIN_ROLES)
            | Q(role__in=MANAGER_ROLES, user_id__in=team_manager_ids)
        ).order_by("user_id").values_list("user_id", flat=True)

        overdue_types = []
        if ticket.first_response_due_at and ticket.first_response_due_at <= current and not ticket.first_responded_at:
            overdue_types.append(("first-response", "first response"))
        if ticket.resolution_due_at and ticket.resolution_due_at <= current and not ticket.resolved_at:
            overdue_types.append(("resolution", "resolution"))

        for overdue_key, overdue_label in overdue_types:
            for recipient_id in recipients:
                event_key = f"helpdesk-sla:{ticket.id}:{overdue_key}"
                with transaction.atomic():
                    notification, created = Notification.objects.get_or_create(
                        organization=ticket.organization,
                        recipient_id=recipient_id,
                        event_key=event_key,
                        defaults={
                            "kind": Notification.Kind.HELPDESK_SLA,
                            "title": f"Helpdesk SLA overdue: {overdue_label}",
                            "body": f"Ticket {ticket.subject} has passed its {overdue_label} target.",
                        },
                    )
                    if created:
                        NotificationOutbox.objects.create(notification=notification)
                if created:
                    created_count += 1
    return created_count


class Command(BaseCommand):
    help = "Dispatch idempotent helpdesk SLA escalation notifications."

    def add_arguments(self, parser):
        parser.add_argument("--poll-interval", type=int, default=0)

    def handle(self, *args, **options):
        poll_interval = options["poll_interval"]
        if poll_interval < 0:
            raise CommandError("--poll-interval cannot be negative.")
        while True:
            try:
                created = dispatch_due_helpdesk_sla_reminders()
                pruned = prune_expired_helpdesk_attachments(limit=500)
                self.stdout.write(f"Created {created} helpdesk SLA notification(s); removed {pruned} expired attachment(s).")
            except Exception as exc:
                self.stderr.write(f"Helpdesk SLA reminder run failed ({exc.__class__.__name__}).")
                if not poll_interval:
                    raise
            if not poll_interval:
                return
            time.sleep(poll_interval)
