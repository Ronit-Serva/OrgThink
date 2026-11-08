# Phase 2 Implementation Plan: Note Filing and Markdown Storage

## Purpose of This Document

This document defines the implementation plan for Phase 2 of OrgThink.

Phase 2 corresponds to "Note Filing and Markdown Storage" in [constitution/roadmap.md](/Users/mymacbook/OrgThink/constitution/roadmap.md) and builds directly on the completed Phase 1 capture pipeline documented in [phase-1-capture-pipeline.md](/Users/mymacbook/OrgThink/phases/phase-1-capture-pipeline.md).

The goal of this phase is to convert captured thoughts that already exist in SQLite as durable records into structured topic notes that are:

- readable as plain Markdown,
- safely linked to their source captures,
- incorporated into the wiki navigation files used for future retrieval,
- synchronized to Google Drive as canonical files,
- and traceable when filing or sync decisions go wrong.

This plan is intentionally detailed enough to hand off directly for implementation.

## Phase 2 Goal

Turn raw captured thoughts into structured knowledge assets without sacrificing the Phase 1 guarantees.

That means Phase 2 must preserve these properties from the existing system:

- raw Telegram updates are stored before downstream work,
- normalized capture records already exist before filing begins,
- each capture has a stable internal identity,
- retries must not silently lose the thought,
- and filing decisions must enrich the thought rather than replace it.

Phase 2 starts at the `ready_for_filing` boundary created in Phase 1.

## Summary of What Phase 2 Should Deliver

Phase 2 should add the first complete note-writing layer of OrgThink:

- provider-agnostic AI-assisted filing interfaces,
- note-target selection for create-versus-append decisions,
- topic-note creation in Markdown,
- append-to-existing-note behavior,
- maintenance of the special wiki files `index.md` and `log.md`,
- note registry and sync metadata in SQLite,
- Google Drive synchronization for canonical note storage,
- failure visibility for filing and sync problems,
- and enough internal inspection and testing to trust the workflow.

At the end of this phase, the system should be able to do the following:

1. Accept a thought that already reached `ready_for_filing`.
2. Decide whether it belongs in an existing topic note or a new one.
3. Preserve the original thought inside a readable Markdown note.
4. Update `index.md` and append the corresponding entry to `log.md`.
5. Store note and sync linkage locally in SQLite.
6. Write the canonical Markdown files to Google Drive.
7. Leave behind enough metadata and event history to inspect what happened.

## What This Phase Does Not Include

To keep the phase focused, the following remain out of scope:

- retrieval queries and answer synthesis,
- query-time note navigation,
- Telegram clarification questions during filing,
- multi-user support,
- a persistent local Markdown mirror,
- advanced replay and repair tooling,
- schema migration tooling,
- and a full reliability/operations phase beyond the minimum needed to make filing safe.

### What "defer broader reliability work" means here

This phase should add only the reliability needed to support safe filing and sync.

It should not yet try to complete all later operational concerns such as:

- bulk replay utilities,
- large repair workflows,
- backup verification,
- advanced monitoring stacks,
- durable queue infrastructure beyond the current lightweight runtime,
- or broad corpus rebuild tooling.

The implementation should still be retry-safe and auditable, but those larger operational systems belong mainly to later roadmap phases.

### What "defer retrieval" means here

Phase 2 does not yet implement:

- user retrieval questions through Telegram,
- query-time note selection from `index.md`,
- context assembly,
- or grounded synthesis responses.

Those remain Phase 3 responsibilities.

Phase 2 does, however, build the retrieval surfaces that Phase 3 depends on:

- `index.md` as the content-oriented catalog of the wiki,
- `log.md` as the chronological record of wiki activity,
- and note-level summaries and metadata that make later drill-down practical.

### What "defer in-band clarification" means here

Phase 2 should not ask Telegram follow-up questions such as:

- "Should this go into note A or note B?"
- "Did you mean this existing topic?"

Instead, uncertain filing cases should use conservative automatic behavior:

- append only when confidence is strong,
- otherwise create a new note,
- and mark the decision as low-confidence in metadata and events.

## Current Starting Point from Phase 1

The current codebase already provides:

- Telegram polling intake,
- raw update persistence in `telegram_updates`,
- normalized capture persistence in `captures`,
- event history in `capture_events`,
- a retry endpoint for captures,
- and a terminal Phase 1 success state of `ready_for_filing`.

The current implementation does not yet provide:

- note registry tables,
- note entry linkage,
- AI classification or note selection abstractions,
- Markdown rendering,
- wiki navigation file maintenance,
- Google Drive synchronization,
- or sync failure visibility.

