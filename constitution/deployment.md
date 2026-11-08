# OrgThink Deployment

## Purpose

This document explains how to deploy OrgThink for the first time and how to keep redeploying it safely after each feature iteration.

It assumes:

- the project source lives in a private GitHub repository,
- the runtime target is a Linux LXC container,
- the application runs directly inside the LXC as a Python service,
- Telegram uses polling,
- the Ubuntu LXC's persistent local filesystem is the canonical storage layer for Markdown notes,
- Google Drive receives a weekly backup of the local knowledge base,
- hosted AI providers are used for LLM reasoning and wiki maintenance.

This is an operational runbook, not just an architecture note. The goal is repeatable deployment with low operational friction.

## Deployment Model

OrgThink is deployed as a single lightweight service inside the LXC.

The LXC is responsible for:

- running the FastAPI application,
- running the Telegram polling loop,
- storing the canonical Markdown knowledge base, SQLite state, and logs,
- holding secrets and service configuration.

The LXC is not responsible for:

- model inference,
- distributed queue processing,
- heavyweight background infrastructure.

This keeps the system aligned with the project constitution: simple local orchestration, hosted AI, and durable Markdown stored on the container with an off-container weekly Drive backup.

## Infrastructure Assumptions

The deployment plan assumes the current target resources are:

- 2 vCPU,
- 2 GB RAM,
- a Linux LXC environment,
- stable outbound internet access,
- enough persistent disk for code, logs, SQLite, and temporary working files.

These resources are sufficient for:

- FastAPI health and internal API handling,
- Telegram polling,
- SQLite-backed local state,
- lightweight background tasks,
- wiki indexing and retrieval orchestration.

They are not intended for local LLM hosting.

## Private GitHub Repository Workflow

GitHub is the source of truth for application code.

Deployment branch policy:

- `main` is the only deployment branch.
- Local changes are committed and pushed directly to `main` when ready to deploy.
- The server always pulls from `main` before restarting the service.

Recommended iteration cycle:

1. Make changes locally.
2. Test locally.
3. Commit changes.
4. Push `main` to the private GitHub repository.
5. Pull `main` on the server.
6. Restart the service.
7. Run smoke checks.

This keeps deployment simple by making `main` the single source of deployable truth.

## Prerequisites

Before the first deploy, ensure the following exist:

- a private GitHub repository for OrgThink,
- a Linux LXC container you can SSH into,
- a Telegram bot token,
- Google Drive API credentials,
- a target Google Drive folder for canonical note storage,
- API credentials for the hosted LLM provider,
- Python 3.11 or newer available on the server,
- Git installed,
- systemd available,
- SQLite available through Python or system packages.

## Recommended Server Layout

Use a stable directory layout so code, logs, and runtime state do not get mixed together.

Recommended paths:

- `/opt/orgthink/app` for the Git checkout
- `/opt/orgthink/venv` for the Python virtual environment
- `/opt/orgthink/shared/data` for SQLite and runtime files
- `/opt/orgthink/shared/knowledge` for canonical Markdown notes and wiki files
- `/opt/orgthink/shared/logs` for application logs if file logs are used
- `/opt/orgthink/shared/tmp` for temporary working files
- `/opt/orgthink/shared/secrets` for credentials files if needed

Rules:

- Code should be replaceable on every deploy.
- Runtime state should survive redeploys.
- Secrets should never live inside the git checkout.
- Service users should have the minimum file permissions necessary.

## First-Time Deployment

### 1. Prepare the server

Create a dedicated non-root user for OrgThink and prepare the base directories.

Typical tasks:

- create an `orgthink` user,
- create `/opt/orgthink`,
- create the shared directories,
- assign ownership to the service user,
- install Python, `python3-venv`, and Git.

### 2. Clone the GitHub repository

Clone the private repository into the application directory using a method the server can authenticate with, such as SSH:

```bash
git clone git@github.com:<your-username-or-org>/OrgThink.git /opt/orgthink/app
```

If the repo already exists locally, do not reclone it during future deploys. Use `git pull` instead.

### 3. Create the Python environment

Create a virtual environment outside the repo so redeploys do not recreate it from scratch.

```bash
python3 -m venv /opt/orgthink/venv
source /opt/orgthink/venv/bin/activate
```

Install dependencies from the project’s lock file or requirements file once those exist.

Examples:

