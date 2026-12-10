#!/bin/zsh
cd -- "${0:A:h}" || exit 1
# Réutiliser uniquement l’instance active de ce même bac à sable.
if (( $# == 0 )); then
  adresse="http://127.0.0.1:8791/"
  pid="$(/usr/sbin/lsof -tiTCP:8791 -sTCP:LISTEN 2>/dev/null)"
  if [[ -n "$pid" ]]; then
    dossier="$(/usr/sbin/lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | /usr/bin/sed -n 's/^n//p')"
    commande="$(/bin/ps -ww -p "$pid" -o command= 2>/dev/null)"
    if [[ "$dossier" == "$PWD" && "$commande" == *solution_plus.py* && "$commande" == *monoposte* ]]; then
      if /usr/bin/curl --noproxy '*' -fsS --max-time 3 -o /dev/null "${adresse}api/dossiers"; then
        exec /usr/bin/open "$adresse"
      fi
      print -u2 "Solution Plus est déjà lancé, mais ne répond pas. Ferme l’instance avant de la relancer."
    else
      print -u2 "Le port 8791 est déjà occupé par une autre application. Aucun processus n’a été arrêté."
    fi
    exit 1
  fi
fi
export PYTHONPYCACHEPREFIX="${TMPDIR:-/tmp}/solution-plus-pycache"
python_bin=""
bundled="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
for candidate in "$(command -v python3)" "$bundled"; do
  if [[ -x "$candidate" ]] && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    python_bin="$candidate"
    break
  fi
done
if [[ -z "$python_bin" ]]; then
  print "Solution Plus requiert Python 3.10 ou plus récent."
  exit 1
fi
exec "$python_bin" solution_plus.py monoposte "$@"