That means Phase 2 should be implemented as a downstream extension of the existing capture model rather than a redesign of ingestion.

## Architectural Intent

### The capture boundary remains authoritative

Phase 1 already proved the system can safely receive and persist thoughts.

Phase 2 must not weaken that guarantee by introducing filing logic before durable capture persistence. Filing starts only after a capture is already in `ready_for_filing`.

### Markdown remains the durable knowledge asset

The note file is the durable user-facing artifact.

The note must remain:

- readable without the application,
- understandable when inspected in Drive,
- and useful even if the local runtime database is unavailable.

### SQLite remains the local operational registry

SQLite should remain the place for workflow and linkage state.

It should support:

- note lookup,
- capture-to-note linkage,
- special-file tracking for `index.md` and `log.md`,
- sync retries,
- Drive ID mapping,
- filing confidence,
- and event history.

### Google Drive remains the canonical file store

Drive is the source of truth for the Markdown wiki, including topic notes plus the special files `index.md` and `log.md`.

The local service may cache temporary working content, but it should not introduce a second persistent canonical note store.

### AI helps structure the note, not replace the thought

AI-generated outputs may:

- classify,
- summarize,
- tag,
- update wiki navigation files,
- and suggest note placement.

AI must not:

- replace the original thought text,
- silently discard it,
- or make opaque filing decisions with no stored rationale or trace.

## Main Phase 2 Deliverables

### 1. Filing pipeline after `ready_for_filing`

Add a dedicated Phase 2 filing service or worker that consumes captures once they reach `ready_for_filing`.

Its responsibilities should be:

- fetch the capture,
- generate filing metadata,
- select a note target,
- render the target Markdown content,
- update `index.md`,
- append to `log.md`,
- sync the resulting file to Google Drive,
- update SQLite with note and sync metadata,
- and write a readable event trail.

This can remain lightweight and in-process for now, but the workflow should be structured so retries are deterministic and future replay tooling is possible.

### 2. Provider-agnostic AI interfaces

Phase 2 should not hard-wire the codebase to a single model vendor.

Define internal interfaces for:

- thought classification,
- theme extraction,
- note-target selection support,
- note summary generation,
- wiki index entry generation,
- wiki log entry generation,
- and filing confidence output.

The first implementation may use a single hosted provider later, but the application architecture should depend on internal contracts instead of provider-specific response shapes.

### 3. Note registry and note-entry metadata in SQLite

Introduce note-focused local storage rather than trying to force all Phase 2 state into the existing `captures` table.

The system needs persistent records for:

- which note a capture was filed into,
- whether the note was newly created or updated,
- which special wiki files were updated as part of filing,
- which Drive file represents that note,
- and what sync events occurred.

### 4. Markdown note rendering

Implement a deterministic Markdown renderer for topic notes.

The generated notes must:

- preserve the exact raw captured thought text,
- remain readable by a human,
- include stable metadata,
- and be rendered consistently so tests and retries are predictable.

Phase 2 should also implement deterministic rendering rules for the two special wiki files:

- `index.md`
- `log.md`

### 5. Drive synchronization

Implement Google Drive file creation and update behavior for canonical notes.

Phase 2 should include:

- root folder targeting,
- theme-based subfolder placement,
- file creation for new notes,
- file update for existing notes,
- Drive ID persistence,
- and visible failure handling.

## Required Processing States

Phase 2 should extend the capture lifecycle beyond `ready_for_filing`.

Recommended additional states:

- `filing`
- `filed`
- `syncing`
- `synced`
- `filing_failed`

### Recommended state meanings

#### `ready_for_filing`

Phase 1 output state. The capture is durably stored and ready for the note-filing pipeline.

#### `filing`

The system is actively performing classification, target selection, and note preparation.

#### `filed`

The system has decided the note target and stored the resulting note-entry linkage locally in SQLite.

This means the filing decision exists even if Drive sync has not finished yet.

#### `syncing`

The system is actively creating or updating the canonical Markdown file in Google Drive.

#### `synced`

The note write to Drive completed successfully and the local registry reflects the current file linkage.

#### `filing_failed`

Something in filing or sync failed after Phase 1 capture succeeded.

The capture must remain recoverable, with a visible error and enough local metadata to retry safely.

## Filing Decision Model

The core product decision in Phase 2 is:

Should this thought create a new topic note or append to an existing one?

The implementation should make that decision through a structured output contract, not an unstructured LLM paragraph.

### Required structured decision fields

Each filing decision should produce at least:

