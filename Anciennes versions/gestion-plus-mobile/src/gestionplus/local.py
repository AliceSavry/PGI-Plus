import hmac
from http.cookies import CookieError, SimpleCookie
import os
from pathlib import Path
import secrets
import sys
from threading import Thread
from urllib.parse import urlsplit


sys.path.insert(0, str(Path(__file__).resolve().with_name("core")))
import model
import webapp


COOKIE = "gp_mobile_session"
POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'"
)


class MobileHandler(webapp.WebHandler):
    def _send(self, status, body=b"", content_type="text/plain; charset=utf-8", extra_headers=None):
        headers = dict(extra_headers or {})
        headers["Content-Security-Policy"] = POLICY
        super()._send(status, body, content_type, headers)

    def _require_auth(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            cookie = None
        if self.headers.get("Host") in self.server.local_hosts and cookie is not None:
            try:
                supplied = cookie.value.encode("ascii")
            except UnicodeEncodeError:
                supplied = b""
            if hmac.compare_digest(supplied, self.server.session_key.encode("ascii")):
                return True
        self.close_connection = True
        self._error(403, "Ouvrez Gestion Plus depuis son icône.")
        return False

    def do_GET(self):
        if (self.headers.get("Host") in self.server.local_hosts
                and self.path == self.server.start_path):
            self._send(303, extra_headers={
                "Location": "/",
                "Set-Cookie": f"{COOKIE}={self.server.session_key}; HttpOnly; SameSite=Strict; Path=/",
            })
            return
        super().do_GET()


class MobileServer(webapp.GestionPlusServer):
    def __init__(self, path):
        path.mkdir(parents=True, exist_ok=True)
        os.environ["GESTION_PLUS_DATA"] = str(path)
        file = str(path / "dossier.json")
        if not Path(file).is_file():
            dossier = model.Dossier.create_blank(file, company={"name": "Mon dossier"})
        else:
            dossier = model.Dossier(path=file)
        super().__init__(("127.0.0.1", 0), dossier)
        self.RequestHandlerClass = MobileHandler
        self.session_key = secrets.token_urlsafe(32)
        self.start_path = "/ouvrir/" + secrets.token_urlsafe(32)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    def navigate(self, _widget, url, **_kwargs):
        return urlsplit(url).netloc == urlsplit(self.origin).netloc and urlsplit(url).scheme == "http"

    def start(self):
        Thread(target=self.serve_forever, daemon=True).start()

    def stop(self):
        self.shutdown()
        self.server_close()
