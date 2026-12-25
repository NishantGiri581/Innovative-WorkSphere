from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TransactionTestCase, skipUnlessDBFeature
from rest_framework.exceptions import APIException

from audit.models import AuditEvent
from organizations.models import Organization, OrganizationMembership
from people.models import Employee, Team, TeamMembership
from tasks.models import Task, TaskTransition
from tasks.services import transition_task


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentTaskTransitionTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        user_model = get_user_model()
        self.manager = user_model.objects.create_user(
            email="manager@task-concurrency.test", password="Secure-passphrase-382!"
        )
        self.employee_user = user_model.objects.create_user(
            email="employee@task-concurrency.test", password="Secure-passphrase-382!"
        )
        self.organization = Organization.objects.create(name="Task Concurrency Org", timezone="UTC")
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.manager,
            role=OrganizationMembership.Role.MANAGER,
        )
        self.employee_membership = OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.employee_user,
            role=OrganizationMembership.Role.EMPLOYEE,
        )
        self.manager_employee = Employee.objects.create(
            organization=self.organization, user=self.manager, employee_code="M-1"
        )
        self.employee = Employee.objects.create(
            organization=self.organization, user=self.employee_user, employee_code="E-1"
        )
        self.team = Team.objects.create(
            organization=self.organization, name="Delivery", manager=self.manager_employee
        )
        TeamMembership.objects.create(team=self.team, employee=self.employee)
        self.task = Task.objects.create(
            organization=self.organization,
            title="Concurrent accept",
            assigned_to=self.employee,
            created_by=self.manager,
        )

    def run_concurrently(self, *actions, actor_id):
        start_together = Barrier(2)

        def transition(action):
            close_old_connections()
            try:
                user_model = get_user_model()
                actor = user_model.objects.get(pk=actor_id)
                organization = Organization.objects.get(pk=self.organization.pk)
                membership = OrganizationMembership.objects.get(
                    organization=organization, user=actor, is_active=True
                )
                start_together.wait(timeout=10)
                transition_task(
                    task_id=self.task.pk,
                    organization=organization,
                    actor=actor,
                    membership=membership,
                    action=action,
                )
                return action
            except APIException as error:
                return error.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(transition, action) for action in actions]
            results = [future.result(timeout=20) for future in futures]
        return results

    def test_two_concurrent_accepts_commit_one_transition(self):
        results = self.run_concurrently("accept", "accept", actor_id=self.employee_user.pk)

        self.assertCountEqual(results, ["accept", 409])
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.ACCEPTED)
        self.assertEqual(TaskTransition.objects.filter(task=self.task, to_status=Task.Status.ACCEPTED).count(), 1)
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization,
                action="task.accept",
                target_id=str(self.task.pk),
            ).count(),
            1,
        )

    def test_concurrent_manager_approve_and_reject_commit_one_decision(self):
        Task.objects.filter(pk=self.task.pk).update(status=Task.Status.SUBMITTED_FOR_REVIEW)
        TaskTransition.objects.create(
            task=self.task,
            actor=self.employee_user,
            from_status=Task.Status.IN_PROGRESS,
            to_status=Task.Status.SUBMITTED_FOR_REVIEW,
        )

        results = self.run_concurrently("approve", "reject", actor_id=self.manager.pk)

        self.assertEqual(sum(result in {"approve", "reject"} for result in results), 1)
        self.assertEqual(results.count(409), 1)
        self.task.refresh_from_db()
        self.assertIn(self.task.status, {Task.Status.APPROVED, Task.Status.REJECTED})
        self.assertEqual(
            TaskTransition.objects.filter(
                task=self.task, to_status__in=(Task.Status.APPROVED, Task.Status.REJECTED)
            ).count(),
            1,
        )
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization,
                action__in=("task.approve", "task.reject"),
                target_id=str(self.task.pk),
            ).count(),
            1,
        )
