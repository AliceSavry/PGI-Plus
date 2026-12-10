from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch
import os, sys, tempfile, base64
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import solution_plus as app, gedon_mail_config as config

class IMAP:
    def __init__(self,host,port,**kw):
        assert host=="imap.mail.ovh.net" and port==993
        assert kw["ssl_context"].check_hostname
        later=datetime.now(timezone.utc)-timedelta(seconds=1)
        self.d=later.strftime("%d-%b-%Y %H:%M:%S +0000").encode()
        message=EmailMessage()
        message.set_content("Courriel fictif")
        message.add_alternative("<p>Signature</p><img src='cid:logo'>",subtype="html")
        message.get_payload()[1].add_related(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACklEQVR4nGNgAAIAAAUAAen63NgAAAAASUVORK5CYII="),maintype="image",subtype="png",cid="<logo>",filename="Signature.png")
        message.add_attachment(b"Contrat fictif, texte de recette",maintype="text",subtype="plain",filename="Contrat test.txt")
        message.add_attachment(b"Note de frais fictive",maintype="text",subtype="plain",filename="Justificatif test.txt")
        self.raw=message.as_bytes()
    def login(self,user,secret):
        assert user=="recette@example.test" and secret=="secret-recette-fictif"
    def select(self,name,readonly=False):
        assert readonly and name=='"INBOX"'
        return "OK",[b"1"]
    def response(self,name):
        assert name=="UIDVALIDITY"
        return name,[b"17"]
    def uid(self,op,*a):
        if op=="SEARCH":
            assert a[1]=="SINCE"
            return "OK",[b"48"]
        assert op=="FETCH" and a[0]==b"48"
        if "RFC822.SIZE" in a[1]:
            return "OK",[b'1 (RFC822.SIZE '+str(len(self.raw)).encode()+b' INTERNALDATE "'+self.d+b'")']
        assert "BODY.PEEK[]" in a[1]
        return "OK",[(b"1",self.raw),b")"]
    def logout(self): pass

with tempfile.TemporaryDirectory() as temp:
    root=Path(temp); os.environ["GESTION_PLUS_DATA"]=str(root/"gestion")
    with app.Server(("127.0.0.1",0),root/"data") as server:
        server.ajouter("Dossier fictif A")
        server.ajouter("Dossier fictif B")
        print(f"http://127.0.0.1:{server.server_port}/",flush=True)
        with patch.object(config,"PublicIMAP",IMAP):
            server.serve_forever()
