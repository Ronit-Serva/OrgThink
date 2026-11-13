"""Apply the repository NIM model order without reading or changing API keys."""
import os
from pathlib import Path
import pwd
import subprocess
import sys

from orgthink.llm import DEFAULT_MODELS
from orgthink.local_storage import atomic_write

if os.geteuid() != 0:
    sys.exit('Run as root on Vishnu.')
path = Path('/opt/orgthink/shared/secrets/orgthink.env')
if not path.is_file():
    sys.exit('Protected NIM environment file is missing.')

lines = path.read_text().splitlines()
updated = []
found = False
for line in lines:
    if line.partition('=')[0].strip() == 'LLM_MODELS':
        if not found:
            updated.append('LLM_MODELS=' + ','.join(DEFAULT_MODELS))
            found = True
    else:
        updated.append(line)
if not found:
    updated.append('LLM_MODELS=' + ','.join(DEFAULT_MODELS))

atomic_write(path, '\n'.join(updated) + '\n')
user = pwd.getpwnam('orgthink')
os.chown(path, user.pw_uid, user.pw_gid)
os.chmod(path, 0o600)
subprocess.run(['systemctl', 'restart', 'orgthink.service'], check=True)
print('NIM model order applied; service restarted. API credentials were left unchanged.')
