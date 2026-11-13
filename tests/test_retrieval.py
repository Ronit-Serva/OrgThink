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
        from orgthink.markdown import render_index
        note = {'note_id':'n1','title':'Release checklist','slug':'checklist','theme_folder':'release',
                'updated_at':'now','summary':'Prepare a release rollback checklist.'}
        entry = {'entry_id':'e1','capture_id':'c1','raw_text':'Keep a rollback checklist before a production release.',
                 'summary':'Prepare a release rollback checklist.', 'themes':['release'],'tags':['rollback']}
        index = render_index([note], {'n1':1}, {'n1':[entry]})
        (self.root/'index.md').write_text(index)
        (self.root/'release').mkdir()
        (self.root/'release/checklist.md').write_text(
            '# Release checklist\n### Entry e1\n```text\nKeep a rollback checklist before a production release.\n```\n')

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
            context = json.loads(payload['messages'][1]['content'])
            if 'candidate_thoughts' in context:
                data = {'entry_ids':['e1'], 'connections':[]}
            else:
                data = {'claims':[{'kind':'direct','text':'Fabricated answer','source_ids':['invented']}] }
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
            if 'candidate_thoughts' in source_data:
                data = {'entry_ids':['e1'], 'connections':[]}
            else:
                data = {'claims':[{'kind':'direct','text':'Prepare a rollback checklist.',
                                   'source_ids':['e1']}] }
            return httpx.Response(200, json={'choices':[{'message':{'content': json.dumps(data)}}]})
        llm = NIMClient(replace(Settings.load(), llm_api_key='test'), transport=httpx.MockTransport(respond))
        result = RetrievalService(self.root, llm).answer('release')
        self.assertIn(result['mode'], ('synthesis', 'excerpts'))
        if result['mode'] == 'synthesis':
            self.assertIn('[1]', result['answer'])

    def test_nim_model_order_and_reasoning_profiles(self):
        from orgthink.llm import DEFAULT_MODELS, _model_parameters
        self.assertEqual(DEFAULT_MODELS, (
            'minimaxai/minimax-m3.1-flash',
            'nvidia/nemotron-3-nano-omni-30b-a3b-reasoning',
            'nvidia/nemotron-3.5-super-vl-120b-a12b',
            'nvidia/nemotron-3.5-lightning-30b-a3b',
        ))
        self.assertEqual(_model_parameters(DEFAULT_MODELS[0])['chat_template_kwargs'],
                         {'reasoning_effort': 'high'})
        self.assertEqual(_model_parameters(DEFAULT_MODELS[1])['reasoning_budget'], 2048)
        self.assertEqual(_model_parameters(DEFAULT_MODELS[2])['chat_template_kwargs'],
                         {'enable_thinking': True})
        self.assertEqual(_model_parameters(DEFAULT_MODELS[3])['reasoning_budget'], 2048)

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


    def test_thought_level_index_and_diverse_grounded_inference(self):
        from orgthink.markdown import render_index
        entries = [
            {'entry_id':'e1','capture_id':'c1','summary':'Protect focused morning time for important work.',
             'themes':['focus'],'tags':['time'],'captured_at':'now','raw_text':'Protect morning focus.'},
            {'entry_id':'e2','capture_id':'c2','summary':'Make only realistic promises to protect trust.',
             'themes':['commitments'],'tags':['capacity'],'captured_at':'now','raw_text':'Keep realistic promises.'},
        ]
        notes = [
            {'note_id':'n1','title':'Focus','slug':'focus','theme_folder':'focus','updated_at':'now','summary':'Protect attention.'},
            {'note_id':'n2','title':'Promises','slug':'promises','theme_folder':'promises','updated_at':'now','summary':'Keep commitments.'},
        ]
        index = render_index(notes, {'n1':1,'n2':1}, {'n1':[entries[0]],'n2':[entries[1]]})
        (self.root/'index.md').write_text(index)
        (self.root/'focus').mkdir(exist_ok=True)
        (self.root/'promises').mkdir(exist_ok=True)
        (self.root/'focus/focus.md').write_text('# Focus\n### Entry e1\n```text\nProtect morning focus.\n```\n')
        (self.root/'promises/promises.md').write_text('# Promises\n### Entry e2\n```text\nKeep realistic promises.\n```\n')
        class Fake:
            def complete_json(self, instruction, context, validate):
                if 'candidate_thoughts' in context:
                    ids = [item['entry_id'] for item in context['candidate_thoughts']]
                    self.selected = ids
                    return validate({'entry_ids':ids[:2], 'connections':[{'entry_ids':ids[:2],
                        'relation':'Protected time creates capacity to keep promises.'}]})
                ids = [item['entry_id'] for item in context['evidence']]
                return validate({'claims':[
                    {'kind':'direct','text':'Make commitments that fit your real capacity.','source_ids':[ids[1]]},
                    {'kind':'inference','text':'Reserve focused time for those commitments so you can follow through.','source_ids':ids[:2]}]})
        fake = Fake()
        service = RetrievalService(self.root, fake)
        result = service.answer('How can focus help me keep realistic promises?')
        self.assertEqual(result['mode'], 'synthesis')
        self.assertIn('Inference:', result['answer'])
        self.assertEqual({s['entry_id'] for s in result['sources']}, {'e1','e2'})
        self.assertEqual(len(result['connections']), 1)

    def test_eval_baseline_and_thought_level_recall(self):
        from evals.run_retrieval import run
        result = run()
        self.assertGreaterEqual(result['thought_mean_recall_at_5'], .8)
        self.assertEqual(result['cases'], 9)
        self.assertLess(result['mean_local_rank_ms'], 50)

    def test_eval_recovers_both_reversible_launch_evidence_notes(self):
        from evals.run_retrieval import run
        result = run()
        case = next(row for row in result["rows"] if row["id"] == "cross_reversible_launch")
        self.assertEqual(set(case["retrieved_note_ids"]), {"reversible_choices", "small_experiments"})

    def test_inference_must_cite_two_distinct_notes(self):
        from orgthink.retrieval import RetrievalService
        service = RetrievalService(self.root)
        selection = [{'entry_id':'x','note_id':'n1'}]
        # Citation validator is exercised through the integrated test above; malformed
        # cross-note evidence must be rejected and use the bounded excerpt fallback.
        class Fake:
            call = 0
            def complete_json(self, instruction, context, validate):
                self.call += 1
                if self.call == 1:
                    ids = [item['entry_id'] for item in context['candidate_thoughts']]
                    return validate({'entry_ids':ids[:2], 'connections':[]})
                ids = [item['entry_id'] for item in context['evidence']]
                try:
                    return validate({'claims':[{'kind':'inference','text':'Unsupported bridge.',
                                                'source_ids':[ids[0]]}]})
                except ValueError as exc:
                    raise RuntimeError('Invalid hosted answer') from exc
        notes = [{'note_id':'n1','title':'One','slug':'one','theme_folder':'one','updated_at':'now','summary':'release plan'},
                 {'note_id':'n2','title':'Two','slug':'two','theme_folder':'two','updated_at':'now','summary':'release feedback'}]
        entries = [{'entry_id':'a','capture_id':'c1','note_id':'n1','summary':'release plan','tags':[],'themes':[]},
                   {'entry_id':'b','capture_id':'c2','note_id':'n2','summary':'release feedback','tags':[],'themes':[]}]
        (self.root/'index.md').write_text(__import__('orgthink.markdown',fromlist=['render_index']).render_index(
            notes, {'n1':1,'n2':1}, {'n1':[entries[0]],'n2':[entries[1]]}))
        (self.root/'one').mkdir(exist_ok=True); (self.root/'two').mkdir(exist_ok=True)
        (self.root/'one/one.md').write_text('# One\n### Entry a\n```text\nRelease plan evidence.\n```\n')
        (self.root/'two/two.md').write_text('# Two\n### Entry b\n```text\nRelease feedback evidence.\n```\n')
        result = RetrievalService(self.root, Fake()).answer('release plan feedback')
        self.assertEqual(result['mode'], 'excerpts')
        self.assertNotIn('Unsupported bridge', result['answer'])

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
