import uuid
from django.utils import timezone

from django.conf import settings
from django.db import models

from organizations.models import Organization


class Notification(models.Model):
    class Kind(models.TextChoices):
        TASK_ASSIGNED = "TASK_ASSIGNED", "Task assigned"
        TASK_PROGRESS = "TASK_PROGRESS", "Task progress"
        TASK_SUBMITTED = "TASK_SUBMITTED", "Task submitted"
        TASK_APPROVED = "TASK_APPROVED", "Task approved"
        TASK_CHANGES_REQUESTED = "TASK_CHANGES_REQUESTED", "Task changes requested"
        HELPDESK_SLA = "HELPDESK_SLA", "Helpdesk SLA"
        WORKFLOW = "WORKFLOW", "Workflow update"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="notifications")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=32, choices=Kind.choices)
    event_key = models.CharField(max_length=180)
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=400)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [models.UniqueConstraint(
            fields=("organization", "recipient", "event_key"), name="uniq_notification_recipient_event"
        )]
        indexes = [models.Index(
            fields=("organization", "recipient", "read_at", "created_at"), name="notification_inbox_idx"
        )]

    def __str__(self):
        return f"{self.kind} for {self.recipient_id}"


class NotificationOutbox(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENDING = "SENDING", "Sending"
        SENT = "SENT", "Sent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification = models.OneToOneField(Notification, on_delete=models.CASCADE, related_name="delivery")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    last_error = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=("status", "available_at"), name="notification_outbox_ready_idx")]
