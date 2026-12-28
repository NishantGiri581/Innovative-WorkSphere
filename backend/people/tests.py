from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import AuditEvent
from organizations.models import Organization, OrganizationMembership
from people.models import Employee


class PeopleApiTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            email="admin@example.com",
            password="Secure-passphrase-382!",
        )
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            reverse("organization-list"),
            {"name": "Northwind", "timezone": "UTC"},
            format="json",
        )
        self.organization_id = response.data["id"]
        self.base_url = f"/api/v1/organizations/{self.organization_id}"

    def add_member(self, *, email, role=OrganizationMembership.Role.EMPLOYEE, organization_id=None):
        user = get_user_model().objects.create_user(
            email=email,
            password="Secure-passphrase-382!",
        )
        OrganizationMembership.objects.create(
            organization_id=organization_id or self.organization_id,
            user=user,
            role=role,
        )
        return user

    def test_company_admin_can_create_and_list_departments(self):
        create_response = self.client.post(
            f"{self.base_url}/departments/",
            {"name": "Engineering", "code": "ENG"},
            format="json",
        )
        list_response = self.client.get(f"{self.base_url}/departments/")

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_response.data["code"], "ENG")
        self.assertTrue(
            AuditEvent.objects.filter(
                organization_id=self.organization_id,
                actor=self.admin,
                action="department.created",
                target_id=create_response.data["id"],
            ).exists()
        )
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["results"][0]["name"], "Engineering")

    def test_company_admin_can_update_department(self):
        created = self.client.post(
            f"{self.base_url}/departments/",
            {"name": "Engineering", "code": "ENG"},
            format="json",
        )

        response = self.client.patch(
            f"{self.base_url}/departments/{created.data['id']}/",
            {"name": "Product Engineering"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Product Engineering")

    def test_employee_cannot_create_departments(self):
        employee = self.add_member(email="employee@example.com")
        self.client.force_authenticate(employee)

        response = self.client.post(
            f"{self.base_url}/departments/",
            {"name": "Engineering", "code": "ENG"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_department_names_and_codes_are_unique_per_organization(self):
        payload = {"name": "Engineering", "code": "ENG"}
        self.client.post(f"{self.base_url}/departments/", payload, format="json")

        response = self.client.post(f"{self.base_url}/departments/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_company_admin_can_create_employee_profile_for_org_member(self):
        employee_user = self.add_member(email="employee@example.com")

        response = self.client.post(
            f"{self.base_url}/employees/",
            {
                "user_id": str(employee_user.id),
                "employee_code": "EMP-1001",
                "designation": "Analyst",
                "joining_date": "2026-12-01",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["email"], "employee@example.com")
        self.assertEqual(response.data["employee_code"], "EMP-1001")
        self.assertTrue(
            AuditEvent.objects.filter(
                organization_id=self.organization_id,
                actor=self.admin,
                action="employee.created",
                target_id=response.data["id"],
            ).exists()
        )

    def test_employee_profile_cannot_be_created_for_user_outside_organization(self):
        outsider = get_user_model().objects.create_user(
            email="outsider@example.com",
            password="Secure-passphrase-382!",
        )

        response = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(outsider.id), "employee_code": "EMP-1002"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_code_must_be_unique_within_organization(self):
        first_user = self.add_member(email="first@example.com")
        second_user = self.add_member(email="second@example.com")
        payload = {"employee_code": "EMP-1001"}
        for user in (first_user, second_user):
            response = self.client.post(
                f"{self.base_url}/employees/",
                {**payload, "user_id": str(user.id)},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_company_admin_can_import_existing_verified_accounts_from_csv(self):
        first = get_user_model().objects.create_user(
            email="first@example.com",
            password="Secure-passphrase-382!",
        )
        second = get_user_model().objects.create_user(
            email="second@example.com",
            password="Secure-passphrase-382!",
        )
        csv_file = SimpleUploadedFile(
            "employees.csv",
            b"email,employee_code,designation,joining_date,department_code\n"
            b"first@example.com,EMP-1,Analyst,2026-01-15,\n"
            b"second@example.com,EMP-2,Designer,,\n",
            content_type="text/csv",
        )

        response = self.client.post(
            f"{self.base_url}/employees/import/",
            {"file": csv_file},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(Employee.objects.filter(organization_id=self.organization_id).count(), 2)
        self.assertEqual(
            OrganizationMembership.objects.filter(
                organization_id=self.organization_id,
                user__in=(first, second),
                role=OrganizationMembership.Role.EMPLOYEE,
                is_active=True,
            ).count(),
            2,
        )

    def test_csv_import_rejects_the_whole_batch_if_one_account_is_unknown(self):
        get_user_model().objects.create_user(
            email="known@example.com",
            password="Secure-passphrase-382!",
        )
        csv_file = SimpleUploadedFile(
            "employees.csv",
            b"email,employee_code,designation,joining_date,department_code\n"
            b"known@example.com,EMP-1,Analyst,,\n"
            b"unknown@example.com,EMP-2,Designer,,\n",
            content_type="text/csv",
        )

        response = self.client.post(
            f"{self.base_url}/employees/import/",
            {"file": csv_file},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Employee.objects.filter(organization_id=self.organization_id).count(), 0)

    def test_csv_import_rejects_duplicate_employee_codes_without_partial_writes(self):
        first = get_user_model().objects.create_user(
            email="first@example.com",
            password="Secure-passphrase-382!",
        )
        second = get_user_model().objects.create_user(
            email="second@example.com",
            password="Secure-passphrase-382!",
        )
        csv_file = SimpleUploadedFile(
            "employees.csv",
            b"email,employee_code,designation,joining_date,department_code\n"
            b"first@example.com,EMP-1,Analyst,,\n"
            b"second@example.com,EMP-1,Designer,,\n",
            content_type="text/csv",
        )

        response = self.client.post(
            f"{self.base_url}/employees/import/",
            {"file": csv_file},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Employee.objects.filter(organization_id=self.organization_id).count(), 0)

    def test_employee_directory_supports_search_and_status_filter(self):
        employee_user = self.add_member(email="analyst@example.com")
        self.client.post(
            f"{self.base_url}/employees/",
            {
                "user_id": str(employee_user.id),
                "employee_code": "EMP-1",
                "designation": "Data analyst",
            },
            format="json",
        )

        response = self.client.get(f"{self.base_url}/employees/?search=analyst&status=ACTIVE")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["employee_code"], "EMP-1")

    def test_company_admin_can_deactivate_an_employee_profile(self):
        employee_user = self.add_member(email="employee@example.com")
        created = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(employee_user.id), "employee_code": "EMP-1001"},
            format="json",
        )

        response = self.client.patch(
            f"{self.base_url}/employees/{created.data['id']}/",
            {"status": "INACTIVE"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "INACTIVE")
        membership = OrganizationMembership.objects.get(organization_id=self.organization_id, user=employee_user)
        self.assertFalse(membership.is_active)

    def test_deactivating_employee_does_not_revoke_membership_in_another_organization(self):
        employee_user = self.add_member(email="employee@example.com")
        other_org = Organization.objects.create(name="Contoso", slug="contoso")
        OrganizationMembership.objects.create(
            organization=other_org,
            user=employee_user,
            role=OrganizationMembership.Role.EMPLOYEE,
        )
        employee = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(employee_user.id), "employee_code": "EMP-1001"},
            format="json",
        )

        self.client.patch(
            f"{self.base_url}/employees/{employee.data['id']}/",
            {"status": "INACTIVE"},
            format="json",
        )

        self.assertFalse(
            OrganizationMembership.objects.get(organization_id=self.organization_id, user=employee_user).is_active
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization_id=self.organization_id,
                actor=self.admin,
                action="employee.status_changed",
                target_id=employee.data["id"],
                metadata={"from_status": "ACTIVE", "to_status": "INACTIVE"},
            ).exists()
        )
        self.assertTrue(OrganizationMembership.objects.get(organization=other_org, user=employee_user).is_active)

        self.client.patch(
            f"{self.base_url}/employees/{employee.data['id']}/",
            {"status": "ACTIVE"},
            format="json",
        )
        self.assertTrue(
            OrganizationMembership.objects.get(organization_id=self.organization_id, user=employee_user).is_active
        )

    def test_employee_cannot_read_another_employee_profile(self):
        first_user = self.add_member(email="first@example.com")
        second_user = self.add_member(email="second@example.com")
        first_profile = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(first_user.id), "employee_code": "EMP-1001"},
            format="json",
        )
        second_profile = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(second_user.id), "employee_code": "EMP-1002"},
            format="json",
        )
        self.client.force_authenticate(first_user)

        response = self.client.get(f"{self.base_url}/employees/{second_profile.data['id']}/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertNotEqual(first_profile.data["id"], second_profile.data["id"])

    def test_team_lead_only_sees_employees_on_their_managed_teams(self):
        manager = self.add_member(
            email="manager@example.com",
            role=OrganizationMembership.Role.TEAM_LEAD,
        )
        manager_profile = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(manager.id), "employee_code": "MGR-1"},
            format="json",
        )
        assigned_user = self.add_member(email="assigned@example.com")
        other_user = self.add_member(email="other@example.com")
        assigned = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(assigned_user.id), "employee_code": "EMP-1"},
            format="json",
        )
        other = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(other_user.id), "employee_code": "EMP-2"},
            format="json",
        )
        team = self.client.post(
            f"{self.base_url}/teams/",
            {"name": "Platform", "manager_id": manager_profile.data["id"]},
            format="json",
        )
        self.client.post(
            f"{self.base_url}/teams/{team.data['id']}/members/",
            {"employee_id": assigned.data["id"]},
            format="json",
        )
        self.client.force_authenticate(manager)

        response = self.client.get(f"{self.base_url}/employees/")
        hidden = self.client.get(f"{self.base_url}/employees/{other.data['id']}/")

        self.assertEqual([item["email"] for item in response.data["results"]], ["assigned@example.com"])
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_manager_can_create_employee_account_with_generated_id_and_initial_password(self):
        manager = self.add_member(email="manager@example.com", role=OrganizationMembership.Role.MANAGER)
        manager_profile = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(manager.id), "employee_code": "MGR-1"},
            format="json",
        )
        team = self.client.post(
            f"{self.base_url}/teams/",
            {"name": "Platform", "manager_id": manager_profile.data["id"]},
            format="json",
        )
        self.client.force_authenticate(manager)

        response = self.client.post(
            f"{self.base_url}/employees/",
            {"email": "new.employee@example.com", "password": "Manager-created-password-938!", "first_name": "New", "last_name": "Employee", "designation": "Analyst"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_user = get_user_model().objects.get(email="new.employee@example.com")
        self.assertEqual(response.data["email"], new_user.email)
        self.assertEqual(response.data["employee_code"], "EMP-0001")
        self.assertEqual(response.data["designation"], "Analyst")
        self.assertTrue(new_user.check_password("Manager-created-password-938!"))
        self.assertEqual(response.data["team_id"], str(team.data["id"]))
        self.assertTrue(
            OrganizationMembership.objects.filter(
                organization_id=self.organization_id,
                user=new_user,
                role=OrganizationMembership.Role.EMPLOYEE,
                is_active=True,
            ).exists()
        )
        self.assertTrue(
            Employee.objects.get(id=response.data["id"]).team_memberships.filter(team_id=team.data["id"]).exists()
        )
        self.assertCountEqual(
            AuditEvent.objects.filter(
                organization_id=self.organization_id,
                actor=manager,
            ).values_list("action", flat=True),
            ["membership.created", "employee.created", "team.employee_added"],
        )
        listed = self.client.get(f"{self.base_url}/employees/")
        self.assertEqual(
            {item["email"] for item in listed.data["results"]},
            {new_user.email, manager.email},
        )

    def test_manager_with_multiple_teams_must_choose_where_to_add_verified_employee(self):
        manager = self.add_member(email="manager@example.com", role=OrganizationMembership.Role.MANAGER)
        manager_profile = self.client.post(
            f"{self.base_url}/employees/", {"user_id": str(manager.id), "employee_code": "MGR-1"}, format="json"
        )
        first_team = self.client.post(
            f"{self.base_url}/teams/", {"name": "Platform", "manager_id": manager_profile.data["id"]}, format="json"
        )
        second_team = self.client.post(
            f"{self.base_url}/teams/", {"name": "Quality", "manager_id": manager_profile.data["id"]}, format="json"
        )
        self.client.force_authenticate(manager)

        missing_choice = self.client.post(f"{self.base_url}/employees/", {"email": "team-choice@example.com", "password": "Manager-created-password-938!"}, format="json")
        selected = self.client.post(
            f"{self.base_url}/employees/", {"email": "team-choice@example.com", "password": "Manager-created-password-938!", "team_id": second_team.data["id"]}, format="json"
        )

        self.assertEqual(missing_choice.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("team_id", missing_choice.data)
        self.assertEqual(selected.status_code, status.HTTP_201_CREATED, selected.data)
        employee = Employee.objects.get(id=selected.data["id"])
        self.assertTrue(employee.team_memberships.filter(team_id=second_team.data["id"]).exists())
        self.assertFalse(employee.team_memberships.filter(team_id=first_team.data["id"]).exists())

    def test_manager_employee_ids_skip_existing_codes_and_are_generated_by_server(self):
        manager = self.add_member(email="manager@example.com", role=OrganizationMembership.Role.MANAGER)
        manager_profile = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(manager.id), "employee_code": "MGR-1"},
            format="json",
        )
        self.client.post(
            f"{self.base_url}/teams/",
            {"name": "Platform", "manager_id": manager_profile.data["id"]},
            format="json",
        )
        existing = self.add_member(email="existing@example.com")
        self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(existing.id), "employee_code": "EMP-0001"},
            format="json",
        )
        new_user = get_user_model().objects.create_user(email="new@example.com", password="Secure-passphrase-382!")
        self.client.force_authenticate(manager)

        response = self.client.post(
            f"{self.base_url}/employees/",
            {"email": new_user.email, "password": "Manager-created-password-938!", "employee_code": "MANUAL-ID"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["employee_code"], "EMP-0002")

    def test_manager_creates_general_team_when_organization_has_no_teams(self):
        manager = self.add_member(email="manager@example.com", role=OrganizationMembership.Role.MANAGER)
        self.client.force_authenticate(manager)

        response = self.client.post(
            f"{self.base_url}/employees/",
            {"email": "new@example.com", "password": "Manager-created-password-938!"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["team_name"], "General")
        self.assertTrue(Employee.objects.get(id=response.data["id"]).team_memberships.exists())

    def test_manager_sees_all_employees_in_the_organization(self):
        manager = self.add_member(
            email="manager@example.com",
            role=OrganizationMembership.Role.MANAGER,
        )
        manager_profile = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(manager.id), "employee_code": "MGR-1"},
            format="json",
        )
        assigned_user = self.add_member(email="assigned@example.com")
        other_user = self.add_member(email="other@example.com")
        assigned = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(assigned_user.id), "employee_code": "EMP-1"},
            format="json",
        )
        other = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(other_user.id), "employee_code": "EMP-2"},
            format="json",
        )
        team = self.client.post(
            f"{self.base_url}/teams/",
            {"name": "Platform", "manager_id": manager_profile.data["id"]},
            format="json",
        )
        self.client.post(
            f"{self.base_url}/teams/{team.data['id']}/members/",
            {"employee_id": assigned.data["id"]},
            format="json",
        )
        self.client.force_authenticate(manager)

        response = self.client.get(f"{self.base_url}/employees/")
        hidden = self.client.get(f"{self.base_url}/employees/{other.data['id']}/")

        self.assertEqual(
            {item["email"] for item in response.data["results"]},
            {"manager@example.com", "assigned@example.com", "other@example.com"},
        )
        self.assertEqual(hidden.status_code, status.HTTP_200_OK)

    def test_employee_can_read_own_directory_but_cannot_create_profiles(self):
        employee = self.add_member(email="employee@example.com")
        self.client.force_authenticate(employee)

        response = self.client.get(f"{self.base_url}/employees/")
        denied = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(employee.id), "employee_code": "EMP-1001"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"], [])
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_team_and_member_are_scoped_to_the_organization(self):
        employee_user = self.add_member(email="employee@example.com")
        employee_response = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(employee_user.id), "employee_code": "EMP-1001"},
            format="json",
        )
        team_response = self.client.post(
            f"{self.base_url}/teams/",
            {"name": "Platform"},
            format="json",
        )
        member_response = self.client.post(
            f"{self.base_url}/teams/{team_response.data['id']}/members/",
            {"employee_id": employee_response.data["id"]},
            format="json",
        )

        self.assertEqual(team_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(member_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(str(member_response.data["employee_id"]), employee_response.data["id"])
        self.assertTrue(
            AuditEvent.objects.filter(
                organization_id=self.organization_id,
                actor=self.admin,
                action="team.created",
                target_id=team_response.data["id"],
            ).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization_id=self.organization_id,
                actor=self.admin,
                action="team.employee_added",
                target_id=member_response.data["id"],
            ).exists()
        )

    def test_team_name_must_be_unique_within_organization(self):
        payload = {"name": "Platform"}
        first = self.client.post(f"{self.base_url}/teams/", payload, format="json")
        second = self.client.post(f"{self.base_url}/teams/", payload, format="json")

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_cannot_be_added_to_same_team_twice(self):
        employee_user = self.add_member(email="employee@example.com")
        employee = self.client.post(
            f"{self.base_url}/employees/",
            {"user_id": str(employee_user.id), "employee_code": "EMP-1001"},
            format="json",
        )
        team = self.client.post(f"{self.base_url}/teams/", {"name": "Platform"}, format="json")
        member_url = f"{self.base_url}/teams/{team.data['id']}/members/"
        payload = {"employee_id": employee.data["id"]}
        self.client.post(member_url, payload, format="json")

        response = self.client.post(member_url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_add_employee_from_another_organization_to_team(self):
        other_org = Organization.objects.create(name="Contoso", slug="contoso")
        OrganizationMembership.objects.create(
            organization=other_org,
            user=self.admin,
            role=OrganizationMembership.Role.COMPANY_ADMIN,
        )
        external_user = self.add_member(
            email="external@example.com",
            organization_id=other_org.id,
        )
        external_employee = self.client.post(
            f"/api/v1/organizations/{other_org.id}/employees/",
            {"user_id": str(external_user.id), "employee_code": "EXT-1"},
            format="json",
        )
        team_response = self.client.post(
            f"{self.base_url}/teams/",
            {"name": "Platform"},
            format="json",
        )

        response = self.client.post(
            f"{self.base_url}/teams/{team_response.data['id']}/members/",
            {"employee_id": external_employee.data["id"]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
