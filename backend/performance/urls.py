from django.urls import path

from performance.views import PerformanceGoalDetailView, PerformanceGoalListCreateView, PerformanceReviewDetailView, PerformanceReviewListCreateView


urlpatterns = [
    path("performance/reviews/", PerformanceReviewListCreateView.as_view(), name="performance-review-list"),
    path("performance/reviews/<uuid:review_id>/actions/", PerformanceReviewDetailView.as_view(), name="performance-review-action"),
    path("performance/goals/", PerformanceGoalListCreateView.as_view(), name="performance-goal-list"),
    path("performance/goals/<uuid:goal_id>/", PerformanceGoalDetailView.as_view(), name="performance-goal-detail"),
]
