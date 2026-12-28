from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.filters import SearchFilter
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from audit.services import record_audit_event
from organizations.models import OrganizationMembership

from people.models import Department, Employee, EmployeeLifecycleChecklist, EmployeeLifecycleChecklistItem, EmployeeLifecycleChecklistTemplate, Team, TeamMembership
from people.permissions import (
    OrganizationScopedMixin,
    ScopedEmployeeQuerysetMixin,
    ScopedTeamQuerysetMixin,
    managed_teams_for,
)
from people.serializers import (
    DepartmentSerializer,
    EmployeeSerializer,
    EmployeeLifecycleChecklistCreateSerializer,
    EmployeeLifecycleChecklistItemUpdateSerializer,
    EmployeeLifecycleChecklistSerializer,
    EmployeeLifecycleChecklistTemplateSerializer,
    EmployeeOffboardSerializer,
    ManagerEmployeeCreateSerializer,
    ManagerEmployeePasswordSerializer,
    TeamMembershipSerializer,
    TeamSerializer,
)
from people.services import import_employees_from_csv


class DepartmentListCreateView(OrganizationScopedMixin, generics.ListCreateAPIView):
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.filter(organization=self.organization)


class DepartmentDetailView(OrganizationScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.filter(organization=self.organization)


class EmployeeListCreateView(ScopedEmployeeQuerysetMixin, generics.ListCreateAPIView):
    serializer_class = EmployeeSerializer
    allow_manager_employee_create = True
    filter_backends = [SearchFilter]
    search_fields = ["employee_code", "designation", "user__email", "user__first_name", "user__last_name"]

    def get_queryset(self):
        queryset = self.get_scoped_employee_queryset()
        status_filter = self.request.query_params.get("status")
        if status_filter:
            if status_filter not in Employee.Status.values:
                raise ValidationError({"status": "Use ACTIVE or INACTIVE."})
            queryset = queryset.filter(status=status_filter)
        department_id = self.request.query_params.get("department_id")
        if department_id:
            queryset = queryset.filter(department_id=department_id)
        return queryset

    def get_serializer_class(self):
        if self.request.method == "POST" and (
            self.membership.role == "MANAGER"
            or ("email" in self.request.data and "password" in self.request.data)
        ):
            return ManagerEmployeeCreateSerializer
        return self.serializer_class

    def create(self, request, *args, **kwargs):
        direct_account_create = self.membership.role == "MANAGER" or (
            "email" in request.data and "password" in request.data
        )
        if not direct_account_create:
            return super().create(request, *args, **kwargs)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee = serializer.save()
        response_serializer = EmployeeSerializer(employee, context=self.get_serializer_context())
        payload = dict(response_serializer.data)
        team_membership = employee.team_memberships.select_related("team").first()
        if team_membership:
            payload["team_id"] = str(team_membership.team_id)
            payload["team_name"] = team_membership.team.name
        return Response(payload, status=status.HTTP_201_CREATED)


class EmployeeImportView(OrganizationScopedMixin, APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, *args, **kwargs):
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise ValidationError({"file": "Attach a CSV file in the 'file' field."})
        if not uploaded_file.name.lower().endswith(".csv"):
            raise ValidationError({"file": "Upload a .csv file."})

        employees = import_employees_from_csv(organization=self.organization, uploaded_file=uploaded_file)
        serialized = EmployeeSerializer(
            employees,
            many=True,
            context={"request": request, "organization": self.organization, "membership": self.membership},
        )
        return Response({"count": len(employees), "employees": serialized.data}, status=status.HTTP_201_CREATED)


class EmployeeDetailView(ScopedEmployeeQuerysetMixin, generics.RetrieveUpdateAPIView):
    serializer_class = EmployeeSerializer

    def get_queryset(self):
        return self.get_scoped_employee_queryset()


class EmployeeCredentialsView(ScopedEmployeeQuerysetMixin, APIView):
    allow_manager_employee_create = True

    @transaction.atomic
    def post(self, request, organization_id, employee_id):
        if self.membership.role != OrganizationMembership.Role.MANAGER:
            raise PermissionDenied("Only a manager can set an employee password.")
        employee = self.get_scoped_employee_queryset().select_for_update().filter(id=employee_id).select_related("user").first()
        if employee is None:
            raise NotFound("Employee not found.")
        if employee.user_id == request.user.id:
            raise PermissionDenied("Use your own account password reset flow to update your manager password.")
        if OrganizationMembership.objects.filter(user=employee.user, is_active=True).exclude(organization=self.organization).exists():
            raise PermissionDenied("This account belongs to another organization. Password changes must be made by its account owner.")
        serializer = ManagerEmployeePasswordSerializer(data=request.data, context={"employee": employee})
        serializer.is_valid(raise_exception=True)
        user = type(employee.user).objects.select_for_update().get(pk=employee.user_id)
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=("password",))
        outstanding = OutstandingToken.objects.select_for_update().filter(user=user)
        for refresh_token in outstanding:
            BlacklistedToken.objects.get_or_create(token=refresh_token)
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="employee.password_reset_by_manager",
            target_type="Employee",
            target_id=employee.id,
        )
        return Response({"detail": "Employee password updated. Existing refresh sessions were revoked."}, status=status.HTTP_200_OK)


