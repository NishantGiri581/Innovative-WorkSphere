import uuid
from pathlib import PurePath

from django.conf import settings
from django.db import models

from organizations.models import Organization
from people.models import Employee


class HelpdeskSlaPolicy(models.Model):
    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name="helpdesk_sla_policy")
    first_response_hours = models.PositiveSmallIntegerField()
    resolution_hours = models.PositiveSmallIntegerField()
    attachment_retention_days = models.PositiveSmallIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(first_response_hours__gte=1, first_response_hours__lte=720), name="helpdesk_sla_response_1_720"),
            models.CheckConstraint(condition=models.Q(resolution_hours__gte=1, resolution_hours__lte=2160), name="helpdesk_sla_resolution_1_2160"),
            models.CheckConstraint(condition=models.Q(attachment_retention_days__isnull=True) | models.Q(attachment_retention_days__gte=1, attachment_retention_days__lte=3650), name="helpdesk_attachment_retention_days_range"),
        ]


class SupportTicket(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        RESOLVED = "RESOLVED", "Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="support_tickets")
    requester = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="support_tickets")
    subject = models.CharField(max_length=180)
    description = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    first_response_due_at = models.DateTimeField(null=True, blank=True)
    resolution_due_at = models.DateTimeField(null=True, blank=True)
    first_responded_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at", "id"]
        indexes = [
            models.Index(fields=["organization", "status", "updated_at"], name="ticket_org_status_update_idx"),
            models.Index(fields=["first_response_due_at"], condition=models.Q(first_responded_at__isnull=True), name="ticket_first_response_due_idx"),
            models.Index(fields=["resolution_due_at"], condition=models.Q(resolved_at__isnull=True), name="ticket_resolution_due_idx"),
        ]

    def __str__(self):
        return f"{self.subject} — {self.requester.employee_code}"


class TicketMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="helpdesk_messages")
    body = models.TextField(max_length=10000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Reply on {self.ticket_id} by {self.author_id}"


def ticket_attachment_path(instance, _filename):
    return f"helpdesk/{instance.ticket.organization_id}/{instance.ticket_id}/{uuid.uuid4().hex}"


class TicketAttachment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name="attachments")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="helpdesk_attachments_uploaded")
    file = models.FileField(upload_to=ticket_attachment_path)
    original_filename = models.CharField(max_length=180)
    file_size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        indexes = [models.Index(fields=("ticket", "created_at"), name="ticket_attachment_time_idx")]

    def safe_filename(self):
        return PurePath(self.original_filename).name
