from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from projects.models import Project
from tasks.models import Task


class ProjectFoundationApiTests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(email="admin@projects.test", password="Secure-passphrase-382!")
        self.manager = user_model.objects.create_user(email="manager@projects.test", password="Secure-passphrase-382!")
        self.employee = user_model.objects.create_user(email="employee@projects.test", password="Secure-passphrase-382!")
        self.other_manager = user_model.objects.create_user(email="other-manager@projects.test", password="Secure-passphrase-382!")
        self.client.force_authenticate(self.admin)
        organization = self.client.post(reverse("organization-list"), {"name": "Projects Org", "timezone": "UTC"}, format="json")
        self.assertEqual(organization.status_code, status.HTTP_201_CREATED)
        self.organization_id = organization.data["id"]
        self.base = f"/api/v1/organizations/{self.organization_id}/projects/"
        for user, role in (
            (self.manager, OrganizationMembership.Role.MANAGER),
            (self.employee, OrganizationMembership.Role.EMPLOYEE),
            (self.other_manager, OrganizationMembership.Role.MANAGER),
        ):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="PM-1")
        self.employee_profile = Employee.objects.create(organization_id=self.organization_id, user=self.employee, employee_code="PE-1")
        other_profile = Employee.objects.create(organization_id=self.organization_id, user=self.other_manager, employee_code="PM-2")
        self.team = Team.objects.create(organization_id=self.organization_id, name="Delivery", manager=self.manager_profile)
        self.other_team = Team.objects.create(organization_id=self.organization_id, name="Support", manager=other_profile)
        TeamMembership.objects.create(team=self.team, employee=self.employee_profile)

    def test_manager_creates_and_lists_a_project_for_a_managed_team(self):
        self.client.force_authenticate(self.manager)
        created = self.client.post(self.base, {
            "name": "Employee onboarding",
            "description": "Deliver the employee onboarding workflow.",
            "team_id": str(self.team.id),
            "status": "ACTIVE",
            "start_date": "2026-12-01",
            "due_date": "2027-01-15",
        }, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(str(created.data["team_id"]), str(self.team.id))
        self.assertEqual(created.data["status"], "ACTIVE")
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual([item["id"] for item in listed.data["results"]], [created.data["id"]])

    def test_manager_can_create_project_for_any_organization_team(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(self.base, {
            "name": "Out of scope", "team_id": str(self.other_team.id),
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(str(response.data["team_id"]), str(self.other_team.id))

    def test_employee_can_read_a_team_project_but_cannot_create_one(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post(self.base, {"name": "Team work", "team_id": str(self.team.id)}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.client.force_authenticate(self.employee)
        listed = self.client.get(self.base)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["count"], 1)
        denied = self.client.post(self.base, {"name": "Employee project", "team_id": str(self.team.id)}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_due_date_cannot_precede_start_date(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(self.base, {
            "name": "Invalid dates", "team_id": str(self.team.id),
            "start_date": "2027-02-01", "due_date": "2027-01-31",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("due_date", response.data)

    def test_project_progress_counts_approved_work_and_excludes_cancelled_tasks(self):
        project = Project.objects.create(team=self.team, name="Rollup project", created_by=self.manager)
        for index, task_status in enumerate((Task.Status.APPROVED, Task.Status.APPROVED, Task.Status.IN_PROGRESS, Task.Status.CANCELLED)):
            Task.objects.create(
                organization_id=self.organization_id,
                title=f"Project task {index}",
                assigned_to=self.employee_profile,
                created_by=self.manager,
                project=project,
                status=task_status,
            )

        self.client.force_authenticate(self.manager)
        response = self.client.get(self.base)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item = response.data["results"][0]
        self.assertEqual(item["task_count"], 4)
        self.assertEqual(item["completed_task_count"], 2)
        self.assertEqual(item["cancelled_task_count"], 1)
        self.assertEqual(item["progress_percent"], 67)

    def test_manager_creates_milestone_and_employee_can_read_but_not_change_it(self):
        project = Project.objects.create(
            team=self.team, name="Milestone project", due_date="2027-02-01", created_by=self.manager
        )
        milestone_url = f"{self.base}{project.id}/milestones/"
        self.client.force_authenticate(self.manager)

        created = self.client.post(milestone_url, {
            "title": "Design approved",
            "description": "Sign off the new employee flow.",
            "status": "IN_PROGRESS",
            "due_date": "2027-01-15",
        }, format="json")

        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["title"], "Design approved")
        self.assertEqual(created.data["status"], "IN_PROGRESS")
        updated = self.client.patch(f"{milestone_url}{created.data['id']}/", {"status": "COMPLETED"}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK, getattr(updated, "data", None))
        self.assertEqual(updated.data["status"], "COMPLETED")
        actions = AuditEvent.objects.filter(target_type="ProjectMilestone", target_id=created.data["id"]).values_list("action", flat=True)
        self.assertCountEqual(actions, ["project.milestone_created", "project.milestone_updated"])
        self.client.force_authenticate(self.employee)
        listed = self.client.get(milestone_url)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual([item["id"] for item in listed.data["results"]], [created.data["id"]])
        denied = self.client.post(milestone_url, {"title": "Employee edit"}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        denied_update = self.client.patch(f"{milestone_url}{created.data['id']}/", {"status": "CANCELLED"}, format="json")
        self.assertEqual(denied_update.status_code, status.HTTP_403_FORBIDDEN)

    def test_milestone_due_date_must_fit_project_dates_across_manager_scope(self):
        project = Project.objects.create(
            team=self.team,
            name="Date-bound project",
            start_date="2027-01-01",
            due_date="2027-02-01",
            created_by=self.manager,
        )
        self.client.force_authenticate(self.manager)
        url = f"{self.base}{project.id}/milestones/"

        before_start = self.client.post(url, {"title": "Too early", "due_date": "2026-12-31"}, format="json")
        after_due = self.client.post(url, {"title": "Too late", "due_date": "2027-02-02"}, format="json")
        hidden_project = self.client.get(f"{self.base}{Project.objects.create(team=self.other_team, name='Hidden', created_by=self.manager).id}/milestones/")

        self.assertEqual(before_start.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(after_due.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(hidden_project.status_code, status.HTTP_200_OK)

    def test_project_dates_cannot_be_changed_to_exclude_an_existing_milestone(self):
        project = Project.objects.create(
            team=self.team,
            name="Milestone schedule",
            start_date="2027-01-01",
            due_date="2027-02-01",
            created_by=self.manager,
        )
        milestone_url = f"{self.base}{project.id}/milestones/"
        self.client.force_authenticate(self.manager)
        created = self.client.post(milestone_url, {"title": "Review", "due_date": "2027-01-15"}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))

        response = self.client.patch(f"{self.base}{project.id}/", {"due_date": "2027-01-10"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("due_date", response.data)
