from django.db import transaction

from notifications.models import Notification
from notifications.models import NotificationOutbox


@transaction.atomic
def create_notification(*, organization, kind, event_key, title, body, recipient=None, recipient_id=None):
    target_id = recipient_id if recipient_id is not None else recipient.pk
    notification, _created = Notification.objects.get_or_create(
        organization=organization,
        recipient_id=target_id,
        event_key=event_key,
        defaults={"kind": kind, "title": title, "body": body},
    )
    if _created:
        NotificationOutbox.objects.create(notification=notification)
    return notification
