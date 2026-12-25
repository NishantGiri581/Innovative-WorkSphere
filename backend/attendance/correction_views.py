from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from attendance.correction_serializers import AttendanceCorrectionInputSerializer, AttendanceCorrectionSerializer
from attendance.correction_services import create_attendance_correction, transition_attendance_correction
from attendance.models import AttendanceCorrectionRequest
from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for


class AttendanceCorrectionMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        self.membership = OrganizationMembership.objects.filter(organization=self.organization, user=request.user, is_active=True).first()
        if not self.membership:
            raise NotFound("Organization not found.")

    def get_queryset(self):
        qs = AttendanceCorrectionRequest.objects.filter(organization=self.organization).select_related("attendance_record__employee__user", "reviewed_by")
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return qs.filter(attendance_record__employee__user=self.request.user)
        if self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            return qs.filter(Q(attendance_record__employee__user=self.request.user) | Q(attendance_record__employee__team_memberships__team__in=managed_teams_for(self.request.user))).distinct()
        return qs

    def get_serializer_context(self):
        return {"request": self.request, "view": self}


class AttendanceCorrectionListCreateView(AttendanceCorrectionMixin, APIView):
    def get(self, request, organization_id):
        qs = self.get_queryset()
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response({"count": qs.count(), "results": AttendanceCorrectionSerializer(qs, many=True).data})

    def post(self, request, organization_id):
        serializer = AttendanceCorrectionInputSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        correction = create_attendance_correction(organization=self.organization, user=request.user, record=values["attendance_record"], started_at=values["requested_started_at"], ended_at=values["requested_ended_at"], reason=values["reason"])
        return Response(AttendanceCorrectionSerializer(correction).data, status=status.HTTP_201_CREATED)


class AttendanceCorrectionActionView(AttendanceCorrectionMixin, APIView):
    def post(self, request, organization_id, correction_id, action):
        correction = get_object_or_404(self.get_queryset(), id=correction_id)
        if action in ("approve", "reject"):
            if correction.attendance_record.employee.user_id == request.user.id or self.membership.role == OrganizationMembership.Role.EMPLOYEE:
                raise PermissionDenied("Employees cannot approve attendance corrections.")
            if self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD) and not correction.attendance_record.employee.team_memberships.filter(team__in=managed_teams_for(request.user)).exists():
                raise PermissionDenied("You can review corrections only for managed-team employees.")
            comment = request.data.get("comment", "")
            if not isinstance(comment, str) or len(comment) > 2000:
                raise ValidationError({"comment": "Comment must be text up to 2000 characters."})
            if action == "reject" and not comment.strip():
                raise ValidationError({"comment": "A reason is required when rejecting a correction."})
        updated = transition_attendance_correction(correction=correction, actor=request.user, action=action, comment=request.data.get("comment", ""))
        return Response(AttendanceCorrectionSerializer(updated).data)
