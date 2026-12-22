import uuid
from django.db import models
from django.db.models import Q
from organizations.models import Organization
from people.models import Employee

class Device(models.Model):
    class Platform(models.TextChoices):
        WINDOWS = "WINDOWS", "Windows"
        MACOS = "MACOS", "macOS"
        LINUX = "LINUX", "Linux"
        OTHER = "OTHER", "Other desktop"
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="devices")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="devices")
    installation_id = models.UUIDField()
    name = models.CharField(max_length=120)
    platform = models.CharField(max_length=8, choices=Platform.choices)
    is_revoked = models.BooleanField(default=False)
    registered_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=["organization", "installation_id"], name="unique_org_device_installation")]
        indexes = [models.Index(fields=["organization", "employee", "is_revoked"], name="device_org_employee_idx")]
    def __str__(self):
        return f"{self.name} ({self.platform})"

class WorkSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="work_sessions")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="work_sessions")
    device = models.ForeignKey(Device, on_delete=models.PROTECT, related_name="work_sessions")
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ["-started_at", "id"]
        constraints = [models.UniqueConstraint(fields=["organization", "employee"], condition=Q(ended_at__isnull=True), name="unique_active_org_employee_session")]
        indexes = [models.Index(fields=["organization", "employee", "started_at"], name="session_org_employee_idx")]
    @property
    def duration_seconds(self):
        end = self.ended_at or self.started_at
        return max(0, int((end - self.started_at).total_seconds()))
    def __str__(self):
        return f"{self.employee_id} — {self.started_at.isoformat()}"


class ActivityEvent(models.Model):
    class EventType(models.TextChoices):
        APP_USAGE = "APP_USAGE", "Application usage"
        IDLE = "IDLE", "Idle period"

    class Category(models.TextChoices):
        DEVELOPMENT = "DEVELOPMENT", "Development"
        DOCUMENTATION = "DOCUMENTATION", "Documentation"
        COMMUNICATION = "COMMUNICATION", "Communication"
        DESIGN = "DESIGN", "Design"
        PRODUCTIVITY = "PRODUCTIVITY", "Productivity"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="activity_events")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="activity_events")
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="activity_events")
    work_session = models.ForeignKey(WorkSession, on_delete=models.CASCADE, related_name="activity_events")
    client_event_id = models.UUIDField()
    event_type = models.CharField(max_length=16, choices=EventType.choices)
    application_id = models.CharField(max_length=80, blank=True)
    category = models.CharField(max_length=20, choices=Category.choices, blank=True)
    duration_seconds = models.PositiveIntegerField()
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("device", "client_event_id"), name="uniq_device_activity_event")
        ]
        indexes = [models.Index(fields=("organization", "employee", "occurred_at"), name="activity_org_emp_time_idx")]

    def __str__(self):
        return f"{self.event_type} for employee {self.employee_id}"
