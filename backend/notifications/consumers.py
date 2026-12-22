from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.contrib.auth.models import AnonymousUser

from organizations.models import OrganizationMembership


@database_sync_to_async
def has_active_membership(user_id, organization_id):
    return OrganizationMembership.objects.filter(
        user_id=user_id, organization_id=organization_id, is_active=True
    ).exists()


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user", AnonymousUser())
        if not user.is_authenticated:
            await self.close(code=4401)
            return

        organization_id = self.scope["url_route"]["kwargs"]["organization_id"]
        if not await has_active_membership(user.id, organization_id):
            await self.close(code=4403)
            return

        protocols = self.scope.get("subprotocols", [])
        if "worksphere.notifications.v1" not in protocols:
            await self.close(code=4400)
            return

        self.group_name = f"notification_{organization_id.hex}_{user.id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept(subprotocol="worksphere.notifications.v1")

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def notification_created(self, event):
        await self.send_json({"type": "notification.created", "notification": event["notification"]})
