from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import NotFound
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from organizations.models import Organization, OrganizationMembership
from analytics.services import organization_summary


class OrganizationAnalyticsSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, organization_id):
        organization = get_object_or_404(Organization, id=organization_id, status=Organization.Status.ACTIVE)
        try:
            membership = OrganizationMembership.objects.get(
                organization=organization, user=request.user, is_active=True
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        raw_period = request.query_params.get("period_days", "30")
        try:
            period_days = int(raw_period)
        except (TypeError, ValueError):
            raise ValidationError({"period_days": "Choose 7, 30, or 90 days."}) from None
        if period_days not in {7, 30, 90}:
            raise ValidationError({"period_days": "Choose 7, 30, or 90 days."})
        report = organization_summary(
            organization=organization, membership=membership, user=request.user, period_days=period_days
        )
        report["period_start"] = report["period_start"].isoformat()
        report["generated_at"] = timezone.now().isoformat()
        return Response(report)
