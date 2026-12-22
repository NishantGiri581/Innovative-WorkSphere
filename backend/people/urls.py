from django.urls import path

from people.views import (
    DepartmentDetailView,
    DepartmentListCreateView,
    EmployeeImportView,
    EmployeeDetailView,
    EmployeeListCreateView,
    TeamDetailView,
    TeamListCreateView,
    TeamMemberListCreateView,
)


urlpatterns = [
    path("departments/", DepartmentListCreateView.as_view(), name="department-list"),
    path("departments/<uuid:pk>/", DepartmentDetailView.as_view(), name="department-detail"),
    path("employees/", EmployeeListCreateView.as_view(), name="employee-list"),
    path("employees/import/", EmployeeImportView.as_view(), name="employee-import"),
    path("employees/<uuid:pk>/", EmployeeDetailView.as_view(), name="employee-detail"),
    path("teams/", TeamListCreateView.as_view(), name="team-list"),
    path("teams/<uuid:pk>/", TeamDetailView.as_view(), name="team-detail"),
    path("teams/<uuid:team_id>/members/", TeamMemberListCreateView.as_view(), name="team-member-list"),
]
