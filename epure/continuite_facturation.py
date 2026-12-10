"""Contrôle d’inventaire par source et série, sans hypothèse sur les numéros avant/après."""
import datetime as dt
import re
from collections import defaultdict
from compta_snapshot import journaux_existants

INDY=re.compile(r"FAC-(\d{4})(0[1-9]|1[0-2])-(\d{1,9})")
NATIVE=re.compile(r"([A-Z]+[A-Z-]*)(\d{1,12})")


def normalized_date(value):
    if not isinstance(value,str):
        return ""
    try:
        return dt.date.fromisoformat(value).isoformat() if len(value)==10 else ""
    except ValueError:
        return ""


def series_control(records):
    scopes=defaultdict(list)
    review=[]
    for source,ref,day,level in records:
        day=normalized_date(day)
        m=(INDY if source=="Indy" else NATIVE).fullmatch(ref)
        if not m:
            review.append(dict(source=source,reference=ref,date=day,motif="Format de série non reconnu"))
            continue
        if source=="Indy":
            year,month,n=m.groups()
            series="FAC-"+year
            if day and day[:7]!=f"{year}-{month}":
                review.append(dict(source=source,reference=ref,date=day,motif="Mois de la référence différent du mois de la date enregistrée"))
        else:
            series,n=m.groups()
        if not day:
            review.append(dict(source=source,reference=ref,date=day,motif="Date d’émission inconnue"))
        scopes[(source,series)].append(dict(reference=ref,date=day,n=int(n),niveau=level))
    out=[]
    for (source,series),seen in sorted(scopes.items()):
        index=defaultdict(list)
        for x in seen:index[x["n"]].append(x)
        names=sorted(index)
        gap=[]; chronology=[]; dup=[]
        prev=None; latest=None
        for n in names:
            vals=index[n]
            if len(vals)>1:dup.append(dict(n=n,pieces=vals))
            cur=min(vals,key=lambda x:(not x["date"],x["date"],x["reference"]))
            if prev and n>prev["n"]+1:
                gap.append(dict(debut=prev["n"]+1,fin=n-1,avant=prev["reference"],apres=cur["reference"],
                                date_avant=prev["date"],date_apres=cur["date"]))
            if latest and cur["date"] and cur["date"]<latest["date"]:
                chronology.append(dict(avant=latest["reference"],date_avant=latest["date"],apres=cur["reference"],date_apres=cur["date"]))
            if cur["date"] and (latest is None or cur["date"]>=latest["date"]):
                latest=cur
            prev=cur
        out.append(dict(source=source,serie=series,nombre=len(seen),premier=names[0],dernier=names[-1],trous=gap,doublons=dup,chronologie=chronology))
    return dict(series=out,autres=review)


def inventory(store,key,dossier):
    native=[("Solution Plus",str(d.get("number") or ""),d.get("date"),"Gestion")
            for d in dossier.data.get("documents",[]) if d.get("flow")=="sale"
            and d.get("type") in (2,7,9,10,11) and d.get("validation_state")==1]
    recorded=[]
    state=store.lire(key,"compta")[1] or {}
    for book in journaux_existants(state):
        for entry in book.get("ecritures",[]):
            if entry.get("journal")=="VE" and INDY.fullmatch(str(entry.get("reference") or "")):
                recorded.append(("Indy",entry["reference"],entry.get("date"),"Journal"))
    registered={(ref,day) for _,ref,day,_ in recorded}
    drafts=(store.lire(key,"compta-brouillard")[1] or {}).get("ecritures",{}).values()
    imported=[("Indy",b["reference"],b.get("date"),"Brouillard")
              for b in drafts if b.get("journal")=="VE" and INDY.fullmatch(str(b.get("reference") or ""))
              and (b["reference"],b.get("date")) not in registered]
    return series_control(native+recorded+imported)
