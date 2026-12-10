#!/bin/sh
set -eu
version=v2
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
for p in python3 sha256sum; do
  command -v "$p" >/dev/null 2>&1 || { printf 'Commande manquante : %s\n' "$p" >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info<(3,10))' || { echo 'Python 3.10 ou plus récent est requis.' >&2; exit 1; }
(cd "$root" && sha256sum -c --quiet SHA256SUMS)
share=${XDG_DATA_HOME:-"$HOME/.local/share"}
bin="$HOME/.local/bin"
parent="$share/solution-plus-installs"
target="$parent/solution-plus-v2.0.1"
mkdir -p "$parent" "$bin" "$share/applications"
if [ ! -e "$target" ]; then
  temp=$(mktemp -d "$parent/.installation.XXXXXX")
  trap 'rm -rf -- "$temp"' EXIT HUP INT TERM
  cp -R "$root/application-v2" "$temp/"
  mv -- "$temp" "$target"
  trap - EXIT HUP INT TERM
fi
launcher="$bin/solution-plus-v2"
if [ -e "$launcher" ] && ! grep -Fxq '# Solution Plus V2 : lanceur géré' "$launcher"; then
  echo "Un autre lanceur occupe déjà $launcher." >&2; exit 1
fi
target_shell=$(printf '%s' "$target" | sed "s/'/'\\\\''/g")
printf "#!/bin/sh\n# Solution Plus V2 : lanceur géré\nexport PYTHONDONTWRITEBYTECODE=1\nexec python3 '%s/application-v2/lancement.py' \"\$@\"\n" "$target_shell" > "$launcher"
chmod 0755 "$launcher"
escaped=$(printf '%s' "$launcher" | sed 's/\\/\\\\/g; s/"/\\"/g; s/[\x60$]/\\&/g; s/%/%%/g')
printf '[Desktop Entry]\nType=Application\nName=Solution Plus V2\nExec="%s"\nIcon=applications-office\nTerminal=false\nCategories=Office;\n' "$escaped" > "$share/applications/solution-plus-v2.desktop"
printf 'Solution Plus V2 installé. Lancez %s ou ouvrez le menu des applications.\nDonnées conservées dans %s/solution-plus-v2.\n' "$launcher" "$share"
