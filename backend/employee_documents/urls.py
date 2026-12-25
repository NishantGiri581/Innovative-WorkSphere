from django.urls import path

from employee_documents.views import EmployeeDocumentDetailView, EmployeeDocumentDownloadView, EmployeeDocumentListCreateView, EmployeeDocumentRetentionPolicyView


urlpatterns = [
    path("employee-documents/", EmployeeDocumentListCreateView.as_view(), name="employee-document-list"),
    path("employee-documents/<uuid:document_id>/", EmployeeDocumentDetailView.as_view(), name="employee-document-detail"),
    path("employee-documents/<uuid:document_id>/download/", EmployeeDocumentDownloadView.as_view(), name="employee-document-download"),
    path("employee-documents/retention-policy/", EmployeeDocumentRetentionPolicyView.as_view(), name="employee-document-retention-policy"),
]
