"""Coffre GED&ON intégré : originaux immuables par dossier et OCR local à la demande."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import stat
import re
import subprocess
import sys
import tempfile
import unicodedata
from base_commune import Conflit
from pathlib import Path

import expense_ocr
import gedon_office
import gedon_relations
from imputation_gedon import nature_ocr

MAX_FILE = 10 * 1024 * 1024
MAX_BODY = (MAX_FILE + 2) // 3 * 4 + 8192
FORMATS = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
           ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
           ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
           ".txt": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8"}
NATURES = {"auto":"Reconnaissance automatique", "facture": "Facture fournisseur", "declaration": "Déclaration", "autre": "Autre justificatif"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS gedon_originaux (
  dossier TEXT NOT NULL REFERENCES dossiers(id),
  version TEXT NOT NULL,
  nom TEXT NOT NULL,
  mime TEXT NOT NULL,
  nature TEXT NOT NULL,
  depose_le TEXT NOT NULL,
  taille INTEGER NOT NULL,
  racine TEXT NOT NULL,
  stockage TEXT NOT NULL,
  format TEXT NOT NULL,
  empreinte_facture TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (dossier, version)
)
"""
CLASSEMENT = """
CREATE TABLE IF NOT EXISTS gedon_classement (
  dossier TEXT NOT NULL,
  version TEXT NOT NULL,
  revision INTEGER NOT NULL,
  contenu TEXT NOT NULL CHECK(json_valid(contenu)),
  chemin TEXT NOT NULL CHECK(json_valid(chemin)),
  remplace TEXT,
  PRIMARY KEY(dossier,version),
  UNIQUE(dossier,remplace),
  FOREIGN KEY(dossier,version) REFERENCES gedon_originaux(dossier,version),
  FOREIGN KEY(dossier,remplace) REFERENCES gedon_originaux(dossier,version)
)
"""
NIVEAUX = {"client":"Tiers",**gedon_relations.LABELS,"dossier":"Numéro de dossier","categorie":"Type de document",
           "contrat":"Référence de contrat","reference":"Référence produit ou pièce","annee":"Année","mois":"Mois"}
CHAMPS = ("titre","client","dossier","categorie","contrat","reference")
NOMMAGE = {"date":"Date","categorie":"Type de document","client":"Tiers",**gedon_relations.LABELS,"reference":"Référence",
           "titre":"Titre","dossier":"Numéro de dossier","contrat":"Référence de contrat"}
NOMMAGE_DEFAUT = ["date","categorie","client","reference"]
STOCKAGE_FICHIERS = """
CREATE TABLE IF NOT EXISTS gedon_fichiers_stockes(
  dossier TEXT NOT NULL, version TEXT NOT NULL, fichier TEXT NOT NULL,
  PRIMARY KEY(dossier,version),
  FOREIGN KEY(dossier,version) REFERENCES gedon_originaux(dossier,version)
)
"""
SELECT = "SELECT version, nom, mime, nature, depose_le, taille, stockage"


