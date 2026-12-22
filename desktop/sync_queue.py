"""Authenticated encrypted queue for offline desktop activity batches."""
import json
import os
import tempfile
import threading
import uuid
from pathlib import Path

import keyring
from cryptography.fernet import Fernet, InvalidToken


SERVICE_NAME = "InnovativeWorkSphere.desktop-event-queue"
MAX_QUEUE_BYTES = 10 * 1024 * 1024
MAX_BATCH_SIZE = 100


class QueueIntegrityError(RuntimeError):
    """Queue ciphertext or its key is missing, corrupt, or cannot be opened."""


class SecretStoreUnavailable(RuntimeError):
    """An OS credential store is unavailable; queue writes are disabled safely."""


class KeyringSecretStore:
    def get_secret(self, service, account):
        try:
            return keyring.get_password(service, account)
        except Exception as error:
            raise SecretStoreUnavailable("The operating-system credential store is unavailable.") from error

    def set_secret(self, service, account, secret):
        try:
            keyring.set_password(service, account, secret)
        except Exception as error:
            raise SecretStoreUnavailable("The operating-system credential store is unavailable.") from error


def retry_delay(attempt, base=1, maximum=300):
    """Return capped exponential delay in seconds; first retry is one base interval."""
    return min(maximum, base * (2 ** min(max(0, attempt), 30)))


class EncryptedEventQueue:
    def __init__(self, directory, device_id, secret_store=None, max_bytes=MAX_QUEUE_BYTES):
        self.directory = Path(directory)
        self.device_id = str(device_id)
        self.path = self.directory / "events.enc"
        self.secret_store = secret_store or KeyringSecretStore()
        self.max_bytes = max_bytes
        self._lock = threading.RLock()
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            os.chmod(self.directory, 0o700)
        except OSError:
            pass
        key = self.secret_store.get_secret(SERVICE_NAME, self.device_id)
        if key is None:
            if self.path.exists():
                raise QueueIntegrityError("Encrypted event queue exists but its credential-store key is missing.")
            key = Fernet.generate_key().decode("ascii")
            self.secret_store.set_secret(SERVICE_NAME, self.device_id, key)
            if self.secret_store.get_secret(SERVICE_NAME, self.device_id) != key:
                raise SecretStoreUnavailable("The OS credential store did not retain the queue key.")
        try:
            self._fernet = Fernet(key.encode("ascii"))
        except (ValueError, TypeError) as error:
            raise QueueIntegrityError("Encrypted event queue key is invalid.") from error

    def _read_unlocked(self):
        if not self.path.exists():
            return []
        try:
            encrypted = self.path.read_bytes()
            payload = self._fernet.decrypt(encrypted)
            events = json.loads(payload.decode("utf-8"))
            if not isinstance(events, list) or not all(isinstance(event, dict) for event in events):
                raise ValueError("Queue payload is not an event list.")
            return events
        except (InvalidToken, UnicodeDecodeError, json.JSONDecodeError, ValueError, OSError) as error:
            raise QueueIntegrityError("Encrypted event queue cannot be verified; data was retained for recovery.") from error

    def _write_unlocked(self, events):
        encrypted = self._fernet.encrypt(json.dumps(events, separators=(",", ":")).encode("utf-8"))
        if len(encrypted) > self.max_bytes:
            raise QueueIntegrityError("Encrypted event queue reached its configured size limit.")
        file_descriptor, temporary_path = tempfile.mkstemp(prefix=".events-", dir=self.directory)
        try:
            try:
                os.fchmod(file_descriptor, 0o600)
            except (AttributeError, OSError):
                pass
            with os.fdopen(file_descriptor, "wb") as stream:
                stream.write(encrypted)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)

    @staticmethod
    def _validate_event(event):
        allowed = {"event_id", "session_id", "event_type", "application_id", "category", "duration_seconds", "occurred_at"}
        if not isinstance(event, dict) or set(event) - allowed:
            raise ValueError("Event includes unsupported fields.")
        uuid.UUID(str(event["event_id"]))
        uuid.UUID(str(event["session_id"]))
        if event["event_type"] == "APP_USAGE":
            if not event.get("application_id") or not event.get("category"):
                raise ValueError("Application events require an executable ID and category.")
        elif event["event_type"] == "IDLE":
            if "application_id" in event or "category" in event:
                raise ValueError("Idle events cannot include application metadata.")
        else:
            raise ValueError("Unsupported event type.")
        if not isinstance(event.get("duration_seconds"), int) or not 1 <= event["duration_seconds"] <= 86400:
            raise ValueError("Event duration is outside the supported range.")
        if not isinstance(event.get("occurred_at"), str) or not event["occurred_at"].endswith("Z"):
            raise ValueError("Event timestamp must be an ISO UTC string ending in Z.")

    def enqueue(self, event):
        self._validate_event(event)
        with self._lock:
            events = self._read_unlocked()
            if any(existing["event_id"] == event["event_id"] for existing in events):
                return False
            events.append(event)
            self._write_unlocked(events)
            return True

    def read_batch(self, limit=MAX_BATCH_SIZE):
        if not 1 <= limit <= MAX_BATCH_SIZE:
            raise ValueError("Batch size must be between 1 and 100.")
        with self._lock:
            return self._read_unlocked()[:limit]

    def acknowledge(self, event_ids):
        acknowledged = {str(event_id) for event_id in event_ids}
        with self._lock:
            events = self._read_unlocked()
            remaining = [event for event in events if event["event_id"] not in acknowledged]
            if len(remaining) != len(events):
                self._write_unlocked(remaining)

    def sync_once(self, api_client, organization_id, device_id, batch_size=MAX_BATCH_SIZE):
        events = self.read_batch(batch_size)
        if not events:
            return {"accepted_count": 0, "duplicate_count": 0, "acknowledged_event_ids": []}
        session_id = events[0]["session_id"]
        session_events = [event for event in events if event["session_id"] == session_id]
        payload_events = [{key: value for key, value in event.items() if key != "session_id"} for event in session_events]
        result = api_client.sync_activity_events(organization_id, device_id, session_id, payload_events)
        sent_ids = {event["event_id"] for event in session_events}
        acknowledged = set(map(str, result.get("acknowledged_event_ids", []))) & sent_ids
        self.acknowledge(acknowledged)
        return result
