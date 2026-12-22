from datetime import timedelta
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.layers import InMemoryChannelLayer
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from notifications.models import Notification, NotificationOutbox
from notifications.outbox import dispatch_pending_notifications
from notifications.services import create_notification
from organizations.models import Organization, OrganizationMembership


class NotificationOutboxTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="outbox@example.com", password="Valid-passphrase-743!"
        )
        self.organization = Organization.objects.create(name="Outbox Org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.organization, user=self.user, role=OrganizationMembership.Role.EMPLOYEE
        )

    def notification(self):
        return create_notification(
            organization=self.organization,
            recipient=self.user,
            kind=Notification.Kind.TASK_ASSIGNED,
            event_key="task:created",
            title="Task assigned",
            body="Prepare a release",
        )

    def test_notification_and_delivery_intent_are_saved_without_inline_push(self):
        notice = self.notification()

        delivery = NotificationOutbox.objects.get(notification=notice)

        self.assertEqual(delivery.status, NotificationOutbox.Status.PENDING)
        self.assertEqual(delivery.attempts, 0)

    def test_duplicate_notification_event_creates_one_delivery_intent(self):
        first = self.notification()
        second = self.notification()

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(NotificationOutbox.objects.filter(notification=first).count(), 1)

    def test_notification_rolls_back_if_its_delivery_intent_cannot_be_saved(self):
        with patch("notifications.services.NotificationOutbox.objects.create", side_effect=RuntimeError("db unavailable")):
            with self.assertRaisesRegex(RuntimeError, "db unavailable"):
                self.notification()

        self.assertFalse(Notification.objects.filter(organization=self.organization).exists())

    def test_worker_dispatches_and_marks_delivery_sent(self):
        notice = self.notification()
        layer = InMemoryChannelLayer()
        channel = async_to_sync(layer.new_channel)()
        group_name = f"notification_{self.organization.id.hex}_{self.user.id}"
        async_to_sync(layer.group_add)(group_name, channel)

        with patch("notifications.outbox.get_channel_layer", return_value=layer):
            sent_count = dispatch_pending_notifications()

        event = async_to_sync(layer.receive)(channel)
        delivery = NotificationOutbox.objects.get(notification=notice)
        self.assertEqual(sent_count, 1)
        self.assertEqual(event["type"], "notification.created")
        self.assertEqual(event["notification"]["id"], str(notice.id))
        self.assertEqual(delivery.status, NotificationOutbox.Status.SENT)
        self.assertEqual(delivery.attempts, 1)

    def test_failed_dispatch_is_retried_with_backoff(self):
        notice = self.notification()
        current = timezone.now()

        with patch("notifications.outbox.get_channel_layer", return_value=None):
            sent_count = dispatch_pending_notifications(now=current)

        delivery = NotificationOutbox.objects.get(notification=notice)
        self.assertEqual(sent_count, 0)
        self.assertEqual(delivery.status, NotificationOutbox.Status.PENDING)
        self.assertEqual(delivery.attempts, 1)
        self.assertGreaterEqual(delivery.available_at, current + timedelta(seconds=2))
        self.assertIn("channel layer", delivery.last_error.lower())

        layer = InMemoryChannelLayer()
        with patch("notifications.outbox.get_channel_layer", return_value=layer):
            self.assertEqual(dispatch_pending_notifications(now=current + timedelta(seconds=1)), 0)
            self.assertEqual(dispatch_pending_notifications(now=current + timedelta(seconds=3)), 1)

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, NotificationOutbox.Status.SENT)
        self.assertEqual(delivery.attempts, 2)

    def test_worker_reclaims_expired_processing_lease(self):
        notice = self.notification()
        delivery = NotificationOutbox.objects.get(notification=notice)
        delivery.status = NotificationOutbox.Status.SENDING
        delivery.available_at = timezone.now() - timedelta(seconds=1)
        delivery.save(update_fields=["status", "available_at"])
        layer = InMemoryChannelLayer()

        with patch("notifications.outbox.get_channel_layer", return_value=layer):
            sent_count = dispatch_pending_notifications()

        self.assertEqual(sent_count, 1)
        self.assertEqual(delivery.__class__.objects.get(pk=delivery.pk).status, NotificationOutbox.Status.SENT)