def _classement(raw):
    if not isinstance(raw,dict):
        raise ValueError("Le classement du document est illisible.")
    result={}
    for k in (*CHAMPS,*gedon_relations.CHAMPS):
        value=raw.get(k,"")
        if not isinstance(value,str) or len(value)>140 or any(ord(c)<32 or ord(c)==127 for c in value):
            raise ValueError("Un champ du classement est invalide (140 caractères maximum).")
        result[k]=unicodedata.normalize("NFC",value.strip())
    for k in gedon_relations.CHAMPS:
        field=k+"_id"
        result[field]=gedon_relations.identifiant(raw.get(field,""))
        if not result[field]:
            result[k]=""
    day=raw.get("date_document","")
    if day:
        if not isinstance(day,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",day):
            raise ValueError("La date du document est invalide.")
        dt.date.fromisoformat(day)
    result["date_document"]=day or ""
    words=raw.get("mots_cles",[])
    if not isinstance(words,list) or len(words)>25:
        raise ValueError("Renseignez au plus 25 mots-clés.")
    tags={}
    for word in words:
        if not isinstance(word,str) or len(word)>48 or any(ord(c)<32 or ord(c)==127 for c in word):
            raise ValueError("Un mot-clé ne doit pas dépasser 48 caractères.")
        word=unicodedata.normalize("NFC",word.strip())
        if word:
            tags.setdefault(word.casefold(),word)
    result["mots_cles"]=list(tags.values())
    return result


def _classement_modifie(store,dossier,db,raw,existant=None):
    if not isinstance(raw,dict):
        raise ValueError("Le classement du document est illisible.")
    clean=_classement({k:v for k,v in raw.items() if k not in gedon_relations.CHAMPS})
    if not any(clean[k+"_id"] or (existant or {}).get(k+"_id") for k in gedon_relations.CHAMPS):
        return clean
    reference=gedon_relations.catalogue(store,dossier,db)
    return gedon_relations.appliquer(clean,raw,reference,existant)


def _niveaux(value):
    if (not isinstance(value,list) or len(value)>6 or any(not isinstance(k,str) or k not in NIVEAUX for k in value)
            or len(set(value))!=len(value)):
        raise ValueError("Choisissez jusqu’à six niveaux différents pour l’arborescence.")
    return value


def normaliser_nommage(nommage):
    if (not isinstance(nommage,list) or len(nommage)>6
            or any(not isinstance(k,str) or k not in NOMMAGE for k in nommage)
            or len(set(nommage))!=len(nommage)):
        raise ValueError("Choisissez au plus six éléments différents pour le nom des fichiers.")
    return nommage


def _stock_fichiers(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gedon_fichiers_stockes'").fetchone() is not None


def fichier_stocke(db,dossier,version,extension):
    row=db.execute("SELECT fichier FROM gedon_fichiers_stockes WHERE dossier=? AND version=?",(dossier,version)).fetchone() if _stock_fichiers(db) else None
    if row is None:
        return version+extension
    n=row[0]
    if (not isinstance(n,str) or len(n.encode("utf-8"))>240 or any(c in n for c in "/\\:")
            or not n.endswith(extension) or n in (".","..") or any(ord(c)<32 or ord(c)==127 for c in n)):
        raise ValueError("Nom du fichier stocké GED&ON invalide.")
    return n


def nom_stocke(version,extension,classement,nommage):
    nommage=normaliser_nommage(nommage)
    if not nommage:
        return version+extension
    fields={**classement,"date":classement.get("date_document","")}
    parts=[_segment(fields[k],k) for k in nommage if fields.get(k)]
    if not parts:
        parts=["Document"]
    n=" - ".join(parts)
    # Taille en octets pour les systèmes fichiers macOS/Linux ; suffixe d’identité non modifié.
    prefix=n.encode("utf-8")[:180].decode("utf-8","ignore").strip(" .")
    return (prefix or "Document")+" - "+version[:16]+extension


def _segment(value,field):
    # Le segment peut être issu d’un libellé saisi. Ce n’est jamais un chemin fourni par la requête.
    if not value:
        value=NIVEAUX[field].replace(" / "," ou ")+" non renseigné"
    initial=unicodedata.normalize("NFC",value)
    segment=re.sub(r'[^\w .()&+·-]','_',initial).strip(" .")
    reserved=re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?",segment,re.I)
    if segment!=initial or len(segment)>48 or not segment or reserved:
        suffix=hashlib.sha256(initial.encode()).hexdigest()[:10]
        segment=(segment[:40].strip(" .") or "À classer")+"-"+suffix
    return segment


def _rangement(arborescence,classement,nature,now):
    day=classement["date_document"] or now[:10]
    fields={**classement,"categorie":classement["categorie"] or NATURES.get(nature,nature),
            "annee":day[:4],"mois":day[5:7]}
    return [_segment(fields[k],k) for k in arborescence]


def _avec_classement(info, row=None, remplace_par=None):
    revision,content,path,remplace=row or (0,"{}","[]",None)
    return {**info,"revision_classement":revision,"classement":_classement(json.loads(content)),
            "chemin":json.loads(path),"remplace":remplace,"remplace_par":remplace_par}


def _stock_classement(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gedon_classement'").fetchone() is not None

SCAN_HELPER = Path(__file__).with_name("gedon-vision")


def _version(version):
    if not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{64}", version):
        raise ValueError("Identifiant de version GED&ON invalide.")
    return version


def _existe(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gedon_originaux'").fetchone() is not None


def _meta(row):
    version, nom, mime, nature, depose_le, taille, stockage = row[:7]
    return dict(id=version, version=version, nom=nom, mime=mime, nature=nature, depose_le=depose_le, taille=taille, stockage=stockage)


def chercher(store, dossier, version, original=False):
    version = _version(version)
    with store.connexion() as db:
        row = db.execute(
            SELECT + ", racine, format FROM gedon_originaux WHERE dossier=? AND version=?",
            (dossier, version)
        ).fetchone() if _existe(db) else None
        classement = (db.execute("SELECT revision,contenu,chemin,remplace FROM gedon_classement WHERE dossier=? AND version=?",
                                (dossier,version)).fetchone() if _stock_classement(db) else None)
        corrige = (db.execute("SELECT version FROM gedon_classement WHERE dossier=? AND remplace=?",
                              (dossier,version)).fetchone() if _stock_classement(db) else None)
        physique=fichier_stocke(db,dossier,version,row[8]) if row else None
    if row is None:
        raise FileNotFoundError("Cette version n’a pas été importée dans le coffre GED&ON du dossier.")
    info = _avec_classement(_meta(row),classement,corrige[0] if corrige else None)
    info["nom_physique"]=physique
    if not original:
        return info
    try:
        folder = _espace(Path(row[7]),dossier,creer=False,niveaux=info["chemin"])
        raw = _octets(folder,physique,info["taille"],version)
    except FileNotFoundError:
        raise FileNotFoundError("Le fichier original du coffre n’est pas accessible à son emplacement. Rétablissez le dossier ou la sauvegarde.") from None
    return info, raw


def lister(store, dossier):
    with store.connexion() as db:
        rows = db.execute(SELECT + ", format FROM gedon_originaux WHERE dossier=? ORDER BY depose_le DESC, version",
                          (dossier,)).fetchall() if _existe(db) else []
        classement = ({v:(r,c,p,a) for v,r,c,p,a in db.execute(
            "SELECT version,revision,contenu,chemin,remplace FROM gedon_classement WHERE dossier=?",(dossier,))}
            if _stock_classement(db) else {})
        noms={r[0]:fichier_stocke(db,dossier,r[0],r[7]) for r in rows}
    corrige = {row[3]:version for version,row in classement.items() if row[3]}
    return [{**_avec_classement(_meta(row),classement.get(row[0]),corrige.get(row[0])),
             "nom_physique":noms[row[0]]} for row in rows]


def classer(store,dossier,body,liaison=False):
    if not isinstance(body,dict) or type(body.get("revision")) is not int:
        raise ValueError("La fiche de classement est illisible.")
    version=_version(body.get("id"))
    actuel=chercher(store,dossier,version)
    if actuel["revision_classement"]!=body["revision"]:
        raise Conflit("La fiche a été modifiée. Actualisez-la avant d’enregistrer.")
    remplace=actuel["remplace"]
    if liaison:
        if remplace:
            raise ValueError("Une relation avec un original existe déjà.")
        remplace=_version(body.get("ancien"))
        antecedent=chercher(store,dossier,remplace)
        if remplace==version or antecedent["remplace_par"] or actuel["remplace_par"]:
            raise ValueError("Choisissez l’original courant d’une autre fiche. Aucune relation n’a été modifiée.")
    with store.connexion() as db:
        db.execute("BEGIN IMMEDIATE")
        classement=actuel["classement"] if liaison else _classement_modifie(
            store,dossier,db,body.get("classement"),actuel["classement"])
        db.execute(CLASSEMENT)
        result=db.execute("""
           INSERT INTO gedon_classement(dossier,version,revision,contenu,chemin,remplace)
           SELECT ?,?,1,?,?,? WHERE ?=0 OR EXISTS
                (SELECT 1 FROM gedon_classement WHERE dossier=? AND version=? AND revision=?)
           ON CONFLICT(dossier,version) DO UPDATE SET revision=gedon_classement.revision+1,
                 contenu=excluded.contenu,remplace=excluded.remplace WHERE gedon_classement.revision=?
        """,(dossier,version,json.dumps(classement,ensure_ascii=False),json.dumps(actuel["chemin"],ensure_ascii=False),
              remplace,body["revision"],dossier,version,body["revision"],body["revision"]))
        if result.rowcount!=1:
            raise Conflit("La fiche a été modifiée. Actualisez-la avant d’enregistrer.")
    return chercher(store,dossier,version)


def apercu(store,dossier,version):
    info,raw=chercher(store,dossier,version,original=True)
    ext=Path(info["nom"]).suffix.lower()
    if ext in (".pdf",".png",".jpg",".jpeg"):
        return {"mode":"original"}
    if ext in (".txt",".csv"):
        content=_texte_brut(raw)
    else:
        content=gedon_office.lire_octets(raw,ext)
    return {"mode":"texte","texte":content[:18000],"tronque":len(content)>18000}


def _texte_brut(raw):
    try:
        text=raw.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError("Ce fichier texte doit être enregistré en UTF-8.") from None
    if any(ord(c)<32 and c not in "\n\r\t" for c in text[:200000]):
        raise ValueError("Le contenu ne correspond pas à un document texte.")
    return text


def _racine_sol(store):
    return Path(store.path).resolve().parent / "gedon-coffre"


def parametres(store,dossier):
    revision,value=store.lire(dossier,"gedon-parametres")
    value=value or {}
    mode=value.get("mode","solution")
    root=_racine_sol(store) if mode=="solution" else Path(value["racine"])
    return {"revision":revision,"mode":mode,"racine_gedon":value.get("racine",""),"racine_active":str(root),
            "arborescence":value.get("arborescence",[]),"niveaux":NIVEAUX,
            "documents_solution":value.get("documents_solution","reference"),
            "nommage":value.get("nommage",[]),"noms_disponibles":NOMMAGE}


def regler(store,dossier,body):
    if not isinstance(body,dict) or body.get("mode") not in ("solution","gedon") or type(body.get("revision")) is not int:
        raise ValueError("Choisissez l’emplacement de stockage du coffre.")
    raw=body.get("racine","")
    raw=raw.strip() if isinstance(raw,str) else ""
    if len(raw)>1000 or any(ord(c)<32 or ord(c)==127 for c in raw):
        raise ValueError("Chemin de dossier invalide.")
    current=parametres(store,dossier)
    arborescence=_niveaux(body.get("arborescence",current["arborescence"]))
    nommage=normaliser_nommage(body.get("nommage",current["nommage"]))
    documents_solution=body.get("documents_solution",current["documents_solution"])
    if documents_solution not in ("reference","copie"):
        raise ValueError("Choisissez comment conserver les documents de Solution Plus.")
    if body["mode"]=="gedon":
        try:
            root=Path(raw).expanduser()
            if not root.is_absolute():
                raise ValueError
            root=root.resolve(strict=True)
            home=Path.home().resolve()
            data=Path(store.path).resolve().parent
            mounts=Path("/Volumes")
            in_user_space=((root!=home and root.is_relative_to(home))
                           or (root!=data and root.is_relative_to(data))
                           or (root!=mounts and root.is_relative_to(mounts) and len(root.parts)>=4))
            if not root.is_dir() or not in_user_space:
                raise ValueError
        except (ValueError,OSError,RuntimeError):
            raise ValueError("Choisissez le chemin absolu d’un dossier GED&ON existant sous votre dossier utilisateur ou dans un volume monté.") from None
        raw=str(root)
    else:
        raw=current["racine_gedon"]
    store.ecrire(dossier,"gedon-parametres","",body["revision"],{"mode":body["mode"],"racine":raw,"arborescence":arborescence,"documents_solution":documents_solution,"nommage":nommage})
    return parametres(store,dossier)


def _espace(root,dossier,creer,solution=False,niveaux=()):
    if not isinstance(dossier,str) or not re.fullmatch(r"[a-f0-9]{32}",dossier):
        raise ValueError("Dossier GED&ON invalide.")
    # Une racine externe ne se crée pas implicitement (ex. disque débranché).
    if creer and solution and root.parent.is_dir():
        root.mkdir(mode=0o700,exist_ok=True)
    if not root.is_dir() or root.resolve()!=root:
        raise FileNotFoundError("Le dossier racine du coffre est indisponible.")
    coffre=root/"originaux-solution-plus"
    directory=coffre/dossier
    for level in (coffre,directory):
        if creer:
            level.mkdir(mode=0o700,exist_ok=True)
        if level.is_symlink() or not level.is_dir():
            raise FileNotFoundError("Sous-dossier du coffre indisponible.")
    for segment in niveaux:
        if (not isinstance(segment,str) or not segment or len(segment)>80 or segment in (".","..")
                or re.search(r"[\\/\x00-\x1f]",segment)):
            raise ValueError("Sous-dossier de classement invalide.")
        directory=directory/segment
        if creer:
            directory.mkdir(mode=0o700,exist_ok=True)
        if directory.is_symlink() or not directory.is_dir():
            raise FileNotFoundError("Sous-dossier de classement indisponible.")
    return directory


def _nom_stocke_valide(nom,version,extension):
    return (isinstance(nom,str) and extension in FORMATS and len(nom.encode("utf-8"))<=240
            and re.fullmatch(r"[\w .()&+·-]+",nom) is not None
            and (nom==version+extension or nom.endswith(" - "+version[:16]+extension)))


def _octets(folder,nom,taille,empreinte):
    if not _nom_stocke_valide(nom,_version(empreinte),Path(nom).suffix.lower()):
        raise ValueError("Chemin d’original GED&ON invalide.")
    fd=os.open(folder/nom,os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size!=taille or taille>MAX_FILE:
            raise ValueError("Taille de l’original incohérente. Rétablissez la sauvegarde GED&ON.")
        raw=stream.read(MAX_FILE+1)
    if hashlib.sha256(raw).hexdigest()!=empreinte:
        raise ValueError("Empreinte de l’original incohérente. Rétablissez la sauvegarde GED&ON.")
    return raw


def _enregistrer_orig(folder,nom,raw,empreinte):
    # Écriture atomique sans remplacer un original ni suivre un lien de fichier.
    fd,path=tempfile.mkstemp(prefix=".gedon-",dir=folder)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(path,folder/nom,follow_symlinks=False)
        except FileExistsError:
            _octets(folder,nom,len(raw),empreinte)
    finally:
        os.unlink(path)


def deposer(store, dossier, payload, *, depuis_reception=False):
    if not isinstance(payload, dict):
        raise ValueError("Dépôt illisible.")
    nom = payload.get("nom")
    nature = payload.get("nature", "auto")
    if not isinstance(nom, str) or not (1 <= len(nom.strip()) <= 180) or any(
        c in nom for c in "/\\:" ) or any(ord(c)<32 or ord(c)==127 for c in nom):
        raise ValueError("Sélectionnez un fichier local avec un nom valide, sans chemin.")
    if not isinstance(nature, str) or nature not in NATURES:
        raise ValueError("Choisissez la nature du justificatif.")
    nom = nom.strip()
    ext = Path(nom).suffix.lower()
    if ext not in FORMATS:
        raise ValueError("Le coffre accepte PDF, JPEG, PNG, DOCX, XLSX, PPTX et TXT/CSV UTF-8.")
    try:
        raw = base64.b64decode(payload.get("content", ""), validate=True)
    except (ValueError,TypeError):
        raise ValueError("Sélectionnez l’original à importer, pas un lien ni un raccourci.") from None
    if not 0 < len(raw) <= MAX_FILE:
        raise ValueError("Sélectionnez l’original (10 Mo maximum). Un lien seul ne peut pas être attaché.")
    if ext in (".docx",".xlsx",".pptx"):
        gedon_office.verifier(raw,ext)
    elif ext in (".txt",".csv"):
        _texte_brut(raw)
    else:
        valid = (raw.startswith(b"%PDF-") if ext==".pdf" else raw.startswith(b"\x89PNG\r\n\x1a\n")
             if ext==".png" else raw.startswith(b"\xff\xd8\xff"))
        if not valid:
            raise ValueError("Le contenu ne correspond pas au format apparent.")
    version = hashlib.sha256(raw).hexdigest()
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with store.connexion() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(SCHEMA)
        if not depuis_reception and db.execute("SELECT 1 FROM sqlite_master WHERE name='gedon_reception'").fetchone():
            pending=db.execute("SELECT etat FROM gedon_reception WHERE dossier=? AND id=?",(dossier,version)).fetchone()
            if pending and pending[0]!="archive":
                raise ValueError("Cette pièce est déjà passée par la réception GED&ON. Valide-la depuis la boîte de réception si elle est encore en attente.")
        row = db.execute(SELECT + " FROM gedon_originaux WHERE dossier=? AND version=?",(dossier,version)).fetchone()
        inserted = row is None
        classement=_classement_modifie(store,dossier,db,payload.get("classement",{}))
        if inserted:
            prefs=parametres(store,dossier)
            mode=payload.get("stockage") or prefs["mode"]
            if mode not in ("solution","gedon"):
                raise ValueError("Choisissez où conserver l’original.")
            if mode=="gedon" and not prefs["racine_gedon"]:
                raise ValueError("Définissez d’abord un dossier de stockage dans GED&ON Plus.")
            raiz=_racine_sol(store) if mode=="solution" else Path(prefs["racine_gedon"])
            path=_rangement(prefs["arborescence"],classement,nature,now)
            folder=_espace(raiz,dossier,creer=True,solution=mode=="solution",niveaux=path)
            nom_physique=nom_stocke(version,ext,{**classement,"date_document":classement["date_document"] or now[:10],
                   "categorie":classement["categorie"] or NATURES.get(nature,nature)},prefs["nommage"])
            _enregistrer_orig(folder,nom_physique,raw,version)
            db.execute("INSERT INTO gedon_originaux (dossier,version,nom,mime,nature,depose_le,taille,racine,stockage,format) VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (dossier,version,nom,FORMATS[ext],nature,now,len(raw),str(raiz),mode,ext))
            if nom_physique!=version+ext:
                db.execute(STOCKAGE_FICHIERS)
                db.execute("INSERT INTO gedon_fichiers_stockes(dossier,version,fichier) VALUES(?,?,?)",
                           (dossier,version,nom_physique))
            if path or any(classement.values()):
                db.execute(CLASSEMENT)
                db.execute("INSERT INTO gedon_classement(dossier,version,revision,contenu,chemin) VALUES (?,?,1,?,?)",
                           (dossier,version,json.dumps(classement,ensure_ascii=False),json.dumps(path,ensure_ascii=False)))
    return {"piece":chercher(store,dossier,version), "reprise": not inserted}


def lecture_ticket(text):
    # Le ticket CB n'est pas une facture : jamais de TVA, compte ni fournisseur déduits.
    text=unicodedata.normalize("NFKD",text or "")
    text="".join(c for c in text if not unicodedata.combining(c))
    if not re.search(r"(?im)^\s*(?:CB|DEBIT|TICKET DE PAIEMENT)\b",text):
        return None
    amounts=re.findall(r"(?im)^[ \t]*(?:MONTANT[ \t]+REEL|TOTAL[ \t]+PAYE|MONTANT[ \t]+PAYE)[ \t]*[:=]?[ \t]*(?:\r?\n[ \t]*)?([0-9][0-9 ]*[,.][0-9]{2})[ \t]*(?:EUR|€)",text)
    amounts={float(x.replace(" ","").replace(",",".")) for x in amounts}
    refs={v.upper() for v in re.findall(r"(?im)^[ \t]*REF(?:ERENCE)?[ \t]*:[ \t]*([A-Z0-9][A-Z0-9._/-]{2,38})(?:[ \t]*$)",text)}
    dates=set()
    for j,m,a in re.findall(r"(?<!\d)(\d{2})/(\d{2})/(\d{4}|\d{2})(?!\d)",text):
        try: dates.add(dt.date(int(a) if len(a)==4 else 2000+int(a),int(m),int(j)).isoformat())
        except ValueError: pass
    if len(amounts)!=1 or not 0<next(iter(amounts))<1_000_000: return None
    return {"reference_ticket":next(iter(refs)) if len(refs)==1 else "",
            "date":next(iter(dates)) if len(dates)==1 else "",
            "amount_ttc":next(iter(amounts))}


def analyser(store, dossier, version, *, instantane=None):
    info, raw = instantane or chercher(store,dossier,version,original=True)
    warning = ""
    if info["nature"] not in ("auto","facture") or Path(info["nom"]).suffix.lower() in (".pptx",".txt",".csv"):
        return {"mode":"pièce seule", "piece":info, "warnings":["Aucune écriture proposée pour ce type de pièce."]}
    with tempfile.TemporaryDirectory(prefix="solution-plus-ocr-") as temp:
        path = Path(temp)/("original"+Path(info["nom"]).suffix.lower())
        path.write_bytes(raw)

        office=path.suffix.lower() in (".docx",".xlsx")
        if office:
            rawtext=gedon_office.lire(path)[:200_000]
            output=expense_ocr._parse_invoice_text(rawtext)
            expense_ocr._check_totals(output)
            output["text"]=rawtext
        else:
            output = expense_ocr.extract(path)
        reading = "Texte du document Office" if office else "Texte du PDF"
        amounts = [output.get(k) for k in ("amount_ht","vat_amount","amount_ttc")]
        coherent = all(isinstance(value,(int,float)) for value in amounts) and abs(amounts[0]+amounts[1]-amounts[2])<0.015
        image = output.get("kind") in ("Image","PDF image")
        if not office and (image or not coherent or not output.get("invoice_number")):
            # L'original reste dans le coffre ; le fichier de travail est supprimé à la sortie du bloc.
            reading = "Saisie manuelle" if image else "Texte PDF incomplet"
            if sys.platform=="darwin" and SCAN_HELPER.is_file():
                try:
                    run = subprocess.run(
                        [str(SCAN_HELPER), str(path)],
                        cwd=temp, capture_output=True, text=True, timeout=120, check=True
                    )
                    decoded = json.loads(run.stdout)
                    text = "\n".join(decoded.get("pages", []))[:200_000]
                    if text.strip():
                        output = expense_ocr._parse_invoice_text(text)
                        expense_ocr._check_totals(output)
                        output["text"]=text
                        reading = "OCR local (Vision)" if image else "Lecture locale (PDFKit/Vision)"
                        warning = "Lecture limitée aux six premières pages. Contrôlez les montants, le fournisseur et la date sur l’original."
                        if decoded.get("warnings"):
                            warning += " " + str(decoded["warnings"][0])[:400]
                except (OSError,ValueError,subprocess.SubprocessError):
                    warning = "Reconnaissance optique indisponible sur ce poste ou document illisible. Saisie manuelle nécessaire."
            else:
                warning = "Moteur OCR local indisponible sur ce poste. Saisie manuelle nécessaire."
    if info["nature"]=="auto":
        normalized=expense_ocr.normalise(output.get("text"))
        identified=(bool(re.search(r"\b(facture|invoice)\b",normalized)) and bool(output.get("invoice_number"))
                    and isinstance(output.get("amount_ttc"),(int,float)) and output["amount_ttc"]>0
                    and not bool(re.search(r"\b(avoir|proforma)\b",normalized[:250])))
        if not identified:
            ticket=lecture_ticket(output.get("text")) if instantane else None
            if ticket:
                return {"mode":"ticket","piece":info,**ticket,
                        "warnings":["Montant payé lu sur le ticket. Vérifiez la pièce ; ni TVA ni compte ne sont proposés."]}
            return {"mode":"pièce seule", "piece":info, "warnings":["Aucun montant de facture ou de ticket reconnu avec assez de certitude. La saisie manuelle reste ouverte."]}
        if instantane:
            info={**info,"nature":"facture"}
        else:
            with store.connexion() as db:
                db.execute("UPDATE gedon_originaux SET nature='facture' WHERE dossier=? AND version=? AND nature='auto'",(dossier,version))
            info=chercher(store,dossier,version)
    fields=("supplier_name","supplier_siret","supplier_siren","supplier_vat","invoice_number","date","due_date",
            "amount_ht","vat_amount","amount_ttc","confidence")
    result={k:output.get(k) for k in fields}
    warnings=[x for x in output.get("warnings",[])[:5] if x]
    if warning:
        warnings.insert(0,warning)
    # Ni texte intégral, ni données OCR brutes ne sont conservés dans le brouillard.
    result["warnings"]=warnings
    result.update(mode=reading,piece=info,nature_lue=nature_ocr(output))
    ident = re.sub(r"\D","",output.get("supplier_siret") or "") or expense_ocr.normalise(output.get("supplier_vat") or output.get("supplier_name"))
    numero = expense_ocr.normalise(output.get("invoice_number"))
    if ident and numero:
        indice = hashlib.sha256((ident + "\n" + numero).encode()).hexdigest()
        with store.connexion() as db:
            if instantane is None:
                db.execute("UPDATE gedon_originaux SET empreinte_facture=? WHERE dossier=? AND version=?",(indice,dossier,version))
            row = (db.execute("SELECT COUNT(*) FROM gedon_originaux WHERE dossier=? AND version<>? AND empreinte_facture=?",
                              (dossier,version,indice)).fetchone() if _existe(db) else (0,))
        if row[0]:
            result["warnings"].insert(0,"Doublon possible : un autre original a le même fournisseur et le même numéro détectés. Comparez les pièces avant d’enregistrer ; aucune fusion n’a été faite.")
    return result
