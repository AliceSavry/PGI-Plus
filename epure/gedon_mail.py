"""Inbox-only intake for a configured mailbox. The vault owns the bytes; Exchange is read only."""
import base64
import datetime as dt
import hashlib
import json
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import PurePath

import gedon_coffre

MAILBOX = "factures@example.test"
ORIGIN = "Boîte de réception GED&ON"
GRAPH = "https://graph.microsoft.com"
def root_for(mailbox):
    return "/v1.0/users/" + urllib.parse.quote(mailbox, safe="@") + "/mailFolders/inbox/messages"

ROOT = root_for(MAILBOX)
ALLOWED = set(gedon_coffre.FORMATS)
ACCOUNTING = {".pdf", ".docx", ".xlsx", ".jpg", ".jpeg", ".png"}
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
SCHEMA = """CREATE TABLE IF NOT EXISTS gedon_arrivees_mail(
  dossier TEXT NOT NULL, provenance TEXT NOT NULL, version TEXT NOT NULL,
  etat TEXT NOT NULL, recu TEXT NOT NULL,
  PRIMARY KEY(dossier,provenance))"""
SCHEMA_CURSOR = """CREATE TABLE IF NOT EXISTS gedon_arrivees_mail_curseur(
  dossier TEXT NOT NULL, boite TEXT NOT NULL, dernier TEXT NOT NULL, PRIMARY KEY(dossier,boite))"""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def clean(value, max_length=140):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(c for c in unicodedata.normalize("NFC", value)
                  if not unicodedata.category(c).startswith("C")).split())[:max_length]


def name_for(name):
    if not isinstance(name, str) or any(c in name for c in "/\\:") or name.strip() in {"", ".", ".."}:
        return None
    name = clean(name, 180)
    suffix = PurePath(name).suffix.lower()
    return name if suffix in ALLOWED else None


def matches_mime(raw,mime):
    prefix={"application/pdf":b"%PDF-","image/png":b"\x89PNG\r\n\x1a\n","image/jpeg":b"\xff\xd8\xff"}.get(mime)
    return bool(prefix and isinstance(raw,bytes) and raw.startswith(prefix))


def _json(request, max_bytes=1024 * 1024):
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=18) as response:
            raw = response.read(max_bytes + 1)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Microsoft a refusé la lecture de la boîte (HTTP {error.code}).") from None
    except (OSError, ValueError):
        raise RuntimeError("Connexion Microsoft indisponible. Aucun courriel modifié.") from None
    if len(raw) > max_bytes:
        raise RuntimeError("Réponse Microsoft trop volumineuse ; le point de reprise est conservé.")
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError):
        raise RuntimeError("Réponse Microsoft illisible.") from None
    if not isinstance(data, dict):
        raise RuntimeError("Réponse Microsoft inattendue.")
    return data


def config_for(key, company, *, env=None):
    e = os.environ if env is None else env
    if e.get("GEDON_MAIL_DOSSIER_ID") != key:
        return None
    tenant, client, secret = (e.get("GEDON_MAIL_" + k, "") for k in ("TENANT_ID", "CLIENT_ID", "CLIENT_SECRET"))
    since = e.get("GEDON_MAIL_DEPUIS", "")
    if not UUID.fullmatch(tenant) or not UUID.fullmatch(client) or not secret or not re.fullmatch(r"\d{4}-\d\d-\d\d", since):
        return None
    try:
        start = dt.date.fromisoformat(since)
    except ValueError:
        return None
    mailbox = e.get("GEDON_MAIL_ADRESSE", "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._+-]{0,80}@[a-z0-9][a-z0-9.-]{0,150}\.[a-z]{2,63}",mailbox):
        return None
    return tenant, client, secret, start.isoformat() + "T00:00:00Z", mailbox


