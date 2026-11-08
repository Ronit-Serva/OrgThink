"""Wait for local HTTP readiness; used by systemd ExecStartPost."""
import json
import sys
import time
import urllib.error
import urllib.request


def main():
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2) as response:
                data = json.load(response)
            if data.get('status') == 'ok' and data.get('service') == 'orgthink':
                print('OrgThink HTTP server is ready.')
                return 0
        except (OSError, ValueError, urllib.error.URLError):
            pass
        time.sleep(.25)
    print('OrgThink did not become HTTP-ready within 30 seconds.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
