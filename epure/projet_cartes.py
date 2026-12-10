"""Suppression protégée d’une carte dans un dossier Projet Plus."""
from collections import Counter, defaultdict


def _tasks(snapshot):
    tasks=snapshot.get("tasks") if isinstance(snapshot,dict) else None
    if not isinstance(tasks,list) or any(not isinstance(card,dict) for card in tasks):
        raise ValueError("Le projet contient des cartes illisibles. Rechargez-le avant de le modifier.")
    return tasks


def _dependencies(card):
    refs=card.get("deps")
    if refs is None or refs=="":
        return []
    if not isinstance(refs,list) or any(not isinstance(ref,str) for ref in refs):
        raise ValueError("Certaines dépendances du projet sont illisibles. Réparez-les avant de supprimer une carte.")
    return refs


def _card(tasks,key):
    matches=[c for c in tasks if c.get("id")==key]
    if not matches:
        raise FileNotFoundError("Cette carte n’existe plus dans ce projet.")
    if len(matches)!=1:
        raise ValueError("Deux cartes partagent le même identifiant ; aucune ne peut être supprimée seule.")
    return matches[0]


def _remplacements(tasks,key,linked):
    if not linked:
        return []
    reverse=defaultdict(set)
    counts=Counter(c["id"] for c in tasks if isinstance(c.get("id"),str))
    for t in tasks:
        source=t.get("id")
        if not isinstance(source,str) or not source or source==key:
            continue
        for ref in _dependencies(t):
            if ref!=key:
                reverse[ref].add(source)
    unavailable={key}
    stack=[t.get("id") for t in linked if isinstance(t.get("id"),str)]
    while stack:
        ident=stack.pop()
        if ident not in unavailable:
            unavailable.add(ident)
            stack.extend(reverse[ident]-unavailable)
    options=[]
    for t in tasks:
        ident=t.get("id")
        if not isinstance(ident,str) or not ident or ident in unavailable or counts[ident]!=1:
            continue
        attachments=t.get("attachments") or []
        options.append({"id":ident,"titre":str(t.get("title") or "Carte sans titre")[:140],
                        "debut":str(t.get("start") or "")[:20],"fin":str(t.get("end") or "")[:20],
                        "pieces":len(attachments) if isinstance(attachments,list) else int(bool(attachments))})
    return options


def details(snapshot,key):
    tasks=_tasks(snapshot)
    card=_card(tasks,key)
    blocked=[]
    attachments=card.get("attachments") or []
    if attachments:
        blocked.append("La carte contient des pièces jointes. Rattachez-les à une autre carte avant de les retirer ici.")
    if any(card.get(field) for field in ("clientId","productId","quoteId")):
        blocked.append("La carte est liée à une fiche ou une pièce de Gestion Plus. Retirez d’abord le lien depuis la carte.")
    if _dependencies(card):
        blocked.append("La carte dépend d’autres tâches. Retirez d’abord ses dépendances.")
    linked=[t for t in tasks if t is not card and key in _dependencies(t)]
    counts=Counter(t["id"] for t in tasks if isinstance(t.get("id"),str))
    if linked and any(not isinstance(t.get("id"),str) or not t["id"] or counts[t["id"]]!=1 for t in linked):
        blocked.append("Une carte dépendante est illisible. Corrigez la dépendance avant suppression.")
    remplacements=_remplacements(tasks,key,linked)
    if linked and not remplacements:
        blocked.append("Il n’existe pas de carte de remplacement sans créer une dépendance circulaire.")
    owner=next((m.get("name","") for m in snapshot.get("members",[]) or []
                if isinstance(m,dict) and m.get("id")==card.get("assignee")),"")
    return {"id":key,"titre":str(card.get("title") or "Carte sans titre")[:180],
            "statut":str(card.get("status") or "todo")[:36],
            "debut":str(card.get("start") or "")[:20],"fin":str(card.get("end") or "")[:20],
            "responsable":str(owner)[:100],"notes":bool(card.get("notes")),"blocages":blocked,
            "dependantes":[str(t.get("title") or "Carte sans titre")[:100] for t in linked[:12]],
            "nombre_dependantes":len(linked),"remplacements":remplacements}


def retirer(snapshot,key,remplacement=""):
    meta=details(snapshot,key)
    if meta["blocages"]:
        raise ValueError("Suppression bloquée : "+" ".join(meta["blocages"]))
    if meta["nombre_dependantes"]:
        if remplacement not in {p["id"] for p in meta["remplacements"]}:
            raise ValueError("Choisissez une carte de remplacement du même projet, sans dépendance circulaire.")
    elif remplacement:
        raise ValueError("Cette carte n’a pas de dépendance à reporter.")
    tasks=[]
    for card in _tasks(snapshot):
        if card.get("id")==key:
            continue
        refs=_dependencies(card)
        if key in refs:
            # Remplace à la première position sans changer l'ordre des autres liens.
            # Si les deux cartes étaient déjà liées, garde le lien de remplacement à sa position existante.
            if remplacement in refs:
                deps=[r for r in refs if r!=key]
            else:
                deps=[]
                for ref in refs:
                    if ref!=key: deps.append(ref)
                    elif remplacement not in deps: deps.append(remplacement)
            card={**card,"deps":deps}
        tasks.append(card)
    return {**snapshot,"tasks":tasks}


def verifier_retraits(ancien,nouveau):
    """Le client historique ne peut pas écarter les protections via un envoi complet."""
    avant=_tasks(ancien)
    apres=_tasks(nouveau)
    restant=Counter(str(card["id"]) for card in apres if isinstance(card.get("id"),str))
    initial=Counter(str(card["id"]) for card in avant if isinstance(card.get("id"),str))
    for ident,compte in initial.items():
        if restant[ident]<compte:
            meta=details(ancien,ident)
            if meta["blocages"]:
                raise ValueError("Suppression bloquée : "+" ".join(meta["blocages"]))
            if meta["nombre_dependantes"]:
                raise ValueError("Supprimez cette carte dans le Kanban avec une carte de remplacement pour ses dépendances.")
