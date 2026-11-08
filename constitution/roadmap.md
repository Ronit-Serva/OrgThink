# OrgThink Roadmap

## Purpose of the Roadmap

This roadmap defines how OrgThink should progress from a focused personal MVP into a reliable AI-native knowledge system.

The roadmap is intentionally phased. Each phase should validate a specific layer of value before additional complexity is introduced.

The central rule is:

Do not add sophistication faster than the system proves it can reliably capture, store, and retrieve real thoughts.

## Phase 0: Foundation and Knowledge Model

### Goal

Define the shape of the system before building moving parts.

### Outcomes

- Repository structure is established.
- Core project documents are written.
- The canonical note model is defined.
- Service boundaries are outlined.
- Deployment assumptions are explicit.

### Decisions to lock in this phase

- Topic notes are the canonical note organization pattern.
- Markdown files are the durable knowledge asset.
- The Ubuntu container local filesystem is the source of truth for note files; Google Drive is a weekly backup.
- Telegram is the sole user interface for MVP.
- Hosted AI providers are used behind provider-agnostic interfaces.
- The deployment target is a 2 vCPU / 2 GB RAM container.
- The container is an orchestration runtime, not an inference host.

### Deliverables

- `mission.md`
- `tech-stack.md`
- `roadmap.md`
- initial repository layout plan
- note schema draft
- environment configuration plan

### Exit criteria

- The team can describe the full MVP loop end-to-end.
- There is no ambiguity about what the first version is trying to prove.

## Phase 1: Capture Pipeline

### Goal

Make thought capture reliable, fast, and traceable.

### What gets built

- Telegram bot setup
- Telegram update intake handling
- inbound message normalization
- provenance capture for each thought
- basic persistence of raw captured thought and processing state

### Required behavior

- The user sends a message to the bot.
- The system acknowledges receipt quickly.
- The raw message is stored before any AI-dependent step can fail.
- Every captured item receives a stable internal identity.
- Failures can be retried without losing the original thought.

### Why this phase matters

Without trustworthy capture, the rest of the system is irrelevant. A user will only rely on OrgThink if they believe no important thought disappears.

### Exit criteria

- A Telegram message can enter the system reliably.
- The system can show that a message was received and recorded.
- Capture remains lightweight enough for the target infrastructure.

## Phase 2: Note Filing and Markdown Storage

### Goal

Turn raw captures into structured knowledge assets.

### What gets built

- thought classification and tagging
- note-target selection logic
- new-topic-note creation
- append-to-existing-topic-note behavior
- Markdown rendering and update logic
- wiki navigation file maintenance for `index.md` and `log.md`
- Drive synchronization

### Required behavior

- The system preserves the exact raw thought text.
- AI determines whether the thought should create a new note or extend an existing one.
- The system updates `index.md` as the content-oriented catalog of the wiki on every ingest.
- The system appends to `log.md` as the chronological record of ingests and other wiki operations.
- The resulting note remains readable as plain Markdown.
- Drive receives a weekly backup of the canonical local files.
- Sync failures are visible and recoverable.

### Clarification behavior

If the system is genuinely unsure where a thought belongs, it may ask the user a short clarification question in Telegram. This should be the exception, not the norm.

### Quality bar

This phase should prefer safe storage and understandable note structure over aggressive automation. A slightly conservative filing decision is better than an opaque one.

### Exit criteria

- New thoughts reliably become topic-based notes.
- Related thoughts can be appended to existing notes.
- A human can inspect the Markdown files and understand what happened.
- Canonical files exist on persistent local storage; weekly Drive backup is independently verifiable.

## Phase 3: Retrieval MVP

### Goal

Make stored thoughts usable in real problem-solving situations.

### What gets built

- retrieval query intake through Telegram
- LLM query classification and routing
- `index.md`-first candidate discovery
- candidate note drill-down through maintained wiki pages
- context assembly for answer generation
- final synthesis plus supporting-note response format

### Required behavior

- The user can ask about a situation, problem, or decision.
- The system starts retrieval by reading `index.md` and, when useful, recent entries in `log.md`.
- The system narrows the corpus to likely relevant notes by navigating the maintained wiki structure before reading full note bodies.
- The final reply includes a short synthesis grounded in retrieved notes.
- The user also sees supporting notes or snippets, not just the answer.

### Retrieval philosophy

The system should optimize for relevance to the user's current situation, not merely literal overlap. It should help resurface principles, ideas, and learnings that matter now by using the LLM-maintained wiki structure as the first retrieval surface.

### Failure handling

If synthesis confidence is low, the system should still return the strongest relevant note excerpts rather than fabricate certainty.

### Exit criteria

- Retrieval answers feel meaningfully better than searching a Telegram chat manually.
- The system can point to the notes that informed its reply.
- The system can answer by navigating `index.md`, `log.md`, and relevant note pages without requiring embedding infrastructure.
- Latency remains acceptable for a personal assistant workflow.

