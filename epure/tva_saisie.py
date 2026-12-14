"""Profils par compte et calcul explicite d’une facture manuelle AC/VE.

N’établit ni le régime, ni l'exigibilité, ni le droit à déduction. Jamais appelé
depuis un import et ne modifie pas le livre validé.
"""
from collections import defaultdict
import hashlib
import json
import re

SECTION = "tva_profils_comptes"
MODES = ("taxe", "sans-tva", "non-deductible", "sans-taux")


def profil(book, code, profils=None):
    row=(book.table(SECTION) if profils is None else profils).get(code)
    if not row or len(row)!=4 or row[1] not in MODES:
        return None
    if row[1]=="taxe" and (not row[2].isdigit() or not 1<=int(row[2])<=10000):
        return None
    return dict(mode=row[1],taux=int(row[2]) if row[1]=="taxe" else 0,compte=row[3])


def preparer_profil(book, code, payload):
    if not code.startswith(("6","7")):
        return None
    mode=payload.get("tva_mode")
    if mode not in MODES or (mode=="non-deductible" and not code.startswith("6")):
        raise ValueError("Compte de classe 6 ou 7 : choisissez un traitement de TVA.")
    if mode!="taxe":
        return (code,mode,0,"")
    raw=payload.get("tva_taux","")
    if not isinstance(raw,str) or not re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{1,2})?",raw.strip()):
        raise ValueError("Indiquez un taux de TVA positif avec au plus deux décimales.")
    before,_,after=raw.strip().replace(",",".").partition(".")
    rate=int(before)*100+int(after.ljust(2,"0") or "0")
    if not 1<=rate<=10000:
        raise ValueError("Indiquez un taux de TVA strictement positif (100 % maximum).")
    dest=payload.get("tva_compte","")
    if not isinstance(dest,str):
        raise ValueError("Compte de TVA invalide.")
    dest=dest.strip().upper()
    if dest:
        ancien=profil(book,code) if payload.get("actuel")==code else None
        if ancien!={"mode":mode,"taux":rate,"compte":dest}:
            verifier_compte_tva(book, code, dest)
    return (code,mode,rate,dest)


def verifier_compte_tva(book, code, dest):
    prefix="44566" if code.startswith("6") else "44571"
    account=book.table("comptes").get(dest)
    if not account or len(account)<7 or account[6]!="1" or not dest.startswith(prefix):
        raise ValueError(f"Sélectionnez un compte de TVA actif de la série {prefix} pour le compte {code}.")


def proposer(book, journal, lines, overrides):
    if journal not in ("AC","VE"):
        raise ValueError("Le calcul de TVA est réservé aux factures manuelles dans Achats ou Ventes.")
    if not isinstance(overrides,dict):
        raise ValueError("Ventilation TVA invalide.")
    debit=journal=="AC"
    prefix,counter=("6","401") if debit else ("7","411")
    if not 2<=len(lines)<=70 or any(l["compte"].startswith("445") for l in lines):
        raise ValueError("Des lignes de TVA sont déjà saisies ou trop de lignes sont présentes. Aucun calcul ajouté.")
    kind="deductible" if debit else "collectee"
    normal="debit" if debit else "credit"
    other="credit" if debit else "debit"
    counters=[l for l in lines if l["compte"].startswith(counter)]
    bases=[l for l in lines if l["compte"].startswith(prefix)]
    if len(counters)!=1 or len(lines)!=1+len(bases) or not bases:
        raise ValueError(f"Saisissez une ou plusieurs bases {'de classe 6' if debit else 'de classe 7'} et une seule contrepartie {counter}. Cas complexes et avoirs exclus.")
    accounts=book.table("comptes")
    if any(len(accounts.get(l["compte"],[]))<7 or accounts[l["compte"]][6]!="1" for l in lines):
        raise ValueError("Tous les comptes de la proposition doivent exister et être actifs.")
    meta=set(overrides)
    trace=[]
    groups=defaultdict(lambda:[0,0])
    for n,line in enumerate(lines):
        if line not in bases:
            continue
        if line[normal]<=0 or line[other] or line.get("tiers"):
            raise ValueError("Renseignez le montant HT dans le sens habituel. Les avoirs et tiers sur lignes HT ne sont pas automatisés.")
        code=line["compte"]
        user=overrides.get(str(n))
        meta.discard(str(n))
        if user is not None:
            if not isinstance(user,dict):
                raise ValueError("Dérogation TVA illisible.")
            _,mode,rate,dest=preparer_profil(book,code,user)
        else:
            p=profil(book,code)
            if p is None:
                raise ValueError(f"Compte {code} : TVA à renseigner dans le plan comptable ou dans la ventilation de cette pièce.")
            mode,rate,dest=p["mode"],p["taux"],p["compte"]
        if mode=="sans-taux":
            raise ValueError(f"Compte {code} sans taux par défaut : choisissez une subdivision par taux ou précisez le traitement de cette pièce.")
        if mode=="taxe":
            dest=dest or ("445660" if debit else "445710")
            verifier_compte_tva(book,code,dest)
            # Arrondi au centime par ligne de HT ; le total doit rester celui de la pièce.
            amount=(line[normal]*rate+5000)//10000
            groups[dest,rate][0]+=line[normal]
            groups[dest,rate][1]+=amount
        else:
            amount=0
        trace.append({"ligne":n+1,"compte":code,"mode":mode,"taux":rate,"compte_tva":dest,
                      "base":line[normal],"montant":amount,"origine":"dérogation de la pièce" if user is not None else "profil du compte"})
    if meta:
        raise ValueError("Une dérogation ne correspond plus à une ligne HT. Reprenez la ventilation.")
    third=counters[0]
    ttc=sum(l[normal] for l in bases)+sum(x[1] for x in groups.values())
    if third[normal] or third[other] not in (0,ttc):
        raise ValueError("Le TTC saisi ne correspond pas au calcul. Contrôlez la pièce ; aucun montant n’a été remplacé.")
    rows=[{**l,other:ttc} if l is third else dict(l) for l in lines]
    for (account,rate),(base,amount) in sorted(groups.items()):
        if amount:
            rows.append({"compte":account,"libelle":"TVA "+format(rate/100,"g")+" %",normal:amount,other:0,
                         "tva":kind,"taux":rate,"base":base,"tiers":""})
    signed=[journal,rows,trace]
    fingerprint=hashlib.sha256(json.dumps(signed,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return dict(lignes=rows,ventilation=trace,ttc=ttc,empreinte=fingerprint)
