from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
import sys
from dataclasses import replace
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fastapi.testclient import TestClient

from orgthink.capture import CaptureService
from orgthink.config import Settings
from orgthink.db import Database
from orgthink.drive import InMemoryDriveClient
from orgthink.filing import FilingService
from orgthink.main import create_app
from orgthink.telegram import normalize_update


class StubTelegramFetcher:
    def __init__(self, updates: list[dict[str, Any]]) -> None:
        self._updates = updates
        self.calls: list[int | None] = []

    async def fetch_updates(self, offset: int | None) -> list[dict[str, Any]]:
        self.calls.append(offset)
        if not self._updates:
            return []
        updates = self._updates
        self._updates = []
        return updates


class FailingDriveClient:
    mode = "failing"

    def __init__(self) -> None:
        self.calls = 0

    def ensure_folder(self, *, name: str, parent_id: str) -> str:
        self.calls += 1
        raise RuntimeError("forced sync failure")

    def upsert_file(
        self,
        *,
        name: str,
        parent_id: str,
        content: str,
        existing_file_id: str | None = None,
    ) -> str:
        self.calls += 1
        raise RuntimeError("forced sync failure")


class CapturePipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = Path(self.temp_dir.name) / "orgthink.db"
        self.database = Database(self.db_path)
        self.database.initialize()
        self.service = CaptureService(self.database)
        self.drive_client = InMemoryDriveClient()
        self.settings = replace(
            Settings.load(),
            sqlite_path=self.db_path,
            data_dir=Path(self.temp_dir.name),
            tmp_dir=Path(self.temp_dir.name) / "tmp",
            log_dir=Path(self.temp_dir.name) / "logs",
            telegram_bot_token="test-token",
            google_drive_folder_id="root-folder",
        )
        self.filing_service = FilingService(
            database=self.database,
            settings=self.settings,
            drive_client=self.drive_client,
        )

    def test_normalize_update_preserves_raw_and_compacts_whitespace(self) -> None:
        normalized = normalize_update(
            {
                "update_id": 1,
                "message": {
                    "message_id": 22,
                    "date": 1_716_000_000,
                    "text": "A   messy\nthought ",
                    "chat": {"id": 99, "type": "private"},
                    "from": {"id": 44, "username": "user"},
                },
            },
            received_at="2026-05-13T12:00:00+00:00",
        )

        self.assertIsNotNone(normalized)
        assert normalized is not None
        self.assertEqual(normalized.raw_text, "A   messy\nthought")
        self.assertEqual(normalized.normalized_text, "A messy thought")
        self.assertEqual(normalized.chat_id, "99")
        self.assertEqual(normalized.user_id, "44")

    def test_record_update_is_idempotent_for_duplicate_updates(self) -> None:
        update = {
            "update_id": 2,
            "message": {
                "message_id": 33,
                "date": 1_716_000_100,
                "text": "Remember the constraint before optimizing",
                "chat": {"id": 100, "type": "private"},
                "from": {"id": 55, "username": "owner"},
            },
        }

        first = self.service.record_update(update)
        second = self.service.record_update(update)

        self.assertTrue(first["accepted"])
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["capture_id"], second["capture_id"])

    def test_capture_advances_to_ready_for_filing(self) -> None:
        result = self.service.record_update(
            {
                "update_id": 3,
                "message": {
                    "message_id": 44,
                    "date": 1_716_000_200,
                    "text": "Find the common thread across these project decisions",
                    "chat": {"id": 101, "type": "private"},
                    "from": {"id": 56, "username": "owner"},
                },
            }
        )

        capture_id = result["capture_id"]
        assert capture_id is not None
        self.service.advance_capture(capture_id)

        capture = self.database.get_capture(capture_id)
        assert capture is not None
        self.assertEqual(capture["processing_state"], "ready_for_filing")
        self.assertEqual(
            [event["event_type"] for event in capture["events"]],
            ["received", "normalizing", "ready_for_filing"],
        )

    def test_polling_worker_and_capture_lookup_flow(self) -> None:
        fetcher = StubTelegramFetcher(
            [
                {
                    "update_id": 4,
                    "message": {
                        "message_id": 45,
                        "date": 1_716_000_300,
                        "text": "Turn this repeated observation into a principle later",
                        "chat": {"id": 102, "type": "private"},
                        "from": {"id": 57, "username": "owner"},
                    },
                }
            ]
        )
        app = create_app(
            self.settings,
            polling_fetcher=fetcher,
            drive_client=self.drive_client,
            start_polling=False,
        )

        with TestClient(app) as client:
            worker = client.app.state.polling_worker
            result = asyncio.run(worker.poll_once())
            self.assertEqual(result, 1)

            health = client.get("/health")
            self.assertEqual(health.status_code, 200)
            health_payload = health.json()
            self.assertIn("telegram_polling", health_payload)

            capture = self.database.get_capture_by_update(4)
            self.assertIsNotNone(capture)
            capture_id = capture["capture_id"]

            lookup = client.get(f"/captures/{capture_id}")
            self.assertEqual(lookup.status_code, 200)
            capture = lookup.json()
            self.assertEqual(capture["processing_state"], "synced")
            self.assertEqual(capture["raw_text"], "Turn this repeated observation into a principle later")

            pending = client.get("/filing/pending")
            self.assertEqual(pending.status_code, 200)
            self.assertEqual(pending.json()["count"], 0)

    def test_filing_creates_note_and_wiki_files(self) -> None:
        result = self.service.record_update(
            {
                "update_id": 5,
                "message": {
                    "message_id": 46,
                    "date": 1_716_000_400,
                    "text": "Document the deployment rollback checklist for small releases",
                    "chat": {"id": 103, "type": "private"},
                    "from": {"id": 58, "username": "owner"},
                },
            }
        )

        capture_id = result["capture_id"]
        assert capture_id is not None
        self.service.advance_capture(capture_id)
        capture = self.filing_service.process_capture(capture_id)

        self.assertEqual(capture["processing_state"], "synced")
        notes = self.database.list_notes()
        self.assertEqual(len(notes), 1)
        note = notes[0]
        entries = self.database.list_note_entries(note["note_id"])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["raw_text"], "Document the deployment rollback checklist for small releases")

        index_file = self.database.get_wiki_file("index.md")
        log_file = self.database.get_wiki_file("log.md")
        assert index_file is not None
        assert log_file is not None
        self.assertIn(note["title"], index_file["content"])
        self.assertIn(capture_id, log_file["content"])

    def test_related_follow_up_appends_to_existing_note(self) -> None:
        first = self.service.record_update(
            {
                "update_id": 6,
                "message": {
                    "message_id": 47,
                    "date": 1_716_000_500,
                    "text": "Create a release checklist for small production pushes",
                    "chat": {"id": 104, "type": "private"},
                    "from": {"id": 59, "username": "owner"},
                },
            }
        )
        second = self.service.record_update(
            {
                "update_id": 7,
                "message": {
                    "message_id": 48,
                    "date": 1_716_000_600,
                    "text": "Add rollback steps to the release checklist for production pushes",
                    "chat": {"id": 104, "type": "private"},
                    "from": {"id": 59, "username": "owner"},
                },
            }
        )

        for result in (first, second):
            capture_id = result["capture_id"]
            assert capture_id is not None
            self.service.advance_capture(capture_id)
            self.filing_service.process_capture(capture_id)

        notes = self.database.list_notes()
        self.assertEqual(len(notes), 1)
        entries = self.database.list_note_entries(notes[0]["note_id"])
        self.assertEqual(len(entries), 2)

    def test_sync_failure_is_visible_and_retry_is_idempotent(self) -> None:
        failing_filing_service = FilingService(
            database=self.database,
            settings=self.settings,
            drive_client=FailingDriveClient(),
        )
        result = self.service.record_update(
            {
                "update_id": 8,
                "message": {
                    "message_id": 49,
                    "date": 1_716_000_700,
                    "text": "Track the incident follow-up items from this outage",
                    "chat": {"id": 105, "type": "private"},
                    "from": {"id": 60, "username": "owner"},
                },
            }
        )

        capture_id = result["capture_id"]
        assert capture_id is not None
        self.service.advance_capture(capture_id)
        with self.assertRaises(RuntimeError):
            failing_filing_service.process_capture(capture_id)

        failed = self.database.get_capture(capture_id)
        assert failed is not None
        self.assertEqual(failed["processing_state"], "filing_failed")
        self.assertEqual(len(self.database.list_notes()), 1)
        note = self.database.list_notes()[0]
        self.assertEqual(len(self.database.list_note_entries(note["note_id"])), 1)

        retried = self.filing_service.process_capture(capture_id)
        self.assertEqual(retried["processing_state"], "synced")
        self.assertEqual(len(self.database.list_note_entries(note["note_id"])), 1)


if __name__ == "__main__":
    unittest.main()
