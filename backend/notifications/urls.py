from django.urls import path

from notifications.views import NotificationInboxView, NotificationReadView


urlpatterns = [
    path("notifications/", NotificationInboxView.as_view(), name="notification-inbox"),
    path("notifications/<uuid:notification_id>/read/", NotificationReadView.as_view(), name="notification-read"),
]
