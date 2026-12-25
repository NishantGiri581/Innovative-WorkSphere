from datetime import datetime, timedelta, timezone as datetime_timezone
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Department, Employee, Team, TeamMembership
from projects.models import Project
from tasks.models import Task, TaskTransition


class ManagerAnalyticsApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.manager_user = users.objects.create_user(email="analytics-manager@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.manager_user)
        organization_response = self.client.post(
            reverse("organization-list"), {"name": "Analytics Org", "timezone": "UTC"}, format="json"
        )
        self.organization_id = organization_response.data["id"]
        self.membership = OrganizationMembership.objects.get(organization_id=self.organization_id, user=self.manager_user)
        self.membership.role = OrganizationMembership.Role.MANAGER
        self.membership.save(update_fields=["role"])
        self.manager = Employee.objects.create(
            organization_id=self.organization_id, user=self.manager_user, employee_code="MGR-ANALYTICS"
        )
        team = Team.objects.create(organization_id=self.organization_id, name="Managed team", manager=self.manager)
        self.employee_user = users.objects.create_user(email="team-employee@example.com", password="Valid-passphrase-741!")
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=self.employee_user, role=OrganizationMembership.Role.EMPLOYEE
        )
        self.employee = Employee.objects.create(
            organization_id=self.organization_id, user=self.employee_user, employee_code="TEAM-1"
        )
        TeamMembership.objects.create(team=team, employee=self.employee)
        self.outsider_user = users.objects.create_user(email="outside@example.com", password="Valid-passphrase-742!")
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=self.outsider_user, role=OrganizationMembership.Role.EMPLOYEE
        )
        self.outsider = Employee.objects.create(
            organization_id=self.organization_id, user=self.outsider_user, employee_code="OUT-1"
        )
        self.client.force_authenticate(self.manager_user)

    def test_manager_report_uses_real_data_and_only_managed_team_scope(self):
        included = Task.objects.create(
            organization_id=self.organization_id, title="Managed task", assigned_to=self.employee, created_by=self.manager_user
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Private task", assigned_to=self.outsider, created_by=self.manager_user
        )
        self.assertEqual(included.status, Task.Status.ASSIGNED)

        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/")

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["people_count"], 1)
        self.assertEqual(response.data["task_counts"]["ASSIGNED"], 1)
        self.assertFalse({"active_sessions", "completed_session_seconds"} & response.data.keys())
        self.assertFalse({"application_seconds", "idle_seconds", "application_categories"} & response.data.keys())

    def test_employee_summary_is_limited_to_their_own_records(self):
        self.client.force_authenticate(self.employee_user)

        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["people_count"], 1)

    def test_report_period_filters_tasks_and_returns_daily_trend(self):
        recent = Task.objects.create(
            organization_id=self.organization_id, title="Recent task", assigned_to=self.employee, created_by=self.manager_user
        )
        older = Task.objects.create(
            organization_id=self.organization_id, title="Older task", assigned_to=self.employee, created_by=self.manager_user
        )
        Task.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(days=40))

        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/?period_days=7")

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["period_days"], 7)
        self.assertEqual(response.data["total_tasks"], 1)
        self.assertEqual(response.data["task_counts"][Task.Status.ASSIGNED], 1)
        self.assertEqual(sum(day["count"] for day in response.data["daily_task_counts"]), 1)
        self.assertEqual(response.data["daily_task_counts"][-1]["date"], timezone.localdate().isoformat())

    def test_report_rejects_unsupported_period(self):
        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/?period_days=14")

        self.assertEqual(response.status_code, 400)

    def test_report_adds_scoped_overdue_and_completion_delivery_metrics(self):
        overdue = Task.objects.create(
            organization_id=self.organization_id, title="Overdue", assigned_to=self.employee,
            created_by=self.manager_user, deadline=timezone.now() - timedelta(days=1),
        )
        on_time = Task.objects.create(
            organization_id=self.organization_id, title="On time", assigned_to=self.employee,
            created_by=self.manager_user, deadline=timezone.now() + timedelta(days=1), status=Task.Status.APPROVED,
        )
        late = Task.objects.create(
            organization_id=self.organization_id, title="Late", assigned_to=self.employee,
            created_by=self.manager_user, deadline=timezone.now() - timedelta(days=1), status=Task.Status.APPROVED,
        )
        TaskTransition.objects.create(task=on_time, actor=self.manager_user, from_status=Task.Status.SUBMITTED_FOR_REVIEW, to_status=Task.Status.APPROVED)
        TaskTransition.objects.create(task=late, actor=self.manager_user, from_status=Task.Status.SUBMITTED_FOR_REVIEW, to_status=Task.Status.APPROVED)
        Task.objects.create(
            organization_id=self.organization_id, title="Outside overdue", assigned_to=self.outsider,
            created_by=self.manager_user, deadline=timezone.now() - timedelta(days=1),
        )

        response = self.client.get(f"/api/v1/organizations/{self.organization_id}/analytics/summary/?period_days=7")

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["overdue_task_count"], 1)
        self.assertEqual(response.data["completed_task_count"], 2)
        self.assertEqual(response.data["on_time_completion_count"], 1)
        self.assertEqual(response.data["on_time_completion_rate"], 50.0)
        self.assertEqual(sum(day["count"] for day in response.data["daily_completed_task_counts"]), 2)

    def test_manager_can_export_scoped_aggregate_task_report_as_csv(self):
        Task.objects.create(
            organization_id=self.organization_id, title="Managed task", assigned_to=self.employee,
            created_by=self.manager_user,
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Outside task", assigned_to=self.outsider,
            created_by=self.manager_user,
        )

        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.csv?period_days=7"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment; filename=\"worksphere-task-report-7-days.csv\"", response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "private, no-store")
        contents = response.content.decode("utf-8")
        self.assertIn("Tasks created,1", contents)
        self.assertIn("Employees in scope,1", contents)
        self.assertNotIn("Outside task", contents)
        self.assertNotIn("outside@example.com", contents)

    def test_employee_cannot_export_manager_task_report(self):
        self.client.force_authenticate(self.employee_user)

        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.csv?period_days=30"
        )

        self.assertEqual(response.status_code, 403)

        excel_response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.xlsx?period_days=30"
        )
        self.assertEqual(excel_response.status_code, 403)

        pdf_response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.pdf?period_days=30"
        )
        self.assertEqual(pdf_response.status_code, 403)

    def test_company_admin_csv_export_uses_organization_scope(self):
        Task.objects.create(
            organization_id=self.organization_id, title="Managed task", assigned_to=self.employee,
            created_by=self.manager_user,
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Outside team task", assigned_to=self.outsider,
            created_by=self.manager_user,
        )
        admin_user = get_user_model().objects.create_user(
            email="analytics-admin@example.com", password="Valid-passphrase-744!"
        )
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=admin_user,
            role=OrganizationMembership.Role.COMPANY_ADMIN,
        )
        self.client.force_authenticate(admin_user)

        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.csv?period_days=7"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Tasks created,2", response.content)

    def test_csv_export_rejects_unsupported_period(self):
        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.csv?period_days=14"
        )

        self.assertEqual(response.status_code, 400)

    def test_custom_range_and_filters_compose_without_crossing_manager_scope(self):
        team = self.manager.managed_teams.get()
        target_department = Department.objects.create(
            organization_id=self.organization_id, name="Delivery", code="DEL"
        )
        other_department = Department.objects.create(
            organization_id=self.organization_id, name="Support", code="SUP"
        )
        self.employee.department = target_department
        self.employee.save(update_fields=["department"])
        other_team_employee_user = get_user_model().objects.create_user(
            email="team-employee-two@example.com", password="Valid-passphrase-745!"
        )
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=other_team_employee_user,
            role=OrganizationMembership.Role.EMPLOYEE,
        )
        other_team_employee = Employee.objects.create(
            organization_id=self.organization_id, user=other_team_employee_user,
            employee_code="TEAM-2", department=other_department,
        )
        TeamMembership.objects.create(team=team, employee=other_team_employee)
        project = Project.objects.create(team=team, name="Delivery project", created_by=self.manager_user)
        other_project = Project.objects.create(team=team, name="Other project", created_by=self.manager_user)
        matching = Task.objects.create(
            organization_id=self.organization_id, title="Matching task", assigned_to=self.employee,
            project=project, created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Wrong status", assigned_to=self.employee,
            project=project, created_by=self.manager_user, status=Task.Status.ASSIGNED,
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Wrong project", assigned_to=self.employee,
            project=other_project, created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Wrong department", assigned_to=other_team_employee,
            project=project, created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        old_task = Task.objects.create(
            organization_id=self.organization_id, title="Outside date range", assigned_to=self.employee,
            project=project, created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        Task.objects.filter(pk=old_task.pk).update(created_at=timezone.now() - timedelta(days=5))

        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/",
            {
                "start_date": (timezone.localdate() - timedelta(days=2)).isoformat(),
                "end_date": timezone.localdate().isoformat(),
                "department_id": str(target_department.id),
                "team_id": str(team.id),
                "employee_id": str(self.employee.id),
                "project_id": str(project.id),
                "task_status": Task.Status.APPROVED,
            },
        )

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["period_days"], 3)
        self.assertEqual(response.data["total_tasks"], 1)
        self.assertEqual(response.data["task_counts"][Task.Status.APPROVED], 1)
        self.assertEqual(response.data["people_count"], 1)

    def test_custom_range_requires_both_dates_in_order(self):
        missing_end = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/?start_date=2026-12-01"
        )
        reversed_dates = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/?start_date=2026-12-24&end_date=2026-12-23"
        )

        self.assertEqual(missing_end.status_code, 400)
        self.assertEqual(reversed_dates.status_code, 400)

    def test_invalid_task_status_filter_is_rejected(self):
        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/?task_status=UNKNOWN"
        )

        self.assertEqual(response.status_code, 400)

    def test_custom_report_dates_use_organization_timezone(self):
        self.organization = self.membership.organization
        self.organization.timezone = "Asia/Kolkata"
        self.organization.save(update_fields=["timezone"])
        task = Task.objects.create(
            organization_id=self.organization_id, title="Local date boundary", assigned_to=self.employee,
            created_by=self.manager_user,
        )
        Task.objects.filter(pk=task.pk).update(
            created_at=datetime(2026, 12, 22, 20, 0, tzinfo=datetime_timezone.utc)
        )

        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/",
            {"start_date": "2026-12-23", "end_date": "2026-12-23"},
        )

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["daily_task_counts"], [{"date": "2026-12-23", "count": 1}])

    def test_csv_export_uses_the_same_custom_range_and_status_filter(self):
        included = Task.objects.create(
            organization_id=self.organization_id, title="Included", assigned_to=self.employee,
            created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        Task.objects.create(
            organization_id=self.organization_id, title="Filtered out", assigned_to=self.employee,
            created_by=self.manager_user, status=Task.Status.ASSIGNED,
        )

        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.csv",
            {
                "start_date": timezone.localdate().isoformat(),
                "end_date": timezone.localdate().isoformat(),
                "employee_id": str(self.employee.id),
                "task_status": Task.Status.APPROVED,
            },
        )

        contents = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Period days,1", contents)
        self.assertIn("Employee filter ID," + str(self.employee.id), contents)
        self.assertIn("Task status filter,APPROVED", contents)
        self.assertIn("Tasks created,1", contents)
        self.assertIn("Review decisions,0", contents)
        self.assertIn("Average review turnaround (hours),", contents)
        self.assertIn("Rework requests,0", contents)
        self.assertNotIn(included.title, contents)

    def test_review_turnaround_pairs_each_decision_with_latest_submission_and_counts_rework(self):
        first = Task.objects.create(
            organization_id=self.organization_id, title="Simple review", assigned_to=self.employee,
            created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        second = Task.objects.create(
            organization_id=self.organization_id, title="Reworked task", assigned_to=self.employee,
            created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        outsider_task = Task.objects.create(
            organization_id=self.organization_id, title="Outside review", assigned_to=self.outsider,
            created_by=self.manager_user, status=Task.Status.APPROVED,
        )
        today = timezone.localdate()
        at = lambda hour: timezone.make_aware(datetime.combine(today, datetime.min.time().replace(hour=hour)))

        def add_transition(task, from_status, to_status, hour):
            transition = TaskTransition.objects.create(
                task=task, actor=self.manager_user, from_status=from_status, to_status=to_status,
            )
            TaskTransition.objects.filter(pk=transition.pk).update(created_at=at(hour))

        add_transition(first, Task.Status.IN_PROGRESS, Task.Status.SUBMITTED_FOR_REVIEW, 9)
        add_transition(first, Task.Status.SUBMITTED_FOR_REVIEW, Task.Status.APPROVED, 11)
        add_transition(second, Task.Status.IN_PROGRESS, Task.Status.SUBMITTED_FOR_REVIEW, 8)
        add_transition(second, Task.Status.SUBMITTED_FOR_REVIEW, Task.Status.REJECTED, 10)
        add_transition(second, Task.Status.REJECTED, Task.Status.SUBMITTED_FOR_REVIEW, 11)
        add_transition(second, Task.Status.SUBMITTED_FOR_REVIEW, Task.Status.APPROVED, 15)
        add_transition(outsider_task, Task.Status.IN_PROGRESS, Task.Status.SUBMITTED_FOR_REVIEW, 9)
        add_transition(outsider_task, Task.Status.SUBMITTED_FOR_REVIEW, Task.Status.APPROVED, 17)

        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/",
            {"start_date": today.isoformat(), "end_date": today.isoformat()},
        )

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["review_decision_count"], 3)
        self.assertEqual(response.data["average_review_turnaround_hours"], 2.7)
        self.assertEqual(response.data["rework_count"], 1)

    def test_xlsx_export_contains_scoped_report_data_and_excel_workbook_parts(self):
        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.xlsx",
            {"period_days": "7"},
        )

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn("worksphere-task-report-7-days.xlsx", response["Content-Disposition"])
        with ZipFile(BytesIO(response.content)) as workbook:
            self.assertIsNone(workbook.testzip())
            self.assertIn("xl/workbook.xml", workbook.namelist())
            self.assertIn("xl/worksheets/sheet1.xml", workbook.namelist())
            for part in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/worksheets/sheet1.xml"):
                ElementTree.fromstring(workbook.read(part))
            content = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
        self.assertIn("Average review turnaround (hours)", content)
        self.assertIn("Tasks approved", content)

    def test_pdf_export_returns_report_document_for_selected_period(self):
        response = self.client.get(
            f"/api/v1/organizations/{self.organization_id}/analytics/summary/export.pdf",
            {"period_days": "7"},
        )

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("worksphere-task-report-7-days.pdf", response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertIn(b"Tasks created", response.content)
