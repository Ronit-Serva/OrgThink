from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value


@dataclass(frozen=True)
class Settings:
    env: str
    log_level: str
    host: str
    port: int
    sqlite_path: Path
    data_dir: Path
    tmp_dir: Path
    log_dir: Path
    telegram_bot_token: str
    telegram_poll_timeout_seconds: int
    telegram_poll_retry_delay_seconds: float
    google_drive_folder_id: str
    google_drive_access_token: str
    google_application_credentials: str
    llm_provider: str
    llm_api_key: str
    llm_model: str

    @property
    def telegram_allowed_user_id(self) -> int | None:
        value = os.getenv("TELEGRAM_ALLOWED_USER_ID", "")
        return int(value) if value else None

    @property
    def knowledge_dir(self) -> Path:
        return Path(_env("ORGTHINK_KNOWLEDGE_DIR", str(self.data_dir / "knowledge"))).resolve()

    @classmethod
    def load(cls) -> "Settings":
        data_dir = Path(_env("ORGTHINK_DATA_DIR", "./data")).resolve()
        tmp_dir = Path(_env("ORGTHINK_TMP_DIR", "./tmp")).resolve()
        log_dir = Path(_env("ORGTHINK_LOG_DIR", "./logs")).resolve()
        sqlite_path = Path(_env("ORGTHINK_SQLITE_PATH", str(data_dir / "orgthink.db"))).resolve()

        return cls(
            env=_env("ORGTHINK_ENV", "development"),
            log_level=_env("ORGTHINK_LOG_LEVEL", "INFO"),
            host=_env("ORGTHINK_HOST", "127.0.0.1"),
            port=int(_env("ORGTHINK_PORT", "8000")),
            sqlite_path=sqlite_path,
            data_dir=data_dir,
            tmp_dir=tmp_dir,
            log_dir=log_dir,
            telegram_bot_token=_env("TELEGRAM_BOT_TOKEN", ""),
            telegram_poll_timeout_seconds=int(_env("TELEGRAM_POLL_TIMEOUT_SECONDS", "30")),
            telegram_poll_retry_delay_seconds=float(_env("TELEGRAM_POLL_RETRY_DELAY_SECONDS", "3")),
            google_drive_folder_id=_env("GOOGLE_DRIVE_FOLDER_ID", ""),
            google_drive_access_token=_env("GOOGLE_DRIVE_ACCESS_TOKEN", ""),
            google_application_credentials=_env("GOOGLE_APPLICATION_CREDENTIALS", ""),
            llm_provider=_env("LLM_PROVIDER", "heuristic"),
            llm_api_key=_env("LLM_API_KEY", ""),
            llm_model=_env("LLM_MODEL", "heuristic-v1"),
        )

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    def require_telegram_bot_token(self) -> None:
        if not self.telegram_bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN must be configured for polling")

    def require_google_drive_configuration(self) -> None:
        if not self.google_drive_folder_id:
            raise ValueError("GOOGLE_DRIVE_FOLDER_ID must be configured for Drive sync")
        if not self.google_drive_access_token:
            raise ValueError("GOOGLE_DRIVE_ACCESS_TOKEN must be configured for Drive sync")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings.load()
    settings.ensure_directories()
    return settings
