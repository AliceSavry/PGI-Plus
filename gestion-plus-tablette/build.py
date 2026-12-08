"""Assemble the private, offline edition from the same Gestion Plus sources."""

import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

here = Path(__file__).resolve().parent
source = here.parent / "application"
runtime = Path(sys.argv[1])
output = Path(sys.argv[2])
version = sys.argv[3]
target = output / "runtime"
target.mkdir(parents=True, exist_ok=True)

lock = json.loads((runtime / "pyodide-lock.json").read_text(encoding="utf-8"))
lock["packages"] = {name: lock["packages"][name] for name in ("ssl", "libopenssl")}
for package in lock["packages"].values():
    wheel = runtime / package["file_name"]
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != package["sha256"]:
        raise ValueError(f"Empreinte invalide {wheel.name}")
    shutil.copyfile(wheel, target / wheel.name)
(target / "pyodide-lock.json").write_text(json.dumps(lock), encoding="utf-8")
for name in ("LICENSE", "pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip"):
    shutil.copyfile(runtime / name, target / name)

with zipfile.ZipFile(output / "application.zip", "w", zipfile.ZIP_DEFLATED) as archive:
    for name in (
        "assistant.py", "calendar_sync.py", "client_import.py", "doc_design.py",
        "gridcraft.py", "model.py", "suite_plus.py", "webapp.py", "wordcraft.py", "xlsx.py",
    ):
        archive.write(source / name, name)
    archive.write(here / "bridge.py", "bridge.py")
    archive.write(here / "portable.py", "portable.py")

for name in ("style.css", "gestion-plus-icon.png"):
    shutil.copyfile(source / "web" / name, output / name)
for name in ("files.js", "start.js"):
    shutil.copyfile(here / name, output / name)
shutil.copyfile(here.parent / "risk-plus/web/pwa-updates.js", output / "pwa-updates.js")
javascript = (source / "web/app.js").read_text(encoding="utf-8")
javascript = javascript.replace('() => makeBackup()', '() => window.gestionPlusFiles.saveCopy()')
javascript = javascript.replace('window.location.href = "/api/export/json";', 'window.gestionPlusFiles.saveCopy();')
javascript = javascript.replace('if (what === "backup") makeBackup();',
                                'if (what === "backup") window.gestionPlusFiles.saveCopy();')
javascript = javascript.replace('Créer une sauvegarde locale', 'Enregistrer une copie')
javascript = javascript.replace('Les données restent dans un dossier portable', 'Enregistrez un fichier pour rouvrir votre dossier sur cet appareil ou sur un autre')
javascript = javascript.replace('                  <a class="secondary-button" href="/api/export/json">Télécharger le dossier JSON</a>\n', '')
(output / "app.js").write_text(javascript.replace("/api/", "./api/"), encoding="utf-8")

html = (source / "web/index.html").read_text(encoding="utf-8")
html = html.replace('href="/style.css"', 'href="./style.css"')
html = html.replace('href="/gestion-plus-icon.png">', '''href="./gestion-plus-icon.png">
  <link rel="apple-touch-icon" href="./gestion-plus-icon.png">
  <link rel="manifest" href="./manifest.webmanifest">''')
html = html.replace('id="side-backup">Sauvegarder', 'id="side-backup">Enregistrer une copie')
html = html.replace('data-quick="backup">Sauvegarder', 'data-quick="backup">Enregistrer une copie')
html = html.replace('id="download-json">Exporter le dossier</button>', '''id="download-json">Enregistrer une copie</button>
          <button class="ghost-button" id="file-open">Ouvrir une copie</button>''')
html = html.replace('id="side-backup">Enregistrer une copie</button>', '''id="side-backup">Enregistrer une copie</button>
        <button class="side-button" data-check-update>Vérifier la mise à jour</button>''')
html = html.replace('<div id="view"', '<p id="file-restore-status" role="status" style="margin:0 1rem"></p>\n      <div id="view"')
html = html.replace('<script src="/app.js"></script>', '''<div id="tablet-start" role="status" style="position:fixed;inset:0;display:grid;place-items:center;background:#f4effa;color:#3b3552;z-index:100;padding:2rem;text-align:center">Ouverture de Gestion Plus…</div>
  <input id="file-restore-input" type="file" accept=".zip,.json,application/zip,application/json" hidden>
  <dialog id="file-backup-dialog" aria-labelledby="file-backup-title" style="max-width:min(420px,90vw);border:1px solid #d6c9e6;border-radius:12px;padding:1.25rem;color:#3b3552">
    <h2 id="file-backup-title">Enregistrer une copie</h2>
    <p id="file-backup-status" role="status"></p>
    <button class="primary-button" id="file-backup-share" hidden>Enregistrer dans Fichiers…</button>
    <a class="secondary-button" id="file-backup-download" hidden>Télécharger la copie</a>
    <form method="dialog" style="margin-top:.75rem"><button class="ghost-button">Fermer</button></form>
  </dialog>
  <script src="./files.js"></script>
  <script src="./pwa-updates.js"></script>
  <script src="./start.js"></script>''')
(output / "index.html").write_text(html, encoding="utf-8")

manifest = {
    "id": "./", "name": "Gestion Plus", "short_name": "Gestion Plus", "lang": "fr",
    "start_url": "./", "scope": "./", "display": "standalone",
    "theme_color": "#6b639c", "background_color": "#f4effa",
    "icons": [{"src": "gestion-plus-icon.png", "sizes": "1024x1024", "type": "image/png"}],
}
(output / "manifest.webmanifest").write_text(json.dumps(manifest), encoding="utf-8")
files = sorted(p.relative_to(output).as_posix() for p in output.rglob("*")
               if p.is_file() and p.name != "sw.js")
worker = (here / "sw.js").read_text(encoding="utf-8")
worker = worker.replace("__VERSION__", json.dumps(version)).replace("__FILES__", json.dumps(files))
(output / "sw.js").write_text(worker, encoding="utf-8")
