from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException

from pydantic import BaseModel, Field

from .llm import NIMClient
from .nim_filing import NIMFilingDecisionEngine
from .retrieval import RetrievalService, format_reply
from .capture import CaptureService
from .config import Settings, get_settings
from .db import Database
from .drive import DisabledDriveClient, DriveClient, GoogleDriveClient
from .local_storage import LocalKnowledgeClient
from .filing import FilingDecisionEngine, FilingService
from .polling import TelegramBotApiClient, TelegramPollingWorker, TelegramUpdateFetcher


logging.basicConfig(
    level=get_settings().log_level,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


# Telegram embeds its credential in request URLs; suppress HTTP request logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)


def create_app(
    settings: Settings | None = None,
    *,
    polling_fetcher: TelegramUpdateFetcher | None = None,
    drive_client: DriveClient | None = None,
    decision_engine: FilingDecisionEngine | None = None,
    start_polling: bool | None = None,
) -> FastAPI:
    import os
    if start_polling is None:
        start_polling = os.getenv("ORGTHINK_START_POLLING", "true").lower() == "true"
    active_settings = settings or get_settings()
    active_settings.ensure_directories()
    database = Database(active_settings.sqlite_path)
    capture_service = CaptureService(database)
    active_drive_client = drive_client or LocalKnowledgeClient(active_settings.knowledge_dir)
    llm = NIMClient(active_settings) if active_settings.llm_provider == "nvidia_nim" else None
    filing_service = FilingService(
        database=database,
        settings=active_settings,
        drive_client=active_drive_client,
        decision_engine=decision_engine or (NIMFilingDecisionEngine(llm) if llm is not None else None),
    )
    retrieval_service = RetrievalService(active_settings.knowledge_dir, llm=llm)
    polling_worker: TelegramPollingWorker | None = None

    def process_capture_pipeline(capture_id: str) -> None:
        capture_service.advance_capture(capture_id)
        filing_service.process_capture(capture_id)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal polling_worker
        database.initialize()
        fetcher = polling_fetcher
        if fetcher is None and start_polling:
            active_settings.require_telegram_bot_token()
            if active_settings.telegram_allowed_user_id is None:
                raise ValueError("TELEGRAM_ALLOWED_USER_ID must be set before polling")
            fetcher = TelegramBotApiClient(active_settings)

        polling_worker = TelegramPollingWorker(
            settings=active_settings,
            capture_service=capture_service,
            fetcher=fetcher,
            filing_callback=filing_service.process_capture,
            query_callback=lambda query: format_reply(retrieval_service.answer(query)),
            route_callback=llm.route if llm is not None else None,
        )
        app.state.polling_worker = polling_worker
        app.state.drive_client = active_drive_client
        app.state.filing_service = filing_service
        app.state.retrieval_service = retrieval_service
        if start_polling:
            polling_worker.start()
        yield
        if start_polling and polling_worker is not None:
            await polling_worker.stop()

    app = FastAPI(
        title="OrgThink",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        import json
        backup_path = active_settings.data_dir / "drive-backup.json"
        try:
            backup_status = json.loads(backup_path.read_text()) if backup_path.exists() else {}
        except (ValueError, OSError):
            backup_status = {"last_error": "Backup manifest unreadable"}
        polling_status = polling_worker.status if polling_worker is not None else None
        return {
            "status": "ok",
            "service": "orgthink",
            "phase": "phase_3_retrieval_mvp",
            "retrieval": {"mode": "nvidia_nim" if llm is not None else "excerpts",
                          "models": llm.models if llm is not None else []},
            "database_path": str(active_settings.sqlite_path),
            "capture_state_counts": database.get_capture_state_counts(),
            "drive_backup": {key: backup_status.get(key) for key in ("last_success", "last_error")},
            "knowledge_directory": str(active_settings.knowledge_dir),
            "storage": {
                "mode": active_drive_client.mode,
                "configured_root_folder": bool(active_settings.google_drive_folder_id),
            },
            "telegram_polling": {
                "running": polling_status.running if polling_status is not None else False,
                "last_update_id": polling_status.last_update_id if polling_status is not None else None,
                "last_poll_at": polling_status.last_poll_at if polling_status is not None else None,
                "last_error": polling_status.last_error if polling_status is not None else None,
            },
        }

    @app.post("/retrieve")
    def retrieve(request: RetrievalRequest) -> dict[str, Any]:
        try:
            return retrieval_service.answer(request.query)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/captures/{capture_id}")
    async def get_capture(capture_id: str) -> dict[str, Any]:
        capture = database.get_capture(capture_id)
        if capture is None:
            raise HTTPException(status_code=404, detail="Capture not found")
        return capture

    @app.post("/captures/{capture_id}/retry")
    async def retry_capture(capture_id: str, background_tasks: BackgroundTasks) -> dict[str, Any]:
        current = database.get_capture(capture_id)
        if current and current["processing_state"] in ("command", "query_answered", "query_failed"):
            raise HTTPException(status_code=409, detail="Commands and queries cannot be retried as thoughts")
        try:
            capture = capture_service.retry_capture(capture_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Capture not found") from exc

        background_tasks.add_task(process_capture_pipeline, capture_id)
        return {
            "accepted": True,
            "capture_id": capture_id,
            "processing_state": capture.get("processing_state"),
            "retry_count": capture.get("retry_count"),
        }

    @app.get("/notes/{note_id}")
    async def get_note(note_id: str) -> dict[str, Any]:
        note_payload = filing_service.inspect_note(note_id)
        if note_payload is None:
            raise HTTPException(status_code=404, detail="Note not found")
        return note_payload

    @app.get("/wiki/index")
    async def get_index() -> dict[str, Any]:
        payload = database.get_wiki_file("index.md")
        if payload is None:
            raise HTTPException(status_code=404, detail="index.md not found")
        return payload

    @app.get("/wiki/log")
    async def get_log() -> dict[str, Any]:
        payload = database.get_wiki_file("log.md")
        if payload is None:
            raise HTTPException(status_code=404, detail="log.md not found")
        return payload

    @app.get("/filing/pending")
    async def get_pending_captures() -> dict[str, Any]:
        pending = database.list_captures_by_state("ready_for_filing")
        return {"captures": pending, "count": len(pending)}

    @app.get("/filing/failures")
    async def get_filing_failures() -> dict[str, Any]:
        failed = database.list_failed_captures()
        return {"captures": failed, "count": len(failed)}

    @app.post("/filing/process-pending")
    async def process_pending_filing() -> dict[str, Any]:
        processed = filing_service.process_pending()
        return {"processed_capture_ids": processed, "count": len(processed)}

    return app


def _build_drive_client(settings: Settings) -> DriveClient:
    if settings.google_drive_folder_id and settings.google_drive_access_token:
        return GoogleDriveClient(settings.google_drive_access_token)
    return DisabledDriveClient(
        "Google Drive sync is not configured. Set GOOGLE_DRIVE_FOLDER_ID and GOOGLE_DRIVE_ACCESS_TOKEN."
    )


app = create_app()
