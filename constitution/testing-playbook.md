# OrgThink Testing Playbook

## Purpose

This document defines how OrgThink should be tested after implementing a new feature, fixing a bug, or completing a development phase.

The goal is not just to "see if it works." The goal is to create a repeatable method that gives confidence across three different dimensions:

- correctness,
- user experience,
- and deployment reality.

For OrgThink, no single testing method is enough by itself. The recommended approach is layered:

1. automated tests,
2. local hands-on testing,
3. deployed smoke testing.

That order should be the default unless a specific situation clearly justifies something else.

## Core Principle

Use all three testing modes, but use them for different jobs.

### Automated tests

Best for:

- fast regression detection,
- verifying specific logic,
- protecting previous work from new changes,
- checking known edge cases repeatedly.

### Local manual testing

Best for:

- checking whether the feature behaves like a real user would expect,
- evaluating the flow end to end during development,
- spotting awkward UX and surprising behavior,
- inspecting local runtime state such as SQLite, logs, files, and temporary outputs.

### Live deployed testing

Best for:

- proving the containerized system actually runs in its real environment,
- catching deployment, configuration, polling, networking, path, permission, and secrets issues,
- validating the final integrated system under real conditions.

## Recommended Default Workflow

After any meaningful change, use this sequence:

1. Write or update automated tests for the feature.
2. Run the automated tests locally.
3. Run the app locally and manually exercise the feature.
4. Deploy to the container only after local confidence is good.
5. Run a short live smoke test on the deployed environment.

This is the default OrgThink verification flow.

## Why This Is the Right Order

### Start with automated tests

Automated tests are the cheapest repeatable check. They make future work safer, because they stay with the code instead of living only in memory.

If a feature cannot be tested automatically at all, that is usually a sign that:

- the boundary is unclear,
- the code may be too coupled,
- or the feature needs better interfaces.

That does not mean every behavior must be fully covered before moving on. It means new work should try to leave behind at least some durable verification.

### Then do local manual testing

A feature can pass tests and still feel wrong in practice.

OrgThink especially needs local manual testing because many of its important qualities are behavioral rather than purely algorithmic:

- does capture feel fast,
- does a retrieval answer feel grounded,
- is note structure readable,
- do failure states make sense,
- does the Telegram flow feel natural rather than noisy or awkward.

Local testing is where those questions get answered.

### Finish with deployed smoke testing

Deployment is not just a packaging step. It is a different environment with different failure modes.

For OrgThink, live testing is especially important because the real system depends on:

- environment variables,
- container file paths,
- Linux runtime behavior,
- outbound access to Telegram, Google Drive, and AI providers,
- service startup and long-running polling behavior.

Something can work perfectly on a laptop and still fail live because of environment mismatches.

## Decision Rule

If the question is "which method is better?", the answer is:

- automated tests are the best long-term safety net,
- local manual testing is the best feature reality check,
- deployed testing is the best operational proof.

So the right answer is not one of the three. It is the combination of all three in the right order.

## What to Do After Different Types of Work

### Small bug fix

Use:

1. a focused automated test that reproduces the bug,
2. local verification of the fix,
3. a lightweight deployment smoke check if the fix affects runtime behavior.

You may not need a large manual session, but you should still confirm the affected path locally.

### Internal refactor

Use:

1. existing tests plus new tests where the refactor changes boundaries,
2. local manual verification of the most important affected flow,
3. deployment smoke testing if startup, config, storage, or request flow changed.

### New feature

Use all three:

1. automated tests for the core logic,
2. local manual walkthrough of the feature,
3. deployed smoke test for the integrated path.

### End of a roadmap phase

Use all three more rigorously:

1. targeted automated tests for the phase behaviors,
2. end-to-end local testing of the phase loop,
3. deployed smoke testing with at least one real or production-like scenario.

For OrgThink, a phase should not be considered complete only because the code exists. It should also pass this verification ladder.

## Testing Standards by Layer

## 1. Automated Testing

### Goal

Prove that the feature logic works repeatedly and that future changes are less likely to break it silently.

### What should be tested automatically

Prioritize:

- pure logic,
- normalization and parsing,
- state transitions,
- idempotency behavior,
- database write expectations,
- API responses,
- retry behavior,
- failure handling that can be reproduced deterministically.

