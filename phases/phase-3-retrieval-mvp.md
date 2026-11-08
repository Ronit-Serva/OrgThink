# Phase 3 — retrieval MVP implementation plan and record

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
3. Read canonical local `index.md` first. Parse note IDs, titles, local links,
   and summaries; rank lightweight metadata before opening full note bodies.
4. With NIM available, send up to 60 index candidates plus a bounded recent-log
   context for conceptual selection. Validate at most three returned IDs against
   the supplied candidate set. Without NIM, use conservative token overlap.
5. Resolve selected paths beneath the canonical root and read at most 16,000
   characters per selected note. Extract exact captured thoughts as supporting
   excerpts; do not generate sources from the model's memory.
6. Ask the model for up to four brief claims, each citing supplied source IDs.
   Reject unknown IDs and malformed outputs. Return visible source labels, note
   titles, relative paths, and exact excerpts with the answer.
7. If selection or synthesis fails, return matching source excerpts. With no
   supporting notes, say so. Never substitute a generic model answer.
8. Use the hosted NVIDIA chat-completions endpoint. Try the configured models in
   order, up to four, with request timeouts and an overall attempt deadline.
   HTTP failures, empty/malformed outputs, and invalid schemas trigger fallback;
   authorization failure stops the chain because all models share one key.

## Requested model order

1. `deepseek-ai/deepseek-v4.1-flash`
2. `mistralai/mistral-large-4-1t-a52b`
3. `nvidia/nemotron-3.5-super-vl-120b-a12b`
4. `nvidia/nemotron-3.5-lightning-30b-a3b`

IDs are user-specified and must be checked against actual account access. They
are configurable through comma-separated `LLM_MODELS`; no model downloads or GPU
inference run on the container. `LLM_BASE_URL` defaults to NVIDIA's HTTPS hosted
endpoint. The API key is stored only in the protected service environment.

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

1. Configure NIM using `deploy/configure-nim.py` and check all four IDs with
   `deploy/check-nim.py`. Replace unavailable IDs only with the owner's choice.
2. Save at least 10–20 representative real thoughts spanning several topics.
3. Evaluate 5–10 real questions, including indirect situations, no-match cases,
   and cross-note synthesis. Record usefulness, source correctness, and latency.
4. Re-run the Telegram checklist, including forced `/note` and `/ask` behavior.
5. Resolve any low-confidence or routing failures before marking Phase 3 done.
6. Only then plan Phase 4 linking/duplicates/merge work using observed corpus
   problems. Avoid graph infrastructure until the retrieval baseline is useful.

References: [NVIDIA hosted LLM API](https://docs.api.nvidia.com/nim/reference/llm-apis),
[Telegram Bot API](https://core.telegram.org/bots/api).

## Recorded automated/container evidence — 2026-11-09

`python -B -m unittest discover -s tests` passed all 21 tests under the
container's Python 3.13 environment. `git diff --check` passed. The restarted
service returned a successful live `POST /retrieve` response in excerpt mode
with one real on-disk synthetic test source. Polling remained disabled; no live
Telegram or NIM request is claimed by these results.
