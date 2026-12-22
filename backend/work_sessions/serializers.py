from datetime import timedelta
import re

from django.utils import timezone
from rest_framework import serializers
from work_sessions.models import ActivityEvent, Device, WorkSession

class DeviceSerializer(serializers.ModelSerializer):
    employee_id = serializers.UUIDField(source="employee.id", read_only=True)
    class Meta:
        model = Device
        fields = ("id", "employee_id", "installation_id", "name", "platform", "is_revoked", "registered_at", "last_seen_at")
        read_only_fields = fields

class DeviceRegistrationSerializer(serializers.Serializer):
    installation_id = serializers.UUIDField()
    name = serializers.CharField(max_length=120)
    platform = serializers.ChoiceField(choices=Device.Platform.choices)
    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Device name cannot be blank.")
        return value

class WorkSessionStartSerializer(serializers.Serializer):
    device_id = serializers.PrimaryKeyRelatedField(queryset=Device.objects.none())
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["device_id"].queryset = Device.objects.filter(
            organization=self.context["organization"], employee=self.context["employee"], is_revoked=False
        )

class WorkSessionSerializer(serializers.ModelSerializer):
    device_id = serializers.UUIDField(read_only=True)
    duration_seconds = serializers.IntegerField(read_only=True)
    class Meta:
        model = WorkSession
        fields = ("id", "device_id", "started_at", "ended_at", "duration_seconds")
        read_only_fields = fields


class ActivityEventInputSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    event_type = serializers.ChoiceField(choices=ActivityEvent.EventType.choices)
    application_id = serializers.CharField(max_length=80, required=False, allow_blank=False)
    category = serializers.ChoiceField(choices=ActivityEvent.Category.choices, required=False)
    duration_seconds = serializers.IntegerField(min_value=1, max_value=86400)
    occurred_at = serializers.DateTimeField()

    def to_internal_value(self, data):
        allowed = set(self.fields)
        if isinstance(data, dict) and set(data) - allowed:
            raise serializers.ValidationError({key: "This field is not accepted." for key in set(data) - allowed})
        return super().to_internal_value(data)

    def validate(self, attrs):
        now = timezone.now()
        if attrs["occurred_at"] > now + timedelta(minutes=5):
            raise serializers.ValidationError({"occurred_at": "Event timestamps cannot be more than five minutes in the future."})
        if attrs["occurred_at"] < now - timedelta(days=30):
            raise serializers.ValidationError({"occurred_at": "Events older than 30 days cannot be synchronized."})
        if attrs["event_type"] == ActivityEvent.EventType.APP_USAGE:
            application_id = attrs.get("application_id", "")
            if not re.fullmatch(r"[A-Za-z0-9._+-]+", application_id):
                raise serializers.ValidationError({"application_id": "Use only an executable identifier, not a window title or path."})
            if "category" not in attrs:
                raise serializers.ValidationError({"category": "An application category is required."})
        elif "application_id" in attrs or "category" in attrs:
            raise serializers.ValidationError("Idle events cannot include application metadata.")
        return attrs


class ActivityEventBatchSerializer(serializers.Serializer):
    device_id = serializers.UUIDField()
    session_id = serializers.UUIDField()
    events = ActivityEventInputSerializer(many=True, allow_empty=False, max_length=100)

    def validate_events(self, events):
        ids = [event["event_id"] for event in events]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("An event ID may appear only once in a batch.")
        return events


class ActivityEventAckSerializer(serializers.Serializer):
    accepted_count = serializers.IntegerField()
    duplicate_count = serializers.IntegerField()
    acknowledged_event_ids = serializers.ListField(child=serializers.UUIDField())


class ActivityEventReadSerializer(serializers.ModelSerializer):
    event_id = serializers.UUIDField(source="client_event_id", read_only=True)
    work_session_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = ActivityEvent
        fields = ("event_id", "work_session_id", "event_type", "application_id", "category", "duration_seconds", "occurred_at")
        read_only_fields = fields
