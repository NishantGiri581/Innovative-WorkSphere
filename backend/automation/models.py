import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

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

    class Recipient(models.TextChoices):
        EMPLOYEE = "EMPLOYEE", "Assigned employee"
        MANAGER = "MANAGER", "Responsible managers"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="automation_rules")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="automation_rules", null=True, blank=True)
    name = models.CharField(max_length=100)
    trigger = models.CharField(max_length=32, choices=Trigger.choices)
    recipient = models.CharField(max_length=12, choices=Recipient.choices)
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
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="automation_executions")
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
