import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class PerformanceReview(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SHARED = "SHARED", "Shared with employee"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="performance_reviews")
    employee = models.ForeignKey("people.Employee", on_delete=models.CASCADE, related_name="performance_reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="performance_reviews_written")
    period_start = models.DateField()
    period_end = models.DateField()
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    summary = models.CharField(max_length=500)
    strengths = models.TextField(blank=True)
    development_areas = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    shared_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-period_end", "employee__employee_code")
        constraints = [
            models.CheckConstraint(condition=Q(period_end__gte=models.F("period_start")), name="performance_review_period_valid"),
            models.CheckConstraint(condition=Q(rating__isnull=True) | Q(rating__gte=1, rating__lte=5), name="performance_review_rating_1_5"),
            models.UniqueConstraint(fields=("organization", "employee", "period_start", "period_end"), name="one_review_per_employee_period"),
        ]
        indexes = [models.Index(fields=("organization", "status", "period_end"), name="perf_review_org_status_idx")]


class PerformanceGoal(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="performance_goals")
    employee = models.ForeignKey("people.Employee", on_delete=models.CASCADE, related_name="performance_goals")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="performance_goals_created")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    start_date = models.DateField()
    due_date = models.DateField()
    progress = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("due_date", "title")
        constraints = [
            models.CheckConstraint(condition=Q(due_date__gte=models.F("start_date")), name="performance_goal_dates_valid"),
            models.CheckConstraint(condition=Q(progress__gte=0, progress__lte=100), name="performance_goal_progress_0_100"),
        ]
        indexes = [models.Index(fields=("organization", "employee", "status"), name="perf_goal_org_emp_status_idx")]
