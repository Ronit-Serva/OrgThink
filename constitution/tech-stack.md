# OrgThink Tech Stack

## Technical Goal

The OrgThink stack should support a personal AI-native knowledge system that is inexpensive to run, easy to reason about, and strong on durability.

The stack is designed around four realities:

- capture must feel instantaneous,
- canonical knowledge should live in Markdown files,
- AI quality should come from hosted services instead of local model hosting,
- and the runtime must fit comfortably inside a 2 vCPU / 2 GB RAM container.

This document defines the default technical direction for the MVP and the near-term architecture it should grow into.

## System Overview

OrgThink will run as a small backend service with a Telegram bot interface.

Its responsibilities are:

- receive inbound Telegram messages,
- classify and file thoughts into topic-based Markdown notes,
- maintain wiki navigation files and retrieval metadata,
- sync canonical notes to Google Drive,
- retrieve relevant notes for a user query,
- and generate a grounded reply using hosted AI services.

The container should host orchestration and lightweight state only. Heavy inference should remain outside the container.

## Primary Stack

### Language: Python

Python is the default language for OrgThink because it offers:

- excellent support for Telegram integrations,
- mature web frameworks,
- simple Google API integration,
- strong libraries for Markdown and text processing,
- flexible AI provider SDK support,
- and fast iteration for orchestration-heavy workflows.

Python is also practical for a small single-service MVP where clarity and ecosystem fit matter more than raw throughput.

### API Framework: FastAPI

FastAPI should serve as the main application framework.

Reasons:

- lightweight and suitable for small containers,
- simple internal API and health endpoint creation,
- async-friendly for bot events and background tasks,
- clear request/response modeling,
- easy health-check and internal endpoint support,
- good fit for future observability and admin APIs.

FastAPI should expose:

- internal health endpoints,
- optional retrieval/debug endpoints for development,
- and operational endpoints if needed later.

### Bot Interface: Telegram Bot API

Telegram is the primary interaction layer for the MVP.

It should support:

- sending raw thoughts to the system,
- receiving occasional clarification questions when filing is ambiguous,
- submitting retrieval queries framed as situations or problems,
- receiving retrieval results as synthesis plus supporting notes.

The first version should be Telegram-only from a user experience perspective.

## AI Provider Strategy

### Hosted AI, Not Local Inference

The application should use hosted LLM APIs for the MVP.

This decision is driven by the infrastructure constraint:

- 2 GB RAM is still too limited for dependable local LLM hosting without major tradeoffs,
- a 2-core container is better used for orchestration, indexing, and Telegram intake than inference,
- hosted models give better quality per unit of operational complexity for early versions.

### Provider-Agnostic Abstractions

The codebase should not hard-wire the product to a single model vendor at the architectural level.

Define internal interfaces for:

- thought classification,
- note-target selection support,
- metadata and wiki-index generation,
- retrieval-time synthesis.

A single provider can be the default MVP implementation, but the rest of the system should depend on interfaces rather than vendor-specific logic.

This keeps provider changes, pricing shifts, or model substitutions from forcing a rewrite.

## Storage Strategy

### Canonical Knowledge Store: Markdown in Google Drive

The durable system of record should be Markdown files stored in Google Drive.

This choice supports the core product philosophy:

- notes stay human-readable,
- files remain under the user's control,
- the system avoids locking knowledge into a proprietary database,
- manual inspection and export remain easy.

Google Drive should be treated as the canonical long-term storage layer for notes.

### Local Runtime Storage: SQLite

SQLite should be the default local database inside the container.

Use it for:

- note registry,
- file-to-Drive ID mapping,
- wiki sync bookkeeping,
- retrieval bookkeeping,
- sync status and retries,
- provenance and audit records,
- clarification workflow state.

SQLite is appropriate because it is:

- small,
- dependency-light,
- operationally simple,
- good enough for a personal corpus,
- friendly to constrained environments.

Avoid Postgres, Redis, or queue brokers in the MVP unless a specific failure mode proves SQLite insufficient.

### Ephemeral Working Files

The container filesystem should only hold temporary working copies, caches, and indexes.

Design assumption:

