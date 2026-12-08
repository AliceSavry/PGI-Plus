"""Build the standalone installers for Risk Plus."""

import argparse
import importlib.util
import os
import plistlib
import shutil
import sys
import tarfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ".build"
DIST = ROOT / "dist"
DESKTOP = ROOT / "desktop"
VERSION = (ROOT / "VERSION").read_text(encoding="ascii").strip()
APP_ID = "fr.pgiplus.riskplus"
SHARED = ROOT.parent / "packaging"
UPDATE_MODULE = ROOT.parent / "application/updates.py"
sys.path.insert(0, str(SHARED))
import build as runtimes
import prepare
from build import run


def windows():
    runtimes.fetch(runtimes.WINDOWS)
    wix = BUILD / "wix"
    python = BUILD / "win-stage" / "Python"
    for name, target in (("wix314-binaries.zip", wix), ("python-official-embed.zip", python)):
        with zipfile.ZipFile(runtimes.BUILD / name) as archive:
            archive.extractall(target)
    run(wix / "dark.exe", "-nologo", "-x", BUILD / "tcl-dark",
        runtimes.BUILD / "python-official-tcltk.msi", "-o", BUILD / "tcltk.wxs")
    prepare.prepare_windows(name="Risk Plus")

    product = BUILD / "risk-plus.wxs"
    adapt_wix(BUILD / "compta-plus.wxs", product)
    setup = BUILD / "risk-plus-setup.wxs"
    adapt_wix(SHARED / "compta-plus-setup.wxs", setup)
    french = BUILD / "risk-plus-setup-fr.wxl"
    french.write_text((SHARED / "compta-plus-setup-fr.wxl").read_text(encoding="utf-8")
                      .replace("Gestion Plus", "Risk Plus").replace("Compta Plus", "Risk Plus"), encoding="utf-8")
    msi = DIST / "RiskPlus-Windows-x64.msi"
    exe = DIST / "RiskPlus-Windows-Setup.exe"
    installer_obj = BUILD / "risk-plus.wixobj"
    bootstrapper_obj = BUILD / "risk-plus-setup.wixobj"
    run(wix / "candle.exe", "-nologo", "-arch", "x64", "-o", installer_obj, product)
    run(wix / "light.exe", "-nologo", "-ext", "WixUIExtension", "-cultures:fr-fr",
        "-out", msi, "-pdbout", BUILD / "risk-plus.wixpdb", installer_obj)
    run(wix / "candle.exe", "-nologo", "-ext", "WixBalExtension", f"-dWindowsMsi={msi}",
        f"-dSetupIcon={DESKTOP / 'assets/riskplus.ico'}",
        f"-dSetupFrench={french}", f"-dProductVersion={VERSION}.0", "-out", bootstrapper_obj, setup)
    run(wix / "light.exe", "-nologo", "-ext", "WixBalExtension", "-out", exe,
        "-pdbout", BUILD / "risk-plus-setup.wixpdb", bootstrapper_obj)
    verification = BUILD / "exe-check"
    run(wix / "dark.exe", "-nologo", "-x", verification, exe)
    if runtimes.sha256(verification / "AttachedContainer" / msi.name) != runtimes.sha256(msi):
        raise ValueError("Le MSI embarqué dans le programme d’installation est différent.")


def adapt_wix(template, target):
    ns = "http://schemas.microsoft.com/wix/2006/wi"
    ET.register_namespace("", ns)
    ET.register_namespace("bal", "http://schemas.microsoft.com/wix/BalExtension")
    tree = ET.parse(template)
    for node in tree.iter():
        for attr, value in node.attrib.items():
            if attr in ("UpgradeCode", "Guid"):
                node.set(attr, "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"{APP_ID}/{value}")) + "}")
            elif attr not in ("Source", "SourceFile", "LocalizationFile"):
                node.set(attr, value.replace("Gestion commerciale", "Qualité et risques").replace("Gestion Plus", "Risk Plus")
                         .replace("Compta Plus", "Risk Plus").replace("ComptaPlus", "RiskPlus"))
    product = tree.getroot().find(f"{{{ns}}}Product")
    if product is not None:
        notice = BUILD / "notice-windows.rtf"
        notice.write_text((SHARED / "notice-windows.rtf").read_text(encoding="ascii")
                          .replace("Gestion Plus", "Risk Plus").replace("Compta Plus", "Risk Plus")
                          .replace("gestion commerciale", "gestion de la qualite et des risques"),
                          encoding="ascii")
        product.find(f"{{{ns}}}WixVariable").set("Value", str(notice))
        icon = "RiskPlusIcon"
        ET.SubElement(product, f"{{{ns}}}Icon", Id=icon, SourceFile=str(DESKTOP / "assets/riskplus.ico"))
        ET.SubElement(product, f"{{{ns}}}Property", Id="ARPPRODUCTICON", Value=icon)
        next(product.iter(f"{{{ns}}}Shortcut")).set("Icon", icon)
    tree.write(target, encoding="utf-8", xml_declaration=True)


