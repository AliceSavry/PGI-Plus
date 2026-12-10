# -*- coding: utf-8 -*-
"""Restauration d'une sauvegarde EBP complète (ZIP contenant un .bak).

Le programme EBP sauvegarde son dossier dans une archive ZIP qui contient un
fichier ``.bak`` SQL Server (Microsoft Tape Format) et des fichiers de
configuration XML.  Cette reconstruction ne stocke pas ses données dans SQL
Server ; pour reprendre une telle archive, elle restaure le ``.bak`` dans une
base **temporaire** du moteur SQL Server déjà installé par EBP, exporte les
tables utiles en JSON, puis supprime la base et les fichiers temporaires.

Aucune donnée du dossier EBP d'origine n'est modifiée. Le dossier de travail
de l'utilisateur n'est jamais exposé au service SQL Server : le ``.bak`` est
servi sur une boucle locale HTTP le temps de la copie, puis le serveur est
arrêté.
"""
from __future__ import annotations

import datetime as dt
import http.server
import json
import os
import shutil
import subprocess
import threading
import uuid
import zipfile

import ebp_compat
import model


class RestoreError(RuntimeError):
    """Erreur lisible par l'écran de restauration."""


TABLE_KINDS = {
    "Customer": "customer",
    "Supplier": "supplier",
    "Item": "item",
    "StockItem": "stockitem",
    "StockMovement": "stockmovement",
    "SaleDocument": "saledocument",
    "SaleDocumentLine": "saledocumentline",
    "PurchaseDocument": "purchasedocument",
    "PurchaseDocumentLine": "purchasedocumentline",
    "SaleCommitment": "salecommitment",
    "PurchaseCommitment": "purchasecommitment",
    "SaleSettlement": "salesettlement",
    "EbpSysOptions": "ebpsysoptions",
    "Vat": "vat",
    "SettlementMode": "settlementmode",
    "PaymentType": "paymenttype",
    "PriceListCategory": "pricelistcategory",
    "ItemFamily": "itemfamily",
    "Unit": "unit",
    "Ecotax": "ecotax",
    "Contact": "contact",
    "Address": "address",
    "DocumentLineAssociation": "documentlineassociation",
    "ItemComponent": "itemcomponent",
}

COMMERCIAL_GUID = "68308767-3676-4d79-b57c-980b9b3125c9"


# ---------------------------------------------------------------------------
# analyse de l'archive
# ---------------------------------------------------------------------------
def _xml_children(element, name):
    return [child for child in list(element) if child.tag.split("}")[-1] == name]


def _xml_text(element, name, default=""):
    for child in _xml_children(element, name):
        return (child.text or "").strip()
    return default


def _backup_string_values(value):
    result = {}
    for part in str(value or "").split(";"):
        if "=" in part:
            key, raw = part.split("=", 1)
            result[key.strip()] = raw.strip()
    return result


def _clean_database_name(value):
    text = str(value or "").strip()
    if "_" in text:
        head, tail = text.rsplit("_", 1)
        if len(tail) >= 32 and all(ch in "0123456789abcdefABCDEF-" for ch in tail):
            text = head
    return text.strip()


