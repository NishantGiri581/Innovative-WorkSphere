from django.urls import path

from notifications.consumers import NotificationConsumer

websocket_urlpatterns = [
    path(
        "ws/organizations/<uuid:organization_id>/notifications/",
        NotificationConsumer.as_asgi(),
    ),
]
