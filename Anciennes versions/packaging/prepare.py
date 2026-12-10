from __future__ import annotations

import io
import os
import plistlib
import shutil
import stat
import tarfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path


PACKAGING = Path(__file__).resolve().parent
ROOT = PACKAGING.parent
BUILD = ROOT / ".build"
OUTPUT = ROOT / "dist"
APP = ROOT / "application"
EXTRA_FILES = ()
VERSION = os.environ.get("COMPTAPLUS_VERSION", "1.1.0")


def version_file():
    return f"{VERSION}\n".encode("ascii")


def check_application():
    directories = {path.name for path in APP.iterdir() if path.is_dir()}
    if directories != {"web"}:
        raise ValueError(f"Unexpected application directories: {directories}")


def archive(entries):
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode="w:gz", format=tarfile.USTAR_FORMAT) as tar:
        for path, data, mode in sorted(entries):
            item = tarfile.TarInfo(path)
            item.uname = item.gname = "root"
            item.mode = mode
            if data is None:
                item.type = tarfile.DIRTYPE
                tar.addfile(item)
            else:
                item.size = len(data)
                tar.addfile(item, io.BytesIO(data))
    return result.getvalue()


def make_mac_stage(name="Gestion Plus"):
    contents = BUILD / f"{name}.app" / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    resources = contents / "Resources"
    shutil.copytree(APP, resources / "application", dirs_exist_ok=True)
    for path in EXTRA_FILES:
        shutil.copyfile(path, resources / "application" / path.name)
    (resources / "application" / "release-version.txt").write_bytes(version_file())
    launcher = contents / "MacOS" / "ComptaPlus"
    shutil.copyfile(PACKAGING / "compta-plus-mac.sh", launcher)
    launcher.chmod(0o755)
    (contents / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": name, "CFBundleDisplayName": name,
        "CFBundleExecutable": "ComptaPlus", "CFBundleIdentifier": "fr.comptaplus.app",
        "CFBundlePackageType": "APPL", "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION, "CFBundleDevelopmentRegion": "fr",
        "LSMinimumSystemVersion": "11.0", "NSHighResolutionCapable": True,
    }))
    for arch in ("arm64", "x64"):
        destination = resources / f"python-{arch}"
        destination.mkdir(parents=True, exist_ok=True)
        with tarfile.open(BUILD / f"python-mac-{arch}.tar.gz", "r:gz") as runtime:
            for entry in runtime:
                parts = Path(entry.name).parts
                if not parts or parts[0] != "python" or ".." in parts:
                    raise ValueError(f"Unexpected runtime path: {entry.name}")
                if len(parts) < 2 or not entry.isfile():
                    continue
                if len(parts) > 2 and parts[1] == "bin" and parts[2] != "python3.12":
                    continue
                if parts[1] in ("include", "share") or any(
                    part in ("__pycache__", "site-packages", "ensurepip", "pkgconfig")
                    for part in parts
                ) or parts[1:4] == ("lib", "python3.12", "test"):
                    continue
                path = destination.joinpath(*parts[1:])
                path.parent.mkdir(parents=True, exist_ok=True)
                with runtime.extractfile(entry) as src, path.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                path.chmod(0o755 if entry.mode & stat.S_IXUSR else 0o644)


