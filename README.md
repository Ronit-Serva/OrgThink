# OrgThink

Phase one of OrgThink implements the capture pipeline described in the constitution:

- Telegram polling intake with FastAPI health and inspection endpoints
- raw update persistence before downstream processing
- stable internal capture IDs
- provenance and audit-friendly storage in SQLite
- retryable processing state for later note-filing work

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

## Main endpoints

- `GET /health`
- `GET /captures/{capture_id}`
- `POST /captures/{capture_id}/retry`

## Local verification

```bash
python -m unittest discover -s tests -v
python -m compileall src tests
```
