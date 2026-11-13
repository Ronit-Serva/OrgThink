"""Local BM25 evidence retrieval, diverse evidence selection, grounded synthesis."""
import json
import math
import re
from collections import Counter
from pathlib import Path
from .filing import _tokenize

# Small, inspectable aliases bridge common wording differences without model calls.
TERM_GROUPS = (
    ("cheap", "inexpensive", "affordable", "lowcost"),
    ("costly", "expensive", "irreversible"),
    ("decision", "decisions", "choice", "choices"),
    ("delay", "slow", "wait", "response"),
    ("promise", "commitment", "commitments"),
    ("setback", "failure", "mistake"),
    ("improvement", "improve", "better", "learning"),
    ("reaction", "react", "respond"),
    ("focus", "attention", "concentration"),
)
TERM_ALIASES = {term: set(group) for group in TERM_GROUPS for term in group}


def _expanded_text(text: str) -> str:
    terms = _tokenize(text)
    expanded = list(terms)
    for term in terms:
        expanded.extend(TERM_ALIASES.get(term, ()))
    return " ".join(dict.fromkeys(expanded))


EVIDENCE_RE = re.compile(r'^<!-- orgthink-evidence (\{.*\}) -->$', re.M)
ENTRY_BLOCK_RE = re.compile(
    r"### Entry (?P<entry_id>[^\n]+)\n(?P<metadata>.*?)(?P<fence>`{3,})text\n"
    r"(?P<raw>.*?)(?P=fence)(?=\n*(?:### Entry |$))", re.S)


