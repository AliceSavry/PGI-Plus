"""Référentiels de classement GED&ON, lecture du seul dossier sélectionné."""
from collections import Counter
import unicodedata

CHAMPS = {
    "client_concerne":"clients",
    "axe_analytique":"axes",
    "section_analytique":"sections",
}
LABELS = {
    "client_concerne":"Client concerné",
    "axe_analytique":"Axe analytique",
    "section_analytique":"Section / projet analytique",
}


def identifiant(value):
    if (not isinstance(value,str) or len(value)>160 or
            any(ord(c)<32 or ord(c)==127 for c in value) or value!=value.strip()):
        raise ValueError("Identifiant de classement GED&ON invalide.")
    return value


def _items(raw):
    return [r for r in raw if isinstance(r,dict)] if isinstance(raw,list) else []


def _unique(rows):
    counts=Counter(r.get("id") for r in rows if isinstance(r.get("id"),str))
    for row in rows:
        try:
            key=identifiant(row.get("id"))
        except ValueError:
            continue
        if key and counts[key]==1:
            yield key,row


def _label(row,*fields):
    for k in fields:
        value=row.get(k)
        if isinstance(value,str):
            label=" ".join(value.split())
            label=unicodedata.normalize("NFC","".join(c for c in label if ord(c)>=32 and ord(c)!=127))[:140].strip()
            if label:
                return label
    return ""


def _active(row):
    return row.get("active",True) not in (False,0,"0","false") and not row.get("archived")


def catalogue(store,dossier,db=None):
    if db is None:
        _,data=store.lire(dossier,"gestion")
    else:
        import json
        current=store._lire(db,dossier,"gestion","")
        data=json.loads(current[1]) if current else {}
    data=data if isinstance(data,dict) else {}
    clients=[{"id":i,"nom":_label(p,"name","code")} for i,p in _unique(_items(data.get("partners")))
             if p.get("kind")=="customer" and _active(p) and p.get("active_state") not in (2,"2")]
    axes=[{"id":i,"nom":_label(a,"label","code"),"code":_label(a,"code")}
          for i,a in _unique(_items(data.get("analytical_axes"))) if _active(a)]
    axes=[a for a in axes if a["nom"]]
    parents={a["id"] for a in axes}
    sections=[{"id":i,"nom":_label(s,"label","code"),"code":_label(s,"code"),"axe_id":s["axis_id"]}
              for i,s in _unique(_items(data.get("analytical_sections")))
              if _active(s) and isinstance(s.get("axis_id"),str) and s["axis_id"] in parents]
    sorted_items=lambda seq:sorted([x for x in seq if x["nom"]], key=lambda x:(x["nom"].casefold(),x["id"]))
    return {"clients":sorted_items(clients),"axes":sorted_items(axes),"sections":sorted_items(sections)}


def appliquer(classement,raw,reference,existant=None):
    """Les labels proposés par le client HTTP ne déterminent jamais le classement."""
    existing=existant or {}
    for key in CHAMPS:
        field=key+"_id"
        if field not in raw and existant:
            classement[field]=existing.get(field,"")
    if classement["section_analytique_id"] and not classement["axe_analytique_id"]:
        raise ValueError("Sélectionnez l’axe de cette section analytique.")
    for key,collection in CHAMPS.items():
        field=key+"_id"
        ident=classement[field]
        if not ident:
            continue
        selected=next((x for x in reference.get(collection,[]) if x["id"]==ident),None)
        if selected:
            if key=="section_analytique" and selected["axe_id"]!=classement["axe_analytique_id"]:
                raise ValueError("La section analytique doit appartenir à l’axe sélectionné.")
            classement[key]=selected["nom"]
            continue
        # Une fiche historique peut conserver son lien affiché si le référentiel
        # a depuis été archivé. Ce cas ne permet pas de relier une nouvelle pièce.
        previous=existing.get(key,"")
        if (ident==existing.get(field) and previous and (key!="section_analytique" or
                classement["axe_analytique_id"]==existing.get("axe_analytique_id"))):
            classement[key]=previous
        else:
            raise ValueError(LABELS[key]+" : sélectionnez une valeur active du dossier.")
    return classement
