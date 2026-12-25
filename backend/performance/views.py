from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership
from performance.models import PerformanceGoal, PerformanceReview
from performance.serializers import PerformanceGoalSerializer, PerformanceReviewActionSerializer, PerformanceReviewSerializer
from people.permissions import managed_teams_for


ADMIN_ROLES = {OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN}
TEAM_ROLES = {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}


class PerformanceMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        try:
            self.membership = OrganizationMembership.objects.get(organization=self.organization, user=request.user, is_active=True)
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None

    def get_serializer_context(self):
        return {"request": self.request, "view": self, "organization": self.organization, "membership": self.membership}

    def employee_scope(self, queryset):
        if self.membership.role in ADMIN_ROLES:
            return queryset
        if self.membership.role in TEAM_ROLES:
            return queryset.filter(Q(employee__team_memberships__team__in=managed_teams_for(self.request.user)) | Q(employee__user=self.request.user)).distinct()
        return queryset.filter(employee__user=self.request.user)


class PerformanceReviewListCreateView(PerformanceMixin, generics.ListCreateAPIView):
    serializer_class = PerformanceReviewSerializer

    def get_queryset(self):
        reviews = PerformanceReview.objects.filter(organization=self.organization).select_related("employee__user", "reviewer")
        if self.membership.role in ADMIN_ROLES | TEAM_ROLES:
            return self.employee_scope(reviews)
        return reviews.filter(employee__user=self.request.user, status__in=(PerformanceReview.Status.SHARED, PerformanceReview.Status.ACKNOWLEDGED))

    def create(self, request, *args, **kwargs):
        if self.membership.role not in ADMIN_ROLES | TEAM_ROLES:
            raise PermissionDenied("Only HR, Company Admin and managers can create performance reviews.")
        return super().create(request, *args, **kwargs)


class PerformanceReviewDetailView(PerformanceMixin, APIView):
    def post(self, request, organization_id, review_id):
        review = get_object_or_404(self.get_queryset(), id=review_id)
        serializer = PerformanceReviewActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]
        if action == "share":
            if self.membership.role not in ADMIN_ROLES | TEAM_ROLES:
                raise PermissionDenied("Only management can share a performance review.")
            if review.status != PerformanceReview.Status.DRAFT:
                raise ValidationError({"action": "Only draft reviews can be shared."})
            review.status = PerformanceReview.Status.SHARED
            review.shared_at = timezone.now()
            review.save(update_fields=["status", "shared_at", "updated_at"])
        else:
            if review.employee.user_id != request.user.id:
                raise PermissionDenied("Only the reviewed employee can acknowledge this review.")
            if review.status != PerformanceReview.Status.SHARED:
                raise ValidationError({"action": "Only a shared review can be acknowledged."})
            review.status = PerformanceReview.Status.ACKNOWLEDGED
            review.acknowledged_at = timezone.now()
            review.save(update_fields=["status", "acknowledged_at", "updated_at"])
        record_audit_event(organization=self.organization, actor=request.user, action=f"performance.review_{action}d", target_type="PerformanceReview", target_id=review.id, metadata={"employee_id": str(review.employee_id), "status": review.status})
        return Response(PerformanceReviewSerializer(review, context=self.get_serializer_context()).data)

    def get_queryset(self):
        reviews = PerformanceReview.objects.filter(organization=self.organization).select_related("employee__user", "reviewer")
        if self.membership.role in ADMIN_ROLES | TEAM_ROLES:
            return self.employee_scope(reviews)
        return reviews.filter(employee__user=self.request.user, status__in=(PerformanceReview.Status.SHARED, PerformanceReview.Status.ACKNOWLEDGED))


class PerformanceGoalListCreateView(PerformanceMixin, generics.ListCreateAPIView):
    serializer_class = PerformanceGoalSerializer

    def get_queryset(self):
        goals = PerformanceGoal.objects.filter(organization=self.organization).select_related("employee__user")
        return self.employee_scope(goals)


class PerformanceGoalDetailView(PerformanceMixin, APIView):
    def patch(self, request, organization_id, goal_id):
        goal = get_object_or_404(self.get_queryset(), id=goal_id)
        serializer = PerformanceGoalSerializer(goal, data=request.data, partial=True, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        if self.membership.role not in ADMIN_ROLES | TEAM_ROLES and goal.employee.user_id != request.user.id:
            raise PermissionDenied("Employees can update only their own goals.")
        saved = serializer.save()
        record_audit_event(organization=self.organization, actor=request.user, action="performance.goal_updated", target_type="PerformanceGoal", target_id=saved.id, metadata={"employee_id": str(saved.employee_id), "progress": saved.progress, "status": saved.status})
        return Response(PerformanceGoalSerializer(saved, context=self.get_serializer_context()).data)

    def get_queryset(self):
        return self.employee_scope(PerformanceGoal.objects.filter(organization=self.organization).select_related("employee__user"))
