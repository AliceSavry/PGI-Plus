#!/usr/bin/env python3
"""Install the public web runtimes pinned for Solution Plus (no user data)."""
import argparse, base64, hashlib, io, json, shutil, tarfile, tempfile, urllib.request, zipfile
from pathlib import Path, PurePosixPath

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/"epure/assets"
PDF_SHA="tlUj+2IDa7G1SbvBNN74UHRLJybZDWYom+k6p5KIZl7huBvsA4APi6mKL+zCxd3tLjN5hOOEE9Tv7VdzO88pfg=="

def download(url,limit=70*1024*1024):
    request=urllib.request.Request(url,headers={"User-Agent":"Solution-Plus-V2"})
    with urllib.request.urlopen(request,timeout=60) as response:
        payload=response.read(limit+1)
    if len(payload)>limit:
        raise ValueError("Archive trop volumineuse.")
    return payload

def safe_path(member,prefix,root):
    path=PurePosixPath(member)
    if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0]!=prefix:
        raise ValueError("Chemin inattendu dans l’archive.")
    return root.joinpath(*path.parts[1:])

def write_pdf(runtime,local):
    raw=(local/"pdfjs-dist-5.6.205.tgz").read_bytes() if local and (local/"pdfjs-dist-5.6.205.tgz").is_file() else download("https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-5.6.205.tgz")
    if base64.b64encode(hashlib.sha512(raw).digest()).decode()!=PDF_SHA:
        raise ValueError("Empreinte PDF.js inattendue.")
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as t:
        for m in t:
            if not m.isfile():
                continue
            n=m.name.removeprefix("package/")
            if n in ("build/pdf.min.mjs","build/pdf.worker.min.mjs","LICENSE") or n.startswith(("cmaps/","standard_fonts/")):
                dest=safe_path(m.name,"package",runtime)
                if n.startswith("build/"): dest=runtime/dest.name
                dest.parent.mkdir(parents=True,exist_ok=True)
                with t.extractfile(m) as source, dest.open("wb") as target:
                    shutil.copyfileobj(source,target)

def write_craft(runtime, app, pin, local):
    ver=pin["tag"].removeprefix("v")
    asset=f"{app}-web-{ver}.zip"
    candidate=(local/f"{app}-artifact.tmp") if local else None
    raw=candidate.read_bytes() if candidate and candidate.is_file() else download(f"https://github.com/storytold/{app}/releases/download/{pin['tag']}/{asset}")
    if hashlib.sha256(raw).hexdigest()!=pin["sha256"]:
        raise ValueError("Empreinte inattendue pour "+app)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(f.file_size for f in z.infolist())>360*1024*1024:
            raise ValueError("Volume décompressé inattendu.")
        for f in z.infolist():
            dest=safe_path(f.filename,f"{app}-web-{ver}",runtime)
            if f.is_dir(): continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(f) as source,dest.open("wb") as target:
                shutil.copyfileobj(source,target)

def install(destination,writer):
    if destination.exists():
        print(destination.name+" : déjà présent")
        return
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        base=Path(tmp)/"runtime";base.mkdir()
        writer(base)
        base.rename(destination)
    print(destination.name+" : vérifié et installé")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--archives",type=Path)
    p=parser.parse_args().archives
    pins=json.loads((ASSETS/"craft/manifest.json").read_text(encoding="utf-8"))
    install(ASSETS/"pdfjs",lambda dest:write_pdf(dest,p))
    for app,pin in pins.items():
        install(ASSETS/"craft"/(app+"-"+pin["tag"][1:]),lambda dest:write_craft(dest,app,pin,p))
