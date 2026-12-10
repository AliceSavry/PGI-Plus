from pathlib import Path
import base64, json, os, sys, tempfile
from urllib.parse import urlsplit, parse_qs, unquote
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageFont
import io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import solution_plus as app, gedon_mail as mail, gedon_coffre as vault

def png():
 im=Image.new("RGB",(1500,1050),"white")
 d=ImageDraw.Draw(im); font=ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf",48)
 for n,line in enumerate(["FOURNISSEUR FICTIF DE RECETTE","FACTURE N° REC-2026-821","Date : 10/12/2026","Libelle : FICTIF","TOTAL HT : 100,00 EUR","TVA 20 % : 20,00 EUR","TOTAL TTC : 120,00 EUR"]):
  d.text((70,70+n*108),line,font=font,fill="black")
 b=io.BytesIO();im.save(b,format="PNG");return b.getvalue()

def setup(server):
 key=server.ajouter("Entreprise fictive")
 test_id="00000000-0000-0000-0000-000000000001"
 os.environ.update(GEDON_MAIL_DOSSIER_ID=key,GEDON_MAIL_TENANT_ID=test_id,GEDON_MAIL_CLIENT_ID=test_id,
     GEDON_MAIL_CLIENT_SECRET="fictif",GEDON_MAIL_ADRESSE="factures@example.test",GEDON_MAIL_DEPUIS="2026-12-01",GEDON_MAIL_AUTO="0")
 return key

def fake(key,server):
 raw=png()
 recu="2026-12-10T09:00:00Z"
 orig="A-8"; doc={"id":orig,"name":"Facture reçue test.png","isInline":False,"size":len(raw),"@odata.type":"#microsoft.graph.fileAttachment"}
 def reply(req,**_):
  route=urlsplit(req.full_url); path=unquote(route.path); qs=parse_qs(route.query)
  if route.hostname=="login.microsoftonline.com":
   assert req.get_method()=="POST";return {"access_token":"fictif"}
  assert req.get_method()=="GET" and route.hostname=="graph.microsoft.com"
  assert "factures@example.test" in path and "mailFolders/inbox/messages" in path
  if path.endswith("/messages"):
   if "page" not in qs:
    # Repeat on each run intentionally, like a re-read after partial failure.
    return {"value":[{"id":"M1","receivedDateTime":recu}],"@odata.nextLink":mail.GRAPH+mail.ROOT+"?page=2"}
   return {"value":[{"id":"M2","receivedDateTime":recu},{"id":"M3","receivedDateTime":recu}]}
  if path.endswith("/M3/attachments"):
   return {"value":[{"id":"D-2","name":"Note-recette.txt","size":20,"isInline":False,"@odata.type":"#microsoft.graph.fileAttachment"}]}
  if path.endswith("/M3/attachments/D-2"):
   return {"id":"D-2","name":"Note-recette.txt","isInline":False,"@odata.type":"#microsoft.graph.fileAttachment","contentBytes":base64.b64encode(b"Note fictive Entreprise fictive").decode()}
  if path.endswith("/attachments"):
   return {"value":[doc,{"id":"logo","name":"Signature.png","size":len(raw),"isInline":True,"contentType":"image/png","@odata.type":"#microsoft.graph.fileAttachment"}]}
  if path.endswith("/logo"):
   return {"id":"logo","name":"Signature.png","isInline":True,"@odata.type":"#microsoft.graph.fileAttachment","contentBytes":base64.b64encode(raw).decode()}
  if path.endswith("/"+orig):
   return {**doc,"contentBytes":base64.b64encode(raw).decode()}
  raise AssertionError(path)
 orig_indexer=mail.indexer
 state={"first":True}
 def index(store,key,piece):
  data=vault.chercher(store,key,piece["id"],original=True)[1]
  assert data, "Original absent lors du début de l’indexation"
  if state["first"] and piece["nom"].endswith(".png"):
   assert data==raw
   state["first"]=False
   raise RuntimeError("Échec OCR fictif simulé")
  return orig_indexer(store,key,piece)
 return reply,index

if __name__=="__main__":
 with tempfile.TemporaryDirectory() as temp:
  root=Path(temp);os.environ["GESTION_PLUS_DATA"]=str(root/"gestion")
  with app.Server(("127.0.0.1",0),root/"data") as server:
   key=setup(server)
   reply,index=fake(key,server)
   print(f"http://127.0.0.1:{server.server_port}/",flush=True)
   with patch.object(mail,"_json",side_effect=reply),patch.object(mail,"indexer",side_effect=index):
    server.serve_forever()
