from django.urls import include, path

from organizations.views import (
    OrganizationDetailView,
    OrganizationListCreateView,
    OrganizationMembershipDetailView,
    OrganizationMembershipListCreateView,
)


urlpatterns = [
    path("organizations/", OrganizationListCreateView.as_view(), name="organization-list"),
    path("organizations/<uuid:pk>/", OrganizationDetailView.as_view(), name="organization-detail"),
    path(
        "organizations/<uuid:organization_id>/memberships/",
        OrganizationMembershipListCreateView.as_view(),
        name="organization-membership-list",
    ),
    path(
        "organizations/<uuid:organization_id>/memberships/<uuid:pk>/",
        OrganizationMembershipDetailView.as_view(),
        name="organization-membership-detail",
    ),
    path("organizations/<uuid:organization_id>/", include("people.urls")),
    path("organizations/<uuid:organization_id>/", include("tasks.urls")),
    path("organizations/<uuid:organization_id>/", include("work_sessions.urls")),
    path("organizations/<uuid:organization_id>/", include("analytics.urls")),
    path("organizations/<uuid:organization_id>/", include("notifications.urls")),
]
