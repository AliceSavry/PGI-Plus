#!/bin/sh
set -eu
launcher="$HOME/.local/bin/solution-plus-v2"
case "${1:-}" in
  verifier)
    if [ ! -x "$launcher" ]; then
        printf '%s\n' "Lancez d’abord Installer-Solution-Plus-V2.cmd." >&2
        exit 1
    fi
    ;;
  serveur)
    SOLUTION_PLUS_NO_OPEN=1 exec "$launcher"
    ;;
  etat)
    # N'imprimer qu'une URL loopback construite, liée à une instance active.
    python3 - 2>/dev/null <<'PYTHON'
import fcntl
import json
import os
from pathlib import Path
import urllib.request

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


root = os.environ.get("SOLUTION_PLUS_DATA_DIR") or os.environ.get("SOLUTION_PLUS_HOME")
data = Path(root).expanduser().resolve() if root else Path(os.environ.get("XDG_DATA_HOME", Path.home()/".local/share"))/"solution-plus-v2"
try:
    with (data/".instance.lock").open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise SystemExit(1)
    port = json.loads((data/".instance.json").read_text())["port"]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError()
    url = f"http://127.0.0.1:{port}/"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(url+"api/dossiers", timeout=1) as response:
        if response.geturl() != url+"api/dossiers" or not isinstance(json.loads(response.read(4*1024*1024)), list):
            raise ValueError()
    print(url)
except (OSError, ValueError, KeyError, TypeError):
    raise SystemExit(1)
PYTHON
    ;;
  *) exit 2;;
esac
