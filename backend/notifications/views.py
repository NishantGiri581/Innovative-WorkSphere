from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from notifications.models import Notification
from notifications.serializers import NotificationSerializer
from organizations.models import Organization, OrganizationMembership


class OrganizationNotificationScopeMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(
            Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE
        )
        if not OrganizationMembership.objects.filter(
            organization=self.organization, user=request.user, is_active=True
        ).exists():
            raise NotFound("Organization not found.")


class NotificationInboxView(OrganizationNotificationScopeMixin, APIView):
    def get(self, request, organization_id):
        queryset = Notification.objects.filter(
            organization=self.organization, recipient=request.user
        ).order_by("-created_at", "id")
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return Response({
            "unread_count": queryset.filter(read_at__isnull=True).count(),
            "count": paginator.page.paginator.count,
            "next": paginator.get_next_link(),
            "previous": paginator.get_previous_link(),
            "results": NotificationSerializer(page, many=True).data,
        })


class NotificationReadView(OrganizationNotificationScopeMixin, APIView):
    def post(self, request, organization_id, notification_id):
        notification = get_object_or_404(
            Notification, organization=self.organization, recipient=request.user, id=notification_id
        )
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=("read_at",))
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)
