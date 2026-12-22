from django.contrib import admin
from django.urls import include, path

from config.health import HealthCheckView


urlpatterns = [
    path("api/v1/health/", HealthCheckView.as_view(), name="health"),
    path("admin/", admin.site.urls),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/", include("organizations.urls")),
]
