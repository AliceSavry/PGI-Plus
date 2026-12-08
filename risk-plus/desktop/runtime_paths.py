"""Runtime locations for the installed, portable and source editions.

When the app runs from source, everything stays next to the Python files, as
before.  When it runs from the single-file Windows executable, the code and the
read-only resources live in a temporary extraction folder (``sys._MEIPASS``)
while the person's data must survive: the workspace, attachments, generated
documents and DUERP versions are kept next to the executable (or, if that
folder is read-only, in ``%LOCALAPPDATA%\\RiskPlus``).

``RISKPLUS_HOME`` overrides the data folder; the build checks and the
screenshot mode can use it to try the packaged layout without installing
anything.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

#: Folder holding the Python modules and the bundled read-only resources.
BUNDLE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
#: True inside the PyInstaller executable.
IS_FROZEN = bool(getattr(sys, "frozen", False))
VERSION_FILE = Path(BUNDLE_DIR) / "release-version.txt"
IS_INSTALLED = VERSION_FILE.is_file()
if not IS_INSTALLED:
    VERSION_FILE = Path(BUNDLE_DIR).parent / "VERSION"
VERSION = VERSION_FILE.read_text(encoding="ascii").strip() if VERSION_FILE.is_file() else "2.0.6"
APP_FOLDER = "RiskPlus"
#: Read-only resources copied out of the executable on first use.
RESOURCES = ("data", "assets", "mechanics.json")


def _is_writable(folder: str) -> bool:
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".riskplus-write-test")
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def home_directory() -> str:
    """The folder where the application may write its data."""
    override = os.environ.get("RISKPLUS_HOME")
    if override:
        os.makedirs(override, exist_ok=True)
        return os.path.abspath(override)
    if IS_INSTALLED:
        if sys.platform == "win32":
            base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/AppData/Local")
        elif sys.platform == "darwin":
            base = os.path.expanduser("~/Library/Application Support")
        else:
            base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        return os.path.join(base, APP_FOLDER)
    if not IS_FROZEN:
        return BUNDLE_DIR
    executable_folder = os.path.dirname(os.path.abspath(sys.executable))
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    for folder in (executable_folder, os.path.join(local, APP_FOLDER)):
        if _is_writable(folder):
            return folder
    return os.path.expanduser("~")


def open_path(path: str) -> None:
    """Open a document or folder with the system's default application."""
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def _copy_resource(source: str, target: str) -> None:
    try:
        if os.path.isdir(source):
            os.makedirs(target, exist_ok=True)
            for name in os.listdir(source):
                _copy_resource(os.path.join(source, name), os.path.join(target, name))
        elif os.path.isfile(source):
            if not os.path.exists(target) or os.stat(target).st_mtime_ns != os.stat(source).st_mtime_ns:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(source, target)
    except OSError:
        # A missing optional resource must never stop the application.
        pass


def ensure_ready() -> str:
    """Prepare the data folder and tell the model modules where it is."""
    home = home_directory()
    if os.path.abspath(home) == os.path.abspath(BUNDLE_DIR):
        os.environ.pop("RISKPLUS_HOME", None)
        return BUNDLE_DIR
    for name in RESOURCES:
        _copy_resource(os.path.join(BUNDLE_DIR, name), os.path.join(home, name))
    os.environ["RISKPLUS_HOME"] = home
    return home
