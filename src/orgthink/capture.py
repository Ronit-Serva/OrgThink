from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from .db import Database
from .telegram import NormalizedTelegramMessage, normalize_update


logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


class CaptureService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def record_update(self, update: dict[str, Any]) -> dict[str, Any]:
        received_at = _now()

        normalized = normalize_update(update, received_at=received_at)
        update_id = update.get("update_id")
        if not isinstance(update_id, int):
            raise ValueError("Telegram update is missing a valid update_id")

        event_type = normalized.event_type if normalized else "unsupported"
        inserted = self.database.insert_telegram_update(
            update_id=update_id,
            event_type=event_type,
            payload=update,
            received_at=received_at,
        )
        if not inserted:
            existing = self.database.get_capture_by_update(update_id)
            return {
                "accepted": True,
                "duplicate": True,
                "capture_id": existing["capture_id"] if existing else None,
                "processing_state": existing["processing_state"] if existing else "recorded",
                "reason": "update_already_recorded",
            }

        if normalized is None:
            return {
                "accepted": True,
                "duplicate": False,
                "capture_id": None,
                "processing_state": "ignored",
                "reason": "unsupported_or_empty_message",
            }

        capture_id = self._store_capture(normalized, received_at)
        return {
            "accepted": True,
            "duplicate": False,
            "capture_id": capture_id,
            "processing_state": "received",
            "reason": "capture_recorded",
        }

    def _store_capture(self, normalized: NormalizedTelegramMessage, received_at: str) -> str:
        capture_id = str(uuid4())
        record = {
            "capture_id": capture_id,
            "update_id": normalized.update_id,
            "event_type": normalized.event_type,
            "telegram_message_id": normalized.message_id,
            "telegram_chat_id": normalized.chat_id,
            "telegram_user_id": normalized.user_id,
            "telegram_username": normalized.username,
            "telegram_chat_type": normalized.chat_type,
            "captured_at": normalized.captured_at,
            "message_date": normalized.message_date,
            "raw_text": normalized.raw_text,
            "normalized_text": normalized.normalized_text,
            "text_checksum": normalized.text_checksum,
            "processing_state": "received",
            "processing_error": None,
            "retry_count": 0,
            "last_attempt_at": None,
            "created_at": received_at,
            "updated_at": received_at,
        }
        self.database.insert_capture(record)
        self.database.append_capture_event(
            capture_id=capture_id,
            event_type="received",
            detail=asdict(normalized),
            created_at=received_at,
        )
        return capture_id

    def advance_capture(self, capture_id: str) -> None:
        attempt_time = _now()
        capture = self.database.get_capture(capture_id)
        if capture is None:
            raise KeyError(capture_id)
        if capture["processing_state"] == "ready_for_filing":
            return

        try:
            self.database.update_capture_state(
                capture_id=capture_id,
                state="normalizing",
                updated_at=attempt_time,
                error=None,
                last_attempt_at=attempt_time,
            )
            self.database.append_capture_event(
                capture_id=capture_id,
                event_type="normalizing",
                detail={"attempted_at": attempt_time},
                created_at=attempt_time,
            )

            ready_at = _now()
            self.database.update_capture_state(
                capture_id=capture_id,
                state="ready_for_filing",
                updated_at=ready_at,
                error=None,
                last_attempt_at=ready_at,
            )
            self.database.append_capture_event(
                capture_id=capture_id,
                event_type="ready_for_filing",
                detail={"ready_at": ready_at},
                created_at=ready_at,
            )
        except Exception as exc:
            failed_at = _now()
            logger.exception("Capture processing failed", extra={"capture_id": capture_id})
            self.database.update_capture_state(
                capture_id=capture_id,
                state="failed",
                updated_at=failed_at,
                error=str(exc),
                last_attempt_at=failed_at,
                increment_retry=True,
            )
            self.database.append_capture_event(
                capture_id=capture_id,
                event_type="failed",
                detail={"error": str(exc)},
                created_at=failed_at,
            )
            raise

    def retry_capture(self, capture_id: str) -> dict[str, Any]:
        capture = self.database.get_capture(capture_id)
        if capture is None:
            raise KeyError(capture_id)

        queued_at = _now()
        self.database.update_capture_state(
            capture_id=capture_id,
            state="received",
            updated_at=queued_at,
            error=None,
            last_attempt_at=queued_at,
            increment_retry=True,
        )
        self.database.append_capture_event(
            capture_id=capture_id,
            event_type="retry_requested",
            detail={"queued_at": queued_at},
            created_at=queued_at,
        )
        return self.database.get_capture(capture_id) or {}

