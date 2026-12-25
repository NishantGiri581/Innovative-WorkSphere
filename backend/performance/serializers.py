from django.utils import timezone
from rest_framework import serializers

from audit.services import record_audit_event
from organizations.models import OrganizationMembership
from people.models import Employee
from people.permissions import managed_teams_for
from performance.models import PerformanceGoal, PerformanceReview


class PerformanceReviewSerializer(serializers.ModelSerializer):
    employee_id = serializers.PrimaryKeyRelatedField(source="employee", queryset=Employee.objects.none())
    employee_name = serializers.SerializerMethodField()
    reviewer_name = serializers.CharField(source="reviewer.get_full_name", read_only=True)
    rating = serializers.IntegerField(min_value=1, max_value=5, allow_null=True, required=False)

    class Meta:
        model = PerformanceReview
        fields = ("id", "employee_id", "employee_name", "reviewer_name", "period_start", "period_end", "rating", "summary", "strengths", "development_areas", "status", "shared_at", "acknowledged_at", "created_at", "updated_at")
        read_only_fields = ("id", "employee_name", "reviewer_name", "status", "shared_at", "acknowledged_at", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context["organization"]
        self.fields["employee_id"].queryset = Employee.objects.filter(organization=organization, status=Employee.Status.ACTIVE)

    def get_employee_name(self, review):
        return review.employee.user.get_full_name() or review.employee.user.email

    def validate_summary(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a review summary.")
        return value

    def validate(self, attrs):
        start = attrs.get("period_start", getattr(self.instance, "period_start", None))
        end = attrs.get("period_end", getattr(self.instance, "period_end", None))
        if start and end and end < start:
            raise serializers.ValidationError({"period_end": "Review period must end on or after it starts."})
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        if employee and start and end:
            duplicates = PerformanceReview.objects.filter(organization=self.context["organization"], employee=employee, period_start=start, period_end=end)
            if self.instance:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError({"period_end": "A review already exists for this employee and period."})
        return attrs

    def create(self, validated_data):
        membership = self.context["membership"]
        employee = validated_data["employee"]
        if membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD) and not employee.team_memberships.filter(team__in=managed_teams_for(membership.user)).exists():
            raise serializers.ValidationError({"employee_id": "Choose an employee in a team you manage."})
        review = PerformanceReview.objects.create(
            organization=self.context["organization"], reviewer=self.context["request"].user, **validated_data
        )
        record_audit_event(organization=review.organization, actor=review.reviewer, action="performance.review_created", target_type="PerformanceReview", target_id=review.id, metadata={"employee_id": str(employee.id), "status": review.status})
        return review


class PerformanceGoalSerializer(serializers.ModelSerializer):
    employee_id = serializers.PrimaryKeyRelatedField(source="employee", queryset=Employee.objects.none())
    employee_name = serializers.SerializerMethodField()

    class Meta:
        model = PerformanceGoal
        fields = ("id", "employee_id", "employee_name", "title", "description", "start_date", "due_date", "progress", "status", "created_at", "updated_at")
        read_only_fields = ("id", "employee_name", "status", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee_id"].queryset = Employee.objects.filter(organization=self.context["organization"], status=Employee.Status.ACTIVE)

    def get_employee_name(self, goal):
        return goal.employee.user.get_full_name() or goal.employee.user.email

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a goal title.")
        return value

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if start and due and due < start:
            raise serializers.ValidationError({"due_date": "Goal due date must be on or after its start date."})
        membership = self.context["membership"]
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        if employee and membership.role == OrganizationMembership.Role.EMPLOYEE and employee.user_id != membership.user_id:
            raise serializers.ValidationError({"employee_id": "Employees can manage goals only for themselves."})
        if employee and membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD) and employee.user_id != membership.user_id and not employee.team_memberships.filter(team__in=managed_teams_for(membership.user)).exists():
            raise serializers.ValidationError({"employee_id": "Choose an employee in a team you manage."})
        if attrs.get("progress") == 100:
            attrs["status"] = PerformanceGoal.Status.COMPLETED
        return attrs

    def create(self, validated_data):
        membership = self.context["membership"]
        employee = validated_data["employee"]
        if membership.role == OrganizationMembership.Role.EMPLOYEE:
            if employee.user_id != membership.user_id:
                raise serializers.ValidationError({"employee_id": "Employees can create goals only for themselves."})
        elif membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD) and employee.user_id != membership.user_id:
            if not employee.team_memberships.filter(team__in=managed_teams_for(membership.user)).exists():
                raise serializers.ValidationError({"employee_id": "Choose an employee in a team you manage."})
        goal = PerformanceGoal.objects.create(organization=self.context["organization"], created_by=self.context["request"].user, **validated_data)
        record_audit_event(organization=goal.organization, actor=goal.created_by, action="performance.goal_created", target_type="PerformanceGoal", target_id=goal.id, metadata={"employee_id": str(employee.id)})
        return goal


class PerformanceReviewActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=("share", "acknowledge"))
