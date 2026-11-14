from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Protocol

import httpx


FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"


class DriveClient(Protocol):
    mode: str

    def ensure_folder(self, *, name: str, parent_id: str) -> str:
        ...

    def upsert_file(
        self,
        *,
        name: str,
        parent_id: str,
        content: str,
        existing_file_id: str | None = None,
    ) -> str:
        ...


class DisabledDriveClient:
    mode = "disabled"

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def ensure_folder(self, *, name: str, parent_id: str) -> str:
        raise RuntimeError(self.reason)

    def upsert_file(
        self,
        *,
        name: str,
        parent_id: str,
        content: str,
        existing_file_id: str | None = None,
    ) -> str:
        raise RuntimeError(self.reason)


@dataclass
class InMemoryDriveClient:
    mode: str = "memory"
    folders: dict[tuple[str, str], str] = field(default_factory=dict)
    files: dict[str, dict[str, str]] = field(default_factory=dict)

    def ensure_folder(self, *, name: str, parent_id: str) -> str:
        key = (parent_id, name)
        if key not in self.folders:
            self.folders[key] = f"folder-{uuid.uuid4()}"
        return self.folders[key]

    def upsert_file(
        self,
        *,
        name: str,
        parent_id: str,
        content: str,
        existing_file_id: str | None = None,
    ) -> str:
        file_id = existing_file_id or f"file-{uuid.uuid4()}"
        self.files[file_id] = {
            "id": file_id,
            "name": name,
            "parent_id": parent_id,
            "content": content,
        }
        return file_id


class GoogleDriveClient:
    mode = "google_drive"

    def __init__(self, access_token: str) -> None:
        self._access_token = access_token

    def ensure_folder(self, *, name: str, parent_id: str) -> str:
        escaped_name = name.replace("'", "\\'")
        query = (
            f"mimeType = '{FOLDER_MIME_TYPE}' and trashed = false "
            f"and name = '{escaped_name}' and '{parent_id}' in parents"
        )
        response = self._request(
            "GET",
            "https://www.googleapis.com/drive/v3/files",
            params={"q": query, "fields": "files(id,name)", "pageSize": 1},
        )
        files = response.json().get("files", [])
        if files:
            return str(files[0]["id"])

        create_response = self._request(
            "POST",
            "https://www.googleapis.com/drive/v3/files",
            json={
                "name": name,
                "mimeType": FOLDER_MIME_TYPE,
                "parents": [parent_id],
            },
            params={"fields": "id"},
        )
        return str(create_response.json()["id"])

    def upsert_file(
        self,
        *,
        name: str,
        parent_id: str,
        content: str,
        existing_file_id: str | None = None,
    ) -> str:
        if existing_file_id:
            response = self._request(
                "PATCH",
                f"https://www.googleapis.com/upload/drive/v3/files/{existing_file_id}",
                params={"uploadType": "media"},
                headers={"Content-Type": "text/markdown; charset=utf-8"},
                content=content.encode("utf-8"),
            )
            return str(response.json()["id"])

        boundary = f"orgthink-{uuid.uuid4().hex}"
        metadata = json.dumps({"name": name, "parents": [parent_id]})
        body = (
            f"--{boundary}\r\n"
            "Content-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{metadata}\r\n"
            f"--{boundary}\r\n"
            "Content-Type: text/markdown; charset=UTF-8\r\n\r\n"
            f"{content}\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")
        response = self._request(
            "POST",
            "https://www.googleapis.com/upload/drive/v3/files",
            params={"uploadType": "multipart", "fields": "id"},
            headers={"Content-Type": f"multipart/related; boundary={boundary}"},
            content=body,
        )
        return str(response.json()["id"])

    def _request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {self._access_token}"
        response = httpx.request(method, url, headers=headers, timeout=30.0, **kwargs)
        response.raise_for_status()
        return response
