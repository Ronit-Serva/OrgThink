"""Deterministic, offline retrieval comparison on synthetic cross-thought cases."""
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'src') not in sys.path:
    sys.path.insert(0, str(ROOT / 'src'))
from orgthink.retrieval import _bm25


def load_cases():
    return [json.loads(line) for line in (Path(__file__).with_name('cases.jsonl')).read_text().splitlines() if line]


def run(cases=None):
    cases = cases or load_cases()
    rows = []
    for case in cases:
        memories = case['memories']
        notes = {}
        for memory in memories:
            note_id = memory['note_id']
            notes.setdefault(note_id, {'note_id': note_id, 'title': memory['title'],
                                       'text': memory['title']+' '+memory['summary']})
        expected = set(case['gold_note_ids'])
        started = time.perf_counter()
        baseline = _bm25(case['question'], list(notes.values()), expand=False)[:3]
        evidence = [{**memory, 'text': ' '.join(str(memory.get(key, '')) for key in ('summary','themes','tags'))}
                    for memory in memories]
        thought_ranking = _bm25(case['question'], evidence)
        elapsed_ms = (time.perf_counter()-started)*1000
        # Cross-note diversity: take one top thought per note before adding another from a note.
        chosen, seen = [], set()
        for memory in thought_ranking:
            if memory['note_id'] not in seen:
                chosen.append(memory)
                seen.add(memory['note_id'])
            if len(chosen) == 5:
                break
        old_notes = {item['note_id'] for item in baseline}
        new_notes = {item['note_id'] for item in chosen}
        rows.append({
            'id': case['id'],
            'baseline_note_recall': len(expected & old_notes)/len(expected) if expected else float(not old_notes),
            'thought_recall_at_5': len(expected & new_notes)/len(expected) if expected else float(not new_notes),
            'thought_precision_at_5': len(expected & new_notes)/len(new_notes) if new_notes else float(not expected),
            'distinct_notes_at_5': len(new_notes),
            'expected_note_count': len(expected),
            'thought_count': len(memories),
            'local_rank_ms': round(elapsed_ms, 3),
            'retrieved_note_ids': sorted(new_notes),
            'missing_gold_note_ids': sorted(expected-new_notes),
            'requires_cross_note_inference': case['requires_cross_note_inference'],
        })
    n = len(rows) or 1
    result = {
        'dataset': 'synthetic', 'cases': len(rows),
        'baseline_mean_note_recall_at_3': round(sum(r['baseline_note_recall'] for r in rows)/n, 3),
        'thought_mean_recall_at_5': round(sum(r['thought_recall_at_5'] for r in rows)/n, 3),
        'thought_mean_precision_at_5': round(sum(r['thought_precision_at_5'] for r in rows)/n, 3),
        'cross_note_cases_with_multiple_notes': sum(r['distinct_notes_at_5'] >= 2 for r in rows if r['requires_cross_note_inference']),
        'cross_note_cases': sum(r['requires_cross_note_inference'] for r in rows),
        'mean_local_rank_ms': round(sum(r['local_rank_ms'] for r in rows)/n, 3),
        'p95_local_rank_ms': sorted(r['local_rank_ms'] for r in rows)[min(len(rows)-1, math.ceil(.95*len(rows))-1)],
        'rows': rows,
        'caveat': 'Measures synthetic evidence recall and local ranking cost, not semantic inference quality. Score generated answers with the human rubric in README.md.',
    }
    return result


if __name__ == '__main__':
    result = run()
    print(json.dumps(result, indent=2))
    failed = (result['thought_mean_recall_at_5'] < .8 or result['mean_local_rank_ms'] > 50)
    sys.exit(1 if failed else 0)
