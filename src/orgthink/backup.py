"""Run with python -m orgthink.backup; failures exit nonzero for systemd."""
import json
from datetime import UTC, datetime
from .config import Settings
from .drive import GoogleDriveClient
from .local_storage import atomic_write


def backup(settings: Settings, client=None) -> int:
    manifest_path = settings.data_dir / 'drive-backup.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    files = manifest.setdefault('files', {})
    folders = {}
    count = 0
    try:
        if client is None:
            settings.require_google_drive_configuration()
            client = GoogleDriveClient(settings.google_drive_access_token)
        if not settings.knowledge_dir.is_dir():
            raise RuntimeError("Local knowledge directory does not exist; refusing empty backup")
        for path in sorted(settings.knowledge_dir.rglob('*.md')):
            relative = path.relative_to(settings.knowledge_dir)
            parent = settings.google_drive_folder_id
            for depth in range(1, len(relative.parts)):
                key = '/'.join(relative.parts[:depth])
                if key not in folders:
                    folders[key] = client.ensure_folder(name=relative.parts[depth-1], parent_id=parent)
                parent = folders[key]
            files[str(relative)] = client.upsert_file(name=path.name, parent_id=parent,
                content=path.read_text(encoding='utf-8'), existing_file_id=files.get(str(relative)))
            atomic_write(manifest_path, json.dumps(manifest, indent=2))
            count += 1
        manifest['last_success'] = datetime.now(UTC).isoformat()
        manifest['last_error'] = None
    except Exception as exc:
        manifest['last_error'] = str(exc)
        raise
    finally:
        atomic_write(manifest_path, json.dumps(manifest, indent=2))
    return count


if __name__ == '__main__':
    settings = Settings.load()
    settings.ensure_directories()
    print(f'Backed up {backup(settings)} Markdown files')
