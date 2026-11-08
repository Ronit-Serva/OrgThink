"""Explicit live check: sends a tiny synthetic prompt to each configured model."""
import json
import os
from pathlib import Path
import shlex
import sys
import httpx

# Read protected env without printing it or placing secrets in command arguments.
for line in Path('/opt/orgthink/shared/secrets/orgthink.env').read_text().splitlines():
    if '=' in line and not line.startswith('#'):
        name, value = line.split('=',1)
        parsed = shlex.split(value)
        os.environ[name] = parsed[0] if parsed else ''
from orgthink.config import Settings
from orgthink.llm import NIMClient
client = NIMClient(Settings.load())
if not client.key:
    sys.exit('No NIM key configured.')
failed = False
for model in client.models:
    try:
        response = httpx.post(client.base_url+'/chat/completions', timeout=45,
            headers={'Authorization':f'Bearer {client.key}'}, json={'model':model,
            'messages':[{'role':'user','content':'Reply with the single word OK.'}], 'max_tokens':128, 'stream':False})
        if response.status_code != 200:
            print(f'{model}: HTTP {response.status_code}')
            failed = True
        else:
            data = response.json()
            content = data['choices'][0]['message'].get('content')
            ok = isinstance(content, str) and bool(content.strip())
            print(f'{model}: HTTP 200; '+('content received' if ok else 'empty content (check model reasoning/token budget)'))
            failed |= not ok
    except (httpx.HTTPError, KeyError, ValueError, TypeError, IndexError):
        print(f'{model}: request or response check failed')
        failed = True
sys.exit(1 if failed else 0)
