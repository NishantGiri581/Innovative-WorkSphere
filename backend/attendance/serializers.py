from django.utils import timezone
from rest_framework import serializers

from attendance.models import AttendanceRecord


class AttendanceRecordSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.get_full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    is_mine = serializers.SerializerMethodField()
    duration_seconds = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceRecord
        fields = ("id", "employee_name", "employee_code", "started_at", "ended_at", "duration_seconds", "is_mine")
        read_only_fields = fields

    def get_is_mine(self, record):
        return record.employee.user_id == self.context["request"].user.id

    def get_duration_seconds(self, record):
        end = record.ended_at or timezone.now()
        return max(0, int((end - record.started_at).total_seconds()))
