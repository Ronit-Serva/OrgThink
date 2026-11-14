# Phase 3 — retrieval MVP implementation plan and record

## Updated objective and retrieval design

The success condition is a useful inference across the user's thoughts, not a
paraphrase of one matching excerpt. Query understanding considers the situation's
need, constraints, goal, and trade-offs. An answer should connect distinct
thoughts through an explained mechanism, separate recall from inference, offer
one actionable implication, and cite the source captures for each claim.

Use a vector-free local BM25 ranker over per-thought summaries, themes, and tags
maintained in `index.md`, with a small explicit alias map and a reserve of up to
eight recent notes. Thought-level evidence gives the model enough breadth to see
complementary ideas; the reserve gives it a chance to find useful thoughts with
no query-word overlap. The hosted model sees at most 38 compact thought cues,
while full note bodies remain unopened until evidence is selected. Retrieve a bounded shortlist, prefer diversity across notes, and ask
the hosted model to select evidence and name possible cross-note relationships.
A second bounded call produces the answer and explicit evidence citations. If a
bridge cannot be supported by two distinct topic notes, the response must use
direct recall only or explain that evidence is insufficient. Local excerpt mode
remains available if NIM fails.

BM25 is the current compute-efficient candidate because the corpus is small,
text is already local, and it needs no embeddings, vector service, GPU, or model
call for ranking. It solves lexical candidate narrowing, not conceptual reasoning
on its own; that reasoning remains the bounded NIM step and is evaluated
separately. Phase 4 will maintain reviewable concepts, principles, and typed
relationships so recurring cross-thought connections become easier to retrieve.

## Status

Retrieval is implemented and tested with model fakes and local on-container HTTP.
The phase is not acceptance-complete until live NIM calls and a useful set of
personal questions pass manual evaluation. Phase 4 remains deferred behind this
quality gate.

## Implemented sequence

1. Add `/ask <question>` to Telegram and `POST /retrieve` to the localhost-only
   internal API. Queries have bounded input length and do not become topic notes.
2. Preserve offline operation: in heuristic mode plain messages are captures and
   `/ask` explicitly queries. With NIM configured, classify plain messages as
   capture/query; only confident query decisions trigger retrieval. Model failure
   preserves the message as a capture. `/note` always bypasses routing.
3. Read generated local `index.md`; parse stable note and entry IDs, aliases,
   summaries, themes, and tags. The index is rebuilt from SQLite and acts as a
   compact evidence catalog; raw captures stay in topic Markdown.
4. Rank thoughts locally with pure-Python BM25. Limit the hosted selector to at
   most 38 compact thought cues from up to 16 lexical matches plus a bounded
   recent-note reserve. Prefer evidence across distinct notes. Without NIM,
   return up to three diverse lexical matches.
5. Resolve selected paths beneath the canonical root and read only the exact
   captured-thought blocks selected by stable entry IDs. Bound each note read
   and each excerpt; do not generate sources from model memory.
6. Ask the selector to report candidate relationships with evidence IDs, then
   ask synthesis for a concise recommendation and claims grounded in selected
   evidence. Require every inference to cite at least two distinct notes and
   reject unknown source IDs or malformed outputs.
7. If selection or synthesis fails, return matching source excerpts. With no
   supporting notes, say so. Never substitute a generic model answer.
8. Use the hosted NVIDIA chat-completions endpoint. Try the configured models in
   order, up to four, with request timeouts and an overall attempt deadline.
   HTTP failures, empty/malformed outputs, and invalid schemas trigger fallback;
   authorization failure stops the chain because all models share one key.

## Requested model order

1. minimaxai/minimax-m3.1-flash — primary; high reasoning effort and JSON-oriented synthesis.
2. nvidia/nemotron-3-nano-omni-30b-a3b-reasoning — reasoning alternate with a bounded budget.
3. nvidia/nemotron-3.5-super-vl-120b-a12b — fallback with explicit thinking enabled.
4. nvidia/nemotron-3.5-lightning-30b-a3b — fallback with thinking enabled and bounded reasoning budget.

The NVIDIA NIM catalog lists free endpoints for these models at configuration time. Availability remains account- and quota-dependent, so deploy/check-nim.py must be run after configuring the protected service environment. Per-model sampling and reasoning controls follow the published catalog examples. JSON validation and source-ID checks remain enforced in OrgThink regardless of provider output. No model downloads or GPU inference run on the container.

## Evidence and known limitations

Tests cover empty corpus, no match, path traversal, offline excerpts, grounded
source labels, ordered provider failover, unknown-citation rejection, auth failure,
automatic routing, and query/capture separation. The localhost endpoint is also
smoke-tested against an existing synthetic deployment note.

Citation validation proves that referenced IDs exist, not that a model's claim
is semantically entailed by its source. Manual review must check this. Candidate
and context caps can miss indirect matches in large corpora; no graph or embedding
index is introduced here. Metadata ranking and bounded excerpts are MVP choices.
The entire corpus is not transmitted: only bounded index context and selected
excerpts leave the container, and only when hosted NIM is configured.

