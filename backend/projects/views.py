from django.shortcuts import get_object_or_404
from django.db.models import Count, Q
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated

from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for
from projects.models import Project
from projects.serializers import ProjectMilestoneSerializer, ProjectSerializer
from tasks.models import Task


PROJECT_WRITE_ROLES = {
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.TEAM_LEAD,
}


class OrganizationProjectMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(
            Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE
        )
        try:
            self.membership = OrganizationMembership.objects.get(
                organization=self.organization, user=request.user, is_active=True
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        if request.method not in {"GET", "HEAD", "OPTIONS"} and self.membership.role not in PROJECT_WRITE_ROLES:
            raise PermissionDenied("Your organization role cannot manage projects.")

    def get_serializer_context(self):
        return {"request": self.request, "organization": self.organization, "membership": self.membership}

    def scoped_projects(self):
        projects = Project.objects.filter(team__organization=self.organization).select_related("team", "created_by").prefetch_related("milestones").annotate(
            task_count=Count("tasks"),
            completed_task_count=Count("tasks", filter=Q(tasks__status=Task.Status.APPROVED)),
            cancelled_task_count=Count("tasks", filter=Q(tasks__status=Task.Status.CANCELLED)),
        ).order_by("-created_at", "id")
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return projects.filter(team__memberships__employee__user=self.request.user).distinct()
        if self.membership.role in {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}:
            return projects.filter(team__in=managed_teams_for(self.request.user))
        return projects


class ProjectListCreateView(OrganizationProjectMixin, generics.ListCreateAPIView):
    serializer_class = ProjectSerializer

    def get_queryset(self):
        return self.scoped_projects()


class ProjectDetailView(OrganizationProjectMixin, generics.RetrieveUpdateAPIView):
    serializer_class = ProjectSerializer

    def get_queryset(self):
        return self.scoped_projects()


class ProjectMilestoneMixin(OrganizationProjectMixin):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.project = get_object_or_404(self.scoped_projects(), id=self.kwargs["project_id"])

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["project"] = self.project
        return context

    def scoped_milestones(self):
        return self.project.milestones.all()


class ProjectMilestoneListCreateView(ProjectMilestoneMixin, generics.ListCreateAPIView):
    serializer_class = ProjectMilestoneSerializer

    def get_queryset(self):
        return self.scoped_milestones()


class ProjectMilestoneDetailView(ProjectMilestoneMixin, generics.RetrieveUpdateAPIView):
    serializer_class = ProjectMilestoneSerializer
    lookup_url_kwarg = "milestone_id"

    def get_queryset(self):
        return self.scoped_milestones()
