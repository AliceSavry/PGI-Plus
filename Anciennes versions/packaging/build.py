import argparse
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from prepare import BUILD, OUTPUT, PACKAGING, VERSION


ASTRAL = "https://github.com/astral-sh/python-build-standalone/releases/download/20261201/"
ASTRAL_PREFIX = "cpython-3.12.16%2B20261201-"
PYTHON_WINDOWS = "https://www.python.org/ftp/python/3.13.17/"
WINDOWS = {
    "wix314-binaries.zip": (
        "https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip",
        "6ac824e1642d6f7277d0ed7ea09411a508f6116ba6fae0aa5f2c7daa2ff43d31",
    ),
    "python-official-embed.zip": (
        PYTHON_WINDOWS + "python-3.13.17-embed-amd64.zip",
        "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
    ),
    "python-official-tcltk.msi": (
        PYTHON_WINDOWS + "amd64/tcltk.msi",
        "ae3e5f9dd998b36d14655cd3444d0af906c1849c60aee40994eeb1e460a3cabf",
    ),
}
MAC = {
    "python-mac-arm64.tar.gz": (
        ASTRAL + ASTRAL_PREFIX + "aarch64-apple-darwin-install_only.tar.gz",
        "0e261d16dc690890b864c7e4895dd353b2b90d53177822ad3c16c5949e1417c2",
    ),
    "python-mac-x64.tar.gz": (
        ASTRAL + ASTRAL_PREFIX + "x86_64-apple-darwin-install_only.tar.gz",
        "5f511089f588c511ed3c26bbbc1de5047dcbead229d2a715160f4dd159c0180e",
    ),
}
CHROMEBOOK = {
    "python-linux-aarch64-stripped.tar.gz": (
        ASTRAL + ASTRAL_PREFIX + "aarch64-unknown-linux-gnu-install_only_stripped.tar.gz",
        "75e8448caee1ad84d8ed3b923e7f48046da746b5f944acc9ff0834b5d27d4f67",
    ),
    "python-linux-x86_64-stripped.tar.gz": (
        ASTRAL + ASTRAL_PREFIX + "x86_64-unknown-linux-gnu-install_only_stripped.tar.gz",
        "9c494efad4224aa6f6ed2e0083ff26abd2a743c6698451fd99758974b453a617",
    ),
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(files):
    for name, (url, digest) in files.items():
        path = BUILD / name
        if path.is_file() and sha256(path) == digest:
            continue
        temp = BUILD / (name + ".download")
        with urllib.request.urlopen(url, timeout=90) as response, temp.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        if sha256(temp) != digest:
            raise RuntimeError(f"Empreinte invalide pour {name}")
        temp.replace(path)


def run(*command):
    subprocess.run(command, check=True)


def windows():
    fetch(WINDOWS)
    wix = BUILD / "wix"
    python = BUILD / "win-stage" / "Python"
    with zipfile.ZipFile(BUILD / "wix314-binaries.zip") as archive:
        archive.extractall(wix)
    with zipfile.ZipFile(BUILD / "python-official-embed.zip") as archive:
        archive.extractall(python)
    run(wix / "dark.exe", "-nologo", "-x", BUILD / "tcl-dark",
        BUILD / "python-official-tcltk.msi", "-o", BUILD / "tcltk.wxs")
    run(sys.executable, "-B", PACKAGING / "prepare.py", "win")
    msi = OUTPUT / "GestionPlus-Windows-x64.msi"
    exe = OUTPUT / "GestionPlus-Windows-Setup.exe"
    installer = BUILD / "compta-plus.wixobj"
    bootstrapper = BUILD / "compta-plus-setup.wixobj"
    run(wix / "candle.exe", "-nologo", "-arch", "x64", "-o", installer, BUILD / "compta-plus.wxs")
    run(wix / "light.exe", "-nologo", "-ext", "WixUIExtension", "-cultures:fr-fr",
        "-out", msi, "-pdbout", BUILD / "compta-plus.wixpdb", installer)
    run(wix / "candle.exe", "-nologo", "-ext", "WixBalExtension", f"-dWindowsMsi={msi}",
        f"-dSetupIcon={PACKAGING / 'gestion-plus.ico'}",
        f"-dSetupFrench={PACKAGING / 'compta-plus-setup-fr.wxl'}", f"-dProductVersion={VERSION}.0",
        "-out", bootstrapper, PACKAGING / "compta-plus-setup.wxs")
    run(wix / "light.exe", "-nologo", "-ext", "WixBalExtension", "-out", exe,
        "-pdbout", BUILD / "compta-plus-setup.wixpdb", bootstrapper)
    verification = BUILD / "exe-check"
    run(wix / "dark.exe", "-nologo", "-x", verification, exe)
    if sha256(verification / "AttachedContainer" / msi.name) != sha256(msi):
        raise RuntimeError("Le fichier MSI embarqué est différent de l’original")


def mac():
    fetch(MAC)
    run(sys.executable, "-B", PACKAGING / "prepare.py", "mac")
    app = BUILD / "Gestion Plus.app"
    contents = app / "Contents"
    icon_name = "GestionPlus.icns"
    icon_source = contents / "Resources/application/web/gestion-plus-icon.png"
    icon_file = contents / "Resources" / icon_name
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="gestion-icon-") as directory:
        iconset = Path(directory) / "GestionPlus.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                pixels = str(size * scale)
                run("sips", "-z", pixels, pixels, icon_source,
                    "--out", iconset / f"icon_{size}x{size}{suffix}.png")
        run("iconutil", "-c", "icns", iconset, "-o", icon_file)
    info_path = contents / "Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    info.update(CFBundleDisplayName="Gestion Plus", CFBundleIconFile=icon_name)
    info_path.write_bytes(plistlib.dumps(info))
    run("plutil", "-lint", info_path)
    component = BUILD / "compta-plus-component.pkg"
    volume = BUILD / "volume"
    volume.mkdir(exist_ok=True)
    installer = volume / "Installer Gestion Plus.pkg"
    image = OUTPUT / "GestionPlus-macOS.dmg"
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="gestion-package-") as directory:
        stage = Path(directory)
        payload = stage / "payload"
        shutil.copytree(app, payload / app.name)
        components = stage / "components.plist"
        run("pkgbuild", "--analyze", "--root", payload, components)
        component_info = plistlib.loads(components.read_bytes())
        for bundle in component_info:
            bundle["BundleIsRelocatable"] = False
        components.write_bytes(plistlib.dumps(component_info))
        run("pkgbuild", "--root", payload, "--component-plist", components,
            "--identifier", info["CFBundleIdentifier"], "--version", VERSION,
            "--install-location", "/Applications", "--scripts", PACKAGING / "mac-scripts", component)
        run("productbuild", "--package", component, installer)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="gestion-pkg-") as directory:
        expanded = Path(directory) / "expanded"
        run("pkgutil", "--expand-full", installer, expanded)
        packaged, = expanded.rglob("Gestion Plus.app")
        packaged_info = plistlib.loads((packaged / "Contents/Info.plist").read_bytes())
        packaged_icon = packaged / "Contents/Resources" / icon_name
        if packaged_info.get("CFBundleIconFile") != icon_name or sha256(packaged_icon) != sha256(icon_file):
            raise RuntimeError("Icône manquante ou différente dans l’installateur macOS")
    run("hdiutil", "create", "-ov", "-format", "UDZO", "-volname", "Gestion Plus", "-srcfolder", volume, image)
    run("hdiutil", "verify", image)


def chromebook():
    fetch(CHROMEBOOK)
    run(sys.executable, "-B", PACKAGING / "make-chromebook.py")
    if os.name == "posix":
        package = OUTPUT / "GestionPlus-Chromebook-Autonome.deb"
        verification = BUILD / "chromebook-check"
        run("dpkg-deb", "--info", package)
        run("dpkg-deb", "--extract", package, verification)
        app = verification / "usr" / "lib" / "compta-plus"
        runtime = app / "runtime" / "x86_64"
        os.environ["TCL_LIBRARY"] = str(runtime / "lib" / "tcl9.0")
        os.environ["TK_LIBRARY"] = str(runtime / "lib" / "tk9.0")
        run(runtime / "bin" / "python3.12", "-E", "-s", "-B", "-c",
            "import tkinter; assert tkinter.Tcl().eval('info patchlevel').startswith('9.0')")


def main():
    builders = {"windows": windows, "mac": mac, "chromebook": chromebook}
    parser = argparse.ArgumentParser()
    parser.add_argument("platform", choices=builders)
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    OUTPUT.mkdir(exist_ok=True)
    builders[args.platform]()


if __name__ == "__main__":
    main()