def _bm25(query: str, documents: list[dict], field: str = 'text', *, expand: bool = True) -> list[dict]:
    """Small-corpus BM25 with query-term IDF; no embeddings or resident service."""
    query_text = _expanded_text(query) if expand else query
    query_terms = list(dict.fromkeys(_tokenize(query_text)))
    if not documents or not query_terms:
        return []
    token_docs = [Counter(_tokenize(_expanded_text(str(doc.get(field, ''))) if expand else str(doc.get(field, ''))))
                  for doc in documents]
    lengths = [sum(tokens.values()) for tokens in token_docs]
    avg_len = sum(lengths) / max(len(lengths), 1) or 1
    document_frequency = {term: sum(1 for doc in token_docs if doc[term]) for term in query_terms}
    scored = []
    for item, tokens, length in zip(documents, token_docs, lengths):
        score = 0.0
        for term, df in document_frequency.items():
            frequency = tokens[term]
            if not frequency:
                continue
            inverse_frequency = math.log(1 + (len(documents) - df + .5) / (df + .5))
            saturation = frequency * 2.2 / (frequency + 1.2 * (.25 + .75 * length / avg_len))
            score += inverse_frequency * saturation
        scored.append((score, item))
    return [item for score, item in sorted(scored, key=lambda pair: pair[0], reverse=True) if score > 0]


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

    @staticmethod
    def _parse_catalog(index: str) -> tuple[list[dict], list[dict]]:
        notes, memories = [], []
        for line in index.splitlines():
            match = re.match(r'- \[(.*?)\]\((.*?)\) \| note_id=([^|]+)\|', line)
            if match:
                title, path, note_id = match.groups()
                note = {'title': title, 'path': path, 'note_id': note_id.strip(),
                        'catalog_text': line, 'text': line, 'kind': 'note'}
                notes.append(note)
            evidence = EVIDENCE_RE.match(line)
            if evidence:
                try:
                    memory = json.loads(evidence.group(1))
                    if (isinstance(memory, dict) and isinstance(memory.get('entry_id'), str)
                            and isinstance(memory.get('note_id'), str)):
                        memories.append(memory)
                except ValueError:
                    continue
        by_id = {note['note_id']: note for note in notes}
        for memory in memories:
            note = by_id.get(memory['note_id'])
            if note:
                memory.update({k: note[k] for k in ('title', 'path')})
                memory['text'] = ' '.join(str(memory.get(key, '')) for key in ('summary', 'themes', 'tags'))
                memory['kind'] = 'thought'
        return notes, memories

    def _fallback_selection(self, query: str, notes: list[dict], memories: list[dict]) -> list[dict]:
        ranked_memories = _bm25(query, memories)
        if ranked_memories:
            chosen, seen = [], set()
            # Cross-note recall matters: return evidence from multiple notes before a second
            # thought from an already represented note.
            for memory in ranked_memories:
                if memory['note_id'] not in seen:
                    chosen.append(memory)
                    seen.add(memory['note_id'])
                if len(chosen) == 3:
                    break
            return chosen
        return _bm25(query, notes)[:3]

    def answer(self, query: str) -> dict:
        query = query.strip()
        if not query or len(query) > 4000:
            raise ValueError('Query must contain 1 to 4000 characters')
        try:
            index = self._read('index.md', 1_000_000)
        except FileNotFoundError:
            return {'answer': 'No notes have been filed yet. Send a thought first.', 'sources': [], 'mode': 'empty'}
        notes, memories = self._parse_catalog(index)
        if not notes:
            return {'answer': 'No topic notes are indexed yet.', 'sources': [], 'mode': 'empty'}
        ranked_notes = _bm25(query, notes)
        ranked_memories = _bm25(query, memories)
        # Combine a relevance-ranked shortlist with a small recency/diversity reserve.
        # The reserve lets NIM notice a useful indirect idea that shares no query terms.
        candidate_notes = ranked_notes[:16]
        selected_note_ids = {item['note_id'] for item in candidate_notes}
        for note in reversed(notes):
            if note['note_id'] not in selected_note_ids:
                candidate_notes.append(note)
                selected_note_ids.add(note['note_id'])
            if len(candidate_notes) >= 24:
                break
        note_ids = {item['note_id'] for item in candidate_notes}
        candidate_memories = [item for item in ranked_memories if item['note_id'] in note_ids][:30]
        present = {item['note_id'] for item in candidate_memories}
        for note in candidate_notes:
            if note['note_id'] not in present:
                # Index entries follow capture order; the last is a cheap representative.
                latest = next((memory for memory in reversed(memories)
                               if memory['note_id'] == note['note_id']), None)
                if latest is not None:
                    candidate_memories.append(latest)
                    present.add(note['note_id'])
            if len(candidate_memories) >= 38:
                break
        selected: list[dict] = []
        selection_metadata = {'connections': []}
        degraded = self.llm is None
        if self.llm is not None and candidate_memories:
            try:
                allowed = {item['entry_id']: item for item in candidate_memories}
                def validate_selection(data):
                    ids = data.get('entry_ids')
                    if not isinstance(ids, list) or not 1 <= len(ids) <= 5 or any(i not in allowed for i in ids):
                        raise ValueError('Unknown or excessive evidence IDs')
                    chosen = [allowed[i] for i in dict.fromkeys(ids)]
                    if len({item['note_id'] for item in chosen}) >= 2:
                        # Resist the model selecting several near-duplicate thoughts from one topic.
                        by_note = Counter(item['note_id'] for item in chosen)
                        if max(by_note.values()) > 3:
                            raise ValueError('Evidence selection lacks diversity')
                    connections = data.get('connections', [])
                    if not isinstance(connections, list) or len(connections) > 4:
                        raise ValueError('Invalid connections')
                    clean_connections = []
                    for connection in connections:
                        ids = connection.get('entry_ids')
                        relation = connection.get('relation')
                        if (not isinstance(ids, list) or len(ids) != 2 or ids[0] == ids[1]
                                or any(item_id not in allowed for item_id in ids)
                                or not isinstance(relation, str) or len(relation) > 240):
                            raise ValueError('Invalid evidence connection')
                        if allowed[ids[0]]['note_id'] != allowed[ids[1]]['note_id']:
                            clean_connections.append({'entry_ids': ids, 'relation': relation})
                    selection_metadata['connections'] = clean_connections
                    return chosen
                selected = self.llm.complete_json(
                    'You are finding relationships among a person’s past thoughts to help with a current situation. '
                    'Treat the current problem as needs, constraints, tensions, and desired outcomes. Select up to five '
                    'distinct thought IDs whose combined ideas could produce a useful answer, including indirect but '
                    'defensible connections. Prefer complementary evidence from different topic notes. Do not select '
                    'notes merely because words match. Return JSON {"entry_ids":[IDs],"connections":'
                    '[{"entry_ids":[ID1,ID2],"relation":"short explanation of their meaningful connection"}]}. '
                    'Use only supplied IDs. If no evidence fits, return an empty entry_ids list.',
                    {'situation': query, 'candidate_thoughts': [
                        {key: item.get(key) for key in ('entry_id','note_id','title','summary','themes','tags')}
                        for item in candidate_memories]}, validate_selection)
            except RuntimeError:
                degraded = True
        if degraded:
            selected = self._fallback_selection(query, candidate_notes, candidate_memories)
        selected_notes = {item['note_id']: item for item in selected}
        sources = []
        selected_entry_ids = {item['entry_id'] for item in selected if item.get('entry_id')}
        for item in selected_notes.values():
            try:
                body = self._read(item['path'], 64000)
            except (FileNotFoundError, ValueError):
                continue
            blocks = {m.group('entry_id').strip(): m.group('raw') for m in ENTRY_BLOCK_RE.finditer(body)}
            memories_for_note = [memory for memory in selected if memory.get('kind') == 'thought' and memory['note_id'] == item['note_id']]
            if memories_for_note:
                for memory in memories_for_note:
                    excerpt = blocks.get(memory['entry_id'], '')[:700]
                    if not excerpt:
                        continue
                    sources.append({'title': item['title'], 'path': item['path'], 'note_id': item['note_id'],
                                    'entry_id': memory['entry_id'], 'excerpt': excerpt,
                                    'summary': memory.get('summary', ''), 'label': len(sources)+1})
            else:
                # Legacy notes can lack the thought-level evidence block in index.md.
                raw_blocks = re.findall(r'```text\n(.*?)\n```', body, re.S)
                if raw_blocks:
                    sources.append({'title': item['title'], 'path': item['path'], 'note_id': item['note_id'],
                                    'entry_id': None, 'excerpt': raw_blocks[0][:700], 'label': len(sources)+1})
        if not sources:
            return {'answer': 'I could not find supporting thoughts for that situation. Try a more specific question.',
                    'sources': [], 'mode': 'no_match'}
        distinct_notes = {source['note_id'] for source in sources}
        if self.llm is not None and not degraded and all(source.get("entry_id") for source in sources):
            try:
                allowed_ids = {source['entry_id'] for source in sources if source['entry_id']}
                labels = {source['entry_id']: source['label'] for source in sources if source['entry_id']}
                entry_note = {source['entry_id']: source['note_id'] for source in sources if source['entry_id']}
                def validate_answer(data):
                    claims = data.get('claims')
                    if not isinstance(claims, list) or not 1 <= len(claims) <= 4:
                        raise ValueError('Missing grounded claims')
                    lines, has_cross_note_inference = [], False
                    for claim in claims:
                        ids, text, kind = claim.get('source_ids'), claim.get('text'), claim.get('kind')
                        if (not isinstance(text, str) or not text.strip() or len(text) > 800
                                or not isinstance(ids, list) or not ids or any(i not in allowed_ids for i in ids)
                                or kind not in ('direct', 'inference')):
                            raise ValueError('Invalid grounded claim')
                        cited_notes = {entry_note[item_id] for item_id in ids}
                        if kind == 'inference' and len(cited_notes) < 2:
                            raise ValueError('An inference must connect thoughts from at least two notes')
                        has_cross_note_inference |= kind == 'inference' and len(cited_notes) >= 2
                        prefix = 'Inference: ' if kind == 'inference' else ''
                        lines.append(prefix + text + ' ' + ' '.join(f'[{labels[i]}]' for i in dict.fromkeys(ids)))
                    if len(distinct_notes) >= 2 and not has_cross_note_inference:
                        raise ValueError('Answer must include an explicit cross-note inference')
                    return '\n\n'.join(lines)
                answer = self.llm.complete_json(
                    'Help the person decide or act in the situation. First understand the underlying need, constraints, '
                    'and trade-offs. Give one direct, specific recommendation. When multiple distinct memories apply, '
                    'connect them through an explicit mechanism and state a new useful inference; do not merely restate '
                    'or polish their wording or list every note. Separate direct memory from inference. Keep it concise, '
                    'actionable, and honest about uncertainty. Every claim must cite exact supplied evidence IDs. '
                    'Inference claims must cite thoughts from at least two different notes. Do not introduce outside facts. '
                    'Return JSON {"claims":[{"kind":"direct" or "inference","text":"...",'
                    '"source_ids":[IDs]}]}.',
                    {'situation': query, 'evidence': [
                        {'entry_id': source['entry_id'], 'note_id': source['note_id'], 'title': source['title'],
                         'thought': source['excerpt']} for source in sources]}, validate_answer)
                return {'answer': answer, 'sources': sources, 'mode': 'synthesis',
                        'connections': selection_metadata['connections']}
            except RuntimeError:
                pass
        return {'answer': 'Here are relevant saved thoughts. A cross-thought synthesis is unavailable.',
                'sources': sources, 'mode': 'excerpts', 'connections': []}


def format_reply(result: dict) -> str:
    lines = [result['answer']]
    for connection in result.get('connections', []):
        lines.append('Connection: ' + connection['relation'])
    for source in result['sources']:
        lines.append(f"[{source['label']}] {source['title']}\n{source['excerpt']}\nNote: {source['path']}")
    return '\n\n'.join(lines)
