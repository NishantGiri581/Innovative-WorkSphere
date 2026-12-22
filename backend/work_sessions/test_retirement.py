from rest_framework.test import APITestCase


class BrowserOnlyApiTests(APITestCase):
    def test_desktop_device_and_work_session_routes_are_gone(self):
        organization_id = "00000000-0000-0000-0000-000000000001"
        paths = (
            f"/api/v1/organizations/{organization_id}/devices/",
            f"/api/v1/organizations/{organization_id}/work-sessions/current/",
            f"/api/v1/organizations/{organization_id}/work-sessions/start/",
            f"/api/v1/organizations/{organization_id}/work-sessions/00000000-0000-0000-0000-000000000002/stop/",
        )

        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_browser_only_auth_has_no_desktop_bearer_routes(self):
        self.assertEqual(self.client.post("/api/v1/auth/token/desktop/").status_code, 404)
        self.assertEqual(self.client.post("/api/v1/auth/token/refresh/desktop/").status_code, 404)