- `decision_type`: `create_note` or `append_to_note`
- `proposed_title`
- `themes`
- `tags`
- `summary`
- `confidence`
- `rationale`
- `candidate_note_ids`
- `selected_note_id` when appending

### Decision rules

The system should:

- append only when the match to an existing note is strong,
- create a new note when the thought introduces a meaningfully distinct topic,
- create a new note when multiple candidates are plausible but no single one is clearly correct,
- and record the confidence and rationale regardless of outcome.

### Conservative behavior for uncertain cases

Because clarification is deferred in this phase, the system must prefer safe storage over risky automation.

That means:

- weak append confidence should not force an append,
- low-confidence thoughts should create new notes by default,
- and low-confidence decisions should be visible in SQLite and optionally in note-level metadata.

## Topic Note Selection Strategy

Note targeting should be driven primarily by local SQLite metadata and note registry lookups, not by browsing Drive directly.

Recommended flow:

1. Load the capture and its normalized text.
2. Build candidate note matches from the local note registry.
3. Ask the filing logic to compare the thought against candidate notes.
4. Decide whether to append or create.
5. Persist the decision before Drive sync begins.

This keeps Drive focused on file storage rather than acting as the operational indexing layer.

## Wiki Navigation Files

Phase 2 should treat `index.md` and `log.md` as canonical wiki files, not as optional debug artifacts.

### `index.md`

Purpose:

- give the LLM a content-oriented map of the wiki,
- list every topic note with a link and one-line summary,
- group notes by a stable category such as theme or note type,
- and provide lightweight metadata useful for later drill-down.

Recommended per-note listing fields:

- link to the note file,
- note title,
- one-line summary,
- note ID,
- updated date,
- entry count,
- optional theme/category.

Update rule:

- every successful filing operation must refresh `index.md` so the newly created or updated note is represented accurately.

### `log.md`

Purpose:

- provide an append-only chronological record of wiki changes,
- help later retrieval reason about recent additions or updates,
- and preserve an interpretable timeline of wiki evolution.

Recommended log entry contents:

- timestamp,
- operation type such as `ingest`, `append`, or `index_refresh`,
- `capture_id`,
- `note_id`,
- note title,
- a short plain-language description of what changed.

Update rule:

- every successful filing operation must append a new `log.md` entry.

### Ordering of writes

Within Phase 2, the safe operational order should be:

1. persist the filing decision in SQLite,
2. render the affected topic note,
3. render updated `index.md`,
4. append the new `log.md` entry,
5. sync the changed canonical Markdown files to Drive,
6. record final sync outcomes locally.

## Canonical Markdown Note Format

Phase 2 should standardize note files as:

- YAML frontmatter,
- followed by readable Markdown sections.

This makes the file portable while preserving structured fields that should travel with the note.

### Why use YAML and SQLite together

Both stores are needed, but for different purposes.

YAML should carry durable note metadata that belongs with the Markdown file itself.

SQLite should carry operational metadata used by the running application.

The boundary should stay explicit so implementation does not duplicate fields arbitrarily.

### Metadata that belongs in YAML

YAML should contain note-level metadata that is valuable when the file is viewed outside the app.

Recommended YAML fields:

- `note_id`
- `title`
- `slug`
- `themes`
- `created_at`
- `updated_at`
- `entry_count`
- `source`
- optional `summary`
- optional `confidence_flags`

These fields should make the note understandable and portable on its own.

### Metadata that belongs in SQLite

SQLite should contain metadata needed for workflow, indexing, idempotency, and sync control.

Recommended SQLite-only fields include:

- capture-to-note linkage,
- per-entry linkage to `capture_id`,
- Drive file IDs,
- Drive folder IDs,
- sync status,
- sync error messages,
- filing confidence values,
- filing rationale,
- event histories,
- retry counters,
- and operational timestamps not needed in the note file itself.

### Required Markdown sections

Each topic note should contain:

- `# Title`
- `## Summary`
- `## Themes`
- `## Captured Thoughts`

The wiki should also contain:

- `index.md`
- `log.md`

### Captured thought entry format

Each captured thought appended into a note should include:

- a stable `entry_id`,
- the original capture timestamp,
- the source `capture_id`,
- the raw thought text preserved verbatim,
- an optional short AI-generated summary,
- and optional tags or themes.

The original text must remain present exactly as captured in Phase 1 storage, aside from the existing normalization choices already made there.

### Rendering behavior

The renderer should be deterministic.

That means:

- the same structured note input should always produce the same Markdown output,
- section ordering should be fixed,
- frontmatter ordering should be stable,
- and retries should not generate duplicate entry blocks.

