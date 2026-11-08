"""Run on Vishnu with its virtualenv; never accepts secrets in command arguments."""
import getpass
import os
from pathlib import Path
import re
import subprocess
import sys

import httpx

ENV_FILE = Path('/opt/orgthink/shared/secrets/orgthink.env')


def main():
    if os.geteuid() != 0 or not sys.stdin.isatty():
        raise RuntimeError('Run interactively as root (or with sudo) on Vishnu.')
    token = getpass.getpass('Telegram bot token (hidden): ').strip()
    if not re.fullmatch(r'\d+:[A-Za-z0-9_-]+', token):
        raise RuntimeError('Invalid token format; nothing saved.')
    def call(method, payload=None):
        try:
            result = httpx.post(f'https://api.telegram.org/bot{token}/{method}',
                                json=payload or {}, timeout=40).json()
            if not result.get('ok'):
                raise RuntimeError('Telegram rejected the request; check token, webhook, and competing pollers.')
            return result['result']
        except (httpx.HTTPError, ValueError):
            raise RuntimeError('Telegram request failed; nothing saved.') from None
    bot = call('getMe')
    print(f"Connected to @{bot.get('username', '(unnamed bot)')}")
    if call('getWebhookInfo').get('url'):
        raise RuntimeError('This bot has a webhook. Remove it before switching to polling; nothing saved.')
    owner = input('Your numeric Telegram user ID (leave blank to discover from /start): ').strip()
    if not owner:
        input('Send /start to your bot in a private Telegram chat, then press Enter here: ')
        updates = call('getUpdates', {'timeout': 15, 'allowed_updates': ['message']})
        candidates = {}
        for update in updates:
            message = update.get('message', {})
            if message.get('chat', {}).get('type') == 'private':
                user = message.get('from', {})
                if user.get('id'):
                    candidates[user['id']] = user.get('username', user.get('first_name', ''))
        for user_id, name in candidates.items():
            print(f'Candidate user ID: {user_id} ({name})')
        owner = input('Enter YOUR numeric user ID from the list: ').strip()
    if not owner.isdecimal() or int(owner) <= 0:
        raise RuntimeError('Invalid owner ID; nothing saved.')
    values = {'TELEGRAM_BOT_TOKEN': token, 'TELEGRAM_ALLOWED_USER_ID': owner,
              'ORGTHINK_START_POLLING': 'true'}
    lines = ENV_FILE.read_text().splitlines()
    lines = [line for line in lines if line.split('=', 1)[0] not in values]
    lines.extend(f'{key}={value}' for key, value in values.items())
    from orgthink.local_storage import atomic_write
    atomic_write(ENV_FILE, '\n'.join(lines) + '\n')
    import pwd
    user = pwd.getpwnam('orgthink')
    os.chown(ENV_FILE, user.pw_uid, user.pw_gid)
    os.chmod(ENV_FILE, 0o600)
    subprocess.run(['systemctl', 'restart', 'orgthink.service'], check=True)
    print('Saved protected configuration and restarted OrgThink. Send /start to test it.')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
