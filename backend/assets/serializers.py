from django.db import transaction
from rest_framework import serializers

from assets.models import Asset
from audit.services import record_audit_event
from organizations.models import OrganizationMembership
from people.permissions import managed_teams_for
from people.models import Employee, Team, TeamMembership


class AssetSerializer(serializers.ModelSerializer):
    team_id = serializers.UUIDField(write_only=True, required=False)
    employee_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    team_name = serializers.CharField(source="team.name", read_only=True)
    employee_name = serializers.SerializerMethodField()
    employee_code = serializers.CharField(source="assigned_to.employee_code", read_only=True, allow_null=True)

    class Meta:
        model = Asset
        fields = ("id", "asset_code", "name", "category", "serial_number", "status", "team_id", "team_name", "employee_id", "employee_name", "employee_code", "created_at", "updated_at")
        read_only_fields = ("id", "status", "team_name", "employee_name", "employee_code", "created_at", "updated_at")

    def get_employee_name(self, asset):
        if not asset.assigned_to_id:
            return ""
        user = asset.assigned_to.user
        return user.get_full_name() or user.email

    def validate(self, attrs):
        organization = self.context["organization"]
        membership = self.context["membership"]
        team_id = attrs.get("team_id")
        employee_id = attrs.get("employee_id")
        if self.instance:
            team_id = str(self.instance.team_id)
        try:
            team = organization.teams.get(id=team_id)
        except Team.DoesNotExist:
            raise serializers.ValidationError({"team_id": "Choose a team in this organization."}) from None
        if membership.role in {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}:
            if not managed_teams_for(self.context["request"].user).filter(id=team.id).exists():
                raise serializers.ValidationError({"team_id": "You can manage assets only for your teams."})
        self._team = team
        self._employee = None
        if employee_id:
            try:
                employee = Employee.objects.get(id=employee_id, organization=organization, status=Employee.Status.ACTIVE)
            except Employee.DoesNotExist:
                raise serializers.ValidationError({"employee_id": "Choose an active employee in this organization."}) from None
            if not TeamMembership.objects.filter(team=team, employee=employee).exists():
                raise serializers.ValidationError({"employee_id": "The employee must belong to the selected team."})
            self._employee = employee
        if self.instance and "employee_id" not in attrs:
            self._employee = self.instance.assigned_to
        asset_code = attrs.get("asset_code", self.instance.asset_code if self.instance else "")
        duplicate = Asset.objects.filter(organization=organization, asset_code=asset_code)
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise serializers.ValidationError({"asset_code": "This asset code is already used in the organization."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        validated_data.pop("team_id", None)
        validated_data.pop("employee_id", None)
        asset = Asset.objects.create(
            organization=self.context["organization"], team=self._team,
            assigned_to=self._employee,
            status=Asset.Status.ASSIGNED if self._employee else Asset.Status.AVAILABLE,
            created_by=self.context["request"].user,
            **validated_data,
        )
        record_audit_event(
            organization=asset.organization, actor=asset.created_by,
            action="asset.created", target_type="Asset", target_id=asset.id,
            metadata={"team_id": str(asset.team_id), "assigned_to_id": str(asset.assigned_to_id) if asset.assigned_to_id else ""},
        )
        return asset

    @transaction.atomic
    def update(self, instance, validated_data):
        validated_data.pop("team_id", None)
        employee_supplied = "employee_id" in validated_data
        validated_data.pop("employee_id", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if employee_supplied:
            instance.assigned_to = self._employee
            instance.status = Asset.Status.ASSIGNED if self._employee else Asset.Status.AVAILABLE
        instance.save()
        record_audit_event(
            organization=instance.organization, actor=self.context["request"].user,
            action="asset.assignment_changed", target_type="Asset", target_id=instance.id,
            metadata={"assigned_to_id": str(instance.assigned_to_id) if instance.assigned_to_id else ""},
        )
        return instance
