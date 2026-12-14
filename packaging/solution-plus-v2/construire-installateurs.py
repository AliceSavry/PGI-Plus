#!/usr/bin/env python3
"""Build standalone desktop release archives from an audited V2 checkout."""
import argparse, hashlib, os, plistlib, shutil, subprocess, sys, tarfile, zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
VERSION="2.0.8"
APP="Solution Plus V2"
TREE=("application","epure","compta-plus/web","risk-plus/web","projet-plus/tablette","gedon-plus/web")
PATHS=["solution_plus.py","SOLUTION-PLUS.md"]
IGNORE=shutil.ignore_patterns(".git","__pycache__",".DS_Store","*.pyc","*.sqlite3*","donnees-travail","donnees","data","*.bak","gedon-vision")
def run(*a,**kw):
    subprocess.run([str(x) for x in a],check=True,**kw)

def build_payload(src, dest):
    for name in PATHS:
        f=src/name
        if not f.is_file() or f.is_symlink(): raise ValueError(f"Fichier absent : {name}")
        dest.mkdir(parents=True,exist_ok=True)
        shutil.copy2(f,dest/f.name)
    for name in TREE:
        d=src/name
        if not d.is_dir() or d.is_symlink(): raise ValueError(f"Répertoire absent : {name}")
        shutil.copytree(d,dest/name,ignore=IGNORE)
    for resource in ("model.py","docdata.py","mechanics.py","mechanics.json","data/questions.json","data/workbook_lists.json","data/duerp_legal.json","data/scales.json"):
        name=Path("risk-plus/desktop")/resource
        target=dest/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src/name,target)
    shutil.copy2(HERE/"lancement.py",dest/"lancement.py")
    # Release builds must have the verified Craft and PDF.js runtimes, not only a manifest.
    for pattern in ("craft/wordcraft-*/index.html","craft/gridcraft-*/index.html","craft/deckcraft-*/index.html","craft/pdfcraft-*/index.html","pdfjs/pdf.min.mjs"):
        if not tuple((dest/"epure/assets").glob(pattern)): raise ValueError(f"Ressources manquantes : {pattern}")

def build_dmg(payload, out):
    if sys.platform!="darwin": raise ValueError("Le DMG nécessite macOS et les outils Xcode.")
    staging=out/"mac"
    app=staging/(APP+".app")
    contents=app/"Contents"
    resources=contents/"Resources"
    ex=contents/"MacOS"
    ex.mkdir(parents=True)
    shutil.copytree(payload,resources/"application-v2")
    shutil.copy2(HERE/"SolutionPlus.icns",resources/"SolutionPlus.icns")
    internal=resources/"lancer-serveur"
    shutil.copy2(HERE/"lanceur-macos",internal)
    internal.chmod(0o755)
    windows=[]
    for arch in ("arm64","x86_64"):
        x=out/f"desktop-{arch}"
        run("xcrun","swiftc","-swift-version","5","-O","-runtime-compatibility-version","none","-target",f"{arch}-apple-macos12.0",HERE/"SolutionPlusDesktop.swift","-o",x)
        windows.append(x)
    run("xcrun","lipo","-create",*windows,"-output",ex/"solution-plus-v2")
    info={
        "CFBundleName":APP,"CFBundleDisplayName":APP,"CFBundleIdentifier":"net.solutionplus.v2",
        "CFBundleVersion":VERSION,"CFBundleShortVersionString":VERSION,"CFBundleExecutable":"solution-plus-v2",
        "CFBundlePackageType":"APPL","LSMinimumSystemVersion":"12.0",
        "CFBundleIconFile":"SolutionPlus.icns"
    }
    (contents/"Info.plist").write_bytes(plistlib.dumps(info))
    (staging/"Applications").symlink_to("/Applications",target_is_directory=True)
    (staging/"Lisez-moi.txt").write_text(
        "Glissez Solution Plus V2 vers Applications. L’application s’ouvre dans sa propre fenêtre. Python 3.10+ doit être installé.\n"
        "Les données sont dans ~/Library/Application Support/Solution Plus V2.\n"
        "L’application et ce dossier sont distincts du bac à sable et des versions antérieures.\n"
        "Application signée localement, non notariée. Si macOS refuse l'ouverture, contacter l’éditeur.\n",
        encoding="utf-8"
    )
    binaries=[]
    for arch in ("arm64","x86_64"):
        x=out/f"vision-{arch}"
        run("xcrun","swiftc","-O","-runtime-compatibility-version","none","-target",f"{arch}-apple-macos12.0",payload/"epure/gedon-vision.swift","-o",x)
        binaries.append(x)
    built=resources/"application-v2/epure/gedon-vision"
    run("xcrun","lipo","-create",*binaries,"-output",built)
    run("codesign","--force","--sign","-",built)
    run("codesign","--force","--sign","-",app)
    run("codesign","--verify","--deep","--strict",app)
    run("hdiutil","create","-volname",APP,"-format","UDZO","-srcfolder",staging,out/"Solution-Plus-V2-macOS.dmg")
    run("hdiutil","verify",out/"Solution-Plus-V2-macOS.dmg")
    return app

def digest(f):
    with f.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