- if the container disappears, the canonical note files still exist in Google Drive,
- local state can be rebuilt or replayed from sync metadata and source records.

## Note Model

### Organization Pattern: Topic-Based Notes

The core unit of knowledge should be the topic note.

Instead of creating a separate file for every capture by default, the system should try to:

- create a new topic note when a thought introduces a distinct concept,
- append to an existing topic note when the thought deepens or extends an established theme.

This creates durable conceptual notes instead of a pile of disconnected fragments.

### File Format

Each note should be a Markdown file with structured metadata.

Recommended structure:

- frontmatter or an equivalent structured metadata block,
- a stable title,
- sections for summaries, linked themes, or captured entries,
- preserved raw thought excerpts,
- timestamps and provenance markers.

The canonical wiki should also include two special Markdown files maintained by the LLM:

- `index.md`: a content-oriented catalog of the wiki, listing pages with links, one-line summaries, and optional metadata such as date, category, or source count.
- `log.md`: an append-only chronological record of wiki activity such as ingests, retrieval writebacks, and lint or maintenance passes.

The exact schema can evolve, but the format must remain easy to read without the application.

### Metadata

Each stored thought should preserve:

- raw captured text,
- capture timestamp,
- Telegram message ID,
- source chat/user identifiers,
- AI-generated summary,
- tags or themes,
- target note reference,
- note linkage metadata,
- sync status.

AI-generated metadata should enrich the thought, not replace it.

## Retrieval Stack

### MVP Retrieval Approach

Retrieval should be wiki-guided and LLM-driven rather than embedding-driven.

The MVP retrieval pipeline should combine:

- query classification by the LLM,
- `index.md`-first candidate discovery,
- optional `log.md` review for recency and chronology,
- note summary and frontmatter drill-down,
- targeted reading of the most relevant note bodies,
- final synthesis by an LLM.

This is the best tradeoff for a personal corpus at moderate scale where interpretability, compounding structure, and low operational overhead matter more than dedicated retrieval infrastructure.

### Retrieval Output

When the user asks about a situation, the system should return:

- a short synthesized answer,
- the most relevant supporting notes or snippets,
- enough traceability that the user can inspect the underlying source material.

This keeps the system useful without turning it into a black-box assistant.

### Knowledge Graph Position

Knowledge graph behavior should be designed for, but not required in the first release.

The architecture should allow future addition of:

- note-to-note links,
- extracted entities,
- principles and themes,
- graph-assisted candidate narrowing.

For MVP, retrieval can rely on topic notes plus `index.md`, `log.md`, and note-level summaries maintained by the LLM. Graph-assisted narrowing belongs in a later phase.

## Integration Stack

### Telegram Integration

Use the Telegram Bot API through polling rather than webhooks for the MVP.

Polling-first design is preferred because it:

- reduces idle resource usage,
- removes the need for public HTTPS ingress, DNS, and webhook registration,
- keeps deployment aligned with a private single-user system,
- and simplifies early operational setup under small infrastructure budgets.

### Google Drive Integration

Use the local filesystem for canonical note storage and the Google Drive API for weekly backup.

Responsibilities include:

- creating note files,
- updating existing note files,
- mapping local note identities to Drive file IDs,
- handling transient sync failures,
- verifying that writes complete successfully.

The sync system should be explicit and auditable. Silent sync loss is unacceptable.

## Internal Service Boundaries

Even in a single-container MVP, the code should be organized by capability rather than as one monolith file.

Recommended modules:

- `ingest`: receive and normalize Telegram input
- `classify`: generate metadata and identify likely note targets
- `notes`: create/update Markdown notes
- `sync`: manage Google Drive writes and reconciliation
- `index`: maintain wiki navigation files such as `index.md` and `log.md`, plus any lightweight SQLite linkage records
- `retrieve`: navigate the wiki, assemble candidate notes, and build context
- `respond`: generate final user-facing replies

These can all live in one deployable service while remaining conceptually separate.

## Background Processing

Use lightweight in-process background execution for the MVP.

Suitable options include:

- FastAPI background tasks,
- `asyncio` task orchestration,
- a small internal job runner persisted through SQLite state.

