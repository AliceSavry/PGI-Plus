"""Build the installable browser edition from Compta Plus's Rust sources."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

repo = Path(__file__).resolve().parents[2]
src = Path(__file__).resolve().parent / "web"
tool, wasm, out = sys.argv[1:]
out = Path(out)
out.mkdir(parents=True, exist_ok=True)
subprocess.run([tool, "--target", "web", "--no-typescript", "--out-name", "compta_plus", "--out-dir", str(out), wasm], check=True)

for name in ("app.js", "app.css", "index.html", "manifest.webmanifest"):
    shutil.copyfile(src / name, out / name)

for size in (192, 512):
    name = f"icon-{size}.png"
    shutil.copyfile(repo / "compta-plus" / "web" / "icons" / name, out / name)

shutil.copyfile(repo / "risk-plus" / "web" / "pwa-updates.js", out / "pwa-updates.js")
files = sorted(p for p in out.iterdir() if p.is_file() and p.name != "sw.js")
revision = hashlib.sha256()
for path in files:
    revision.update(path.name.encode())
    revision.update(path.read_bytes())
template = (src / "sw.template.js").read_text(encoding="utf-8-sig")
worker = template.replace("@REVISION@", revision.hexdigest()[:20]).replace("@FILES@", json.dumps([p.name for p in files]))
(out / "sw.js").write_text(worker, encoding="utf-8")
