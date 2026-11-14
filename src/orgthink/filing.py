from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from .config import Settings
from .db import Database
from .drive import DriveClient
from .markdown import append_log_entry, render_index, render_topic_note, slugify


logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _unique_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    stop_words = {
        "the",
        "and",
        "for",
        "with",
        "this",
        "that",
        "into",
        "from",
        "have",
        "when",
        "what",
        "your",
        "about",
        "later",
        "then",
        "just",
        "there",
        "they",
        "them",
    }
    return [token for token in tokens if len(token) > 2 and token not in stop_words]


def _extract_themes(text: str) -> list[str]:
    tokens = _tokenize(text)
    if not tokens:
        return ["general"]
    return _unique_preserve_order(tokens[:3])


def _summary(text: str) -> str:
    compact = " ".join(text.split())
    if len(compact) <= 120:
        return compact
    return compact[:117].rstrip() + "..."


def _title_from_text(text: str) -> str:
    tokens = _tokenize(text)[:6]
    if not tokens:
        return "General Note"
    return " ".join(token.capitalize() for token in tokens)


@dataclass(frozen=True)
class FilingDecision:
    decision_type: str
    proposed_title: str
    themes: list[str]
    tags: list[str]
    summary: str
    confidence: float
    rationale: str
    candidate_note_ids: list[str]
    selected_note_id: str | None


class FilingDecisionEngine(Protocol):
    def decide(self, capture: dict[str, object], candidates: list[dict[str, object]]) -> FilingDecision:
        ...


class HeuristicFilingDecisionEngine:
    def decide(self, capture: dict[str, object], candidates: list[dict[str, object]]) -> FilingDecision:
        normalized_text = str(capture["normalized_text"])
        capture_tokens = set(_tokenize(normalized_text))
        proposed_title = _title_from_text(str(capture["raw_text"]))
        themes = _extract_themes(normalized_text)
        tags = themes[:]
        summary = _summary(str(capture["raw_text"]))

        best_candidate: dict[str, object] | None = None
        best_score = 0.0
        candidate_note_ids: list[str] = []
        for candidate in candidates:
            candidate_note_ids.append(str(candidate["note_id"]))
            candidate_tokens = set(_tokenize(str(candidate.get("title", ""))))
            candidate_tokens.update(_tokenize(str(candidate.get("summary", ""))))
            for theme in candidate.get("themes", []):
                candidate_tokens.update(_tokenize(str(theme)))
            overlap = capture_tokens & candidate_tokens
            score = len(overlap) / max(len(capture_tokens) or 1, 1)
            if score > best_score:
                best_score = score
                best_candidate = candidate

        if best_candidate is not None and best_score >= 0.45:
            return FilingDecision(
                decision_type="append_to_note",
                proposed_title=str(best_candidate["title"]),
                themes=_unique_preserve_order(list(best_candidate.get("themes", [])) + themes),
                tags=tags,
                summary=summary,
                confidence=round(min(0.95, 0.55 + best_score), 2),
                rationale="Strong token overlap with an existing topic note.",
                candidate_note_ids=candidate_note_ids,
                selected_note_id=str(best_candidate["note_id"]),
            )

        confidence = 0.62 if candidates else 0.82
        rationale = (
            "No existing note crossed the append threshold, so the filing stayed conservative."
            if candidates
            else "This is the first note in the local registry."
        )
        return FilingDecision(
            decision_type="create_note",
            proposed_title=proposed_title,
            themes=themes,
            tags=tags,
            summary=summary,
            confidence=confidence,
            rationale=rationale,
            candidate_note_ids=candidate_note_ids,
            selected_note_id=None,
        )


