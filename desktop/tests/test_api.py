import unittest

from desktop.api import ApiClient, ApiError


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, body, timeout))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class DesktopApiClientTests(unittest.TestCase):
    def test_login_keeps_jwt_tokens_in_memory_and_uses_email_endpoint(self):
        transport = FakeTransport([(200, {"access": "access-1", "refresh": "refresh-1"})])
        client = ApiClient("https://worksphere.example/api/v1", transport=transport)

        tokens = client.login("person@example.com", "passphrase")

        self.assertEqual(tokens["access"], "access-1")
        self.assertEqual(client.access_token, "access-1")
        self.assertEqual(transport.calls[0][0:2], ("POST", "https://worksphere.example/api/v1/auth/token/desktop/"))
        self.assertEqual(transport.calls[0][3], {"email": "person@example.com", "password": "passphrase"})

    def test_register_device_and_start_session_send_authenticated_scoped_requests(self):
        transport = FakeTransport([
            (201, {"id": "device-1", "installation_id": "install-1"}),
            (201, {"id": "session-1", "ended_at": None}),
        ])
        client = ApiClient("https://worksphere.example/api/v1", transport=transport)
        client.access_token = "access-1"

        device = client.register_device("org-1", "install-1", "Work laptop", "MACOS")
        session = client.start_work_session("org-1", device["id"])

        self.assertEqual(session["id"], "session-1")
        self.assertEqual(transport.calls[0][2]["Authorization"], "Bearer access-1")
        self.assertEqual(transport.calls[0][3], {
            "installation_id": "install-1", "name": "Work laptop", "platform": "MACOS"
        })
        self.assertEqual(transport.calls[1][3], {"device_id": "device-1"})

    def test_access_token_refreshes_once_after_unauthorized_api_response(self):
        transport = FakeTransport([
            (401, {"detail": "expired"}),
            (200, {"access": "access-2", "refresh": "refresh-2"}),
            (200, {"id": "session-1", "ended_at": None}),
        ])
        client = ApiClient("https://worksphere.example/api/v1", transport=transport)
        client.access_token = "access-1"
        client.refresh_token = "refresh-1"

        session = client.get_current_work_session("org-1")

        self.assertEqual(session["id"], "session-1")
        self.assertEqual(client.access_token, "access-2")
        self.assertEqual(client.refresh_token, "refresh-2")
        self.assertEqual(transport.calls[1][0:2], ("POST", "https://worksphere.example/api/v1/auth/token/refresh/desktop/"))
        self.assertEqual(transport.calls[2][2]["Authorization"], "Bearer access-2")

    def test_logout_clears_tokens_even_when_the_request_fails(self):
        transport = FakeTransport([ApiError(401, {"detail": "expired"})])
        client = ApiClient("https://worksphere.example/api/v1", transport=transport)
        client.access_token = "access-1"
        client.refresh_token = "refresh-1"

        with self.assertRaises(ApiError):
            client.logout()

        self.assertIsNone(client.access_token)
        self.assertIsNone(client.refresh_token)

    def test_api_error_uses_backend_detail_without_exposing_request_credentials(self):
        transport = FakeTransport([(400, {"detail": "Device is revoked."})])
        client = ApiClient("https://worksphere.example/api/v1", transport=transport)

        with self.assertRaisesRegex(ApiError, "Device is revoked"):
            client.get_current_work_session("org-1")

    def test_activity_batch_sync_sends_device_scoped_events_and_returns_acknowledgements(self):
        transport = FakeTransport([(200, {"acknowledged_event_ids": ["event-1"], "accepted_count": 1})])
        client = ApiClient("https://worksphere.example/api/v1", transport=transport)
        client.access_token = "access-1"
        event = {"event_id": "event-1", "event_type": "IDLE", "duration_seconds": 45,
                 "occurred_at": "2026-12-22T09:00:00Z"}

        response = client.sync_activity_events("org-1", "device-1", "session-1", [event])

        self.assertEqual(response["accepted_count"], 1)
        self.assertEqual(transport.calls[0][0], "POST")
        self.assertTrue(transport.calls[0][1].endswith("/organizations/org-1/activity-events/batch/"))
        self.assertEqual(transport.calls[0][3], {"device_id": "device-1", "session_id": "session-1", "events": [event]})

    def test_activity_history_is_requested_from_employee_scoped_endpoint(self):
        transport = FakeTransport([(200, {"results": [{"event_id": "event-1"}], "next": None})])
        client = ApiClient("https://worksphere.example/api/v1", transport=transport)

        events = client.list_my_activity_events("org-1")

        self.assertEqual(events[0]["event_id"], "event-1")
        self.assertTrue(transport.calls[0][1].endswith("/organizations/org-1/activity-events/me/"))
