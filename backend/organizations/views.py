from django.db.models import Q
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from organizations.serializers import (
    OrganizationMembershipSerializer,
    OrganizationInvitationCreateSerializer,
    OrganizationInvitationSerializer,
    InvitationAcceptSerializer,
    OrganizationSerializer,
    organizations_for_user,
)
from organizations.models import Organization, OrganizationMembership
from organizations.invitation_services import accept_invitation, cancel_invitation, resend_invitation
from people.models import Employee
from people.permissions import managed_teams_for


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


class OrganizationInvitationScopeMixin:
    permission_classes = [IsAuthenticated]
    allowed_roles = {
        OrganizationMembership.Role.COMPANY_ADMIN,
        OrganizationMembership.Role.HR_ADMIN,
        OrganizationMembership.Role.MANAGER,
        OrganizationMembership.Role.TEAM_LEAD,
    }

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        try:
            self.organization = Organization.objects.get(
                id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE
            )
            self.membership = OrganizationMembership.objects.get(
                organization=self.organization, user=request.user, is_active=True
            )
        except (Organization.DoesNotExist, OrganizationMembership.DoesNotExist):
            raise NotFound("Organization not found.") from None
        if self.membership.role not in self.allowed_roles:
            raise PermissionDenied("Your organization role cannot manage invitations.")
        self.manager_employee_id = Employee.objects.filter(
            organization=self.organization, user=request.user, status=Employee.Status.ACTIVE
        ).values_list("id", flat=True).first()
        self.managed_team_ids = set(managed_teams_for(request.user).filter(
            organization=self.organization
        ).values_list("id", flat=True))

    def get_queryset(self):
        invitations = self.organization.invitations.select_related("team", "organization", "created_by")
        if self.membership.role in {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}:
            invitations = invitations.filter(
                Q(team__in=managed_teams_for(self.request.user))
                | Q(created_by=self.request.user)
            ).distinct()
        return invitations

    def get_serializer_context(self):
        context = {
            "request": self.request,
            "format": self.format_kwarg,
            "view": self,
            "organization": self.organization,
            "membership": self.membership,
            "manager_employee_id": self.manager_employee_id,
        }
        return context


class OrganizationInvitationListCreateView(OrganizationInvitationScopeMixin, generics.ListCreateAPIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitation_create"

    def get_serializer_class(self):
        if self.request.method == "POST":
            return OrganizationInvitationCreateSerializer
        return OrganizationInvitationSerializer

    def perform_create(self, serializer):
        self.created_invitation = serializer.save()

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        result = OrganizationInvitationSerializer(self.created_invitation, context=self.get_serializer_context())
        return Response(result.data, status=status.HTTP_201_CREATED)


class OrganizationInvitationDetailView(OrganizationInvitationScopeMixin, APIView):
    def delete(self, request, organization_id, invitation_id):
        invitation = generics.get_object_or_404(self.get_queryset(), id=invitation_id)
        cancel_invitation(invitation=invitation, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationInvitationResendView(OrganizationInvitationScopeMixin, APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitation_resend"

    def post(self, request, organization_id, invitation_id):
        invitation = generics.get_object_or_404(self.get_queryset(), id=invitation_id)
        updated = resend_invitation(invitation=invitation, actor=request.user)
        return Response(OrganizationInvitationSerializer(updated, context=self.get_serializer_context()).data)


class InvitationAcceptView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitation_accept"

    def post(self, request):
        serializer = InvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation, user, employee, is_new = accept_invitation(
            token=serializer.validated_data["token"],
            password=serializer.validated_data.get("password"),
        )
        return Response({
            "detail": "Invitation accepted.",
            "email": user.email,
            "organization_id": str(invitation.organization_id),
            "role": invitation.role,
            "employee_id": str(employee.id),
            "employee_code": employee.employee_code,
        }, status=status.HTTP_201_CREATED if is_new else status.HTTP_200_OK)
