# Phase 2 — implementation plan and completion record

## Status

Local filing and scheduled-backup plumbing are implemented and tested on Ubuntu.
Hosted filing and actual weekly Drive backup are not yet acceptance-complete:
NVIDIA credentials and renewable Google authentication need live validation.

## Implemented sequence

1. Keep captures, note registry, entries, wiki snapshots, and event history in
   SQLite. A unique capture-to-entry relationship makes filing retries idempotent.
2. Decide create versus append through a provider-neutral filing engine. Local
   heuristics work offline. When `LLM_PROVIDER=nvidia_nim`, validate hosted output
   against known note IDs, bounded confidence, and safe slugged themes. Low
   confidence creates a new note; provider failure falls back to local heuristics.
3. Render deterministic Markdown with YAML frontmatter and exact raw text.
   JSON-compatible YAML scalars escape newlines and backslashes. Raw thoughts
   containing backticks get a longer enclosing fence so the original text stays
   readable and parseable.
4. Atomically replace canonical note files under `ORGTHINK_KNOWLEDGE_DIR` using
   a flushed and fsynced temporary file, then rename. Path traversal is rejected.
   Knowledge lives outside the Git checkout and survives service updates.
5. Refresh the theme-grouped `index.md` with relative local note links and append
   `log.md`. Repeated filing of an already logged capture does not duplicate its
   log entry. Capture status `stored_locally` is distinct from backup success.
6. Back up local Markdown through `python -m orgthink.backup`. Keep remote file
   IDs and last success/error in a local manifest; retries update existing files.
   Backup failure never removes or invalidates canonical local notes.
7. Install native systemd application, backup service, and weekly timer units.
   The timer catches missed schedules but remains disabled until credentials and
   a real manual backup are verified.

## Operational boundaries

Drive is a one-way Markdown copy, not a versioned archive or SQLite backup.
There is no Drive-to-local reconciliation or automatic import of external edits.
SQLite carries operational structured state; filing rewrites notes from that
state, so direct manual edits are not currently merged. Multi-file filing is not
one atomic filesystem transaction. Local retry and idempotency reduce recovery
risk but corpus repair/reconciliation remains phase 6 work. Never run concurrent
application workers against this personal MVP.

Current Google authentication accepts a short-lived access token. Automatic
refresh is not implemented; do not mark weekly unattended backup complete with
only that token. Persist the Drive manifest and knowledge directory across deploys.

## Validation and remaining acceptance plan

Tests cover create/append, raw preservation, retry without duplicate entries,
local offline storage, repeatable fake Drive uploads, YAML escaping, log retry,
provider failure, and conservative low-confidence hosted filing.

Next: validate real NIM filing, implement renewable Drive authentication for the
chosen Google account type, run a real manual backup and verify file content,
then enable the weekly timer. Document the successful run and recovery test here.

## Recorded automated/container evidence — 2026-11-09

`python -B -m unittest discover -s tests` passed all 21 tests under the
container's Python 3.13 environment. `git diff --check` passed. The restarted
service returned a successful live `POST /retrieve` response in excerpt mode
with one real on-disk synthetic test source. Polling remained disabled; no live
Telegram or NIM request is claimed by these results.
