"""Use the Gestion Plus web routes within the browser's private filesystem."""

import base64
import contextlib
from email.message import Message
from io import BytesIO
import json
import os
from types import SimpleNamespace
import zipfile

os.environ["GESTION_PLUS_DATA"] = "/gestion-plus-local"

import model
import portable
from webapp import WebHandler


path = portable.active_path()
if os.path.isfile(path):
    dossier = model.Dossier(path=path)
else:
    dossier = model.Dossier.create_blank(path, company={"name": "Mon dossier"})


class BrowserRequest(WebHandler):
    def __init__(self, path, method, content_type, body):
        self.path = path
        self.command = method
        self.close_connection = False
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.headers["Content-Length"] = str(len(body))
        self.rfile = BytesIO(body)
        self.server = SimpleNamespace(dossier=dossier, lock=contextlib.nullcontext())

    def _require_auth(self):
        return True

    def _write_origin_allowed(self):
        return True

    def _send(self, status, body=b"", content_type="text/plain; charset=utf-8", extra_headers=None):
        headers = {"Content-Type": content_type, "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", **(extra_headers or {})}
        self.response = {"status": status, "headers": headers,
                         "body": base64.b64encode(body).decode("ascii")}


def handle(path, method, content_type, body):
    global dossier
    request = BrowserRequest(path, method, content_type, bytes(body.to_py()))
    if path == "/api/dossier/sauvegarde" and method == "GET":
        try:
            request._send(200, portable.export_backup(dossier), "application/zip")
        except (ValueError, OSError) as exc:
            request._error(400, str(exc))
    elif path == "/api/dossier/restauration" and method == "POST":
        try:
            dossier = portable.restore_backup(dossier, request.rfile.read())
        except (ValueError, TypeError, KeyError, AttributeError, OSError,
                RuntimeError, EOFError, zipfile.BadZipFile) as exc:
            message = (str(exc) if type(exc) is ValueError
                       else "Ce fichier de sauvegarde n’a pas pu être ouvert.")
            request._error(400, message)
        else:
            request._json(200, {"ok": True})
    elif method not in ("GET", "HEAD", "POST", "PUT", "DELETE"):
        request._error(405, "Méthode non prise en charge.")
    elif method in ("POST", "PUT", "DELETE") and path.startswith("/api/suite/"):
        request._error(400, "Les liaisons par fichier sont disponibles dans Gestion Plus sur ordinateur.")
    else:
        getattr(request, f"do_{method}")()
    return json.dumps(request.response, ensure_ascii=False)
