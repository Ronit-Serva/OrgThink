"""Validate availability and JSON behavior for every configured NVIDIA NIM model."""
import os
from pathlib import Path
import shlex
import sys

# Read protected env without printing it or placing secrets in command arguments.
for line in Path('/opt/orgthink/shared/secrets/orgthink.env').read_text().splitlines():
    if '=' in line and not line.startswith('#'):
        name, value = line.split('=', 1)
        parsed = shlex.split(value)
        os.environ[name] = parsed[0] if parsed else ''

from orgthink.config import Settings
from orgthink.llm import NIMClient

settings = Settings.load()
configured = NIMClient(settings)
if not configured.key:
    sys.exit('No NIM key configured.')

failed = False
for model in configured.models:
    client = NIMClient(settings)
    client.models = [model]
    try:
        def validate(data):
            if data.get('status') != 'ok':
                raise ValueError('Unexpected JSON result')
            return data
        client.complete_json(
            'Return exactly the JSON object {"status":"ok"}.',
            {'purpose': 'synthetic model availability and JSON-format check'},
            validate,
        )
        print(f'{model}: available; valid JSON')
    except RuntimeError:
        print(f'{model}: unavailable or invalid response')
        failed = True
sys.exit(1 if failed else 0)
