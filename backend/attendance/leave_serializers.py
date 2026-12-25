from datetime import date
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers

from attendance.models import LeaveRequest, LeaveType, OrganizationHoliday
from attendance.leave_services import leave_days_for_period, leave_year_bounds
from people.models import Employee


class LeaveTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveType
        fields = ("id", "name", "paid", "annual_allowance_days", "accrual_days_per_month", "working_weekdays", "leave_year_start_month", "requires_reason", "half_day_allowed", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_name(self, value):
        return value.strip()

    def validate_working_weekdays(self, value):
        if not isinstance(value, list) or not value or any(type(day) is not int or day < 0 or day > 6 for day in value) or len(set(value)) != len(value):
            raise serializers.ValidationError("Use a non-empty list of unique weekday numbers from 0 (Monday) to 6 (Sunday).")
        return value


class OrganizationHolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationHoliday
        fields = ("id", "date", "name", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_name(self, value):
        return value.strip()


class LeaveRequestSerializer(serializers.ModelSerializer):
    leave_type_id = serializers.UUIDField(write_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    paid = serializers.BooleanField(source="leave_type.paid", read_only=True)
    employee_name = serializers.CharField(source="employee.user.get_full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    requested_days = serializers.SerializerMethodField()

    class Meta:
        model = LeaveRequest
        fields = ("id", "leave_type_id", "leave_type_name", "paid", "employee_name", "employee_code", "start_date", "end_date", "half_day", "reason", "requested_days", "status", "reviewed_at", "review_comment", "created_at")
        read_only_fields = ("id", "leave_type_name", "paid", "employee_name", "employee_code", "requested_days", "status", "reviewed_at", "review_comment", "created_at")

    def validate(self, attrs):
        request = self.context["request"]
        organization = self.context["view"].organization
        leave_type = LeaveType.objects.filter(id=attrs["leave_type_id"], organization=organization, is_active=True).first()
        if not leave_type:
            raise serializers.ValidationError({"leave_type_id": "Choose an active leave type in this organization."})
        if attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "End date must not be before start date."})
        leave_year_start, leave_year_end = leave_year_bounds(leave_type, attrs["start_date"])
        if not leave_year_start <= attrs["end_date"] <= leave_year_end:
            raise serializers.ValidationError({"end_date": "A leave request must stay within the configured leave year."})
        if attrs.get("half_day", False) and attrs["start_date"] != attrs["end_date"]:
            raise serializers.ValidationError({"half_day": "A half-day request must cover one date."})
        if attrs.get("half_day", False) and not leave_type.half_day_allowed:
            raise serializers.ValidationError({"half_day": "Half-day requests are disabled for this leave type."})
        if leave_type.requires_reason and not attrs.get("reason", "").strip():
            raise serializers.ValidationError({"reason": "A reason is required for this leave type."})
        employee = Employee.objects.filter(organization=organization, user=request.user, status=Employee.Status.ACTIVE).first()
        if not employee:
            raise serializers.ValidationError("An active employee profile is required to request leave.")
        attrs["leave_type"] = leave_type
        attrs["employee"] = employee
        attrs["requested_days"] = leave_days_for_period(
            organization=organization, leave_type=leave_type,
            start_date=attrs["start_date"], end_date=attrs["end_date"],
            half_day=attrs.get("half_day", False),
        )
        if attrs["requested_days"] <= 0:
            raise serializers.ValidationError({"start_date": "The selected dates contain no working days for this leave type."})
        return attrs

    def create(self, validated_data):
        validated_data.pop("leave_type_id", None)
        from attendance.leave_services import create_leave_request
        return create_leave_request(
            organization=self.context["view"].organization,
            user=self.context["request"].user,
            leave_type=validated_data["leave_type"],
            start_date=validated_data["start_date"],
            end_date=validated_data["end_date"],
            half_day=validated_data.get("half_day", False),
            reason=validated_data.get("reason", ""),
        )

    def get_requested_days(self, leave):
        return leave_days_for_period(organization=leave.organization, leave_type=leave.leave_type, start_date=leave.start_date, end_date=leave.end_date, half_day=leave.half_day)


class LeaveBalanceSerializer(serializers.Serializer):
    employee_id = serializers.UUIDField(required=False)
    employee_name = serializers.CharField(required=False)
    employee_code = serializers.CharField(required=False)
    leave_type_id = serializers.UUIDField()
    leave_type_name = serializers.CharField()
    paid = serializers.BooleanField()
    allowance_days = serializers.DecimalField(max_digits=5, decimal_places=2, allow_null=True)
    used_days = serializers.DecimalField(max_digits=7, decimal_places=2)
    remaining_days = serializers.DecimalField(max_digits=7, decimal_places=2, allow_null=True)
    leave_year_start = serializers.DateField()
    leave_year_end = serializers.DateField()
