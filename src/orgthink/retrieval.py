"""Index-first retrieval from the canonical on-disk Markdown corpus."""
import re
from pathlib import Path

from .filing import _tokenize


class RetrievalService:
    def __init__(self, root: Path, llm=None):
        self.root = root.resolve()
        self.llm = llm

    def _read(self, relative: str, limit: int) -> str:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or path.suffix != '.md':
            raise ValueError('Invalid wiki path')
        with path.open(encoding='utf-8') as stream:
            return stream.read(limit)

    def answer(self, query: str) -> dict:
        query = query.strip()
        if not query or len(query) > 4000:
            raise ValueError('Query must contain 1 to 4000 characters')
        try:
            index = self._read('index.md', 64000)
        except FileNotFoundError:
            return {'answer': 'No notes have been filed yet. Send a thought first.', 'sources': [], 'mode': 'empty'}
        catalog = []
        for line in index.splitlines():
            match = re.match(r'- \[(.*?)\]\((.*?)\) \| note_id=([^|]+)\|', line)
            if match:
                title, path, note_id = match.groups()
                catalog.append({'title': title, 'path': path, 'note_id': note_id.strip(), 'catalog_text': line})
        terms = set(_tokenize(query))
        ranked = sorted(catalog, key=lambda item: len(terms & set(_tokenize(item['catalog_text']))), reverse=True)
        selected = [item for item in ranked if terms & set(_tokenize(item['catalog_text']))][:3]
        degraded = self.llm is None
        if self.llm is not None:
            try:
                try:
                    log = self._read('log.md', 64000)[-3000:]
                except FileNotFoundError:
                    log = ''
                # Catalog is bounded before transmission; full note bodies are read only after selection.
                candidates = ranked[:60]
                allowed = {item['note_id']: item for item in candidates}
                def validate_selection(data):
                    ids = data.get('note_ids')
                    if not isinstance(ids, list) or len(ids) > 3 or any(i not in allowed for i in ids):
                        raise ValueError('Unknown candidate note ID')
                    return [allowed[i] for i in dict.fromkeys(ids)]
                selected = self.llm.complete_json(
                    'Select up to three relevant topic notes for this situation, considering conceptual relevance. '
                    'Use only supplied IDs. Return {"note_ids":[...]}; return an empty list if none are useful.',
                    {'query': query, 'index': [item['catalog_text'][:500] for item in candidates], 'recent_log': log},
                    validate_selection)
            except RuntimeError:
                degraded = True
        sources = []
        for item in selected:
            try:
                body = self._read(item['path'], 16000)
            except (FileNotFoundError, ValueError):
                continue
            raw_blocks = [m.group('body') for m in re.finditer(r'(?P<fence>`{3,})text\n(?P<body>.*?)\n(?P=fence)(?:\n|$)', body, re.S)]
            if not raw_blocks:
                continue
            excerpt = max(raw_blocks, key=lambda text: len(terms & set(_tokenize(text))))[:700]
            sources.append({**{k: item[k] for k in ('title', 'path', 'note_id')},
                            'excerpt': excerpt, 'label': len(sources)+1})
        if not sources:
            return {'answer': 'I could not find supporting notes for that question. Try a more specific topic.',
                    'sources': [], 'mode': 'no_match'}
        if self.llm is not None and not degraded:
            try:
                allowed_ids = {source['note_id'] for source in sources}
                labels = {source['note_id']: source['label'] for source in sources}
                def validate_answer(data):
                    claims = data.get('claims')
                    if not isinstance(claims, list) or not 1 <= len(claims) <= 4:
                        raise ValueError('Missing grounded claims')
                    lines = []
                    for claim in claims:
                        ids = claim.get('source_ids')
                        text = claim.get('text')
                        if not isinstance(text, str) or not text.strip() or len(text) > 800 or not isinstance(ids, list) or not ids:
                            raise ValueError('Invalid claim')
                        if any(i not in allowed_ids for i in ids):
                            raise ValueError('Unknown source citation')
                        lines.append(text + ' ' + ' '.join(f'[{labels[i]}]' for i in dict.fromkeys(ids)))
                    return '\n\n'.join(lines)
                answer = self.llm.complete_json(
                    'Answer the situation briefly using only the supplied excerpts. Do not add external facts. '
                    'Each claim must cite supporting source IDs. Return '
                    '{"claims":[{"text":"...","source_ids":["..."]}]}.',
                    {'query': query, 'sources': sources}, validate_answer)
                return {'answer': answer, 'sources': sources, 'mode': 'synthesis'}
            except RuntimeError:
                pass
        return {'answer': 'Here are the closest saved excerpts. A model synthesis is unavailable.',
                'sources': sources, 'mode': 'excerpts'}


def format_reply(result: dict) -> str:
    lines = [result['answer']]
    for source in result['sources']:
        lines.append(f"[{source['label']}] {source['title']}\n{source['excerpt']}\nNote: {source['path']}")
    return '\n\n'.join(lines)