def prepare_windows(name="Gestion Plus", icon=None):
    stage = BUILD / "win-stage"
    python = stage / "Python"
    shutil.copytree(APP, stage / "Application", dirs_exist_ok=True)
    for path in EXTRA_FILES:
        shutil.copyfile(path, stage / "Application" / path.name)
    (stage / "Application" / "release-version.txt").write_bytes(version_file())
    ns = "http://schemas.microsoft.com/wix/2006/wi"
    ET.register_namespace("", ns)

    def tag(name):
        return f"{{{ns}}}{name}"

    def restore_tcl(directory, dest):
        for component in directory.findall(tag("Component")):
            for file in component.findall(tag("File")):
                name = file.attrib["Name"]
                if name.endswith((".lib", ".vc", ".c", ".nmake", ".cat")):
                    continue
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(BUILD / "tcl-dark" / "File" / file.attrib["Id"], dest / name)
        for subdir in directory.findall(tag("Directory")):
            name = subdir.get("Name")
            if name and name not in ("Catalogs", "nmake", "test", "tests"):
                restore_tcl(subdir, dest / name)

    tcl = ET.parse(BUILD / "tcltk.wxs").getroot()
    for directory_id, destination in (("DLLs", python), ("tcl", python / "tcl"),
                                      ("Lib_tkinter", python / "Lib" / "tkinter")):
        directory = next(d for d in tcl.iter(tag("Directory")) if d.get("Id") == directory_id)
        restore_tcl(directory, destination)
    (python / "python313._pth").write_text("python313.zip\n.\nLib\n..\\Application\n", encoding="ascii")

    def add(parent, kind, **attributes):
        return ET.SubElement(parent, tag(kind), attributes)

    def identifier(prefix, path):
        return prefix + uuid.uuid5(uuid.NAMESPACE_URL, f"fr.comptaplus.app/{path}").hex

    wix = ET.Element(tag("Wix"))
    product = add(wix, "Product", Id="*", Name=name, Language="1036", Version=VERSION,
                  Manufacturer=name, UpgradeCode="{C7D75A51-AC7B-4A9D-A17F-1B4D3D640F15}")
    add(product, "Package", InstallerVersion="500", Compressed="yes", InstallScope="perUser",
        Platform="x64", Description=f"{name} – Gestion commerciale")
    add(product, "MajorUpgrade", DowngradeErrorMessage=f"Une version plus récente de {name} est déjà installée.")
    add(product, "MediaTemplate", EmbedCab="yes", CompressionLevel="high")
    add(product, "UIRef", Id="WixUI_Minimal")
    add(product, "WixVariable", Id="WixUILicenseRtf", Value=str(PACKAGING / "notice-windows.rtf"))
    feature = add(product, "Feature", Id="ComptaPlus", Title=name, Level="1")
    if icon:
        add(product, "Icon", Id="GestionPlusIcon", SourceFile=str(icon))
        add(product, "Property", Id="ARPPRODUCTICON", Value="GestionPlusIcon")
    target = add(product, "Directory", Id="TARGETDIR", Name="SourceDir")
    appdata = add(target, "Directory", Id="LocalAppDataFolder")
    install = add(appdata, "Directory", Id="INSTALLFOLDER", Name="Compta Plus")
    file_ids = {}

    def add_tree(source, parent):
        directory_id = parent.attrib["Id"]
        component_id = "Files_" + directory_id
        relative = source.relative_to(stage).as_posix()
        guid = uuid.uuid5(uuid.NAMESPACE_URL, f"fr.comptaplus.app/windows-directory/{relative}")
        component = add(parent, "Component", Id=component_id, Guid=f"{{{guid}}}", Win64="yes")
        add(component, "RegistryValue", Root="HKCU", Key="Software\\Compta Plus\\Installer\\Folders",
            Name=directory_id, Type="integer", Value="1", KeyPath="yes")
        add(component, "RemoveFolder", Id="Remove_" + directory_id, On="uninstall")
        add(feature, "ComponentRef", Id=component_id)
        for path in sorted(source.iterdir()):
            rel = path.relative_to(stage).as_posix()
            if path.is_dir():
                if not any(child.is_file() for child in path.rglob("*")):
                    continue
                directory = add(parent, "Directory", Id=identifier("D", rel), Name=path.name)
                add_tree(path, directory)
            else:
                file_id = identifier("F", rel)
                add(component, "File", Id=file_id, Name=path.name, Source=str(path))
                file_ids[rel] = file_id

    add_tree(stage, install)
    menu = add(target, "Directory", Id="ProgramMenuFolder")
    shortcuts = add(menu, "Component", Id="MenuShortcut", Guid="{AE905023-236A-46B9-89B9-85F24C834F13}", Win64="yes")
    add(shortcuts, "Shortcut", Id="StartMenuShortcut", Name=name,
        Description=f"Ouvrir {name}", Target=f"[#{file_ids['Python/pythonw.exe']}]",
        Arguments=f'-B "[#{file_ids["Application/main.py"]}]"', WorkingDirectory="INSTALLFOLDER",
        **({"Icon": "GestionPlusIcon"} if icon else {}))
    add(shortcuts, "RegistryValue", Root="HKCU", Key="Software\\Compta Plus\\Installer",
        Name="StartMenuShortcut", Type="integer", Value="1", KeyPath="yes")
    add(feature, "ComponentRef", Id="MenuShortcut")
    ET.indent(wix)
    ET.ElementTree(wix).write(BUILD / "compta-plus.wxs", encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    import sys

    actions = {"mac": make_mac_stage, "win": lambda: prepare_windows(icon=PACKAGING / "gestion-plus.ico")}
    check_application()
    BUILD.mkdir(exist_ok=True)
    OUTPUT.mkdir(exist_ok=True)
    actions[sys.argv[1]]()
