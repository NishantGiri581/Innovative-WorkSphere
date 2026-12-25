from django.urls import path

from automation.views import (
    AutomationExecutionListView,
    AutomationExecutionRetryView,
    AutomationRuleDetailView,
    AutomationRuleListCreateView,
)


urlpatterns = [
    path("automation/rules/", AutomationRuleListCreateView.as_view(), name="automation-rule-list"),
    path("automation/rules/<uuid:rule_id>/", AutomationRuleDetailView.as_view(), name="automation-rule-detail"),
    path("automation/executions/", AutomationExecutionListView.as_view(), name="automation-execution-list"),
    path("automation/executions/<uuid:execution_id>/retry/", AutomationExecutionRetryView.as_view(), name="automation-execution-retry"),
]
