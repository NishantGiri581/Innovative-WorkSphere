import csv
import json
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.http import HttpResponse
from rest_framework import generics, serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.models import AuditRetentionPolicy
from audit.serializers import AuditEventSerializer, AuditRetentionPolicySerializer
from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership


class AuditOrganizationScopeMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        try:
            self.membership = OrganizationMembership.objects.select_related("organization").get(
                organization_id=self.kwargs["organization_id"],
                organization__status=Organization.Status.ACTIVE,
                user=request.user,
                is_active=True,
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        self.organization = self.membership.organization
        if self.membership.role not in {
            OrganizationMembership.Role.COMPANY_ADMIN,
            OrganizationMembership.Role.HR_ADMIN,
        }:
            raise PermissionDenied("Your organization role cannot read audit events.")


class AuditEventListView(AuditOrganizationScopeMixin, generics.ListAPIView):
    serializer_class = AuditEventSerializer

    def get_queryset(self):
        return self.organization.audit_events.select_related("actor").order_by("-created_at", "-id")


class AuditEventExportView(AuditOrganizationScopeMixin, APIView):
    class QuerySerializer(serializers.Serializer):
        action = serializers.CharField(required=False, max_length=100)
        start_date = serializers.DateField(required=False)
        end_date = serializers.DateField(required=False)

        def validate(self, attrs):
            if attrs.get("start_date") and attrs.get("end_date") and attrs["start_date"] > attrs["end_date"]:
                raise serializers.ValidationError({"date_range": "start_date must be on or before end_date."})
            return attrs

    def get(self, request, organization_id):
        query = self.QuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        events = self.organization.audit_events.select_related("actor").order_by("created_at", "id")
        if params.get("action"):
            events = events.filter(action=params["action"])
        zone = ZoneInfo(self.organization.timezone)
        if params.get("start_date"):
            events = events.filter(created_at__gte=datetime.combine(params["start_date"], time.min, tzinfo=zone))
        if params.get("end_date"):
            exclusive_end = params["end_date"] + timedelta(days=1)
            events = events.filter(created_at__lt=datetime.combine(exclusive_end, time.min, tzinfo=zone))
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="worksphere-audit-events.csv"'
        response["Cache-Control"] = "private, no-store"
        writer = csv.writer(response)
        writer.writerow(("created_at", "actor_id", "actor_email", "action", "target_type", "target_id", "correlation_id", "metadata_json"))
        for event in events.iterator(chunk_size=1000):
            cells = (
                event.created_at.isoformat(), event.actor_id or "", event.actor.email if event.actor else "",
                event.action, event.target_type, event.target_id, str(event.correlation_id),
                json.dumps(event.metadata, ensure_ascii=False, sort_keys=True),
            )
            writer.writerow(tuple("'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value for value in cells))
        return response


class AuditRetentionPolicyView(AuditOrganizationScopeMixin, APIView):
    class InputSerializer(serializers.Serializer):
        retention_days = serializers.IntegerField(min_value=1, max_value=36500)

    def get(self, request, organization_id):
        policy = AuditRetentionPolicy.objects.filter(organization=self.organization).first()
        if policy is None:
            return Response({"retention_days": None, "updated_at": None})
        return Response(AuditRetentionPolicySerializer(policy).data)

    @transaction.atomic
    def put(self, request, organization_id):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy, created = AuditRetentionPolicy.objects.update_or_create(
            organization=self.organization,
            defaults={"retention_days": serializer.validated_data["retention_days"], "updated_by": request.user},
        )
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="audit.retention_policy_created" if created else "audit.retention_policy_updated",
            target_type="AuditRetentionPolicy",
            target_id=policy.pk,
            metadata={"retention_days": policy.retention_days},
        )
        return Response(AuditRetentionPolicySerializer(policy).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, organization_id):
        policy = AuditRetentionPolicy.objects.filter(organization=self.organization).first()
        if policy:
            record_audit_event(
                organization=self.organization,
                actor=request.user,
                action="audit.retention_policy_disabled",
                target_type="AuditRetentionPolicy",
                target_id=policy.pk,
                metadata={"retention_days": policy.retention_days},
            )
            policy.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
