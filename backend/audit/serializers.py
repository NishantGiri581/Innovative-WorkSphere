from rest_framework import serializers

from audit.models import AuditEvent, AuditRetentionPolicy


class AuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEvent
        fields = ("id", "actor_id", "action", "target_type", "target_id", "correlation_id", "metadata", "created_at")
        read_only_fields = fields


class AuditRetentionPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditRetentionPolicy
        fields = ("retention_days", "updated_at")
        read_only_fields = ("updated_at",)

    def validate_retention_days(self, value):
        if value > 36500:
            raise serializers.ValidationError("Retention cannot exceed 36,500 days.")
        return value
