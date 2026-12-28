from rest_framework.exceptions import NotFound, PermissionDenied
from django.db.models import Q

from organizations.models import Organization, OrganizationMembership
from people.models import Employee, Team


MANAGEMENT_ROLES = {
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
}


def managed_teams_for(user):
    """Teams overseen by the user; organization managers have organization-wide scope."""
    manager_organizations = OrganizationMembership.objects.filter(
        user=user,
        is_active=True,
        organization__status=Organization.Status.ACTIVE,
        role=OrganizationMembership.Role.MANAGER,
    ).values("organization_id")
    return Team.objects.filter(
        Q(manager__user=user)
        | Q(team_lead__user=user)
        | Q(organization_id__in=manager_organizations)
    ).distinct()


class OrganizationScopedMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        try:
            self.membership = OrganizationMembership.objects.select_related("organization").get(
                organization_id=self.kwargs["organization_id"],
                user=request.user,
                is_active=True,
                organization__status=Organization.Status.ACTIVE,
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        self.organization = self.membership.organization
        if request.method not in {"GET", "HEAD", "OPTIONS"} and self.membership.role not in MANAGEMENT_ROLES:
            manager_employee_create = (
                self.membership.role == OrganizationMembership.Role.MANAGER
                and request.method == "POST"
                and getattr(self, "allow_manager_employee_create", False)
            )
            if not manager_employee_create:
                raise PermissionDenied("Your organization role cannot manage people records.")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["organization"] = self.organization
        context["membership"] = self.membership
        return context


class ScopedEmployeeQuerysetMixin(OrganizationScopedMixin):
    def get_scoped_employee_queryset(self):
        queryset = Employee.objects.filter(organization=self.organization).select_related("user", "department")
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return queryset.filter(user=self.request.user)
        if self.membership.role in {
            OrganizationMembership.Role.MANAGER,
            OrganizationMembership.Role.TEAM_LEAD,
        }:
            if self.membership.role == OrganizationMembership.Role.MANAGER:
                return queryset
            return queryset.filter(team_memberships__team__in=managed_teams_for(self.request.user)).distinct()
        return queryset


class ScopedTeamQuerysetMixin(OrganizationScopedMixin):
    def get_scoped_team_queryset(self):
        queryset = Team.objects.filter(organization=self.organization).select_related("department", "manager__user")
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return queryset.filter(memberships__employee__user=self.request.user).distinct()
        if self.membership.role in {
            OrganizationMembership.Role.MANAGER,
            OrganizationMembership.Role.TEAM_LEAD,
        }:
            return queryset.filter(id__in=managed_teams_for(self.request.user).values("id"))
        return queryset
