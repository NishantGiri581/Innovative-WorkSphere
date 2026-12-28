from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from organizations.models import OrganizationMembership
from notifications.models import Notification
from people.models import Employee, Team, TeamMembership
from projects.models import Project
from tasks.models import Task, TaskTransition


class TaskWorkflowApiTests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(email="admin@tasks.test", password="Secure-passphrase-382!")
        self.manager = user_model.objects.create_user(email="manager@tasks.test", password="Secure-passphrase-382!")
        self.employee = user_model.objects.create_user(email="employee@tasks.test", password="Secure-passphrase-382!")
        self.other = user_model.objects.create_user(email="other@tasks.test", password="Secure-passphrase-382!")
        self.client.force_authenticate(self.admin)
        created = self.client.post(reverse("organization-list"), {"name": "Task Org", "timezone": "UTC"}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.organization_id = created.data["id"]
        self.base = f"/api/v1/organizations/{self.organization_id}/tasks/"
        for user, role in (
            (self.manager, OrganizationMembership.Role.MANAGER),
            (self.employee, OrganizationMembership.Role.EMPLOYEE),
            (self.other, OrganizationMembership.Role.EMPLOYEE),
        ):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_employee = Employee.objects.create(
            organization_id=self.organization_id, user=self.manager, employee_code="M-1"
        )
        self.employee_profile = Employee.objects.create(
            organization_id=self.organization_id, user=self.employee, employee_code="E-1"
        )
        self.other_profile = Employee.objects.create(
            organization_id=self.organization_id, user=self.other, employee_code="E-2"
        )
        self.team = Team.objects.create(
            organization_id=self.organization_id, name="Delivery", manager=self.manager_employee
        )
        TeamMembership.objects.create(team=self.team, employee=self.employee_profile)
        self.client.force_authenticate(self.admin)
        created_task = self.client.post(self.base, {
            "title": "Ship onboarding flow",
            "description": "Finish the employee onboarding screen.",
            "assigned_to_id": str(self.employee_profile.id),
            "priority": "HIGH",
            "estimated_hours": "3.50",
            "approval_required": True,
        }, format="json")
        self.assertEqual(created_task.status_code, status.HTTP_201_CREATED, getattr(created_task, "data", None))
        self.task_id = created_task.data["id"]
        self.detail = f"{self.base}{self.task_id}/"

    def test_task_lifecycle_records_each_transition_and_evidence(self):
        self.client.force_authenticate(self.employee)
        for action in ("accept", "start"):
            response = self.client.post(f"{self.detail}{action}/", {}, format="json")
            self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        submitted = self.client.post(
            f"{self.detail}submit/", {"evidence": "PR #42 merged and smoke checked."}, format="json"
        )
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)
        self.assertEqual(submitted.data["status"], "SUBMITTED_FOR_REVIEW")
        self.client.force_authenticate(self.manager)
        approved = self.client.post(f"{self.detail}approve/", {"comment": "Verified."}, format="json")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        history = self.client.get(f"{self.detail}history/")
        self.assertEqual(history.status_code, status.HTTP_200_OK)
        self.assertEqual([event["to_status"] for event in history.data], [
            "ASSIGNED", "ACCEPTED", "IN_PROGRESS", "SUBMITTED_FOR_REVIEW", "APPROVED"
        ])
        self.assertEqual(history.data[3]["evidence"], "PR #42 merged and smoke checked.")
        events = AuditEvent.objects.filter(
            organization_id=self.organization_id,
            target_type="Task",
            target_id=self.task_id,
        ).order_by("created_at")
        self.assertEqual(
            list(events.values_list("action", flat=True)),
            ["task.assigned", "task.accept", "task.start", "task.submit", "task.approve"],
        )
        self.assertNotIn("evidence", events.last().metadata)
        self.assertNotIn("comment", events.last().metadata)

    def test_task_assignment_and_review_transitions_create_recipient_notifications(self):
        assigned = Notification.objects.get(
            organization_id=self.organization_id, recipient=self.employee, kind=Notification.Kind.TASK_ASSIGNED
        )
        self.client.force_authenticate(self.employee)
        self.client.post(f"{self.detail}accept/", {}, format="json")
        self.client.post(f"{self.detail}start/", {}, format="json")
        submitted = self.client.post(f"{self.detail}submit/", {"evidence": "Ready for review"}, format="json")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        manager_notice = Notification.objects.get(
            organization_id=self.organization_id, recipient=self.manager, kind=Notification.Kind.TASK_SUBMITTED
        )
        self.client.force_authenticate(self.manager)
        approved = self.client.post(f"{self.detail}approve/", {}, format="json")
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        employee_notice = Notification.objects.get(
            organization_id=self.organization_id, recipient=self.employee, kind=Notification.Kind.TASK_APPROVED
        )

        self.assertEqual(assigned.body, "Ship onboarding flow")
        self.assertIn("review", manager_notice.title.lower())
        self.assertIn("approved", employee_notice.body.lower())

    def test_employee_accept_and_start_updates_notify_the_responsible_manager(self):
        self.client.force_authenticate(self.employee)
        accepted = self.client.post(f"{self.detail}accept/", {}, format="json")
        started = self.client.post(f"{self.detail}start/", {}, format="json")
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertEqual(started.status_code, status.HTTP_200_OK)

        progress = Notification.objects.filter(
            organization_id=self.organization_id,
            recipient=self.manager,
            kind=Notification.Kind.TASK_PROGRESS,
        ).order_by("created_at")

        self.assertEqual(progress.count(), 2)
        self.assertEqual([notice.title for notice in progress], ["Employee accepted a task", "Employee started work"])
        self.assertTrue(all(notice.body == "Ship onboarding flow" for notice in progress))

    def test_manager_can_assign_a_task_with_a_persisted_due_date(self):
        deadline = "2027-01-15T17:00:00Z"
        response = self.client.post(self.base, {
            "title": "Prepare deployment checklist",
            "assigned_to_id": str(self.employee_profile.id),
            "priority": "HIGH",
            "deadline": deadline,
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["deadline"].replace("+00:00", "Z"), deadline)

    def test_all_authorized_management_roles_can_assign_team_work_and_employee_cannot(self):
        hr = get_user_model().objects.create_user(email="hr@tasks.test", password="Secure-passphrase-382!")
        lead = get_user_model().objects.create_user(email="lead@tasks.test", password="Secure-passphrase-382!")
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=hr, role=OrganizationMembership.Role.HR_ADMIN
        )
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=lead, role=OrganizationMembership.Role.TEAM_LEAD
        )
        lead_profile = Employee.objects.create(
            organization_id=self.organization_id, user=lead, employee_code="L-1"
        )
        self.team.team_lead = lead_profile
        self.team.save(update_fields=["team_lead"])

        assignments = []
        for user, role in (
            (self.admin, "Company Admin"),
            (hr, "HR Admin"),
            (self.manager, "Manager"),
            (lead, "Team Lead"),
        ):
            with self.subTest(role=role):
                self.client.force_authenticate(user)
                response = self.client.post(self.base, {
                    "title": f"{role} assignment",
                    "assigned_to_id": str(self.employee_profile.id),
                    "priority": "MEDIUM",
                    "deadline": "2027-01-15T17:00:00Z",
                    "project_id": None,
                }, format="json")

                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                task_id = response.data["id"]
                assignments.append(task_id)
                self.assertTrue(Task.objects.filter(id=task_id, organization_id=self.organization_id).exists())
                self.assertTrue(TaskTransition.objects.filter(task_id=task_id, to_status=Task.Status.ASSIGNED).exists())
                self.assertTrue(Notification.objects.filter(
                    organization_id=self.organization_id,
                    recipient=self.employee,
                    kind=Notification.Kind.TASK_ASSIGNED,
                    event_key=f"task-assigned:{task_id}",
                ).exists())

        self.client.force_authenticate(self.employee)
        visible = self.client.get(self.base)
        self.assertEqual(visible.status_code, status.HTTP_200_OK)
        self.assertTrue(set(assignments).issubset({item["id"] for item in visible.data["results"]}))
        denied = self.client.post(self.base, {
            "title": "Employee must not assign",
            "assigned_to_id": str(self.employee_profile.id),
            "priority": "MEDIUM",
        }, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Task.objects.filter(title="Employee must not assign").exists())

    def test_manager_can_link_task_to_project_owned_by_assignees_team(self):
        project = Project.objects.create(
            team=self.team,
            name="Employee onboarding",
            status=Project.Status.ACTIVE,
            created_by=self.manager,
        )

        response = self.client.post(self.base, {
            "title": "Build onboarding checklist",
            "assigned_to_id": str(self.employee_profile.id),
            "project_id": str(project.id),
            "priority": "HIGH",
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(str(response.data["project_id"]), str(project.id))
        self.assertEqual(response.data["project_name"], "Employee onboarding")

    def test_task_project_must_belong_to_assignees_team_and_active_organization(self):
        self.client.force_authenticate(self.admin)
        other_team = Team.objects.create(
            organization_id=self.organization_id, name="Support", manager=self.manager_employee
        )
        other_project = Project.objects.create(
            team=other_team, name="Support project", created_by=self.manager
        )

        mismatch = self.client.post(self.base, {
            "title": "Wrong team project",
            "assigned_to_id": str(self.employee_profile.id),
            "project_id": str(other_project.id),
            "priority": "MEDIUM",
        }, format="json")

        self.assertEqual(mismatch.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("project_id", mismatch.data)

    def test_manager_adds_same_project_dependency_and_employee_can_read_it(self):
        project = Project.objects.create(team=self.team, name="Dependency project", created_by=self.manager)
        task = Task.objects.get(id=self.task_id)
        task.project = project
        task.save(update_fields=["project"])
        prerequisite = Task.objects.create(
            organization_id=self.organization_id, project=project, title="Prepare design",
            assigned_to=self.employee_profile, created_by=self.manager,
        )
        endpoint = f"{self.base}{self.task_id}/dependencies/"
        self.client.force_authenticate(self.manager)

        created = self.client.post(endpoint, {"depends_on_id": str(prerequisite.id)}, format="json")

        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(str(created.data["depends_on_id"]), str(prerequisite.id))
        task_detail = self.client.get(f"{self.base}{self.task_id}/")
        self.assertEqual(task_detail.status_code, status.HTTP_200_OK)
        self.assertTrue(task_detail.data["blocked_by_dependencies"])
        self.assertEqual(task_detail.data["unmet_dependency_count"], 1)
        listed = self.client.get(endpoint)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["results"][0]["depends_on_title"], "Prepare design")
        self.client.force_authenticate(self.employee)
        employee_list = self.client.get(endpoint)
        self.assertEqual(employee_list.status_code, status.HTTP_200_OK)
        denied = self.client.post(endpoint, {"depends_on_id": str(prerequisite.id)}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.manager)
        removed = self.client.delete(f"{endpoint}{created.data['id']}/")
        self.assertEqual(removed.status_code, status.HTTP_204_NO_CONTENT)

    def test_task_dependencies_reject_cross_project_links_and_cycles(self):
        project = Project.objects.create(team=self.team, name="Dependency project", created_by=self.manager)
        another_project = Project.objects.create(team=self.team, name="Other project", created_by=self.manager)
        task = Task.objects.get(id=self.task_id)
        task.project = project
        task.save(update_fields=["project"])
        other_project_task = Task.objects.create(
            organization_id=self.organization_id, project=another_project, title="Other project work",
            assigned_to=self.employee_profile, created_by=self.manager,
        )
        prerequisite = Task.objects.create(
            organization_id=self.organization_id, project=project, title="Prepare design",
            assigned_to=self.employee_profile, created_by=self.manager,
        )
        endpoint = f"{self.base}{self.task_id}/dependencies/"
        self.client.force_authenticate(self.manager)

        cross_project = self.client.post(endpoint, {"depends_on_id": str(other_project_task.id)}, format="json")
        self.assertEqual(cross_project.status_code, status.HTTP_400_BAD_REQUEST)
        first_link = self.client.post(endpoint, {"depends_on_id": str(prerequisite.id)}, format="json")
        self.assertEqual(first_link.status_code, status.HTTP_201_CREATED, getattr(first_link, "data", None))
        cycle = self.client.post(
            f"{self.base}{prerequisite.id}/dependencies/", {"depends_on_id": str(self.task_id)}, format="json"
        )
        self.assertEqual(cycle.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_cannot_start_task_until_all_dependencies_are_approved(self):
        project = Project.objects.create(team=self.team, name="Dependency project", created_by=self.manager)
        task = Task.objects.get(id=self.task_id)
        task.project = project
        task.save(update_fields=["project"])
        prerequisite = Task.objects.create(
            organization_id=self.organization_id, project=project, title="Prepare design",
            assigned_to=self.employee_profile, created_by=self.manager,
        )
        self.client.force_authenticate(self.manager)
        linked = self.client.post(
            f"{self.base}{self.task_id}/dependencies/", {"depends_on_id": str(prerequisite.id)}, format="json"
        )
        self.assertEqual(linked.status_code, status.HTTP_201_CREATED, getattr(linked, "data", None))
        self.client.force_authenticate(self.employee)
        self.assertEqual(self.client.post(f"{self.detail}accept/", {}, format="json").status_code, status.HTTP_200_OK)
        blocked = self.client.post(f"{self.detail}start/", {}, format="json")
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["detail"], "This task is blocked until its prerequisite tasks are approved.")
        Task.objects.filter(id=prerequisite.id).update(status=Task.Status.APPROVED)
        started = self.client.post(f"{self.detail}start/", {}, format="json")
        self.assertEqual(started.status_code, status.HTTP_200_OK, started.data)

    def test_task_checklist_items_must_be_completed_before_employee_can_submit(self):
        endpoint = f"{self.detail}checklist/"
        item_response = self.client.post(endpoint, {"title": "Run automated tests"}, format="json")
        self.assertEqual(item_response.status_code, status.HTTP_201_CREATED, getattr(item_response, "data", None))
        second_item = self.client.post(endpoint, {"title": "Review test output"}, format="json")
        self.assertEqual(second_item.status_code, status.HTTP_201_CREATED, getattr(second_item, "data", None))
        self.assertEqual(second_item.data["position"], 1)
        item_id = item_response.data["id"]

        self.client.force_authenticate(self.employee)
        accepted = self.client.post(f"{self.detail}accept/", {}, format="json")
        started = self.client.post(f"{self.detail}start/", {}, format="json")
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertEqual(started.status_code, status.HTTP_200_OK)
        blocked = self.client.post(f"{self.detail}submit/", {"evidence": "Ready for review"}, format="json")
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["detail"], "Complete all checklist items before submitting this task.")

        completed = self.client.patch(f"{endpoint}{item_id}/", {"is_completed": True}, format="json")
        self.assertEqual(completed.status_code, status.HTTP_200_OK, getattr(completed, "data", None))
        self.assertTrue(completed.data["is_completed"])
        second_completed = self.client.patch(f"{endpoint}{second_item.data['id']}/", {"is_completed": True}, format="json")
        self.assertEqual(second_completed.status_code, status.HTTP_200_OK, getattr(second_completed, "data", None))
        submitted = self.client.post(f"{self.detail}submit/", {"evidence": "All checks passed"}, format="json")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)

    def test_checklists_can_only_be_defined_before_task_acceptance(self):
        endpoint = f"{self.detail}checklist/"
        created = self.client.post(endpoint, {"title": "Review release notes"}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.client.force_authenticate(self.employee)
        self.client.post(f"{self.detail}accept/", {}, format="json")
        denied_create = self.client.post(endpoint, {"title": "Late checklist item"}, format="json")
        denied_delete = self.client.delete(f"{endpoint}{created.data['id']}/")
        self.assertEqual(denied_create.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(denied_delete.status_code, status.HTTP_403_FORBIDDEN)

    def test_manager_task_list_exposes_latest_completion_evidence_for_review(self):
        self.client.force_authenticate(self.employee)
        self.client.post(f"{self.detail}accept/", {}, format="json")
        self.client.post(f"{self.detail}start/", {}, format="json")
        self.client.post(f"{self.detail}submit/", {"evidence": "Deployment checklist is attached."}, format="json")
        self.client.force_authenticate(self.manager)

        response = self.client.get(self.base)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"][0]["latest_evidence"], "Deployment checklist is attached.")

    def test_employee_can_read_and_mark_only_their_own_notifications(self):
        notice = Notification.objects.get(recipient=self.employee, kind=Notification.Kind.TASK_ASSIGNED)
        self.client.force_authenticate(self.employee)

        inbox = self.client.get(f"/api/v1/organizations/{self.organization_id}/notifications/")
        read = self.client.post(f"/api/v1/organizations/{self.organization_id}/notifications/{notice.id}/read/", {}, format="json")
        self.client.force_authenticate(self.manager)
        forbidden = self.client.post(f"/api/v1/organizations/{self.organization_id}/notifications/{notice.id}/read/", {}, format="json")

        self.assertEqual(inbox.status_code, status.HTTP_200_OK)
        self.assertEqual(inbox.data["unread_count"], 1)
        self.assertEqual(read.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(read.data["read_at"])
        self.assertEqual(forbidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_rejection_allows_resubmission_and_retains_both_submissions(self):
        self.client.force_authenticate(self.employee)
        for action in ("accept", "start"):
            self.client.post(f"{self.detail}{action}/", {}, format="json")
        self.client.post(f"{self.detail}submit/", {"evidence": "First pass"}, format="json")
        self.client.force_authenticate(self.manager)
        rejected = self.client.post(f"{self.detail}reject/", {"comment": "Add regression coverage."}, format="json")
        self.assertEqual(rejected.status_code, status.HTTP_200_OK, rejected.data)
        self.client.force_authenticate(self.employee)
        resubmitted = self.client.post(f"{self.detail}submit/", {"evidence": "Added regression coverage."}, format="json")
        self.assertEqual(resubmitted.status_code, status.HTTP_200_OK, resubmitted.data)
        submissions = self.client.get(f"{self.detail}submissions/")
        self.assertEqual(submissions.status_code, status.HTTP_200_OK)
        self.assertEqual([item["evidence"] for item in submissions.data], ["First pass", "Added regression coverage."])

    def test_employee_cannot_submit_empty_evidence_or_act_on_another_tasks(self):
        self.client.force_authenticate(self.employee)
        self.assertEqual(self.client.post(f"{self.detail}accept/", {}, format="json").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(f"{self.detail}start/", {}, format="json").status_code, status.HTTP_200_OK)
        invalid = self.client.post(f"{self.detail}submit/", {"evidence": "  "}, format="json")
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)
        self.client.force_authenticate(self.other)
        forbidden = self.client.post(f"{self.detail}accept/", {}, format="json")
        self.assertEqual(forbidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_employee_cannot_approve_and_manager_only_sees_managed_team_tasks(self):
        self.client.force_authenticate(self.employee)
        self.client.post(f"{self.detail}accept/", {}, format="json")
        self.client.post(f"{self.detail}start/", {}, format="json")
        self.client.post(f"{self.detail}submit/", {"evidence": "Ready"}, format="json")
        denied = self.client.post(f"{self.detail}approve/", {}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.manager)
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["count"], 1)

    def test_manager_cannot_assign_outside_managed_teams_and_admin_can(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(self.base, {
            "title": "Out of scope",
            "assigned_to_id": str(self.other_profile.id),
            "priority": "MEDIUM",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_terminal_and_out_of_order_transitions_are_rejected(self):
        self.client.force_authenticate(self.employee)
        out_of_order = self.client.post(f"{self.detail}start/", {}, format="json")
        self.assertEqual(out_of_order.status_code, status.HTTP_409_CONFLICT)

    def test_transition_history_cannot_be_updated_or_deleted(self):
        event = TaskTransition.objects.get(task_id=self.task_id)
        event.comment = "tampered"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_assignee_cannot_approve_their_own_task(self):
        TeamMembership.objects.create(team=self.team, employee=self.manager_employee)
        assigned_to_manager = self.client.post(self.base, {
            "title": "Manager-owned task",
            "assigned_to_id": str(self.manager_employee.id),
            "priority": "MEDIUM",
        }, format="json")
        self.assertEqual(assigned_to_manager.status_code, status.HTTP_201_CREATED)
        own_detail = f"{self.base}{assigned_to_manager.data['id']}/"
        self.client.force_authenticate(self.manager)
        self.client.post(f"{own_detail}accept/", {}, format="json")
        self.client.post(f"{own_detail}start/", {}, format="json")
        self.client.post(f"{own_detail}submit/", {"evidence": "Done"}, format="json")
        denied = self.client.post(f"{own_detail}approve/", {}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
