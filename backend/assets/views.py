from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied

from assets.models import Asset
from assets.serializers import AssetSerializer
from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for


MANAGEMENT_ROLES = {OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN}
TEAM_ROLES = {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}


class AssetScopeMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        try:
            self.membership = OrganizationMembership.objects.get(organization=self.organization, user=request.user, is_active=True)
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None

    def get_queryset(self):
        assets = Asset.objects.filter(organization=self.organization).select_related("team", "assigned_to__user")
        if self.membership.role in MANAGEMENT_ROLES:
            return assets
        if self.membership.role in TEAM_ROLES:
            return assets.filter(team__in=managed_teams_for(self.request.user))
        return assets.filter(assigned_to__user=self.request.user)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context.update({"organization": self.organization, "membership": self.membership})
        return context


class AssetListCreateView(AssetScopeMixin, generics.ListCreateAPIView):
    serializer_class = AssetSerializer

    def perform_create(self, serializer):
        if self.membership.role not in MANAGEMENT_ROLES | TEAM_ROLES:
            raise PermissionDenied("Only management roles can register assets.")
        asset = serializer.save()
        if asset.assigned_to_id:
            from automation.models import AutomationRule
            from automation.services import execute_resource_event
            execute_resource_event(
                organization=self.organization,
                trigger=AutomationRule.Trigger.ASSET_ASSIGNED,
                source_event_key=f"asset-assigned:{asset.id}:{asset.assigned_to_id}",
                event_label=f"Asset assigned: {asset.name}",
                employee=asset.assigned_to,
                team=asset.team,
            )


class AssetDetailView(AssetScopeMixin, generics.RetrieveUpdateAPIView):
    serializer_class = AssetSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        if self.membership.role not in MANAGEMENT_ROLES | TEAM_ROLES:
            raise PermissionDenied("Only management roles can update asset assignments.")
        previous_assignee_id = serializer.instance.assigned_to_id
        asset = serializer.save()
        if asset.assigned_to_id and asset.assigned_to_id != previous_assignee_id:
            from automation.models import AutomationRule
            from automation.services import execute_resource_event
            execute_resource_event(
                organization=self.organization,
                trigger=AutomationRule.Trigger.ASSET_ASSIGNED,
                source_event_key=f"asset-assigned:{asset.id}:{asset.assigned_to_id}:{asset.updated_at.isoformat()}",
                event_label=f"Asset assigned: {asset.name}",
                employee=asset.assigned_to,
                team=asset.team,
            )
