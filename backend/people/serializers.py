from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership
from people.models import (
    Department,
    Employee,
    EmployeeLifecycleChecklist,
    EmployeeLifecycleChecklistItem,
    EmployeeLifecycleChecklistTemplate,
    Team,
    TeamMembership,
)


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ("id", "name", "code", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_name(self, value):
        return value.strip()

    def validate_code(self, value):
        return value.strip().upper()

    def validate(self, attrs):
        organization = self.context["organization"]
        instance_id = self.instance.id if self.instance else None
        name = attrs.get("name", self.instance.name if self.instance else "")
        code = attrs.get("code", self.instance.code if self.instance else "")
        errors = {}
        if Department.objects.filter(organization=organization, name__iexact=name).exclude(id=instance_id).exists():
            errors["name"] = "A department with this name already exists."
        if Department.objects.filter(organization=organization, code__iexact=code).exclude(id=instance_id).exists():
            errors["code"] = "A department with this code already exists."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        department = Department.objects.create(organization=self.context["organization"], **validated_data)
        record_audit_event(
            organization=department.organization,
            actor=self.context["request"].user,
            action="department.created",
            target_type="Department",
            target_id=department.id,
        )
        return department

    @transaction.atomic
    def update(self, instance, validated_data):
        department = super().update(instance, validated_data)
        record_audit_event(
            organization=department.organization,
            actor=self.context["request"].user,
            action="department.updated",
            target_type="Department",
            target_id=department.id,
            metadata={"changed_fields": sorted(validated_data)},
        )
        return department


class EmployeeSerializer(serializers.ModelSerializer):
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=get_user_model().objects.all())
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    department_id = serializers.PrimaryKeyRelatedField(
        source="department",
        queryset=Department.objects.none(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Employee
        fields = (
            "id", "user_id", "email", "first_name", "last_name", "employee_code",
            "department_id", "designation", "joining_date", "status", "offboarded_at", "created_at",
        )
        read_only_fields = ("id", "email", "first_name", "last_name", "offboarded_at", "created_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department_id"].queryset = Department.objects.filter(organization=self.context["organization"])

    def validate_employee_code(self, value):
        return value.strip().upper()

    def validate_user_id(self, value):
        organization = self.context["organization"]
        has_membership = OrganizationMembership.objects.filter(
            organization=organization,
            user=value,
            is_active=True,
        ).exists()
        if not has_membership:
            raise serializers.ValidationError("User must have an active membership in this organization.")
        if Employee.objects.filter(organization=organization, user=value).exclude(
            id=self.instance.id if self.instance else None
        ).exists():
            raise serializers.ValidationError("User already has an employee profile in this organization.")
        return value

    def validate(self, attrs):
        organization = self.context["organization"]
        department = attrs.get("department")
        if department and department.organization_id != organization.id:
            raise serializers.ValidationError({"department_id": "Department must belong to this organization."})
        employee_code = attrs.get("employee_code", self.instance.employee_code if self.instance else "")
        if Employee.objects.filter(organization=organization, employee_code__iexact=employee_code).exclude(
            id=self.instance.id if self.instance else None
        ).exists():
            raise serializers.ValidationError({"employee_code": "This employee code is already in use."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        organization = self.context["organization"]
        Organization.objects.select_for_update().get(pk=organization.pk)
        employee = Employee.objects.create(organization=organization, **validated_data)
        record_audit_event(
            organization=organization,
            actor=self.context["request"].user,
            action="employee.created",
            target_type="Employee",
            target_id=employee.id,
            metadata={"status": employee.status},
        )
        return employee

    @transaction.atomic
    def update(self, instance, validated_data):
        previous_status = instance.status
        employee = super().update(instance, validated_data)
        if "status" in validated_data:
            employee.offboarded_at = timezone.now() if employee.status == Employee.Status.INACTIVE else None
            employee.save(update_fields=("offboarded_at",))
            OrganizationMembership.objects.filter(
                organization=employee.organization,
                user=employee.user,
            ).update(is_active=employee.status == Employee.Status.ACTIVE)
            record_audit_event(
                organization=employee.organization,
                actor=self.context["request"].user,
                action="employee.status_changed",
                target_type="Employee",
                target_id=employee.id,
                metadata={"from_status": previous_status, "to_status": employee.status},
            )
        return employee


class EmployeeLifecycleChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeLifecycleChecklistItem
        fields = ("id", "title", "is_required", "is_complete", "completed_at", "position")
        read_only_fields = fields


class EmployeeLifecycleChecklistSerializer(serializers.ModelSerializer):
    employee_name = serializers.SerializerMethodField()
    items = EmployeeLifecycleChecklistItemSerializer(many=True, read_only=True)
    is_ready_to_complete = serializers.BooleanField(read_only=True)

    class Meta:
        model = EmployeeLifecycleChecklist
        fields = ("id", "employee", "employee_name", "kind", "status", "items", "is_ready_to_complete", "created_at", "completed_at")
        read_only_fields = fields

    def get_employee_name(self, obj):
        name = " ".join(part for part in (obj.employee.user.first_name, obj.employee.user.last_name) if part)
        return name or obj.employee.user.email


class EmployeeLifecycleChecklistCreateSerializer(serializers.Serializer):
    employee = serializers.PrimaryKeyRelatedField(queryset=Employee.objects.none())
    kind = serializers.ChoiceField(choices=EmployeeLifecycleChecklist.Kind.choices)
    template = serializers.PrimaryKeyRelatedField(
        queryset=EmployeeLifecycleChecklistTemplate.objects.none(), required=False, allow_null=True,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = Employee.objects.filter(organization=self.context["organization"])
        self.fields["template"].queryset = EmployeeLifecycleChecklistTemplate.objects.filter(organization=self.context["organization"])

    def validate(self, attrs):
        template = attrs.get("template")
        if template and template.kind != attrs["kind"]:
            raise serializers.ValidationError({"template": "Choose a template with the same checklist type."})
        if EmployeeLifecycleChecklist.objects.filter(employee=attrs["employee"], kind=attrs["kind"]).exists():
            raise serializers.ValidationError({"kind": "A checklist of this type already exists for this employee."})
        return attrs


class EmployeeLifecycleChecklistItemUpdateSerializer(serializers.Serializer):
    is_complete = serializers.BooleanField()


class EmployeeOffboardSerializer(serializers.Serializer):
    checklist_id = serializers.UUIDField()


class EmployeeLifecycleChecklistTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeLifecycleChecklistTemplate
        fields = ("id", "name", "kind", "checklist_titles", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_name(self, value):
        return value.strip()

    def validate_checklist_titles(self, values):
        if not isinstance(values, list) or not 1 <= len(values) <= 30:
            raise serializers.ValidationError("Provide between 1 and 30 checklist steps.")
        cleaned = []
        for value in values:
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 180:
                raise serializers.ValidationError("Each step must contain 1 to 180 characters.")
            cleaned.append(value.strip())
        if len({value.casefold() for value in cleaned}) != len(cleaned):
            raise serializers.ValidationError("Checklist step titles must be unique.")
        return cleaned

    def validate(self, attrs):
        organization = self.context["organization"]
        name = attrs.get("name", self.instance.name if self.instance else "")
        kind = attrs.get("kind", self.instance.kind if self.instance else "")
        existing = EmployeeLifecycleChecklistTemplate.objects.filter(
            organization=organization, kind=kind, name__iexact=name,
        )
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError({"name": "A template with this name and type already exists."})
        return attrs


class ManagerEmployeeCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    designation = serializers.CharField(max_length=120, required=False, allow_blank=True)
    team_id = serializers.UUIDField(required=False, allow_null=True)

    def validate_email(self, value):
        user = get_user_model().objects.filter(email__iexact=value.strip()).first()
        if user is None or not user.is_active or not user.is_email_verified:
            raise serializers.ValidationError("Use an existing account with a verified email address.")
        organization = self.context["organization"]
        if Employee.objects.filter(organization=organization, user=user).exists():
            raise serializers.ValidationError("This account already has an employee profile.")
        membership = OrganizationMembership.objects.filter(organization=organization, user=user).first()
        if membership and (
            not membership.is_active or membership.role != OrganizationMembership.Role.EMPLOYEE
        ):
            raise serializers.ValidationError("This account cannot be added as an employee.")
        return user

    def validate(self, attrs):
        organization = self.context["organization"]
        manager = self.context["request"].user
        managed_teams = Team.objects.filter(organization=organization, manager__user=manager).order_by("id")
        team_id = attrs.get("team_id")
        if team_id:
            team = managed_teams.filter(id=team_id).first()
            if team is None:
                raise serializers.ValidationError({"team_id": "Choose one of your managed teams."})
        else:
            if not managed_teams.exists():
                raise serializers.ValidationError({"team_id": "Create a team managed by you before adding employees."})
            if managed_teams.count() > 1:
                raise serializers.ValidationError({"team_id": "Choose the managed team for this employee."})
            team = managed_teams.first()
        attrs["team"] = team
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        organization = self.context["organization"]
        user = validated_data["email"]
        manager = self.context["request"].user
        team = validated_data["team"]

        # Serializing additions on the organization row keeps generated IDs unique
        # even when two managers submit at the same time.
        Organization.objects.select_for_update().get(pk=organization.pk)
        team = Team.objects.select_for_update().get(
            organization=organization, manager__user=manager, id=team.id
        )

        membership, membership_created = OrganizationMembership.objects.get_or_create(
            organization=organization,
            user=user,
            defaults={"role": OrganizationMembership.Role.EMPLOYEE, "is_active": True},
        )
        if not membership.is_active or membership.role != OrganizationMembership.Role.EMPLOYEE:
            raise serializers.ValidationError({"email": "This account cannot be added as an employee."})
        if membership_created:
            record_audit_event(
                organization=organization,
                actor=manager,
                action="membership.created",
                target_type="OrganizationMembership",
                target_id=membership.id,
                metadata={"role": membership.role, "is_active": membership.is_active},
            )

        employee_number = 1
        while Employee.objects.filter(
            organization=organization,
            employee_code__iexact=f"EMP-{employee_number:04d}",
        ).exists():
            employee_number += 1
        employee = Employee.objects.create(
            organization=organization,
            user=user,
            employee_code=f"EMP-{employee_number:04d}",
            designation=validated_data.get("designation", "").strip(),
        )
        record_audit_event(
            organization=organization,
            actor=manager,
            action="employee.created",
            target_type="Employee",
            target_id=employee.id,
            metadata={"status": employee.status},
        )
        team_membership = TeamMembership.objects.create(team=team, employee=employee)
        record_audit_event(
            organization=organization,
            actor=manager,
            action="team.employee_added",
            target_type="TeamMembership",
            target_id=team_membership.id,
            metadata={"team_id": str(team.id)},
        )
        return employee


class TeamSerializer(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(
        source="department",
        queryset=Department.objects.none(),
        required=False,
        allow_null=True,
    )
    manager_id = serializers.PrimaryKeyRelatedField(
        source="manager",
        queryset=Employee.objects.none(),
        required=False,
        allow_null=True,
    )
    team_lead_id = serializers.PrimaryKeyRelatedField(
        source="team_lead",
        queryset=Employee.objects.none(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Team
        fields = ("id", "name", "department_id", "manager_id", "team_lead_id", "created_at")
        read_only_fields = ("id", "team_lead_id", "created_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context["organization"]
        self.fields["department_id"].queryset = Department.objects.filter(organization=organization)
        self.fields["manager_id"].queryset = Employee.objects.filter(organization=organization, status=Employee.Status.ACTIVE)

    def validate_name(self, value):
        return value.strip()

    def validate(self, attrs):
        name = attrs.get("name", self.instance.name if self.instance else "")
        duplicate = Team.objects.filter(
            organization=self.context["organization"],
            name__iexact=name,
        ).exclude(id=self.instance.id if self.instance else None).exists()
        if duplicate:
            raise serializers.ValidationError({"name": "A team with this name already exists."})
        manager = attrs.get("manager")
        if manager:
            manager_role = OrganizationMembership.objects.filter(
                organization=self.context["organization"],
                user=manager.user,
                is_active=True,
                role__in=(OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD),
            ).exists()
            if not manager_role:
                raise serializers.ValidationError({"manager_id": "Team managers need a manager or team-lead organization role."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        team = Team.objects.create(organization=self.context["organization"], **validated_data)
        record_audit_event(
            organization=team.organization,
            actor=self.context["request"].user,
            action="team.created",
            target_type="Team",
            target_id=team.id,
            metadata={"manager_id": str(team.manager_id) if team.manager_id else None},
        )
        return team

    @transaction.atomic
    def update(self, instance, validated_data):
        team = super().update(instance, validated_data)
        record_audit_event(
            organization=team.organization,
            actor=self.context["request"].user,
            action="team.updated",
            target_type="Team",
            target_id=team.id,
            metadata={"changed_fields": sorted(validated_data)},
        )
        return team


class TeamMembershipSerializer(serializers.ModelSerializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee",
        queryset=Employee.objects.none(),
    )

    class Meta:
        model = TeamMembership
        fields = ("id", "employee_id", "created_at")
        read_only_fields = ("id", "created_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee_id"].queryset = Employee.objects.filter(
            organization=self.context["organization"],
            status=Employee.Status.ACTIVE,
        )

    def validate_employee_id(self, employee):
        if TeamMembership.objects.filter(team=self.context["team"], employee=employee).exists():
            raise serializers.ValidationError("Employee is already a member of this team.")
        return employee

    @transaction.atomic
    def create(self, validated_data):
        team_membership = TeamMembership.objects.create(team=self.context["team"], **validated_data)
        record_audit_event(
            organization=team_membership.team.organization,
            actor=self.context["request"].user,
            action="team.employee_added",
            target_type="TeamMembership",
            target_id=team_membership.id,
            metadata={"team_id": str(team_membership.team_id)},
        )
        return team_membership
