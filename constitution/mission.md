# OrgThink Mission

## Objective

OrgThink exists to turn scattered personal thoughts into a durable, structured, and retrievable system for better thinking.

The project is built around a simple human reality: important ideas do not arrive on schedule. They appear while walking, working, solving a problem, reading, or reflecting. The easiest way to preserve them is often the lowest-friction channel available in the moment. For this project, that channel is Telegram.

OrgThink's mission is to let a person capture thoughts as naturally as sending themselves a message, while ensuring those thoughts do not disappear into an unsearchable chat history. Instead, each captured thought should become part of a living knowledge base that is organized, portable, inspectable, and useful later when the person needs help thinking through a new situation.

## The Problem

Telegram self-messages are excellent for capture and terrible for long-term recall.

The current workflow solves only the first half of the problem:

- It makes thought capture fast enough to happen consistently.
- It preserves raw ideas before they are forgotten.

But it fails at the second half:

- Messages accumulate as an unstructured stream.
- Related thoughts remain disconnected from one another.
- Retrieval depends on memory, scrolling, or vague search.
- Valuable principles and learnings become practically unavailable at the moment they are needed most.

OrgThink exists to solve the second half without sacrificing the first.

## Core Mission Statement

OrgThink should make it easy to:

- capture thoughts instantly,
- organize them into meaningful long-term notes,
- preserve the original wording and context of the thought,
- retrieve relevant ideas for a real problem or situation,
- connect thoughts from different times and topics into useful, traceable inferences,
- and keep the resulting knowledge base human-readable and under the user's control.

The system should act like an intelligent layer around personal notes, not a black box that traps knowledge inside a proprietary interface.

## Who It Is For

The initial product is designed for a single private user managing a personal knowledge base.

The architecture should remain aware that multi-user support may be introduced later, but the first version should optimize aggressively for the personal use case:

- one user,
- one Telegram bot interaction surface,
- one private knowledge base,
- one opinionated workflow focused on speed and usefulness.

## What Success Looks Like

OrgThink is successful when the user can trust it for both capture and recall.

That means:

- Capture is fast enough that using the system feels easier than postponing a thought.
- The original thought is never lost, even if AI classification is imperfect.
- Thoughts are stored in clean Markdown notes that remain usable outside the application.
- The system can decide when to create a new note and when to add to an existing topic note.
- Retrieval should use several of the user's own thoughts together, make their relationships clear, and produce implications the source notes do not already spell out.
- Retrieval recognizes underlying problems and brings together relevant thoughts even when they use different words.
- Answers draw a clear line from multiple supporting thoughts to an explicit, useful inference.
- Answers add a practical implication instead of mainly paraphrasing the notes.
- The system distinguishes what the user directly wrote from its own inference and cites the thoughts behind each.
- Responses are grounded in the user's own stored thoughts, with visible supporting notes or excerpts.
- The system remains lightweight enough to run on modest infrastructure.

## Product Principles

### 1. Frictionless capture comes first

If capture becomes slow, rigid, or demanding, the system fails at the point of highest leverage. The product must respect the reality that important thoughts often arrive in contexts where the user cannot fill out forms or navigate interfaces.

### 2. Raw thought must be preserved

The original captured text is the source material. AI may summarize, tag, link, or reorganize it, but must not replace or silently overwrite the original thought.

### 3. Markdown is the durable asset

The long-term value of the system is the knowledge base itself. That knowledge must live in a portable, human-readable format that can be inspected, edited, exported, and reused without dependence on the application.

### 4. AI adds structure, not lock-in

LLMs are used because they help classify, relate, maintain, and retrieve ideas better than manual workflows alone. But the value should remain in the notes, metadata, indexes, and links, not in hidden internal state that only one vendor can interpret.

### 5. Retrieval should be situation-aware

The user is not only looking for a matching sentence. They are looking for thoughts that matter to a present problem. The system must optimize for situational relevance, synthesis, and grounded recall.

### 6. Traceability matters

When the system produces a helpful answer, the user should be able to see which notes, snippets, or stored thoughts informed it. Trust increases when the system can show its grounding.

### 7. Privacy should be deliberate

This is a personal thinking system. The knowledge base may include sensitive ideas, beliefs, observations, and strategic judgments. The system should minimize unnecessary exposure, make third-party dependencies explicit, and treat private thought as valuable data.

### 8. Lightweight infrastructure is a feature

The system should run reliably on a modest deployment target, currently a 2 vCPU / 2 GB RAM container. This constraint is not incidental; it is part of the design philosophy. Heavy infrastructure should be avoided unless it clearly unlocks value that simpler approaches cannot provide.

## MVP Mission

The MVP must prove one complete loop:

1. The user sends a thought to a Telegram bot.
2. The system stores that thought in a relevant Markdown note, either by creating a new topic note or appending to an existing one.
3. The system updates the wiki navigation files that help future retrieval, especially `index.md` and `log.md`.
4. The note is persisted to the canonical knowledge base in Google Drive.
5. Later, the user asks about a situation or problem.
6. The system retrieves the most relevant thoughts from the knowledge base by navigating the maintained wiki structure.
7. The system returns a short synthesis plus the supporting notes or excerpts.

If this loop works reliably, the project has validated its core value.

## Non-Goals for the MVP

The first version is explicitly not trying to be:

- a full-featured second-brain application,
- a collaborative multi-user platform,
- a polished desktop or web note-taking interface,
- a local-model-first AI stack,
- a graph-heavy knowledge platform from day one,
- or a perfectly autonomous categorization engine.

The MVP should prioritize usefulness, trust, and operating simplicity over completeness.

## Long-Term Direction

Over time, OrgThink should evolve from a capture-and-retrieve tool into a more capable thinking companion for the user's own knowledge.

Future versions may:

- improve note linking and thematic structure,
- extract principles, entities, and recurring patterns,
- introduce graph-assisted retrieval,
- surface older thoughts at useful moments,
- and support richer ways of exploring the knowledge base.

But all of that should remain downstream of the central promise:

OrgThink helps a person remember and reuse what they already know.


## Storage and deployment revision (2026-11-09)

This revision supersedes earlier Drive-first storage and immediate-sync requirements in this document. Canonical topic notes, `index.md`, and `log.md` live on the Ubuntu container in `ORGTHINK_KNOWLEDGE_DIR`, outside the application checkout. Capture and filing must work without Drive credentials or network access. Google Drive receives a one-way backup every week through a systemd timer; backup failure must preserve local notes and be inspectable and retryable. Local SQLite and Markdown must survive redeployments. Docker is not required on either machine. Earlier deployment validation is no longer evidence: repeat local validation and deployed phase 1 and phase 2 checks on the rebuilt installation before starting retrieval work.
