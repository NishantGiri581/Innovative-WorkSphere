from decimal import Decimal

from django.db import models, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from attendance.leave_serializers import LeaveBalanceSerializer, LeaveRequestSerializer, LeaveTypeSerializer, OrganizationHolidaySerializer
from attendance.leave_services import LeaveConflict, accrued_allowance, cancel_leave_request, leave_days_for_period, leave_year_bounds, review_leave_request
from attendance.models import LeaveRequest, LeaveType, OrganizationHoliday
from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership
from people.models import Employee
from people.permissions import managed_teams_for


class LeaveOrganizationMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        self.membership = OrganizationMembership.objects.filter(organization=self.organization, user=request.user, is_active=True).first()
        if not self.membership:
            raise NotFound("Organization not found.")

    def get_serializer_context(self):
        return {"request": self.request, "view": self}


class LeaveTypeListCreateView(LeaveOrganizationMixin, generics.ListCreateAPIView):
    serializer_class = LeaveTypeSerializer

    def get_queryset(self):
        queryset = LeaveType.objects.filter(organization=self.organization)
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            queryset = queryset.filter(is_active=True)
        return queryset

    def create(self, request, *args, **kwargs):
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            raise PermissionDenied("Only Company Admin and HR Admin can configure leave types.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        leave_type = serializer.save(organization=self.organization)
        record_audit_event(organization=self.organization, actor=request.user, action="leave_type.created", target_type="LeaveType", target_id=leave_type.id)
        return Response(self.get_serializer(leave_type).data, status=status.HTTP_201_CREATED)


class LeaveTypeDetailView(LeaveOrganizationMixin, generics.RetrieveUpdateAPIView):
    serializer_class = LeaveTypeSerializer
    lookup_url_kwarg = "leave_type_id"

    def get_queryset(self):
        return LeaveType.objects.filter(organization=self.organization)

    def update(self, request, *args, **kwargs):
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            raise PermissionDenied("Only Company Admin and HR Admin can update leave policies.")
        response = super().update(request, *args, **kwargs)
        record_audit_event(organization=self.organization, actor=request.user, action="leave_type.updated", target_type="LeaveType", target_id=kwargs["leave_type_id"])
        return response


class OrganizationHolidayListCreateView(LeaveOrganizationMixin, generics.ListCreateAPIView):
    serializer_class = OrganizationHolidaySerializer

    def get_queryset(self):
        return OrganizationHoliday.objects.filter(organization=self.organization)

    def create(self, request, *args, **kwargs):
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            raise PermissionDenied("Only Company Admin and HR Admin can configure organization holidays.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        holiday = serializer.save(organization=self.organization)
        record_audit_event(organization=self.organization, actor=request.user, action="holiday.created", target_type="OrganizationHoliday", target_id=holiday.id)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class OrganizationHolidayDetailView(LeaveOrganizationMixin, generics.DestroyAPIView):
    serializer_class = OrganizationHolidaySerializer
    lookup_url_kwarg = "holiday_id"

    def get_queryset(self):
        return OrganizationHoliday.objects.filter(organization=self.organization)

    def destroy(self, request, *args, **kwargs):
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            raise PermissionDenied("Only Company Admin and HR Admin can remove organization holidays.")
        holiday = self.get_object()
        record_audit_event(organization=self.organization, actor=request.user, action="holiday.deleted", target_type="OrganizationHoliday", target_id=holiday.id)
        holiday.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeaveRequestMixin(LeaveOrganizationMixin):
    def get_requests(self):
        qs = LeaveRequest.objects.filter(organization=self.organization).select_related("employee__user", "leave_type", "reviewed_by")
        role = self.membership.role
        if role == OrganizationMembership.Role.EMPLOYEE:
            return qs.filter(employee__user=self.request.user)
        if role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            return qs.filter(employee__user=self.request.user) | qs.filter(employee__team_memberships__team__in=managed_teams_for(self.request.user))
        return qs.distinct()


class LeaveRequestListCreateView(LeaveRequestMixin, APIView):
    def get(self, request, organization_id):
        qs = self.get_requests().distinct()
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response({"count": qs.count(), "results": LeaveRequestSerializer(qs, many=True).data})

    def post(self, request, organization_id):
        serializer = LeaveRequestSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        leave = serializer.save()
        record_audit_event(organization=self.organization, actor=request.user, action="leave.requested", target_type="LeaveRequest", target_id=leave.id)
        from automation.models import AutomationRule
        from automation.services import execute_resource_event
        execute_resource_event(
            organization=self.organization,
            trigger=AutomationRule.Trigger.LEAVE_REQUESTED,
            source_event_key=f"leave-requested:{leave.id}",
            event_label=f"Leave requested: {leave.leave_type.name} ({leave.start_date} to {leave.end_date})",
            employee=leave.employee,
        )
        return Response(LeaveRequestSerializer(leave, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)


class LeaveRequestActionView(LeaveRequestMixin, APIView):
    def post(self, request, organization_id, leave_request_id, action):
        leave = get_object_or_404(self.get_requests().distinct(), id=leave_request_id)
        if action == "cancel":
            updated = cancel_leave_request(leave=leave, actor=request.user)
        elif action in ("approve", "reject"):
            if leave.employee.user_id == request.user.id or self.membership.role == OrganizationMembership.Role.EMPLOYEE:
                raise PermissionDenied("Employees cannot review leave requests.")
            if self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD) and not leave.employee.team_memberships.filter(team__in=managed_teams_for(request.user)).exists():
                raise PermissionDenied("You can review requests only from your managed teams.")
            comment = request.data.get("comment", "")
            if not isinstance(comment, str) or len(comment) > 2000:
                raise ValidationError({"comment": "Comment must be text up to 2000 characters."})
            if action == "reject" and not comment.strip():
                raise ValidationError({"comment": "A reason is required when rejecting leave."})
            updated = review_leave_request(leave=leave, actor=request.user, action=action, comment=comment)
        else:
            raise ValidationError({"action": "Unknown leave request action."})
        if action in ("approve", "reject"):
            from automation.models import AutomationRule
            from automation.services import execute_resource_event
            trigger = AutomationRule.Trigger.LEAVE_APPROVED if action == "approve" else AutomationRule.Trigger.LEAVE_REJECTED
            action_label = "approved" if action == "approve" else "rejected"
            execute_resource_event(
                organization=self.organization,
                trigger=trigger,
                source_event_key=f"leave-{action}:{updated.id}",
                event_label=f"Leave {action_label}: {updated.leave_type.name} ({updated.start_date} to {updated.end_date})",
                employee=updated.employee,
            )
        return Response(LeaveRequestSerializer(updated, context=self.get_serializer_context()).data)


class LeaveBalanceListView(LeaveRequestMixin, APIView):
    def get(self, request, organization_id):
        employee_id = request.query_params.get("employee_id")
        role = self.membership.role
        if employee_id:
            employees = Employee.objects.filter(id=employee_id, organization=self.organization, status=Employee.Status.ACTIVE)
            if role == OrganizationMembership.Role.EMPLOYEE:
                employees = employees.filter(user=request.user)
            elif role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
                employees = employees.filter(user=request.user) | employees.filter(team_memberships__team__in=managed_teams_for(request.user))
            employees = employees.distinct()
        elif role in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            employees = Employee.objects.filter(organization=self.organization, status=Employee.Status.ACTIVE)
        elif role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            employees = Employee.objects.filter(organization=self.organization, status=Employee.Status.ACTIVE).filter(
                models.Q(user=request.user) | models.Q(team_memberships__team__in=managed_teams_for(request.user))
            ).distinct()
        else:
            employees = Employee.objects.filter(organization=self.organization, user=request.user, status=Employee.Status.ACTIVE)
        if not employees.exists():
            raise NotFound("No employees are available in the requested leave-balance scope.")
        today = timezone.localdate()
        values = []
        for employee in employees.select_related("user"):
            for leave_type in LeaveType.objects.filter(organization=self.organization, is_active=True):
                start, end = leave_year_bounds(leave_type, today)
                approved = LeaveRequest.objects.filter(employee=employee, leave_type=leave_type, status=LeaveRequest.Status.APPROVED, start_date__gte=start, start_date__lte=end)
                used = sum((leave_days_for_period(organization=self.organization, leave_type=leave_type, start_date=item.start_date, end_date=item.end_date, half_day=item.half_day) for item in approved), Decimal("0"))
                allowance = accrued_allowance(leave_type=leave_type, employee=employee, leave_year_start=start, as_of=today)
                values.append({"employee_id": employee.id, "employee_name": employee.user.get_full_name() or employee.user.email, "employee_code": employee.employee_code, "leave_type_id": leave_type.id, "leave_type_name": leave_type.name, "paid": leave_type.paid, "allowance_days": allowance, "used_days": used, "remaining_days": max(Decimal("0"), allowance - used) if allowance is not None else None, "leave_year_start": start, "leave_year_end": end})
        return Response({"count": len(values), "results": LeaveBalanceSerializer(values, many=True).data})
