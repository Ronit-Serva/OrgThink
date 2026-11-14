# OrgThink

OrgThink now implements the first two roadmap phases:

- Telegram polling intake with FastAPI health and inspection endpoints
- raw update persistence before downstream processing
- stable internal capture IDs
- provenance and audit-friendly storage in SQLite
- retryable processing states across capture, filing, and sync
- deterministic topic-note Markdown rendering with YAML frontmatter
- wiki maintenance for `index.md` and `log.md`
- Drive sync metadata and internal filing/sync inspection endpoints

## Quick start

1. Create a virtual environment.
2. Install the package:

```bash
pip install -e .
```

3. Copy `.env.example` to `.env` and set the values you need.
4. Run the app:

```bash
uvicorn orgthink.main:app --host 127.0.0.1 --port 8000
```

Drive sync requires:

- `GOOGLE_DRIVE_FOLDER_ID`
- `GOOGLE_DRIVE_ACCESS_TOKEN`

## Main endpoints

- `GET /health`
- `GET /captures/{capture_id}`
- `POST /captures/{capture_id}/retry`
- `GET /notes/{note_id}`
- `GET /wiki/index`
- `GET /wiki/log`
- `GET /filing/pending`
- `GET /filing/failures`
- `POST /filing/process-pending`

## Local verification

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall src tests
```

Canonical Markdown now lives in `ORGTHINK_KNOWLEDGE_DIR` (default: `data/knowledge`). Drive is a weekly backup via `deploy/orgthink-backup.timer`; filing works offline. Run `python -m orgthink.backup` for a manual backup. See constitution/deployment.md for the native Python/systemd rebuild procedure.


## Bot and retrieval

The deployed checkout on Vishnu is `/opt/orgthink/app`. Follow
[secure setup and manual bot testing](deploy/MANUAL-BOT-TESTING.md).
`/note <thought>` forces capture; `/ask <question>` retrieves notes; `/help`
explains the workflow. `POST /retrieve` accepts `{"query":"..."}` locally.
Without hosted credentials retrieval returns saved excerpts. Configure NVIDIA NIM
for automatic intent routing, hosted filing, conceptual note selection, and
source-grounded synthesis with ordered model fallback. Detailed implementation
and acceptance records live in `phases/`.
