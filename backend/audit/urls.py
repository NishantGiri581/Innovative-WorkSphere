from django.urls import path

from audit.views import AuditEventExportView, AuditEventListView, AuditRetentionPolicyView


urlpatterns = [
    path("audit-events/", AuditEventListView.as_view(), name="organization-audit-event-list"),
    path("audit-events/export/", AuditEventExportView.as_view(), name="organization-audit-event-export"),
    path("audit-retention/", AuditRetentionPolicyView.as_view(), name="organization-audit-retention-policy"),
]
