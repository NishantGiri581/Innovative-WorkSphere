import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def private_document_path(instance, _filename):
    return f"employee-documents/{instance.organization_id}/{uuid.uuid4().hex}.pdf"


class EmployeeDocument(models.Model):
    class Category(models.TextChoices):
        PERSONAL = "PERSONAL", "Personal"
        CONTRACT = "CONTRACT", "Contract"
        CERTIFICATION = "CERTIFICATION", "Certification"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="employee_documents")
    employee = models.ForeignKey("people.Employee", on_delete=models.CASCADE, related_name="private_documents")
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    file = models.FileField(upload_to=private_document_path)
    original_filename = models.CharField(max_length=180)
    file_size = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="employee_documents_uploaded")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=("organization", "employee", "-created_at"), name="empdoc_org_emp_created_idx")]

    def __str__(self):
        return self.title

    def safe_filename(self):
        return PurePath(self.original_filename).name


class EmployeeDocumentRetentionPolicy(models.Model):
    organization = models.OneToOneField(
        "organizations.Organization", on_delete=models.CASCADE, related_name="employee_document_retention_policy"
    )
    retention_days = models.PositiveIntegerField(validators=(MinValueValidator(1), MaxValueValidator(36500)))
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="document_retention_policies_updated")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(retention_days__gte=1, retention_days__lte=36500), name="empdoc_retention_days_range")
        ]
