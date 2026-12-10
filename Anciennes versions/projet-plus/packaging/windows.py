import hashlib
import subprocess
import urllib.request
import zipfile
from pathlib import Path


APP = Path(__file__).resolve().parents[1]
OUTPUT = APP / "dist"
PACKAGING = APP / "packaging"
URL = "https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip"
WIX_HASH = "6ac824e1642d6f7277d0ed7ea09411a508f6116ba6fae0aa5f2c7daa2ff43d31"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*arguments):
    subprocess.run(arguments, check=True)


def main():
    import json

    version = json.loads((APP / "package.json").read_text(encoding="utf-8"))["version"]
    installer = OUTPUT / "ProjetPlus-Windows-x64.msi"
    bundle = OUTPUT / "ProjetPlus-Windows-Setup.exe"
    work = OUTPUT / "bundle"
    work.mkdir(exist_ok=True)
    archive_path = work / "wix.zip"
    if not archive_path.is_file() or sha256(archive_path) != WIX_HASH:
        urllib.request.urlretrieve(URL, archive_path)
    if sha256(archive_path) != WIX_HASH:
        raise ValueError("L’empreinte de WiX est invalide.")
    wix = work / "wix"
    with zipfile.ZipFile(archive_path) as archive:
        archive.extractall(wix)
    object_file = work / "bundle.wixobj"
    run(wix / "candle.exe", "-nologo", "-ext", "WixBalExtension", "-out", object_file,
        f"-dWindowsMsi={installer}", f"-dProductVersion={version}.0",
        f"-dSetupIcon={APP / 'build/icon.ico'}",
        f"-dSetupFrench={PACKAGING / 'projet-plus-setup-fr.wxl'}", PACKAGING / "projet-plus-setup.wxs")
    run(wix / "light.exe", "-nologo", "-ext", "WixBalExtension", "-out", bundle,
        "-pdbout", work / "bundle.wixpdb", object_file)
    verification = work / "verify"
    run(wix / "dark.exe", "-nologo", "-x", verification, bundle)
    if sha256(verification / "AttachedContainer" / installer.name) != sha256(installer):
        raise ValueError("Le MSI embarqué est différent de l’original.")


if __name__ == "__main__":
    main()
