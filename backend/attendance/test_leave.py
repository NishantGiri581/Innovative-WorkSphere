from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Employee, Team, TeamMembership
from attendance.models import OrganizationHoliday


class LeaveWorkflowApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="leave-admin@example.com", password="Valid-passphrase-743!")
        self.manager = users.objects.create_user(email="leave-manager@example.com", password="Valid-passphrase-743!")
        self.employee = users.objects.create_user(email="leave-employee@example.com", password="Valid-passphrase-743!")
        self.other = users.objects.create_user(email="leave-other@example.com", password="Valid-passphrase-743!")
        self.client.force_authenticate(self.admin)
        created = self.client.post(reverse("organization-list"), {"name": "Leave Org", "timezone": "UTC"}, format="json")
        self.organization_id = created.data["id"]
        for user, role in ((self.manager, OrganizationMembership.Role.MANAGER), (self.employee, OrganizationMembership.Role.EMPLOYEE), (self.other, OrganizationMembership.Role.EMPLOYEE)):
            OrganizationMembership.objects.create(organization_id=self.organization_id, user=user, role=role)
        self.manager_profile = Employee.objects.create(organization_id=self.organization_id, user=self.manager, employee_code="LM-1")
        self.employee_profile = Employee.objects.create(organization_id=self.organization_id, user=self.employee, employee_code="LE-1")
        self.other_profile = Employee.objects.create(organization_id=self.organization_id, user=self.other, employee_code="LE-2")
        team = Team.objects.create(organization_id=self.organization_id, name="Delivery", manager=self.manager_profile)
        TeamMembership.objects.create(team=team, employee=self.employee_profile)
        self.types_url = f"/api/v1/organizations/{self.organization_id}/leave-types/"
        self.requests_url = f"/api/v1/organizations/{self.organization_id}/leave-requests/"
        self.balances_url = f"/api/v1/organizations/{self.organization_id}/leave-balances/"
        policy = self.client.post(self.types_url, {"name": "Personal leave", "paid": True, "annual_allowance_days": 20, "requires_reason": True}, format="json")
        self.assertEqual(policy.status_code, status.HTTP_201_CREATED, getattr(policy, "data", None))
        self.leave_type_id = policy.data["id"]
        start_date = date.today() + timedelta(days=7)
        if (start_date + timedelta(days=1)).year != date.today().year:
            start_date = date(date.today().year, 11, 1)
        self.request_payload = {"leave_type_id": self.leave_type_id, "start_date": str(start_date), "end_date": str(start_date + timedelta(days=1)), "reason": "Family appointment"}

    def test_employee_requests_leave_manager_approves_and_balance_uses_configured_allowance(self):
        self.client.force_authenticate(self.employee)
        types = self.client.get(self.types_url)
        self.assertEqual(types.status_code, status.HTTP_200_OK)
        created = self.client.post(self.requests_url, self.request_payload, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, getattr(created, "data", None))
        self.assertEqual(created.data["status"], "PENDING")
        self.assertEqual(created.data["requested_days"], 2)
        self.client.force_authenticate(self.manager)
        listed = self.client.get(self.requests_url)
        self.assertEqual(listed.data["count"], 1)
        approved = self.client.post(f"{self.requests_url}{created.data['id']}/approve/", {}, format="json")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, getattr(approved, "data", None))
        self.assertEqual(approved.data["status"], "APPROVED")
        self.client.force_authenticate(self.employee)
        balances = self.client.get(self.balances_url)
        self.assertEqual(balances.status_code, status.HTTP_200_OK)
        self.assertEqual(balances.data["results"][0]["remaining_days"], "18.00")

    def test_leave_policy_reason_half_day_validation_and_employee_cancel(self):
        self.client.force_authenticate(self.employee)
        no_reason = self.client.post(self.requests_url, {**self.request_payload, "reason": ""}, format="json")
        self.assertEqual(no_reason.status_code, status.HTTP_400_BAD_REQUEST)
        half_multi_day = self.client.post(self.requests_url, {**self.request_payload, "half_day": True}, format="json")
        self.assertEqual(half_multi_day.status_code, status.HTTP_400_BAD_REQUEST)
        single_day = {**self.request_payload, "end_date": self.request_payload["start_date"], "half_day": True}
        pending = self.client.post(self.requests_url, single_day, format="json")
        self.assertEqual(pending.status_code, status.HTTP_201_CREATED, getattr(pending, "data", None))
        cancelled = self.client.post(f"{self.requests_url}{pending.data['id']}/cancel/", {}, format="json")
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK, getattr(cancelled, "data", None))
        self.assertEqual(cancelled.data["status"], "CANCELLED")

    def test_manager_cannot_view_or_approve_leave_outside_managed_team(self):
        self.client.force_authenticate(self.other)
        request = self.client.post(self.requests_url, self.request_payload, format="json")
        self.assertEqual(request.status_code, status.HTTP_201_CREATED)
        self.client.force_authenticate(self.manager)
        listed = self.client.get(self.requests_url)
        self.assertEqual(listed.data["count"], 0)
        hidden = self.client.post(f"{self.requests_url}{request.data['id']}/approve/", {}, format="json")
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_configured_allowance_blocks_over_limit_approval(self):
        self.client.force_authenticate(self.admin)
        updated_policy = self.client.patch(f"{self.types_url}{self.leave_type_id}/", {"annual_allowance_days": "1"}, format="json")
        self.assertEqual(updated_policy.status_code, status.HTTP_200_OK, getattr(updated_policy, "data", None))
        self.client.force_authenticate(self.employee)
        leave = self.client.post(self.requests_url, self.request_payload, format="json")
        self.assertEqual(leave.status_code, status.HTTP_201_CREATED)
        self.client.force_authenticate(self.manager)
        rejected = self.client.post(f"{self.requests_url}{leave.data['id']}/approve/", {}, format="json")
        self.assertEqual(rejected.status_code, status.HTTP_409_CONFLICT)

    def test_employee_cannot_configure_leave_policy(self):
        self.client.force_authenticate(self.employee)
        response = self.client.post(self.types_url, {"name": "Unapproved", "paid": False}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_configured_workdays_and_holiday_are_used_for_requested_days(self):
        self.client.force_authenticate(self.admin)
        changed = self.client.patch(f"{self.types_url}{self.leave_type_id}/", {"working_weekdays": [0, 1, 2, 3, 4]}, format="json")
        self.assertEqual(changed.status_code, status.HTTP_200_OK, getattr(changed, "data", None))
        start = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 + 7)
        if start.weekday() != 0:
            start += timedelta(days=(7 - start.weekday()) % 7)
        holiday = start + timedelta(days=2)
        created_holiday = self.client.post(f"/api/v1/organizations/{self.organization_id}/holidays/", {"date": str(holiday), "name": "Org holiday"}, format="json")
        self.assertEqual(created_holiday.status_code, status.HTTP_201_CREATED, getattr(created_holiday, "data", None))
        self.client.force_authenticate(self.employee)
        request = self.client.post(self.requests_url, {**self.request_payload, "start_date": str(start), "end_date": str(start + timedelta(days=4))}, format="json")
        self.assertEqual(request.status_code, status.HTTP_201_CREATED, getattr(request, "data", None))
        self.assertEqual(float(request.data["requested_days"]), 4)

    def test_non_workdays_only_leave_is_rejected_and_holiday_is_tenant_scoped(self):
        self.client.force_authenticate(self.admin)
        self.client.patch(f"{self.types_url}{self.leave_type_id}/", {"working_weekdays": [0, 1, 2, 3, 4]}, format="json")
        saturday = date.today() + timedelta(days=(5 - date.today().weekday()) % 7)
        if saturday.weekday() != 5:
            saturday += timedelta(days=(5 - saturday.weekday()) % 7)
        self.client.force_authenticate(self.employee)
        response = self.client.post(self.requests_url, {**self.request_payload, "start_date": str(saturday), "end_date": str(saturday), "half_day": True}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(OrganizationHoliday.objects.filter(organization_id=self.organization_id).count(), 0)

    def test_monthly_accrual_is_reflected_in_leave_balance(self):
        self.client.force_authenticate(self.admin)
        policy = self.client.patch(f"{self.types_url}{self.leave_type_id}/", {"accrual_days_per_month": "1.00", "annual_allowance_days": "2.00"}, format="json")
        self.assertEqual(policy.status_code, status.HTTP_200_OK, getattr(policy, "data", None))
        self.employee_profile.joining_date = date.today().replace(month=1, day=1)
        self.employee_profile.save(update_fields=["joining_date"])
        self.client.force_authenticate(self.employee)
        balance = self.client.get(self.balances_url)
        self.assertEqual(balance.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(balance.data["results"][0]["allowance_days"]), Decimal("2.00"))
