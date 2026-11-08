"""Set hosted NVIDIA credentials without shell arguments or history."""
import getpass
import os
from pathlib import Path
import pwd
import subprocess
import sys
from orgthink.local_storage import atomic_write
from orgthink.llm import DEFAULT_MODELS

if os.geteuid() != 0 or not sys.stdin.isatty():
    sys.exit('Run interactively as root (or sudo) on Vishnu.')
key = getpass.getpass('NVIDIA NIM API key (hidden): ').strip()
if not key or any(character.isspace() for character in key) or any(c in key for c in "\"'\\"):
    sys.exit('Invalid key format; nothing saved.')
path = Path('/opt/orgthink/shared/secrets/orgthink.env')
values = {'LLM_PROVIDER':'nvidia_nim', 'LLM_API_KEY':key,
          'LLM_BASE_URL':'https://integrate.api.nvidia.com/v1', 'LLM_MODELS':','.join(DEFAULT_MODELS)}
lines = [line for line in path.read_text().splitlines() if line.split('=',1)[0] not in values]
lines.extend(f'{name}={value}' for name,value in values.items())
atomic_write(path, '\n'.join(lines)+'\n')
user = pwd.getpwnam('orgthink')
os.chown(path, user.pw_uid, user.pw_gid)
os.chmod(path, 0o600)
subprocess.run(['systemctl','restart','orgthink.service'], check=True)
print('NIM configured. Live model availability is not yet verified; run deploy/check-nim.py.')
