from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from attendance.models import ShiftAssignment, ShiftPattern
from attendance.shift_serializers import ShiftAssignmentInputSerializer, ShiftAssignmentSerializer, ShiftPatternSerializer
from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for


class ShiftScopeMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        self.membership = OrganizationMembership.objects.filter(organization=self.organization, user=request.user, is_active=True).first()
        if not self.membership:
            raise NotFound("Organization not found.")

    def get_serializer_context(self):
        return {"request": self.request, "view": self}


class ShiftPatternListCreateView(ShiftScopeMixin, generics.ListCreateAPIView):
    serializer_class = ShiftPatternSerializer

    def get_queryset(self):
        qs = ShiftPattern.objects.filter(organization=self.organization)
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            qs = qs.filter(is_active=True)
        return qs

    def create(self, request, *args, **kwargs):
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            raise PermissionDenied("Only Company Admin and HR Admin can configure shift patterns.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pattern = serializer.save(organization=self.organization, created_by=request.user)
        record_audit_event(organization=self.organization, actor=request.user, action="shift_pattern.created", target_type="ShiftPattern", target_id=pattern.id)
        return Response(self.get_serializer(pattern).data, status=status.HTTP_201_CREATED)


class ShiftPatternDetailView(ShiftScopeMixin, generics.RetrieveUpdateAPIView):
    serializer_class = ShiftPatternSerializer
    lookup_url_kwarg = "shift_pattern_id"

    def get_queryset(self):
        return ShiftPattern.objects.filter(organization=self.organization)

    def update(self, request, *args, **kwargs):
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            raise PermissionDenied("Only Company Admin and HR Admin can update shift patterns.")
        response = super().update(request, *args, **kwargs)
        record_audit_event(organization=self.organization, actor=request.user, action="shift_pattern.updated", target_type="ShiftPattern", target_id=kwargs["shift_pattern_id"])
        return response


class ShiftAssignmentListCreateView(ShiftScopeMixin, APIView):
    def get_queryset(self):
        qs = ShiftAssignment.objects.filter(organization=self.organization).select_related("employee__user", "shift_pattern")
        role = self.membership.role
        if role == OrganizationMembership.Role.EMPLOYEE:
            return qs.filter(employee__user=self.request.user)
        if role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            return qs.filter(Q(employee__user=self.request.user) | Q(employee__team_memberships__team__in=managed_teams_for(self.request.user))).distinct()
        return qs

    def get(self, request, organization_id):
        qs = self.get_queryset()
        return Response({"count": qs.count(), "results": ShiftAssignmentSerializer(qs, many=True).data})

    def post(self, request, organization_id):
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            raise PermissionDenied("Employees cannot assign shifts.")
        serializer = ShiftAssignmentInputSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        if self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD) and not values["employee"].team_memberships.filter(team__in=managed_teams_for(request.user)).exists():
            raise ValidationError({"employee_id": "You can assign shifts only to employees in your managed teams."})
        assignment = ShiftAssignment.objects.create(organization=self.organization, employee=values["employee"], shift_pattern=values["shift_pattern"], effective_from=values["effective_from"], effective_to=values.get("effective_to"), assigned_by=request.user)
        record_audit_event(organization=self.organization, actor=request.user, action="shift.assigned", target_type="ShiftAssignment", target_id=assignment.id, metadata={"employee_id": str(assignment.employee_id), "shift_pattern_id": str(assignment.shift_pattern_id)})
        return Response(ShiftAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)