```bash
pip install --upgrade pip
pip install -e /opt/orgthink/app
```

The exact install command should track the repo’s package-management choice once implemented.

### 4. Create the environment file

Store runtime configuration in a locked-down env file outside version control.

Recommended location:

- `/opt/orgthink/shared/secrets/orgthink.env`

Recommended permissions:

- owned by `orgthink`,
- readable only by the service user and administrators.

Expected environment variables should include:

- `ORGTHINK_ENV`
- `ORGTHINK_LOG_LEVEL`
- `ORGTHINK_HOST`
- `ORGTHINK_PORT`
- `ORGTHINK_SQLITE_PATH`
- `ORGTHINK_KNOWLEDGE_DIR`
- `ORGTHINK_DATA_DIR`
- `ORGTHINK_TMP_DIR`
- `ORGTHINK_LOG_DIR`
- `TELEGRAM_BOT_TOKEN`
- `GOOGLE_DRIVE_FOLDER_ID`
- `GOOGLE_APPLICATION_CREDENTIALS`
- `LLM_PROVIDER`
- `LLM_API_KEY`
- `LLM_MODEL`

Keep secrets out of GitHub and out of the repo checkout. Repository access should be limited to authorized maintainers and deployment hosts only.

### 5. Place Google credentials securely

If Google Drive credentials are provided as a JSON file, place that file in the secrets directory and point `GOOGLE_APPLICATION_CREDENTIALS` at it.

Example location:

- `/opt/orgthink/shared/secrets/google-drive-service-account.json`

### 6. Configure the systemd service

Create a systemd unit so the app starts automatically and survives reboots.

Recommended service responsibilities:

- run as the `orgthink` user,
- load the env file,
- use the project virtualenv,
- start the OrgThink process or processes needed for both internal HTTP endpoints and Telegram polling,
- restart automatically on failure,
- write logs to journald or a managed log path.

The service should point at the eventual FastAPI entrypoint for the app.

A typical command shape will look like:

```bash
/opt/orgthink/venv/bin/uvicorn orgthink.main:app --host 127.0.0.1 --port 8000
```

Use localhost binding for internal endpoints. No public domain or reverse proxy is required for MVP capture.

### 7. Start services

Enable and start the OrgThink service.

Then verify:

- the app starts cleanly,
- the polling loop starts cleanly,
- the service can reach Telegram,
- the local FastAPI service is reachable if internal endpoints are enabled.

### 8. Validate Telegram intake

Once the service is live, confirm that polling is active and can consume bot updates.

Validation should prove that:

- the bot token is valid,
- the service can fetch updates from Telegram,
- duplicate updates are handled safely,
- and a test message is persisted into the capture pipeline.

### 9. Run smoke checks

Before considering the first deploy complete, verify:

- the health endpoint returns success locally,
- the polling worker reports healthy startup,
- a test message reaches the service,
- the app can read and write SQLite state,
- Google Drive authentication succeeds,
- a test note is written to the local knowledge directory,
- weekly Drive backup can be invoked and succeeds when configured,
- logs show no immediate permission or configuration errors.

## First-Time Deployment Checklist

Use this as the minimum completion checklist:

- GitHub repo exists and is cloned
- virtualenv exists
- dependencies installed
- env file created
- Google credentials placed securely
- persistent data directories created
- systemd service installed
- Telegram polling verified
- smoke test message processed successfully

## Redeployment After Each Iteration

After each feature addition or bug fix, use the same operational flow.

### Local workflow

1. Implement and test the change locally.
2. Commit the change locally on `main`.
3. Push `main` to the private GitHub repository.

### Server workflow

1. SSH into the LXC.
2. Change to `/opt/orgthink/app`.
3. Pull the latest code from `main`.
4. Activate the virtualenv if dependency work is needed.
5. Install updated dependencies if the dependency manifest changed.
6. Apply any documented migration or rebuild step.
7. Restart the OrgThink service.
8. Check logs.
9. Run smoke checks.

Typical commands:

```bash
cd /opt/orgthink/app
git pull origin main
source /opt/orgthink/venv/bin/activate
pip install -e /opt/orgthink/app
sudo systemctl restart orgthink
sudo journalctl -u orgthink -n 100 --no-pager
```

If dependencies did not change, the install step can be skipped.

## Redeploy Decision Guide

### Code-only change

Use:

- `git pull`
- service restart
- smoke test

### Dependency change

Use:

