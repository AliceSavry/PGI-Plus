"""Vérification des versions publiques de Gestion Plus."""

import json
import re
import threading
import urllib.request
import webbrowser
from pathlib import Path
from queue import Empty, SimpleQueue
try:
    from tkinter import messagebox
except ImportError:  # Android uses its native dialog instead.
    messagebox = None


RELEASE_API = "https://api.github.com/repos/AliceSavry/PGI-Plus/releases/latest"
DOWNLOAD_PAGE = "https://alicesavry.github.io/PGI-Plus/#telecharger"
CHECK_INTERVAL = 30 * 60 * 1000
MAX_RESPONSE = 1024 * 1024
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


def latest_version(endpoint=RELEASE_API, prefix="v", *, channel_prerelease=False, required_asset=None):
    request = urllib.request.Request(endpoint, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "Gestion-Plus-update-check",
    })
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=5) as response:
            data = response.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            return None
        releases = json.loads(data)
        versions = []
        for release in releases if isinstance(releases, list) else [releases]:
            if not isinstance(release, dict) or release.get("draft"):
                continue
            if release.get("prerelease") and not channel_prerelease:
                continue
            tag = release.get("tag_name")
            if not isinstance(tag, str) or not tag.startswith(prefix):
                continue
            version = parse_version(tag[len(prefix):])
            filename = required_asset(version) if version and callable(required_asset) else required_asset
            if version and (filename is None or any(
                isinstance(asset, dict) and asset.get("name") == filename
                and asset.get("state") == "uploaded" and isinstance(asset.get("size"), int) and asset["size"] > 0
                for asset in (release.get("assets") or ())
            )):
                versions.append(version)
        return max(versions, default=None)
    except (OSError, ValueError):
        return None


def start_update_checks(root, *, current=None, product="Gestion Plus",
                        get_version=None, download_page=DOWNLOAD_PAGE):
    if current is None:
        current = installed_version()
    if current is None:
        return

    result = SimpleQueue()
    last_offered = current
    checking = False
    manual = False

    def check(user_requested=False):
        nonlocal checking, manual
        manual |= user_requested
        if checking:
            return
        checking = True
        threading.Thread(target=lambda: result.put((get_version or latest_version)()), daemon=True).start()
        root.after(200, display_result)

    def display_result():
        nonlocal last_offered, checking, manual
        try:
            available = result.get_nowait()
        except Empty:
            root.after(200, display_result)
            return
        checking = False
        requested, manual = manual, False
        if available is None:
            if requested:
                messagebox.showwarning("Vérifier la mise à jour", "La vérification est indisponible. Réessayez avec une connexion.", parent=root)
            return
        if available <= current:
            if requested:
                messagebox.showinfo("Vérifier la mise à jour", f"{product} est à jour.", parent=root)
            return
        if not requested and available <= last_offered:
            return
        last_offered = available
        number = ".".join(map(str, available))
        if messagebox.askyesno(
            f"Mise à jour de {product}",
            f"{product} {number} est disponible.\n\nOuvrir la page officielle de téléchargement ?",
            parent=root,
        ):
            webbrowser.open(download_page)

    def automatic():
        check()
        root.after(CHECK_INTERVAL, automatic)

    root.check_for_updates = lambda: check(True)
    root.after(1500, automatic)


def open_update_check(root):
    callback = getattr(root, "check_for_updates", None)
    if callback:
        callback()
    else:
        messagebox.showinfo("Vérifier la mise à jour", "Les mises à jour sont proposées dans l’édition installée.", parent=root)
