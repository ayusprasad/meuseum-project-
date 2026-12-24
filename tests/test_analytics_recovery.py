"""Replay and migration checks use generated records and private temporary storage."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend.app import qa_logging as analytics


class AnalyticsRecovery(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.writer = analytics.QALogger(data_dir=directory, queue_size=1)
        self.connection = Mock()
        self.writer._apply_event = Mock()

    @staticmethod
    def event(key):
        return {"kind": "scan", "id": key, "record": {
            "artifact_id": "sample", "session_hash": "anonymous",
            "created_at": "2026-01-01 00:00:00", "source": "camera",
        }}

    def test_replay_precedes_later_spill_and_retries_after_database_outage(self):
        early, late = self.event("first"), self.event("second")
        self.writer._append_buffer(early)
        self.writer._apply_event.side_effect = ConnectionError
        with self.assertRaises(ConnectionError):
            self.writer._replay_buffer(self.connection)
        self.assertEqual(json.loads(self.writer.replay_path.read_bytes()), early)
        self.writer._append_buffer(late)
        self.writer._apply_event.reset_mock(side_effect=True)
        self.writer._replay_buffer(self.connection)
        self.writer._replay_buffer(self.connection)
        calls = self.writer._apply_event.call_args_list
        self.assertEqual([call.args[1] for call in calls], [early, late])
        self.assertFalse(self.writer.replay_path.exists())
        self.assertFalse(self.writer.buffer_path.exists())
        self.assertFalse(self.writer.snapshot()["buffered"])

    def test_replay_streams_corrupt_and_incomplete_lines_without_leaking_text(self):
        first, last = self.event("first"), self.event("last")
        invalid = b'{"private":"synthetic-secret"\xff\n{"kind":"unknown"}\n{"kind":"scan"'
        self.writer._append_buffer(first)
        with self.writer.buffer_path.open("ab") as file:
            file.write(invalid)
        self.writer._append_buffer(last)
        with (patch.object(Path, "read_text", side_effect=AssertionError("whole file read")),
              self.assertLogs("museum.qa_logging", level="WARNING") as logs):
            self.writer._replay_buffer(self.connection)
        self.assertNotIn("synthetic-secret", str(logs.output))
        calls = self.writer._apply_event.call_args_list
        self.assertEqual([call.args[1] for call in calls], [first, last])
        self.assertFalse(self.writer.replay_path.exists())
        (saved,) = self.writer.buffer_path.parent.glob("qa_buffer.quarantine-*")
        self.assertEqual(saved.read_bytes(), invalid + b"\n")
        self.assertEqual(saved.stat().st_mode & 0o077, 0)

    def test_failed_replay_keeps_all_bytes_for_retry(self):
        self.writer._append_buffer(self.event("one"))
        with self.writer.buffer_path.open("ab") as file:
            file.write(b'{"truncated":\n')
        self.writer._append_buffer(self.event("two"))
        before = self.writer.buffer_path.read_bytes()
        self.writer._apply_event.side_effect = [None, ConnectionError]
        with self.assertRaises(ConnectionError):
            self.writer._replay_buffer(self.connection)
        self.assertEqual(self.writer.replay_path.read_bytes(), before)
        self.assertFalse(list(self.writer.buffer_path.parent.glob("qa_buffer.quarantine-*")))
        self.writer._apply_event.reset_mock(side_effect=True)
        with self.assertLogs("museum.qa_logging", level="WARNING"):
            self.writer._replay_buffer(self.connection)
        self.assertEqual(self.writer._apply_event.call_count, 2)
        self.assertFalse(self.writer.replay_path.exists())

    def test_queue_overflow_preserves_event_and_redacts_contact_details(self):
        self.assertTrue(self.writer.enqueue_feedback("a", 1, "first"))
        self.assertTrue(self.writer.enqueue_feedback("b", -1, "Email a@example.org"))
        row = json.loads(self.writer.buffer_path.read_bytes())
        self.assertEqual(row["qa_id"], "b")
        self.assertIn("[redacted-email]", row["comment"])
        self.assertNotIn("a@example.org", row["comment"])
        self.assertEqual(self.writer.snapshot()["queued"], 1)
        self.assertTrue(self.writer.snapshot()["buffered"])
