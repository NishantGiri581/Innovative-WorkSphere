from django.db import transaction
from rest_framework import serializers

from announcements.models import Announcement
from audit.services import record_audit_event


class AnnouncementSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.get_full_name", read_only=True)

    class Meta:
        model = Announcement
        fields = ("id", "title", "body", "created_by_name", "created_at")
        read_only_fields = ("id", "created_by_name", "created_at")

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter an announcement title.")
        return value

    def validate_body(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter the announcement message.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        announcement = Announcement.objects.create(
            organization=self.context["organization"],
            created_by=self.context["request"].user,
            **validated_data,
        )
        record_audit_event(
            organization=announcement.organization,
            actor=announcement.created_by,
            action="announcement.published",
            target_type="Announcement",
            target_id=announcement.id,
            metadata={},
        )
        return announcement
