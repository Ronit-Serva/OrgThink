# Phase 1 Reference: Capture Pipeline

## Purpose of This Document

This document records what was implemented for Phase 1 of OrgThink so future development sessions can continue without needing to reverse-engineer the codebase or rely on memory.

Phase 1 corresponds to the "Capture Pipeline" in [constitution/roadmap.md](D:/Programming/OrgThink/constitution/roadmap.md). The implementation is designed to stay aligned with the product direction in [constitution/mission.md](D:/Programming/OrgThink/constitution/mission.md), the technical constraints in [constitution/tech-stack.md](D:/Programming/OrgThink/constitution/tech-stack.md), and the runtime assumptions in [constitution/deployment.md](D:/Programming/OrgThink/constitution/deployment.md).

The central goal of this phase was to make thought capture:

- reliable,
- fast,
- traceable,
- retryable,
- and safe even when later processing steps fail.

This phase deliberately stops before AI filing, note creation, Google Drive sync, embeddings, or retrieval logic. Those belong to later roadmap phases.

## Summary of What Was Implemented

Phase 1 produced a small FastAPI-based backend service with the following capabilities:

- a Telegram polling worker for inbound updates,
- Telegram update normalization for text-bearing messages,
- immediate raw update persistence in SQLite,
- separate structured capture persistence for supported text thoughts,
- stable internal capture IDs,
- provenance capture tied to Telegram metadata,
- explicit processing states,
- a basic retry mechanism,
- health and inspection endpoints,
- lightweight in-process background advancement from initial receipt to a "ready for filing" state,
- local tests covering normalization, idempotency, state progression, and polling-driven capture flow.

The implementation is intentionally lightweight and appropriate for the container profile defined in the constitution.

## Files Added or Updated

### Project bootstrap and documentation

- [pyproject.toml](D:/Programming/OrgThink/pyproject.toml)
- [.env.example](D:/Programming/OrgThink/.env.example)
- [README.md](D:/Programming/OrgThink/README.md)

### Application code

- [src/orgthink/__init__.py](D:/Programming/OrgThink/src/orgthink/__init__.py)
- [src/orgthink/config.py](D:/Programming/OrgThink/src/orgthink/config.py)
- [src/orgthink/db.py](D:/Programming/OrgThink/src/orgthink/db.py)
- [src/orgthink/telegram.py](D:/Programming/OrgThink/src/orgthink/telegram.py)
- [src/orgthink/capture.py](D:/Programming/OrgThink/src/orgthink/capture.py)
- [src/orgthink/polling.py](D:/Programming/OrgThink/src/orgthink/polling.py)
- [src/orgthink/main.py](D:/Programming/OrgThink/src/orgthink/main.py)

### Tests

- [tests/test_capture_pipeline.py](D:/Programming/OrgThink/tests/test_capture_pipeline.py)

## Architectural Intent

The phase-one implementation follows a specific architectural interpretation of the roadmap and stack documents.

### The system is capture-first

The most important rule in this phase was:

Store the inbound thought before any downstream logic can lose it.

That means the service records the raw Telegram update payload immediately in SQLite, even before deciding whether the message is supported for capture.

### The system distinguishes between "raw update recorded" and "capture created"

This distinction matters:

- `telegram_updates` stores the raw Telegram update payload and records that the system successfully received it.
- `captures` stores a normalized, structured thought record only for supported text-bearing messages.

This split was intentional because the roadmap emphasizes both reliability and traceability. It should be possible later to answer:

- did Telegram send this update,
- was the raw payload preserved,
- did it become a usable thought capture,
- and if not, why not.

### The system is prepared for later phases without implementing them yet

Phase 1 does not perform note filing or AI work, but it does leave a clear handoff point for Phase 2:

`ready_for_filing`

That state means:

- the thought was received,
- normalized,
- stored with provenance,
- and is ready for future classification and note-target selection logic.

## Repository-Level Decisions

### Packaging

The service uses a `src/` layout with a minimal `pyproject.toml`.

Dependencies currently declared:

- `fastapi`
- `uvicorn[standard]`
- `httpx`

`httpx` was added because the HTTP integration test uses FastAPI and Starlette's test client, which depends on it.

### Testing approach

Tests use the standard library `unittest` instead of `pytest`.

