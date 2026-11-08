# Local validation — 2026-11-09

- Installed project into a Python 3.11 virtual environment with `pip install -e .`.
- `python -B -m unittest discover -s tests`: 9 tests passed.
- Coverage includes capture normalization/idempotency, polling, filing create/append,
  storage failure handling, offline local Markdown writes, repeatable fake Drive
  backup, and backup configuration error recording.
- Started Uvicorn with polling disabled and isolated data under
  `/private/tmp/orgthink-smoke`; `GET /health` returned HTTP 200, `status: ok`,
  `storage.mode: local`, and `telegram_polling.running: false`.
- `git diff --check` passed.

No live Telegram intake or real Google Drive backup was performed. Weekly systemd
units are provided but have not been executed on Ubuntu. Deployment testing was
deferred at the user's request; earlier deployment results must be revalidated
before treating phase 1 or phase 2 as deployed.

Unattended Drive backup requires renewable credentials. The current client uses
an access token without refresh support. Until that is configured, the timer is
prepared but weekly real-world backup is not validated.