- `git pull`
- virtualenv dependency update
- service restart
- smoke test

### Environment-variable change

Use:

- update env file
- restart service
- smoke test

If the systemd unit changed, run daemon reload before restart.

### SQLite schema or index change

Use:

- apply the project’s documented migration or rebuild step,
- verify existing runtime state is preserved,
- restart and test retrieval plus ingestion paths.

## Operational Rules

- Never store secrets in the private GitHub repository.
- Keep SQLite, logs, temp data, and credentials outside the Git checkout.
- Back up runtime state before risky upgrades.
- Preserve the local audit trail across redeploys.
- Keep any internal FastAPI endpoints bound to localhost unless a later feature creates a real need for external access.
- Use journald or a controlled log directory so failures are diagnosable after restarts.

## Rollback Workflow

If a deployment fails:

1. SSH into the server.
2. Move to `/opt/orgthink/app`.
3. Identify the last known good commit.
4. Check out that commit.
5. Reinstall matching dependencies if required.
6. Restart the service.
7. Validate health, polling activity, and a basic message flow.

Typical rollback command shape:

```bash
cd /opt/orgthink/app
git log --oneline -n 10
git checkout <last-known-good-commit>
source /opt/orgthink/venv/bin/activate
pip install -e /opt/orgthink/app
sudo systemctl restart orgthink
```

If the failed deploy included a schema or index change, the rollback steps must also account for runtime-state compatibility.

## Post-Deploy Validation

After every deployment, verify:

- service is active,
- polling loop is active,
- Telegram messages are received,
- note filing still works,
- local note storage still works and weekly Drive backup status is visible,
- retrieval still works for a known test query.

Keep a small fixed smoke-test script or checklist so each deploy is evaluated consistently.

## Future Automation

The current workflow is intentionally manual:

- the private GitHub repository stores code on `main`,
- the server pulls updates from `main`,
- the operator restarts the service.

That is the right level of complexity for the current phase of OrgThink.

Later, the project may add:

- GitHub Actions for deployment assistance,
- tagged releases,
- automated smoke tests,
- backup automation,
- alerting for polling or sync failures.

Until those are justified, manual deployment remains simpler, safer, and easier to reason about.




## Storage and deployment revision (2026-11-09)

This revision supersedes earlier Drive-first storage and immediate-sync requirements in this document. Canonical topic notes, `index.md`, and `log.md` live on the Ubuntu container in `ORGTHINK_KNOWLEDGE_DIR`, outside the application checkout. Capture and filing must work without Drive credentials or network access. Google Drive receives a one-way backup every week through a systemd timer; backup failure must preserve local notes and be inspectable and retryable. Local SQLite and Markdown must survive redeployments. Docker is not required on either machine. Earlier deployment validation is no longer evidence: repeat local validation and deployed phase 1 and phase 2 checks on the rebuilt installation before starting retrieval work.

## Rebuild and weekly backup

Install the unit files in `deploy/` into `/etc/systemd/system/`. Set
`ORGTHINK_KNOWLEDGE_DIR=/opt/orgthink/shared/knowledge` in the service environment.
Run `sudo systemctl daemon-reload`, then enable the application and timer:

```bash
sudo systemctl enable --now orgthink.service orgthink-backup.timer
sudo systemctl start orgthink-backup.service
sudo journalctl -u orgthink-backup.service -n 50 --no-pager
sudo systemctl list-timers orgthink-backup.timer
```

The weekly timer uses the server timezone and catches up after downtime. Backup
uploads local Markdown without deleting remote files. Its file-ID manifest and
last success/error live in `ORGTHINK_DATA_DIR/drive-backup.json`. Preserve that
manifest to make updates repeatable. Back up SQLite separately before upgrades.
Current Drive authentication uses `GOOGLE_DRIVE_ACCESS_TOKEN`; credentials-file
loading and automatic token refresh are not implemented. A short-lived access
token alone is insufficient for unattended weekly operation; configure renewable
authentication before declaring weekly backup deployment complete.

For local validation without consuming real Telegram updates:

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
ORGTHINK_START_POLLING=false .venv/bin/uvicorn orgthink.main:app --host 127.0.0.1 --port 8000
```

Revalidate intake, duplicate handling, create/append filing, local Markdown,
index links, retry behavior, service restart persistence, and a forced backup
failure. Retrieval checks apply only after phase 3 is implemented.
