import asyncio
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from orgthink.config import Settings
from orgthink.db import Database
from orgthink.capture import CaptureService
from orgthink.llm import NIMClient
from orgthink.main import create_app
from orgthink.polling import TelegramPollingWorker
from orgthink.retrieval import RetrievalService
from orgthink.markdown import append_log_entry, _yaml_scalar


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'index.md').write_text('- [Release checklist](release/checklist.md) | note_id=n1 | summary=release rollback\n')
        (self.root/'release').mkdir()
        (self.root/'release/checklist.md').write_text('# Release checklist\n```text\nKeep a rollback checklist before a production release.\n```\n')

    def test_excerpts_and_no_match(self):
        service = RetrievalService(self.root)
        result = service.answer('production release rollback')
        self.assertEqual(result['mode'], 'excerpts')
        self.assertIn('rollback checklist', result['sources'][0]['excerpt'])
        self.assertEqual(service.answer('gardening tomatoes')['mode'], 'no_match')

    def test_empty_and_path_escape(self):
        self.assertEqual(RetrievalService(self.root/'missing').answer('hello')['mode'], 'empty')
        with self.assertRaises(ValueError):
            RetrievalService(self.root)._read('../outside.md', 50)
        with self.assertRaises(ValueError):
            RetrievalService(self.root).answer('   ')

    def test_nim_order_and_invalid_citation_fallback(self):
        calls = []
        def respond(request):
            payload = json.loads(request.content)
            calls.append(payload['model'])
            if payload['model'] == 'first':
                return httpx.Response(503)
            data = {'note_ids': ['n1']} if len(calls) <= 2 else {
                'claims': [{'text': 'Fabricated answer', 'source_ids': ['invented']}]}
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(data)}}]})
        with patch.dict('os.environ', {'LLM_MODELS': 'first,second'}):
            llm = NIMClient(replace(Settings.load(), llm_api_key='test'), transport=httpx.MockTransport(respond))
            result = RetrievalService(self.root, llm).answer('release')
        self.assertEqual(calls[:2], ['first','second'])
        self.assertEqual(result['mode'], 'excerpts')
        self.assertNotIn('Fabricated', result['answer'])

    def test_synthesis_uses_real_source_ids(self):
        def respond(request):
            payload = json.loads(request.content)
            source_data = json.loads(payload['messages'][1]['content'])
            data = {'note_ids': ['n1']} if 'index' in source_data else {
                'claims': [{'text': 'Prepare a rollback checklist.', 'source_ids': ['n1']}]}
            return httpx.Response(200, json={'choices':[{'message':{'content': json.dumps(data)}}]})
        llm = NIMClient(replace(Settings.load(), llm_api_key='test'), transport=httpx.MockTransport(respond))
        result = RetrievalService(self.root, llm).answer('release')
        self.assertEqual(result['mode'], 'synthesis')
        self.assertIn('[1]', result['answer'])

    def test_nim_auth_failure_stops_failover(self):
        calls = []
        def respond(request):
            calls.append(request)
            return httpx.Response(401)
        llm = NIMClient(replace(Settings.load(), llm_api_key='secret-test-key'),
                        transport=httpx.MockTransport(respond))
        with self.assertRaisesRegex(RuntimeError, 'authorization failed') as error:
            llm.complete_json('Return JSON', {}, lambda value: value)
        self.assertEqual(len(calls), 1)
        self.assertNotIn('secret-test-key', str(error.exception))

    def test_nim_filing_low_confidence_and_provider_failure(self):
        from orgthink.nim_filing import NIMFilingDecisionEngine
        class Fake:
            def complete_json(self, instruction, context, validate):
                return validate({'decision_type':'append_to_note', 'selected_note_id':'n1',
                    'title':'Release planning', 'themes':['../Release'], 'summary':'Plan release', 'confidence':.5})
        capture = {'raw_text':'Plan release', 'normalized_text':'Plan release'}
        engine = NIMFilingDecisionEngine(Fake())
        decision = engine.decide(capture, [{'note_id':'n1'}])
        self.assertEqual(decision.decision_type, 'create_note')
        self.assertEqual(decision.themes, ['release'])
        class Unavailable:
            def complete_json(self, *args):
                raise RuntimeError('Unavailable')
        decision = NIMFilingDecisionEngine(Unavailable()).decide(capture, [])
        self.assertEqual(decision.decision_type, 'create_note')

    def test_log_retry_and_yaml_backslashes(self):
        entry = dict(timestamp='now', operation_type='ingest', capture_id='c1', note_id='n1', note_title='Note', description='Filed')
        once = append_log_entry('', entry)
        self.assertEqual(append_log_entry(once, entry), once)
        self.assertEqual(json.loads(_yaml_scalar('C:\\notes\nthought')), 'C:\\notes\nthought')

    def test_http_retrieval(self):
        settings = replace(Settings.load(), data_dir=self.root, sqlite_path=self.root/'state.db',
                           tmp_dir=self.root/'tmp', log_dir=self.root/'logs', llm_provider='heuristic')
        with patch.dict('os.environ', {'ORGTHINK_KNOWLEDGE_DIR': str(self.root)}):
            with TestClient(create_app(settings, start_polling=False)) as client:
                self.assertEqual(client.post('/retrieve', json={'query':'release'}).json()['mode'], 'excerpts')
                self.assertEqual(client.post('/retrieve', json={'query':'  '}).status_code, 422)


class BotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        database = Database(self.root/'state.db')
        database.initialize()
        self.capture = CaptureService(database)
        self.settings = replace(Settings.load(), data_dir=self.root)
        self.replies = []
        outer = self
        class Fetcher:
            async def send_message(self, chat_id, text):
                outer.replies.append(text)
        self.filed = []
        self.worker = TelegramPollingWorker(self.settings, self.capture, Fetcher(),
                        filing_callback=self.filed.append, query_callback=lambda text: 'Grounded answer [1]')

    def update(self, text, user=42, update_id=1):
        return {'update_id':update_id, 'message': {'message_id':update_id,'date':1716000000,
                'text':text,'chat':{'id':42,'type':'private'},'from':{'id':user}}}

    async def test_owner_capture_ack_and_duplicate(self):
        with patch.dict('os.environ', {'TELEGRAM_ALLOWED_USER_ID':'42'}):
            result = await self.worker.process_update(self.update('A thought'))
            await self.worker.process_update(self.update('A thought'))
            self.assertEqual(self.filed, [result['capture_id']])
            self.assertTrue(self.replies[0].startswith('Saved raw thought'))
            self.assertEqual(len(self.replies), 2)

    async def test_unauthorized_never_persisted(self):
        with patch.dict('os.environ', {'TELEGRAM_ALLOWED_USER_ID':'42'}):
            result = await self.worker.process_update(self.update('Private', user=99))
        self.assertFalse(result['accepted'])
        self.assertEqual(self.capture.database.get_capture_state_counts(), {})
        self.assertEqual(self.replies, [])

    async def test_query_not_filed_and_reply_failure_does_not_lose_capture(self):
        with patch.dict('os.environ', {'TELEGRAM_ALLOWED_USER_ID':'42'}):
            result = await self.worker.process_update(self.update('/ask release advice'))
            self.assertEqual(self.filed, [])
            self.assertEqual(self.capture.database.get_capture(result['capture_id'])['processing_state'], 'query_answered')
            self.assertIn('Grounded answer', self.replies[-1])
            async def fail(*args):
                raise RuntimeError('network unavailable')
            self.worker.fetcher.send_message = fail
            result = await self.worker.process_update(self.update('Preserve this thought', update_id=2))
            self.assertEqual(self.filed, [result['capture_id']])

    async def test_auto_query_and_failed_router_capture(self):
        with patch.dict('os.environ', {'TELEGRAM_ALLOWED_USER_ID':'42'}):
            self.worker.route_callback = lambda text: 'query'
            result = await self.worker.process_update(self.update('What did I learn about releases?'))
            self.assertEqual(self.capture.database.get_capture(result['capture_id'])['processing_state'], 'query_answered')
            self.assertEqual(self.filed, [])
            def fail(text):
                raise RuntimeError('Provider down')
            self.worker.route_callback = fail
            result = await self.worker.process_update(self.update('Keep this release thought', update_id=2))
            self.assertEqual(self.filed, [result['capture_id']])
