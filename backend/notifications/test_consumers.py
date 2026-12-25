from asgiref.sync import async_to_sync
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings
from rest_framework_simplejwt.tokens import RefreshToken

from config.asgi import application
from notifications.models import Notification
from notifications.outbox import dispatch_pending_notifications
from notifications.services import create_notification
from organizations.models import Organization, OrganizationMembership


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
class NotificationConsumerTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="employee@socket.test", password="Secure-passphrase-382!"
        )
        self.org = Organization.objects.create(name="Socket Org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.org, user=self.user, role=OrganizationMembership.Role.EMPLOYEE
        )

    def communicator(self, token, organization_id=None):
        organization_id = organization_id or self.org.id
        return WebsocketCommunicator(
            application,
            f"/ws/organizations/{organization_id}/notifications/",
            headers=[
                (b"origin", b"http://testserver"),
                (b"cookie", f"worksphere_access={token}".encode()),
            ],
            subprotocols=["worksphere.notifications.v1"],
        )

    def cookie_communicator(self, token, organization_id=None):
        organization_id = organization_id or self.org.id
        return WebsocketCommunicator(
            application,
            f"/ws/organizations/{organization_id}/notifications/",
            headers=[
                (b"origin", b"http://testserver"),
                (b"cookie", f"worksphere_access={token}".encode()),
            ],
            subprotocols=["worksphere.notifications.v1"],
        )

    def test_active_member_receives_only_their_persisted_notifications(self):
        token = str(RefreshToken.for_user(self.user).access_token)
        communicator = self.communicator(token)

        async def exercise_stream():
            connected, protocol = await communicator.connect()
            self.assertTrue(connected)
            self.assertEqual(protocol, "worksphere.notifications.v1")

            notice = await sync_to_async(create_notification)(
                organization=self.org,
                recipient=self.user,
                kind=Notification.Kind.TASK_ASSIGNED,
                event_key="socket-event",
                title="Task assigned",
                body="Prepare the release",
            )
            await sync_to_async(dispatch_pending_notifications)()
            event = await communicator.receive_json_from()
            self.assertEqual(event["type"], "notification.created")
            self.assertEqual(event["notification"]["id"], str(notice.id))
            await communicator.disconnect()

        async_to_sync(exercise_stream)()

    def test_active_member_can_authenticate_the_websocket_from_the_httponly_access_cookie(self):
        token = str(RefreshToken.for_user(self.user).access_token)
        communicator = self.cookie_communicator(token)

        async def exercise_stream():
            connected, protocol = await communicator.connect()
            self.assertTrue(connected)
            self.assertEqual(protocol, "worksphere.notifications.v1")
            await communicator.disconnect()

        async_to_sync(exercise_stream)()

    def test_user_without_active_organization_membership_is_rejected(self):
        outsider = get_user_model().objects.create_user(
            email="outsider@socket.test", password="Secure-passphrase-382!"
        )
        token = str(RefreshToken.for_user(outsider).access_token)
        connected, close_code = async_to_sync(self.communicator(token).connect)()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

    def test_missing_or_invalid_token_is_rejected(self):
        connected, close_code = async_to_sync(self.communicator("invalid").connect)()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4401)
        no_token = WebsocketCommunicator(
            application,
            f"/ws/organizations/{self.org.id}/notifications/",
            headers=[(b"origin", b"http://testserver")],
            subprotocols=["worksphere.notifications.v1"],
        )
        connected, close_code = async_to_sync(no_token.connect)()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4401)

    def test_bearer_token_in_websocket_subprotocol_is_not_accepted(self):
        token = str(RefreshToken.for_user(self.user).access_token)
        communicator = WebsocketCommunicator(
            application,
            f"/ws/organizations/{self.org.id}/notifications/",
            headers=[(b"origin", b"http://testserver")],
            subprotocols=[f"worksphere.jwt.{token}", "worksphere.notifications.v1"],
        )
        connected, close_code = async_to_sync(communicator.connect)()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4401)

    def test_websocket_rejects_untrusted_browser_origin(self):
        token = str(RefreshToken.for_user(self.user).access_token)
        communicator = WebsocketCommunicator(
            application,
            f"/ws/organizations/{self.org.id}/notifications/",
            headers=[
                (b"origin", b"https://attacker.example"),
                (b"cookie", f"worksphere_access={token}".encode()),
            ],
            subprotocols=["worksphere.notifications.v1"],
        )

        connected, close_code = async_to_sync(communicator.connect)()

        self.assertFalse(connected)
