"""Paramétrage serveur par dossier ; aucun secret ne revient à l'interface."""
import base64
import datetime as dt
import email
import email.policy
import imaplib
import ipaddress
import json
import os
import re
import socket
import ssl
import stat
import tempfile
from pathlib import Path

import gedon_coffre as vault
import gedon_mail as mail

MAX_MAIL = 24 * 1024 * 1024
HOST = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",re.I)
ADDRESS = re.compile(r"[a-z0-9_+.%'-]{1,120}@[a-z0-9.-]{3,190}",re.I)

PRESETS = {
    "ovh": dict(label="OVHcloud (MX Plan / Zimbra)",protocol="IMAP",host="imap.mail.ovh.net",port=993,
                encryption="SSL/TLS",auth="Mot de passe de la boîte",ready=True),
    "google": dict(label="Google (Gmail / Workspace)",protocol="IMAP",host="imap.gmail.com",port=993,
                   encryption="SSL/TLS",auth="Mot de passe d’application",ready=True,
                   note="Utilise un mot de passe d’application si ton compte Google l’autorise, jamais ton mot de passe Gmail."),
    "microsoft": dict(label="Microsoft 365 (professionnel)",protocol="Microsoft Graph",host="graph.microsoft.com",
                      port=443,encryption="HTTPS",auth="Application Microsoft Entra",ready=True,
                      note="Utilise une application autorisée à lire uniquement cette boîte."),
    "outlook": dict(label="Outlook.com / Hotmail (personnel)",protocol="IMAP",host="outlook.office365.com",
                    port=993,encryption="SSL/TLS",auth="Connexion Microsoft (OAuth 2.0)",ready=False,
                    note="Préréglage disponible. La connexion Microsoft personnelle n’est pas encore intégrée à cette recette."),
    "imap": dict(label="Autre fournisseur (réglages manuels)",protocol="IMAP",host="",port=993,
                 encryption="SSL/TLS",auth="Mot de passe IMAP",ready=True),
}

def path_for(root, key):
    if not re.fullmatch(r"[a-f0-9]{32}", key):
        raise ValueError("Dossier invalide.")
    return Path(root) / ".gedon-boites" / (key+".json")

def read(root,key):
    p=path_for(root,key)
    try:
        # Refuse unsafe permissions rather than read a secret exposed by a restore.
        with os.fdopen(os.open(p,os.O_RDONLY | os.O_NOFOLLOW),"r",encoding="utf-8") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
                raise ValueError("Les permissions du fichier de connexion GED&ON doivent être privées.")
            return json.loads(f.read(8192))
    except FileNotFoundError:
        return None

def public(c):
    if not c:
        return {"provider":"", "enabled":False, "auto":False}
    return {k:v for k,v in c.items() if k!="secret"}

def required(body,key,limit=260):
    v=body.get(key)
    if not isinstance(v,str) or not v.strip() or len(v)>limit or any(ord(x)<32 or ord(x)==127 for x in v):
        raise ValueError("Vérifiez les informations de connexion.")
    return v if key=="secret" else v.strip()

