# Secure setup and manual Telegram testing

Run commands in your own terminal. Never paste tokens into chat, command arguments,
Git, screenshots, or `echo` commands. The old deployment logged credential-bearing
HTTP URLs; rotate that old bot token in BotFather before putting a fresh token here.
New HTTP error handling suppresses credential-bearing URLs.

## 1. Configure the private bot on Vishnu

```bash
ssh-menu Vishnu
/opt/orgthink/venv/bin/python /opt/orgthink/app/deploy/configure-telegram.py
```

The SSH session currently lands as root. If using another administrator account,
run the helper with sudo. Paste the BotFather token only at its hidden prompt.
The helper verifies `getMe` and checks for a webhook. For owner ID discovery,
leave the numeric ID blank, send `/start` to the bot in a private chat, then select
your own displayed ID. Unauthorized accounts are ignored without storing their
messages or returning private content.

The helper updates `/opt/orgthink/shared/secrets/orgthink.env` atomically with
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_ID`, and
`ORGTHINK_START_POLLING=true`, sets mode 0600, and restarts the app. Stop any other
poller using this token. If a webhook exists, remove it deliberately before using
polling; the helper will not delete it for you.

## 2. Verify startup

```bash
systemctl is-active orgthink.service
curl --fail --silent http://127.0.0.1:8000/health
```

Expect `telegram_polling.running=true`; allow one poll cycle and inspect
`last_error`. A bad token, webhook, or second poller must be resolved before
continuing. The health HTTP status alone does not prove Telegram is working.

## 3. Check capture and local files

In the bot's private chat send:

```text
/note Before a production release, keep a rollback checklist ready.
```

Expect a receipt with capture ID, followed by local filing confirmation. Copy the
ID and inspect it locally (replace the example placeholder):

```bash
curl --fail http://127.0.0.1:8000/captures/CAPTURE_ID
find /opt/orgthink/shared/knowledge -name '*.md' -type f
```

Expect `stored_locally`, exact original text in the note, an index link that
resolves, and one log entry. `/note` remains in the original raw source text.
Repeat a related thought to check append behavior; filing is conservative, so
ambiguous messages may create a new note. Inspect results rather than assuming
all related wording must append.

## 4. Check retrieval and commands

```text
/ask What should I prepare before a production release?
/ask What do I know about underwater basket weaving?
/help
```

Expect the first answer to include a saved excerpt and source note path. In
excerpt mode, no model synthesis is claimed. The unrelated query should say no
supporting notes were found. `/help` and `/ask` must not create topic notes.
Send a message from another Telegram account, if available: expect no reply and
no new capture. Re-sending identical text as a new message is not an idempotency
test; it is a second legitimate capture.

## 5. Check persistence and failure visibility

```bash
systemctl restart orgthink.service
curl --fail http://127.0.0.1:8000/captures/CAPTURE_ID
curl --fail http://127.0.0.1:8000/filing/failures
```

The old capture and Markdown must survive. If filing failed, inspect the capture
and use `POST /captures/CAPTURE_ID/retry` only for thoughts. This endpoint rejects
command/query records. Prefer automated fault tests rather than deleting live
notes or revoking filesystem permissions for a manual failure test.

## 6. Configure and test hosted NIM

```bash
/opt/orgthink/venv/bin/python /opt/orgthink/app/deploy/configure-nim.py
/opt/orgthink/venv/bin/python /opt/orgthink/app/deploy/check-nim.py
```

Paste the NVIDIA key at the hidden prompt. The second command sends a tiny
synthetic request to each exact model ID and prints status only. Check model
availability first. Then repeat `/ask` and compare every claim with its excerpts.
Also test a plain question (automatic routing) and `/note` (forced capture).
When providers fail, matching excerpts should still be returned; capture must
continue through local heuristic filing. Note observed latency and poor matches.

## 7. Record acceptance evidence

Record date, capture IDs, model availability results, source correctness, and any
failure in the phase implementation records. Live bot/model checks remain pending
until actually performed. Weekly Drive backup has its own authentication gate;
local capture does not depend on it. Never include tokens in the evidence.

Telegram method details: https://core.telegram.org/bots/api
NVIDIA hosted API: https://docs.api.nvidia.com/nim/reference/llm-apis


## Restart readiness

The systemd unit now waits for localhost HTTP health through `ExecStartPost`.
A successful `systemctl restart orgthink.service` therefore means the HTTP server
is ready for the next curl command. This verifies HTTP readiness, not Telegram
or NIM connectivity; inspect those separately in `/health`.
