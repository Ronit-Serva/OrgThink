# Phase 1 — implementation plan and completion record

## Status

Capture implementation and automated container validation are complete. Live
Telegram validation awaits owner token setup and the manual checklist. Do not
interpret an HTTP health response alone as proof of a functioning bot.

## Implemented sequence

1. Persist each supported raw update to SQLite before any filing or model call.
2. Normalize source text while preserving original wording, source timestamps,
   Telegram identities, and a stable capture UUID.
3. Enforce a private-chat owner ID before recording unauthorized input. Production
   polling refuses to start without `TELEGRAM_ALLOWED_USER_ID`.
4. Acknowledge durable receipt immediately; reply transport failure does not block
   processing. A second reply confirms local filing or identifies a filing error.
5. Process commands separately from note filing. `/start` and `/help` explain
   usage; `/ask` requests retrieval; `/note` forces capture, bypassing AI routing.
6. Wrap Telegram HTTP failures without exposing credential-bearing request URLs.
   Request logs are suppressed; authorization failures and webhook conflicts can
   be diagnosed through sanitized health state.
7. Provide `deploy/configure-telegram.py`: interactive hidden token entry,
   `getMe` validation, webhook check, numeric owner selection, atomic mode-0600
   environment write, and service restart. No secret enters Git or shell history.

## Boundaries and recovery

The polling process is single-instance. Updates are deduplicated by Telegram
update ID; repeated delivery does not create a second capture or note entry.
Offsets advance once an update is durably recorded. A downstream failure leaves
the capture inspectable/retryable. Replies are best effort and currently have no
persistent outbox; a failed reply is not automatically re-sent. Sending identical
text twice as two Telegram messages deliberately creates two captures.

Queries are preserved as command/query records for audit but never filed into the
knowledge corpus. Retrying a query through the thought retry endpoint is rejected.
Unsupported commands do not become notes. Photos/voice are outside this phase.
Edits are separate Telegram updates with preserved provenance, not replacements
of historical source text.

## Validation and remaining acceptance plan

Automated tests cover duplicate intake, unauthorized users, acknowledgements,
query separation, and reply failure without capture loss. The container rebuild
also verified a stored capture survives an application service restart.

Next: execute steps 1–6 of `deploy/MANUAL-BOT-TESTING.md` with the real owner.
Record the date, capture IDs, observed replies, and any filing failures. The live
phase gate remains pending until these checks pass.

## Recorded automated/container evidence — 2026-11-09

`python -B -m unittest discover -s tests` passed all 21 tests under the
container's Python 3.13 environment. `git diff --check` passed. The restarted
service returned a successful live `POST /retrieve` response in excerpt mode
with one real on-disk synthetic test source. Polling remained disabled; no live
Telegram or NIM request is claimed by these results.