class Inbox:
    def __init__(self, config, request_json=None):
        self.ask = request_json or _json
        tenant, client, secret, self.since, self.mailbox = config
        self.root = root_for(self.mailbox)
        token = self.ask(urllib.request.Request(
            f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
            data=urllib.parse.urlencode({"client_id":client,"client_secret":secret,
                  "scope":GRAPH+"/.default","grant_type":"client_credentials"}).encode(),
            headers={"Content-Type":"application/x-www-form-urlencoded"}, method="POST")).get("access_token")
        if not isinstance(token, str) or not token or any(c in token for c in "\r\n"):
            raise RuntimeError("Autorisation Microsoft non obtenue.")
        self.headers = {"Authorization":"Bearer "+token, "Prefer":'IdType="ImmutableId"',
                        "Accept":"application/json"}

    def fetch(self, url, path, *, big=False):
        actual = urllib.parse.urlsplit(url)
        if actual.scheme != "https" or actual.netloc != "graph.microsoft.com" or actual.fragment or (
            urllib.parse.unquote(actual.path) != urllib.parse.unquote(path)
        ):
            raise RuntimeError("Lien de pagination Microsoft écarté.")
        return self.ask(urllib.request.Request(url, headers=self.headers),
                        max_bytes=(gedon_coffre.MAX_BODY+65536 if big else 1024*1024))

    def pages(self, path, params):
        link = GRAPH + path + "?" + urllib.parse.urlencode(params)
        visited=set()
        while link:
            if not isinstance(link,str) or len(visited)>=100 or link in visited:
                raise RuntimeError("Pagination Microsoft incomplète ; aucun point de reprise avancé.")
            visited.add(link)
            result = self.fetch(link,path)
            values = result.get("value")
            if not isinstance(values,list) or any(not isinstance(x,dict) for x in values):
                raise RuntimeError("Liste Microsoft incomplète.")
            yield from values
            link = result.get("@odata.nextLink")

    def messages(self, since, until):
        return self.pages(self.root,{"$select":"id,receivedDateTime,hasAttachments",
            "$filter":f"receivedDateTime ge {since} and receivedDateTime lt {until}",
            "$top":25})

    def attachments(self, mid):
        path = self.root + "/" + urllib.parse.quote(mid,safe="") + "/attachments"
        for meta in self.pages(path,{"$select":"id,name,size,isInline,contentType","$top":25}):
            rawname=meta.get("name")
            mime=str(meta.get("contentType") or "").split(";",1)[0].strip().lower()
            ext={"image/png":".png","image/jpeg":".jpg","application/pdf":".pdf"}.get(mime)
            name = name_for(rawname if rawname else "Document reçu"+ext if ext else None)
            aid = meta.get("id")
            size = meta.get("size")
            inline=meta.get("isInline")
            if (not name or type(inline) is not bool or
                meta.get("@odata.type") != "#microsoft.graph.fileAttachment" or not isinstance(aid,str) or
                type(size) is not int or not 0 < size <= gedon_coffre.MAX_FILE):
                yield None
                continue
            url = path + "/" + urllib.parse.quote(aid,safe="")
            data = self.fetch(GRAPH+url,url,big=True)
            if (data.get("@odata.type") != "#microsoft.graph.fileAttachment"
                or data.get("isInline") is not inline or data.get("id") != aid
                or data.get("name") != rawname):
                raise RuntimeError("La pièce jointe a changé pendant le téléchargement.")
            content=data.get("contentBytes")
            if inline and ext:
                try: valid=matches_mime(base64.b64decode(content or "",validate=True),mime)
                except (ValueError,TypeError): valid=False
                if not valid:
                    yield None
                    continue
            yield aid,name,content


def _cursor(store,key,mailbox):
    with store.connexion() as db:
        db.execute(SCHEMA_CURSOR)
        row = db.execute("SELECT dernier FROM gedon_arrivees_mail_curseur WHERE dossier=? AND boite=?",(key,mailbox)).fetchone()
    return row[0] if row else None


def _advance(store,key,mailbox,until):
    with store.connexion() as db:
        db.execute(SCHEMA_CURSOR)
        db.execute("""INSERT INTO gedon_arrivees_mail_curseur VALUES (?,?,?) ON CONFLICT(dossier,boite)
                   DO UPDATE SET dernier=max(dernier,excluded.dernier)""",(key,mailbox,until))


def state(store,key):
    with store.connexion() as db:
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gedon_arrivees_mail'").fetchone()
        if not exists:
            return []
        rows=db.execute("""SELECT version,MIN(etat),max(recu) FROM gedon_arrivees_mail
              WHERE dossier=? AND etat!='doublon' GROUP BY version ORDER BY max(recu) DESC LIMIT 100""",(key,)).fetchall()
    return [{"id":ver,"etat":etat,"recu":recu} for ver,etat,recu in rows]


def _mark(store,key,source,version,etat,recu):
    with store.connexion() as db:
        db.execute(SCHEMA)
        db.execute("""INSERT INTO gedon_arrivees_mail VALUES (?,?,?,?,?) ON CONFLICT(dossier,provenance)
          DO UPDATE SET etat=excluded.etat""",(key,source,version,etat,recu))


def _known(store,key,source):
    with store.connexion() as db:
        db.execute(SCHEMA)
        return db.execute("SELECT version,etat FROM gedon_arrivees_mail WHERE dossier=? AND provenance=?",(key,source)).fetchone()


