from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS telegram_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    update_id INTEGER NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    received_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS captures (
    capture_id TEXT PRIMARY KEY,
    update_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    telegram_message_id INTEGER,
    telegram_chat_id TEXT,
    telegram_user_id TEXT,
    telegram_username TEXT,
    telegram_chat_type TEXT,
    captured_at TEXT NOT NULL,
    message_date TEXT,
    raw_text TEXT NOT NULL,
    normalized_text TEXT NOT NULL,
    text_checksum TEXT NOT NULL,
    processing_state TEXT NOT NULL,
    processing_error TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(update_id, telegram_message_id)
);

CREATE TABLE IF NOT EXISTS capture_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    capture_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (capture_id) REFERENCES captures (capture_id)
);
"""


class Database:
    def __init__(self, sqlite_path: Path) -> None:
        self.sqlite_path = Path(sqlite_path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.sqlite_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    def insert_telegram_update(
        self,
        *,
        update_id: int,
        event_type: str,
        payload: dict[str, Any],
        received_at: str,
    ) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO telegram_updates (update_id, event_type, payload_json, received_at)
                VALUES (?, ?, ?, ?)
                """,
                (update_id, event_type, json.dumps(payload, sort_keys=True), received_at),
            )
            return cursor.rowcount > 0

    def get_capture_by_update(self, update_id: int) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM captures WHERE update_id = ?",
                (update_id,),
            ).fetchone()
        return dict(row) if row else None

    def insert_capture(self, record: dict[str, Any]) -> None:
        columns = ", ".join(record.keys())
        placeholders = ", ".join("?" for _ in record)
        values = tuple(record.values())
        with self.connect() as connection:
            connection.execute(
                f"INSERT INTO captures ({columns}) VALUES ({placeholders})",
                values,
            )

    def append_capture_event(
        self,
        *,
        capture_id: str,
        event_type: str,
        detail: dict[str, Any],
        created_at: str,
    ) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO capture_events (capture_id, event_type, detail_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (capture_id, event_type, json.dumps(detail, sort_keys=True), created_at),
            )

    def update_capture_state(
        self,
        *,
        capture_id: str,
        state: str,
        updated_at: str,
        error: str | None = None,
        last_attempt_at: str | None = None,
        increment_retry: bool = False,
    ) -> None:
        with self.connect() as connection:
            if increment_retry:
                connection.execute(
                    """
                    UPDATE captures
                    SET processing_state = ?,
                        processing_error = ?,
                        retry_count = retry_count + 1,
                        last_attempt_at = ?,
                        updated_at = ?
                    WHERE capture_id = ?
                    """,
                    (state, error, last_attempt_at, updated_at, capture_id),
                )
            else:
                connection.execute(
                    """
                    UPDATE captures
                    SET processing_state = ?,
                        processing_error = ?,
                        last_attempt_at = COALESCE(?, last_attempt_at),
                        updated_at = ?
                    WHERE capture_id = ?
                    """,
                    (state, error, last_attempt_at, updated_at, capture_id),
                )

    def get_capture(self, capture_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            capture = connection.execute(
                "SELECT * FROM captures WHERE capture_id = ?",
                (capture_id,),
            ).fetchone()
            if capture is None:
                return None
            events = connection.execute(
                """
                SELECT event_type, detail_json, created_at
                FROM capture_events
                WHERE capture_id = ?
                ORDER BY id ASC
                """,
                (capture_id,),
            ).fetchall()

        data = dict(capture)
        data["events"] = [
            {
                "event_type": row["event_type"],
                "detail": json.loads(row["detail_json"]),
                "created_at": row["created_at"],
            }
            for row in events
        ]
        return data

