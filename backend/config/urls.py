from django.contrib import admin
from django.urls import include, path

from config.health import HealthCheckView
from config.scheduled import ScheduledWorkView
from team_calendar.views import GoogleCalendarOAuthCallbackView


urlpatterns = [
    path("api/v1/health/", HealthCheckView.as_view(), name="health"),
    path("api/v1/internal/scheduled-work/", ScheduledWorkView.as_view(), name="scheduled-work"),
    path("api/v1/calendar/google/callback/", GoogleCalendarOAuthCallbackView.as_view(), name="google-calendar-oauth-callback"),
    path("admin/", admin.site.urls),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/", include("organizations.urls")),
]
