from django.urls import path

from analytics.views import OrganizationAnalyticsExcelExportView, OrganizationAnalyticsExportView, OrganizationAnalyticsPdfExportView, OrganizationAnalyticsSummaryView


urlpatterns = [
    path("analytics/summary/export.csv", OrganizationAnalyticsExportView.as_view(), name="analytics-summary-export"),
    path("analytics/summary/export.xlsx", OrganizationAnalyticsExcelExportView.as_view(), name="analytics-summary-export-xlsx"),
    path("analytics/summary/export.pdf", OrganizationAnalyticsPdfExportView.as_view(), name="analytics-summary-export-pdf"),
    path("analytics/summary/", OrganizationAnalyticsSummaryView.as_view(), name="analytics-summary"),
]
