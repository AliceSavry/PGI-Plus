"""Identification documentaire distincte des lignes comptables validées.

N'écrit que le module SQLite dédié. Ni le livre, ni l'auxiliaire comptable
d'origine, ni les sources du FEC ne sont modifiés.
"""
from collections import Counter
import datetime as dt
import json
import re

from base_commune import Conflit
from livre_comptable import ouvrir_livre
from metier import texte

MODULE="compta-tiers-interne"
ID=re.compile(r"[0-9a-f]{32}",re.ASCII)


def _ident(value):
    if not isinstance(value,str) or not ID.fullmatch(value):
        raise ValueError("Identifiant d’écriture ou de ligne invalide.")
    return value


def _nom(value):
    return " ".join(value.split())[:180] if isinstance(value,str) else ""


def _tiers(db, store, key, livre, compte):
    record=store._lire(db,key,"gestion","")
    raw=json.loads(record[1]) if record else {}
    partenaires=raw.get("partners",[])
    partenaires=[p for p in partenaires if isinstance(p,dict) and isinstance(p.get("id"),str)]
    counts=Counter(p["id"] for p in partenaires)
    kind_tiers={"customer":"client","supplier":"fournisseur"}
    choices=[{"source":"gestion","tiers":p["id"],"type":kind_tiers[p["kind"]],"nom":_nom(p.get("name")),"code":""}
             for p in partenaires if p.get("kind") in kind_tiers and counts[p["id"]]==1
             and not p.get("archived") and p.get("active_state") not in (2,"2")
             and isinstance(p["id"],str) and 1<=len(p["id"])<=160 and not any(ord(c)<32 or ord(c)==127 for c in p["id"])]
    candidates=livre.auxiliaires()
    aux_counts=Counter(a["id"] for a in candidates)
    choices.extend({"source":"auxiliaire","tiers":a["id"],"type":a["type"],"nom":_nom(a["libelle"]),"code":a["compte"]}
                   for a in candidates if a["actif"] and aux_counts[a["id"]]==1 and a["type"] in kind_tiers.values()
                   and 1<=len(a["id"])<=160 and not any(ord(c)<32 or ord(c)==127 for c in a["id"])
                   and (not compte.startswith(("401","411")) or a["general"]==compte))
    expected="fournisseur" if compte.startswith("401") else "client" if compte.startswith("411") else ""
    return sorted([p for p in choices if p["nom"] and (not expected or p["type"]==expected)],
                  key=lambda p:(p["nom"].casefold(),p["type"],p["source"],p["tiers"]))


def _position(db,store,key,payload):
    if payload.get("livre")!="epure-"+key:
        raise FileNotFoundError("Cette note concerne uniquement le livre natif du dossier ouvert.")
    entry_id,line_id=_ident(payload.get("ecriture")),_ident(payload.get("ligne"))
    row=store._lire(db,key,"compta","")
    files=dict(json.loads(row[1]).get("dossiers",[])) if row else {}
    livre=ouvrir_livre(files,"epure-"+key)
    found=[e for e in livre.rows("ecritures") if len(e)>=11 and e[0]==entry_id]
    lines=[line for line in livre.rows("lignes") if len(line)>=8 and line[0]==line_id]
    if len(found)!=1 or found[0][10]!="validee" or len(lines)!=1 or lines[0][1]!=entry_id:
        raise FileNotFoundError("La ligne n’appartient pas à cette écriture validée du dossier.")
    entry,line=found[0],lines[0]
    if line[4]:
        raise ValueError("Cette ligne porte déjà un auxiliaire comptable. Il n’est pas modifié.")
    return livre,entry,line,entry_id+":"+line_id


def _etat(db,store,key,objet):
    row=store._lire(db,key,MODULE,objet)
    return (row[0],json.loads(row[1])) if row else (0,{})


def lire(store,key,payload):
    if not isinstance(payload,dict):
        raise ValueError("Demande de consultation invalide.")
    with store.connexion() as db:
        db.execute("BEGIN")
        livre,entry,line,objet=_position(db,store,key,payload)
        rev,old=_etat(db,store,key,objet)
        return {"revision":rev,"numero":entry[1],"compte":line[3],"note":old.get("note"),
                "tiers":_tiers(db,store,key,livre,line[3])}


def enregistrer(store,key,payload):
    if not isinstance(payload,dict) or payload.get("confirmer") is not True:
        raise ValueError("Confirmez l’identification du tiers en note interne, hors écriture et hors FEC.")
    if type(payload.get("revision")) is not int:
        raise ValueError("Révision de note interne invalide.")
    with store.connexion() as db:
        db.execute("BEGIN IMMEDIATE")
        livre,entry,line,objet=_position(db,store,key,payload)
        revision,old=_etat(db,store,key,objet)
        if payload["revision"]!=revision:
            raise Conflit("La note interne a changé. Rouvrez l’écriture avant d’enregistrer.")
        source=texte(payload,"source",required=False,maximum=20)
        ident=texte(payload,"tiers",required=False,maximum=160)
        if not source and not ident and old.get("note"):
            note=None
        elif (selected:=next((p for p in _tiers(db,store,key,livre,line[3]) if p["source"]==source and p["tiers"]==ident),None)):
            note={**selected,"enregistre_le":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        else:
            raise ValueError("Choisissez un tiers actif du dossier compatible avec ce compte.")
        history=list(old.get("historique",[]))
        if old.get("note"):
            history.append(old["note"])
        next_revision=store._ecrire(db,key,MODULE,objet,revision,{"note":note,"historique":history[-30:]})
        return {"message":"Note interne enregistrée, sans modification de l’écriture." if note else
                "Note interne retirée, sans modification de l’écriture.","revision":next_revision,"note":note}


def notes_valides(store,key):
    with store.connexion() as db:
        rows=db.execute("SELECT objet,contenu FROM etats WHERE dossier=? AND module=?",(key,MODULE)).fetchall()
    notes={}
    for objet,data in rows:
        try:
            e,l=objet.split(":")
            if ID.fullmatch(e) and ID.fullmatch(l) and (note:=json.loads(data).get("note")):
                notes[(e,l)]=note
        except (ValueError,TypeError):
            continue
    return notes
