from django.utils import timezone
from rest_framework import serializers

from attendance.models import AttendanceCorrectionRequest, AttendanceRecord


class AttendanceCorrectionInputSerializer(serializers.Serializer):
    attendance_record_id = serializers.UUIDField()
    requested_started_at = serializers.DateTimeField()
    requested_ended_at = serializers.DateTimeField()
    reason = serializers.CharField(max_length=2000, trim_whitespace=True)

    def validate(self, attrs):
        request = self.context["request"]
        organization = self.context["view"].organization
        record = AttendanceRecord.objects.filter(id=attrs["attendance_record_id"], organization=organization, employee__user=request.user, ended_at__isnull=False).first()
        if not record:
            raise serializers.ValidationError({"attendance_record_id": "Choose one of your completed attendance records."})
        if attrs["requested_ended_at"] < attrs["requested_started_at"]:
            raise serializers.ValidationError({"requested_ended_at": "End time must not be before start time."})
        if attrs["requested_started_at"] > timezone.now() or attrs["requested_ended_at"] > timezone.now():
            raise serializers.ValidationError("Corrected times cannot be in the future.")
        if not attrs["reason"].strip():
            raise serializers.ValidationError({"reason": "A correction reason is required."})
        if record.correction_requests.filter(status=AttendanceCorrectionRequest.Status.PENDING).exists():
            raise serializers.ValidationError({"attendance_record_id": "A correction is already waiting for review."})
        attrs["attendance_record"] = record
        return attrs


class AttendanceCorrectionSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="attendance_record.employee.user.get_full_name", read_only=True)
    employee_code = serializers.CharField(source="attendance_record.employee.employee_code", read_only=True)
    attendance_record_id = serializers.UUIDField(source="attendance_record.id", read_only=True)
    attendance_started_at = serializers.DateTimeField(source="attendance_record.started_at", read_only=True)
    attendance_ended_at = serializers.DateTimeField(source="attendance_record.ended_at", read_only=True)

    class Meta:
        model = AttendanceCorrectionRequest
        fields = ("id", "attendance_record_id", "employee_name", "employee_code", "attendance_started_at", "attendance_ended_at", "requested_started_at", "requested_ended_at", "reason", "status", "reviewed_at", "review_comment", "created_at")
        read_only_fields = fields
