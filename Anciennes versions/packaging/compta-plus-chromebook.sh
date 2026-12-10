#!/bin/sh
set -eu

case "$(uname -m)" in
    x86_64) arch=x86_64 ;;
    aarch64|arm64) arch=aarch64 ;;
    *) printf '%s\n' 'Gestion Plus requiert un Chromebook 64 bits Intel, AMD ou ARM.' >&2; exit 1 ;;
esac

app=/usr/lib/compta-plus
runtime="$app/runtime/$arch"
export TCL_LIBRARY="$runtime/lib/tcl9.0"
export TK_LIBRARY="$runtime/lib/tk9.0"
exec "$runtime/bin/python3.12" -E -s -B "$app/main.py" "$@"
