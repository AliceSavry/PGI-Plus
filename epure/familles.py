"""Paramètres de famille de l'espace Épure. Les fiches historiques restent locales
jusqu'à ce que l'utilisateur choisisse les champs à faire hériter."""
from decimal import Decimal, InvalidOperation
import model

ARTICLE = {
    "account_sale": ("Compte de vente de biens","account"),
    "account_purchase": ("Compte d’achat de biens","account"),
    "account_service": ("Compte de vente de services","account"),
    "account_purchase_service": ("Compte d’achat de services","account"),
    "stock_account": ("Compte de stock","account"),
    "stock_variation_account": ("Compte de variation de stock","account"),
    "manage_stock": ("Gestion en stock","bool"),
    "allow_negative": ("Autoriser le stock négatif","bool"),
    "location": ("Emplacement","text"),
    "charge_rate": ("Frais généraux (%)","percent"),
    "margin_rate": ("Taux de marge (%)","margin"),
    "vat_rate": ("TVA (%)","percent"),
    "usage": ("Utilisable en","usage"),
    "ecotax": ("Écotaxe unitaire","positive"),
    "exclude_discount": ("Exclure de la remise de pied","bool"),
    "exclude_financial": ("Exclure de l’escompte","bool"),
}
TIERS = {
    "account": ("Compte collectif","account"),
    "discount": ("Remise (%)","percent"),
    "financial_discount": ("Escompte (%)","percent"),
    "settlement_mode": ("Mode de règlement","reglement"),
    "payment_term": ("Condition de règlement","condition"),
    "due_days": ("Délai de règlement (jours)","days"),
    "price_list": ("Tarif","tarif"),
}

def spec(kind):
    return ARTICLE if kind == "article" else TIERS

def normalize(fields, definitions):
    if not isinstance(fields,dict) or not fields.keys() <= definitions.keys():
        raise ValueError("Paramètres de famille inconnus.")
    result={}
    for k,value in fields.items():
        label,kind=definitions[k]
        if value is None or value=="": continue
        if kind=="bool":
            if value not in (True,False,"1","0"):
                raise ValueError(f"{label} : valeur incorrecte.")
            result[k]=value is True or value=="1"
        elif kind in ("margin","percent","days","positive"):
            try: n=Decimal(str(value).replace(",","."))
            except InvalidOperation: raise ValueError(f"{label} : nombre incorrect.") from None
            lo,hi={"margin":(-100,10000),"percent":(0,100),"days":(0,3650),"positive":(0,10000000)}[kind]
            if not n.is_finite() or not lo<=n<=hi or (kind=="days" and n!=int(n)):
                raise ValueError(f"{label} : valeur hors limites.")
            result[k]=int(n) if kind=="days" else float(n)
        else:
            if not isinstance(value,str) or len(value)>180:
                raise ValueError(f"{label} : valeur incorrecte.")
            value=value.strip()
            if kind=="account":
                value=value.upper()
                if not value.isascii() or not value.isalnum() or len(value)>15:
                    raise ValueError(f"{label} : saisissez un code comptable de 15 caractères au plus.")
            if kind=="usage" and value not in model.ITEM_USAGES:
                raise ValueError(f"{label} : sélection inconnue.")
            if value: result[k]=value
    return result

def parameters(d,f,kind):
    if not f: return {}
    if kind=="article" and f.get("parent_id"):
        defaults=parameters(d,d.item_family(f["parent_id"]),kind)
        return {**defaults,**f.get("epure_defaults",{})}
    if "epure_defaults" in f: return f["epure_defaults"]
    # Reprise des réglages natifs existants ; les champs non définis ne sont pas transmis.
    keys=spec(kind)
    return {k:f[k] for k in keys if k in f and f[k] is not None and f[k]!=""}

def item_family(d,i):
    parent=d.item_family_by_name(i.get("family"))
    child=d.item_family_by_name(i.get("subfamily"),parent["id"]) if parent and i.get("subfamily") else None
    return child or parent

def rattachements(d):
    if not hasattr(d,"store"):
        return {},0
    from compta_travail import ComptaTravail
    from metier import Services
    plan=ComptaTravail(d.store,d.key,Services(d)).references_plan()
    refs={}
    for a in plan["auxiliaires"]:
        refs[a["compte"]]=refs[a["id"]]=a["general"]
    return refs,plan["revision"]