Avoid introducing Redis, Celery, RabbitMQ, or other heavy job systems in the initial version.

The asynchronous parts of the system should include:

- AI classification after capture,
- Drive synchronization,
- retry handling,
- wiki navigation file updates.

## Observability and Reliability

The baseline operational stack should include:

- structured logs,
- clear error surfaces for Telegram intake failures,
- sync retry tracking,
- processing status visibility,
- health-check endpoints,
- minimal audit trails from Telegram message to stored note.

This is a personal system, but it still needs operational trust. The user should be able to answer:

- Did the thought get stored?
- Which note did it go into?
- Did Drive sync succeed?
- Did `index.md` and `log.md` get updated?
- What notes informed this retrieval answer?

## Security and Privacy Posture

OrgThink handles private thought. The stack should reflect that.

Requirements:

- secrets stored through environment variables or a secret manager,
- minimum necessary retention of transient raw payloads,
- explicit configuration for third-party AI providers,
- no unnecessary duplicate storage of sensitive notes,
- auditability around external API use where practical.

The system should be private by default, while still acknowledging that hosted AI providers are part of the MVP architecture.

## Deployment Target

The MVP should deploy as a single container with:

- low baseline memory usage,
- small dependency surface,
- no GPU assumptions,
- no heavyweight always-on background infrastructure,
- disk usage mostly limited to SQLite, logs, and temporary working files.

Target environment:

- 2 vCPU,
- 2 GB RAM,
- persistent secret configuration,
- outbound access to Telegram, Google Drive, and AI provider APIs.

## Deferred Components

The following are intentionally out of the MVP stack:

- rich web frontend,
- multi-user auth and tenancy,
- local vector database cluster,
- embedding-based retrieval infrastructure,
- local LLM hosting,
- full graph database,
- distributed task infrastructure.

These may become useful later, but would be premature for the first version of OrgThink.


## Storage and deployment revision (2026-11-09)

This revision supersedes earlier Drive-first storage and immediate-sync requirements in this document. Canonical topic notes, `index.md`, and `log.md` live on the Ubuntu container in `ORGTHINK_KNOWLEDGE_DIR`, outside the application checkout. Capture and filing must work without Drive credentials or network access. Google Drive receives a one-way backup every week through a systemd timer; backup failure must preserve local notes and be inspectable and retryable. Local SQLite and Markdown must survive redeployments. Docker is not required on either machine. Earlier deployment validation is no longer evidence: repeat local validation and deployed phase 1 and phase 2 checks on the rebuilt installation before starting retrieval work.


## Compute-Efficient Personal Knowledge Retrieval

The retrieval target is cross-thought synthesis: recognize how distinct captured thoughts relate to a new situation and draw a concise, actionable inference with visible evidence. The system should develop an inspectable personal memory model over time, not act as a search-results paraphraser.

Start with a thought-level catalog derived locally from existing SQLite entries and Markdown: entry ID, note ID, short summary, themes, and tags. Use a small deterministic BM25 ranker on CPU plus an inspectable alias map and a bounded recent-note reserve to find candidates, then diversify the shortlist across notes. Ask the hosted model to interpret the situation, select complementary candidates, explain their connection, and synthesize a grounded recommendation. Raw thoughts remain on the container; hosted calls receive only bounded candidate metadata and selected evidence. Keep calls and context bounded and measure them.

As the corpus grows, incrementally consolidate repeated evidence into small, reviewable principles and explicit typed relationships. Store these as rebuildable, evidence-linked metadata alongside Markdown/SQLite. Do not introduce vector databases, embedding generation, always-on graph services, or larger models before evals show a need. A structured local index and model reasoning over a small shortlist are the initial resource budget.

## Retrieval Evaluation

Maintain direct, indirect, multi-note, conflict, lexical-decoy, and no-match cases with expected source thoughts and relationship rationales. Track evidence recall/precision, cross-note diversity, source correctness, human-rated inference quality, wall-clock latency, provider calls, input/output tokens, and fallback rate. Synthetic public eval data belongs in Git; private queries and personal memories stay outside it. Lexical metrics test retrieval only; a human rubric checks whether an answer found a useful connection and produced an inference that follows from the evidence.
