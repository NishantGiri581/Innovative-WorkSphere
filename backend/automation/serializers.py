from rest_framework import serializers

from automation.models import AutomationExecution, AutomationRule
from people.models import Team
from people.permissions import managed_teams_for
from tasks.services import LEAD_ROLES


class AutomationRuleSerializer(serializers.ModelSerializer):
    team_id = serializers.UUIDField(required=False, allow_null=True)
    team_name = serializers.CharField(source="team.name", read_only=True, allow_null=True)
    created_by_name = serializers.CharField(source="created_by.email", read_only=True)

    class Meta:
        model = AutomationRule
        fields = (
            "id", "name", "team_id", "team_name", "trigger", "recipient", "action", "message", "is_enabled", "is_archived",
            "lead_time_hours", "repeat_every_hours", "created_by_name", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_by_name", "is_archived", "created_at", "updated_at")

    def validate(self, attrs):
        view = self.context["view"]
        organization = view.organization
        role = view.membership.role
        team_id = attrs.get("team_id", getattr(self.instance, "team_id", None))
        if team_id:
            try:
                team = Team.objects.get(id=team_id, organization=organization)
            except Team.DoesNotExist:
                raise serializers.ValidationError({"team_id": "Choose a team in this organization."}) from None
            if role in LEAD_ROLES and not managed_teams_for(view.request.user).filter(organization=view.organization, id=team.id).exists():
                raise serializers.ValidationError({"team_id": "You can configure rules only for your managed teams."})
        elif role in LEAD_ROLES:
            raise serializers.ValidationError({"team_id": "Managers must choose one of their managed teams."})
        name = attrs.get("name", getattr(self.instance, "name", None))
        if name and AutomationRule.objects.filter(organization=organization, name=name).exclude(
            id=getattr(self.instance, "id", None)
        ).exists():
            raise serializers.ValidationError({"name": "A rule with this name already exists in this organization."})
        return attrs

    def create(self, validated_data):
        view = self.context["view"]
        team_id = validated_data.pop("team_id", None)
        return AutomationRule.objects.create(
            organization=view.organization, team_id=team_id, created_by=view.request.user, **validated_data
        )

    def update(self, instance, validated_data):
        team_id = validated_data.pop("team_id", serializers.empty)
        if team_id is not serializers.empty:
            instance.team_id = team_id
        return super().update(instance, validated_data)


class AutomationExecutionSerializer(serializers.ModelSerializer):
    rule_name = serializers.CharField(source="rule.name", read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True, allow_null=True)

    class Meta:
        model = AutomationExecution
        fields = ("id", "rule", "rule_name", "task", "task_title", "employee", "team", "event_label", "source_event_key", "status",
                  "recipient_count", "attempts", "error", "created_at", "finished_at")
        read_only_fields = fields
