import os
from unittest import skipUnless

from asgiref.sync import async_to_sync, sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from rest_framework_simplejwt.tokens import RefreshToken

from config.asgi import application
from notifications.models import Notification
from notifications.outbox import dispatch_pending_notifications
from notifications.services import create_notification
from organizations.models import Organization, OrganizationMembership


@skipUnless(os.environ.get("REDIS_URL"), "Redis integration requires REDIS_URL")
class RedisNotificationIntegrationTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="employee@redis-integration.test", password="Secure-passphrase-382!"
        )
        self.organization = Organization.objects.create(name="Redis Integration Org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.user,
            role=OrganizationMembership.Role.EMPLOYEE,
        )

    def test_outbox_delivery_reaches_cookie_authenticated_websocket_through_redis(self):
        token = str(RefreshToken.for_user(self.user).access_token)
        communicator = WebsocketCommunicator(
            application,
            f"/ws/organizations/{self.organization.id}/notifications/",
            headers=[
                (b"origin", b"http://testserver"),
                (b"cookie", f"worksphere_access={token}".encode()),
            ],
            subprotocols=["worksphere.notifications.v1"],
        )

        async def exercise_stream():
            connected, protocol = await communicator.connect()
            self.assertTrue(connected)
            self.assertEqual(protocol, "worksphere.notifications.v1")
            notice = await sync_to_async(create_notification)(
                organization=self.organization,
                recipient=self.user,
                kind=Notification.Kind.TASK_ASSIGNED,
                event_key="redis-integration-task-created",
                title="Task assigned",
                body="Prepare the release",
            )
            delivered = await sync_to_async(dispatch_pending_notifications)()
            self.assertEqual(delivered, 1)
            event = await communicator.receive_json_from(timeout=5)
            self.assertEqual(event["type"], "notification.created")
            self.assertEqual(event["notification"]["id"], str(notice.id))
            await communicator.disconnect()

        async_to_sync(exercise_stream)()
