from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from audit.services import record_audit_event
from automation.models import AutomationExecution, AutomationRule
from automation.serializers import AutomationExecutionSerializer, AutomationRuleSerializer
from automation.services import retry_execution
from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for
from tasks.services import LEAD_ROLES, MANAGER_ROLES


class AutomationScopeMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        try:
            self.membership = OrganizationMembership.objects.select_related("organization").get(
                organization_id=self.kwargs["organization_id"], user=request.user, is_active=True,
                organization__status=Organization.Status.ACTIVE,
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        self.organization = self.membership.organization
        if self.membership.role not in MANAGER_ROLES:
            raise PermissionDenied("Only organization management can use automation.")
        self.manager_employee_id = None
        if self.membership.role in LEAD_ROLES:
            self.manager_employee_id = self.organization.employees.filter(user=request.user).values_list("id", flat=True).first()

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context.update({"organization": self.organization, "membership": self.membership})
        return context

    def scoped_rules(self):
        rules = AutomationRule.objects.filter(organization=self.organization, is_archived=False).select_related("team", "created_by")
        if self.membership.role in LEAD_ROLES:
            rules = rules.filter(team__in=managed_teams_for(self.request.user))
        return rules


class AutomationRuleListCreateView(AutomationScopeMixin, generics.ListCreateAPIView):
    serializer_class = AutomationRuleSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "automation_rules"

    def get_queryset(self):
        return self.scoped_rules()

    def perform_create(self, serializer):
        rule = serializer.save()
        record_audit_event(
            organization=self.organization, actor=self.request.user, action="automation.rule_created",
            target_type="AutomationRule", target_id=rule.id,
            metadata={"trigger": rule.trigger, "recipient": rule.recipient, "team_id": str(rule.team_id) if rule.team_id else None},
        )


class AutomationRuleDetailView(AutomationScopeMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = AutomationRuleSerializer
    lookup_url_kwarg = "rule_id"
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "automation_rules"

    def get_queryset(self):
        return self.scoped_rules()

    def perform_update(self, serializer):
        rule = serializer.save()
        record_audit_event(
            organization=self.organization, actor=self.request.user, action="automation.rule_updated",
            target_type="AutomationRule", target_id=rule.id,
            metadata={"trigger": rule.trigger, "enabled": rule.is_enabled},
        )

    def perform_destroy(self, instance):
        if instance.executions.filter(status=AutomationExecution.Status.FAILED).exists():
            raise ValidationError({"rule": "Resolve failed executions before archiving this rule."})
        record_audit_event(
            organization=self.organization, actor=self.request.user, action="automation.rule_archived",
            target_type="AutomationRule", target_id=instance.id, metadata={"trigger": instance.trigger},
        )
        instance.is_enabled = False
        instance.is_archived = True
        instance.save(update_fields=("is_enabled", "is_archived", "updated_at"))


class AutomationExecutionListView(AutomationScopeMixin, generics.ListAPIView):
    serializer_class = AutomationExecutionSerializer

    def get_queryset(self):
        executions = AutomationExecution.objects.filter(rule__organization=self.organization).select_related("rule", "task")
        if self.membership.role in LEAD_ROLES:
            executions = executions.filter(rule__team__in=managed_teams_for(self.request.user))
        return executions


class AutomationExecutionRetryView(AutomationScopeMixin, APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "automation_retry"

    def post(self, request, organization_id, execution_id):
        execution = get_object_or_404(
            AutomationExecution.objects.select_related("rule", "task", "task__assigned_to"),
            id=execution_id, rule__organization=self.organization,
        )
        if self.membership.role in LEAD_ROLES and execution.rule.team_id is None:
            raise NotFound("Automation execution not found.")
        if self.membership.role in LEAD_ROLES and not managed_teams_for(request.user).filter(id=execution.rule.team_id).exists():
            raise NotFound("Automation execution not found.")
        if not execution.rule.is_enabled or execution.rule.is_archived:
            raise ValidationError({"rule": "Enable the rule before retrying a failed execution."})
        if execution.status != AutomationExecution.Status.FAILED:
            raise ValidationError({"execution": "Only failed automation executions can be retried."})
        results = retry_execution(execution)
        execution.refresh_from_db()
        record_audit_event(
            organization=self.organization, actor=request.user, action="automation.execution_retried",
            target_type="AutomationExecution", target_id=execution.id,
            metadata={"status": execution.status, "attempts": execution.attempts},
        )
        return Response(AutomationExecutionSerializer(execution).data)