def stage_mac():
    runtimes.fetch(runtimes.MAC)
    for name in runtimes.MAC:
        shutil.copyfile(runtimes.BUILD / name, BUILD / name)
    prepare.make_mac_stage(name="Risk Plus")
    app = BUILD / "Risk Plus.app"
    contents = app / "Contents"
    (contents / "MacOS/ComptaPlus").rename(contents / "MacOS/RiskPlus")
    info_path = contents / "Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    info.update(CFBundleName="Risk Plus", CFBundleDisplayName="Risk Plus",
                CFBundleExecutable="RiskPlus", CFBundleIdentifier=APP_ID)
    if sys.platform == "darwin":
        iconset = BUILD / "RiskPlus.iconset"
        iconset.mkdir(exist_ok=True)
        picture = ROOT / "web/icons/icon-512.png"
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                run("sips", "-z", str(size * scale), str(size * scale), picture,
                    "--out", iconset / f"icon_{size}x{size}{suffix}.png")
        run("iconutil", "-c", "icns", iconset, "-o", contents / "Resources/RiskPlus.icns")
        info["CFBundleIconFile"] = "RiskPlus.icns"
    info_path.write_bytes(plistlib.dumps(info))
    return app


def mac():
    app = stage_mac()
    component = BUILD / "risk-plus-component.pkg"
    volume = BUILD / "volume"
    volume.mkdir(exist_ok=True)
    installer = volume / "Installer Risk Plus.pkg"
    image = DIST / "RiskPlus-macOS.dmg"
    run("pkgbuild", "--component", app, "--install-location", "/Applications", component)
    run("productbuild", "--package", component, installer)
    run("hdiutil", "create", "-ov", "-format", "UDZO", "-volname", "Risk Plus", "-srcfolder", volume, image)
    run("hdiutil", "verify", image)


def chromebook():
    runtimes.fetch(runtimes.CHROMEBOOK)
    spec = importlib.util.spec_from_file_location("chromebook", SHARED / "make-chromebook.py")
    deb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(deb)
    deb.BUILD = runtimes.BUILD
    app = "./usr/lib/risk-plus"
    deb.APP_PATH = app
    desktop = (
        "[Desktop Entry]\nType=Application\nName=Risk Plus\n"
        "Comment=Diagnostic qualité et risques\nExec=/usr/bin/risk-plus\n"
        "Icon=fr.pgiplus.riskplus\nTerminal=false\nCategories=Office;\n"
    )
    control = (
        f"Package: risk-plus\nVersion: {VERSION}\nSection: office\nPriority: optional\n"
        "Architecture: all\nMaintainer: Risk Plus <local@riskplus.invalid>\n"
        "Depends: libc6 (>= 2.17), libgcc-s1, libx11-6, libxext6, libxft2, libxrender1, libxss1\n"
        "Description: Diagnostic qualité, analyse des risques et DUERP\n"
    )
    launcher = (SHARED / "compta-plus-chromebook.sh").read_text(encoding="utf-8")
    launcher = launcher.replace("Gestion Plus", "Risk Plus").replace("compta-plus", "risk-plus")
    with (BUILD / "chromebook-data.tar.gz").open("w+b") as stream:
        with tarfile.open(fileobj=stream, mode="w:gz", format=tarfile.PAX_FORMAT, compresslevel=6) as payload:
            for path in ("./usr", "./usr/bin", "./usr/lib", "./usr/share", "./usr/share/applications",
                         "./usr/share/pixmaps", app, app + "/runtime"):
                deb.add_entry(payload, path)
            deb.add_entry(payload, "./usr/bin/risk-plus", launcher.encode("utf-8"), 0o755)
            deb.add_entry(payload, f"./usr/share/applications/{APP_ID}.desktop", desktop.encode("utf-8"))
            deb.add_entry(payload, f"./usr/share/pixmaps/{APP_ID}.png",
                          (ROOT / "web/icons/icon-192.png").read_bytes())
            deb.add_entry(payload, app + "/release-version.txt", prepare.version_file())
            deb.add_entry(payload, app + "/updates.py", UPDATE_MODULE.read_bytes())
            for path in sorted(DESKTOP.rglob("*")):
                deb.add_entry(payload, app + "/" + path.relative_to(DESKTOP).as_posix(),
                              path.read_bytes() if path.is_file() else None)
            for arch in deb.ARCHITECTURES:
                deb.add_runtime(payload, arch)
        package = DIST / "RiskPlus-Chromebook-Autonome.deb"
        deb.write_deb(package, prepare.archive([("./control", control.encode("utf-8"), 0o644)]), stream)
    if sys.platform.startswith("linux"):
        run("dpkg-deb", "--info", package)
        verification = BUILD / "chromebook-check"
        run("dpkg-deb", "--extract", package, verification)
        runtime = verification / "usr/lib/risk-plus/runtime/x86_64"
        os.environ["TCL_LIBRARY"] = str(runtime / "lib/tcl9.0")
        os.environ["TK_LIBRARY"] = str(runtime / "lib/tk9.0")
        run(runtime / "bin/python3.12", "-E", "-s", "-B", "-c",
            "import tkinter; assert tkinter.Tcl().eval('info patchlevel').startswith('9.0')")


if __name__ == "__main__":
    builders = {"windows": windows, "mac": mac, "chromebook": chromebook}
    parser = argparse.ArgumentParser()
    parser.add_argument("platform", choices=builders)
    args = parser.parse_args()
    for directory in (BUILD, DIST, runtimes.BUILD):
        directory.mkdir(exist_ok=True)
    prepare.APP = DESKTOP
    prepare.EXTRA_FILES = (UPDATE_MODULE,)
    prepare.BUILD = BUILD
    prepare.VERSION = VERSION
    builders[args.platform]()
