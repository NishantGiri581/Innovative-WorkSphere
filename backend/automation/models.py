import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from organizations.models import Organization
from people.models import Team
from tasks.models import Task


class AutomationRule(models.Model):
    class Trigger(models.TextChoices):
        TASK_ASSIGNED = "TASK_ASSIGNED", "Task assigned"
        TASK_STARTED = "TASK_STARTED", "Task started"
        TASK_SUBMITTED = "TASK_SUBMITTED", "Task submitted"
        TASK_APPROVED = "TASK_APPROVED", "Task approved"
        TASK_REJECTED = "TASK_REJECTED", "Task changes requested"
        TASK_DEADLINE_APPROACHING = "TASK_DEADLINE_APPROACHING", "Task deadline approaching"
        TASK_OVERDUE = "TASK_OVERDUE", "Task overdue"
        ONBOARDING_STARTED = "ONBOARDING_STARTED", "Employee onboarding started"
        ONBOARDING_COMPLETED = "ONBOARDING_COMPLETED", "Employee onboarding completed"
        EMPLOYEE_OFFBOARDED = "EMPLOYEE_OFFBOARDED", "Employee offboarded"
        LEAVE_REQUESTED = "LEAVE_REQUESTED", "Leave requested"
        LEAVE_APPROVED = "LEAVE_APPROVED", "Leave approved"
        LEAVE_REJECTED = "LEAVE_REJECTED", "Leave rejected"
        DOCUMENT_UPLOADED = "DOCUMENT_UPLOADED", "Employee document uploaded"
        ASSET_ASSIGNED = "ASSET_ASSIGNED", "Asset assigned"

    class Recipient(models.TextChoices):
        EMPLOYEE = "EMPLOYEE", "Assigned employee"
        MANAGER = "MANAGER", "Responsible managers"

    class Action(models.TextChoices):
        IN_APP = "IN_APP", "In-app notification"
        EMAIL = "EMAIL", "Email"
        IN_APP_AND_EMAIL = "IN_APP_AND_EMAIL", "In-app notification and email"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="automation_rules")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="automation_rules", null=True, blank=True)
    name = models.CharField(max_length=100)
    trigger = models.CharField(max_length=32, choices=Trigger.choices)
    recipient = models.CharField(max_length=12, choices=Recipient.choices)
    action = models.CharField(max_length=20, choices=Action.choices, default=Action.IN_APP)
    message = models.CharField(max_length=240)
    lead_time_hours = models.PositiveSmallIntegerField(
        default=24, validators=(MinValueValidator(1), MaxValueValidator(720))
    )
    repeat_every_hours = models.PositiveSmallIntegerField(
        default=24, validators=(MinValueValidator(1), MaxValueValidator(720))
    )
    is_enabled = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_automation_rules")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=("organization", "name"), name="automation_org_rule_name_uniq")]
        indexes = [models.Index(fields=("organization", "is_enabled", "trigger"), name="automation_rule_trigger_idx")]

    def __str__(self):
        return self.name


class AutomationExecution(models.Model):
    class Status(models.TextChoices):
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule = models.ForeignKey(AutomationRule, on_delete=models.CASCADE, related_name="executions")
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="automation_executions", null=True, blank=True)
    employee = models.ForeignKey("people.Employee", on_delete=models.SET_NULL, related_name="automation_executions", null=True, blank=True)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, related_name="automation_executions", null=True, blank=True)
    event_label = models.CharField(max_length=180, blank=True)
    source_event_key = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=Status.choices)
    recipient_count = models.PositiveSmallIntegerField(default=0)
    attempts = models.PositiveSmallIntegerField(default=1)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [models.UniqueConstraint(fields=("rule", "source_event_key"), name="automation_rule_event_uniq")]
        indexes = [models.Index(fields=("rule", "status", "created_at"), name="automation_exec_status_idx")]

    def __str__(self):
        return f"{self.rule_id} — {self.status}"


class AutomationEmailDelivery(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENDING = "SENDING", "Sending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    execution = models.ForeignKey(AutomationExecution, on_delete=models.CASCADE, related_name="email_deliveries")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="automation_email_deliveries")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    last_error = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("execution", "recipient"), name="automation_email_recipient_uniq")]
        indexes = [models.Index(fields=("status", "available_at"), name="automation_email_ready_idx")]