def make(body,old):
    if not isinstance(body,dict):
        raise ValueError("Paramètres de boîte invalides.")
    provider=body.get("provider")
    if provider=="off":
        return {**(old or {"provider":"off"}),"enabled":False,"auto":False}
    preset=PRESETS.get(provider) if isinstance(provider,str) else None
    if not preset:
        raise ValueError("Choisis un fournisseur ou les réglages manuels.")
    if not preset["ready"]:
        raise ValueError(preset["note"])
    address=required(body,"address").lower()
    if not ADDRESS.fullmatch(address):
        raise ValueError("Adresse de boîte invalide.")
    c=dict(provider=provider,address=address,enabled=True,auto=body.get("auto") is True)
    if provider=="microsoft":
        for k in ("tenant","client"):
            c[k]=required(body,k).lower()
            if not mail.UUID.fullmatch(c[k]):
                raise ValueError("Renseignez les identifiants Microsoft Entra.")
    else:
        c["host"]=(preset["host"] if provider=="google" or not body.get("host") else required(body,"host")).lower()
        if not HOST.fullmatch(c["host"]):
            raise ValueError("Saisissez le nom DNS public du serveur IMAP, sans URL.")
        c["user"]=(required(body,"user") if body.get("user") else address)
        c["folder"]=(required(body,"folder",160) if body.get("folder") else "INBOX")
        if not re.fullmatch(r"[ -~]+",c["folder"]):
            raise ValueError("Utilisez le nom IMAP du dossier (INBOX pour la réception).")
    # Changing the account/host/folder never reuses a stored password.
    same=bool(old and all(old.get(k)==v for k,v in c.items() if k not in {"enabled","auto"}))
    c["secret"]=required(body,"secret",2048) if body.get("secret") else (old.get("secret") if same else "")
    if not c["secret"]:
        raise ValueError("Saisissez le mot de passe de la boîte ou le secret Microsoft.")
    if provider=="google":
        code=c["secret"].replace(" ","")
        if not re.fullmatch(r"[a-zA-Z0-9]{16}",code):
            raise ValueError("Saisis le mot de passe d’application Google de 16 caractères, pas le mot de passe du compte.")
        c["secret"]=code
    c["since"]=old["since"] if same else mail.now()
    return c

def write(root,key,body):
    p=path_for(root,key)
    if body.get("provider")=="forget":
        # A non-secret tombstone also suppresses legacy environment setup.
        c={"provider":"off","enabled":False,"auto":False}
    else:
        c=make(body,read(root,key))
    p.parent.mkdir(mode=0o700,exist_ok=True)
    st=p.parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Le dossier des connexions GED&ON doit être privé.")
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=".connexion-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(c,f,ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return public(c)

class PublicIMAP(imaplib.IMAP4_SSL):
    def _create_socket(self, timeout):
        addresses=socket.getaddrinfo(self.host,993,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast for a in addresses):
            raise OSError("Adresse IMAP non publique")
        err=None
        for family, kind, proto, _, addr in addresses[:4]:
            raw=socket.socket(family,kind,proto)
            try:
                raw.settimeout(timeout)
                raw.connect(addr)
                return self.ssl_context.wrap_socket(raw,server_hostname=self.host)
            except OSError as e:
                raw.close()
                err=e
        raise err or OSError("Connexion IMAP indisponible")

