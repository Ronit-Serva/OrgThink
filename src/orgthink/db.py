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

CREATE TABLE IF NOT EXISTS notes (
    note_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    theme_folder TEXT NOT NULL,
    drive_file_id TEXT,
    drive_parent_folder_id TEXT,
    note_type TEXT NOT NULL DEFAULT 'topic',
    status TEXT NOT NULL,
    summary TEXT,
    themes_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS note_entries (
    entry_id TEXT PRIMARY KEY,
    note_id TEXT NOT NULL,
    capture_id TEXT NOT NULL UNIQUE,
    raw_text TEXT NOT NULL,
    normalized_text TEXT NOT NULL,
    summary TEXT,
    themes_json TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    filed_at TEXT NOT NULL,
    confidence REAL NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (note_id) REFERENCES notes (note_id),
    FOREIGN KEY (capture_id) REFERENCES captures (capture_id)
);

CREATE TABLE IF NOT EXISTS note_sync_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id TEXT,
    wiki_file_name TEXT,
    action_type TEXT NOT NULL,
    status TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (note_id) REFERENCES notes (note_id)
);

CREATE TABLE IF NOT EXISTS wiki_files (
    file_name TEXT PRIMARY KEY,
    file_type TEXT NOT NULL,
    content TEXT NOT NULL,
    drive_file_id TEXT,
    drive_parent_folder_id TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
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

    def list_captures_by_state(self, state: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM captures
                WHERE processing_state = ?
                ORDER BY created_at ASC
                """,
                (state,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_failed_captures(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM captures
                WHERE processing_state = 'filing_failed' OR processing_state = 'failed'
                ORDER BY updated_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_capture_state_counts(self) -> dict[str, int]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT processing_state, COUNT(*) AS count
                FROM captures
                GROUP BY processing_state
                """
            ).fetchall()
        return {row["processing_state"]: row["count"] for row in rows}

    def create_note(self, record: dict[str, Any]) -> None:
        columns = ", ".join(record.keys())
        placeholders = ", ".join("?" for _ in record)
        with self.connect() as connection:
            connection.execute(
                f"INSERT INTO notes ({columns}) VALUES ({placeholders})",
                tuple(record.values()),
            )

    def update_note(self, note_id: str, updates: dict[str, Any]) -> None:
        if not updates:
            return
        assignments = ", ".join(f"{column} = ?" for column in updates)
        values = tuple(updates.values()) + (note_id,)
        with self.connect() as connection:
            connection.execute(
                f"UPDATE notes SET {assignments} WHERE note_id = ?",
                values,
            )

    def get_note(self, note_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM notes WHERE note_id = ?",
                (note_id,),
            ).fetchone()
        return self._decode_note_row(row)

    def list_notes(self, *, note_type: str = "topic") -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM notes
                WHERE note_type = ?
                ORDER BY updated_at DESC, title COLLATE NOCASE ASC
                """,
                (note_type,),
            ).fetchall()
        return [self._decode_note_row(row) for row in rows if row is not None]

    def get_note_for_capture(self, capture_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT n.*
                FROM notes AS n
                JOIN note_entries AS e ON e.note_id = n.note_id
                WHERE e.capture_id = ?
                """,
                (capture_id,),
            ).fetchone()
        return self._decode_note_row(row)

    def insert_note_entry(self, record: dict[str, Any]) -> bool:
        columns = ", ".join(record.keys())
        placeholders = ", ".join("?" for _ in record)
        with self.connect() as connection:
            cursor = connection.execute(
                f"INSERT OR IGNORE INTO note_entries ({columns}) VALUES ({placeholders})",
                tuple(record.values()),
            )
            return cursor.rowcount > 0

    def list_note_entries(self, note_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM note_entries
                WHERE note_id = ?
                ORDER BY captured_at ASC, entry_id ASC
                """,
                (note_id,),
            ).fetchall()
        return [self._decode_note_entry_row(row) for row in rows]

    def get_note_entry_by_capture(self, capture_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM note_entries WHERE capture_id = ?",
                (capture_id,),
            ).fetchone()
        return self._decode_note_entry_row(row)

    def count_note_entries(self, note_id: str) -> int:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM note_entries WHERE note_id = ?",
                (note_id,),
            ).fetchone()
        return int(row["count"]) if row is not None else 0

    def upsert_wiki_file(self, record: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO wiki_files (
                    file_name, file_type, content, drive_file_id, drive_parent_folder_id, status, created_at, updated_at
                )
                VALUES (:file_name, :file_type, :content, :drive_file_id, :drive_parent_folder_id, :status, :created_at, :updated_at)
                ON CONFLICT(file_name) DO UPDATE SET
                    file_type = excluded.file_type,
                    content = excluded.content,
                    drive_file_id = excluded.drive_file_id,
                    drive_parent_folder_id = excluded.drive_parent_folder_id,
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                record,
            )

    def get_wiki_file(self, file_name: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM wiki_files WHERE file_name = ?",
                (file_name,),
            ).fetchone()
        return dict(row) if row else None

    def list_wiki_files(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM wiki_files ORDER BY file_name ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def record_sync_event(
        self,
        *,
        note_id: str | None,
        wiki_file_name: str | None,
        action_type: str,
        status: str,
        detail: dict[str, Any],
        created_at: str,
        error: str | None = None,
    ) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO note_sync_events (
                    note_id, wiki_file_name, action_type, status, detail_json, error, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    note_id,
                    wiki_file_name,
                    action_type,
                    status,
                    json.dumps(detail, sort_keys=True),
                    error,
                    created_at,
                ),
            )

    def list_note_sync_events(
        self,
        *,
        note_id: str | None = None,
        wiki_file_name: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if note_id is not None:
            clauses.append("note_id = ?")
            params.append(note_id)
        if wiki_file_name is not None:
            clauses.append("wiki_file_name = ?")
            params.append(wiki_file_name)

        query = """
            SELECT note_id, wiki_file_name, action_type, status, detail_json, error, created_at
            FROM note_sync_events
        """
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY id ASC"

        with self.connect() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()

        return [
            {
                "note_id": row["note_id"],
                "wiki_file_name": row["wiki_file_name"],
                "action_type": row["action_type"],
                "status": row["status"],
                "detail": json.loads(row["detail_json"]),
                "error": row["error"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def _decode_note_row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        data = dict(row)
        data["themes"] = json.loads(data.pop("themes_json"))
        return data

    def _decode_note_entry_row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        data = dict(row)
        data["themes"] = json.loads(data.pop("themes_json"))
        data["tags"] = json.loads(data.pop("tags_json"))
        return data