class EmployeeOffboardView(OrganizationScopedMixin, APIView):
    @transaction.atomic
    def post(self, request, organization_id, employee_id):
        if self.membership.role not in {"COMPANY_ADMIN", "HR_ADMIN"}:
            raise PermissionDenied("Only Company Admin and HR Admin can offboard an employee.")
        employee = Employee.objects.select_for_update(of=("self",)).filter(
            organization=self.organization, id=employee_id,
        ).select_related("user", "department").first()
        if employee is None:
            raise NotFound("Employee not found.")
        if employee.status == Employee.Status.INACTIVE:
            raise ValidationError({"employee": "This employee is already offboarded."})
        input_serializer = EmployeeOffboardSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        checklist_id = input_serializer.validated_data["checklist_id"]
        checklist = EmployeeLifecycleChecklist.objects.filter(
            id=checklist_id,
            organization=self.organization,
            employee=employee,
            kind=EmployeeLifecycleChecklist.Kind.OFFBOARDING,
            status=EmployeeLifecycleChecklist.Status.COMPLETED,
        ).first()
        if checklist is None:
            raise ValidationError({"checklist_id": "Complete this employee's offboarding checklist before deactivating access."})
        employee.status = Employee.Status.INACTIVE
        employee.offboarded_at = timezone.now()
        employee.save(update_fields=("status", "offboarded_at", "updated_at"))
        OrganizationMembership.objects.filter(organization=self.organization, user=employee.user).update(is_active=False)
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="employee.offboarded",
            target_type="Employee",
            target_id=employee.id,
            metadata={"checklist_id": str(checklist.id)},
        )
        from automation.models import AutomationRule
        from automation.services import execute_resource_event
        execute_resource_event(
            organization=self.organization,
            trigger=AutomationRule.Trigger.EMPLOYEE_OFFBOARDED,
            source_event_key=f"employee-offboarded:{employee.id}",
            event_label=f"Employee offboarded: {employee.employee_code}",
            employee=employee,
        )
        return Response(EmployeeSerializer(employee, context={
            "request": request, "organization": self.organization, "membership": self.membership,
        }).data)


LIFECYCLE_TEMPLATES = {
    EmployeeLifecycleChecklist.Kind.ONBOARDING: (
        "Confirm role, department and manager",
        "Provide approved organization and tool access",
        "Share workplace policies and team documentation",
        "Agree first-week goals and check-in date",
    ),
    EmployeeLifecycleChecklist.Kind.OFFBOARDING: (
        "Confirm final working date and handover owner",
        "Transfer open work and team responsibilities",
        "Recover company assets and records",
        "Schedule access review for the approved final date",
    ),
}


