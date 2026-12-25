import uuid

from django.conf import settings
from django.db import models

from organizations.models import Organization


class Department(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="departments")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=16)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_org_department_name"),
            models.UniqueConstraint(fields=["organization", "code"], name="unique_org_department_code"),
        ]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Employee(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="employees")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="employee_profiles")
    employee_code = models.CharField(max_length=40)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="employees",
        null=True,
        blank=True,
    )
    designation = models.CharField(max_length=120, blank=True)
    joining_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    offboarded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["employee_code", "id"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "user"], name="unique_org_employee_user"),
            models.UniqueConstraint(fields=["organization", "employee_code"], name="unique_org_employee_code"),
        ]
        indexes = [models.Index(fields=["organization", "status"], name="employee_org_status_idx")]

    def __str__(self):
        return f"{self.employee_code} — {self.user.email}"


class EmployeeLifecycleChecklist(models.Model):
    class Kind(models.TextChoices):
        ONBOARDING = "ONBOARDING", "Onboarding"
        OFFBOARDING = "OFFBOARDING", "Offboarding"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        COMPLETED = "COMPLETED", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="employee_lifecycle_checklists")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="lifecycle_checklists")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="employee_lifecycle_checklists_created")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "id")
        constraints = [models.UniqueConstraint(fields=("employee", "kind"), name="employee_lifecycle_kind_uniq")]
        indexes = [models.Index(fields=("organization", "kind", "status"), name="employee_lifecycle_status_idx")]

    @property
    def is_ready_to_complete(self):
        return not self.items.filter(is_required=True, is_complete=False).exists()


class EmployeeLifecycleChecklistItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    checklist = models.ForeignKey(EmployeeLifecycleChecklist, on_delete=models.CASCADE, related_name="items")
    title = models.CharField(max_length=180)
    is_required = models.BooleanField(default=True)
    is_complete = models.BooleanField(default=False)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="employee_lifecycle_items_completed", null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "id")
        constraints = [models.UniqueConstraint(fields=("checklist", "title"), name="employee_lifecycle_item_title_uniq")]


class EmployeeLifecycleChecklistTemplate(models.Model):
    class Kind(models.TextChoices):
        ONBOARDING = "ONBOARDING", "Onboarding"
        OFFBOARDING = "OFFBOARDING", "Offboarding"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="employee_lifecycle_checklist_templates")
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    checklist_titles = models.JSONField(default=list)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="employee_lifecycle_checklist_templates_created")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("kind", "name", "id")
        constraints = [models.UniqueConstraint(fields=("organization", "kind", "name"), name="employee_lifecycle_template_name_uniq")]


class Team(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="teams")
    name = models.CharField(max_length=120)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="teams",
        null=True,
        blank=True,
    )
    manager = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="managed_teams",
        null=True,
        blank=True,
    )
    team_lead = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="lead_teams",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_org_team_name"),
        ]

    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="memberships")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="team_memberships")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["employee__employee_code", "id"]
        constraints = [
            models.UniqueConstraint(fields=["team", "employee"], name="unique_team_employee_membership"),
        ]

    def __str__(self):
        return f"{self.employee_id} — {self.team_id}"
