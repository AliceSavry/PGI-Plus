#!/bin/sh
set -eu
version=@VERSION@
case "$version" in
  *[!0-9.]*|'') echo "Utilisez l’archive officielle construite pour la version souhaitée." >&2; exit 1;;
esac
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
for p in python3 sha256sum; do
  command -v "$p" >/dev/null 2>&1 || { printf 'Commande manquante : %s\n' "$p" >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info<(3,10))' || { echo 'Python 3.10 ou plus récent est requis.' >&2; exit 1; }
(cd "$root" && sha256sum -c --quiet --strict SHA256SUMS)
share=${XDG_DATA_HOME:-"$HOME/.local/share"}
bin="$HOME/.local/bin"
parent="$share/solution-plus-installs"
target="$parent/solution-plus-v$version"
mkdir -p "$parent" "$bin" "$share/applications"
launcher="$bin/solution-plus-v2"
if [ -L "$launcher" ] || { [ -e "$launcher" ] && ! grep -Fxq '# Solution Plus V2 : lanceur géré' "$launcher"; }; then
  echo "Un autre lanceur occupe déjà $launcher." >&2; exit 1
fi
if [ -L "$target" ]; then
  echo "Le dossier d’installation attendu est un lien symbolique." >&2; exit 1
fi
if [ ! -e "$target" ]; then
  temp=$(mktemp -d "$parent/.installation.XXXXXX")
  trap 'rm -rf -- "$temp"' EXIT
  trap 'exit 1' HUP INT TERM
  cp -R "$root/application-v2" "$temp/"
  mv -T -- "$temp" "$target"
  trap - EXIT HUP INT TERM
fi
# Contrôler aussi les fichiers installés avant d'activer le lanceur.
grep -E '^[0-9a-f]{64}  application-v2/' "$root/SHA256SUMS" |
  (cd "$target" && sha256sum -c --quiet --strict)
target_shell=$(printf '%s' "$target" | sed "s/'/'\\\\''/g")
new_launcher=$(mktemp "$bin/.solution-plus-v2.XXXXXX")
trap 'rm -f -- "$new_launcher"' EXIT
trap 'exit 1' HUP INT TERM
printf "#!/bin/sh\n# Solution Plus V2 : lanceur géré\nexport PYTHONDONTWRITEBYTECODE=1\nexec python3 '%s/application-v2/lancement.py' \"\$@\"\n" "$target_shell" > "$new_launcher"
chmod 0755 "$new_launcher"
mv -fT -- "$new_launcher" "$launcher"
trap - EXIT HUP INT TERM
escaped=$(printf '%s' "$launcher" | sed 's/\\/\\\\/g; s/"/\\"/g; s/[\x60$]/\\&/g; s/%/%%/g')
printf '[Desktop Entry]\nType=Application\nName=Solution Plus V2\nExec="%s"\nIcon=applications-office\nTerminal=false\nCategories=Office;\n' "$escaped" > "$share/applications/solution-plus-v2.desktop"
printf 'Solution Plus V2 installé. Lancez %s ou ouvrez le menu des applications.\nDonnées conservées dans %s/solution-plus-v2.\n' "$launcher" "$share"
