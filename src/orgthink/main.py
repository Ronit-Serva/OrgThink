from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException

from .capture import CaptureService
from .config import Settings, get_settings
from .db import Database
from .polling import TelegramBotApiClient, TelegramPollingWorker, TelegramUpdateFetcher


logging.basicConfig(
    level=get_settings().log_level,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


def create_app(
    settings: Settings | None = None,
    *,
    polling_fetcher: TelegramUpdateFetcher | None = None,
    start_polling: bool = True,
) -> FastAPI:
    active_settings = settings or get_settings()
    active_settings.ensure_directories()
    database = Database(active_settings.sqlite_path)
    capture_service = CaptureService(database)
    polling_worker: TelegramPollingWorker | None = None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal polling_worker
        database.initialize()
        fetcher = polling_fetcher
        if fetcher is None:
            active_settings.require_telegram_bot_token()
            fetcher = TelegramBotApiClient(active_settings)

        polling_worker = TelegramPollingWorker(
            settings=active_settings,
            capture_service=capture_service,
            fetcher=fetcher,
        )
        app.state.polling_worker = polling_worker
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
        polling_status = polling_worker.status if polling_worker is not None else None
        return {
            "status": "ok",
            "service": "orgthink",
            "phase": "phase_1_capture_pipeline",
            "database_path": str(active_settings.sqlite_path),
            "telegram_polling": {
                "running": polling_status.running if polling_status is not None else False,
                "last_update_id": polling_status.last_update_id if polling_status is not None else None,
                "last_poll_at": polling_status.last_poll_at if polling_status is not None else None,
                "last_error": polling_status.last_error if polling_status is not None else None,
            },
        }

    @app.get("/captures/{capture_id}")
    async def get_capture(capture_id: str) -> dict[str, Any]:
        capture = database.get_capture(capture_id)
        if capture is None:
            raise HTTPException(status_code=404, detail="Capture not found")
        return capture

    @app.post("/captures/{capture_id}/retry")
    async def retry_capture(capture_id: str, background_tasks: BackgroundTasks) -> dict[str, Any]:
        try:
            capture = capture_service.retry_capture(capture_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Capture not found") from exc

        background_tasks.add_task(capture_service.advance_capture, capture_id)
        return {
            "accepted": True,
            "capture_id": capture_id,
            "processing_state": capture.get("processing_state"),
            "retry_count": capture.get("retry_count"),
        }

    return app


app = create_app()
