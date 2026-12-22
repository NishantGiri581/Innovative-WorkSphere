from django.urls import path

from analytics.views import OrganizationAnalyticsSummaryView


urlpatterns = [
    path("analytics/summary/", OrganizationAnalyticsSummaryView.as_view(), name="analytics-summary"),
]