This was a practical decision at implementation time because:

- `pytest` was not already installed,
- the phase did not require advanced test features,
- and `unittest` keeps the verification story simple in constrained or fresh environments.

Future sessions may switch to `pytest` if the team wants that, but nothing in the current phase depends on it.

## Runtime Configuration

Configuration lives in [src/orgthink/config.py](D:/Programming/OrgThink/src/orgthink/config.py).

### Implemented settings

The following environment variables are currently supported:

- `ORGTHINK_ENV`
- `ORGTHINK_LOG_LEVEL`
- `ORGTHINK_HOST`
- `ORGTHINK_PORT`
- `ORGTHINK_SQLITE_PATH`
- `ORGTHINK_DATA_DIR`
- `ORGTHINK_TMP_DIR`
- `ORGTHINK_LOG_DIR`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_POLL_TIMEOUT_SECONDS`
- `TELEGRAM_POLL_RETRY_DELAY_SECONDS`

### Notes on configuration behavior

- Configuration is loaded through a small dataclass-based loader rather than Pydantic settings.
- Required directories are created automatically.
- `TELEGRAM_BOT_TOKEN` is required for Telegram polling.
- `TELEGRAM_POLL_TIMEOUT_SECONDS` controls the long-poll timeout used with `getUpdates`.
- `TELEGRAM_POLL_RETRY_DELAY_SECONDS` controls how long the worker waits before retrying after a polling failure.

### Why settings were implemented this way

The choice was intentionally minimal:

- low dependency surface,
- easy to reason about,
- compatible with the deployment document,
- good enough for the current phase.

Future sessions can migrate to richer settings management if needed, but there is no immediate need yet.

## Database Design

SQLite is the local runtime store, consistent with the constitution.

Schema creation lives in [src/orgthink/db.py](D:/Programming/OrgThink/src/orgthink/db.py). The database initializes during FastAPI startup.

### Tables implemented

#### `telegram_updates`

Purpose:

- preserve every inbound Telegram update payload received by the system,
- support idempotency on `update_id`,
- provide raw auditability.

Columns:

- internal autoincrement `id`
- `update_id` as a unique Telegram identifier
- `event_type`
- `payload_json`
- `received_at`

#### `captures`

Purpose:

- store normalized thought captures for supported text-bearing events.

Columns include:

- `capture_id`
- `update_id`
- `event_type`
- `telegram_message_id`
- `telegram_chat_id`
- `telegram_user_id`
- `telegram_username`
- `telegram_chat_type`
- `captured_at`
- `message_date`
- `raw_text`
- `normalized_text`
- `text_checksum`
- `processing_state`
- `processing_error`
- `retry_count`
- `last_attempt_at`
- `created_at`
- `updated_at`

Important characteristics:

- `capture_id` is a UUID string generated internally.
- `raw_text` preserves the exact message text after leading and trailing whitespace trimming.
- `normalized_text` compacts whitespace for future processing convenience.
- a uniqueness constraint on `update_id` and `telegram_message_id` helps protect against duplicate structured capture insertion.

#### `capture_events`

Purpose:

- preserve a readable event history per capture.

This supports later debugging, reliability work, and explainability for operational issues.

Each event records:

- `capture_id`
- `event_type`
- `detail_json`
- `created_at`

### Why three tables were used

This design was chosen to keep three concerns separate:

- raw ingress audit trail,
- current structured capture state,
- historical state transition log.

That separation should make future replay and repair work easier in later phases.

## Telegram Normalization Logic

Normalization lives in [src/orgthink/telegram.py](D:/Programming/OrgThink/src/orgthink/telegram.py).

### Supported Telegram event types

The normalizer currently checks these Telegram update keys:

- `message`
- `edited_message`
- `channel_post`
- `edited_channel_post`

The roadmap describes a private personal workflow, so `message` is the main expected path. The additional event types were included because they are easy to support structurally and do not meaningfully complicate the phase.

### Supported content

Only updates containing text or caption content are turned into captures.

Currently supported content sources:

- `message.text`
- `message.caption`

Unsupported or empty content does not create a row in `captures`, but the raw update still gets recorded in `telegram_updates`.

### Normalization output

For supported messages, normalization extracts:

- Telegram update ID,
- event type,
- message ID,
- chat ID and chat type,
- sender user ID and username,
- original Telegram message timestamp,
- raw text,
- normalized text,
- SHA-256 checksum of the raw text,
- capture receipt timestamp.

### Raw versus normalized text

This distinction is deliberate:

- `raw_text` preserves the thought text as closely as practical.
- `normalized_text` gives later pipeline steps a cleaner input without destroying the original wording.

This aligns with the mission principle that raw thought must be preserved.

## Capture Flow

The main orchestration logic lives in [src/orgthink/capture.py](D:/Programming/OrgThink/src/orgthink/capture.py), the polling worker lives in [src/orgthink/polling.py](D:/Programming/OrgThink/src/orgthink/polling.py), and the FastAPI application shell lives in [src/orgthink/main.py](D:/Programming/OrgThink/src/orgthink/main.py).

### End-to-end request flow

1. Telegram produces an update for the bot.
2. The polling worker calls Telegram `getUpdates` using the configured bot token.
3. Each returned update is passed into `record_update`.
4. The raw Telegram update is inserted into `telegram_updates` using `INSERT OR IGNORE`.
5. If the update is a duplicate, the service returns a duplicate result instead of creating a second capture.
6. If the update is unsupported or empty, the service returns an accepted-but-ignored result.
7. If the update contains supported text content, a new `capture_id` is created and a structured capture row is inserted.
8. A `received` event is appended to `capture_events`.
9. The polling worker immediately advances the capture in-process.
10. The capture moves through `normalizing` to `ready_for_filing`.
11. Corresponding transition events are appended to `capture_events`.

### Important implementation property

The polling worker records and advances captures as part of the same lightweight intake loop. It does not wait for future AI or note-writing work.

This supports the product principle that capture should feel fast.

## Processing States

Current states are implicit in the code and stored as strings in the `captures` table.

### Implemented states

- `received`
- `normalizing`
- `ready_for_filing`
- `failed`
- `ignored`

### Notes on state semantics

#### `received`

The structured capture exists and has been durably stored.

#### `normalizing`

The background step has started work on the capture. In the current phase, this is mainly a state transition placeholder rather than heavy processing.

#### `ready_for_filing`

This is the phase-one success state. It means the capture is ready for the later note filing pipeline.

#### `failed`

The advancement step encountered an exception. The capture remains in the database, and `processing_error` stores the most recent failure message.

#### `ignored`

This is returned as an API response reason for unsupported or empty message content, but no `captures` row is created in that case. The raw update still exists in `telegram_updates`.

### Why `ready_for_filing` exists already

Although Phase 2 owns actual note filing, Phase 1 needed a stable output boundary so later work can begin from a clean queueable state rather than from raw Telegram update payloads.

## Idempotency and Duplicate Handling

Duplicate handling was a core concern in this phase because Telegram may redeliver or re-expose the same update, and future infrastructure may occasionally resend the same payload.

### Implemented behavior

- `telegram_updates.update_id` is unique.
- The service uses `INSERT OR IGNORE` when recording the raw update.
- If an update has already been seen, the service returns a success response with `duplicate: true`.
- For duplicates, the service tries to return the existing `capture_id` and `processing_state` if a structured capture exists.

### Practical consequence

The service is designed to be safely retryable at the ingress layer without creating duplicate captures for the same Telegram update.

## Retry Behavior

Retry support is intentionally small but present.

### Endpoint

- `POST /captures/{capture_id}/retry`

### Current retry behavior

- verifies that the capture exists,
- resets state to `received`,
- clears the current error,
- increments `retry_count`,
- records a `retry_requested` event,
- schedules background advancement again.

### Important caveat

`retry_count` currently increments both when retry is requested and when a later processing failure occurs during advancement.

That means the field currently behaves more like an "attempt or retry-related counter" than a pure "manual retry count."

This is acceptable for phase one, but future sessions may want to split:

- manual retry count,
- automatic attempt count,
- failure count.

## HTTP API Surface

### `GET /health`

Purpose:

- basic service health verification.

Returns:

- `status`
- `service`
- `phase`
- `database_path`
- `telegram_polling` status including whether the worker is running, the latest processed update ID, the last poll timestamp, and the last polling error if one occurred.

### `GET /captures/{capture_id}`

Purpose:

- inspect the current stored capture and its event history.

This is mainly a development and operational visibility endpoint for now.

### `POST /captures/{capture_id}/retry`

Purpose:

- manually re-queue a stored capture for background advancement.

## FastAPI Application Shape

The application entrypoint lives in [src/orgthink/main.py](D:/Programming/OrgThink/src/orgthink/main.py).

### App factory

An explicit `create_app()` function was added so tests can create an isolated application with a temporary SQLite path and a custom polling fetcher.

This was important because:

- it avoids tying tests to the default local database,
- it keeps integration tests clean,
- it makes future environment-specific startup easier.

### Lifespan behavior

The app initializes the SQLite schema during startup through a FastAPI lifespan function and creates the polling worker there so startup can validate polling configuration in one place.

### Logging

Logging is configured with `logging.basicConfig`.

This is intentionally simple for phase one. There is not yet a structured logging layer, request correlation, or external observability integration.

## Assumptions Made During Implementation

The following assumptions were made to move Phase 1 forward without introducing unnecessary scope.

### 1. Phase 1 should not implement Telegram outgoing messages yet

The roadmap says the system should acknowledge receipt quickly. In this implementation, acknowledgement is interpreted as:

- the polling worker records the update successfully,
- the update is durably stored,
- later inspection endpoints can prove the message was recorded.

This phase does not yet send a Telegram chat reply such as "Captured." That would require outbound Telegram API calls and product decisions about message noise.

Future sessions may decide to add explicit Telegram acknowledgements if desired.

### 2. SQLite is sufficient for all current local state

No external queue, cache, broker, or database was introduced.

This aligns with the technical constitution and the intended deployment target.

### 3. In-process advancement is sufficient for phase one

Polling currently advances captures directly inside the worker loop after durable storage.

This means:

- it is lightweight,
- no extra infrastructure is required,
- and it matches the stack guidance.

It also means:

- processing is not yet separated into a durable job system,
- and it is not yet resilient to hard process death between update receipt and advancement.

Because the capture itself is stored first, this is acceptable for the phase. Later reliability work can introduce a more explicit SQLite-backed worker loop if needed.

### 4. Message text and caption are enough for MVP capture input normalization right now

Voice notes, audio transcription, photos without captions, documents, and forwarded metadata were not implemented in this phase.

That was intentional to keep the first capture path reliable and small.

### 5. One-user private workflow is assumed

The mission explicitly optimizes for a single private user in the MVP.

The current schema still records user and chat identifiers, but there is no multi-user authorization model or tenancy logic.

### 6. Deployment assumptions are polling-first

The current implementation matches the updated constitution by using Telegram polling for MVP intake. That removes the need for a public domain and keeps deployment aligned with a private single-user setup.

The Python code itself is portable. No Windows-only runtime dependency was introduced intentionally.

### 7. The current database may contain development artifacts

Because config auto-creates local data directories, development runs created:

- `data/`
- `logs/`
- `tmp/`

These are runtime artifacts, not product features.

Future repo hygiene may want `.gitignore` rules for these if Git is introduced later.

## Verification Performed

The following validation was completed after implementation.

### Static and syntax-level verification

- `python -m compileall src tests`

### Test suite

- `python -m unittest discover -s tests -v`

### Test coverage currently included

#### Normalization test

Verifies:

- raw text preservation,
- whitespace-compacted normalized text,
- provenance extraction for chat and user IDs.

#### Idempotency test

Verifies:

- duplicate Telegram updates do not create duplicate captures,
- duplicate responses return the original `capture_id`.

#### State progression test

Verifies:

- a stored capture can advance from `received` to `ready_for_filing`,
- event history records the state transitions.

#### HTTP integration test

Verifies:

- the FastAPI app exposes health and capture inspection paths,
- the polling worker can process a fetched update,
- the in-process advancement path completes,
- the capture can be looked up through the API,
- stored `raw_text` remains inspectable.

## Known Limitations

These are not necessarily bugs. Most are conscious boundaries of the phase.

### No Telegram outbound acknowledgement message

The system currently acknowledges receipt through durable capture state, not by sending a Telegram reply.

### No durable worker queue beyond persisted state

If the process dies after recording the capture but before the background task runs, the capture remains stored, but nothing automatically resumes it yet.

This is a likely candidate for improvement in later phases or in the reliability phase.

### No replay utility yet

There is no CLI or endpoint yet to scan captures stuck in `received` or `failed` and resume them in bulk.

### No AI processing yet

There is no:

- classification,
- topic selection,
- metadata generation,
- or note filing.

That is intentional and should stay in Phase 2 work.

### No Google Drive integration yet

Drive sync is not part of the current codebase.

### No retrieval or indexing yet

There is no retrieval corpus logic, embeddings, note search, or synthesis.

### No schema migration tooling yet

The app creates schema on startup, but there is no migration framework.

Given the project is still in the earliest stage, this was acceptable. Future sessions should revisit this once schema changes become more frequent.

### No full structured logs yet

The app uses standard logging but does not yet emit a fully structured JSON event stream.

## Why the Implementation Is Still Useful Despite the Gaps

Even with the deliberate limitations, the phase proves the core promise that mattered most:

- a Telegram update can enter the system,
- the raw input is stored before downstream work,
- a stable internal identity is assigned,
- provenance is preserved,
- duplicate deliveries are handled safely,
- and the system can show that the thought was recorded and moved into a state ready for later filing.

That is exactly the layer of value Phase 1 was meant to validate.

## Practical Guidance for Future Development Sessions

### If continuing into Phase 2

The natural starting point is:

- consume captures in `ready_for_filing`,
- add classification and note-target selection interfaces,
- preserve `raw_text` in any resulting Markdown note structure,
- keep Google Drive as the canonical note store,
- update local SQLite state with note linkage and sync outcomes.

### Recommended near-term additions

These are likely the next most useful pieces:

- explicit note-filing interfaces and abstractions,
- note registry tables,
- Drive file ID mapping,
- Markdown rendering logic,
- replay tooling for stuck captures,
- stronger processing worker semantics if background-task durability becomes a concern.

### Guardrails to preserve

Future sessions should avoid breaking these properties:

- raw Telegram payload must remain stored first,
- original thought text must remain available,
- later AI outputs must enrich rather than replace the raw thought,
- duplicate update delivery must remain safe,
- low-infrastructure assumptions should remain intact.

## Open Design Questions Left Intentionally Unresolved

These were not blockers for Phase 1, but they will matter later.

### Should the bot send a human-visible Telegram confirmation?

Possible options:

- no reply unless there is ambiguity or failure,
- always send a short acknowledgement,
- make acknowledgements configurable.

### Should the system persist every unsupported content type in a richer normalized form?

Right now unsupported content is only preserved as a raw Telegram update payload.

### Should background advancement become a durable SQLite-backed job runner before Phase 2 grows?

The answer depends on how much note filing complexity is added and how important crash-resume behavior becomes immediately.

### Should phase-specific documentation be accompanied by schema diagrams or sample payloads?

Not necessary yet, but potentially helpful as the system grows.

## Reference Commands

### Install dependencies

```bash
python -m pip install -e .
```

### Run the app

```bash
uvicorn orgthink.main:app --host 127.0.0.1 --port 8000
```

### Run tests

```bash
python -m unittest discover -s tests -v
```

### Compile-check source

```bash
python -m compileall src tests
```

## Final Phase 1 Interpretation

The implementation interprets Phase 1 as:

Build the narrowest useful backend that proves trustworthy capture.

That proof now exists in code. The system is not yet a complete OrgThink product, but it has a real and test-backed polling ingestion core that later phases can build on directly.


## Storage and deployment revision (2026-11-09)

This revision supersedes earlier Drive-first storage and immediate-sync requirements in this document. Canonical topic notes, `index.md`, and `log.md` live on the Ubuntu container in `ORGTHINK_KNOWLEDGE_DIR`, outside the application checkout. Capture and filing must work without Drive credentials or network access. Google Drive receives a one-way backup every week through a systemd timer; backup failure must preserve local notes and be inspectable and retryable. Local SQLite and Markdown must survive redeployments. Docker is not required on either machine. Earlier deployment validation is no longer evidence: repeat local validation and deployed phase 1 and phase 2 checks on the rebuilt installation before starting retrieval work.