def analyze_zip(path):
    """Décrit les applications et les .bak d'une archive ZIP EBP."""
    path = os.path.abspath(path)
    if not zipfile.is_zipfile(path):
        raise RestoreError("Ce fichier n'est pas une archive ZIP lisible.")
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        apps = []
        # Les métadonnées les plus fiables sont dans $Config/backup.xml.
        backup_config = next((name for name in names
                              if name.lower().endswith("/$config/backup.xml")), "")
        if backup_config:
            try:
                import xml.etree.ElementTree as ET
                root = ET.fromstring(archive.read(backup_config))
                for entity in root.iter():
                    if entity.tag.split("}")[-1] != "BackupApplicationEntity":
                        continue
                    guid = _xml_text(entity, "ApplicationGuid")
                    name = _xml_text(entity, "ApplicationName")
                    version = _xml_text(entity, "ApplicationVersion")
                    database = _clean_database_name(_xml_text(entity, "DatabaseName"))
                    backup_string = _backup_string_values(_xml_text(entity, "BackupString"))
                    if not database:
                        database = _clean_database_name(backup_string.get("databaseName0", ""))
                    apps.append({
                        "guid": guid,
                        "name": name,
                        "version": version,
                        "database": database,
                        "date": _xml_text(entity, "DateStamp"),
                        "provider": _xml_text(entity, "ProviderVersion"),
                    })
            except Exception:
                apps = []
        # Certains ZIP n'ont pas $Config/backup.xml : on retombe sur les dossiers.
        if not apps:
            folders = sorted({name.split("/", 1)[0] for name in names
                              if "/" in name and "$Data" not in name})
            for guid in folders:
                baks = [name for name in names
                        if name.startswith(guid + "/") and name.lower().endswith(".bak")]
                if baks:
                    apps.append({"guid": guid, "name": "Application EBP", "version": "",
                                 "database": "", "date": "", "provider": ""})
        # Rattache chaque .bak à son application.
        for app in apps:
            guid = app.get("guid", "")
            backups = [info for info in infos
                       if info.filename.startswith(guid + "/")
                       and info.filename.lower().endswith(".bak")
                       and "/$data/" in info.filename.lower()]
            if not backups:
                continue
            info = max(backups, key=lambda item: item.file_size)
            app["backup_path"] = info.filename
            app["backup_size"] = info.file_size
            app["backup_date"] = "%04d-%02d-%02d" % info.date_time[:3]
            if not app.get("database"):
                app["database"] = _clean_database_name(os.path.basename(info.filename))
        usable = [app for app in apps if app.get("backup_path")]
        commercial = next((app for app in usable
                           if app.get("guid") == COMMERCIAL_GUID
                           or "gestion commerciale" in app.get("name", "").lower()), None)
        chosen = commercial or (usable[0] if usable else None)
        # Le raccourci donne le nom exact du dossier et le serveur SQL.
        shortcut = {}
        shortcut_name = next((name for name in names if name.lower().endswith(".shortcut")), "")
        if shortcut_name and chosen:
            try:
                import xml.etree.ElementTree as ET
                root = ET.fromstring(archive.read(shortcut_name))
                for item in root.iter():
                    if item.tag.split("}")[-1] != "DatabaseShortcut":
                        continue
                    if _xml_text(item, "ApplicationId") != chosen.get("guid"):
                        continue
                    connection = _xml_text(item, "ConnectionString")
                    parts = {}
                    for segment in connection.split(";"):
                        if "=" in segment:
                            key, value = segment.split("=", 1)
                            parts[key.strip().lower()] = value.strip()
                    shortcut = {
                        "database": _clean_database_name(parts.get("database", "")),
                        "version": _xml_text(item, "ApplicationVersion"),
                        "server": parts.get("data source", ""),
                    }
                    break
            except Exception:
                shortcut = {}
        total = sum(info.file_size for info in infos)
        result = {
            "entries": len(infos),
            "uncompressed": total,
            "applications": apps,
            "usable_applications": len(usable),
            "backup_count": len(usable),
            "database": (chosen or {}).get("database", ""),
            "version": (chosen or {}).get("version", ""),
            "application": (chosen or {}).get("name", ""),
            "backup_date": (chosen or {}).get("backup_date", ""),
            "backup_size": (chosen or {}).get("backup_size", 0),
            "backup_path": (chosen or {}).get("backup_path", ""),
            "guid": (chosen or {}).get("guid", ""),
            "shortcut": shortcut,
            "format": "Archive EBP complète (ZIP + image SQL Server .bak)",
        }
        return result


def choose_application(details, guid=None):
    apps = [app for app in (details or {}).get("applications", []) if app.get("backup_path")]
    if guid:
        selected = next((app for app in apps if app.get("guid") == guid), None)
        if selected:
            return selected
    if (details or {}).get("backup_path"):
        return next((app for app in apps
                     if app.get("backup_path") == details.get("backup_path")), apps[0])
    if not apps:
        raise RestoreError("Cette archive ne contient aucun fichier .bak exploitable.")
    return apps[0]


# ---------------------------------------------------------------------------
# serveur HTTP local pour le service SQL Server
# ---------------------------------------------------------------------------
class _LocalBackupServer:
    def __init__(self, archive_path, entry_name):
        self.archive_path = os.path.abspath(archive_path)
        self.entry_name = entry_name
        self.token = uuid.uuid4().hex
        self.httpd = None
        self.thread = None

    def __enter__(self):
        archive_path = self.archive_path
        entry_name = self.entry_name
        token = self.token

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):
                return

            def do_HEAD(self):
                self._serve(head_only=True)

            def do_GET(self):
                self._serve(head_only=False)

            def _serve(self, head_only=False):
                if self.path.split("?", 1)[0] != "/" + token + ".bak":
                    self.send_error(404)
                    return
                try:
                    with zipfile.ZipFile(archive_path) as archive:
                        info = archive.getinfo(entry_name)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/octet-stream")
                        self.send_header("Content-Length", str(info.file_size))
                        self.send_header("Connection", "close")
                        self.end_headers()
                        if head_only:
                            return
                        with archive.open(info) as source:
                            shutil.copyfileobj(source, self.wfile, 1024 * 1024)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if self.httpd:
                self.httpd.shutdown()
                self.httpd.server_close()
        except Exception:
            pass
        try:
            if self.thread:
                self.thread.join(timeout=3)
        except Exception:
            pass

    @property
    def url(self):
        port = self.httpd.server_address[1] if self.httpd else 0
        return f"http://127.0.0.1:{port}/{self.token}.bak"


# ---------------------------------------------------------------------------
# restauration et export
# ---------------------------------------------------------------------------
def _helper_script():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ebp_full_restore.ps1")


