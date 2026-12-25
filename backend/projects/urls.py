from django.urls import path

from projects.views import (
    ProjectDetailView,
    ProjectListCreateView,
    ProjectMilestoneDetailView,
    ProjectMilestoneListCreateView,
)


urlpatterns = [
    path("projects/", ProjectListCreateView.as_view(), name="project-list"),
    path("projects/<uuid:pk>/", ProjectDetailView.as_view(), name="project-detail"),
    path("projects/<uuid:project_id>/milestones/", ProjectMilestoneListCreateView.as_view(), name="project-milestone-list"),
    path("projects/<uuid:project_id>/milestones/<uuid:milestone_id>/", ProjectMilestoneDetailView.as_view(), name="project-milestone-detail"),
]
