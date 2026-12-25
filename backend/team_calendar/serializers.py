from django.db import transaction
from datetime import timedelta
from zoneinfo import ZoneInfo
from rest_framework import serializers

from audit.services import record_audit_event
from organizations.models import OrganizationMembership
from people.permissions import managed_teams_for
from people.models import Team
from team_calendar.models import TeamCalendarEvent


class TeamCalendarEventSerializer(serializers.ModelSerializer):
    team_id = serializers.PrimaryKeyRelatedField(source="team", queryset=Team.objects.none())
    team_name = serializers.CharField(source="team.name", read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)

    class Meta:
        model = TeamCalendarEvent
        fields = ("id", "team_id", "team_name", "title", "description", "starts_at", "ends_at", "repeats_weekly", "recurrence_until", "created_by_email", "created_at", "updated_at")
        read_only_fields = ("id", "team_name", "created_by_email", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context["organization"]
        membership = self.context["membership"]
        teams = Team.objects.filter(organization=organization)
        if membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            teams = teams.filter(id__in=managed_teams_for(membership.user).values("id"))
        self.fields["team_id"].queryset = teams

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter an event title.")
        return value

    def validate(self, attrs):
        starts_at = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends_at = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts_at and ends_at and ends_at <= starts_at:
            raise serializers.ValidationError({"ends_at": "Event end must be after its start."})
        repeats_weekly = attrs.get("repeats_weekly", getattr(self.instance, "repeats_weekly", False))
        recurrence_until = attrs.get("recurrence_until", getattr(self.instance, "recurrence_until", None))
        if repeats_weekly:
            if not recurrence_until:
                raise serializers.ValidationError({"recurrence_until": "Choose the last date for this weekly event."})
            if starts_at:
                zone = ZoneInfo(self.context["organization"].timezone)
                start_date = starts_at.astimezone(zone).date()
                if recurrence_until < start_date:
                    raise serializers.ValidationError({"recurrence_until": "The final date must be on or after the first occurrence."})
                if recurrence_until > start_date + timedelta(days=365):
                    raise serializers.ValidationError({"recurrence_until": "Weekly events can repeat for up to one year."})
        else:
            attrs["recurrence_until"] = None
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        event = TeamCalendarEvent.objects.create(created_by=self.context["request"].user, **validated_data)
        record_audit_event(
            organization=event.team.organization, actor=self.context["request"].user,
            action="calendar.event_created", target_type="TeamCalendarEvent", target_id=event.id,
            metadata={"team_id": str(event.team_id), "repeats_weekly": event.repeats_weekly},
        )
        return event

    @transaction.atomic
    def update(self, instance, validated_data):
        event = super().update(instance, validated_data)
        record_audit_event(
            organization=event.team.organization, actor=self.context["request"].user,
            action="calendar.event_updated", target_type="TeamCalendarEvent", target_id=event.id,
            metadata={"team_id": str(event.team_id), "changed_fields": sorted(validated_data)},
        )
        return event
