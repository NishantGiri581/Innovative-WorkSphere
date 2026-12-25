import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from organizations.models import Organization
from people.models import Employee


def default_leave_working_weekdays():
    return [0, 1, 2, 3, 4, 5, 6]


class AttendanceRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="attendance_records")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="attendance_records")
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-started_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee"], condition=Q(ended_at__isnull=True), name="one_open_attendance_per_employee"
            ),
            models.CheckConstraint(
                condition=Q(ended_at__isnull=True) | Q(ended_at__gte=F("started_at")),
                name="attendance_end_after_start",
            ),
        ]
        indexes = [models.Index(fields=["organization", "started_at"], name="attendance_org_start_idx")]

    def __str__(self):
        return f"{self.employee.employee_code} — {self.started_at.isoformat()}"


class Timesheet(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        REJECTED = "REJECTED", "Rejected"
        APPROVED = "APPROVED", "Approved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="timesheets")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="timesheets")
    period_start = models.DateField()
    period_end = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="reviewed_timesheets")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-period_start", "employee__employee_code", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(period_end__gte=F("period_start")), name="timesheet_valid_period"),
            models.UniqueConstraint(fields=["employee", "period_start", "period_end"], name="unique_employee_timesheet_period"),
        ]
        indexes = [models.Index(fields=["organization", "status", "period_start"], name="timesheet_org_status_idx")]


class TimesheetEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    timesheet = models.ForeignKey(Timesheet, on_delete=models.CASCADE, related_name="entries")
    work_date = models.DateField()
    task = models.ForeignKey("tasks.Task", on_delete=models.PROTECT, null=True, blank=True, related_name="timesheet_entries")
    project = models.ForeignKey("projects.Project", on_delete=models.PROTECT, null=True, blank=True, related_name="timesheet_entries")
    description = models.CharField(max_length=500)
    duration_minutes = models.PositiveSmallIntegerField()
    billable = models.BooleanField(default=False)

    class Meta:
        ordering = ["work_date", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(duration_minutes__gte=1, duration_minutes__lte=1440), name="timesheet_entry_duration_range"),
            models.CheckConstraint(condition=Q(task__isnull=False) | Q(project__isnull=False), name="timesheet_entry_has_work_link"),
        ]


class LeaveType(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="leave_types")
    name = models.CharField(max_length=100)
    paid = models.BooleanField(default=True)
    annual_allowance_days = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    accrual_days_per_month = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    working_weekdays = models.JSONField(default=default_leave_working_weekdays)
    leave_year_start_month = models.PositiveSmallIntegerField(default=1)
    requires_reason = models.BooleanField(default=True)
    half_day_allowed = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_org_leave_type_name"),
            models.CheckConstraint(condition=Q(annual_allowance_days__isnull=True) | Q(annual_allowance_days__gte=0), name="leave_allowance_nonnegative"),
            models.CheckConstraint(condition=Q(accrual_days_per_month__isnull=True) | Q(accrual_days_per_month__gte=0), name="leave_accrual_nonnegative"),
            models.CheckConstraint(condition=Q(leave_year_start_month__gte=1, leave_year_start_month__lte=12), name="leave_year_start_month_range"),
        ]


class OrganizationHoliday(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="holidays")
    date = models.DateField()
    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "name", "id"]
        constraints = [models.UniqueConstraint(fields=["organization", "date", "name"], name="unique_org_holiday_name_date")]
        indexes = [models.Index(fields=["organization", "date"], name="holiday_org_date_idx")]


class LeaveRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="leave_requests")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField()
    end_date = models.DateField()
    half_day = models.BooleanField(default=False)
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="reviewed_leave_requests")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="leave_valid_date_range"),
            models.CheckConstraint(condition=Q(half_day=False) | Q(start_date=F("end_date")), name="leave_half_day_single_date"),
        ]
        indexes = [models.Index(fields=["organization", "status", "start_date"], name="leave_org_status_date_idx")]

    @property
    def requested_days(self):
        return 0.5 if self.half_day else (self.end_date - self.start_date).days + 1


class AttendanceCorrectionRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="attendance_corrections")
    attendance_record = models.ForeignKey(AttendanceRecord, on_delete=models.PROTECT, related_name="correction_requests")
    reason = models.TextField()
    requested_started_at = models.DateTimeField()
    requested_ended_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="reviewed_attendance_corrections")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(requested_ended_at__gte=F("requested_started_at")), name="attendance_correction_end_after_start"),
            models.UniqueConstraint(fields=["attendance_record"], condition=Q(status="PENDING"), name="one_pending_attendance_correction"),
        ]
        indexes = [models.Index(fields=["organization", "status", "created_at"], name="att_corr_org_status_idx")]

    @property
    def employee(self):
        return self.attendance_record.employee


class ShiftPattern(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="shift_patterns")
    name = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()
    crosses_midnight = models.BooleanField(default=False)
    break_minutes = models.PositiveSmallIntegerField(default=0)
    workdays = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_shift_patterns")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_org_shift_pattern_name"),
            models.CheckConstraint(condition=Q(break_minutes__lte=480), name="shift_break_max_480"),
        ]


class ShiftAssignment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="shift_assignments")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="shift_assignments")
    shift_pattern = models.ForeignKey(ShiftPattern, on_delete=models.PROTECT, related_name="assignments")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_work_shifts")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from", "employee__employee_code", "id"]
        constraints = [models.CheckConstraint(condition=Q(effective_to__isnull=True) | Q(effective_to__gte=F("effective_from")), name="shift_assignment_valid_dates")]