For implementation simplicity and predictability, updating an existing note should rewrite the note from structured state rather than trying to patch arbitrary body fragments in place.

## Google Drive Organization and Sync Behavior

The persistent local knowledge directory is the canonical home of the Markdown wiki. Google Drive receives a weekly backup.

### Folder layout

Use:

- one canonical Drive root folder for OrgThink notes,
- theme-based subfolders beneath that root.

Theme subfolders should be created lazily and their Drive IDs should be cached in SQLite.

### New-note sync flow

For a new note:

1. determine the target theme folder,
2. create the folder if it does not exist,
3. render the Markdown note,
4. update `index.md`,
5. append the `log.md` entry,
6. create or update the changed Drive files,
7. persist the Drive file ID and folder ID locally,
8. record the sync event.

### Existing-note sync flow

For an existing note:

1. load the structured note state,
2. render the updated full Markdown content,
3. refresh `index.md`,
4. append the `log.md` entry,
5. update the existing Drive file or files by their Drive file IDs,
6. persist the new sync timestamp and outcome,
7. record the sync event.

### Sync failure behavior

Sync failures must never be silent.

On failure, the system should:

- preserve the local filing decision,
- store the error in SQLite,
- mark the capture and note sync state clearly,
- record a sync event,
- and allow a retry path that does not duplicate note content.

### Persistent local Markdown corpus

Phase 2 must maintain the canonical local Markdown corpus on persistent storage.

Local disk may be used for:

- temporary render output,
- transient working files,
- and tests.

The durable note file is the local Markdown file on persistent container storage.

## SQLite Schema Additions

The exact SQL names can vary during implementation, but the schema should cover these concepts.

### `notes`

Purpose:

- store the local registry of topic notes.

Recommended fields:

- `note_id`
- `title`
- `slug`
- `theme_folder`
- `drive_file_id`
- `drive_parent_folder_id`
- `note_type`
- `status`
- `created_at`
- `updated_at`

This table may represent the special wiki files `index.md` and `log.md` using `note_type`, or the implementation may introduce a separate but equivalent registry table for canonical wiki-wide files.

### `note_entries`

Purpose:

- store each filed capture as an entry within a note.

Recommended fields:

- `entry_id`
- `note_id`
- `capture_id`
- `raw_text`
- `normalized_text`
- `summary`
- `themes_json`
- `tags_json`
- `captured_at`
- `filed_at`
- `confidence`

This table should enforce idempotent filing so the same `capture_id` cannot create duplicate logical note entries.

### `note_sync_events`

Purpose:

- store auditable Drive sync outcomes for note file operations.

Recommended fields:

- `id`
- `note_id`
- `action_type`
- `status`
- `detail_json`
- `error`
- `created_at`

### Optional `wiki_files` table

If representing special files inside `notes` feels awkward, introduce a dedicated table for canonical wiki-wide files.

Recommended fields:

- `wiki_file_id`
- `file_name`
- `file_type`
- `drive_file_id`
- `status`
- `created_at`
- `updated_at`

### Relationship to existing Phase 1 tables

The Phase 1 tables should remain in place:

- `telegram_updates`
- `captures`
- `capture_events`

Phase 2 should extend the event history rather than replace it.

That means `capture_events` should record filing-related events such as:

- `filing_started`
- `filing_decided`
- `note_created`
- `note_appended`
- `sync_started`
- `sync_succeeded`
- `sync_failed`

## Application and Configuration Changes

### New application responsibilities

The FastAPI application and surrounding services should now support:

- the existing capture intake path,
- the downstream filing pipeline,
- note registry inspection,
- and sync visibility.

### Configuration additions

Phase 2 should add environment settings for:

- Google Drive root folder ID,
- Google credentials path,
- provider-neutral AI configuration values,
- and optional filing worker timing controls if a polling loop is used for filing.

Expected additions may include names such as:

- `GOOGLE_DRIVE_FOLDER_ID`
- `GOOGLE_APPLICATION_CREDENTIALS`
- `LLM_PROVIDER`
- `LLM_API_KEY`
- `LLM_MODEL`

Exact names should stay aligned with the constitution and deployment docs.

### Internal operational endpoints

Phase 2 should add minimal internal endpoints for development and operations.

Recommended endpoint responsibilities:

- inspect a note by `note_id`,
- inspect the current generated `index.md` and recent `log.md` entries,
- inspect filing or sync failures,
- list captures awaiting filing,
- and expose filing/sync status through the health surface.

These are not meant to be a user-facing notes UI.

## Failure Handling Expectations

Phase 2 should assume failures will happen and make them visible.

