import logging
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from notifications.models import NotificationOutbox
from notifications.serializers import NotificationSerializer


logger = logging.getLogger(__name__)
LEASE_DURATION = timedelta(minutes=2)
MAX_RETRY_SECONDS = 300


def _claim_deliveries(*, now, limit):
    with transaction.atomic():
        deliveries = list(
            NotificationOutbox.objects.select_for_update(skip_locked=True)
            .filter(
                Q(status=NotificationOutbox.Status.PENDING) | Q(status=NotificationOutbox.Status.SENDING),
                available_at__lte=now,
            )
            .select_related("notification__organization", "notification__recipient")
            .order_by("created_at", "id")[:limit]
        )
        if deliveries:
            NotificationOutbox.objects.filter(pk__in=[item.pk for item in deliveries]).update(
                status=NotificationOutbox.Status.SENDING,
                available_at=now + LEASE_DURATION,
                attempts=F("attempts") + 1,
            )
            for item in deliveries:
                item.status = NotificationOutbox.Status.SENDING
                item.attempts += 1
        return deliveries


def dispatch_pending_notifications(*, now=None, limit=100):
    now = now or timezone.now()
    deliveries = _claim_deliveries(now=now, limit=limit)
    channel_layer = get_channel_layer()
    sent_count = 0
    for delivery in deliveries:
        notification = delivery.notification
        try:
            if channel_layer is None:
                raise RuntimeError("Channel layer is not configured")
            group_name = f"notification_{notification.organization_id.hex}_{notification.recipient_id}"
            async_to_sync(channel_layer.group_send)(
                group_name,
                {"type": "notification.created", "notification": NotificationSerializer(notification).data},
            )
        except Exception as exc:
            retry_seconds = min(2 ** min(delivery.attempts, 8), MAX_RETRY_SECONDS)
            NotificationOutbox.objects.filter(pk=delivery.pk).update(
                status=NotificationOutbox.Status.PENDING,
                available_at=now + timedelta(seconds=retry_seconds),
                last_error=str(exc)[:1000],
            )
            logger.warning("Notification delivery %s failed and will retry: %s", delivery.pk, exc)
            continue

        NotificationOutbox.objects.filter(pk=delivery.pk).update(
            status=NotificationOutbox.Status.SENT,
            sent_at=timezone.now(),
            last_error="",
        )
        sent_count += 1
    return sent_count
