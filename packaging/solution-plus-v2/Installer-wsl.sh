#!/bin/sh
# L'empreinte attendue est insérée dans le lanceur Windows lors du build.
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
uname -r | grep -Eiq 'microsoft-standard|wsl2' ||
    fail "Solution Plus requiert Ubuntu sous WSL2 (et non WSL1). Demandez à l’administrateur si nécessaire."
command -v python3 >/dev/null 2>&1 ||
    fail "Python 3.10+ est requis dans Ubuntu sous WSL2. Demandez à l’administrateur si nécessaire."
python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' ||
    fail "La version de Python dans Ubuntu doit être au moins 3.10."
command -v sha256sum >/dev/null 2>&1 || fail "La commande sha256sum est introuvable dans Ubuntu."
expected=${1:-}
case "$expected" in *[!0-9a-f]*|'') fail "Empreinte invalide : retéléchargez l’archive depuis la publication officielle.";; esac
[ "${#expected}" -eq 64 ] || fail "Empreinte invalide : retéléchargez l’archive officielle."
archive=Solution-Plus-V2-Linux-Chromebook.tar.gz
[ -f "$archive" ] && [ ! -L "$archive" ] ||
    fail "Décompressez l’intégralité du ZIP dans un même dossier avant de lancer ce fichier."
tmp=$(mktemp -d /tmp/solution-plus-wsl.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
# Copier une seule fois dans le répertoire privé avant de vérifier, puis
# extraire précisément le fichier contrôlé (pas la source Windows mutable).
cp -- "$archive" "$tmp/payload.tar.gz"
(cd "$tmp" && printf '%s  payload.tar.gz\n' "$expected" | sha256sum --check --status) ||
    fail "L’archive Linux est endommagée ou modifiée. Ne l’exécutez pas ; retéléchargez le ZIP officiel."
tar --extract --gzip --file "$tmp/payload.tar.gz" --directory "$tmp" --no-same-owner --no-same-permissions
sh "$tmp/Solution Plus V2/Installer.sh"
