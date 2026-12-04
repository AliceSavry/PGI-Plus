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

for name in ("style.css", "gestion-plus-icon.png"):
    shutil.copyfile(source / "web" / name, output / name)
shutil.copyfile(here / "start.js", output / "start.js")
javascript = (source / "web/app.js").read_text(encoding="utf-8")
(output / "app.js").write_text(javascript.replace("/api/", "./api/"), encoding="utf-8")

html = (source / "web/index.html").read_text(encoding="utf-8")
html = html.replace('href="/style.css"', 'href="./style.css"')
html = html.replace('href="/gestion-plus-icon.png">', '''href="./gestion-plus-icon.png">
  <link rel="apple-touch-icon" href="./gestion-plus-icon.png">
  <link rel="manifest" href="./manifest.webmanifest">''')
html = html.replace('<script src="/app.js"></script>', '''<div id="tablet-start" role="status" style="position:fixed;inset:0;display:grid;place-items:center;background:#f4effa;color:#3b3552;z-index:100;padding:2rem;text-align:center">Ouverture de Gestion Plus…</div>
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
