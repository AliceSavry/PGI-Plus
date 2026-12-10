"""Contrôle d'un lot CSV de brouillard, sans écriture sur le disque ni le journal."""
import csv
import datetime as dt
import hashlib
import io
import json
import re
from collections import defaultdict
from uuid import uuid4

import gedon_coffre
import gedon_mail
from livre_comptable import ouvrir_livre

COLONNES = ("date","journal","reference","libelle","compte","auxiliaire","libelle_ligne","debit","credit")
OPTIONNEL = "justificatif"
JOURNAUX = ("AN","BQ","CA","OD")
MAX_OCTETS = 2_000_000
MAX_REQUETE = MAX_OCTETS * 6 + 4096  # UTF-8/échappement JSON, plafonné avant lecture.
MAX_LIGNES = 5000
MAX_ECRITURES = 500


def modele():
    buf=io.StringIO(newline="")
    writer=csv.writer(buf,delimiter=";")
    writer.writerow([*COLONNES,OPTIONNEL])
    return buf.getvalue().encode("utf-8-sig")


def cle(e):
    return str(e.get("journal","")).upper(), " ".join(str(e.get("reference","")).split()).casefold()


def ref_dans_exercice(e, debut, fin):
    return debut<=e.get("date","")<=fin and bool(cle(e)[1])


def montant(v):
    if not v:
        return 0
    if not re.fullmatch(r"[0-9]{1,10}(?:[.,][0-9]{1,2})?",v):
        raise ValueError("Saisissez les montants en euros, sans séparateur de milliers, avec au plus deux décimales.")
    n, _, d=v.replace(",",".").partition(".")
    return int(n)*100+int(d.ljust(2,"0"))


def contenu(payload):
    if not isinstance(payload,dict):
        raise ValueError("Requête d’import CSV invalide.")
    value=payload.get("csv")
    if not isinstance(value,str):
        raise ValueError("Choisissez un CSV UTF-8.")
    try:
        raw=value.encode("utf-8")
    except UnicodeError:
        raise ValueError("Choisissez un CSV UTF-8 valide.") from None
    if not raw or len(raw)>MAX_OCTETS:
        raise ValueError("Choisissez un CSV UTF-8 non vide de 2 Mo maximum.")
    return value,hashlib.sha256(raw).hexdigest()


