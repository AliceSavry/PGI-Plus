#!/bin/sh
set -eu

contents=$(CDPATH= cd -- "$(/usr/bin/dirname -- "$0")/.." && pwd -P)
resources="$contents/Resources"
if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null || true)" = '1' ]; then
    python="$resources/python-arm64"
else
    python="$resources/python-x64"
fi

export TCL_LIBRARY="$python/lib/tcl9.0"
export TK_LIBRARY="$python/lib/tk9.0"
unset __PYVENV_LAUNCHER__
exec "$python/bin/python3.12" -E -s -B "$resources/application/main.py" "$@"
