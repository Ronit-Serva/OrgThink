# OrgThink working environment

The primary development checkout is on the Ubuntu container Vishnu at
`/opt/orgthink/app`. Connect with `ssh-menu Vishnu`; the SSH session currently
lands as root. The local checkout may lag container work. Inspect the remote
Git state before editing or deploying; never overwrite uncommitted work.

Run application and Git operations as the `orgthink` user. Python environment:
`/opt/orgthink/venv`. Use one systemd application worker, without Docker.
Canonical Markdown, SQLite, and secrets are outside the checkout under
`/opt/orgthink/shared`. Do not print or copy the service environment into tool
output. Never pass credentials in shell command arguments or commit them.

After implementing each phase, write a detailed implementation record under
`phases/` describing design, sequence, modules, validation evidence, limits,
and outstanding acceptance checks. Follow `constitution/roadmap.md`. Do not
mark live Telegram, NIM, or Drive acceptance complete based only on fakes.

The deployed secure setup helpers and manual checklist are in `deploy/`.
Telegram and NVIDIA keys are entered interactively by the user on the container.
