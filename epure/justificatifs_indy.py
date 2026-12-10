"""Justificatifs Indy du dossier : un PDF vérifié par référence et date."""
import base64
import binascii
import hashlib
import re
from collections import Counter
from compta_snapshot import journaux_existants

MODULE="compta-justificatifs-indy"
REF=re.compile(r"FAC-\d{4}(?:0[1-9]|1[0-2])-\d{1,9}")
DATE=re.compile(r"\d{4}-\d{2}-\d{2}")


def metadata(store,key):
    with store.connexion() as db:
        return {r:day for r,day in db.execute(
            "SELECT objet,json_extract(contenu,'$.date') FROM etats WHERE dossier=? AND module=?",
            (key,MODULE))}


def candidates(store,key):
    drafts=(store.lire(key,"compta-brouillard")[1] or {}).get("ecritures",{}).values()
    rows=[(d.get("reference"),d.get("date")) for d in drafts if d.get("journal")=="VE"]
    state=store.lire(key,"compta")[1] or {}
    for book in journaux_existants(state):
        if book["id"]!="epure-"+key:
            continue
        rows.extend((e.get("reference"),e.get("date_piece")) for e in book["ecritures"]
                    if e.get("journal")=="VE" and e.get("statut")=="validee" and not e.get("extourne_de"))
    return Counter(rows)


def decoder(encoded):
    if not isinstance(encoded,str) or len(encoded)>7*1024*1024:
        raise ValueError("Joignez un PDF de 5 Mio maximum.")
    try:
        data=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error) as exc:
        raise ValueError("Contenu PDF invalide.") from exc
    if not data.startswith(b"%PDF-") or len(data)>5*1024*1024:
        raise ValueError("Joignez un PDF de 5 Mio maximum.")
    return data


def attach(store,key,p):
    ref,day=p.get("reference"),p.get("date")
    if not isinstance(ref,str) or not REF.fullmatch(ref) or not isinstance(day,str) or not DATE.fullmatch(day):
        raise ValueError("Référence Indy ou date de facture invalide.")
    if candidates(store,key)[(ref,day)]!=1:
        raise ValueError("La référence et la date doivent désigner une seule écriture VE dans ce dossier.")
    encoded=p.get("pdf")
    sha=hashlib.sha256(decoder(encoded)).hexdigest()
    rev,old=store.lire(key,MODULE,ref)
    if old:
        if old.get("sha256")!=sha or old.get("date")!=day:
            raise ValueError("Un PDF différent est déjà rattaché : aucun remplacement silencieux.")
        return dict(reference=ref,sha256=sha,existant=True)
    store.ecrire(key,MODULE,ref,rev,dict(date=day,sha256=sha,pdf=encoded))
    return dict(reference=ref,sha256=sha,existant=False)


def get_pdf(store,key,ref):
    if not isinstance(ref,str) or not REF.fullmatch(ref):
        raise FileNotFoundError("Pièce justificative introuvable.")
    _,r=store.lire(key,MODULE,ref)
    if not r or candidates(store,key)[(ref,r.get("date"))]!=1:
        raise FileNotFoundError("Pièce justificative non rattachée à une écriture unique.")
    data=decoder(r["pdf"])
    if hashlib.sha256(data).hexdigest()!=r["sha256"]:
        raise ValueError("L’empreinte du PDF ne correspond pas.")
    return data,ref+".pdf"