def parser(value):
    rows=csv.reader(io.StringIO(value.removeprefix("\ufeff"),newline=""),delimiter=";",strict=True)
    titles=[name.strip().lower() for name in next(rows,[])]
    fields=set(titles)
    if len(fields)!=len(titles) or fields not in (set(COLONNES),{*COLONNES,OPTIONNEL}):
        raise ValueError("Les colonnes ne correspondent pas au modèle Solution Plus (CSV séparé par des points-virgules).")
    entries={}
    count=0
    for raw in rows:
        number=rows.line_num
        if not raw or all(not x.strip() for x in raw):
            continue
        count+=1
        if count>MAX_LIGNES:
            raise ValueError(f"Le fichier dépasse {MAX_LIGNES} lignes comptables ; scindez-le par écriture.")
        if len(raw)!=len(titles):
            raise ValueError(f"Ligne {number} : nombre de colonnes différent du modèle.")
        x=dict(zip(titles,(v.strip() for v in raw)))
        try:
            if any(len(v)>180 or any(ord(c)<32 or ord(c)==127 for c in v) for v in x.values()):
                raise ValueError("Les champs doivent rester sur une ligne (180 caractères maximum).")
            day=dt.date.fromisoformat(x["date"]).isoformat()
            if x["date"]!=day:
                raise ValueError("Utilisez des dates au format AAAA-MM-JJ.")
            j=x["journal"].upper()
            if j not in JOURNAUX:
                raise ValueError("Journaux CSV : AN, BQ, CA ou OD. Importez les ventes et achats via Gestion.")
            if not x["reference"] or not x["libelle"]:
                raise ValueError("La référence et le libellé de l’écriture sont obligatoires.")
            c=x["compte"].upper()
            if not re.fullmatch(r"[1-9][0-9]{2}[0-9A-Z]{0,12}",c):
                raise ValueError("Renseignez le compte général sur au moins trois chiffres.")
            d,cr=montant(x["debit"]),montant(x["credit"])
            if (d>0)==(cr>0):
                raise ValueError("Chaque ligne doit avoir un seul montant positif, au débit ou au crédit.")
            pin=x.get(OPTIONNEL,"").lower()
            if pin and not re.fullmatch(r"[a-f0-9]{64}",pin):
                raise ValueError("Indiquez l’identifiant d’un original GED&ON ou laissez le justificatif vide.")
            entry={"journal":j,"date":day,"reference":x["reference"],"libelle":x["libelle"]}
            key=cle(entry)
            if key not in entries:
                if len(entries)>=MAX_ECRITURES:
                    raise ValueError(f"Limite de {MAX_ECRITURES} écritures ; scindez le fichier.")
                entries[key]=entry|{"lignes":[],"gedon_pieces":[]}
            dest=entries[key]
            if any(dest[k]!=v for k,v in entry.items()):
                raise ValueError("Même référence et journal mais date, référence ou libellé différents.")
            if pin and pin not in dest["gedon_pieces"]:
                if len(dest["gedon_pieces"])>=20:
                    raise ValueError("Pas plus de 20 justificatifs par écriture CSV.")
                dest["gedon_pieces"].append(pin)
            dest["lignes"].append(dict(compte=c,tiers=x["auxiliaire"].upper(),libelle=x["libelle_ligne"] or x["libelle"],debit=d,credit=cr))
            if len(dest["lignes"])>(1000 if j=="AN" else 100):
                raise ValueError("Trop de lignes pour la même écriture.")
        except ValueError as exc:
            raise ValueError(f"Ligne {number} : {exc}") from None
    if not entries:
        raise ValueError("Le fichier ne contient aucune écriture à préparer.")
    return list(entries.values()),count


