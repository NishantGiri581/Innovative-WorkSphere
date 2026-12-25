import uuid

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core import mail
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from urllib.parse import parse_qs, urlparse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from audit.models import AuditEvent
from organizations.models import Organization, OrganizationMembership


class OrganizationApiTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="admin@example.com",
            password="Secure-passphrase-382!",
        )
        self.client.force_authenticate(self.user)

    def test_creator_becomes_company_admin_when_organization_is_created(self):
        response = self.client.post(
            reverse("organization-list"),
            {"name": "Northwind", "timezone": "Asia/Kolkata"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Northwind")
        self.assertEqual(response.data["membership_role"], "COMPANY_ADMIN")
        self.assertTrue(
            OrganizationMembership.objects.filter(
                organization_id=response.data["id"],
                user=self.user,
                role=OrganizationMembership.Role.COMPANY_ADMIN,
                is_active=True,
            ).exists()
        )
        self.assertCountEqual(
            AuditEvent.objects.filter(organization_id=response.data["id"]).values_list("action", flat=True),
            ["membership.created", "organization.created"],
        )

    def test_business_audit_events_share_validated_request_correlation_id(self):
        request_id = uuid.uuid4()

        response = self.client.post(
            reverse("organization-list"),
            {"name": "Correlated Org", "timezone": "UTC"},
            format="json",
            HTTP_X_REQUEST_ID=str(request_id),
        )

        events = AuditEvent.objects.filter(organization_id=response.data["id"])
        self.assertEqual(response["X-Request-ID"], str(request_id))
        self.assertEqual(set(events.values_list("correlation_id", flat=True)), {request_id})

    def test_user_only_lists_organizations_they_belong_to(self):
        self.client.post(
            reverse("organization-list"),
            {"name": "Northwind", "timezone": "UTC"},
            format="json",
        )
        other_user = get_user_model().objects.create_user(
            email="other@example.com",
            password="Another-passphrase-384!",
        )
        self.client.force_authenticate(other_user)

        response = self.client.get(reverse("organization-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"], [])

    def test_user_can_retrieve_an_organization_they_belong_to(self):
        created = self.client.post(
            reverse("organization-list"),
            {"name": "Northwind", "timezone": "UTC"},
            format="json",
        )

        response = self.client.get(reverse("organization-detail", args=[created.data["id"]]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["membership_role"], "COMPANY_ADMIN")

    def test_invalid_timezone_does_not_create_an_organization(self):
        response = self.client.post(
            reverse("organization-list"),
            {"name": "Northwind", "timezone": "Mars/Olympus"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Organization.objects.count(), 0)

    def test_duplicate_organization_name_gets_a_unique_slug(self):
        for _ in range(2):
            response = self.client.post(
                reverse("organization-list"),
                {"name": "Northwind", "timezone": "UTC"},
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertEqual(set(Organization.objects.values_list("slug", flat=True)), {"northwind", "northwind-2"})

    def test_user_cannot_retrieve_an_organization_outside_their_memberships(self):
        created = self.client.post(
            reverse("organization-list"),
            {"name": "Northwind", "timezone": "UTC"},
            format="json",
        )
        other_user = get_user_model().objects.create_user(
            email="other@example.com",
            password="Another-passphrase-384!",
        )
        self.client.force_authenticate(other_user)

        response = self.client.get(reverse("organization-detail", args=[created.data["id"]]))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_user_cannot_create_an_organization(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            reverse("organization-list"),
            {"name": "Northwind", "timezone": "UTC"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class AuthenticationApiTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_registration_creates_a_user_and_an_organization_admin_membership(self):
        response = self.client.post(
            reverse("register"),
            {
                "email": "new-admin@example.com",
                "password": "Secure-passphrase-382!",
                "organization_name": "Northwind",
                "timezone": "Asia/Kolkata",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = get_user_model().objects.get(email="new-admin@example.com")
        membership = OrganizationMembership.objects.get(user=user)
        self.assertTrue(user.check_password("Secure-passphrase-382!"))
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_email_verified)
        self.assertEqual(membership.organization.name, "Northwind")
        self.assertEqual(membership.role, OrganizationMembership.Role.COMPANY_ADMIN)
        self.assertCountEqual(
            AuditEvent.objects.filter(organization_id=response.data["organization"]["id"]).values_list("action", flat=True),
            ["membership.created", "organization.created"],
        )

        self.assertEqual(len(mail.outbox), 1)

    def test_registration_without_organization_creates_an_unverified_account(self):
        response = self.client.post(
            reverse("register"),
            {"email": "new-user@example.com", "password": "Secure-passphrase-382!"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.data["organization"])
        self.assertEqual(Organization.objects.count(), 0)

    def test_email_verification_activates_registered_account(self):
        self.client.post(
            reverse("register"),
            {
                "email": "new-admin@example.com",
                "password": "Secure-passphrase-382!",
                "organization_name": "Northwind",
                "timezone": "UTC",
            },
            format="json",
        )
        verification_url = urlparse(mail.outbox[0].body.splitlines()[-1])
        self.assertEqual(verification_url.query, "")
        query = parse_qs(verification_url.fragment)

        response = self.client.post(
            reverse("verify_email"),
            {"uid": query["uid"][0], "token": query["token"][0]},
            format="json",
        )

        user = get_user_model().objects.get(email="new-admin@example.com")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_email_verified)

    def test_password_reset_request_sends_a_token_only_for_verified_accounts(self):
        user = get_user_model().objects.create_user(
            email="reset@example.com",
            password="Old-passphrase-383!",
        )

        response = self.client.post(
            reverse("password_reset_request"),
            {"email": user.email},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("reset@example.com", mail.outbox[0].to)

    def test_password_reset_changes_password_and_invalidates_refresh_tokens(self):
        user = get_user_model().objects.create_user(
            email="reset@example.com",
            password="Old-passphrase-383!",
        )
        refresh = str(RefreshToken.for_user(user))
        self.client.post(
            reverse("password_reset_request"),
            {"email": user.email},
            format="json",
        )
        verification_url = urlparse(mail.outbox[0].body.splitlines()[-1])
        reset_values = parse_qs(verification_url.fragment)

        response = self.client.post(
            reverse("password_reset_confirm"),
            {
                "uid": reset_values["uid"][0],
                "token": reset_values["token"][0],
                "password": "New-strong-passphrase-392!",
            },
            format="json",
        )
        old_password_login = self.client.post(
            reverse("token_obtain_pair"),
            {"email": user.email, "password": "Old-passphrase-383!"},
            format="json",
        )
        try:
            RefreshToken(refresh).check_blacklist()
            refresh_revoked = False
        except TokenError:
            refresh_revoked = True
        replayed_reset = self.client.post(
            reverse("password_reset_confirm"),
            {
                "uid": reset_values["uid"][0],
                "token": reset_values["token"][0],
                "password": "Another-strong-passphrase-393!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(old_password_login.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertTrue(refresh_revoked)
        self.assertEqual(replayed_reset.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_email_password_reset_request_returns_same_success_response(self):
        response = self.client.post(
            reverse("password_reset_request"),
            {"email": "missing@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_email_verification_token_does_not_activate_account(self):
        user = get_user_model().objects.create_user(
            email="pending@example.com",
            password="Secure-passphrase-382!",
            is_active=False,
            is_email_verified=False,
        )

        response = self.client.post(
            reverse("verify_email"),
            {"uid": urlsafe_base64_encode(force_bytes(user.pk)), "token": "invalid-token"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_registration_rejects_duplicate_email_without_creating_an_organization(self):
        get_user_model().objects.create_user(
            email="existing@example.com",
            password="Secure-passphrase-382!",
        )

        response = self.client.post(
            reverse("register"),
            {
                "email": "EXISTING@example.com",
                "password": "Secure-passphrase-382!",
                "organization_name": "Northwind",
                "timezone": "UTC",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Organization.objects.count(), 0)

    def test_registration_rejects_weak_password(self):
        response = self.client.post(
            reverse("register"),
            {
                "email": "new-admin@example.com",
                "password": "password",
                "organization_name": "Northwind",
                "timezone": "UTC",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_deactivated_user_cannot_obtain_jwt_tokens(self):
        get_user_model().objects.create_user(
            email="disabled@example.com",
            password="Secure-passphrase-382!",
            is_active=False,
        )

        response = self.client.post(
            reverse("token_obtain_pair"),
            {"email": "disabled@example.com", "password": "Secure-passphrase-382!"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_the_requesting_users_refresh_token(self):
        user = get_user_model().objects.create_user(
            email="person@example.com",
            password="Secure-passphrase-382!",
        )
        refresh = str(RefreshToken.for_user(user))
        self.client.force_authenticate(user)

        response = self.client.post(
            reverse("logout"),
            {"refresh": refresh},
            format="json",
        )
        try:
            RefreshToken(refresh).check_blacklist()
            refresh_revoked = False
        except TokenError:
            refresh_revoked = True

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(refresh_revoked)

    def test_user_cannot_blacklist_another_users_refresh_token(self):
        owner = get_user_model().objects.create_user(
            email="owner@example.com",
            password="Secure-passphrase-382!",
        )
        other = get_user_model().objects.create_user(
            email="other@example.com",
            password="Another-passphrase-384!",
        )
        refresh = str(RefreshToken.for_user(other))
        self.client.force_authenticate(owner)

        response = self.client.post(
            reverse("logout"),
            {"refresh": refresh},
            format="json",
        )
        try:
            RefreshToken(refresh).check_blacklist()
            still_valid = True
        except TokenError:
            still_valid = False

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(still_valid)


class OrganizationMembershipApiTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            email="admin@example.com",
            password="Secure-passphrase-382!",
        )
        self.organization = Organization.objects.create(name="Northwind", slug="northwind")
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.admin,
            role=OrganizationMembership.Role.COMPANY_ADMIN,
        )
        self.client.force_authenticate(self.admin)
        self.url = f"/api/v1/organizations/{self.organization.id}/memberships/"

    def test_company_admin_can_add_an_existing_user_to_the_organization(self):
        employee = get_user_model().objects.create_user(
            email="employee@example.com",
            password="Secure-passphrase-382!",
        )

        response = self.client.post(
            self.url,
            {"email": employee.email, "role": "EMPLOYEE"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        membership = OrganizationMembership.objects.get(organization=self.organization, user=employee)
        self.assertEqual(membership.role, OrganizationMembership.Role.EMPLOYEE)
        event = AuditEvent.objects.get(
            organization=self.organization,
            action="membership.created",
            target_id=str(membership.id),
        )
        self.assertEqual(event.actor, self.admin)
        self.assertEqual(event.metadata, {"role": "EMPLOYEE", "is_active": True})

    def test_membership_creation_rejects_unknown_accounts(self):
        response = self.client.post(
            self.url,
            {"email": "missing@example.com", "role": "EMPLOYEE"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(OrganizationMembership.objects.filter(organization=self.organization).count(), 1)

    def test_unverified_account_cannot_be_added_to_organization(self):
        pending_user = get_user_model().objects.create_user(
            email="pending@example.com",
            password="Secure-passphrase-382!",
            is_active=False,
            is_email_verified=False,
        )

        response = self.client.post(
            self.url,
            {"email": pending_user.email, "role": "EMPLOYEE"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_cannot_add_organization_members(self):
        employee = get_user_model().objects.create_user(
            email="employee@example.com",
            password="Secure-passphrase-382!",
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=employee,
            role=OrganizationMembership.Role.EMPLOYEE,
        )
        self.client.force_authenticate(employee)

        response = self.client.post(
            self.url,
            {"email": "another@example.com", "role": "EMPLOYEE"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_member_cannot_be_added_twice(self):
        employee = get_user_model().objects.create_user(
            email="employee@example.com",
            password="Secure-passphrase-382!",
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=employee,
            role=OrganizationMembership.Role.EMPLOYEE,
        )

        response = self.client.post(
            self.url,
            {"email": employee.email, "role": "MANAGER"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_company_admin_can_update_member_role_and_status(self):
        employee = get_user_model().objects.create_user(
            email="employee@example.com",
            password="Secure-passphrase-382!",
        )
        membership = OrganizationMembership.objects.create(
            organization=self.organization,
            user=employee,
            role=OrganizationMembership.Role.EMPLOYEE,
        )

        response = self.client.patch(
            f"{self.url}{membership.id}/",
            {"role": "MANAGER", "is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        membership.refresh_from_db()
        self.assertEqual(membership.role, OrganizationMembership.Role.MANAGER)
        self.assertFalse(membership.is_active)
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization,
                actor=self.admin,
                action="membership.updated",
                target_id=str(membership.id),
                metadata={"role": "MANAGER", "is_active": False},
            ).exists()
        )

    def test_company_admin_cannot_remove_the_last_active_company_admin(self):
        own_membership = OrganizationMembership.objects.get(
            organization=self.organization,
            user=self.admin,
        )

        response = self.client.patch(
            f"{self.url}{own_membership.id}/",
            {"role": "EMPLOYEE", "is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        own_membership.refresh_from_db()
        self.assertEqual(own_membership.role, OrganizationMembership.Role.COMPANY_ADMIN)
        self.assertTrue(own_membership.is_active)


class AuthenticationThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(
            email="person@example.com",
            password="Secure-passphrase-382!",
        )

    def test_login_is_rate_limited(self):
        payload = {"email": self.user.email, "password": "Secure-passphrase-382!"}
        responses = [
            self.client.post(reverse("token_obtain_pair"), payload, format="json")
            for _ in range(6)
        ]

        self.assertEqual([response.status_code for response in responses[:5]], [status.HTTP_200_OK] * 5)
        self.assertEqual(responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)
