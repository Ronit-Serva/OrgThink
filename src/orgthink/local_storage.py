"""Atomic local Markdown writes using the filing service's storage interface."""
from pathlib import Path
import os
import tempfile


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.orgthink-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class LocalKnowledgeClient:
    mode = 'local'

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, relative: str) -> Path:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError('Knowledge path escapes configured root')
        return path

    def ensure_folder(self, *, name: str, parent_id: str) -> str:
        # The external Drive root setting does not apply to local storage.
        path = self._path(name)
        path.mkdir(parents=True, exist_ok=True)
        return path.relative_to(self.root).as_posix()

    def upsert_file(self, *, name: str, parent_id: str, content: str,
                    existing_file_id: str | None = None) -> str:
        parent = parent_id if name not in ('index.md', 'log.md') else ''
        path = self._path(str(Path(parent) / name))
        atomic_write(path, content)
        return path.relative_to(self.root).as_posix()
