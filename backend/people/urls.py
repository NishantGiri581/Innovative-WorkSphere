from django.urls import path

from people.views import (
    DepartmentDetailView,
    DepartmentListCreateView,
    EmployeeImportView,
    EmployeeDetailView,
    EmployeeCredentialsView,
    EmployeeOffboardView,
    EmployeeLifecycleChecklistItemView,
    EmployeeLifecycleChecklistListCreateView,
    EmployeeLifecycleChecklistTemplateDetailView,
    EmployeeLifecycleChecklistTemplateListCreateView,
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
    path("employees/<uuid:employee_id>/credentials/", EmployeeCredentialsView.as_view(), name="employee-credentials"),
    path("employees/<uuid:employee_id>/offboard/", EmployeeOffboardView.as_view(), name="employee-offboard"),
    path("employee-lifecycle-checklists/", EmployeeLifecycleChecklistListCreateView.as_view(), name="employee-lifecycle-checklist-list"),
    path("employee-lifecycle-checklists/<uuid:checklist_id>/items/<uuid:item_id>/", EmployeeLifecycleChecklistItemView.as_view(), name="employee-lifecycle-checklist-item"),
    path("employee-lifecycle-checklist-templates/", EmployeeLifecycleChecklistTemplateListCreateView.as_view(), name="employee-lifecycle-checklist-template-list"),
    path("employee-lifecycle-checklist-templates/<uuid:pk>/", EmployeeLifecycleChecklistTemplateDetailView.as_view(), name="employee-lifecycle-checklist-template-detail"),
    path("teams/", TeamListCreateView.as_view(), name="team-list"),
    path("teams/<uuid:pk>/", TeamDetailView.as_view(), name="team-detail"),
    path("teams/<uuid:team_id>/members/", TeamMemberListCreateView.as_view(), name="team-member-list"),
]
