"""Mémoire locale d'imputation, alimentée seulement sur validation définitive."""
import math
import re
from collections import defaultdict

from expense_ocr import normalise

SECTION = "imputations_gedon"
GENERIQUE = {
    "achat","achats","article","articles","divers","diverse","facture","fournisseur",
    "client","commande","lot","pack","produit","produits","piece","pieces","frais","chose",
    "de","des","du","le","la","les","un","une","d","et","par","pour","avec","sans","sur","en",
    "fournitures","materiel","service","services","depense","depenses","autre","autres",
}


def signature(nature):
    if not isinstance(nature,str) or not 1<=len(nature.strip())<=110 or any(ord(c)<32 for c in nature):
        return ""
    # Ne conserve pas de date/quantité explicite. Les refs produit (p. ex. A4) restent distinctes.
    nature=re.sub(r"\b(?:\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{4}-\d{2}-\d{2})\b"," ",nature)
    nature=re.sub(r"\b(?:lot|pack|bo[iî]te|sachet)\s+(?:de\s+)?\d+\b"," ",nature,flags=re.I)
    key=normalise(nature)
    terms=key.split()
    substantive={w for w in terms if len(w)>=2 and not w.isdigit() and w not in GENERIQUE}
    return key if 2<=len(substantive)<=14 and len(terms)<=18 else ""


def nature_ocr(parsed):
    lines=parsed.get("lines") or []
    if not lines or len(lines)>25:
        return ""
    phrases={signature(l.get("description")):l.get("description","") for l in lines}
    if len(phrases)!=1 or "" in phrases:
        return ""
    ht=parsed.get("amount_ht")
    amounts=[l.get("amount_ht") for l in lines]
    shipping=parsed.get("shipping_ht") or 0
    if not all(isinstance(v,(float,int)) and math.isfinite(v) for v in [ht,shipping,*amounts]):
        return ""
    if ht<=0 or abs(sum(amounts)+shipping-ht)>0.02 or any(v<=0 for v in amounts):
        return ""
    return next(iter(phrases.values()))


def compte_charge(code):
    return isinstance(code,str) and re.fullmatch(r"6[012][0-9][A-Z0-9]{0,12}",code) is not None


def _active(ledger, code):
    row=ledger.table("comptes").get(code,[])
    return len(row)>=7 and row[3]!="1" and row[6]=="1"


def fournisseur(ledger, dossier, id):
    row=ledger.table("tiers").get(id,[]) if ledger else []
    if row:
        return len(row)>=7 and row[3]=="fournisseur" and row[6]=="1"
    p=dossier.partner(id)
    return bool(p and p.get("kind")=="supplier" and not p.get("archived") and p.get("active_state")!=2)


def tiers_reconnu(ledger,dossier,result):
    digits=lambda x:re.sub(r"\D","",str(x or ""))
    siret=digits(result.get("supplier_siret"))
    name=normalise(result.get("supplier_name"))
    vendors=[p for p in dossier.partners if fournisseur(None,dossier,p["id"])]
    if len(siret)==14:
        known=ledger.table("tiers") if ledger else {}
        exact={r[0] for r in known.values() if len(r)>7 and digits(r[7])==siret and fournisseur(ledger,dossier,r[0])}
        for p in vendors:
            if digits(p.get("siret"))!=siret:
                continue
            aid=p.get("subsidiary")
            pid=aid if aid and aid in known and fournisseur(ledger,dossier,aid) else p["id"]
            if fournisseur(ledger,dossier,pid):
                exact.add(pid)
        # Un identifiant lu mais non confirmé interdit le repli par nom.
        return next(iter(exact)) if len(exact)==1 else ""
    if not name:
        return ""
    ids=set()
    for p in vendors:
        if normalise(p.get("name"))!=name:
            continue
        pid=p["id"]
        aid=p.get("subsidiary")
        if aid and ledger and aid in ledger.table("tiers") and fournisseur(ledger,dossier,aid):
            pid=aid
        if fournisseur(ledger,dossier,pid):
            ids.add(pid)
    if ledger:
        ids.update(a["id"] for a in ledger.auxiliaires()
                   if a["type"]=="fournisseur" and a["actif"] and normalise(a["libelle"])==name)
    return next(iter(ids)) if len(ids)==1 else ""


def inscrire(ledger,draft,entry_id,reference,day,dossier):
    prep=draft.get("gedon_memoire_prep") or {}
    key=signature(prep.get("nature"))
    if (not key or not prep.get("confirme") or draft.get("journal")!="AC" or draft.get("source")
            or draft.get("extourne") or prep.get("piece") not in draft.get("gedon_pieces",[])):
        return
    charges=set()
    vendors=[]
    for line in draft.get("lignes",[]):
        code=line["compte"]
        if compte_charge(code) and line["debit"]>0 and line["credit"]==0 and _active(ledger,code):
            charges.add(code)
        elif code.startswith("445") and line["debit"]>0 and line["credit"]==0:
            continue
        elif code.startswith("401") and line["credit"]>0 and line["debit"]==0:
            vendor=line.get("auxiliaire") or line.get("tiers")
            if not vendor or not fournisseur(ledger,dossier,vendor):
                return
            vendors.append(vendor)
        else:
            return
    if len(charges)!=1 or len(vendors)!=1:
        return
    ledger.insert(SECTION,[(entry_id, vendors[0], key, next(iter(charges)),
                           prep["piece"], reference, day)])


def proposer(ledger,dossier,tiers,nature):
    key=signature(nature)
    if not ledger or not key or not tiers or not fournisseur(ledger,dossier,tiers):
        return {}
    entries=ledger.table("ecritures")
    reversed_ids={e[17] for e in entries.values() if len(e)>=24 and e[10]=="validee" and e[17]}
    pieces=defaultdict(set)
    for p in ledger.rows("gedon_liens"):
        if len(p)>=3:
            pieces[p[0]].add(p[1])
    matches=[]
    for row in ledger.rows(SECTION):
        if len(row)!=7 or row[1]!=tiers or row[2]!=key:
            continue
        entry=entries.get(row[0],[])
        if (len(entry)>=24 and entry[10]=="validee" and entry[2]=="AC" and not entry[18] and row[0] not in reversed_ids
                and row[4] in pieces[row[0]] and compte_charge(row[3])):
            matches.append(row)
    if not matches:
        return {}
    codes={r[3] for r in matches}
    if len(codes)!=1:
        return {"etat":"conflit","message":"Plusieurs comptes validés pour ce fournisseur et cet achat. Aucune suggestion."}
    last=max(matches,key=lambda r:(r[6],entries[r[0]][1]))
    code=last[3]
    if not _active(ledger,code):
        return {"etat":"inactif","message":"Le compte précédemment utilisé n’est plus actif. Aucune suggestion."}
    return {"etat":"propose","compte":code,"libelle":ledger.table("comptes")[code][1],
            "numero":entries[last[0]][1],"reference":last[5],"date":last[6],
            "nature":key,"tiers":tiers,"precedents":len(matches)}