## Remaining acceptance and next-phase plan

1. Done on 2026-11-14: configured the four-model chain and verified each hosted
   endpoint returned valid JSON using `deploy/check-nim.py`. The chain is stored
   in the protected service environment; model credentials were not changed.
2. Save at least 10–20 representative real thoughts spanning several topics.
3. Evaluate 5–10 real questions, including indirect situations, no-match cases,
   and cross-note synthesis. Record usefulness, source correctness, and latency.
4. Re-run the Telegram checklist, including forced `/note` and `/ask` behavior.
5. Resolve any low-confidence or routing failures before marking Phase 3 done.
6. Continue Phase 4 from the detailed plan in
   `phases/phase-4-personal-memory-learning.md`, gated on human-reviewed Phase 3
   answers and the synthetic evidence baseline.

References: [NVIDIA hosted LLM API](https://docs.api.nvidia.com/nim/reference/llm-apis),
[Telegram Bot API](https://core.telegram.org/bots/api).

## Recorded automated/container evidence — 2026-11-09

`python -B -m unittest discover -s tests` passed all 21 tests under the
container's Python 3.13 environment. `git diff --check` passed. The restarted
service returned a successful live `POST /retrieve` response in excerpt mode
with one real on-disk synthetic test source. Polling remained disabled; no live
Telegram or NIM request is claimed by these results.


## Phase 3 retrieval eval results — 2026-11-14

Nine synthetic direct, indirect, multi-note, and no-match cases compare the
original note-summary BM25 baseline with thought-level BM25, aliases, and a
bounded recent-note candidate reserve. Mean note-summary baseline recall@3 is
0.722; thought-level evidence recall@5 is 0.944 and precision@5 is 1.0. Five of
six cross-note cases returned more than one expected note. The first run missed the reversible-choice thought for `cross_reversible_launch`.
Adding explicit decision/choice and costly/irreversible aliases fixed that
regression without a vector service or model call. On rerun, mean note-summary
baseline recall@3 is 0.722; thought-level evidence recall@5 and precision@5
are both 1.0, and all six cross-note cases return multiple expected notes.
Mean local ranking time is 0.074 ms; p95 is 0.166 ms on the container. This
small synthetic set does not show whether NIM will select a good connection
or give useful advice.

All 26 automated tests pass, covering source validation, two-note inference,
legacy index fallback, API retrieval, bot behavior, and the reversible-launch
evaluation regression. Rebuilt the generated
index from the canonical SQLite records: 12 notes, 12 entries, and 12 evidence
cues, with all 12 source Markdown files present. Preserved the previous index
under `data/maintenance-backups/`. Private live questions still need human
scoring using the rubric in `evals/README.md`.

## Evaluation and continuation plan

`evals/cases.jsonl` contains synthetic direct, indirect, cross-note, and no-match
cases. `evals/run_retrieval.py` compares note-summary BM25 with thought-level BM25
using gold evidence IDs and records recall, precision, diversity, and local
latency. This is a retrieval regression gate, not an answer-quality score. See
`evals/README.md` for the human synthesis rubric and private-eval handling.

After measuring this baseline, run a small, deliberate NIM evaluation over the
synthetic suite and the owner's private questions. Record latency, token usage,
call count, source validity, and human ratings for novel inference, problem fit,
actionability, and brevity. Compare old note-level retrieval, thought-level
retrieval, and the subsequent Phase 4 concept index on exactly the same questions.

Phase 4 should first deliver an incremental, rebuildable local concept index,
source-linked relationships, recurring principle extraction, and an inspection
report before changing default inference behavior. Run it in small consolidation
batches, preserve raw entries, expose relationship evidence, and require eval
improvement before adding each derived structure. The complete detailed plan is
in `phases/phase-4-personal-memory-learning.md`.


## Model provider deployment record — 2026-11-14

Replaced DeepSeek and Mistral with MiniMax M3.1 Flash and Nemotron 3 Nano Omni
Reasoning; retained Nemotron 3.5 Super and Lightning as ordered fallbacks. The
application now applies each model's documented reasoning controls, keeps
OrgThink's JSON/evidence validation, and allows up to 4096 output tokens. The
secure selector helper updates only LLM_MODELS and leaves API credentials
unchanged.

Validation: all 26 automated tests passed; the nine-case synthetic local
retrieval suite reports 1.0 thought evidence recall@5 and 1.0 precision@5.
Live NIM checks returned valid JSON for all four configured models. The service
was restarted and /health returned status=ok with Telegram polling active and
the expected model order.

A live /retrieve smoke query took 48.45 seconds and returned excerpt fallback
(mode=excerpts, three sources) instead of synthesis. This establishes that the
request path and source extraction work, but does not establish useful live
inference. The user requested stopping further comparative model evaluation and
will test each model live. Do not mark Phase 3 answer-quality acceptance complete
until the owner reviews source-grounded answers, no-match behavior, latency,
and Telegram responses.