class ImapInbox:
    def __init__(self,c,connector=None):
        self.mailbox="imap:"+c["host"]+":"+c["user"]+":"+c["folder"]
        self.since=c["since"]
        self.parts={}
        self.ignored_message=False
        self.client=None
        try:
            self.client=(connector or PublicIMAP)(c["host"],993,ssl_context=ssl.create_default_context(),timeout=12)
            self.client.login(c["user"],c["secret"])
            folder='"'+c["folder"].replace('\\','\\\\').replace('"','\\"')+'"'
            self.check(self.client.select(folder,readonly=True))
            _, data=self.client.response("UIDVALIDITY")
            self.validity=(data or [None])[0]
            if not isinstance(self.validity,bytes) or not self.validity.isdigit():
                raise RuntimeError("Le serveur IMAP ne fournit pas d’identifiant de reprise.")
            self.mailbox+=":"+self.validity.decode("ascii")
        except (OSError,ValueError,RuntimeError,imaplib.IMAP4.error):
            self.close()
            raise RuntimeError("Connexion IMAP refusée. Vérifie le serveur, les identifiants et le dossier (lecture seule).") from None
    def close(self):
        if self.client:
            try: self.client.logout()
            except (OSError,imaplib.IMAP4.error): pass
            self.client=None
    @staticmethod
    def check(response):
        typ,data=response
        if typ!="OK":
            raise RuntimeError("Lecture IMAP interrompue ; la reprise reste possible.")
        return data
    def messages(self,since,until):
        start=dt.datetime.fromisoformat(since.replace("Z","+00:00")).date()-dt.timedelta(days=1)
        month="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[start.month-1]
        stamp=f"{start.day:02d}-{month}-{start.year}"
        ids=b" ".join(x for x in self.check(self.client.uid("SEARCH",None,"SINCE",stamp)) if isinstance(x,bytes)).split()
        # A broad search is never truncated silently.
        if len(ids)>1000 or any(not x.isdigit() for x in ids):
            raise RuntimeError("Trop de messages sur la période IMAP. Utilise une boîte ou un dossier dédié.")
        for uid in ids:
            self.parts={}
            self.ignored_message=False
            info=b" ".join(x for x in self.check(self.client.uid("FETCH",uid,"(RFC822.SIZE INTERNALDATE)")) if isinstance(x,bytes))
            size=re.search(rb"RFC822\.SIZE (\d+)",info)
            stamp=re.search(rb'INTERNALDATE "([^"]+)"',info)
            if not size or not stamp:
                raise RuntimeError("Message IMAP incomplet ; point de reprise conservé.")
            stamp=stamp.group(1).decode("ascii")
            m=re.fullmatch(r" *(\d+)-([A-Za-z]{3})-(\d{4}) (\d\d):(\d\d):(\d\d) ([+-]\d{4})",stamp)
            if not m:
                raise RuntimeError("Date IMAP invalide.")
            d,mo,y,h,mi,s,z=m.groups()
            months="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
            recu=dt.datetime.fromisoformat(f"{y}-{months.index(mo.title())+1:02d}-{int(d):02d}T{h}:{mi}:{s}{z[:3]}:{z[3:]}").astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
            if not since<=recu<until:
                continue
            mid=self.validity.decode("ascii")+":"+uid.decode("ascii")
            if not 0 < int(size.group(1)) <= MAX_MAIL:
                self.ignored_message=True
                yield dict(id=mid,receivedDateTime=recu)
                continue
            rows=self.check(self.client.uid("FETCH",uid,f"(BODY.PEEK[]<0.{MAX_MAIL+1}>)"))
            raw=next((x[1] for x in rows if isinstance(x,tuple)),None)
            if not isinstance(raw,bytes):
                raise RuntimeError("Message IMAP indisponible ; point de reprise conservé.")
            if len(raw)!=int(size.group(1)) or len(raw)>MAX_MAIL:
                raise RuntimeError("Message IMAP incomplet ; point de reprise conservé.")
            self.parts[mid]=email.message_from_bytes(raw,policy=email.policy.default)
            yield dict(id=mid,receivedDateTime=recu)
    def attachments(self,mid):
        if self.ignored_message:
            yield None
            return
        def walk(msg):
            # Never recurse into an attached email or ingest its body.
            if msg.get_content_maintype()=="message":
                return
            if msg.is_multipart():
                for p in msg.iter_parts(): yield from walk(p)
            else:
                yield msg
        for i,p in enumerate(walk(self.parts[mid])):
            filename=p.get_filename()
            mime=p.get_content_type()
            ext={"image/png":".png","image/jpeg":".jpg","application/pdf":".pdf"}.get(mime)
            # MIME images/PDF are real local parts, even if the sender did not name them.
            # Remote images in the HTML body are never fetched.
            if not filename:
                if not ext: continue
                filename=("Image reçue " if mime.startswith("image/") else "PDF reçu ")+str(i+1)+ext
            name=mail.name_for(filename)
            dispo=p.get_content_disposition()
            inline=dispo=="inline" or (p.get("Content-ID") and dispo!="attachment")
            if not name:
                yield None
                continue
            binary=p.get_payload(decode=True)
            if not binary or len(binary)>vault.MAX_FILE or (inline and ext and not mail.matches_mime(binary,mime)):
                yield None
                continue
            yield str(i),name,base64.b64encode(binary).decode("ascii")

def graph(c):
    return mail.Inbox((c["tenant"],c["client"],c["secret"],c["since"],c["address"]))

def connection(c):
    return graph(c) if c["provider"]=="microsoft" else ImapInbox(c)

def test(c):
    source=connection(c)
    if c["provider"]=="microsoft":
        # Read only one folder record, not its messages or attachments.
        path=source.root.rsplit("/",1)[0]
        source.fetch(mail.GRAPH+path+"?$select=id",path)
    else:
        source.close()
