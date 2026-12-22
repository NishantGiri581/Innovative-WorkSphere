import tempfile
import unittest
from pathlib import Path

from desktop.sync_queue import EncryptedEventQueue, QueueIntegrityError, retry_delay


class MemorySecretStore:
    def __init__(self):
        self.values = {}

    def get_secret(self, service, account):
        return self.values.get((service, account))

    def set_secret(self, service, account, secret):
        self.values[(service, account)] = secret


class FakeApi:
    def __init__(self, fail=False):
        self.fail = fail
        self.batches = []

    def sync_activity_events(self, organization_id, device_id, session_id, events):
        self.batches.append((organization_id, device_id, session_id, events))
        if self.fail:
            raise RuntimeError("offline")
        return {"acknowledged_event_ids": [event["event_id"] for event in events]}


class EncryptedEventQueueTests(unittest.TestCase):
    def make_event(self, event_id="00000000-0000-0000-0000-000000000001"):
        return {
            "event_id": event_id, "session_id": "00000000-0000-0000-0000-000000000002",
            "event_type": "APP_USAGE", "application_id": "code",
            "category": "DEVELOPMENT", "duration_seconds": 90,
            "occurred_at": "2026-12-22T09:00:00Z",
        }

    def test_queue_encrypts_records_and_reopens_with_credential_store_key(self):
        with tempfile.TemporaryDirectory() as directory:
            secrets = MemorySecretStore()
            queue = EncryptedEventQueue(directory, "device-1", secrets)
            queue.enqueue(self.make_event())

            encrypted = (Path(directory) / "events.enc").read_bytes()
            reopened = EncryptedEventQueue(directory, "device-1", secrets)

            self.assertNotIn(b"code", encrypted)
            self.assertEqual(reopened.read_batch(), [self.make_event()])

    def test_acknowledged_events_are_removed_but_failed_sync_retains_them(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EncryptedEventQueue(directory, "device-1", MemorySecretStore())
            queue.enqueue(self.make_event())
            offline = FakeApi(fail=True)
            with self.assertRaisesRegex(RuntimeError, "offline"):
                queue.sync_once(offline, "org-1", "device-1")
            self.assertEqual(len(queue.read_batch()), 1)

            response = queue.sync_once(FakeApi(), "org-1", "device-1")

            self.assertEqual(response["acknowledged_event_ids"], [self.make_event()["event_id"]])
            self.assertEqual(queue.read_batch(), [])

    def test_tampered_ciphertext_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EncryptedEventQueue(directory, "device-1", MemorySecretStore())
            queue.enqueue(self.make_event())
            path = Path(directory) / "events.enc"
            path.write_bytes(path.read_bytes()[:-4] + b"bad!")

            with self.assertRaises(QueueIntegrityError):
                queue.read_batch()

    def test_missing_credential_store_key_does_not_create_a_replacement_key(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EncryptedEventQueue(directory, "device-1", MemorySecretStore())
            queue.enqueue(self.make_event())

            with self.assertRaises(QueueIntegrityError):
                EncryptedEventQueue(directory, "device-1", MemorySecretStore())

    def test_duplicate_local_event_is_not_enqueued_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EncryptedEventQueue(directory, "device-1", MemorySecretStore())
            self.assertTrue(queue.enqueue(self.make_event()))
            self.assertFalse(queue.enqueue(self.make_event()))
            self.assertEqual(len(queue.read_batch()), 1)

    def test_sync_groups_queued_events_by_their_original_work_session(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EncryptedEventQueue(directory, "device-1", MemorySecretStore())
            first = self.make_event()
            second = self.make_event("00000000-0000-0000-0000-000000000004")
            second["session_id"] = "00000000-0000-0000-0000-000000000005"
            queue.enqueue(first)
            queue.enqueue(second)
            api = FakeApi()

            queue.sync_once(api, "org-1", "device-1")
            queue.sync_once(api, "org-1", "device-1")

            self.assertEqual(api.batches[0][2], first["session_id"])
            self.assertEqual(api.batches[1][2], second["session_id"])
            self.assertEqual(queue.read_batch(), [])

    def test_retry_delay_grows_exponentially_and_caps(self):
        self.assertEqual([retry_delay(i) for i in range(4)], [1, 2, 4, 8])
        self.assertEqual(retry_delay(20), 300)


if __name__ == "__main__":
    unittest.main()