### Good automated test targets in OrgThink

Examples:

- Telegram update normalization
- duplicate update handling
- capture state transitions
- note-target selection logic
- Markdown rendering logic
- sync status transitions
- retrieval ranking helpers
- prompt assembly logic where deterministic assertions are possible

### What not to over-index on

Do not wait for perfect test coverage before moving.

The aim is durable confidence, not ceremonial completeness.

Also avoid writing brittle tests that lock in implementation details that are likely to change.

### Practical rule

For every bug fix or feature, try to leave at least one test behind that would fail if the behavior regressed.

## 2. Local Manual Testing

### Goal

Check the behavior as a user or operator would actually experience it.

### What local testing should validate

- the happy path,
- one or two realistic edge cases,
- observable outputs,
- internal state that matters,
- basic latency and usability feel.

### How to test locally in OrgThink

Depending on the phase, local testing may include:

- running the FastAPI app,
- running the Telegram polling loop locally,
- using real or mock Telegram-style payloads,
- inspecting SQLite state,
- inspecting rendered Markdown notes plus `index.md` and `log.md`,
- checking generated Markdown files,
- reviewing logs,
- verifying Drive sync behavior in a controlled environment,
- testing retrieval responses with known data.

### Why this matters for OrgThink

OrgThink is not just a backend utility. It is a thinking workflow tool.

That means correctness is necessary but not sufficient. A result can be technically valid and still not feel useful, trustworthy, or readable.

## 3. Deployed Smoke Testing

### Goal

Verify the actual deployed system works in the real environment after a change.

### What smoke testing should cover

Keep this short and high signal. It is not meant to replace deeper local testing.

Typical live checks:

- service is up,
- health endpoint responds,
- Telegram polling loop is running,
- Telegram connectivity is working,
- required secrets are present,
- database path is valid,
- one representative end-to-end feature flow works.

### Why smoke testing should stay short

If deployed testing becomes the primary place you discover basic defects, the feedback loop is too slow.

Live testing should confirm readiness, not do the main debugging work.

## The OrgThink Testing Pyramid

Think of OrgThink testing like this:

- many automated checks,
- fewer local manual walkthroughs,
- very small but important deployed smoke checks.

This keeps iteration fast without sacrificing realism.

## Recommended Verification Workflow for OrgThink

Use this workflow after each meaningful change.

### Step 1. Clarify what changed

Before testing, define:

- what behavior changed,
- what the expected user-visible outcome is,
- what could regress because of the change.

This helps choose the right tests instead of running checks mechanically.

### Step 2. Add or update automated tests

Ask:

- what logic in this change is stable enough to test automatically,
- what regression would be most painful if this broke later,
- what edge case needs to be captured now while the context is fresh.

### Step 3. Run the test suite

At minimum, run:

```bash
python -m unittest discover -s tests -v
```

If relevant, also run:

```bash
python -m compileall src tests
```

As the project grows, more commands may be added here.

### Step 4. Run the app locally

Typical local run command:

```bash
uvicorn orgthink.main:app --host 127.0.0.1 --port 8000
```

Then manually exercise the feature.

### Step 5. Inspect the important evidence

Do not stop at "the request returned 200."

Also inspect the relevant artifacts, depending on the feature:

- SQLite rows
- logs
- generated Markdown
- sync state
- retrieval evidence
- returned snippets
- error surfaces

### Step 6. Deploy only after local confidence is good

This keeps the container from becoming the main debugging environment.

### Step 7. Run a live smoke test

Verify the real deployed path with a small checklist.

## Phase-Specific Testing Guidance

The exact shape of testing should evolve with the roadmap.

## Phase 1: Capture Pipeline

### Automated tests should focus on

- normalization
- duplicate handling
- state transitions
- Telegram intake integration
- retry behavior

### Local manual tests should focus on

- sending a real Telegram message or simulating a polled Telegram update
- confirming the message is stored
- checking capture lookup
- checking the raw thought is preserved
- confirming the state advances to `ready_for_filing`

### Deployed smoke tests should focus on

- health endpoint
- polling activity
- Telegram API connectivity
- one real capture arriving in SQLite

## Phase 2: Note Filing and Markdown Storage

### Automated tests should focus on

