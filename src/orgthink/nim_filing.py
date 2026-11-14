"""Validated hosted filing with a conservative local fallback."""
import math
from .filing import FilingDecision, HeuristicFilingDecisionEngine
from .markdown import slugify


class NIMFilingDecisionEngine:
    def __init__(self, llm):
        self.llm = llm
        self.fallback = HeuristicFilingDecisionEngine()

    def decide(self, capture, candidates):
        allowed = {item['note_id'] for item in candidates}
        def validate(data):
            action = data.get('decision_type')
            if action not in ('create_note', 'append_to_note'):
                raise ValueError('Invalid filing action')
            confidence = float(data.get('confidence', 0))
            if not math.isfinite(confidence) or not 0 <= confidence <= 1:
                raise ValueError('Invalid confidence')
            selected = data.get('selected_note_id')
            if action == 'append_to_note' and selected not in allowed:
                raise ValueError('Unknown note ID')
            themes = data.get('themes')
            if not isinstance(themes, list) or not themes or len(themes) > 6 or any(not isinstance(t, str) for t in themes):
                raise ValueError('Invalid themes')
            title, summary = data.get('title'), data.get('summary')
            if not isinstance(title, str) or not title.strip() or not isinstance(summary, str):
                raise ValueError('Invalid note metadata')
            # Low confidence always creates a new note and preserves the raw thought.
            if confidence < .75:
                action, selected = 'create_note', None
            themes = list(dict.fromkeys(slugify(t) for t in themes))
            return FilingDecision(action, ' '.join(title.split())[:100], themes, themes,
                                  " ".join(summary.split())[:600], confidence, 'Validated NVIDIA NIM filing decision.',
                                  list(allowed), selected if action == 'append_to_note' else None)
        try:
            return self.llm.complete_json(
                'File a personal thought. Choose create_note or append_to_note. '
                'Append only when it clearly belongs in an existing topic. '
                'Return {"decision_type":"...","selected_note_id":null or existing ID,'
                '"title":"...","themes":["..."],"summary":"...","confidence":0..1}. '
                'Do not rewrite the raw source. Prefer a new note when uncertain.',
                {'thought': str(capture['raw_text'])[:10000],
                 'candidates': [{k: item.get(k) for k in ('note_id','title','summary','themes')}
                                for item in candidates[:60]]}, validate)
        except RuntimeError:
            return self.fallback.decide(capture, candidates)
