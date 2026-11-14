import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from fastapi.testclient import TestClient
from orgthink.config import Settings
from orgthink.main import create_app
from orgthink.drive import InMemoryDriveClient
from orgthink.backup import backup


class LocalStorageTests(unittest.TestCase):
    def test_offline_filing_and_repeatable_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = replace(Settings.load(), data_dir=root, sqlite_path=root/'state.db',
                               tmp_dir=root/'tmp', log_dir=root/'logs', google_drive_folder_id='root')
            app = create_app(settings, start_polling=False)
            with TestClient(app) as client:
                filing = app.state.filing_service
                from orgthink.capture import CaptureService
                capture = CaptureService(filing.database)
                result = capture.record_update({'update_id': 123, 'message': {
                    'message_id': 1, 'date': 1716000000, 'text': 'Preserve this original thought',
                    'chat': {'id': 1, 'type': 'private'}, 'from': {'id': 1}}})
                capture.advance_capture(result['capture_id'])
                filing.process_capture(result['capture_id'])
                self.assertEqual(filing.database.get_capture(result['capture_id'])['processing_state'], 'stored_locally')
                self.assertEqual(client.get('/health').status_code, 200)
                files = list(settings.knowledge_dir.rglob('*.md'))
                self.assertEqual(len(files), 3)
                self.assertTrue(any('Preserve this original thought' in p.read_text() for p in files))
                remote = InMemoryDriveClient()
                self.assertEqual(backup(settings, remote), 3)
                self.assertEqual(backup(settings, remote), 3)
                self.assertEqual(len(remote.files), 3)
                filing.process_capture(result['capture_id'])
                self.assertEqual(len(list(settings.knowledge_dir.rglob('*.md'))), 3)

    def test_backup_configuration_failure_is_recorded(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            settings = replace(Settings.load(), data_dir=Path(directory),
                               google_drive_folder_id='', google_drive_access_token='')
            with self.assertRaises(ValueError):
                backup(settings)
            status = json.loads((settings.data_dir / 'drive-backup.json').read_text())
            self.assertIn('GOOGLE_DRIVE_FOLDER_ID', status['last_error'])