def _build_loaded(output_dir):
    loaded = {}
    for filename in sorted(os.listdir(output_dir)):
        if not filename.endswith(".json") or filename.startswith("_"):
            continue
        table = filename[:-5]
        kind = TABLE_KINDS.get(table)
        if not kind:
            continue
        try:
            with open(os.path.join(output_dir, filename), "r", encoding="utf-8") as handle:
                rows = json.load(handle)
        except (OSError, ValueError):
            continue
        if not isinstance(rows, list):
            continue
        header = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            for key in row.keys():
                if key not in seen:
                    seen.add(key)
                    header.append(key)
        loaded[kind] = {"header": header, "rows": rows, "file": filename}
    return loaded


def _read_error(output_dir):
    path = os.path.join(output_dir, "_error.json")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return str(payload.get("error") or "").strip()
    except (OSError, ValueError):
        return ""


def restore_zip(path, progress=None):
    """Restaure une archive ZIP EBP et renvoie (dossier, résumé d'import)."""
    def say(message):
        if progress:
            try:
                progress(str(message))
            except Exception:
                pass

    path = os.path.abspath(path)
    say("Analyse de l'archive EBP…")
    details = analyze_zip(path)
    application = choose_application(details)
    database = application.get("database") or "Dossier EBP"
    say(f"Dossier détecté : {database}")
    say(f"Moteur : {application.get('name') or 'EBP'} {application.get('version') or ''}".strip())
    # Ne pas utiliser tempfile.mkdtemp : sous Windows, Python peut créer un
    # dossier avec des droits que le processus PowerShell de restauration ne
    # peut pas écrire. Un dossier ordinaire hérite des droits du dossier de
    # données de l'application.
    output_dir = os.path.join(model.data_dir(), "ebp_restore_" + uuid.uuid4().hex[:12])
    os.makedirs(output_dir, exist_ok=True)
    server = _LocalBackupServer(path, application["backup_path"])
    try:
        with server:
            say("Préparation de la copie temporaire…")
            shortcut_server = (details.get("shortcut") or {}).get("server") or "localhost\\ebp"
            command = [
                "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", _helper_script(),
                "-BakUrl", server.url,
                "-DatabaseName", database,
                "-Server", shortcut_server,
                "-OutputDir", output_dir,
            ]
            env = os.environ.copy()
            env.setdefault("GP_SQL_PASSWORD", "@ebp78EBP")
            flags = 0
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                process = subprocess.Popen(
                    command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                    env=env, creationflags=flags,
                )
            except OSError as exc:
                raise RestoreError(f"Impossible de lancer la restauration : {exc}") from exc
            if process.stdout:
                for raw_line in process.stdout:
                    line = raw_line.rstrip()
                    if line.startswith("@@ "):
                        say(line[3:])
                    elif line.startswith("@@") and len(line) > 2:
                        say(line[2:].strip())
            try:
                process.wait(timeout=1200)
            except subprocess.TimeoutExpired:
                process.kill()
                raise RestoreError(
                    "La restauration a dépassé 20 minutes. La base temporaire peut avoir "
                    "été laissée en place ; relancez EBP ou utilisez une sauvegarde texte.")
            if process.returncode != 0:
                message = _read_error(output_dir)
                if not message:
                    message = ("La restauration a échoué. Vérifiez que le service SQL Server "
                               "installé par EBP est démarré, ou utilisez une sauvegarde texte.")
                raise RestoreError(message)
        metadata_path = os.path.join(output_dir, "_metadata.json")
        if not os.path.exists(metadata_path):
            message = _read_error(output_dir)
            raise RestoreError(message or "La restauration n'a produit aucune donnée exploitable.")
        say("Lecture des données restaurées…")
        loaded = _build_loaded(output_dir)
        if not loaded:
            raise RestoreError("Aucune table EBP exploitable n'a été produite par la restauration.")
        company_name = database or "Dossier EBP"
        dossier_path = model.next_dossier_path(company_name)
        dossier = model.Dossier.create_blank(dossier_path, company={"name": company_name})
        try:
            summary = ebp_compat._import_tables(
                dossier, loaded, replace=True, include_company=True)
            dossier.settings["ebp_source"] = {
                "kind": "zip_full_backup",
                "path": path,
                "database": database,
                "application": application.get("name", ""),
                "version": application.get("version", ""),
                "backup_date": application.get("backup_date", ""),
            }
            dossier.settings["restored_at"] = dt.datetime.now().isoformat(timespec="seconds")
            dossier.data["source"] = "Sauvegarde complète EBP"
            dossier.save()
            summary["source"] = path
            summary["format"] = "Sauvegarde complète EBP (ZIP SQL Server)"
            summary["kind"] = "ebp_full_backup"
            summary["restored_database"] = database
            summary["applications"] = details.get("applications", [])
            say("Dossier restauré.")
            return dossier, summary
        except Exception:
            try:
                model.drop_dossier_entry(dossier_path)
            except Exception:
                pass
            try:
                os.remove(dossier_path)
            except OSError:
                pass
            raise
    finally:
        try:
            shutil.rmtree(output_dir, ignore_errors=True)
        except Exception:
            pass


def analyze_or_none(path):
    try:
        return analyze_zip(path)
    except Exception:
        return None
