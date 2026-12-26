from django.urls import path

from team_calendar.views import CalendarFeedTokenView, CalendarSubscriptionFeedView, GoogleCalendarConnectionView, GoogleCalendarSyncView, TeamCalendarEventDetailView, TeamCalendarEventListCreateView


urlpatterns = [
    path("calendar/events/", TeamCalendarEventListCreateView.as_view(), name="team-calendar-event-list"),
    path("calendar/events/<uuid:event_id>/", TeamCalendarEventDetailView.as_view(), name="team-calendar-event-detail"),
    path("calendar/feed-token/", CalendarFeedTokenView.as_view(), name="calendar-feed-token"),
    path("calendar/feeds/<str:token>.ics", CalendarSubscriptionFeedView.as_view(), name="calendar-subscription-feed"),
    path("calendar/google/connection/", GoogleCalendarConnectionView.as_view(), name="google-calendar-connection"),
    path("calendar/google/sync/", GoogleCalendarSyncView.as_view(), name="google-calendar-sync"),
]
