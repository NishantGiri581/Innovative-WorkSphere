from django.db import transaction
from rest_framework import serializers

from audit.services import record_audit_event
from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from people.permissions import managed_teams_for
from projects.models import Project
from tasks.models import Task, TaskChecklistItem, TaskDependency, TaskSubmission, TaskTemplate, TaskTemplateChecklistItem, TaskTransition


class TaskTemplateChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskTemplateChecklistItem
        fields = ("id", "title", "position")
        read_only_fields = fields


class TaskTemplateSerializer(serializers.ModelSerializer):
    team_id = serializers.PrimaryKeyRelatedField(source="team", queryset=Team.objects.none())
    team_name = serializers.CharField(source="team.name", read_only=True)
    checklist_items = TaskTemplateChecklistItemSerializer(many=True, read_only=True)
    checklist_titles = serializers.ListField(
        child=serializers.CharField(max_length=200), write_only=True, required=False, max_length=30
    )

    class Meta:
        model = TaskTemplate
        fields = (
            "id", "name", "team_id", "team_name", "title", "description", "priority",
            "estimated_hours", "approval_required", "checklist_items", "checklist_titles", "created_at", "updated_at",
        )
        read_only_fields = ("id", "team_name", "created_at", "updated_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        membership = self.context["membership"]
        teams = Team.objects.filter(organization=self.context["organization"])
        if membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            teams = teams.filter(id__in=managed_teams_for(membership.user).values("id"))
        self.fields["team_id"].queryset = teams

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Template name cannot be empty.")
        return value

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Task title cannot be empty.")
        return value

    def validate_checklist_titles(self, values):
        cleaned = [value.strip() for value in values]
        if any(not value for value in cleaned):
            raise serializers.ValidationError("Checklist item titles cannot be empty.")
        return cleaned

    def validate(self, attrs):
        team = attrs.get("team", self.instance.team if self.instance else None)
        name = attrs.get("name", self.instance.name if self.instance else "")
        if team and TaskTemplate.objects.filter(team=team, name__iexact=name).exclude(id=getattr(self.instance, "id", None)).exists():
            raise serializers.ValidationError({"name": "A template with this name already exists for the team."})
        return attrs

    def _save_checklist(self, template, titles):
        if titles is None:
            return
        template.checklist_items.all().delete()
        TaskTemplateChecklistItem.objects.bulk_create([
            TaskTemplateChecklistItem(template=template, title=title, position=index)
            for index, title in enumerate(titles)
        ])

    @transaction.atomic
    def create(self, validated_data):
        titles = validated_data.pop("checklist_titles", [])
        template = TaskTemplate.objects.create(
            created_by=self.context["request"].user, **validated_data
        )
        self._save_checklist(template, titles)
        record_audit_event(
            organization=template.team.organization, actor=self.context["request"].user,
            action="task.template_created", target_type="TaskTemplate", target_id=template.id,
            metadata={"team_id": str(template.team_id)},
        )
        return template

    @transaction.atomic
    def update(self, instance, validated_data):
        titles = validated_data.pop("checklist_titles", None)
        template = super().update(instance, validated_data)
        self._save_checklist(template, titles)
        record_audit_event(
            organization=template.team.organization, actor=self.context["request"].user,
            action="task.template_updated", target_type="TaskTemplate", target_id=template.id,
            metadata={"changed_fields": sorted(validated_data) + (["checklist_titles"] if titles is not None else [])},
        )
        return template


class TaskDependencySerializer(serializers.ModelSerializer):
    depends_on_id = serializers.PrimaryKeyRelatedField(source="depends_on", queryset=Task.objects.none())
    depends_on_title = serializers.CharField(source="depends_on.title", read_only=True)
    depends_on_status = serializers.CharField(source="depends_on.status", read_only=True)

    class Meta:
        model = TaskDependency
        fields = ("id", "depends_on_id", "depends_on_title", "depends_on_status", "created_at")
        read_only_fields = ("id", "depends_on_title", "depends_on_status", "created_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        membership = self.context.get("membership")
        if organization and membership:
            queryset = Task.objects.filter(organization=organization)
            if membership.role in ("MANAGER", "TEAM_LEAD"):
                queryset = queryset.filter(assigned_to__team_memberships__team__in=managed_teams_for(membership.user)).distinct()
            self.fields["depends_on_id"].queryset = queryset

    def validate(self, attrs):
        task = self.context["task"]
        depends_on = attrs["depends_on"]
        if task.id == depends_on.id:
            raise serializers.ValidationError({"depends_on_id": "A task cannot depend on itself."})
        if not task.project_id or task.project_id != depends_on.project_id:
            raise serializers.ValidationError({"depends_on_id": "Task dependencies must be in the same project."})
        if task.status != Task.Status.ASSIGNED:
            raise serializers.ValidationError({"task": "Dependencies can only be changed before work is accepted."})
        if depends_on.status == Task.Status.CANCELLED:
            raise serializers.ValidationError({"depends_on_id": "A cancelled task cannot be a prerequisite."})
        if TaskDependency.objects.filter(task=task, depends_on=depends_on).exists():
            raise serializers.ValidationError({"depends_on_id": "This prerequisite is already linked."})

        seen = set()
        pending = [depends_on.id]
        while pending:
            candidate_id = pending.pop()
            if candidate_id == task.id:
                raise serializers.ValidationError({"depends_on_id": "This dependency would create a task cycle."})
            if candidate_id in seen:
                continue
            seen.add(candidate_id)
            pending.extend(TaskDependency.objects.filter(task_id=candidate_id).values_list("depends_on_id", flat=True))
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        dependency = TaskDependency.objects.create(
            task=self.context["task"], created_by=self.context["request"].user, **validated_data
        )
        record_audit_event(
            organization=dependency.task.organization,
            actor=self.context["request"].user,
            action="task.dependency_added",
            target_type="Task",
            target_id=dependency.task_id,
            metadata={"depends_on_task_id": str(dependency.depends_on_id)},
        )
        return dependency


class TaskChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskChecklistItem
        fields = ("id", "title", "is_completed", "position", "created_at", "updated_at")
        read_only_fields = fields


class TaskSerializer(serializers.ModelSerializer):
    title = serializers.CharField(max_length=200, required=False)
    template_id = serializers.PrimaryKeyRelatedField(source="template", queryset=TaskTemplate.objects.none(), required=False, allow_null=True, write_only=True)
    template_name = serializers.CharField(source="template.name", read_only=True, allow_null=True)
    assigned_to_id = serializers.PrimaryKeyRelatedField(source="assigned_to", queryset=Employee.objects.none())
    project_id = serializers.PrimaryKeyRelatedField(source="project", queryset=Project.objects.none(), required=False, allow_null=True)
    project_name = serializers.CharField(source="project.name", read_only=True, allow_null=True)
    assigned_to_name = serializers.CharField(source="assigned_to.user.get_full_name", read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)
    latest_evidence = serializers.SerializerMethodField()
    dependencies = TaskDependencySerializer(many=True, read_only=True)
    blocked_by_dependencies = serializers.SerializerMethodField()
    unmet_dependency_count = serializers.SerializerMethodField()
    checklist_items = TaskChecklistItemSerializer(many=True, read_only=True)

    class Meta:
        model = Task
        fields = (
            "id", "title", "description", "assigned_to_id", "assigned_to_name", "project_id", "project_name", "template_id", "template_name", "created_by_email",
            "priority", "status", "starts_at", "deadline", "estimated_hours", "approval_required",
            "created_at", "updated_at", "latest_evidence", "dependencies", "blocked_by_dependencies", "unmet_dependency_count", "checklist_items",
        )
        read_only_fields = ("id", "status", "created_at", "updated_at", "created_by_email", "assigned_to_name", "latest_evidence")

    def get_latest_evidence(self, task):
        if task.status != Task.Status.SUBMITTED_FOR_REVIEW:
            return None
        return task.submissions.order_by("-created_at", "-id").values_list("evidence", flat=True).first()

    def get_unmet_dependency_count(self, task):
        return sum(1 for dependency in task.dependencies.all() if dependency.depends_on.status != Task.Status.APPROVED)

    def get_blocked_by_dependencies(self, task):
        return self.get_unmet_dependency_count(task) > 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        org = self.context["organization"]
        queryset = Employee.objects.filter(organization=org, status=Employee.Status.ACTIVE)
        membership = self.context["membership"]
        if membership.role in ("MANAGER", "TEAM_LEAD"):
            queryset = queryset.filter(team_memberships__team__in=managed_teams_for(membership.user)).distinct()
        self.fields["assigned_to_id"].queryset = queryset
        projects = Project.objects.filter(team__organization=org)
        templates = TaskTemplate.objects.filter(team__organization=org)
        if membership.role in ("MANAGER", "TEAM_LEAD"):
            projects = projects.filter(team__in=managed_teams_for(membership.user))
            templates = templates.filter(team__in=managed_teams_for(membership.user))
        self.fields["project_id"].queryset = projects
        self.fields["template_id"].queryset = templates

    def validate(self, attrs):
        template = attrs.get("template")
        if template:
            for field in ("title", "description", "priority", "estimated_hours", "approval_required"):
                if field not in self.initial_data:
                    attrs[field] = getattr(template, field)
        elif not attrs.get("title", "").strip():
            raise serializers.ValidationError({"title": "Enter a task title or choose a template."})
        assigned = attrs.get("assigned_to", getattr(self.instance, "assigned_to", None))
        if assigned and assigned.organization_id != self.context["organization"].id:
            raise serializers.ValidationError({"assigned_to_id": "Assignee must belong to this organization."})
        if attrs.get("deadline") and attrs.get("starts_at") and attrs["deadline"] < attrs["starts_at"]:
            raise serializers.ValidationError({"deadline": "Deadline must be after the start time."})
        project = attrs.get("project", getattr(self.instance, "project", None))
        if project and assigned and not TeamMembership.objects.filter(team=project.team, employee=assigned).exists():
            raise serializers.ValidationError({"project_id": "The assignee must belong to the project's team."})
        if template and assigned and not TeamMembership.objects.filter(team=template.team, employee=assigned).exists():
            raise serializers.ValidationError({"template_id": "The assignee must belong to the template's team."})
        if template and project and template.team_id != project.team_id:
            raise serializers.ValidationError({"project_id": "The selected project and task template must belong to the same team."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        template = validated_data.get("template")
        task = Task.objects.create(
            organization=self.context["organization"], created_by=self.context["request"].user, **validated_data
        )
        if template:
            TaskChecklistItem.objects.bulk_create([
                TaskChecklistItem(task=task, title=item.title, position=item.position, created_by=self.context["request"].user)
                for item in template.checklist_items.all()
            ])
        TaskTransition.objects.create(
            task=task, actor=self.context["request"].user, from_status="", to_status=Task.Status.ASSIGNED
        )
        record_audit_event(
            organization=task.organization,
            actor=self.context["request"].user,
            action="task.assigned",
            target_type="Task",
            target_id=task.id,
            metadata={"status": task.status},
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
