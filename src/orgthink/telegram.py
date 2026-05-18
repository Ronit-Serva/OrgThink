from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class NormalizedTelegramMessage:
    update_id: int
    event_type: str
    message_id: int | None
    chat_id: str | None
    chat_type: str | None
    user_id: str | None
    username: str | None
    message_date: str | None
    captured_at: str
    raw_text: str
    normalized_text: str
    text_checksum: str


def _iso_utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _normalize_text(text: str) -> str:
    return " ".join(text.split())


def _message_payload(update: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    for event_type in ("message", "edited_message", "channel_post", "edited_channel_post"):
        if event_type in update:
            payload = update.get(event_type)
            if isinstance(payload, dict):
                return event_type, payload
    return "unsupported", None


def normalize_update(update: dict[str, Any], *, received_at: str | None = None) -> NormalizedTelegramMessage | None:
    event_type, message = _message_payload(update)
    if event_type == "unsupported" or message is None:
        return None

    raw_text = (message.get("text") or message.get("caption") or "").strip()
    if not raw_text:
        return None

    normalized_text = _normalize_text(raw_text)
    captured_at = received_at or _iso_utc_now()
    checksum = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

    chat = message.get("chat") or {}
    user = message.get("from") or {}
    message_timestamp = message.get("date")
    message_date = None
    if isinstance(message_timestamp, int):
        message_date = datetime.fromtimestamp(message_timestamp, tz=UTC).isoformat()

    update_id = update.get("update_id")
    if not isinstance(update_id, int):
        raise ValueError("Telegram update is missing a valid update_id")

    message_id = message.get("message_id")
    if message_id is not None and not isinstance(message_id, int):
        message_id = None

    return NormalizedTelegramMessage(
        update_id=update_id,
        event_type=event_type,
        message_id=message_id,
        chat_id=str(chat.get("id")) if chat.get("id") is not None else None,
        chat_type=chat.get("type"),
        user_id=str(user.get("id")) if user.get("id") is not None else None,
        username=user.get("username"),
        message_date=message_date,
        captured_at=captured_at,
        raw_text=raw_text,
        normalized_text=normalized_text,
        text_checksum=checksum,
    )