class EmployeeLifecycleChecklistListCreateView(OrganizationScopedMixin, generics.ListCreateAPIView):
    serializer_class = EmployeeLifecycleChecklistSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.membership.role not in {"COMPANY_ADMIN", "HR_ADMIN"}:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only Company Admin and HR Admin can view employee lifecycle checklists.")

    def get_queryset(self):
        queryset = EmployeeLifecycleChecklist.objects.filter(
            organization=self.organization,
        ).select_related("employee__user").prefetch_related("items")
        kind = self.request.query_params.get("kind")
        if kind:
            if kind not in EmployeeLifecycleChecklist.Kind.values:
                raise ValidationError({"kind": "Use ONBOARDING or OFFBOARDING."})
            queryset = queryset.filter(kind=kind)
        return queryset

    def get_serializer_class(self):
        return EmployeeLifecycleChecklistCreateSerializer if self.request.method == "POST" else self.serializer_class

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee = serializer.validated_data["employee"]
        kind = serializer.validated_data["kind"]
        template = serializer.validated_data.get("template")
        checklist = EmployeeLifecycleChecklist.objects.create(
            organization=self.organization,
            employee=employee,
            kind=kind,
            created_by=request.user,
        )
        titles = template.checklist_titles if template else LIFECYCLE_TEMPLATES[kind]
        EmployeeLifecycleChecklistItem.objects.bulk_create([
            EmployeeLifecycleChecklistItem(checklist=checklist, title=title, position=index)
            for index, title in enumerate(titles)
        ])
        record_audit_event(
            organization=self.organization, actor=request.user,
            action="employee.lifecycle_checklist_created", target_type="EmployeeLifecycleChecklist",
            target_id=checklist.id, metadata={"kind": kind, "template_id": str(template.id) if template else None},
        )
        if kind == EmployeeLifecycleChecklist.Kind.ONBOARDING:
            from automation.models import AutomationRule
            from automation.services import execute_resource_event
            execute_resource_event(
                organization=self.organization,
                trigger=AutomationRule.Trigger.ONBOARDING_STARTED,
                source_event_key=f"onboarding-started:{checklist.id}",
                event_label=f"Onboarding started: {employee.employee_code}",
                employee=employee,
            )
        checklist = self.get_queryset().get(pk=checklist.pk)
        return Response(EmployeeLifecycleChecklistSerializer(checklist).data, status=status.HTTP_201_CREATED)


class EmployeeLifecycleChecklistTemplateListCreateView(OrganizationScopedMixin, generics.ListCreateAPIView):
    serializer_class = EmployeeLifecycleChecklistTemplateSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.membership.role not in {"COMPANY_ADMIN", "HR_ADMIN"}:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only Company Admin and HR Admin can manage lifecycle templates.")

    def get_queryset(self):
        queryset = EmployeeLifecycleChecklistTemplate.objects.filter(organization=self.organization)
        kind = self.request.query_params.get("kind")
        if kind:
            if kind not in EmployeeLifecycleChecklistTemplate.Kind.values:
                raise ValidationError({"kind": "Use ONBOARDING or OFFBOARDING."})
            queryset = queryset.filter(kind=kind)
        return queryset

    def perform_create(self, serializer):
        template = serializer.save(organization=self.organization, created_by=self.request.user)
        record_audit_event(
            organization=self.organization, actor=self.request.user,
            action="employee.lifecycle_template_created", target_type="EmployeeLifecycleChecklistTemplate",
            target_id=template.id, metadata={"kind": template.kind},
        )


