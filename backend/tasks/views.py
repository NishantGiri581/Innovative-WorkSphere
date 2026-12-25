from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import Max
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for
from notifications.models import Notification
from notifications.services import create_notification
from tasks.models import Task, TaskChecklistItem, TaskDependency, TaskTemplate
from tasks.serializers import SubmissionSerializer, TaskChecklistItemSerializer, TaskDependencySerializer, TaskSerializer, TaskTemplateSerializer, TransitionSerializer
from tasks.services import can_manage_task, transition_task

MANAGEMENT_ROLES = {OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN}
LEAD_ROLES = {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}


class OrganizationTaskMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        try:
            self.membership = OrganizationMembership.objects.get(organization=self.organization, user=request.user, is_active=True)
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None

    def get_serializer_context(self):
        return {"request": self.request, "view": self, "organization": self.organization, "membership": self.membership}

    def scoped_tasks(self):
        queryset = Task.objects.filter(organization=self.organization).select_related("assigned_to__user", "created_by", "project", "template").prefetch_related(
            "dependencies__depends_on", "checklist_items"
        )
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            queryset = queryset.filter(assigned_to__user=self.request.user)
        elif self.membership.role in LEAD_ROLES:
            queryset = queryset.filter(assigned_to__team_memberships__team__in=managed_teams_for(self.request.user)).distinct()
        return queryset


class TaskListCreateView(OrganizationTaskMixin, generics.ListCreateAPIView):
    serializer_class = TaskSerializer

    def get_queryset(self):
        return self.scoped_tasks()

    def create(self, request, *args, **kwargs):
        if self.membership.role not in MANAGEMENT_ROLES | LEAD_ROLES:
            raise PermissionDenied("Your organization role cannot create tasks.")
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def perform_create(self, serializer):
        task = serializer.save()
        create_notification(
            organization=self.organization,
            recipient=task.assigned_to.user,
            kind=Notification.Kind.TASK_ASSIGNED,
            event_key=f"task-assigned:{task.id}",
            title="A task was assigned to you",
            body=task.title,
        )
        from automation.models import AutomationRule
        from automation.services import execute_task_event

        execute_task_event(
            task=task,
            trigger=AutomationRule.Trigger.TASK_ASSIGNED,
            source_event_key=task.id,
        )


class TaskDetailView(OrganizationTaskMixin, generics.RetrieveAPIView):
    serializer_class = TaskSerializer
    lookup_url_kwarg = "task_id"

    def get_queryset(self):
        return self.scoped_tasks()


class TaskTemplateMixin(OrganizationTaskMixin):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            raise PermissionDenied("Task templates are available to managers only.")

    def scoped_templates(self):
        templates = TaskTemplate.objects.filter(team__organization=self.organization).select_related("team", "created_by").prefetch_related("checklist_items")
        if self.membership.role in LEAD_ROLES:
            templates = templates.filter(team__in=managed_teams_for(self.request.user))
        return templates


class TaskTemplateListCreateView(TaskTemplateMixin, generics.ListCreateAPIView):
    serializer_class = TaskTemplateSerializer

    def get_queryset(self):
        return self.scoped_templates()


class TaskTemplateDetailView(TaskTemplateMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = TaskTemplateSerializer
    lookup_url_kwarg = "template_id"

    def get_queryset(self):
        return self.scoped_templates()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        record_audit_event(
            organization=instance.team.organization, actor=request.user,
            action="task.template_deleted", target_type="TaskTemplate", target_id=instance.id,
            metadata={"team_id": str(instance.team_id)},
        )
        return super().destroy(request, *args, **kwargs)


class TaskActionView(OrganizationTaskMixin, APIView):
    action = ""

    def post(self, request, organization_id, task_id):
        task = get_object_or_404(Task.objects.select_related("assigned_to"), id=task_id, organization=self.organization)
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE and task.assigned_to.user_id != request.user.id:
            raise NotFound("Task not found.")
        if self.membership.role in LEAD_ROLES and not can_manage_task(request.user, self.membership, task):
            raise NotFound("Task not found.")
        comment, evidence = request.data.get("comment", ""), request.data.get("evidence")
        if not isinstance(comment, str):
            raise ValidationError({"comment": "Must be a string."})
        if self.action == "submit" and (not isinstance(evidence, str) or not evidence.strip()):
            raise ValidationError({"evidence": "Evidence is required."})
        try:
            task = transition_task(task_id=task.id, organization=self.organization, actor=request.user,
                                   membership=self.membership, action=self.action, comment=comment, evidence=evidence)
        except ValueError as exc:
            raise ValidationError({"evidence": str(exc)}) from exc
        return Response(TaskSerializer(task, context=self.get_serializer_context()).data)


class TaskHistoryView(OrganizationTaskMixin, APIView):
    def get(self, request, organization_id, task_id):
        task = get_object_or_404(self.scoped_tasks(), id=task_id)
        return Response(TransitionSerializer(task.transitions.select_related("actor", "submission").all(), many=True).data)


class TaskSubmissionListView(OrganizationTaskMixin, APIView):
    def get(self, request, organization_id, task_id):
        task = get_object_or_404(self.scoped_tasks(), id=task_id)
        items = task.submissions.select_related("submitted_by__user").all()
        return Response(SubmissionSerializer(items, many=True).data)


class TaskDependencyMixin(OrganizationTaskMixin):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.task = get_object_or_404(self.scoped_tasks(), id=self.kwargs["task_id"])

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["task"] = self.task
        return context

    def check_write_permission(self):
        if self.membership.role not in MANAGEMENT_ROLES | LEAD_ROLES:
            raise PermissionDenied("Your organization role cannot manage task dependencies.")


class TaskDependencyListCreateView(TaskDependencyMixin, generics.ListCreateAPIView):
    serializer_class = TaskDependencySerializer

    def get_queryset(self):
        return self.task.dependencies.select_related("depends_on")

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        self.check_write_permission()
        self.task = Task.objects.select_for_update().get(id=self.task.id, organization=self.organization)
        if self.task.project_id:
            list(Task.objects.select_for_update().filter(project_id=self.task.project_id).order_by("id").values_list("id", flat=True))
        return super().create(request, *args, **kwargs)


class TaskDependencyDetailView(TaskDependencyMixin, APIView):
    @transaction.atomic
    def delete(self, request, organization_id, task_id, dependency_id):
        self.check_write_permission()
        self.task = Task.objects.select_for_update().get(id=self.task.id, organization=self.organization)
        if self.task.status != Task.Status.ASSIGNED:
            raise ValidationError({"task": "Dependencies can only be changed before work is accepted."})
        dependency = get_object_or_404(self.task.dependencies.select_related("depends_on"), id=dependency_id)
        dependency_id_value = dependency.depends_on_id
        dependency.delete()
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="task.dependency_removed",
            target_type="Task",
            target_id=self.task.id,
            metadata={"depends_on_task_id": str(dependency_id_value)},
        )
        return Response(status=204)