- note-target selection logic
- new-note versus append behavior
- Markdown rendering
- raw-thought preservation in output notes
- sync status transitions

### Local manual tests should focus on

- whether the created Markdown is readable
- whether note choice feels sensible
- whether related thoughts append correctly
- whether Drive sync errors are visible

### Deployed smoke tests should focus on

- one real thought filing successfully
- Drive update success
- ability to inspect the resulting canonical note

## Phase 3: Retrieval MVP

### Automated tests should focus on

- query classification and routing
- `index.md` candidate selection behavior
- `log.md` chronology-aware retrieval behavior
- context assembly
- answer formatting

### Local manual tests should focus on

- whether answers feel relevant
- whether supporting snippets are genuinely helpful
- whether the response is grounded rather than generic

### Deployed smoke tests should focus on

- one known query against a known corpus
- response latency
- supporting evidence visibility

## Feature Completion Checklist

Use this checklist after shipping any meaningful feature.

- The intended behavior is clearly defined.
- At least one automated test was added or updated.
- The relevant automated tests passed locally.
- The feature was exercised manually in the local app.
- Important artifacts were inspected, not just HTTP success.
- The change was deployed only after local confidence was good.
- A short deployed smoke test was completed.
- Any gaps or known limitations were documented.

## Phase Completion Checklist

Use this at the end of a roadmap phase.

- The complete phase loop works, not just isolated functions.
- The core success criteria in the roadmap have been exercised.
- Tests exist for the most failure-prone and most important behaviors.
- The local app has been used in a realistic end-to-end flow.
- The deployed environment has passed a smoke test.
- Remaining limitations are explicitly documented.
- The phase has a written reference document for future sessions.

## What Counts as Good Evidence

Strong evidence includes:

- passing automated tests tied to the changed behavior,
- local end-to-end behavior matching expectations,
- visible state changes in SQLite or files,
- traceable logs,
- live smoke test success in the container.

Weak evidence includes:

- "it probably works,"
- "the server started,"
- "the endpoint returned 200 once,"
- "I tested it only after deploying."

## Common Mistakes to Avoid

### Using live deployment as the first line of testing

This is too slow and makes debugging harder.

### Relying only on automated tests

This misses UX, integration rough edges, and real workflow issues.

### Relying only on local manual testing

This creates fragile confidence and makes regressions easier to reintroduce later.

### Failing to inspect the durable artifacts

For OrgThink, the durable artifact matters:

- stored captures,
- Markdown notes,
- sync status,
- retrieval evidence.

Do not only inspect responses. Inspect what the system persisted.

### Not adding tests after fixing a bug

If a bug was painful enough to fix, it is usually painful enough to guard against in the future.

## Recommended Operating Habit

For OrgThink, the default habit should be:

- test the logic,
- test the flow,
- test the deployment.

In short:

`automated first, local second, live third`

That is the standard testing method this project should follow unless a future phase creates a strong reason to refine it.

## Current Commands

### Install dependencies

```bash
python -m pip install -e .
```

### Run tests

```bash
python -m unittest discover -s tests -v
```

### Compile-check source

```bash
python -m compileall src tests
```

### Run the app locally

```bash
uvicorn orgthink.main:app --host 127.0.0.1 --port 8000
```

## Final Recommendation

The best testing method for OrgThink is a layered method, not a single method.

Use:

1. automated tests for repeatable correctness,
2. local manual testing for real behavior and UX,
3. deployed smoke testing for operational confidence.

If forced to choose only one as the foundation, choose automated testing because it scales best and protects future development. But in practice, OrgThink should not rely on only one layer.


## Storage and deployment revision (2026-11-09)

This revision supersedes earlier Drive-first storage and immediate-sync requirements in this document. Canonical topic notes, `index.md`, and `log.md` live on the Ubuntu container in `ORGTHINK_KNOWLEDGE_DIR`, outside the application checkout. Capture and filing must work without Drive credentials or network access. Google Drive receives a one-way backup every week through a systemd timer; backup failure must preserve local notes and be inspectable and retryable. Local SQLite and Markdown must survive redeployments. Docker is not required on either machine. Earlier deployment validation is no longer evidence: repeat local validation and deployed phase 1 and phase 2 checks on the rebuilt installation before starting retrieval work.
