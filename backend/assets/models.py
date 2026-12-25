import uuid

from django.conf import settings
from django.db import models


class Asset(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        ASSIGNED = "ASSIGNED", "Assigned"
        MAINTENANCE = "MAINTENANCE", "Maintenance"
        RETIRED = "RETIRED", "Retired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="assets")
    team = models.ForeignKey("people.Team", on_delete=models.PROTECT, related_name="assets")
    asset_code = models.CharField(max_length=48)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=100)
    serial_number = models.CharField(max_length=160, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.AVAILABLE)
    assigned_to = models.ForeignKey("people.Employee", on_delete=models.PROTECT, related_name="assigned_assets", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assets_created")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("asset_code", "id")
        constraints = [models.UniqueConstraint(fields=("organization", "asset_code"), name="unique_org_asset_code")]
        indexes = [models.Index(fields=("organization", "status"), name="asset_org_status_idx")]

    def __str__(self):
        return f"{self.asset_code} — {self.name}"