Failure classes that must be handled explicitly:

- AI classification failure,
- note-target selection failure,
- Markdown rendering failure,
- Drive folder creation failure,
- Drive file create/update failure,
- and retry collisions.

For any failure:

- the original capture must remain intact,
- the system must record what step failed,
- the error must be inspectable,
- and a retry must be able to proceed without duplicating note content.

## Testing Plan

Phase 2 should follow the testing philosophy already defined in [constitution/testing-playbook.md](/Users/mymacbook/OrgThink/constitution/testing-playbook.md).

### Automated tests

Add automated coverage for:

- filing decision output validation,
- create-versus-append behavior,
- conservative low-confidence fallback behavior,
- note-entry idempotency,
- Markdown rendering determinism,
- `index.md` regeneration behavior,
- `log.md` append-only behavior,
- YAML frontmatter generation,
- raw-text preservation,
- note registry persistence,
- Drive sync success paths with stubs or fakes,
- and Drive sync failure handling.

### SQLite integration tests

Tests should verify:

- note records are created correctly,
- entry linkage to `capture_id` is durable,
- special-file linkage for `index.md` and `log.md` is durable,
- sync events are recorded,
- retries do not create duplicate entries,
- and a filed note can still be inspected even if sync fails.

### End-to-end local tests

Add an integration path that proves:

1. a Telegram update becomes a capture,
2. the capture reaches `ready_for_filing`,
3. Phase 2 consumes it,
4. a topic note is created or appended correctly,
5. `index.md` and `log.md` are updated correctly,
6. local registry state is updated,
7. Drive sync metadata is recorded,
8. the final state is either `synced` or an explicit failure state.

### Local manual verification

Manual checks should include:

- one new thought that creates a new note,
- one related thought that appends to the same note,
- one ambiguous thought that conservatively creates a new note,
- inspection of the resulting Markdown readability,
- inspection of `index.md` and `log.md` after each filing,
- and one forced sync failure to confirm visibility and recoverability.

### Deployed smoke testing

After deployment, verify:

- health includes filing and sync status,
- one real thought files end to end,
- one related follow-up appends correctly,
- `index.md` reflects the updated note catalog,
- `log.md` contains the new filing events,
- Drive sync succeeds,
- and failures produce visible operational state instead of silent loss.

## Exit Criteria

Phase 2 should be considered complete when all of the following are true:

- captures in `ready_for_filing` can become topic notes,
- the system can create new notes and append to existing notes,
- raw thought text remains preserved in the Markdown output,
- notes are readable as plain Markdown,
- `index.md` and `log.md` are maintained correctly,
- note and sync linkage are inspectable in SQLite,
- canonical note files exist in Google Drive,
- sync failures are visible and retryable,
- and tests cover the core filing and sync behaviors.

## Recommended Implementation Sequence

To reduce integration risk, implement Phase 2 in this order:

1. add schema changes for notes, entries, and sync events,
2. add provider-agnostic filing interfaces and structured decision types,
3. implement note-target selection against local note metadata,
4. implement deterministic Markdown rendering,
5. implement `index.md` and `log.md` generation rules,
6. implement note persistence and idempotent note-entry writes,
7. implement Google Drive folder and file sync,
8. add new states, events, and internal inspection endpoints,
9. add automated, integration, and smoke-test coverage.

This sequence keeps the internal model stable before external sync behavior is introduced.

## Final Interpretation of Phase 2

Phase 2 should be interpreted as:

Build the narrowest useful wiki-maintenance layer that turns captured thoughts into durable Markdown knowledge assets in Google Drive.

The system does not need retrieval yet.

It does need:

- safe create-versus-append decisions,
- reliable maintenance of `index.md` and `log.md`,
- visible sync behavior,
- strong traceability,
- readable notes,
- and a clean metadata boundary where Markdown plus YAML is the durable knowledge asset and SQLite is the local operational registry.


## Storage and deployment revision (2026-11-09)

This revision supersedes earlier Drive-first storage and immediate-sync requirements in this document. Canonical topic notes, `index.md`, and `log.md` live on the Ubuntu container in `ORGTHINK_KNOWLEDGE_DIR`, outside the application checkout. Capture and filing must work without Drive credentials or network access. Google Drive receives a one-way backup every week through a systemd timer; backup failure must preserve local notes and be inspectable and retryable. Local SQLite and Markdown must survive redeployments. Docker is not required on either machine. Earlier deployment validation is no longer evidence: repeat local validation and deployed phase 1 and phase 2 checks on the rebuilt installation before starting retrieval work.
