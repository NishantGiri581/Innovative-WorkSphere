"""Visible WorkSphere desktop session client."""
import uuid
import os
import time

from PySide6.QtCore import QObject, QSettings, QThread, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop.adapters import build_activity_event, create_adapter
from desktop.api import ApiClient, current_platform_key
from desktop.sync_queue import EncryptedEventQueue, KeyringSecretStore, retry_delay


class _Worker(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, operation):
        super().__init__()
        self.operation = operation

    @Slot()
    def run(self):
        try:
            self.succeeded.emit(self.operation())
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.finished.emit()


class WorkSphereWindow(QMainWindow):
    def __init__(self, api_client=None, adapter=None, settings=None):
        super().__init__()
        self.api_client = api_client or ApiClient()
        self.adapter = adapter or create_adapter()
        self.settings = settings or QSettings("InnovativeWorkSphere", "Desktop")
        self.organization = None
        self.device = None
        self.current_session = None
        self.event_queue = None
        self.sync_retry_attempt = 0
        self._last_sample_at = None
        self._threads = set()
        self.setWindowTitle("Innovative WorkSphere")
        self.resize(720, 480)

        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self._build_sign_in_page()
        self._build_workspace_page()
        self.monitoring_timer = QTimer(self)
        self.monitoring_timer.setInterval(60_000)
        self.monitoring_timer.timeout.connect(self._capture_and_sync)
        self.pages.setCurrentIndex(0)

    def _build_sign_in_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("Innovative WorkSphere", objectName="title"))
        layout.addWidget(QLabel("Sign in to your employee workspace."))
        form = QFormLayout()
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("you@company.com")
        self.email_input.setObjectName("emailInput")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setObjectName("passwordInput")
        form.addRow("Email", self.email_input)
        form.addRow("Password", self.password_input)
        layout.addLayout(form)
        self.login_button = QPushButton("Sign in")
        self.login_button.clicked.connect(self._sign_in)
        layout.addWidget(self.login_button)
        self.login_status = QLabel("")
        self.login_status.setWordWrap(True)
        layout.addWidget(self.login_status)
        layout.addStretch()
        self.pages.addWidget(page)

    def _build_workspace_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        header = QHBoxLayout()
        header.addWidget(QLabel("Work session", objectName="title"))
        header.addStretch()
        self.sign_out_button = QPushButton("Sign out")
        self.sign_out_button.clicked.connect(self._sign_out)
        header.addWidget(self.sign_out_button)
        layout.addLayout(header)

        self.organization_combo = QComboBox()
        self.organization_combo.currentIndexChanged.connect(self._organization_changed)
        layout.addWidget(QLabel("Organization"))
        layout.addWidget(self.organization_combo)
        self.refresh_button = QPushButton("Refresh device and session")
        self.refresh_button.clicked.connect(self._refresh_organization)
        layout.addWidget(self.refresh_button)
        self.platform_label = QLabel(f"Device: {self.adapter.platform_label}")
        layout.addWidget(self.platform_label)
        permission = self.adapter.permission_status()
        self.privacy_label = QLabel(f"{permission.label}: {permission.state}. {permission.detail}")
        self.privacy_label.setWordWrap(True)
        layout.addWidget(self.privacy_label)
        self.monitoring_checkbox = QCheckBox(
            "Share application identifiers and idle duration during an active work session"
        )
        self.monitoring_checkbox.setObjectName("monitoringConsent")
        self.monitoring_checkbox.toggled.connect(self._monitoring_toggled)
        layout.addWidget(self.monitoring_checkbox)
        self.monitoring_status = QLabel("Monitoring paused until you opt in during a work session.")
        self.monitoring_status.setObjectName("monitoringStatus")
        self.monitoring_status.setWordWrap(True)
        layout.addWidget(self.monitoring_status)
        self.activity_history_button = QPushButton("Refresh my activity history")
        self.activity_history_button.clicked.connect(self._load_activity_history)
        layout.addWidget(self.activity_history_button)
        self.activity_history_label = QLabel("Your activity history appears here after sync.")
        self.activity_history_label.setWordWrap(True)
        self.activity_history_label.setObjectName("activityHistory")
        layout.addWidget(self.activity_history_label)
        self.session_status = QLabel("No active work session")
        self.session_status.setObjectName("sessionStatus")
        layout.addWidget(self.session_status)
        controls = QHBoxLayout()
        self.start_button = QPushButton("Start work session")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self._start_session)
        self.stop_button = QPushButton("Stop work session")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._stop_session)
        controls.addWidget(self.start_button)
        controls.addWidget(self.stop_button)
        layout.addLayout(controls)
        self.workspace_status = QLabel("")
        self.workspace_status.setWordWrap(True)
        layout.addWidget(self.workspace_status)
        layout.addStretch()
        self.pages.addWidget(page)

    def _run(self, operation, success, status_label, failed=None):
        status_label.setText("Connecting…")
        self.login_button.setEnabled(False)
        thread = QThread(self)
        worker = _Worker(operation)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(success)
        if failed is None:
            worker.failed.connect(lambda message: self._operation_failed(status_label, message))
        else:
            worker.failed.connect(failed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(lambda: self._forget_thread(thread))
        self._threads.add(thread)
        thread.start()

    def _set_controls_enabled(self, enabled):
        self.login_button.setEnabled(enabled)

    def _operation_failed(self, status_label, message):
        status_label.setText(message)
        self.login_button.setEnabled(True)
        self.sign_out_button.setEnabled(True)
        self._show_session()

    def _forget_thread(self, thread):
        self._threads.discard(thread)
        self.login_button.setEnabled(True)

    def _sign_in(self):
        email, password = self.email_input.text().strip(), self.password_input.text()
        if not email or not password:
            self.login_status.setText("Enter your email and password.")
            return

        def operation():
            self.api_client.login(email, password)
            return self.api_client.list_organizations()

        self._run(operation, self._signed_in, self.login_status)

    def _signed_in(self, organizations):
        self.organization_combo.blockSignals(True)
        self.organization_combo.clear()
        for organization in organizations:
            label = organization.get("name", "Organization")
            self.organization_combo.addItem(label, organization)
        self.organization_combo.blockSignals(False)
        if not organizations:
            self.login_status.setText("Your account is not linked to an organization yet.")
            return
        self.pages.setCurrentIndex(1)
        self._load_organization(organizations[0])

    def _organization_changed(self, index):
        organization = self.organization_combo.itemData(index)
        if organization:
            self._load_organization(organization)

    def _refresh_organization(self):
        if self.organization:
            self._load_organization(self.organization)

    def _load_activity_history(self):
        if not self.organization:
            return
        self._run(
            lambda: self.api_client.list_my_activity_events(self.organization["id"]),
            self._show_activity_history,
            self.workspace_status,
        )

    def _show_activity_history(self, events):
        recent = events[:20]
        if not recent:
            self.activity_history_label.setText("No synced activity events yet.")
            return
        lines = []
        for event in recent:
            if event["event_type"] == "IDLE":
                description = f"Idle · {event['duration_seconds']} seconds"
            else:
                description = f"{event['application_id']} · {event['duration_seconds']} seconds"
            lines.append(f"{event['occurred_at']}: {description}")
        self.activity_history_label.setText("\n".join(lines))

    def _load_organization(self, organization):
        self.organization = organization
        organization_id = organization["id"]
        installation_id = self.settings.value("installation_id")
        if not installation_id:
            installation_id = str(uuid.uuid4())
            self.settings.setValue("installation_id", installation_id)

        def operation():
            devices = self.api_client.list_devices(organization_id)
            device = next((item for item in devices if item["installation_id"] == installation_id), None)
            if device is None:
                import platform
                device = self.api_client.register_device(
                    organization_id, installation_id, platform.node() or "WorkSphere desktop", current_platform_key()
                )
            session = self.api_client.get_current_work_session(organization_id)
            return device, session

        self.start_button.setEnabled(False)
        self._run(operation, self._organization_loaded, self.workspace_status)

    def _organization_loaded(self, result):
        self.device, self.current_session = result
        self._prepare_encrypted_queue()
        self._show_session()
        self.workspace_status.setText(
            "This device has been revoked. Contact an administrator to register a new installation."
            if self.device.get("is_revoked") else "Device is ready."
        )

    def _prepare_encrypted_queue(self):
        queue_path = os.path.join(os.path.expanduser("~"), ".worksphere", "event-queue", str(self.device["id"]))
        try:
            self.event_queue = EncryptedEventQueue(queue_path, str(self.device["id"]), KeyringSecretStore())
        except Exception as error:
            self.event_queue = None
            self.monitoring_checkbox.setEnabled(False)
            self.monitoring_status.setText(f"Monitoring unavailable: secure local storage could not be opened ({error}).")
        else:
            self.monitoring_checkbox.setEnabled(True)
            self.monitoring_status.setText("Monitoring paused until you opt in during an active work session.")

    def _monitoring_toggled(self, enabled):
        if enabled and self.current_session is None:
            self.monitoring_checkbox.setChecked(False)
            self.monitoring_status.setText("Start a work session before enabling activity metadata.")
            return
        if enabled and self.event_queue is None:
            self.monitoring_checkbox.setChecked(False)
            self.monitoring_status.setText("Monitoring unavailable because encrypted local storage is not ready.")
            return
        if enabled:
            self._last_sample_at = time.monotonic()
            self.monitoring_timer.start()
            self.monitoring_status.setText("Monitoring active: executable IDs and idle duration only; no window titles or input contents.")
        else:
            self.monitoring_timer.stop()
            self.monitoring_status.setText("Monitoring paused. No application metadata is being collected.")

    def _show_session(self):
        active = self.current_session is not None and self.current_session.get("ended_at") is None
        device_available = self.device is not None and not self.device.get("is_revoked", False)
        self.start_button.setEnabled(not active and device_available)
        self.stop_button.setEnabled(active)
        self.session_status.setText(
            f"Work session started at {self.current_session['started_at']}" if active else "No active work session"
        )
        if not active:
            self.monitoring_timer.stop()
            if self.monitoring_checkbox.isChecked():
                self.monitoring_status.setText("Monitoring paused because there is no active work session.")
        elif self.monitoring_checkbox.isChecked() and not self.monitoring_timer.isActive():
            self._last_sample_at = time.monotonic()
            self.monitoring_timer.start()

    def _capture_and_sync(self):
        if not self.monitoring_checkbox.isChecked() or not self.current_session or not self.event_queue:
            return
        snapshot = self.adapter.capture_snapshot()
        if snapshot is None:
            self.monitoring_status.setText("Monitoring unavailable: this OS adapter could not read metadata.")
            return
        now = time.monotonic()
        duration_seconds = max(1, min(86400, int(now - (self._last_sample_at or now))))
        self._last_sample_at = now
        event = build_activity_event(snapshot, self.current_session["id"], duration_seconds)
        try:
            self.event_queue.enqueue(event)
        except Exception as error:
            self.monitoring_status.setText(f"Monitoring paused because encrypted event storage failed ({error}).")
            self.monitoring_checkbox.setChecked(False)
            return

        organization_id, device_id = self.organization["id"], self.device["id"]

        def succeeded(result):
            self.sync_retry_attempt = 0
            self.monitoring_timer.setInterval(60_000)
            self.monitoring_status.setText(
                f"Monitoring active. Sync acknowledged {result.get('accepted_count', 0)} new event(s); pending events remain encrypted."
            )

        def failed(message):
            self.sync_retry_attempt += 1
            self.monitoring_timer.setInterval(retry_delay(self.sync_retry_attempt - 1) * 1000)
            self.monitoring_status.setText(
                f"Offline. Events remain encrypted and will retry in {self.monitoring_timer.interval() // 1000} seconds. {message}"
            )

        self._run(
            lambda: self.event_queue.sync_once(self.api_client, organization_id, device_id),
            succeeded,
            self.monitoring_status,
            failed=failed,
        )

    def _start_session(self):
        if not self.organization or not self.device:
            return
        self.start_button.setEnabled(False)
        self._run(
            lambda: self.api_client.start_work_session(self.organization["id"], self.device["id"]),
            self._session_started,
            self.workspace_status,
        )

    def _session_started(self, session):
        self.current_session = session
        self._show_session()
        self.workspace_status.setText("Work session started.")

    def _stop_session(self):
        if not self.organization or not self.current_session:
            return
        self.stop_button.setEnabled(False)
        self._run(
            lambda: self.api_client.stop_work_session(self.organization["id"], self.current_session["id"]),
            self._session_stopped,
            self.workspace_status,
        )

    def _session_stopped(self, session):
        self.current_session = None
        self._show_session()
        self.workspace_status.setText("Work session stopped.")

    def _sign_out(self):
        self.sign_out_button.setEnabled(False)
        self._run(self.api_client.logout, self._signed_out, self.workspace_status)

    def _signed_out(self, _result):
        self.sign_out_button.setEnabled(True)
        self.monitoring_timer.stop()
        self.monitoring_checkbox.setChecked(False)
        self.organization = self.device = self.current_session = None
        self.pages.setCurrentIndex(0)
        self.password_input.clear()
        self.login_status.setText("Signed out.")


def main():
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    app.setApplicationName("Innovative WorkSphere")
    window = WorkSphereWindow()
    window.show()
    return app.exec()
