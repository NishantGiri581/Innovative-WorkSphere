from django.urls import include, path

from organizations.views import (
    InvitationAcceptView,
    OrganizationInvitationDetailView,
    OrganizationInvitationListCreateView,
    OrganizationInvitationResendView,
    OrganizationDetailView,
    OrganizationListCreateView,
    OrganizationMembershipDetailView,
    OrganizationMembershipListCreateView,
)


urlpatterns = [
    path("invitations/accept/", InvitationAcceptView.as_view(), name="invitation-accept"),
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
    path(
        "organizations/<uuid:organization_id>/invitations/",
        OrganizationInvitationListCreateView.as_view(),
        name="organization-invitation-list",
    ),
    path(
        "organizations/<uuid:organization_id>/invitations/<uuid:invitation_id>/",
        OrganizationInvitationDetailView.as_view(),
        name="organization-invitation-detail",
    ),
    path(
        "organizations/<uuid:organization_id>/invitations/<uuid:invitation_id>/resend/",
        OrganizationInvitationResendView.as_view(),
        name="organization-invitation-resend",
    ),
    path("organizations/<uuid:organization_id>/", include("people.urls")),
    path("organizations/<uuid:organization_id>/", include("projects.urls")),
    path("organizations/<uuid:organization_id>/", include("tasks.urls")),
    path("organizations/<uuid:organization_id>/", include("attendance.urls")),
    path("organizations/<uuid:organization_id>/", include("helpdesk.urls")),
    path("organizations/<uuid:organization_id>/", include("team_calendar.urls")),
    path("organizations/<uuid:organization_id>/", include("announcements.urls")),
    path("organizations/<uuid:organization_id>/", include("assets.urls")),
    path("organizations/<uuid:organization_id>/", include("employee_documents.urls")),
    path("organizations/<uuid:organization_id>/", include("analytics.urls")),
    path("organizations/<uuid:organization_id>/", include("performance.urls")),
    path("organizations/<uuid:organization_id>/", include("notifications.urls")),
    path("organizations/<uuid:organization_id>/", include("audit.urls")),
    path("organizations/<uuid:organization_id>/", include("automation.urls")),
]
