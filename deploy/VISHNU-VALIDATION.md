# Vishnu rebuild validation — 2026-11-09

The old OrgThink installation, secrets, databases, and systemd units were removed
at the user's request. Unrelated container files were preserved.

Fresh layout:

- Git checkout: `/opt/orgthink/app` (includes local uncommitted source work)
- Virtual environment: `/opt/orgthink/venv` (Python 3.13)
- Canonical notes: `/opt/orgthink/shared/knowledge`
- SQLite: `/opt/orgthink/shared/data/orgthink.db`
- Environment: `/opt/orgthink/shared/secrets/orgthink.env` (mode 0600)
- Service: `orgthink.service`, enabled and running as `orgthink`

Validation:

- All 9 tests passed on Ubuntu.
- Live localhost HTTP health returned success with local storage enabled.
- A clearly marked synthetic deployment thought was captured and filed locally.
- Reprocessing that update and capture did not duplicate the note entry.
- The stored capture survived an application service restart.
- GitHub `ls-remote origin HEAD` succeeded as the service user.

The synthetic test note remains in the fresh corpus for inspection. Live Telegram
polling starts disabled. Backup units are installed; the timer remains disabled
until renewable Drive authentication is configured and a real backup is verified.
No source changes have been pushed to GitHub.

Connect with `ssh-menu Vishnu`, then use:

```bash
cd /opt/orgthink/app
runuser -u orgthink -- git status --short
runuser -u orgthink -- /opt/orgthink/venv/bin/python -B -m unittest discover -s tests
curl --fail http://127.0.0.1:8000/health
```
