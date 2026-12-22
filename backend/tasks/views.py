from django.shortcuts import get_object_or_404
from django.db import transaction
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from organizations.models import Organization, OrganizationMembership
from notifications.models import Notification
from notifications.services import create_notification
from tasks.models import Task
from tasks.serializers import SubmissionSerializer, TaskSerializer, TransitionSerializer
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
        queryset = Task.objects.filter(organization=self.organization).select_related("assigned_to__user", "created_by")
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            queryset = queryset.filter(assigned_to__user=self.request.user)
        elif self.membership.role in LEAD_ROLES:
            queryset = queryset.filter(assigned_to__team_memberships__team__manager__user=self.request.user).distinct()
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


class TaskDetailView(OrganizationTaskMixin, generics.RetrieveAPIView):
    serializer_class = TaskSerializer
    lookup_url_kwarg = "task_id"

    def get_queryset(self):
        return self.scoped_tasks()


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
