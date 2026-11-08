from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Callable, Protocol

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

    async def _request(self, method: str, payload: dict[str, Any]) -> Any:
        timeout = httpx.Timeout(self._poll_timeout_seconds + 10.0, connect=10.0)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    f"https://api.telegram.org/bot{self._bot_token}/{method}", json=payload)
                if response.status_code != 200:
                    raise RuntimeError(f"Telegram {method}: HTTP {response.status_code}")
                data = response.json()
                if not data.get("ok"):
                    raise RuntimeError(f"Telegram {method} rejected the request")
                return data["result"]
        except (httpx.HTTPError, ValueError, KeyError):
            raise RuntimeError(f"Telegram {method} request failed") from None

    async def fetch_updates(self, offset: int | None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "timeout": self._poll_timeout_seconds,
            "allowed_updates": ["message", "edited_message"],
        }
        if offset is not None:
            params["offset"] = offset
        result = await self._request("getUpdates", params)
        if not isinstance(result, list):
            raise RuntimeError("Telegram getUpdates returned a non-list result")
        return [update for update in result if isinstance(update, dict)]

    async def send_message(self, chat_id: int, text: str) -> None:
        # Plain text avoids escaping user content as Telegram markup.
        for start in range(0, len(text), 3000):
            await self._request("sendMessage", {"chat_id": chat_id, "text": text[start:start+3000]})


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
    filing_callback: Callable[[str], None] | None = None
    query_callback: Callable[[str], str] | None = None
    route_callback: Callable[[str], str] | None = None
    status: PollingStatus = field(default_factory=PollingStatus)
    _offset: int | None = None
    _task: asyncio.Task[None] | None = field(default=None, init=False, repr=False)

    async def _reply(self, chat_id: int, text: str) -> None:
        sender = getattr(self.fetcher, "send_message", None)
        if sender is None:
            return
        try:
            await sender(chat_id, text)
        except Exception:
            # Capture and filing must proceed even if acknowledgement delivery fails.
            logger.warning("Telegram reply delivery failed")

    async def process_update(self, update: dict[str, Any]) -> dict[str, Any]:
        message = update.get("message") or update.get("edited_message") or {}
        owner = self.settings.telegram_allowed_user_id
        if owner is not None and (message.get("from", {}).get("id") != owner
                                  or message.get("chat", {}).get("type") != "private"):
            update_id = update.get("update_id")
            if isinstance(update_id, int):
                self._offset = update_id + 1
            return {"accepted": False, "reason": "unauthorized"}
        result = self.capture_service.record_update(update)
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            self.status.last_update_id = update_id
            self._offset = update_id + 1
        capture_id = result.get("capture_id")
        if not capture_id or result.get("duplicate"):
            return result
        text = message.get("text", "")
        command, _, argument = text.partition(" ")
        command = command.split("@")[0].lower()
        chat_id = message.get("chat", {}).get("id")
        database = self.capture_service.database
        if not command.startswith("/"):
            await self._reply(chat_id, f"Saved raw thought. Capture ID: {capture_id}")
        auto_query = False
        if self.route_callback is not None and not command.startswith("/"):
            try:
                auto_query = await asyncio.to_thread(self.route_callback, text) == "query"
            except RuntimeError:
                pass  # Ambiguous or unavailable routing preserves the thought.
        if command == "/ask" or auto_query:
            query = text if auto_query else argument.strip()
            database.update_capture_state(capture_id=capture_id, state="command",
                                          updated_at=_utc_now_iso(), error=None)
            if not query:
                await self._reply(chat_id, "Use /ask <your question>.")
                return result
            await self._reply(chat_id, "Looking through your notes…")
            try:
                answer = await asyncio.to_thread(self.query_callback, query) if self.query_callback else "Retrieval is not configured."
                database.update_capture_state(capture_id=capture_id, state="query_answered",
                                              updated_at=_utc_now_iso(), error=None)
                database.append_capture_event(capture_id=capture_id, event_type="query_answered",
                                              detail={"answer": answer}, created_at=_utc_now_iso())
                await self._reply(chat_id, answer)
            except Exception:
                database.update_capture_state(capture_id=capture_id, state="query_failed",
                                              updated_at=_utc_now_iso(), error="Query processing failed")
                await self._reply(chat_id, "I could not retrieve notes right now. Please try /ask again.")
            return result
        if command in ("/start", "/help"):
            database.update_capture_state(capture_id=capture_id, state="command",
                                          updated_at=_utc_now_iso(), error=None)
            await self._reply(chat_id, "Send a thought to save it. Use /ask <question> to recall notes. "
                              "Use /note <thought> to explicitly save a thought.")
            return result
        if command.startswith("/") and command != "/note":
            database.update_capture_state(capture_id=capture_id, state="command",
                                          updated_at=_utc_now_iso(), error=None)
            await self._reply(chat_id, "Unknown command. Use /help for available commands.")
            return result
        if command.startswith("/"):
            await self._reply(chat_id, f"Saved raw thought. Capture ID: {capture_id}")
        self.capture_service.advance_capture(capture_id)
        if self.filing_callback is not None:
            try:
                await asyncio.to_thread(self.filing_callback, capture_id)
                await self._reply(chat_id, "Filed in your local knowledge base.")
            except Exception:
                await self._reply(chat_id, "Your raw thought is safe. Filing failed and needs a retry. "
                                  f"Capture ID: {capture_id}")
                raise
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
