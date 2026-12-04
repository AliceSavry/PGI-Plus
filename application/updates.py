"""Vérification des versions publiques de Gestion Plus."""

import json
import re
import threading
import urllib.request
import webbrowser
from pathlib import Path
from queue import Empty, SimpleQueue
from tkinter import messagebox


RELEASE_API = "https://api.github.com/repos/AliceSavry/PGI-Plus/releases/latest"
DOWNLOAD_PAGE = "https://alicesavry.github.io/PGI-Plus/#telecharger"
CHECK_INTERVAL = 12 * 60 * 60 * 1000
MAX_RESPONSE = 256 * 1024
VERSION_PATTERN = re.compile(r"v?([0-9]{1,6})\.([0-9]{1,6})\.([0-9]{1,6})")


def parse_version(text):
    match = VERSION_PATTERN.fullmatch(text.strip()) if isinstance(text, str) else None
    return tuple(map(int, match.groups())) if match else None


def installed_version():
    try:
        return parse_version(Path(__file__).with_name("release-version.txt").read_text(encoding="ascii"))
    except (OSError, UnicodeError):
        return None


def application_label():
    version = installed_version()
    return "Gestion Plus " + ".".join(map(str, version)) if version else "Gestion Plus"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def latest_version():
    request = urllib.request.Request(RELEASE_API, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "Gestion-Plus-update-check",
    })
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=5) as response:
            data = response.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            return None
        release = json.loads(data)
        if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
            return None
        return parse_version(release.get("tag_name"))
    except (OSError, ValueError):
        return None


def start_update_checks(root):
    current = installed_version()
    if current is None:
        return

    result = SimpleQueue()
    last_offered = current

    def check():
        threading.Thread(target=lambda: result.put(latest_version()), daemon=True).start()
        root.after(200, display_result)

    def display_result():
        nonlocal last_offered
        try:
            available = result.get_nowait()
        except Empty:
            root.after(200, display_result)
            return
        root.after(CHECK_INTERVAL, check)
        if available is None or available <= last_offered:
            return
        last_offered = available
        number = ".".join(map(str, available))
        if messagebox.askyesno(
            "Mise à jour de Gestion Plus",
            f"Gestion Plus {number} est disponible.\n\nOuvrir la page officielle de téléchargement ?",
            parent=root,
        ):
            webbrowser.open(DOWNLOAD_PAGE)

    root.after(1500, check)
