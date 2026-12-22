from rest_framework import generics, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.filters import SearchFilter
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from people.models import Department, Employee, Team, TeamMembership
from people.permissions import (
    OrganizationScopedMixin,
    ScopedEmployeeQuerysetMixin,
    ScopedTeamQuerysetMixin,
)
from people.serializers import DepartmentSerializer, EmployeeSerializer, TeamMembershipSerializer, TeamSerializer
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
        if self.membership.role in {"MANAGER", "TEAM_LEAD"} and (
            self.team.manager_id is None or self.team.manager.user_id != self.request.user.id
        ):
            return queryset.none()
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["team"] = self.team
        return context
