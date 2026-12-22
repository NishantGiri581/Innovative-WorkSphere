from rest_framework import serializers

from people.models import Employee, TeamMembership
from tasks.models import Task, TaskSubmission, TaskTransition


class TaskSerializer(serializers.ModelSerializer):
    assigned_to_id = serializers.PrimaryKeyRelatedField(source="assigned_to", queryset=Employee.objects.none())
    assigned_to_name = serializers.CharField(source="assigned_to.user.get_full_name", read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)
    latest_evidence = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = (
            "id", "title", "description", "assigned_to_id", "assigned_to_name", "created_by_email",
            "priority", "status", "starts_at", "deadline", "estimated_hours", "approval_required",
            "created_at", "updated_at", "latest_evidence",
        )
        read_only_fields = ("id", "status", "created_at", "updated_at", "created_by_email", "assigned_to_name", "latest_evidence")

    def get_latest_evidence(self, task):
        if task.status != Task.Status.SUBMITTED_FOR_REVIEW:
            return None
        return task.submissions.order_by("-created_at", "-id").values_list("evidence", flat=True).first()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        org = self.context["organization"]
        queryset = Employee.objects.filter(organization=org, status=Employee.Status.ACTIVE)
        membership = self.context["membership"]
        if membership.role in ("MANAGER", "TEAM_LEAD"):
            queryset = queryset.filter(team_memberships__team__manager__user=membership.user).distinct()
        self.fields["assigned_to_id"].queryset = queryset

    def validate(self, attrs):
        assigned = attrs.get("assigned_to", getattr(self.instance, "assigned_to", None))
        if assigned and assigned.organization_id != self.context["organization"].id:
            raise serializers.ValidationError({"assigned_to_id": "Assignee must belong to this organization."})
        if attrs.get("deadline") and attrs.get("starts_at") and attrs["deadline"] < attrs["starts_at"]:
            raise serializers.ValidationError({"deadline": "Deadline must be after the start time."})
        return attrs

    def create(self, validated_data):
        task = Task.objects.create(
            organization=self.context["organization"], created_by=self.context["request"].user, **validated_data
        )
        TaskTransition.objects.create(
            task=task, actor=self.context["request"].user, from_status="", to_status=Task.Status.ASSIGNED
        )
        return task


class SubmissionSerializer(serializers.ModelSerializer):
    submitted_by_email = serializers.EmailField(source="submitted_by.user.email", read_only=True)

    class Meta:
        model = TaskSubmission
        fields = ("id", "evidence", "submitted_by_email", "created_at")
        read_only_fields = fields


class TransitionSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True)
    evidence = serializers.CharField(source="submission.evidence", read_only=True, allow_null=True)

    class Meta:
        model = TaskTransition
        fields = ("id", "from_status", "to_status", "comment", "evidence", "actor_email", "created_at")
        read_only_fields = fields
