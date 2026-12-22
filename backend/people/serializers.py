from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers

from organizations.models import OrganizationMembership
from people.models import Department, Employee, Team, TeamMembership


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

    def create(self, validated_data):
        return Department.objects.create(organization=self.context["organization"], **validated_data)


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
            "department_id", "designation", "joining_date", "status", "created_at",
        )
        read_only_fields = ("id", "email", "first_name", "last_name", "created_at")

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

    def create(self, validated_data):
        return Employee.objects.create(organization=self.context["organization"], **validated_data)

    @transaction.atomic
    def update(self, instance, validated_data):
        employee = super().update(instance, validated_data)
        if "status" in validated_data:
            OrganizationMembership.objects.filter(
                organization=employee.organization,
                user=employee.user,
            ).update(is_active=employee.status == Employee.Status.ACTIVE)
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

    class Meta:
        model = Team
        fields = ("id", "name", "department_id", "manager_id", "created_at")
        read_only_fields = ("id", "created_at")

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

    def create(self, validated_data):
        return Team.objects.create(organization=self.context["organization"], **validated_data)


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

    def create(self, validated_data):
        return TeamMembership.objects.create(team=self.context["team"], **validated_data)
