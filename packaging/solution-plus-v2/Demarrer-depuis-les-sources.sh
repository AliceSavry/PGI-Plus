#!/bin/sh
# Launch a GitHub source ZIP with no generated runtimes; first run needs Internet.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(CDPATH= cd -- "$here/../.." && pwd -P)
py=${PYTHON:-python3}
"$py" -c 'import sys; sys.exit(sys.version_info<(3,10))' || { echo "Python 3.10+ est requis." >&2; exit 1; }
if [ "$(uname -s)" = Darwin ] && [ -x /usr/bin/xcrun ] && [ ! -x "$repo/epure/gedon-vision" ]; then
  if /usr/bin/xcode-select -p >/dev/null 2>&1; then
    /usr/bin/xcrun swiftc -O "$repo/epure/gedon-vision.swift" -o "$repo/epure/gedon-vision" || printf '%s\n' 'OCR des scans indisponible ; saisie manuelle possible.' >&2
  fi
fi
"$py" "$repo/scripts/installer-ressources.py"
export PYTHONDONTWRITEBYTECODE=1
# Import the app engine from the unpacked sources, keeping user data outside them.
PYTHONPATH="$repo" exec "$py" "$here/lancement.py" "$@"
