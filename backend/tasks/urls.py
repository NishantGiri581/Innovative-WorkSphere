from django.urls import path
from tasks.views import TaskActionView, TaskDetailView, TaskHistoryView, TaskListCreateView, TaskSubmissionListView


def action(name):
    return type(f"{name.title()}TaskView", (TaskActionView,), {"action": name}).as_view()

urlpatterns = [
    path("tasks/", TaskListCreateView.as_view(), name="task-list"),
    path("tasks/<uuid:task_id>/", TaskDetailView.as_view(), name="task-detail"),
    path("tasks/<uuid:task_id>/history/", TaskHistoryView.as_view(), name="task-history"),
    path("tasks/<uuid:task_id>/submissions/", TaskSubmissionListView.as_view(), name="task-submissions"),
    path("tasks/<uuid:task_id>/accept/", action("accept"), name="task-accept"),
    path("tasks/<uuid:task_id>/start/", action("start"), name="task-start"),
    path("tasks/<uuid:task_id>/submit/", action("submit"), name="task-submit"),
    path("tasks/<uuid:task_id>/approve/", action("approve"), name="task-approve"),
    path("tasks/<uuid:task_id>/reject/", action("reject"), name="task-reject"),
]