class FilingService:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        drive_client: DriveClient,
        decision_engine: FilingDecisionEngine | None = None,
    ) -> None:
        self.database = database
        self.settings = settings
        self.drive_client = drive_client
        self.decision_engine = decision_engine or HeuristicFilingDecisionEngine()

    def process_capture(self, capture_id: str) -> dict[str, object]:
        capture = self.database.get_capture(capture_id)
        if capture is None:
            raise KeyError(capture_id)
        if capture["processing_state"] in ("synced", "stored_locally"):
            return capture

        existing_entry = self.database.get_note_entry_by_capture(capture_id)
        if existing_entry is not None:
            note = self.database.get_note(str(existing_entry["note_id"]))
            if note is None:
                raise RuntimeError(f"Missing note for existing entry {existing_entry['entry_id']}")
            return self._sync_existing_filing(capture, note, existing_entry)

        started_at = _now()
        self.database.update_capture_state(
            capture_id=capture_id,
            state="filing",
            updated_at=started_at,
            error=None,
            last_attempt_at=started_at,
        )
        self.database.append_capture_event(
            capture_id=capture_id,
            event_type="filing_started",
            detail={"started_at": started_at},
            created_at=started_at,
        )

        candidates = self.database.list_notes()
        decision = self.decision_engine.decide(capture, candidates)
        self.database.append_capture_event(
            capture_id=capture_id,
            event_type="filing_decided",
            detail=asdict(decision),
            created_at=_now(),
        )

        note = self._resolve_note(capture, decision)
        entry = self._persist_entry(capture, note, decision)
        self.database.update_capture_state(
            capture_id=capture_id,
            state="filed",
            updated_at=entry["filed_at"],
            error=None,
            last_attempt_at=entry["filed_at"],
        )
        self.database.append_capture_event(
            capture_id=capture_id,
            event_type="note_created" if decision.decision_type == "create_note" else "note_appended",
            detail={
                "note_id": note["note_id"],
                "entry_id": entry["entry_id"],
                "decision_type": decision.decision_type,
            },
            created_at=entry["filed_at"],
        )
        return self._sync_existing_filing(capture, note, entry)

    def process_pending(self) -> list[str]:
        processed: list[str] = []
        pending = self.database.list_captures_by_state("ready_for_filing")
        pending.extend(self.database.list_captures_by_state("filing_failed"))
        for capture in pending:
            self.process_capture(str(capture["capture_id"]))
            processed.append(str(capture["capture_id"]))
        return processed

    def inspect_note(self, note_id: str) -> dict[str, object] | None:
        note = self.database.get_note(note_id)
        if note is None:
            return None
        entries = self.database.list_note_entries(note_id)
        rendered = render_topic_note(note, entries)
        return {
            "note": note,
            "entries": entries,
            "markdown": rendered,
            "sync_events": self.database.list_note_sync_events(note_id=note_id),
        }

    def _resolve_note(self, capture: dict[str, object], decision: FilingDecision) -> dict[str, object]:
        if decision.decision_type == "append_to_note":
            selected_note_id = decision.selected_note_id
            if not selected_note_id:
                raise RuntimeError("Append decision missing selected_note_id")
            note = self.database.get_note(selected_note_id)
            if note is None:
                raise RuntimeError(f"Selected note {selected_note_id} does not exist")
            updated_at = _now()
            merged_themes = _unique_preserve_order(list(note["themes"]) + decision.themes)
            self.database.update_note(
                selected_note_id,
                {
                    "summary": decision.summary,
                    "themes_json": json.dumps(merged_themes, sort_keys=True),
                    "updated_at": updated_at,
                    "status": "filed",
                    "theme_folder": merged_themes[0] if merged_themes else "general",
                },
            )
            refreshed = self.database.get_note(selected_note_id)
            if refreshed is None:
                raise RuntimeError(f"Updated note {selected_note_id} could not be reloaded")
            return refreshed

        created_at = _now()
        title = decision.proposed_title
        slug_base = slugify(title)
        slug = slug_base
        index = 2
        existing_slugs = {str(note["slug"]) for note in self.database.list_notes()}
        while slug in existing_slugs:
            slug = f"{slug_base}-{index}"
            index += 1
        note = {
            "note_id": str(uuid4()),
            "title": title,
            "slug": slug,
            "theme_folder": decision.themes[0] if decision.themes else "general",
            "drive_file_id": None,
            "drive_parent_folder_id": None,
            "note_type": "topic",
            "status": "filed",
            "summary": decision.summary,
            "themes_json": json.dumps(decision.themes, sort_keys=True),
            "created_at": created_at,
            "updated_at": created_at,
        }
        self.database.create_note(note)
        created = self.database.get_note(str(note["note_id"]))
        if created is None:
            raise RuntimeError("Newly created note could not be loaded")
        return created

    def _persist_entry(
        self,
        capture: dict[str, object],
        note: dict[str, object],
        decision: FilingDecision,
    ) -> dict[str, object]:
        filed_at = _now()
        entry = {
            "entry_id": str(uuid4()),
            "note_id": note["note_id"],
            "capture_id": capture["capture_id"],
            "raw_text": capture["raw_text"],
            "normalized_text": capture["normalized_text"],
            "summary": decision.summary,
            "themes_json": json.dumps(decision.themes, sort_keys=True),
            "tags_json": json.dumps(decision.tags, sort_keys=True),
            "captured_at": capture["captured_at"],
            "filed_at": filed_at,
            "confidence": decision.confidence,
            "created_at": filed_at,
        }
        inserted = self.database.insert_note_entry(entry)
        if not inserted:
            existing = self.database.get_note_entry_by_capture(str(capture["capture_id"]))
            if existing is None:
                raise RuntimeError("Capture entry insert was ignored but no entry exists")
            return existing
        return self.database.get_note_entry_by_capture(str(capture["capture_id"])) or entry

    def _sync_existing_filing(
        self,
        capture: dict[str, object],
        note: dict[str, object],
        entry: dict[str, object],
    ) -> dict[str, object]:
        sync_started_at = _now()
        self.database.update_capture_state(
            capture_id=str(capture["capture_id"]),
            state="syncing",
            updated_at=sync_started_at,
            error=None,
            last_attempt_at=sync_started_at,
        )
        self.database.append_capture_event(
            capture_id=str(capture["capture_id"]),
            event_type="sync_started",
            detail={"started_at": sync_started_at, "note_id": note["note_id"]},
            created_at=sync_started_at,
        )
        try:
            updated_note = self._sync_note_bundle(capture, note, entry)
        except Exception as exc:
            failed_at = _now()
            logger.exception("Note filing sync failed", extra={"capture_id": capture["capture_id"]})
            self.database.update_capture_state(
                capture_id=str(capture["capture_id"]),
                state="filing_failed",
                updated_at=failed_at,
                error=str(exc),
                last_attempt_at=failed_at,
                increment_retry=True,
            )
            self.database.append_capture_event(
                capture_id=str(capture["capture_id"]),
                event_type="sync_failed",
                detail={"error": str(exc), "note_id": note["note_id"]},
                created_at=failed_at,
            )
            self.database.update_note(
                str(note["note_id"]),
                {"status": "sync_failed", "updated_at": failed_at},
            )
            self.database.record_sync_event(
                note_id=str(note["note_id"]),
                wiki_file_name=None,
                action_type="note_sync",
                status="failed",
                detail={"capture_id": capture["capture_id"]},
                error=str(exc),
                created_at=failed_at,
            )
            raise

        succeeded_at = _now()
        self.database.update_capture_state(
            capture_id=str(capture["capture_id"]),
            state="stored_locally" if self.drive_client.mode == "local" else "synced",
            updated_at=succeeded_at,
            error=None,
            last_attempt_at=succeeded_at,
        )
        self.database.append_capture_event(
            capture_id=str(capture["capture_id"]),
            event_type="stored_locally" if self.drive_client.mode == "local" else "sync_succeeded",
            detail={"note_id": updated_note["note_id"], "entry_id": entry["entry_id"]},
            created_at=succeeded_at,
        )
        return self.database.get_capture(str(capture["capture_id"])) or capture

    def _sync_note_bundle(
        self,
        capture: dict[str, object],
        note: dict[str, object],
        entry: dict[str, object],
    ) -> dict[str, object]:
        theme_folder_id = self.drive_client.ensure_folder(
            name=str(note["theme_folder"]),
            parent_id=self.settings.google_drive_folder_id,
        )
        entries = self.database.list_note_entries(str(note["note_id"]))
        refreshed_note = self.database.get_note(str(note["note_id"]))
        if refreshed_note is None:
            raise RuntimeError(f"Note {note['note_id']} disappeared before render")
        note_markdown = render_topic_note(refreshed_note, entries)
        note_file_id = self.drive_client.upsert_file(
            name=f"{refreshed_note['slug']}.md",
            parent_id=theme_folder_id,
            content=note_markdown,
            existing_file_id=refreshed_note.get("drive_file_id"),
        )
        updated_at = _now()
        self.database.update_note(
            str(refreshed_note["note_id"]),
            {
                "drive_file_id": note_file_id,
                "drive_parent_folder_id": theme_folder_id,
                "status": "stored_locally" if self.drive_client.mode == "local" else "synced",
                "updated_at": updated_at,
            },
        )
        self.database.record_sync_event(
            note_id=str(refreshed_note["note_id"]),
            wiki_file_name=None,
            action_type="note_sync",
            status="succeeded",
            detail={"entry_id": entry["entry_id"], "file_id": note_file_id},
            created_at=updated_at,
        )

        notes = self.database.list_notes()
        entry_counts = {item["note_id"]: self.database.count_note_entries(str(item["note_id"])) for item in notes}
        entries_by_note = {item["note_id"]: self.database.list_note_entries(str(item["note_id"]))
                           for item in notes}
        index_content = render_index(notes, entry_counts, entries_by_note)
        self._sync_wiki_file(
            file_name="index.md",
            file_type="index",
            content=index_content,
            created_at=updated_at,
        )

        log_snapshot = self.database.get_wiki_file("log.md")
        log_content = append_log_entry(
            log_snapshot["content"] if log_snapshot else "",
            {
                "timestamp": updated_at,
                "operation_type": "append" if entry_counts[str(refreshed_note["note_id"])] > 1 else "ingest",
                "capture_id": str(capture["capture_id"]),
                "note_id": str(refreshed_note["note_id"]),
                "note_title": str(refreshed_note["title"]),
                "description": f"Filed capture into {refreshed_note['title']}.",
            },
        )
        self._sync_wiki_file(
            file_name="log.md",
            file_type="log",
            content=log_content,
            created_at=updated_at,
        )
        updated_note = self.database.get_note(str(refreshed_note["note_id"]))
        if updated_note is None:
            raise RuntimeError(f"Note {refreshed_note['note_id']} disappeared after sync")
        return updated_note

    def _sync_wiki_file(
        self,
        *,
        file_name: str,
        file_type: str,
        content: str,
        created_at: str,
    ) -> None:
        snapshot = self.database.get_wiki_file(file_name)
        drive_file_id = self.drive_client.upsert_file(
            name=file_name,
            parent_id=self.settings.google_drive_folder_id,
            content=content,
            existing_file_id=snapshot.get("drive_file_id") if snapshot else None,
        )
        self.database.upsert_wiki_file(
            {
                "file_name": file_name,
                "file_type": file_type,
                "content": content,
                "drive_file_id": drive_file_id,
                "drive_parent_folder_id": self.settings.google_drive_folder_id,
                "status": "stored_locally" if self.drive_client.mode == "local" else "synced",
                "created_at": snapshot["created_at"] if snapshot else created_at,
                "updated_at": created_at,
            }
        )
        self.database.record_sync_event(
            note_id=None,
            wiki_file_name=file_name,
            action_type="wiki_sync",
            status="succeeded",
            detail={"file_id": drive_file_id, "file_type": file_type},
            created_at=created_at,
        )
