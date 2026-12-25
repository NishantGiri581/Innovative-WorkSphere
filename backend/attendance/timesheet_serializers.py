from rest_framework import serializers

from attendance.models import Timesheet, TimesheetEntry
from projects.models import Project
from tasks.models import Task


class TimesheetEntryInputSerializer(serializers.Serializer):
    work_date = serializers.DateField()
    task_id = serializers.UUIDField(required=False, allow_null=True)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    description = serializers.CharField(max_length=500, trim_whitespace=True)
    duration_minutes = serializers.IntegerField(min_value=1, max_value=1440)
    billable = serializers.BooleanField(default=False)


class TimesheetEntrySerializer(serializers.ModelSerializer):
    task_id = serializers.UUIDField(source="task.id", allow_null=True, read_only=True)
    project_id = serializers.UUIDField(source="project.id", allow_null=True, read_only=True)

    class Meta:
        model = TimesheetEntry
        fields = ("id", "work_date", "task_id", "project_id", "description", "duration_minutes", "billable")


class TimesheetSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.get_full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    entries = TimesheetEntrySerializer(many=True, read_only=True)
    total_minutes = serializers.SerializerMethodField()

    class Meta:
        model = Timesheet
        fields = ("id", "employee_name", "employee_code", "period_start", "period_end", "status", "submitted_at", "reviewed_at", "review_comment", "entries", "total_minutes", "created_at", "updated_at")
        read_only_fields = fields

    def get_total_minutes(self, timesheet):
        return sum(entry.duration_minutes for entry in timesheet.entries.all())


class TimesheetWriteSerializer(serializers.Serializer):
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    entries = TimesheetEntryInputSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        period_start = attrs.get("period_start")
        period_end = attrs.get("period_end")
        if period_start and period_end and period_end < period_start:
            raise serializers.ValidationError({"period_end": "End date must be on or after start date."})
        for index, entry in enumerate(attrs.get("entries", [])):
            if period_start and entry["work_date"] < period_start or period_end and entry["work_date"] > period_end:
                raise serializers.ValidationError({"entries": {index: "Work date must be inside the timesheet period."}})
            if not entry.get("task_id") and not entry.get("project_id"):
                raise serializers.ValidationError({"entries": {index: "Choose a task or project for each entry."}})
        return attrs

    def resolve_entries(self, employee):
        resolved = []
        for index, entry in enumerate(self.validated_data.get("entries", [])):
            task = None
            project = None
            if entry.get("task_id"):
                task = Task.objects.filter(id=entry["task_id"], organization=employee.organization, assigned_to=employee).first()
                if not task:
                    raise serializers.ValidationError({"entries": {index: "Task must belong to you and this organization."}})
                project = task.project
            if entry.get("project_id"):
                candidate = Project.objects.filter(id=entry["project_id"], team__organization=employee.organization, team__memberships__employee=employee).first()
                if not candidate:
                    raise serializers.ValidationError({"entries": {index: "Project must be in one of your teams."}})
                if project and project.id != candidate.id:
                    raise serializers.ValidationError({"entries": {index: "Task and project do not match."}})
                project = candidate
            resolved.append({**entry, "task": task, "project": project})
        return resolved
