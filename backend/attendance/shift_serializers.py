from django.db.models import Q
from rest_framework import serializers

from attendance.models import ShiftAssignment, ShiftPattern
from people.models import Employee


class ShiftPatternSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShiftPattern
        fields = ("id", "name", "start_time", "end_time", "crosses_midnight", "break_minutes", "workdays", "is_active", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_workdays(self, value):
        if not isinstance(value, list) or not value or any(type(day) is not int or day < 0 or day > 6 for day in value) or len(set(value)) != len(value):
            raise serializers.ValidationError("Choose one or more unique weekdays from 0 (Monday) through 6 (Sunday).")
        return sorted(value)

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        overnight = attrs.get("crosses_midnight", getattr(self.instance, "crosses_midnight", False))
        if start and end and ((end <= start) != overnight):
            raise serializers.ValidationError({"crosses_midnight": "Set this when the shift ends at or before its start time."})
        return attrs


class ShiftAssignmentInputSerializer(serializers.Serializer):
    employee_id = serializers.UUIDField()
    shift_pattern_id = serializers.UUIDField()
    effective_from = serializers.DateField()
    effective_to = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        organization = self.context["view"].organization
        employee = Employee.objects.filter(id=attrs["employee_id"], organization=organization, status=Employee.Status.ACTIVE).first()
        if not employee:
            raise serializers.ValidationError({"employee_id": "Choose an active employee in this organization."})
        pattern = ShiftPattern.objects.filter(id=attrs["shift_pattern_id"], organization=organization, is_active=True).first()
        if not pattern:
            raise serializers.ValidationError({"shift_pattern_id": "Choose an active shift pattern in this organization."})
        if attrs.get("effective_to") and attrs["effective_to"] < attrs["effective_from"]:
            raise serializers.ValidationError({"effective_to": "End date must be on or after the effective start date."})
        end = attrs.get("effective_to")
        overlapping = ShiftAssignment.objects.filter(employee=employee, effective_from__lte=end or "9999-12-31").filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=attrs["effective_from"])
        ).exists()
        if overlapping:
            raise serializers.ValidationError({"employee_id": "This employee already has a shift assignment overlapping those dates."})
        attrs["employee"] = employee
        attrs["shift_pattern"] = pattern
        return attrs


class ShiftAssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.get_full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    shift_name = serializers.CharField(source="shift_pattern.name", read_only=True)
    start_time = serializers.TimeField(source="shift_pattern.start_time", read_only=True)
    end_time = serializers.TimeField(source="shift_pattern.end_time", read_only=True)
    crosses_midnight = serializers.BooleanField(source="shift_pattern.crosses_midnight", read_only=True)
    break_minutes = serializers.IntegerField(source="shift_pattern.break_minutes", read_only=True)
    workdays = serializers.ListField(source="shift_pattern.workdays", child=serializers.IntegerField(), read_only=True)

    class Meta:
        model = ShiftAssignment
        fields = ("id", "employee_id", "employee_name", "employee_code", "shift_pattern_id", "shift_name", "start_time", "end_time", "crosses_midnight", "break_minutes", "workdays", "effective_from", "effective_to")
        read_only_fields = fields
