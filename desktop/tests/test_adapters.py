import unittest

from desktop.adapters import ActivitySnapshot, build_activity_event, categorize_application, create_adapter, safe_application_id


class DesktopAdapterTests(unittest.TestCase):
    def test_each_supported_platform_exposes_a_visible_metadata_permission_state(self):
        for system_name, expected in (("darwin", "macOS"), ("win32", "Windows"), ("linux", "Linux")):
            with self.subTest(platform=system_name):
                adapter = create_adapter(system_name)
                report = adapter.permission_status()
                self.assertEqual(adapter.platform_label, expected)
                self.assertIn("window title", report.detail.lower())
                self.assertTrue(callable(adapter.capture_snapshot))

    def test_unsupported_platform_uses_safe_generic_adapter(self):
        adapter = create_adapter("freebsd13")
        self.assertEqual(adapter.platform_label, "Other desktop")
        self.assertFalse(adapter.permission_status().required)

    def test_application_categories_use_executable_names_and_unknown_apps_are_other(self):
        self.assertEqual(categorize_application("code.exe"), "DEVELOPMENT")
        self.assertEqual(categorize_application("slack"), "COMMUNICATION")
        self.assertEqual(categorize_application("unknown-app"), "OTHER")

    def test_application_id_drops_paths_and_rejects_window_title_content(self):
        self.assertEqual(safe_application_id(r"C:\\Program Files\\Code.exe"), "Code.exe")
        with self.assertRaises(ValueError):
            safe_application_id("Customer secrets - Private Browser Page")

    def test_activity_payload_contains_only_application_metadata_or_idle_duration(self):
        app = ActivitySnapshot("code", "DEVELOPMENT", 0, 1797930000.0)
        idle = ActivitySnapshot("code", "DEVELOPMENT", 600, 1797930000.0)

        app_event = build_activity_event(app, "00000000-0000-0000-0000-000000000001", 60,
                                         "00000000-0000-0000-0000-000000000002")
        idle_event = build_activity_event(idle, "00000000-0000-0000-0000-000000000001", 60,
                                          "00000000-0000-0000-0000-000000000003")

        self.assertEqual(app_event["application_id"], "code")
        self.assertEqual(app_event["event_type"], "APP_USAGE")
        self.assertEqual(idle_event["event_type"], "IDLE")
        self.assertNotIn("application_id", idle_event)
        self.assertNotIn("window_title", app_event)
        self.assertEqual(app_event["duration_seconds"], 60)
