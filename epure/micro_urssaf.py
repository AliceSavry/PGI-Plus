"""Feuille de travail micro-social : préparation et contrôle, jamais dépôt."""
import calendar
import datetime as dt
import re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from base_commune import Conflit

MODULE = "compta-micro-urssaf"
LABELS = {
    "biens": "Ventes de marchandises",
    "bic": "Prestations de services commerciales ou artisanales (BIC)",
    "bnc": "Autres prestations de services / activités libérales (BNC hors Cipav)",
    "cipav": "Professions libérales relevant de la Cipav",
}
SOCIAL_2026 = {"biens": 1230, "bic": 2120, "bnc": 2560, "cipav": 2320}
VFL = {"biens": 100, "bic": 170, "bnc": 220, "cipav": 220}
ZERO = Decimal(1)
NORM = {
 "virement", "virement bancaire", "carte", "carte bancaire", "cb", "espèces", "especes"
}


def cents(v):
    try:
        n = Decimal(str(v))
        if not n.is_finite() or abs(n) > 10**10:
            return None
        return int((n * 100).quantize(ZERO, rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        return None


def round_int(v):
    return int(Decimal(v).quantize(ZERO, rounding=ROUND_HALF_UP))


def choice(value, allowed, label):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{label} : choisissez une valeur proposée.")
    return value


def bounded(payload, key, upper):
    val = payload.get(key)
    if val is None or val == "":
        return None
    if type(val) is not int or not 0 <= val <= upper:
        raise ValueError("Taux ou montant hors limites.")
    return val


def profile(payload):
    year = payload.get("annee")
    if type(year) is not int or not 2000 <= year <= 2100:
        raise ValueError("Année incorrecte.")
    rates = payload.get("taux") or {}
    if not isinstance(rates, dict) or set(rates) - LABELS.keys():
        raise ValueError("Taux Urssaf invalides.")
    return dict(
        annee=year, frequence=choice(payload.get("frequence"), ("mensuel","trimestriel"), "Périodicité"),
        vfl=choice(payload.get("vfl"), ("oui","non","inconnu"), "Versement libératoire"),
        situation=choice(payload.get("situation"), ("standard","accre","autre","inconnue"), "Situation"),
        biens=choice(payload.get("biens"), ("","biens"), "Articles de type bien"),
        services=choice(payload.get("services"), ("","bic","bnc","cipav"), "Articles de type service"),
        taux={k:bounded(rates,k,10000) for k in LABELS},
        cfp=bounded(payload,"cfp",10000),
        )
    

def parse_period(value, frequency):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",value):
        raise ValueError("Choisissez un mois (AAAA-MM).")
    day=dt.date.fromisoformat(value+"-01")
    start=day.month if frequency!="trimestriel" else 1+((day.month-1)//3)*3
    last=start+(2 if frequency=="trimestriel" else 0)
    return dt.date(day.year,start,1).isoformat(),dt.date(day.year,last,calendar.monthrange(day.year,last)[1]).isoformat()


def idx(rows):
    return {r.get("id"):r for r in rows if isinstance(r,dict) and r.get("id")}


def allocate(doc, amount, articles, config, overrides):
    if doc.get("flow")!="sale" or doc.get("validation_state")!=1 or doc.get("type")!=2:
        raise ValueError("Facture de vente validée introuvable ou cas d'acompte / avoir à vérifier.")
    t=doc.get("totals") or {}
    ht,ttc=cents(t.get("amount_ht")),cents(t.get("amount_ttc"))
    if ht is None or ttc is None or not 0 < ht <= ttc or amount > ttc or cents(t.get("deposit",0))!=0:
        raise ValueError("Totaux ou reprise d'acompte à contrôler.")
    grouped=defaultdict(int)
    goods=set()
    for l in doc.get("lines") or []:
        line=cents(l.get("net_financial_ht"))
        if line==0:
            continue
        if line is None or line<0:
            raise ValueError("Ligne HT atypique à vérifier.")
        aid=l.get("item_id")
        item=articles.get(aid) or {}
        cat=overrides.get(aid) or config.get({0:"biens",1:"services"}.get(item.get("type"),""),"")
        if cat not in LABELS:
            raise ValueError("Un article ou une prestation n’a pas de catégorie Urssaf confirmée.")
        if cat=="biens" and aid:
            goods.add(aid)
        grouped[cat]+=line
    if not grouped or sum(grouped.values())!=ht:
        raise ValueError("Lignes HT et total HT différents : frais ou remise à ventiler.")
    if amount == ttc:
        return dict(grouped),goods
    if len(grouped)!=1 or len(t.get("vat_groups") or [])!=1:
        raise ValueError("Paiement partiel d’une facture mixte ou à plusieurs taux : ventiler manuellement.")
    return {next(iter(grouped)):round_int(Decimal(amount)*ht/ttc)},goods


def preview(data, config, overrides, month):
    start,end=parse_period(month,config.get("frequence"))
    articles=idx(data.get("items",[])); docs=idx(data.get("documents",[]))
    due=idx(data.get("commitments",[]))
    raw=data.get("settlements",[])
    counts=Counter(p.get("id") for p in raw)
    # Repérer le cumul par facture y compris hors période, sans ajouter deux fois les mêmes paiements.
    accum=defaultdict(int)
    for p in raw:
        if p.get("kind")=="customer" and cents(p.get("amount")) not in (0,None):
            for a in p.get("allocations") or []:
                n=cents(a.get("amount"))
                if n is not None and n>0:
                    accum[(due.get(a.get("commitment_id")) or {}).get("doc_id")]+=n
    bases={k:0 for k in LABELS}
    checks=[]; lines=[]; goods=set()
    for p in raw:
        if p.get("kind") not in ("customer",None,""):
            continue
        day=str(p.get("date") or "")
        amount=cents(p.get("amount"))
        ref=str(p.get("reference") or p.get("id") or "")
        row=dict(date=day,reference=ref,ttc=amount)
        try:
            if dt.date.fromisoformat(day).isoformat()!=day: raise ValueError()
        except ValueError:
            if amount!=0:
                checks.append(dict(row,motif="Date d’encaissement non vérifiable."))
            continue
        if not start<=day<=end:
            continue
        if amount==0:
            continue   # Un pointage, par exemple un avoir imputé, n’est pas un flux d’argent.
        temporary=[]; known_goods=set()
        try:
            if not p.get("id") or counts[p["id"]]!=1 or amount is None or amount<0 or p.get("kind")!="customer":
                raise ValueError("Paiement en double, remboursement ou encaissement non identifié.")
            if str(p.get("mode") or "").strip().casefold() not in NORM:
                raise ValueError("Mode de règlement ou date réelle d’encaissement à confirmer.")
            amounts=p.get("allocations") or []
            if not amounts or any((cents(a.get("amount")) or 0)<=0 for a in amounts) or sum(cents(a["amount"]) for a in amounts)!=amount:
                raise ValueError("Règlement non affecté ou ventilation du règlement à vérifier.")
            refs=Counter(a.get("commitment_id") for a in amounts)
            for a in amounts:
                aid=a.get("commitment_id")
                c=due.get(aid) or {}
                key=c.get("doc_id")
                doc=docs.get(key) or {}
                if (refs[aid]!=1 or not key or c.get("kind")!="customer" or
                    c.get("partner_id")!=p.get("partner_id") or doc.get("partner_id")!=p.get("partner_id")):
                    raise ValueError("Rattachement au client ou à la facture à vérifier.")
                net=cents((doc.get("totals") or {}).get("amount_ttc"))
                if net is None or accum[key]>net:
                    raise ValueError("Cumul des paiements supérieur à la facture.")
                splits,matched=allocate(doc,cents(a["amount"]),articles,config,overrides)
                known_goods.update(matched)
                for k,v in splits.items():
                    temporary.append(dict(row, piece=str(doc.get("number") or key), categorie=k, ht=v, ttc=cents(a["amount"])))
            for l in temporary:
                bases[l["categorie"]]+=l["ht"]
                lines.append(l)
            goods.update(known_goods)
        except ValueError as exc:
            checks.append(dict(row,motif=str(exc)))
    cutoff=(int(start[:4])-1)*100+int(start[5:7])
    achats=[]
    for d in docs.values():
        day=d.get("date") or ""
        if d.get("type")!=23 or d.get("flow")!="purchase" or d.get("validation_state")!=1 or day>end:
            continue
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day) or int(day[:4]+day[5:7])<cutoff:
            continue
        for line in d.get("lines") or []:
            aid=line.get("item_id")
            if aid in goods:
                achats.append(dict(date=day,piece=d.get("number"),article=articles[aid].get("caption"),ht=cents(line.get("net_financial_ht"))))
    return dict(debut=start,fin=end,bases=bases,lignes=sorted(lines,key=lambda l:l["date"]),
                alertes=sorted(checks,key=lambda l:l["date"]),achats=sorted(achats,key=lambda l:l["date"],reverse=True)[:50],
                nb_achats=len(achats))


def estimate(bases, config, other_cents):
    if config.get("vfl") not in ("oui","non") or config.get("situation") not in ("standard","accre","autre"):
        raise ValueError("Confirmez l’option pour le versement libératoire et la situation.")
    if config.get("cfp") is None or other_cents is None:
        raise ValueError("Renseignez le taux CFP et les autres contributions de la période (0 si non applicables).")
    result=[]
    subtotal=0
    for cat,amount in bases.items():
        rate=config["taux"].get(cat)
        if rate is None and config["annee"]==2026 and config["situation"]=="standard":
            rate=SOCIAL_2026[cat]
        if rate is None and amount:
            raise ValueError(f"Vérifiez le taux social applicable : {LABELS[cat]}.")
        social=round_int(Decimal(amount)*(rate or 0)/10000)
        tax=round_int(Decimal(amount)*VFL[cat]/10000) if config["vfl"]=="oui" else 0
        result.append(dict(categorie=cat,base=amount,taux=rate,social=social,vfl=tax))
        subtotal+=social+tax
    cfp=round_int(Decimal(sum(bases.values()))*config["cfp"]/10000)
    return dict(lignes=result,cfp=cfp,autres=other_cents,total=subtotal+cfp+other_cents)


class MicroUrssaf:
    def __init__(self,store,key,service):
        self.store,self.key,self.dossier=store,key,service.dossier

    def load(self,month):
        rev, state=self.store.lire(self.key,MODULE)
        state=state or {}
        month=month or dt.date.today().strftime("%Y-%m")
        parse_period(month,"mensuel")
        year=int(month[:4])
        cfg=(state.get("profils") or {}).get(str(year),{})
        overrides=(state.get("articles") or {}).get(str(year),{})
        data=self.dossier.data
        return dict(revision=rev,mois=month,profil=cfg,categories=LABELS,
            articles=[dict(id=a["id"],libelle=a.get("caption") or a["id"],categorie=overrides.get(a["id"],"")) for a in data.get("items",[]) if a.get("id")],
            resultat=preview(data,cfg,overrides,month))

    def modify(self,op,p):
        rev,state=self.store.lire(self.key,MODULE)
        if type(p.get("revision")) is not int or p["revision"]!=rev:
            raise Conflit("Les paramètres micro ont changé. Actualisez.")
        state=state or {}
        if op=="micro-profil":
            cfg=profile(p)
            state.setdefault("profils",{})[str(cfg["annee"])]=cfg
            self.store.ecrire(self.key,MODULE,"",rev,state)
            return {"message":"Profil micro enregistré pour l’année."}
        if op=="micro-article":
            year=p.get("annee")
            if type(year) is not int or not 2000<=year<=2100:raise ValueError("Année incorrecte.")
            aid=p.get("article")
            articles=idx(self.dossier.data.get("items",[]))
            if not isinstance(aid,str) or aid not in articles:raise ValueError("Choisissez un article existant.")
            cat=choice(p.get("categorie"),("",*LABELS),"Catégorie")
            current=state.setdefault("articles",{}).setdefault(str(year),{})
            if cat:current[aid]=cat
            else:current.pop(aid,None)
            self.store.ecrire(self.key,MODULE,"",rev,state)
            return {"message":"Catégorie de l’article enregistrée."}
        if op=="micro-calcul":
            view=self.load(p.get("mois"))
            cfg=view["profil"]
            if not cfg:raise ValueError("Enregistrez d’abord le profil micro de l’année.")
            if p.get("controle") is not True:
                raise ValueError("Rapprochez les encaissements de la période avec le livre des recettes et le relevé.")
            bases=view["resultat"]["bases"]
            corrections=p.get("ajustements",{})
            if not isinstance(corrections,dict) or set(corrections)!=set(LABELS):
                raise ValueError("Ajustements de période invalides.")
            for k,v in corrections.items():
                if type(v) is not int or abs(v)>10**10 or bases[k]+v<0:
                    raise ValueError("Ajustement HT invalide ou base négative.")
                bases[k]+=v
            if (any(corrections.values()) or view["resultat"]["alertes"]) and not str(p.get("justif") or "").strip():
                raise ValueError("Indiquez le justificatif des contrôles ou ajustements.")
            called=bounded(p,"montant_portail",10**10)
            other=bounded(p,"autres",10**10)
            out=estimate(bases,cfg,other)
            return dict(out,portail=called,ecart=None if called is None else out["total"]-called,mois=view["mois"])
        raise ValueError("Action micro inconnue.")