def effective(d,record,kind,f,refs=None):
    """Actualise uniquement les valeurs activées en fiche, sans changer l'historique."""
    selected=record.get("epure_inherited")
    if not isinstance(selected,list): return False
    local=record.get("epure_local",{})
    defaults=parameters(d,f,kind)
    before={k:record.get(k) for k in selected if k in spec(kind)}
    for k in before:
        if kind!="article" and k=="account" and record.get("subsidiary") and defaults.get("account"):
            aux=(refs if refs is not None else rattachements(d)[0]).get(str(record["subsidiary"]).upper())
            if aux and defaults["account"]!=aux:
                continue
        if k in defaults: record[k]=defaults[k]
        elif k in local: record[k]=local[k]
    if kind=="article":
        if model.item_is_service(record):
            record["manage_stock"]=False
            record["allow_negative"]=False
        if record.get("epure_margin_price") and model.parse_number(record.get("purchase_price"))>0:
            before["sale_price_ht"]=record.get("sale_price_ht")
            cost=model.parse_number(record["purchase_price"])/(model.parse_number(record.get("conversion"),1) or 1)
            cost*=1+model.parse_number(record.get("charge_rate"))/100
            record["sale_price_ht"]=model.round_half_away(cost*(1+model.parse_number(record.get("margin_rate"))/100),model.PRICE_DECIMALS)
    elif "payment_term" in before and not defaults.get("payment_term") and "due_days" in defaults and "due_days" in before:
        record["payment_term"]=""
        record["payment_term"]=model.payment_term_for_partner(record)
    return any(record.get(k)!=v for k,v in before.items())

def configure(d,current,payload,kind):
    definitions=spec(kind)
    if "epure_inherited" not in payload: return {}
    names=payload["epure_inherited"]
    if not isinstance(names,list) or any(not isinstance(n,str) or n not in definitions for n in names):
        raise ValueError("Champs hérités inconnus.")
    selected=sorted(set(names))
    old=(current or {}).get("epure_local",{})
    old_selected=(current or {}).get("epure_inherited",[])
    source={k:old[k] if k in old and k in old_selected else payload.get(k,(current or {}).get(k)) for k in selected}
    fallback=normalize(source,definitions)
    # Une chaîne vide est la valeur de repli des fiches qui n'avaient pas de réglage local.
    for k in selected:
        fallback.setdefault(k, "" if definitions[k][1] not in ("bool","percent","days","margin","positive","usage")
                            else ((k=="manage_stock") if definitions[k][1]=="bool" else ({"usage":"both","due_days":30,"vat_rate":20}.get(k,0))))
    return {"epure_inherited":selected,"epure_local":fallback}

def change(d,kind,payload):
    if kind not in ("article","customer","supplier"): raise ValueError("Type de famille inconnu.")
    family_id=payload.get("family_id")
    old=d.item_family(family_id) if kind=="article" else d.partner_family(family_id)
    if family_id and (not old or (kind!="article" and old.get("kind")!=kind)):
        raise ValueError("Famille introuvable.")
    vals=normalize(payload.get("parametres",{}),spec(kind))
    meta={k:v for k,v in payload.items() if k in {"id","name","description","parent_id"}}
    save=d.save_item_family if kind=="article" else d.save_partner_family
    if kind!="article": meta["kind"]=kind
    ok,msg,ref=save(meta,family_id)
    if not ok: raise ValueError(msg)
    family=d.item_family(ref) if kind=="article" else d.partner_family(ref)
    family["epure_defaults"]=vals
    changes=0
    refs=rattachements(d)[0] if kind!="article" and vals.get("account") else {}
    for row in d.items if kind=="article" else d.partners:
        if kind=="article":
            match=item_family(d,row)
            if not match or not (match["id"]==ref or match.get("parent_id")==ref): continue
        elif row.get("kind")!=kind or row.get("family_id")!=ref: continue
        else: match=family
        if effective(d,row,kind,match,refs): changes+=1
    return {"id":ref,"modified":changes,"message":f"Famille enregistrée. {changes} fiche(s) héritière(s) mise(s) à jour."}