def verifier(work, payload):
    """Refait chaque contrôle à l'aperçu et à l'inscription, sans changement implicite de plan."""
    value, digest=contenu(payload)
    d=work.service.dossier
    debut,fin=d.settings["exercise_start"],d.settings["exercise_end"]
    rev_gestion=getattr(d,"revision",None)
    rev_livre,state=work.store.lire(work.key,"compta")
    try:
        book=ouvrir_livre(dict((state or {}).get("dossiers",[])),"epure-"+work.key)
    except FileNotFoundError:
        raise ValueError("Initialisez le plan comptable du dossier avant d’importer.") from None
    try:
        entries,count=parser(value)
    except csv.Error:
        raise ValueError("Le fichier CSV est illisible. Téléchargez le modèle et vérifiez le séparateur.") from None
    accounts=book.table("comptes")
    tiers=defaultdict(set)
    for a in book.auxiliaires():
        for key in (a["compte"],a["id"]):
            tiers[key.upper()].add((a["id"],a["general"],a["actif"]))
    pris={cle(e) for e in work.drafts.values() if ref_dans_exercice(e,debut,fin)}
    pris.update(cle(e) for e in work.propositions_gestion().values() if ref_dans_exercice(e,debut,fin))
    pris.update(cle(dict(journal=r[2],date=r[6],reference=r[9])) for r in book.rows("ecritures")
                if len(r)>10 and r[10]=="validee" and debut<=r[6]<=fin)
    mandatory={row[0] for row in book.rows("axes") if len(row)>2 and row[2]=="1"}
    refs_piece=set()
    rejections=gedon_mail.rejetes(work.store,work.key) if any(e["gedon_pieces"] for e in entries) else set()
    found_opening=False
    for e in entries:
        try:
            if not debut<=e["date"]<=fin:
                raise ValueError("Date hors de l’exercice courant.")
            book.exercice_ouvert(e["date"],e["journal"])
            if cle(e) in pris:
                raise ValueError("Référence déjà présente dans le brouillard, le journal ou les sources Gestion pour cet exercice.")
            lignes=e["lignes"]
            if len(lignes)<2 or sum(l["debit"]-l["credit"] for l in lignes):
                raise ValueError("L’écriture doit comporter au moins deux lignes et être équilibrée.")
            # Une ligne peut légitimement se répéter dans un virement groupé ;
            # un bloc complet répété sous la même référence doit être contrôlé.
            if any(len(lignes)%i==0 and lignes[:i]*(len(lignes)//i)==lignes
                   for i in range(2,len(lignes)//2+1)):
                raise ValueError("Les mêmes lignes du bloc sont répétées sous cette référence. Vérifiez le doublon.")
            if e["journal"]=="AN":
                if found_opening:
                    raise ValueError("Un seul solde d’ouverture est autorisé par exercice.")
                found_opening=True
                opening=work.a_nouveaux()
                if not opening.get("saisissable") or opening.get("brouillon"):
                    raise ValueError(opening.get("raison") or "Une ouverture existe déjà au brouillard.")
                if e["date"]!=opening["exo"]["debut"] or any(l["compte"][0] not in "12345" for l in lignes):
                    raise ValueError("Les à-nouveaux sont datés du premier jour d’exercice avec des comptes de bilan.")
            for l in lignes:
                account=l["compte"]
                a=accounts.get(account)
                if not a or a[6]!="1":
                    raise ValueError(f"Le compte {account} doit exister et être actif dans le plan comptable.")
                if a[5]=="1" and mandatory:
                    raise ValueError(f"Le compte {account} exige une ventilation analytique ; saisissez cette écriture au brouillard.")
                code=l["tiers"]
                if not code and (a[3]=="1" or account.startswith(("401","411"))):
                    raise ValueError(f"Le compte {account} exige un auxiliaire.")
                if code:
                    records={ident for ident,general,active in tiers[code] if general==account and active}
                    if len(records)!=1:
                        raise ValueError(f"L’auxiliaire {code} doit être actif et rattaché au compte {account}.")
                    l["tiers"]=records.pop()
            for pin in e["gedon_pieces"]:
                if pin in rejections:
                    raise ValueError("Un original GED&ON indiqué figure dans les pièces rejetées.")
                if pin not in refs_piece:
                    gedon_coffre.chercher(work.store,work.key,pin,original=True)
                    refs_piece.add(pin)
        except (ValueError,FileNotFoundError) as exc:
            raise ValueError(f"{e['journal']} · {e['reference']} : {exc}") from None
    amount=sum(m["debit"] for e in entries for m in e["lignes"])
    token=hashlib.sha256(json.dumps([work.key,work.revision,rev_gestion,rev_livre,digest]).encode()).hexdigest()
    stats={"empreinte":token,"ecritures":len(entries),"lignes":count,"debit":amount,"credit":amount,
           "apercu":[{k:e[k] for k in ("journal","reference","date","libelle")} | {"debit":sum(l["debit"] for l in e["lignes"])}
                      for e in entries[:12]],"justificatifs":len(refs_piece)}
    return entries,stats,rev_gestion,rev_livre


def operation(work, name, payload):
    entries,stats,gestion,livre=verifier(work,payload)
    if name=="apercu-csv":
        return stats
    if payload.get("confirm") is not True:
        raise ValueError("Confirmez l’ajout au brouillard après contrôle de l’aperçu.")
    if payload.get("empreinte")!=stats["empreinte"]:
        raise ValueError("Le fichier, le brouillard ou le plan comptable a changé. Refaites l’aperçu.")
    copy=dict(work.drafts)
    for e in entries:
        ident=uuid4().hex
        copy[ident]=e | {"id":ident,"import_csv":True}
    work.store.ecrire(work.key,"compta-brouillard","",work.revision,{**work.snapshot,"ecritures":copy},
                      revision_gestion=gestion,revision_livre=livre)
    return {"message":f"{len(entries)} écriture(s) ajoutée(s) au brouillard. Aucune écriture validée.",
            "nombre":len(entries)}
