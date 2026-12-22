import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from desktop.adapters import create_adapter
from desktop.window import WorkSphereWindow


class DesktopWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_sign_in_screen_explains_explicit_work_session_behavior(self):
        window = WorkSphereWindow(api_client=object(), adapter=create_adapter("darwin"))

        self.assertEqual(window.windowTitle(), "Innovative WorkSphere")
        self.assertIn("window titles", window.privacy_label.text().lower())
        self.assertEqual(window.pages.currentIndex(), 0)

        window.close()

    def test_workspace_exposes_start_and_stop_controls(self):
        window = WorkSphereWindow(api_client=object(), adapter=create_adapter("linux"))

        self.assertFalse(window.start_button.isEnabled())
        self.assertFalse(window.stop_button.isEnabled())
        self.assertIn("Linux", window.platform_label.text())

        window.device = {"id": "device-1"}
        window._show_session()
        self.assertTrue(window.start_button.isEnabled())
        window.current_session = {"id": "session-1", "started_at": "2026-12-22T10:00:00Z", "ended_at": None}
        window._show_session()
        self.assertFalse(window.start_button.isEnabled())
        self.assertTrue(window.stop_button.isEnabled())
        window.current_session = None
        window.device["is_revoked"] = True
        window._show_session()
        self.assertFalse(window.start_button.isEnabled())

        window.close()

    def test_activity_monitoring_is_visible_and_opt_in_by_default(self):
        window = WorkSphereWindow(api_client=object(), adapter=create_adapter("linux"))

        self.assertFalse(window.monitoring_checkbox.isChecked())
        self.assertFalse(window.monitoring_timer.isActive())
        self.assertIn("work session", window.monitoring_status.text().lower())
        self.assertEqual(window.activity_history_button.text(), "Refresh my activity history")

        window.close()


if __name__ == "__main__":
    unittest.main()
