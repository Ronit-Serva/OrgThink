# Container validation — 2026-11-09

- Checkout: `/opt/orgthink/app`; Python 3.13 virtualenv `/opt/orgthink/venv`.
- 21 tests passed, including NIM failover, authorization failures, source-ID
  validation, conservative filing, private bot routing, and durable acknowledgements.
- Live `POST /retrieve` returned the synthetic storage note with one supporting
  excerpt. `GET /health` reports phase 3, local storage, and excerpt mode.
- The systemd application restarted successfully and is active.
- Live Telegram polling, NVIDIA credentials/model access, retrieval usefulness on
  personal questions, and real Drive backup remain unverified.
- Secrets were not copied to the checkout or committed.
