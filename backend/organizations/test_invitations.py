from datetime import timedelta
from urllib.parse import parse_qs, urlparse
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from organizations.models import Organization, OrganizationMembership
from people.models import Employee, Team, TeamMembership


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class EmployeeInvitationApiTests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.manager = users.objects.create_user(email="invite-manager@example.test", password="Valid-passphrase-123!")
        self.other_manager = users.objects.create_user(email="other-manager@example.test", password="Valid-passphrase-123!")
        self.admin = users.objects.create_user(email="invite-admin@example.test", password="Valid-passphrase-123!")
        self.hr_admin = users.objects.create_user(email="invite-hr@example.test", password="Valid-passphrase-123!")
        self.organization = Organization.objects.create(name="Invitation Org", slug="invitation-org")
        for user, role in (
            (self.manager, OrganizationMembership.Role.MANAGER),
            (self.other_manager, OrganizationMembership.Role.MANAGER),
            (self.admin, OrganizationMembership.Role.COMPANY_ADMIN),
            (self.hr_admin, OrganizationMembership.Role.HR_ADMIN),
        ):
            OrganizationMembership.objects.create(organization=self.organization, user=user, role=role)
        self.manager_profile = Employee.objects.create(
            organization=self.organization, user=self.manager, employee_code="IM-1"
        )
        self.other_manager_profile = Employee.objects.create(
            organization=self.organization, user=self.other_manager, employee_code="IM-2"
        )
        self.team = Team.objects.create(organization=self.organization, name="Delivery", manager=self.manager_profile)
        self.other_team = Team.objects.create(
            organization=self.organization, name="Support", manager=self.other_manager_profile
        )
        self.url = reverse("organization-invitation-list", args=[self.organization.id])
        self.client = APIClient()

    def create_invitation(self, *, email="new-hire@example.test", team=None, role="EMPLOYEE"):
        self.client.force_authenticate(self.manager)
        response = self.client.post(self.url, {
            "email": email,
            "role": role,
            "team_id": str(team or self.team.id),
            "designation": "Engineer",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertNotIn("token", response.data)
        invitation_link = response.data["invitation_url"]
        self.assertEqual(invitation_link, re.search(r"https?://\S+", mail.outbox[-1].body).group(0))
        token = parse_qs(urlparse(invitation_link).fragment)["token"][0]
        return response.data, token

    def test_manager_can_invite_employee_to_explicit_managed_team_and_accept_creates_account(self):
        from organizations.models import OrganizationInvitation

        invitation_data, raw_token = self.create_invitation()
        invitation = OrganizationInvitation.objects.get(pk=invitation_data["id"])
        self.assertNotEqual(invitation.token_digest, raw_token)
        self.assertEqual(invitation.team_id, self.team.id)
        self.assertIn("new-hire@example.test", mail.outbox[-1].to)

        response = self.client.post(reverse("invitation-accept"), {
            "token": raw_token,
            "password": "Employee-passphrase-846!",
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        employee_user = get_user_model().objects.get(email="new-hire@example.test")
        self.assertTrue(employee_user.is_active)
        self.assertTrue(employee_user.is_email_verified)
        membership = OrganizationMembership.objects.get(organization=self.organization, user=employee_user)
        employee = Employee.objects.get(organization=self.organization, user=employee_user)
        self.assertEqual(membership.role, OrganizationMembership.Role.EMPLOYEE)
        self.assertEqual(employee.designation, "Engineer")
        self.assertTrue(TeamMembership.objects.filter(team=self.team, employee=employee).exists())
        invitation.refresh_from_db()
        self.assertIsNotNone(invitation.accepted_at)
        self.assertEqual(invitation.token_digest, "")

    def test_manager_must_choose_a_team_and_can_invite_to_any_org_team(self):
        self.client.force_authenticate(self.manager)
        missing_team = self.client.post(self.url, {"email": "missing@example.test", "role": "EMPLOYEE"}, format="json")
        foreign_team = self.client.post(self.url, {
            "email": "foreign@example.test", "role": "EMPLOYEE", "team_id": str(self.other_team.id),
        }, format="json")

        self.assertEqual(missing_team.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("team_id", missing_team.data)
        self.assertEqual(foreign_team.status_code, status.HTTP_201_CREATED, foreign_team.data)
        self.assertEqual(foreign_team.data["team_id"], str(self.other_team.id))

    def test_expired_invitation_cannot_be_accepted(self):
        from organizations.models import OrganizationInvitation

        invitation_data, raw_token = self.create_invitation()
        OrganizationInvitation.objects.filter(pk=invitation_data["id"]).update(expires_at=timezone.now() - timedelta(seconds=1))

        response = self.client.post(reverse("invitation-accept"), {
            "token": raw_token, "password": "Employee-passphrase-846!",
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(email="new-hire@example.test").exists())

    def test_admin_can_assign_roles_and_manager_can_invite_hr_admin_but_not_company_admin(self):
        self.client.force_authenticate(self.admin)
        admin_invite = self.client.post(self.url, {
            "email": "team-lead@example.test", "role": "TEAM_LEAD", "team_id": str(self.team.id),
        }, format="json")
        self.assertEqual(admin_invite.status_code, status.HTTP_201_CREATED, admin_invite.data)

        self.client.force_authenticate(self.manager)
        hr_invite = self.client.post(self.url, {
            "email": "new-hr@example.test", "role": "HR_ADMIN",
        }, format="json")
        self.assertEqual(hr_invite.status_code, status.HTTP_201_CREATED, hr_invite.data)
        self.assertIsNone(hr_invite.data["team_id"])
        company_admin_invite = self.client.post(self.url, {
            "email": "new-company-admin@example.test", "role": "COMPANY_ADMIN",
        }, format="json")
        self.assertEqual(company_admin_invite.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", company_admin_invite.data)

    def test_manager_can_invite_team_lead_and_accept_assigns_team_lead_scope(self):
        from organizations.models import OrganizationInvitation

        invitation_data, raw_token = self.create_invitation(email="lead@example.test", role="TEAM_LEAD")
        response = self.client.post(reverse("invitation-accept"), {
            "token": raw_token, "password": "Team-lead-passphrase-846!",
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        lead = get_user_model().objects.get(email="lead@example.test")
        self.team.refresh_from_db()
        self.assertEqual(self.team.team_lead.user_id, lead.id)
        self.assertEqual(self.team.manager_id, self.manager_profile.id)
        self.assertTrue(OrganizationInvitation.objects.filter(id=invitation_data["id"], accepted_at__isnull=False).exists())

    def test_hr_admin_cannot_invite_company_admin_or_manager(self):
        self.client.force_authenticate(self.hr_admin)
        response = self.client.post(self.url, {
            "email": "new-company-admin@example.test", "role": "COMPANY_ADMIN",
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", response.data)
        manager_invite = self.client.post(self.url, {
            "email": "new-manager@example.test", "role": "MANAGER", "team_id": str(self.team.id),
        }, format="json")
        self.assertEqual(manager_invite.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", manager_invite.data)

    def test_existing_account_acceptance_preserves_password_and_is_single_use(self):
        existing = get_user_model().objects.create_user(
            email="existing-hire@example.test", password="Existing-passphrase-918!", is_email_verified=False,
        )
        _invitation, raw_token = self.create_invitation(email=existing.email)

        accepted = self.client.post(reverse("invitation-accept"), {"token": raw_token}, format="json")
        replay = self.client.post(reverse("invitation-accept"), {"token": raw_token}, format="json")

        self.assertEqual(accepted.status_code, status.HTTP_200_OK, accepted.data)
        self.assertEqual(replay.status_code, status.HTTP_400_BAD_REQUEST)
        existing.refresh_from_db()
        self.assertTrue(existing.is_email_verified)
        self.assertTrue(existing.check_password("Existing-passphrase-918!"))

    def test_invitation_resend_has_cooldown_and_cancel_invalidates_token(self):
        invitation_data, raw_token = self.create_invitation()
        resend_url = reverse("organization-invitation-resend", args=[self.organization.id, invitation_data["id"]])
        cancel_url = reverse("organization-invitation-detail", args=[self.organization.id, invitation_data["id"]])
        self.client.force_authenticate(self.manager)

        too_soon = self.client.post(resend_url, {}, format="json")
        self.assertEqual(too_soon.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        cancelled = self.client.delete(cancel_url)
        self.assertEqual(cancelled.status_code, status.HTTP_204_NO_CONTENT)
        accepted = self.client.post(reverse("invitation-accept"), {
            "token": raw_token, "password": "Employee-passphrase-846!",
        }, format="json")
        self.assertEqual(accepted.status_code, status.HTTP_400_BAD_REQUEST)

    def test_resend_rotates_the_single_use_token_after_the_cooldown(self):
        from organizations.models import OrganizationInvitation

        invitation_data, old_token = self.create_invitation()
        invitation = OrganizationInvitation.objects.get(pk=invitation_data["id"])
        OrganizationInvitation.objects.filter(pk=invitation.id).update(last_sent_at=timezone.now() - timedelta(minutes=2))
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            reverse("organization-invitation-resend", args=[self.organization.id, invitation.id]), {}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        new_link = re.search(r"https?://\S+", mail.outbox[-1].body).group(0)
        new_token = parse_qs(urlparse(new_link).fragment)["token"][0]
        self.assertNotEqual(old_token, new_token)
        self.assertEqual(response.data["send_count"], 2)
        self.client.force_authenticate(None)
        old_token_response = self.client.post(reverse("invitation-accept"), {"token": old_token}, format="json")
        self.assertEqual(old_token_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_manager_can_read_or_cancel_any_org_employee_invitation(self):
        self.client.force_authenticate(self.other_manager)
        created = self.client.post(self.url, {
            "email": "other-team-hire@example.test", "role": "EMPLOYEE", "team_id": str(self.other_team.id),
        }, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)

        self.client.force_authenticate(self.manager)
        listed = self.client.get(self.url)
        hidden = self.client.delete(
            reverse("organization-invitation-detail", args=[self.organization.id, created.data["id"]])
        )

        self.assertEqual(listed.data["count"], 1)
        self.assertEqual(hidden.status_code, status.HTTP_204_NO_CONTENT)
