# OrgThink retrieval evaluations

## Why these evals exist

The old retriever compared a query with note summaries, asked a model to choose
notes, then asked the model to paraphrase captured excerpts. It had no measure
for whether it selected multiple ideas, found the right memories, made a new
supported inference, or returned useful advice without expensive retrieval
infrastructure.

This first eval set uses synthetic cases only. It does not read private thoughts,
call a hosted model, or incur API usage. Run it from the repository root:

```bash
/opt/orgthink/venv/bin/python evals/run_retrieval.py
```

It compares old-style note summary matching with thought-level BM25 ranking and
reports gold note recall, precision, diversity, and local ranking time. A passing
score is an evidence-recall/performance guardrail; it is not proof that an answer
is insightful.

## Answer quality review

For live model results, score each question 0–2 on each dimension (0 absent or
wrong, 1 partial, 2 strong):

1. Problem fit: identifies the underlying need, constraints, and trade-off.
2. Cross-thought synthesis: connects two or more distinct thoughts through a
   clear mechanism when multiple memories are relevant.
3. Useful inference: offers a defensible implication beyond restating the notes.
4. Actionability: gives one specific next step or decision rule.
5. Evidence: each inference follows from the cited source excerpts; unsupported
   claims score 0.
6. Brevity: moves directly to the answer without reciting each note.

Record model ID, query, latency, input/output token counts when the provider
returns them, evidence IDs, the six scores, and a short reason. Do not store real
queries or answers in Git; keep evaluation runs under `/opt/orgthink/shared`.

## Dataset growth

Each JSONL case contains an artificial memory corpus, a situation query, expected
note/evidence IDs, and the relationship a good answer should draw. Extend it with
synthetic cases that cover direct recall, indirect relevance, multi-note bridges,
contradictions, no-match questions, and misleading keyword overlap. Keep gold IDs
and expected relationships explicit. Review any proposed gold change against
its source memories.

Once the system has enough naturally captured thoughts, add a small owner-curated
private eval set outside Git. Use local opaque memory IDs, private query text,
and expected evidence IDs. Never upload the corpus or eval set wholesale. NIM
receives only bounded candidate summaries and selected evidence during retrieval.

## Resource-aware comparison plan

Compare the current and candidate approach on the same cases:

- note-summary lexical baseline;
- local per-thought BM25 with diversified evidence;
- optional NIM selection/synthesis over the bounded shortlist.

Measure evidence recall/precision, cross-note coverage, human inference rubric,
latency, prompt characters or provider token usage, calls per answer, and fallback
rate. Run local ranking at every change; run a small live NIM sample only after
confirming the key and model. Keep model-backed evals opt-in to control cost.
