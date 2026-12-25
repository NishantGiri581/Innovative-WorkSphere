from django.db import transaction
from rest_framework import serializers

from audit.services import record_audit_event
from organizations.models import OrganizationMembership
from people.models import Team
from people.permissions import managed_teams_for
from projects.models import Project, ProjectMilestone


class ProjectMilestoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectMilestone
        fields = ("id", "title", "description", "status", "due_date", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Milestone title cannot be empty.")
        return value

    def validate_due_date(self, value):
        project = self.context["project"]
        if value and project.start_date and value < project.start_date:
            raise serializers.ValidationError("Milestone due date cannot be before the project start date.")
        if value and project.due_date and value > project.due_date:
            raise serializers.ValidationError("Milestone due date cannot be after the project due date.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        milestone = ProjectMilestone.objects.create(
            project=self.context["project"], created_by=self.context["request"].user, **validated_data
        )
        record_audit_event(
            organization=milestone.project.team.organization,
            actor=self.context["request"].user,
            action="project.milestone_created",
            target_type="ProjectMilestone",
            target_id=milestone.id,
            metadata={"project_id": str(milestone.project_id), "status": milestone.status},
        )
        return milestone

    @transaction.atomic
    def update(self, instance, validated_data):
        milestone = super().update(instance, validated_data)
        record_audit_event(
            organization=milestone.project.team.organization,
            actor=self.context["request"].user,
            action="project.milestone_updated",
            target_type="ProjectMilestone",
            target_id=milestone.id,
            metadata={"project_id": str(milestone.project_id), "changed_fields": sorted(validated_data), "status": milestone.status},
        )
        return milestone


class ProjectSerializer(serializers.ModelSerializer):
    team_id = serializers.PrimaryKeyRelatedField(source="team", queryset=Team.objects.none())
    team_name = serializers.CharField(source="team.name", read_only=True)
    task_count = serializers.IntegerField(read_only=True, default=0)
    completed_task_count = serializers.IntegerField(read_only=True, default=0)
    cancelled_task_count = serializers.IntegerField(read_only=True, default=0)
    progress_percent = serializers.SerializerMethodField()
    milestones = ProjectMilestoneSerializer(many=True, read_only=True)

    class Meta:
        model = Project
        fields = (
            "id", "name", "description", "team_id", "team_name", "status",
            "start_date", "due_date", "task_count", "completed_task_count", "cancelled_task_count",
            "progress_percent", "milestones", "created_at", "updated_at",
        )
        read_only_fields = ("id", "team_name", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        membership = self.context["membership"]
        teams = Team.objects.filter(organization=self.context["organization"])
        if membership.role in {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}:
            teams = teams.filter(id__in=managed_teams_for(membership.user).values("id"))
        self.fields["team_id"].queryset = teams

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Project name cannot be empty.")
        return value

    def get_progress_percent(self, project):
        task_count = getattr(project, "task_count", 0)
        completed_count = getattr(project, "completed_task_count", 0)
        cancelled_count = getattr(project, "cancelled_task_count", 0)
        expected_task_count = task_count - cancelled_count
        if expected_task_count <= 0:
            return 0
        return round(completed_count * 100 / expected_task_count)

    def validate(self, attrs):
        team = attrs.get("team", self.instance.team if self.instance else None)
        name = attrs.get("name", self.instance.name if self.instance else "")
        instance_id = self.instance.id if self.instance else None
        if team and Project.objects.filter(team=team, name__iexact=name).exclude(id=instance_id).exists():
            raise serializers.ValidationError({"name": "A project with this name already exists for this team."})
        start_date = attrs.get("start_date", self.instance.start_date if self.instance else None)
        due_date = attrs.get("due_date", self.instance.due_date if self.instance else None)
        if start_date and due_date and due_date < start_date:
            raise serializers.ValidationError({"due_date": "Due date must be on or after the start date."})
        if self.instance:
            milestones = ProjectMilestone.objects.filter(project=self.instance, due_date__isnull=False)
            if start_date and milestones.filter(due_date__lt=start_date).exists():
                raise serializers.ValidationError({"start_date": "Project start date cannot be after an existing milestone due date."})
            if due_date and milestones.filter(due_date__gt=due_date).exists():
                raise serializers.ValidationError({"due_date": "Project due date cannot be before an existing milestone due date."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        project = Project.objects.create(created_by=self.context["request"].user, **validated_data)
        record_audit_event(
            organization=project.team.organization,
            actor=self.context["request"].user,
            action="project.created",
            target_type="Project",
            target_id=project.id,
            metadata={"team_id": str(project.team_id), "status": project.status},
        )
        return project

    @transaction.atomic
    def update(self, instance, validated_data):
        project = super().update(instance, validated_data)
        record_audit_event(
            organization=project.team.organization,
            actor=self.context["request"].user,
            action="project.updated",
            target_type="Project",
            target_id=project.id,
            metadata={"changed_fields": sorted(validated_data), "status": project.status},
        )
        return project