## Phase 4: Structural Improvement and Graph Readiness

### Goal

Increase knowledge quality without changing the core storage philosophy.

### What gets built

- stronger note linking
- duplicate detection
- merge and split heuristics for topic notes
- extracted themes, principles, and entities
- graph-friendly metadata

### Why this phase comes later

Graph features should be added after the basic note corpus has proven useful. Otherwise the project risks over-engineering structure before validating daily usage.

### Expected gains

- better retrieval narrowing,
- less note fragmentation,
- improved concept-level navigation,
- stronger long-term organization.

### Exit criteria

- The corpus becomes easier to navigate conceptually.
- Retrieval has access to richer relationships between notes.
- The added structure improves usefulness rather than just complexity.

## Phase 5: Graph-Assisted Retrieval

### Goal

Use extracted structure to improve search precision and contextual recall.

### What gets built

- relationship-aware candidate selection
- graph-assisted narrowing before targeted note reading
- better handling of indirect conceptual matches
- improved surfacing of principles across multiple notes

### Required behavior

- Retrieval can consider linked topics, related principles, and adjacent concepts.
- The graph assists note selection but does not replace Markdown as the source of truth.
- The system remains explainable to the user.

### Exit criteria

- Graph assistance measurably improves relevant retrieval on real queries.
- The architecture remains lightweight enough to preserve deployment simplicity.

## Phase 6: Reliability, Operations, and Corpus Maintenance

### Goal

Make the system dependable for long-term daily use.

### What gets built

- replay and repair tools
- sync reconciliation workflows
- monitoring and alert-friendly logs
- backup verification
- import/export tools
- note/index rebuild utilities

### Why this matters

A personal knowledge system becomes more valuable as it accumulates history. That also means operational mistakes become more costly over time.

### Exit criteria

- The user can recover from common operational failures.
- Sync drift and processing failures are visible.
- The corpus can be repaired or rebuilt without losing trust.

## Phase 7: Experience Upgrades

### Goal

Improve the usefulness of the system once the foundation is stable.

### Candidate additions

- optional lightweight admin or search UI
- daily or weekly resurfacing of relevant thoughts
- retrieval modes such as ideas-only, principles-only, or recent-only
- better summarization views for long topic notes
- proactive synthesis around recurring themes

### Constraint

Every UX upgrade should preserve the product's core advantage:

fast capture, durable Markdown notes, and grounded retrieval from personal knowledge.

## Cross-Phase Engineering Standards

These standards apply throughout the roadmap:

- Raw thought must always be preserved.
- AI outputs must be traceable to stored source material.
- Markdown remains the durable format.
- Infrastructure choices must respect the low-resource deployment target.
- New complexity must justify itself with real user value.
- Hosted AI use should remain swappable behind internal interfaces.

## MVP Definition

OrgThink should be considered a successful MVP when all of the following are true:

- The user can capture thoughts through Telegram.
- The system stores those thoughts in topic-based Markdown notes.
- Canonical notes are persisted locally and backed up to Google Drive every week.
- The user can query the corpus through Telegram.
- The system returns a useful synthesis plus supporting notes or excerpts.
- The system runs on the target container profile without needing heavyweight infrastructure.

## Longer-Term Vision

After MVP, OrgThink should move from simple storage and recall toward becoming a high-trust personal reasoning companion.

Its long-term value will not come from generating generic answers. It will come from helping the user reuse their own accumulated insights, principles, and learnings at the right moment.


## Storage and deployment revision (2026-11-09)

This revision supersedes earlier Drive-first storage and immediate-sync requirements in this document. Canonical topic notes, `index.md`, and `log.md` live on the Ubuntu container in `ORGTHINK_KNOWLEDGE_DIR`, outside the application checkout. Capture and filing must work without Drive credentials or network access. Google Drive receives a one-way backup every week through a systemd timer; backup failure must preserve local notes and be inspectable and retryable. Local SQLite and Markdown must survive redeployments. Docker is not required on either machine. Earlier deployment validation is no longer evidence: repeat local validation and deployed phase 1 and phase 2 checks on the rebuilt installation before starting retrieval work.


## Implementation progress (2026-11-09)

Phase 1 private capture and bot replies are implemented; live owner testing is
pending. Phase 2 local Markdown filing, optional NIM classification, and weekly
backup plumbing are implemented; renewable Google authentication and live backup
acceptance remain pending. Phase 3 index-first retrieval, grounded source replies,
Telegram routing, and ordered NVIDIA model fallback are implemented; live model
availability and personal-query evaluation remain pending. Phase 4 has not begun.

See the detailed as-built plans and acceptance steps in
`phases/phase-1-implementation-record.md`,
`phases/phase-2-implementation-record.md`, and
`phases/phase-3-retrieval-mvp.md`. After implementing each future phase, add or
update its detailed implementation record with design, sequence, changed modules,
validation evidence, known limits, and remaining acceptance gates.
