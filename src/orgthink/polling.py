from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from .capture import CaptureService
from .config import Settings


logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class TelegramUpdateFetcher(Protocol):
    async def fetch_updates(self, offset: int | None) -> list[dict[str, Any]]:
        ...


class TelegramBotApiClient:
    def __init__(self, settings: Settings) -> None:
        settings.require_telegram_bot_token()
        self._bot_token = settings.telegram_bot_token
        self._poll_timeout_seconds = settings.telegram_poll_timeout_seconds

    async def fetch_updates(self, offset: int | None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "timeout": self._poll_timeout_seconds,
            "allowed_updates": ["message", "edited_message", "channel_post", "edited_channel_post"],
        }
        if offset is not None:
            params["offset"] = offset

        timeout = httpx.Timeout(self._poll_timeout_seconds + 5.0, connect=10.0)
        async with httpx.AsyncClient(base_url=f"https://api.telegram.org/bot{self._bot_token}", timeout=timeout) as client:
            response = await client.get("/getUpdates", params=params)
            response.raise_for_status()

        payload = response.json()
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram getUpdates failed: {payload}")

        result = payload.get("result")
        if not isinstance(result, list):
            raise RuntimeError("Telegram getUpdates returned a non-list result")
        return [update for update in result if isinstance(update, dict)]


@dataclass
class PollingStatus:
    running: bool = False
    last_update_id: int | None = None
    last_poll_at: str | None = None
    last_error: str | None = None


@dataclass
class TelegramPollingWorker:
    settings: Settings
    capture_service: CaptureService
    fetcher: TelegramUpdateFetcher
    status: PollingStatus = field(default_factory=PollingStatus)
    _offset: int | None = None
    _task: asyncio.Task[None] | None = field(default=None, init=False, repr=False)

    async def process_update(self, update: dict[str, Any]) -> dict[str, Any]:
        result = self.capture_service.record_update(update)
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            self.status.last_update_id = update_id
            self._offset = update_id + 1

        capture_id = result.get("capture_id")
        if capture_id and not result.get("duplicate"):
            self.capture_service.advance_capture(capture_id)
        return result

    async def poll_once(self) -> int:
        updates = await self.fetcher.fetch_updates(self._offset)
        processed = 0
        for update in updates:
            await self.process_update(update)
            processed += 1
        return processed

    async def run_forever(self) -> None:
        self.status.running = True
        try:
            while True:
                try:
                    await self.poll_once()
                    self.status.last_error = None
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self.status.last_error = str(exc)
                    logger.exception("Telegram polling iteration failed")
                    await asyncio.sleep(self.settings.telegram_poll_retry_delay_seconds)
                finally:
                    self.status.last_poll_at = _utc_now_iso()
        finally:
            self.status.running = False

    def start(self) -> asyncio.Task[None]:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run_forever())
        return self._task

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
