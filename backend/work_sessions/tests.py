import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import OrganizationMembership
from people.models import Employee
from work_sessions.models import ActivityEvent, WorkSession


class DesktopApiTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(email="admin@desktop.test", password="Secure-passphrase-382!")
        self.employee_user = users.objects.create_user(email="employee@desktop.test", password="Secure-passphrase-382!")
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            reverse("organization-list"), {"name": "Desktop Org", "timezone": "UTC"}, format="json"
        )
        self.organization_id = created.data["id"]
        OrganizationMembership.objects.create(
            organization_id=self.organization_id,
            user=self.employee_user,
            role=OrganizationMembership.Role.EMPLOYEE,
        )
        self.employee = Employee.objects.create(
            organization_id=self.organization_id,
            user=self.employee_user,
            employee_code="DESK-1",
        )
        self.base = f"/api/v1/organizations/{self.organization_id}"
        self.device_payload = {
            "installation_id": str(uuid.uuid4()),
            "name": "Office desktop",
            "platform": "LINUX",
        }
        self.client.force_authenticate(self.employee_user)
        created_device = self.client.post(f"{self.base}/devices/", self.device_payload, format="json")
        self.device_id = getattr(created_device, "data", {}).get("id")

    def create_session(self):
        session = WorkSession.objects.create(
            organization_id=self.organization_id, employee=self.employee, device_id=self.device_id
        )
        session.started_at = timezone.now() - timedelta(minutes=10)
        session.save(update_fields=["started_at"])
        return session

    @staticmethod
    def event_time():
        return (timezone.now() - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")

    def test_employee_can_register_own_desktop_and_repeat_registration_safely(self):
        self.assertEqual(self.device_id is not None, True)
        repeated = self.client.post(f"{self.base}/devices/", self.device_payload, format="json")
        self.assertEqual(repeated.status_code, status.HTTP_200_OK)
        self.assertEqual(repeated.data["id"], self.device_id)
        self.assertEqual(repeated.data["employee_id"], str(self.employee.id))

    def test_device_installation_cannot_be_claimed_by_another_employee(self):
        users = get_user_model()
        other = users.objects.create_user(email="other@desktop.test", password="Secure-passphrase-382!")
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=other, role=OrganizationMembership.Role.EMPLOYEE
        )
        Employee.objects.create(organization_id=self.organization_id, user=other, employee_code="DESK-2")
        self.client.force_authenticate(other)

        response = self.client.post(f"{self.base}/devices/", self.device_payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_revoked_device_cannot_be_silently_reactivated_by_registration(self):
        from work_sessions.models import Device
        Device.objects.filter(pk=self.device_id).update(is_revoked=True)

        response = self.client.post(f"{self.base}/devices/", self.device_payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(Device.objects.get(pk=self.device_id).is_revoked)

    def test_employee_can_start_and_stop_an_explicit_work_session(self):
        started = self.client.post(
            f"{self.base}/work-sessions/start/", {"device_id": self.device_id}, format="json"
        )
        self.assertEqual(started.status_code, status.HTTP_201_CREATED, getattr(started, "data", None))
        self.assertIsNone(started.data["ended_at"])

        stopped = self.client.post(f"{self.base}/work-sessions/{started.data['id']}/stop/", {}, format="json")

        self.assertEqual(stopped.status_code, status.HTTP_200_OK, stopped.data)
        self.assertIsNotNone(stopped.data["ended_at"])

    def test_employee_cannot_start_two_active_sessions(self):
        first = self.client.post(f"{self.base}/work-sessions/start/", {"device_id": self.device_id}, format="json")
        second = self.client.post(f"{self.base}/work-sessions/start/", {"device_id": self.device_id}, format="json")

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)

    def test_session_start_requires_an_active_owned_registered_device(self):
        response = self.client.post(
            f"{self.base}/work-sessions/start/", {"device_id": str(uuid.uuid4())}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_employee_cannot_stop_a_work_session(self):
        started = self.client.post(
            f"{self.base}/work-sessions/start/", {"device_id": self.device_id}, format="json"
        )
        other = get_user_model().objects.create_user(email="other@desktop.test", password="Secure-passphrase-382!")
        OrganizationMembership.objects.create(
            organization_id=self.organization_id, user=other, role=OrganizationMembership.Role.EMPLOYEE
        )
        Employee.objects.create(organization_id=self.organization_id, user=other, employee_code="DESK-2")
        self.client.force_authenticate(other)

        response = self.client.post(f"{self.base}/work-sessions/{started.data['id']}/stop/", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_batch_sync_accepts_device_scoped_metadata_and_is_idempotent(self):
        payload = {"device_id": str(self.device_id), "session_id": str(self.create_session().id), "events": [{
            "event_id": str(uuid.uuid4()), "event_type": "APP_USAGE", "application_id": "code",
            "category": "DEVELOPMENT", "duration_seconds": 240,
            "occurred_at": self.event_time(),
        }]}

        first = self.client.post(f"{self.base}/activity-events/batch/", payload, format="json")
        duplicate = self.client.post(f"{self.base}/activity-events/batch/", payload, format="json")

        self.assertEqual(first.status_code, status.HTTP_200_OK, getattr(first, "data", None))
        self.assertEqual(first.data["accepted_count"], 1)
        self.assertEqual(first.data["duplicate_count"], 0)
        self.assertEqual(duplicate.data["accepted_count"], 0)
        self.assertEqual(duplicate.data["duplicate_count"], 1)

    def test_employee_can_read_only_their_own_activity_events(self):
        event_id = str(uuid.uuid4())
        payload = {"device_id": str(self.device_id), "session_id": str(self.create_session().id), "events": [{
            "event_id": event_id, "event_type": "APP_USAGE", "application_id": "code",
            "category": "DEVELOPMENT", "duration_seconds": 60,
            "occurred_at": self.event_time(),
        }]}
        self.client.post(f"{self.base}/activity-events/batch/", payload, format="json")

        response = self.client.get(f"{self.base}/activity-events/me/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["event_id"], event_id)

    def test_batch_sync_rejects_window_titles_and_client_supplied_employee_identity(self):
        payload = {"device_id": str(self.device_id), "session_id": str(self.create_session().id), "events": [{
            "event_id": str(uuid.uuid4()), "event_type": "APP_USAGE", "application_id": "browser",
            "category": "COMMUNICATION", "duration_seconds": 60,
            "occurred_at": self.event_time(), "window_title": "Private page",
            "employee_id": str(self.employee.id),
        }]}

        response = self.client.post(f"{self.base}/activity-events/batch/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(ActivityEvent.objects.count(), 0)

    def test_revoked_device_cannot_sync_events(self):
        from work_sessions.models import Device
        Device.objects.filter(pk=self.device_id).update(is_revoked=True)
        payload = {"device_id": str(self.device_id), "session_id": str(self.create_session().id), "events": [{
            "event_id": str(uuid.uuid4()), "event_type": "IDLE", "duration_seconds": 120,
            "occurred_at": self.event_time(),
        }]}

        response = self.client.post(f"{self.base}/activity-events/batch/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_batch_sync_rejects_far_future_timestamps(self):
        payload = {"device_id": str(self.device_id), "session_id": str(self.create_session().id), "events": [{
            "event_id": str(uuid.uuid4()), "event_type": "IDLE", "duration_seconds": 120,
            "occurred_at": "2099-01-01T09:00:00Z",
        }]}

        response = self.client.post(f"{self.base}/activity-events/batch/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(ActivityEvent.objects.count(), 0)

    def test_batch_sync_rejects_events_outside_the_linked_work_session(self):
        session = self.create_session()
        payload = {"device_id": str(self.device_id), "session_id": str(session.id), "events": [{
            "event_id": str(uuid.uuid4()), "event_type": "IDLE", "duration_seconds": 120,
            "occurred_at": (session.started_at - timedelta(hours=1)).isoformat(),
        }]}

        response = self.client.post(f"{self.base}/activity-events/batch/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(ActivityEvent.objects.count(), 0)