class EmployeeLifecycleChecklistTemplateDetailView(OrganizationScopedMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = EmployeeLifecycleChecklistTemplateSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.membership.role not in {"COMPANY_ADMIN", "HR_ADMIN"}:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only Company Admin and HR Admin can manage lifecycle templates.")

    def get_queryset(self):
        return EmployeeLifecycleChecklistTemplate.objects.filter(organization=self.organization)

    def perform_update(self, serializer):
        template = serializer.save()
        record_audit_event(
            organization=self.organization, actor=self.request.user,
            action="employee.lifecycle_template_updated", target_type="EmployeeLifecycleChecklistTemplate",
            target_id=template.id, metadata={"kind": template.kind},
        )

    def perform_destroy(self, instance):
        template_id, kind = instance.id, instance.kind
        instance.delete()
        record_audit_event(
            organization=self.organization, actor=self.request.user,
            action="employee.lifecycle_template_deleted", target_type="EmployeeLifecycleChecklistTemplate",
            target_id=template_id, metadata={"kind": kind},
        )


class EmployeeLifecycleChecklistItemView(OrganizationScopedMixin, APIView):
    @transaction.atomic
    def patch(self, request, checklist_id, item_id, *args, **kwargs):
        checklist = EmployeeLifecycleChecklist.objects.select_for_update().filter(
            organization=self.organization, id=checklist_id,
        ).first()
        if checklist is None:
            raise NotFound("Checklist not found.")
        item = EmployeeLifecycleChecklistItem.objects.select_for_update().filter(
            checklist=checklist, id=item_id,
        ).first()
        if item is None:
            raise NotFound("Checklist item not found.")
        serializer = EmployeeLifecycleChecklistItemUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_complete = serializer.validated_data["is_complete"]
        item.is_complete = is_complete
        item.completed_by = request.user if is_complete else None
        item.completed_at = timezone.now() if is_complete else None
        item.save(update_fields=("is_complete", "completed_by", "completed_at"))
        was_completed = checklist.status == EmployeeLifecycleChecklist.Status.COMPLETED
        ready = not checklist.items.filter(is_required=True, is_complete=False).exists()
        checklist.status = EmployeeLifecycleChecklist.Status.COMPLETED if ready else EmployeeLifecycleChecklist.Status.OPEN
        checklist.completed_at = timezone.now() if ready else None
        checklist.save(update_fields=("status", "completed_at"))
        if ready and not was_completed and checklist.kind == EmployeeLifecycleChecklist.Kind.ONBOARDING:
            from automation.models import AutomationRule
            from automation.services import execute_resource_event
            execute_resource_event(
                organization=self.organization,
                trigger=AutomationRule.Trigger.ONBOARDING_COMPLETED,
                source_event_key=f"onboarding-completed:{checklist.id}",
                event_label=f"Onboarding completed: {checklist.employee.employee_code}",
                employee=checklist.employee,
            )
        record_audit_event(
            organization=self.organization, actor=request.user,
            action="employee.lifecycle_checklist_item_updated", target_type="EmployeeLifecycleChecklistItem",
            target_id=item.id, metadata={"checklist_id": str(checklist.id), "is_complete": is_complete},
        )
        checklist = EmployeeLifecycleChecklist.objects.select_related("employee__user").prefetch_related("items").get(pk=checklist.pk)
        return Response(EmployeeLifecycleChecklistSerializer(checklist).data)


class TeamListCreateView(ScopedTeamQuerysetMixin, generics.ListCreateAPIView):
    serializer_class = TeamSerializer

    def get_queryset(self):
        return self.get_scoped_team_queryset()


class TeamDetailView(ScopedTeamQuerysetMixin, generics.RetrieveUpdateAPIView):
    serializer_class = TeamSerializer

    def get_queryset(self):
        return self.get_scoped_team_queryset()


class TeamMemberListCreateView(OrganizationScopedMixin, generics.ListCreateAPIView):
    serializer_class = TeamMembershipSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        try:
            self.team = Team.objects.get(id=self.kwargs["team_id"], organization=self.organization)
        except Team.DoesNotExist:
            raise NotFound("Team not found.") from None

    def get_queryset(self):
        queryset = TeamMembership.objects.filter(team=self.team).select_related("employee", "employee__user")
        if self.membership.role == "EMPLOYEE":
            return queryset.filter(employee__user=self.request.user)
        if self.membership.role in {"MANAGER", "TEAM_LEAD"} and not managed_teams_for(self.request.user).filter(id=self.team.id).exists():
            return queryset.none()
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["team"] = self.team
        return context
