from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied

from announcements.models import Announcement
from announcements.serializers import AnnouncementSerializer
from organizations.models import Organization, OrganizationMembership


MANAGEMENT_ROLES = {
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.TEAM_LEAD,
}


class AnnouncementListCreateView(generics.ListCreateAPIView):
    serializer_class = AnnouncementSerializer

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

    def get_queryset(self):
        return Announcement.objects.filter(organization=self.organization).select_related("created_by")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["organization"] = self.organization
        return context

    def perform_create(self, serializer):
        if self.membership.role not in MANAGEMENT_ROLES:
            raise PermissionDenied("Only management roles can publish announcements.")
        serializer.save()