def build_linux(payload,out):
    base=out/"linux"/APP
    shutil.copytree(payload,base/"application-v2")
    installer = (HERE/"Installer.sh").read_text(encoding="utf-8").replace("@VERSION@", VERSION)
    (base/"Installer.sh").write_text(installer, encoding="utf-8")
    (base/"Installer.sh").chmod(0o755)
    (base/"Lisez-moi.txt").write_text(
        "Prérequis : Python 3.10+, navigateur, session Linux. Chromebook : activer l’environnement de développement Linux.\n"
        "Décompressez l’archive, ouvrez ce dossier dans un terminal Linux, puis exécutez sh Installer.sh.\n"
        "Au premier lancement, l’application écoute uniquement sur 127.0.0.1.\n"
        "Les fichiers sont dans ~/.local/share/solution-plus-v2 (ou XDG_DATA_HOME).\n"
        "OCR Vision disponible sur macOS uniquement. La saisie et la lecture du texte PDF/Office restent disponibles selon le format.\n",
        encoding="utf-8")
    (base/"SHA256SUMS").write_text("".join(
        f"{digest(f)}  {f.relative_to(base).as_posix()}\n" for f in sorted(base.rglob("*")) if f.is_file()
    ),encoding="utf-8")
    archive=out/"Solution-Plus-V2-Linux-Chromebook.tar.gz"
    with tarfile.open(archive,"w:gz",compresslevel=5) as t:
        t.add(base,arcname=APP)
    return archive

def build_windows(archive,out):
    # The V2 engine needs POSIX file-descriptor semantics for GED. Do not market this as native Windows.
    expected = digest(archive)
    with zipfile.ZipFile(out/"Solution-Plus-V2-Windows-WSL2.zip","w") as z:
        z.write(archive,archive.name)
        for n in ("Installer-Solution-Plus-V2.cmd","Ouvrir-Solution-Plus-V2.cmd"):
            script = (HERE/n).read_text(encoding="ascii").replace("@PAYLOAD_SHA256@", expected)
            z.writestr(n, script.replace("\n", "\r\n").encode("ascii"))
        for n in ("Installer-wsl.sh","Ouvrir-wsl.sh"):
            z.write(HERE/n,n)
        z.writestr("Lisez-moi.txt", "Windows 11 + WSL2, distribution officielle Ubuntu (nom Ubuntu) et Python 3.10+ requis.\r\n"
            "Telechargez uniquement depuis la publication GitHub officielle. Comparez le SHA-256 du ZIP au fichier SHA256SUMS de la publication.\r\n"
            "Fermez Solution Plus s’il est ouvert, decompressez l’integralite du ZIP, puis lancez Installer-Solution-Plus-V2.cmd et Ouvrir-Solution-Plus-V2.cmd.\r\n"
            "Ne desactivez pas SmartScreen ni Defender. Sur un poste gere, contactez votre administrateur si WSL ou les scripts sont bloques.\r\n"
            "Ni EXE natif ni installation automatique de WSL. Les donnees restent dans votre repertoire utilisateur Linux. Sauvegardez-les avant de retirer Ubuntu.\r\n")
        if z.testzip(): raise ValueError("Archive Windows invalide")

def build_web(payload, src, out):
    """Bundle the same verified local engine/assets; no first-start asset downloads."""
    archive=out/"Solution-Plus-V2-Lecteur-web.zip"
    prefix=Path("Solution-Plus-V2-Lecteur-web")
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for path in sorted(payload.rglob("*")):
            if path.is_file():
                if path.is_symlink(): raise ValueError(f"Ressource liée : {path}")
                z.write(path,(prefix/path.relative_to(payload)).as_posix())
        for name in ("ouvrir.py","README.md"):
            path=src/"lecteur-web"/name
            if not path.is_file() or path.is_symlink(): raise ValueError(f"Fichier absent : {path}")
            z.write(path,(prefix/"lecteur-web"/name).as_posix())
        z.writestr((prefix/"VERSION").as_posix(),VERSION+"\n")
        if z.testzip(): raise ValueError("Archive du lecteur web invalide.")
    return archive

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",required=True,type=Path)
    parser.add_argument("--sortie",required=True,type=Path)
    target=parser.add_mutually_exclusive_group()
    target.add_argument("--sans-mac",action="store_true",help="Linux/Chromebook, Windows WSL2 et lecteur web")
    target.add_argument("--mac-seulement",action="store_true",help="DMG macOS universel uniquement")
    args=parser.parse_args()
    args.sortie.mkdir(parents=True)
    src=args.source.resolve()
    payload=args.sortie/"application-v2"
    build_payload(src,payload)
    archives=[]
    if not args.mac_seulement:
        linux=build_linux(payload,args.sortie)
        build_windows(linux,args.sortie)
        archives.extend((linux,args.sortie/"Solution-Plus-V2-Windows-WSL2.zip",build_web(payload,src,args.sortie)))
    if not args.sans_mac:
        build_dmg(payload,args.sortie)
        archives.append(args.sortie/"Solution-Plus-V2-macOS.dmg")
    # La publication ne reçoit que les archives finales, jamais les binaires intermédiaires.
    (args.sortie/"SHA256SUMS").write_text("".join(
        f"{digest(f)}  {f.name}\n" for f in sorted(archives)
    ),encoding="utf-8")
if __name__=="__main__":
    main()