class TaskChecklistMixin(OrganizationTaskMixin):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.task = get_object_or_404(self.scoped_tasks(), id=self.kwargs["task_id"])

    def check_manager_write(self):
        if self.membership.role not in MANAGEMENT_ROLES | LEAD_ROLES:
            raise PermissionDenied("Your organization role cannot manage task checklists.")
        if self.task.status != Task.Status.ASSIGNED:
            raise ValidationError({"task": "Checklists can only be changed before work is accepted."})


class TaskChecklistListCreateView(TaskChecklistMixin, generics.ListAPIView):
    serializer_class = TaskChecklistItemSerializer

    def get_queryset(self):
        return self.task.checklist_items.all()

    @transaction.atomic
    def post(self, request, organization_id, task_id):
        self.check_manager_write()
        if not isinstance(request.data, dict):
            raise ValidationError({"detail": "Checklist data must be an object."})
        title = request.data.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValidationError({"title": "Enter a checklist item title."})
        if set(request.data) - {"title"}:
            raise ValidationError({"detail": "Only a checklist item title can be set here."})
        self.task = Task.objects.select_for_update().get(id=self.task.id, organization=self.organization)
        if self.task.status != Task.Status.ASSIGNED:
            raise ValidationError({"task": "Checklists can only be changed before work is accepted."})
        last_position = self.task.checklist_items.aggregate(last=Max("position"))["last"]
        position = 0 if last_position is None else last_position + 1
        item = TaskChecklistItem.objects.create(
            task=self.task, title=title.strip(), position=position, created_by=request.user
        )
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="task.checklist_item_added",
            target_type="TaskChecklistItem",
            target_id=item.id,
            metadata={"task_id": str(self.task.id)},
        )
        return Response(TaskChecklistItemSerializer(item).data, status=201)


class TaskChecklistDetailView(TaskChecklistMixin, APIView):
    @transaction.atomic
    def patch(self, request, organization_id, task_id, item_id):
        self.task = Task.objects.select_for_update().get(id=self.task.id, organization=self.organization)
        item = get_object_or_404(self.task.checklist_items, id=item_id)
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            if item.task.assigned_to.user_id != request.user.id:
                raise NotFound("Checklist item not found.")
            if self.task.status not in {Task.Status.ACCEPTED, Task.Status.IN_PROGRESS, Task.Status.REJECTED}:
                raise ValidationError({"task": "Accept the task before updating its checklist."})
        else:
            raise PermissionDenied("Only the assigned employee can update checklist progress.")
        completed = request.data.get("is_completed")
        if type(completed) is not bool or set(request.data) != {"is_completed"}:
            raise ValidationError({"is_completed": "Provide a boolean checklist value."})
        item.is_completed = completed
        item.save(update_fields=["is_completed", "updated_at"])
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="task.checklist_item_completed" if completed else "task.checklist_item_reopened",
            target_type="TaskChecklistItem",
            target_id=item.id,
            metadata={"task_id": str(self.task.id)},
        )
        return Response(TaskChecklistItemSerializer(item).data)

    @transaction.atomic
    def delete(self, request, organization_id, task_id, item_id):
        self.check_manager_write()
        self.task = Task.objects.select_for_update().get(id=self.task.id, organization=self.organization)
        if self.task.status != Task.Status.ASSIGNED:
            raise ValidationError({"task": "Checklists can only be changed before work is accepted."})
        item = get_object_or_404(self.task.checklist_items, id=item_id)
        item_id_value = item.id
        item.delete()
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="task.checklist_item_removed",
            target_type="Task",
            target_id=self.task.id,
            metadata={"checklist_item_id": str(item_id_value)},
        )
        return Response(status=204)