def rejetes(store,key):
    with store.connexion() as db:
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gedon_arrivees_mail'").fetchone()
        if not exists:
            return set()
        return {r[0] for r in db.execute("SELECT DISTINCT version FROM gedon_arrivees_mail WHERE dossier=? AND etat LIKE 'rejete:%'",(key,))}


def gerer_rejet(store,key,version,reintegrer=False):
    if not isinstance(version,str) or not re.fullmatch(r"[a-f0-9]{64}",version):
        raise ValueError("Pièce reçue invalide.")
    with store.connexion() as db:
        db.execute(SCHEMA)
        if reintegrer:
            res=db.execute("""UPDATE gedon_arrivees_mail SET etat=substr(etat,8)
                WHERE dossier=? AND version=? AND etat LIKE 'rejete:%'""",(key,version))
        else:
            res=db.execute("""UPDATE gedon_arrivees_mail SET etat='rejete:'||etat
                WHERE dossier=? AND version=? AND etat IN ('stocke','a_verifier','lecture_a_verifier','document_a_classer','indexation_echec')""",(key,version))
        if not res.rowcount:
            raise ValueError("Seule une pièce en attente peut être rejetée ; aucune donnée modifiée.")


def indiquer_classe(store,key,version):
    with store.connexion() as db:
        db.execute(SCHEMA)
        db.execute("""UPDATE gedon_arrivees_mail SET etat=CASE WHEN etat='a_verifier'
                  THEN 'classe_facture' ELSE 'classe_document' END
                  WHERE dossier=? AND version=? AND etat IN ('a_verifier','lecture_a_verifier','document_a_classer')""",(key,version))


def indexer(store,key,piece):
    result = (gedon_coffre.analyser(store,key,piece["id"]) if piece["nature"]=="auto"
              else {"mode":"pièce seule"})
    active = gedon_coffre.chercher(store,key,piece["id"])
    c = dict(active["classement"])
    # Do not replace labels that a user already corrected.
    suggestions = {"titre":clean(PurePath(piece["nom"]).stem), "categorie":"Facture fournisseur" if result.get("mode")!="pièce seule" else "Pièce reçue par mail",
                   "client":clean(result.get("supplier_name")), "reference":clean(result.get("invoice_number"))}
    for k,v in suggestions.items():
        if v and not c.get(k):
            c[k] = v
    date = result.get("date","")
    if isinstance(date,str) and re.fullmatch(r"\d{4}-\d\d-\d\d",date) and not c.get("date_document"):
        c["date_document"] = date
    if ORIGIN not in c["mots_cles"] and len(c["mots_cles"]) < 25:
        c["mots_cles"] = [*c["mots_cles"],ORIGIN]
    gedon_coffre.classer(store,key,{"id":piece["id"],"revision":active["revision_classement"],"classement":c})
    complete = result.get("mode")!="pièce seule" and bool(result.get("invoice_number")) and result.get("amount_ttc") is not None
    if complete:
        return "a_verifier"
    return "document_a_classer" if piece["nature"]=="autre" or result.get("mode")=="pièce seule" else "lecture_a_verifier"


def sync(store,key,inbox,*,until=None,replay_from=None):
    until = until or now()
    since = max(replay_from or _cursor(store,key,inbox.mailbox) or inbox.since,inbox.since)
    counts = dict(messages=0,deposes=0,proposes=0,a_verifier=0,a_classer=0,doublons=0,echecs=0,ignores=0)
    if since >= until:
        return counts
    from gedon_reception import recevoir
    for message in inbox.messages(since,until):
        counts["messages"]+=1
        mid,recu=message.get("id"),message.get("receivedDateTime")
        if not isinstance(mid,str) or not mid or not isinstance(recu,str):
            raise RuntimeError("Message incomplet ; point de reprise conservé.")
        for attachment in inbox.attachments(mid):
            if attachment is None:
                counts["ignores"]+=1
                continue
            aid,nom,content=attachment
            source=hashlib.sha256(json.dumps([inbox.mailbox,mid,aid],ensure_ascii=True).encode()).hexdigest()
            if _known(store,key,source):
                continue
            try:
                fresh=recevoir(store,key,nom,content,recu)
            except ValueError:
                counts["ignores"]+=1
                continue
            counts["deposes" if fresh else "doublons"]+=1
            if fresh: counts["a_classer"]+=1
    if replay_from is None and not counts["echecs"]:
        _advance(store,key,inbox.mailbox,until)
    return counts
