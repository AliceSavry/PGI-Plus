"""File locale des pièces reçues. Seules les pièces validées rejoignent le coffre."""
import base64
import datetime as dt
import hashlib
import json
from pathlib import PurePath

import gedon_coffre as vault
import gedon_office

SCHEMA="""CREATE TABLE IF NOT EXISTS gedon_reception(
 dossier TEXT NOT NULL, id TEXT NOT NULL, nom TEXT NOT NULL, mime TEXT NOT NULL,
 taille INTEGER NOT NULL, recu TEXT NOT NULL, etat TEXT NOT NULL,
 octets BLOB, classement TEXT NOT NULL DEFAULT '{}', revision INTEGER NOT NULL DEFAULT 0,
 rejete_a TEXT, PRIMARY KEY(dossier,id))"""

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")

def _old(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE name='gedon_arrivees_mail'").fetchone()

def heriter(store,key):
    # Reprise prudente : les pièces déjà classées ne sont pas remises en attente.
    with store.connexion() as db:
        db.execute(SCHEMA)
        if not _old(db) or not db.execute("SELECT 1 FROM sqlite_master WHERE name='gedon_originaux'").fetchone():
            return
        db.execute("""INSERT OR IGNORE INTO gedon_reception(dossier,id,nom,mime,taille,recu,etat,rejete_a)
         SELECT a.dossier,a.version,o.nom,o.mime,o.taille,MIN(a.recu),
           CASE WHEN SUM(CASE WHEN a.etat LIKE 'rejete:%' THEN 1 ELSE 0 END)>0 THEN 'rejete' ELSE 'recu' END,
           CASE WHEN SUM(CASE WHEN a.etat LIKE 'rejete:%' THEN 1 ELSE 0 END)>0 THEN ? ELSE NULL END
         FROM gedon_arrivees_mail a JOIN gedon_originaux o ON o.dossier=a.dossier AND o.version=a.version
         WHERE a.dossier=? AND a.etat NOT IN ('doublon','classe_document','classe_facture')
         GROUP BY a.dossier,a.version,o.nom,o.mime,o.taille""",(now(),key))

def purger(store,key=None,*,instant=None):
    instant=instant or dt.datetime.now(dt.timezone.utc)
    seuil=(instant-dt.timedelta(days=30)).isoformat(timespec="seconds").replace("+00:00","Z")
    with store.connexion() as db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute(SCHEMA)
        where=" AND dossier=?" if key else ""
        return db.execute("""UPDATE gedon_reception SET etat='expire',octets=NULL,nom='',mime='',
             taille=0,classement='{}',revision=revision+1,rejete_a=NULL
             WHERE etat='rejete' AND rejete_a<=?"""+where, (seuil,key) if key else (seuil,)).rowcount

def masquees(store,key):
    heriter(store,key)
    with store.connexion() as db:
        return {r[0] for r in db.execute("SELECT id FROM gedon_reception WHERE dossier=? AND etat<>'archive'",(key,))}

def lire(store,key,version,original=False,*,rejet=False):
    version=vault._version(version)
    heriter(store,key)
    with store.connexion() as db:
        row=db.execute("""SELECT nom,mime,taille,recu,etat,classement,revision,rejete_a"""+
                       (",octets" if original else "")+" FROM gedon_reception WHERE dossier=? AND id=?",(key,version)).fetchone()
    if not row or row[4] in ("archive","expire") or (row[4]=="rejete" and not rejet):
        raise FileNotFoundError("Cette pièce reçue n’est pas accessible.")
    nom,mime,taille,recu,status,classe,r,t=row[:8]
    if status=="rejete" and t and dt.datetime.fromisoformat(t.replace("Z","+00:00"))+dt.timedelta(days=30)<=dt.datetime.now(dt.timezone.utc):
        purger(store,key)
        raise FileNotFoundError("Cette pièce rejetée a expiré.")
    classement=json.loads(classe)
    if not classement:
        classement=vault._classement({"titre":PurePath(nom).stem[:140],"categorie":"","mots_cles":[]})
    info={"id":version,"version":version,"nom":nom,"mime":mime,"taille":taille,"recu":recu,"depose_le":recu,
          "etat":status,"revision_classement":r,"classement":classement,"rejete_a":t,
          "nature":"autre","chemin":[],"reception":True}
    if not original:return info
    raw=row[8]
    if raw is None: raw=vault.chercher(store,key,version,original=True)[1]
    if hashlib.sha256(raw).hexdigest()!=version:
        raise ValueError("Le fichier reçu ne correspond plus à son empreinte.")
    return info,raw

def original_ou_coffre(store,key,version,original=False):
    if version in masquees(store,key):
        return lire(store,key,version,original,rejet=True)
    return vault.chercher(store,key,version,original)

def apercu(store,key,version):
    if version not in masquees(store,key):
        return vault.apercu(store,key,version)
    p,raw=lire(store,key,version,True,rejet=True)
    ext=PurePath(p["nom"]).suffix.lower()
    if ext in (".pdf",".png",".jpg",".jpeg"): return {"mode":"original"}
    value=vault._texte_brut(raw) if ext in (".txt",".csv") else gedon_office.lire_octets(raw,ext)
    return {"mode":"texte","texte":value[:18000],"tronque":len(value)>18000}

def lister(store,key):
    heriter(store,key)
    purger(store,key)
    with store.connexion() as db:
        rows=db.execute("SELECT id FROM gedon_reception WHERE dossier=? AND etat IN ('recu','attente_ecriture','rejete') ORDER BY recu DESC,id",(key,)).fetchall()
    return [lire(store,key,r[0],rejet=True) for r in rows]

def recevoir(store,key,nom,content,recu):
    nom=nom.strip()
    ext=PurePath(nom).suffix.lower()
    if not nom or ext not in vault.FORMATS or any(c in nom for c in "/\\:"):
        raise ValueError("Format non pris en charge.")
    raw=base64.b64decode(content or "",validate=True)
    if not 0<len(raw)<=vault.MAX_FILE:
        raise ValueError("Taille de la pièce non prise en charge.")
    if ext in (".docx",".xlsx",".pptx"): gedon_office.verifier(raw,ext)
    elif ext in (".txt",".csv"): vault._texte_brut(raw)
    else:
        prefix={".pdf":b"%PDF-",".png":bytes.fromhex("89504e470d0a1a0a"),".jpeg":bytes.fromhex("ffd8ff"),".jpg":bytes.fromhex("ffd8ff")}[ext]
        if not raw.startswith(prefix):
            raise ValueError("Le contenu ne correspond pas au format apparent.")
    version=hashlib.sha256(raw).hexdigest()
    with store.connexion() as db:
        db.execute(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        if vault._existe(db) and db.execute("SELECT 1 FROM gedon_originaux WHERE dossier=? AND version=?",(key,version)).fetchone():
            return False
        return bool(db.execute("""INSERT OR IGNORE INTO gedon_reception(dossier,id,nom,mime,taille,recu,etat,octets)
              VALUES(?,?,?,?,?,?,'recu',?)""",(key,version,nom,vault.FORMATS[ext],len(raw),recu,raw)).rowcount)

def rejeter(store,key,version,*,retablir=False):
    purger(store,key)
    p=lire(store,key,version,rejet=True)
    source,cible=("rejete","recu") if retablir else ("recu","rejete")
    if p["etat"]!=source: raise ValueError("Cette pièce n’est pas dans l’état attendu. Une pièce liée au brouillard reste en attente.")
    with store.connexion() as db:
        if not db.execute("""UPDATE gedon_reception SET etat=?,rejete_a=?,revision=revision+1
             WHERE dossier=? AND id=? AND etat=? AND revision=?""",
                (cible,None if retablir else now(),key,version,source,p["revision_classement"])).rowcount:
            raise ValueError("La pièce a changé. Actualise la boîte de réception.")

def classer(store,key,body,*,pour_ecriture=False):
    if not isinstance(body,dict) or type(body.get("revision")) is not int:
        raise ValueError("Classement de pièce reçue invalide.")
    version=body.get("id")
    p=lire(store,key,version)
    if p["etat"]!="recu" or body["revision"]!=p["revision_classement"]:
        raise ValueError("La pièce a changé. Actualise la boîte de réception.")
    with store.connexion() as db:
        clean=vault._classement_modifie(store,key,db,body.get("classement",{}))
        if not clean.get("titre") or not clean.get("categorie"):
            raise ValueError("Renseigne un titre et un type de document avant de continuer.")
        if not db.execute("""UPDATE gedon_reception SET etat='attente_ecriture',classement=?,revision=revision+1
              WHERE dossier=? AND id=? AND etat='recu' AND revision=?""",
              (json.dumps(clean,ensure_ascii=False),key,version,body["revision"])).rowcount:
            raise ValueError("La pièce a changé. Actualise la boîte de réception.")
    if not pour_ecriture:
        try:
            archiver(store,key,version)
            terminer(store,key,[version])
        except Exception:
            remettre_en_attente(store,key,version)
            raise
    return {"id":version}

def remettre_en_attente(store,key,version):
    with store.connexion() as db:
        db.execute(SCHEMA)
        db.execute("""UPDATE gedon_reception SET etat='recu',revision=revision+1
                    WHERE dossier=? AND id=? AND etat='attente_ecriture'""",(key,version))

def archiver(store,key,version):
    p,raw=lire(store,key,version,True)
    if p["etat"]!="attente_ecriture": raise ValueError("Classe d’abord le justificatif.")
    result=vault.deposer(store,key,{"nom":p["nom"],"nature":"autre",
             "content":base64.b64encode(raw).decode("ascii"),"classement":p["classement"]},depuis_reception=True)
    if result["reprise"]:
        exist=result["piece"]
        if exist["classement"]!=p["classement"]:
            vault.classer(store,key,{"id":version,"revision":exist["revision_classement"],"classement":p["classement"]})
    return vault.chercher(store,key,version,original=True)[0]

def terminer_dans(db,key,versions):
    for version in set(versions):
        if not db.execute("""UPDATE gedon_reception SET etat='archive',octets=NULL,revision=revision+1
             WHERE dossier=? AND id=? AND etat='attente_ecriture'""",(key,version)).rowcount:
            raise ValueError("Le justificatif reçu a changé avant sa validation.")

def terminer(store,key,versions):
    with store.connexion() as db:
        db.execute("PRAGMA secure_delete=ON")
        terminer_dans(db,key,versions)

