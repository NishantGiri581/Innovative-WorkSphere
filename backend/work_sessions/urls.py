from django.urls import path
from work_sessions.views import (
    ActivityEventBatchView,
    CurrentWorkSessionView,
    DeviceListCreateView,
    WorkSessionStartView,
    WorkSessionStopView,
    MyActivityEventListView,
)
urlpatterns = [
    path("devices/", DeviceListCreateView.as_view(), name="device-list"),
    path("work-sessions/current/", CurrentWorkSessionView.as_view(), name="work-session-current"),
    path("work-sessions/start/", WorkSessionStartView.as_view(), name="work-session-start"),
    path("work-sessions/<uuid:session_id>/stop/", WorkSessionStopView.as_view(), name="work-session-stop"),
    path("activity-events/batch/", ActivityEventBatchView.as_view(), name="activity-event-batch"),
    path("activity-events/me/", MyActivityEventListView.as_view(), name="my-activity-event-list"),
]
