from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated

from organizations.serializers import (
    OrganizationMembershipSerializer,
    OrganizationSerializer,
    organizations_for_user,
)
from organizations.models import Organization, OrganizationMembership


class OrganizationListCreateView(generics.ListCreateAPIView):
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return organizations_for_user(self.request.user)


class OrganizationDetailView(generics.RetrieveAPIView):
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return organizations_for_user(self.request.user)


class OrganizationMembershipScopeMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.membership, self.organization = self._resolve_scope(request)
        if request.method not in {"GET", "HEAD", "OPTIONS"} and self.membership.role not in {
            OrganizationMembership.Role.COMPANY_ADMIN,
            OrganizationMembership.Role.HR_ADMIN,
        }:
            raise PermissionDenied("Your organization role cannot manage memberships.")

    def _resolve_scope(self, request):
        try:
            membership = OrganizationMembership.objects.select_related("organization").get(
                organization_id=self.kwargs["organization_id"],
                user=request.user,
                is_active=True,
                organization__status=Organization.Status.ACTIVE,
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        return membership, membership.organization

    def get_queryset(self):
        queryset = OrganizationMembership.objects.filter(organization=self.organization).select_related("user")
        if self.membership.role not in {
            OrganizationMembership.Role.COMPANY_ADMIN,
            OrganizationMembership.Role.HR_ADMIN,
        }:
            queryset = queryset.filter(user=self.request.user)
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["organization"] = self.organization
        return context


class OrganizationMembershipListCreateView(OrganizationMembershipScopeMixin, generics.ListCreateAPIView):
    serializer_class = OrganizationMembershipSerializer
    permission_classes = [IsAuthenticated]


class OrganizationMembershipDetailView(OrganizationMembershipScopeMixin, generics.RetrieveUpdateAPIView):
    serializer_class = OrganizationMembershipSerializer
    permission_classes = [IsAuthenticated]