def diffusion(d, selection, conserver=False, *, confirm=False, jeton=None, appliquer=False):
    """Prévoir ou appliquer l’héritage des familles sélectionnées, dans un seul dossier."""
    import hashlib
    import json
    from copy import deepcopy

    if (not isinstance(selection,list) or not 1<=len(selection)<=150 or
            any(not isinstance(row,list) or len(row)!=2 or not isinstance(row[0],str)
                or row[0] not in ("article","customer","supplier") or not isinstance(row[1],str)
                or not row[1] or len(row[1])>120 for row in selection)):
        raise ValueError("Sélectionnez une à 150 familles dans ce dossier.")
    chosen={tuple(row) for row in selection}
    for kind,key in chosen:
        f=d.item_family(key) if kind=="article" else d.partner_family(key)
        if not f or (kind!="article" and f.get("kind")!=kind):
            raise ValueError("Une famille sélectionnée n’est plus disponible.")
    # Un collectif ne doit pas contredire le rattachement déjà enregistré en comptabilité.
    refs,plan_revision=rattachements(d) if any(k!="article" for k,_ in chosen) else ({},0)
    warnings=[]
    actions=[]
    summary=[]
    excluded=0
    inheritable_only=0
    for kind,records in (("article",d.items),("customer",d.partners),("supplier",d.partners)):
        definitions=spec(kind)
        for record in records:
            if kind=="article":
                family=item_family(d,record)
            else:
                if record.get("kind")!=kind:
                    continue
                family=d.partner_family(record.get("family_id"))
            if not family or not ( (kind,family["id"]) in chosen or
                    (kind=="article" and (kind,family.get("parent_id")) in chosen)):
                continue
            if record.get("archived"):
                excluded+=1
                continue
            defaults=parameters(d,family,kind)
            fields=set(defaults).intersection(definitions)
            if kind=="article" and model.item_is_service(record):
                fields.difference_update({"manage_stock","allow_negative","location","stock_account","stock_variation_account"})
            old=record.get("epure_inherited")
            if conserver and isinstance(old,list):
                fields.intersection_update(old)
            if not fields:
                continue
            if kind!="article" and "due_days" in fields and "payment_term" not in defaults and (
                    not conserver or not isinstance(old,list) or "payment_term" in old):
                fields.add("payment_term")
            aux=refs.get(str(record.get("subsidiary") or "").upper()) if kind!="article" else None
            bad=bool(aux and defaults.get("account") and defaults["account"]!=aux and "account" in fields)
            if bad:
                fields.discard("account")
                warnings.append({"id":record["id"],"raison":f"Collectif conservé : l’auxiliaire est rattaché à {aux}."})
            if not fields:
                continue
            previous=set(old or ())
            selected=previous|fields
            if bad:
                # Ne pas réappliquer cet ancien marquage le jour du rattrapage.
                selected.discard("account")
            clone=deepcopy(record)
            cfg=configure(d,record,{"epure_inherited":sorted(selected)},kind)
            # Les repli/dérogations existants restent mémorisés.
            cfg["epure_local"]={**(record.get("epure_local") or {}),**cfg["epure_local"]}
            clone.update(cfg)
            effective(d,clone,kind,family,refs)
            changed={k:clone.get(k) for k in (*definitions,"sale_price_ht") if clone.get(k)!=record.get(k)}
            settings_changed=selected!=previous
            if not changed and not settings_changed:
                continue
            updates={**changed,**cfg}
            extra={"sale_price_ht":("Prix de vente HT (recalcul déjà activé sur la fiche)","price")}
            labels={**definitions,**extra}
            summary.append({"id":record["id"],"nom":record.get("caption" if kind=="article" else "name",record["id"]),
                            "famille":family["name"],"type":kind,
                            "valeurs":[{"champ":labels[k][0],"avant":record.get(k),"apres":value} for k,value in changed.items()],
                            "heritage":len(fields-previous)})
            if not changed:
                inheritable_only+=1
            actions.append((record,updates))
    token=hashlib.sha256(json.dumps([getattr(d,"key",""),getattr(d,"revision",0),plan_revision,sorted(chosen),
        bool(conserver),summary,warnings],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    if appliquer:
        if confirm is not True:
            raise ValueError("Confirmez l’application après avoir vérifié l’aperçu.")
        if token!=jeton:
            raise ValueError("Les fiches ou les familles ont changé depuis l’aperçu. Recommencez le contrôle.")
        if not actions:
            raise ValueError("Aucune fiche à mettre à jour pour cette sélection.")
        for record,values in actions:
            record.update(values)
        d.log("Héritage des familles appliqué",f"{len(actions)} fiche(s) ; {len(warnings)} collectif(s) laissé(s) en place.",
              ", ".join(sorted(id for _,id in chosen))[:240])
        return {"message":f"{len(actions)} fiche(s) mises à jour. {len(warnings)} compte(s) collectif(s) conservé(s).",
                "total":len(actions)}
    return {"jeton":token,"total":len(actions),"seulement_heritage":inheritable_only,"archivees":excluded,
            "fiches":summary[:120],"alertes":warnings[:120],"total_alertes":len(warnings)}
