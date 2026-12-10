
"""Prévisualisation des réglages Gestion, distincte des pièces et des journaux."""
import familles
import model


def remplacements(dossier, avant, apres, draft=None):
    rows=[]
    def add(container, field, label, title, source="", override=None):
        if str(container.get(field) or "").strip().upper()!=avant:
            return
        rows.append(({"fiche":label,"champ":title,"origine":source},container,field,override))
    if draft:
        doc=dossier.doc(draft["source"])
        # Une écriture peut agréger plusieurs prestations. Proposer seulement les
        # fiches liées à la pièce, et ne jamais inférer un réglage pour la TVA.
        if not doc or draft["journal"] not in ("AC","VE"):
            return rows
        sale=draft["journal"]=="VE"
        if not (avant.startswith("7") and apres.startswith("7") if sale else
                (avant.startswith("6") or avant.startswith("2")) and (apres.startswith("6") or apres.startswith("2"))):
            return rows
        pairs=list(zip(draft.get("comptes_origine",[]),[l["compte"] for l in draft["lignes"]]))
        if {new for old,new in pairs if old==avant} != {apres}:
            return rows  # Ventilation ambiguë : pas de propagation à la fiche.
        seen=set()
        for line in doc.get("lines",[]):
            item=dossier.item(line.get("item_id"))
            if not item or item.get("archived") or (not sale and model.line_purchase_nature(line)):
                continue
            if (model.item_sale_account(item) if sale else model.line_purchase_account(line,item))!=avant:
                continue
            parent="account_sale" if sale else "account_purchase"
            service="account_service" if sale else "account_purchase_service"
            field=service if model.item_is_service(item) and item.get(service) else parent
            if (item["id"],field) in seen:
                continue
            seen.add((item["id"],field))
            override=item if field in item.get("epure_inherited",[]) else None
            add(item,field,f"Article {item['id']} · {item.get('caption','')}",
                familles.ARTICLE[field][0],"Exception locale (héritage désactivé pour ce champ)" if override else "",override)
        return rows
    # Remplacement demandé à partir du plan : uniquement les emplacements de
    # paramétrage qui contiennent le numéro exact, jamais les pièces ni les écritures.
    for records, is_article, is_family in (
        (dossier.items,True,False),(dossier.partners,False,False),
        (dossier.item_families,True,True),(dossier.partner_families,False,True)):
        definitions=familles.ARTICLE if is_article else familles.TIERS
        for record in records:
            category=("Famille d’articles" if is_article else "Famille de tiers") if is_family else (
                "Article" if is_article else "Client" if record.get("kind")=="customer" else "Fournisseur")
            label=f"{category} {record['id']} · {record.get('caption') or record.get('name') or ''}"
            for field,(title,type_) in definitions.items():
                if type_!="account":
                    continue
                add(record,field,label,title)
                if is_family and isinstance(record.get("epure_defaults"),dict):
                    add(record["epure_defaults"],field,label,title,"Paramètre transmis par la famille")
                if not is_family and isinstance(record.get("epure_local"),dict):
                    add(record["epure_local"],field,label,title,"Valeur locale de repli")
    return rows
