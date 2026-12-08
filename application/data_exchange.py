# -*- coding: utf-8 -*-
"""Imports et exports CSV / Excel pour les référentiels de Gestion Plus.

Chaque nature d'import possède un modèle téléchargeable, des entêtes
tolérantes (accents, majuscules, virgules) et une vérification avant écriture.
Le format CSV utilise le point-virgule et l'UTF-8 avec BOM, pour qu'Excel
l'ouvre directement en français ; le format Excel est un vrai classeur .xlsx.
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import re
import unicodedata

import client_import
import model
import xlsx


def fold(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return " ".join(text.split())


def _number(value, default=0.0):
    return model.parse_number(value, default)


def _bool(value):
    text = fold(value)
    return text in ("oui", "yes", "true", "vrai", "1", "x", "o", "actif", "active")


def _date(value):
    text = str(value or "").strip()
    # Un classeur .xlsx peut rendre une date sous forme de numéro de série
    # Excel (ex. 46402). On le convertit avant de renoncer à la ligne.
    if re.fullmatch(r"\d{5}([.,]\d+)?", text):
        try:
            serial = float(text.replace(",", "."))
            if 20000 <= serial <= 80000:
                day = (dt.date(1899, 12, 30) + dt.timedelta(days=int(serial)))
                return day.isoformat()
        except ValueError:
            pass
    day = model.parse_date(value)
    return day.isoformat() if day else ""


# ---------------------------------------------------------------------------
# definitions des modeles
# ---------------------------------------------------------------------------
KINDS = {
    "articles": {
        "label": "Articles",
        "sheet": "Articles",
        "headers": [
            "Code article", "Libellé", "Famille", "Sous-famille", "Type",
            "Unité", "Code UNECE", "Prix d'achat HT", "Prix de vente HT",
            "TVA (%)", "Stock réel", "Stock mini", "Seuil de réappro",
            "Géré en stock", "Stock négatif", "Code-barres",
            "Compte de stock", "Compte de variation",
        ],
        "samples": [
            ["ART900", "Lampe de bureau", "Lumière", "", "Bien", "U", "U",
             "38,50", "89,00", "20", "12", "2", "3", "oui", "non", "3700000000001",
             "371100", "603710"],
            ["SRV900", "Pose et réglage", "Services", "", "Service", "HUR", "HUR",
             "0", "75,00", "20", "0", "0", "0", "non", "non", "", "", ""],
        ],
    },
    "suppliers": {
        "label": "Fournisseurs",
        "sheet": "Fournisseurs",
        "headers": [
            "Code fournisseur", "Nom ou raison sociale", "SIRET", "N° TVA",
            "Adresse", "Complément", "Code postal", "Ville", "Pays",
            "Contact", "E-mail", "Téléphone", "Mode de règlement",
            "Compte collectif", "Compte auxiliaire",
        ],
        "samples": [
            ["FOU900", "Fournitures Mistral", "73282932000074", "FR12345678900",
             "8 avenue du Port", "", "13002", "Marseille", "France",
             "Lucas Bernard", "contact@mistral.example", "04 91 00 00 00",
             "Virement", "401000", "401FOU900"],
        ],
    },
    "planning": {
        "label": "Planification",
        "sheet": "Planification",
        "headers": [
            "Date", "Début", "Fin", "Client", "Statut", "Type", "Mode",
            "Lieu", "Intervenants", "Articles", "TVA (%)", "Équipement",
            "Trajet facturable", "Montant trajet", "Notes",
        ],
        "samples": [
            ["15/01/2027", "09:00", "12:00", "CLI001", "À confirmer",
             "Intervention", "Chez le client", "12 rue des Oliviers, Nantes",
             "Camille Morel;Inès Perrin", "ART001 x 2 @ 349;SRV001 x 1",
             "20", "EQP0001", "non", "0",
             "Prévoir l'accès au local technique."],
        ],
    },
    "equipments": {
        "label": "Équipements clients",
        "sheet": "Équipements",
        "headers": [
            "Code client", "Nom de l'équipement", "Catégorie", "N° de série",
            "Site / emplacement", "Contrat", "Début du contrat",
            "Échéance du contrat", "Garantie jusqu'au", "Notes", "Actif",
        ],
        "samples": [
            ["CLI001", "Chaudière Atelier", "Chauffage", "SN-2024-001",
             "Atelier, rez-de-chaussée", "Contrat entretien annuel",
             "01/01/2026", "31/12/2026", "31/12/2027",
             "Vérifier le brûleur à chaque visite.", "oui"],
        ],
    },
    "opening_balance": {
        "label": "Balance d'ouverture",
        "sheet": "Balance ouverture",
        "headers": ["Compte", "Libellé", "Débit", "Crédit", "Analytique",
                    "Code tiers", "Date"],
        "samples": [
            ["411000", "Clients — solde d'ouverture", "12500,00", "0", "", "", "01/01/2027"],
            ["401000", "Fournisseurs — solde d'ouverture", "0", "4800,00", "", "", "01/01/2027"],
            ["101000", "Capital", "0", "7700,00", "", "", "01/01/2027"],
        ],
    },
    "opening_commitments": {
        "label": "Échéances de l'année précédente",
        "sheet": "Échéances reprises",
        "headers": ["Nature", "Code tiers", "Pièce", "Date", "Échéance",
                    "Montant", "Restant dû", "Compte"],
        "samples": [
            ["Client", "CLI001", "FA2026-0042", "10/12/2026", "10/01/2027",
             "1200,00", "1200,00", "411000"],
            ["Fournisseur", "FOU001", "F2026-118", "05/12/2026", "05/01/2027",
             "840,00", "840,00", "401000"],
        ],
    },
}

ALIASES = {
    "articles": {
        "id": ["code article", "code", "reference", "ref article"],
        "caption": ["libelle", "designation", "nom article", "caption"],
        "family": ["famille", "family"],
        "subfamily": ["sous famille", "subfamily"],
        "type": ["type", "type article"],
        "unit": ["unite", "unite de vente", "unit"],
        "unece": ["code unece", "unece", "code unite"],
        "purchase_price": ["prix d achat ht", "prix achat", "pa ht", "purchase price"],
        "sale_price_ht": ["prix de vente ht", "prix de vente", "pv ht", "sale price"],
        "vat_rate": ["tva", "tva %", "taux tva", "vat"],
        "real_stock": ["stock reel", "stock", "quantite", "real stock"],
        "min_stock": ["stock mini", "stock minimum", "min stock"],
        "reorder_level": ["seuil de reappro", "seuil reappro", "reorder level"],
        "manage_stock": ["gere en stock", "gestion stock", "manage stock"],
        "allow_negative": ["stock negatif", "allow negative"],
        "barcode": ["code barres", "code barre", "barcode", "ean13"],
        "stock_account": ["compte de stock", "compte stock", "stock account"],
        "stock_variation_account": ["compte de variation", "compte variation",
                                    "variation account"],
    },
    "suppliers": {
        "id": ["code fournisseur", "code", "reference fournisseur"],
        "name": ["nom ou raison sociale", "nom", "raison sociale", "name"],
        "siret": ["siret", "siren siret"],
        "vat_number": ["n tva", "numero tva", "tva intracommunautaire", "vat"],
        "address1": ["adresse", "address", "rue"],
        "address2": ["complement", "complement adresse"],
        "zip": ["code postal", "cp", "zip"],
        "city": ["ville", "city"],
        "country": ["pays", "country"],
        "contact_name": ["contact", "nom du contact"],
        "email": ["e mail", "email", "mail"],
        "phone": ["telephone", "tel", "phone"],
        "settlement_mode": ["mode de reglement", "reglement", "payment mode"],
        "account": ["compte collectif", "compte", "account"],
        "subsidiary": ["compte auxiliaire", "auxiliaire", "subsidiary"],
    },
    "planning": {
        "date": ["date", "date du creneau", "jour"],
        "start": ["debut", "heure de debut", "start"],
        "end": ["fin", "heure de fin", "end"],
        "client": ["client", "code client", "tiers"],
        "status": ["statut", "status"],
        "event_type": ["type", "type d evenement", "event type"],
        "mode": ["mode"],
        "location": ["lieu", "lieu lien de connexion", "location"],
        "colleagues": ["intervenants", "intervenant", "formateur", "colleagues"],
        "items": ["articles", "article", "produit", "products"],
        "vat_rate": ["tva", "tva %", "taux tva"],
        "equipment": ["equipement", "equipment", "numero de serie", "n de serie"],
        "travel_billable": ["trajet facturable", "frais de deplacement",
                            "travel billable"],
        "travel_amount": ["montant trajet", "frais deplacement ht",
                          "travel amount"],
        "notes": ["notes", "note", "commentaire"],
    },
    "equipments": {
        "client": ["code client", "client", "tiers"],
        "name": ["nom de l equipement", "equipement", "name"],
        "category": ["categorie", "type", "category"],
        "serial": ["n de serie", "numero de serie", "serial", "serie"],
        "site": ["site", "emplacement", "site emplacement"],
        "contract": ["contrat", "contract"],
        "contract_start": ["debut du contrat", "debut contrat"],
        "contract_end": ["echeance du contrat", "echeance contrat",
                         "fin du contrat", "contract end"],
        "warranty_end": ["garantie jusqu au", "garantie", "warranty"],
        "notes": ["notes", "note"],
        "active": ["actif", "active"],
    },
    "opening_balance": {
        "account": ["compte", "numero de compte", "account"],
        "label": ["libelle", "label", "intitule"],
        "debit": ["debit", "montant debit"],
        "credit": ["credit", "montant credit"],
        "analytic": ["analytique", "section analytique", "analytic"],
        "partner_id": ["code tiers", "tiers", "auxiliaire"],
        "date": ["date"],
    },
    "opening_commitments": {
        "kind": ["nature", "type", "sens"],
        "partner_id": ["code tiers", "tiers", "client", "fournisseur"],
        "number": ["piece", "numero piece", "numero facture", "facture"],
        "date": ["date", "date piece"],
        "due_date": ["echeance", "date echeance", "due date"],
        "amount": ["montant", "montant ttc", "amount"],
        "remaining": ["restant du", "solde", "remaining"],
        "account": ["compte", "account"],
    },
}


def _canonical_map(kind, headers):
    aliases = ALIASES.get(kind, {})
    mapping = {}
    for key, names in aliases.items():
        for name in names:
            if name not in [fold(value) for value in headers]:
                continue
            index = [fold(value) for value in headers].index(name)
            mapping[key] = index
            break
    return mapping


def template_rows(kind):
    spec = KINDS[kind]
    return list(spec["headers"]), [list(row) for row in spec["samples"]]


def write_template(path, kind):
    if kind not in KINDS:
        raise ValueError("Type d'import inconnu.")
    headers, rows = template_rows(kind)
    path = os.path.abspath(os.path.expanduser(str(path or "")))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if os.path.splitext(path)[1].lower() in (".xlsx", ".xlsm"):
        xlsx.write_table(path, headers, rows, name=KINDS[kind]["sheet"], title="")
    else:
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";", quotechar='"',
                                quoting=csv.QUOTE_MINIMAL)
            writer.writerow(headers)
            writer.writerows(rows)
    return path


# ---------------------------------------------------------------------------
# lecture et correspondance
# ---------------------------------------------------------------------------
def read_file(path, kind):
    if kind not in KINDS:
        raise ValueError("Type d'import inconnu.")
    table = client_import.read_table(path, has_header=True, auto_sheet=False)
    headers = table["headers"]
    mapping = _canonical_map(kind, headers)
    if not mapping:
        raise ValueError(
            "Aucune colonne reconnue. Téléchargez le modèle de ce type d'import "
            "et conservez ses entêtes.")
    records = []
    for row_number, values in enumerate(table["rows"], 2):
        if not any(str(value).strip() for value in values):
            continue
        record = {}
        for key, index in mapping.items():
            record[key] = values[index] if index < len(values) else ""
        record["_row"] = row_number
        records.append(record)
    return {
        "kind": kind,
        "headers": headers,
        "mapping": mapping,
        "records": records,
        "source": table.get("source", os.path.basename(path)),
        "notes": table.get("notes") or [],
        "sheet": table.get("sheet_name", ""),
    }


def read_clipboard(text, kind, delimiter=None):
    headers, rows, delimiter, notes = client_import.parse_text(
        text, delimiter=delimiter, has_header=True)
    mapping = _canonical_map(kind, headers)
    records = []
    for row_number, values in enumerate(rows, 2):
        if not any(str(value).strip() for value in values):
            continue
        record = {key: (values[index] if index < len(values) else "")
                  for key, index in mapping.items()}
        record["_row"] = row_number
        records.append(record)
    return {"kind": kind, "headers": headers, "mapping": mapping,
            "records": records, "source": "Presse-papiers", "notes": notes,
            "sheet": ""}


# ---------------------------------------------------------------------------
# analyse / ecriture
# ---------------------------------------------------------------------------
def _partner_id(dossier, value, kind="customer"):
    text = str(value or "").strip()
    if not text:
        return ""
    partner = dossier.partner(text)
    if partner and partner.get("kind") == kind:
        return partner.get("id")
    wanted = fold(text)
    for partner in dossier.partners:
        if partner.get("kind") != kind:
            continue
        if fold(partner.get("name")) == wanted:
            return partner.get("id")
    return ""


def _item_id(dossier, value):
    text = str(value or "").strip()
    if not text:
        return ""
    item = dossier.item(text)
    if item:
        return item.get("id")
    wanted = fold(text)
    for item in dossier.items:
        if fold(item.get("caption")) == wanted:
            return item.get("id")
    return ""


def _type_value(value):
    text = fold(value)
    if text in ("service", "prestation"):
        return 1
    if "nomenclature" in text or "ouvrage" in text:
        return 2
    return 0


def _split_people(value):
    text = str(value or "").strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"[;|,]", text) if part.strip()]


def _parse_items(dossier, value):
    """« ART001 x 2 @ 349; SRV001 x 1 » → lignes de rendez-vous."""
    rows = []
    for chunk in re.split(r"[;|]", str(value or "")):
        chunk = chunk.strip()
        if not chunk:
            continue
        code = chunk
        qty = 1.0
        price = None
        match = re.search(r"\s*(?:x|\*)\s*([0-9.,]+)", chunk, re.I)
        if match:
            qty = model.parse_number(match.group(1), 1)
            code = chunk[:match.start()].strip()
        match_price = re.search(r"@\s*([0-9.,]+)", chunk)
        if match_price:
            price = model.parse_number(match_price.group(1))
        item_id = _item_id(dossier, code)
        if not item_id:
            continue
        item = dossier.item(item_id) or {}
        rows.append({
            "item_id": item_id,
            "quantity": qty,
            "unit_price": (price if price is not None
                           else model.parse_number(item.get("sale_price_ht"))),
            "vat_rate": model.parse_number(item.get("vat_rate", 20)),
        })
    return rows


def preview(dossier, kind, records):
    """Contrôle les lignes sans rien écrire ; renvoie les lignes exploitables."""
    valid, errors, warnings = [], [], []
    for record in records:
        row = int(record.get("_row") or 0)
        try:
            if kind == "articles":
                code = str(record.get("id") or "").strip().upper()
                caption = str(record.get("caption") or "").strip()
                if not code:
                    code = _next_item_code(dossier)
                if not caption:
                    raise ValueError("libellé obligatoire")
                existing_item = dossier.item(code) or {}
                item_type = _type_value(record.get("type")) if str(
                    record.get("type") or "").strip() else int(
                        existing_item.get("type", 0) or 0)
                vat = (record.get("vat_rate") if str(
                    record.get("vat_rate") or "").strip()
                    else existing_item.get("vat_rate", 20))
                valid.append({
                    "id": code, "caption": caption,
                    "family": str(record.get("family")
                                  or existing_item.get("family") or "Divers").strip(),
                    "subfamily": str(record.get("subfamily")
                                     or existing_item.get("subfamily") or "").strip(),
                    "type": item_type,
                    "unit": str(record.get("unit") or existing_item.get("unit") or "U").strip(),
                    "unece": str(record.get("unece") or existing_item.get("unece")
                                 or "U").strip()[:3],
                    "purchase_price": (_number(record.get("purchase_price"))
                                       if str(record.get("purchase_price") or "").strip()
                                       else _number(existing_item.get("purchase_price"))),
                    "sale_price_ht": (_number(record.get("sale_price_ht"))
                                      if str(record.get("sale_price_ht") or "").strip()
                                      else _number(existing_item.get("sale_price_ht"))),
                    "vat_rate": _number(vat, 20),
                    "real_stock": (_number(record.get("real_stock"))
                                   if str(record.get("real_stock") or "").strip()
                                   else _number(existing_item.get("real_stock"))),
                    "min_stock": _number(record.get("min_stock")),
                    "reorder_level": _number(record.get("reorder_level")),
                    "manage_stock": (_bool(record.get("manage_stock"))
                                     if str(record.get("manage_stock") or "").strip()
                                     else bool(existing_item.get("manage_stock", item_type == 0))),
                    "allow_negative": (_bool(record.get("allow_negative"))
                                       if str(record.get("allow_negative") or "").strip()
                                       else bool(existing_item.get("allow_negative", False))),
                    "barcode": str(record.get("barcode") or
                                   existing_item.get("barcode") or "").strip(),
                    "stock_account": str(record.get("stock_account") or
                                         existing_item.get("stock_account") or "").strip(),
                    "stock_variation_account": str(
                        record.get("stock_variation_account") or
                        existing_item.get("stock_variation_account") or "").strip(),
                    "update": bool(existing_item),
                })
            elif kind == "suppliers":
                code = str(record.get("id") or "").strip().upper()
                name = str(record.get("name") or "").strip()
                if not code:
                    code = _next_supplier_code(dossier)
                if not name:
                    raise ValueError("nom obligatoire")
                existing_supplier = dossier.partner(code) or {}
                def keep(key, default=""):
                    text = str(record.get(key) or "").strip()
                    return text or existing_supplier.get(key) or default
                valid.append({
                    "id": code, "name": name, "kind": "supplier",
                    "siret": str(keep("siret")).strip(),
                    "vat_number": str(keep("vat_number")).strip(),
                    "address1": str(keep("address1")).strip(),
                    "address2": str(keep("address2")).strip(),
                    "zip": str(keep("zip")).strip(),
                    "city": str(keep("city")).strip(),
                    "country": str(keep("country", "France")).strip(),
                    "contact_name": str(keep("contact_name")).strip(),
                    "email": str(keep("email")).strip(),
                    "phone": str(keep("phone")).strip(),
                    "settlement_mode": str(keep("settlement_mode", "Virement")).strip(),
                    "account": str(keep("account", "401000")).strip(),
                    "subsidiary": str(keep("subsidiary")).strip(),
                    "update": bool(existing_supplier),
                })
            elif kind == "planning":
                date = _date(record.get("date"))
                if not date:
                    raise ValueError("date invalide")
                client_id = _partner_id(dossier, record.get("client"), "customer")
                if not client_id:
                    raise ValueError("client introuvable")
                items = _parse_items(dossier, record.get("items"))
                item_id = items[0]["item_id"] if items else str(
                    record.get("items") or "").strip()
                if not items and not dossier.item(item_id):
                    raise ValueError("article introuvable")
                equipment_id = ""
                equipment_text = str(record.get("equipment") or "").strip()
                if equipment_text:
                    equipment = dossier.equipment(equipment_text)
                    if equipment is None:
                        equipment = next(
                            (e for e in dossier.client_equipments(client_id, True)
                             if fold(e.get("serial")) == fold(equipment_text)
                             or fold(e.get("name")) == fold(equipment_text)), None)
                    equipment_id = (equipment or {}).get("id", "")
                    if not equipment_id:
                        warnings.append(f"ligne {row} : équipement « {equipment_text} » ignoré")
                valid.append({
                    "date": date,
                    "start": str(record.get("start") or "09:00").strip(),
                    "end": str(record.get("end") or "12:00").strip(),
                    "client_id": client_id,
                    "item_id": item_id,
                    "items": items or [{"item_id": item_id, "quantity": 1,
                                        "unit_price": model.parse_number(
                                            (dossier.item(item_id) or {}).get("sale_price_ht")),
                                        "vat_rate": model.parse_number(
                                            (dossier.item(item_id) or {}).get("vat_rate", 20))}],
                    "colleagues": _split_people(record.get("colleagues")),
                    "equipment_id": equipment_id,
                    "status": (str(record.get("status") or "À confirmer").strip()
                               if str(record.get("status") or "").strip()
                               in model.PLANNING_STATUSES else "À confirmer"),
                    "event_type": str(record.get("event_type") or "Intervention").strip(),
                    "mode": str(record.get("mode") or "Présentiel").strip(),
                    "location": str(record.get("location") or "").strip(),
                    "notes": str(record.get("notes") or "").strip(),
                    "vat_rate": _number(record.get("vat_rate"), 20),
                    "travel_billable": _bool(record.get("travel_billable")),
                    "travel_amount": _number(record.get("travel_amount")),
                    "update": False,
                })
            elif kind == "equipments":
                client_id = _partner_id(dossier, record.get("client"), "customer")
                if not client_id:
                    raise ValueError("client introuvable")
                name = str(record.get("name") or "").strip()
                if not name:
                    raise ValueError("nom de l'équipement obligatoire")
                valid.append({
                    "client_id": client_id, "name": name,
                    "category": str(record.get("category") or "").strip(),
                    "serial": str(record.get("serial") or "").strip(),
                    "site": str(record.get("site") or "").strip(),
                    "contract": str(record.get("contract") or "").strip(),
                    "contract_start": _date(record.get("contract_start")),
                    "contract_end": _date(record.get("contract_end")),
                    "warranty_end": _date(record.get("warranty_end")),
                    "notes": str(record.get("notes") or "").strip(),
                    "active": (True if str(record.get("active") or "").strip() == ""
                               else _bool(record.get("active"))),
                })
            elif kind == "opening_balance":
                account = str(record.get("account") or "").strip()
                if not account:
                    raise ValueError("compte obligatoire")
                valid.append({
                    "account": account,
                    "label": str(record.get("label") or "").strip(),
                    "debit": _number(record.get("debit")),
                    "credit": _number(record.get("credit")),
                    "analytic": str(record.get("analytic") or "").strip(),
                    "partner_id": str(record.get("partner_id") or "").strip(),
                    "date": _date(record.get("date")),
                })
            elif kind == "opening_commitments":
                nature = fold(record.get("kind"))
                kind_value = "supplier" if "fourn" in nature else "customer"
                partner_id = str(record.get("partner_id") or "").strip()
                if not dossier.partner(partner_id):
                    partner_id = _partner_id(dossier, partner_id, kind_value)
                amount = _number(record.get("amount"))
                due = _date(record.get("due_date")) or _date(record.get("date"))
                if not due:
                    raise ValueError("échéance invalide")
                if amount == 0:
                    raise ValueError("montant nul")
                valid.append({
                    "kind": kind_value, "partner_id": partner_id,
                    "number": str(record.get("number") or "").strip(),
                    "date": _date(record.get("date")),
                    "due_date": due, "amount": amount,
                    "remaining": (_number(record.get("remaining"))
                                  if str(record.get("remaining") or "").strip()
                                  else amount),
                    "account": str(record.get("account") or
                                   ("411000" if kind_value == "customer" else "401000")).strip(),
                })
        except (ValueError, TypeError) as exc:
            errors.append(f"Ligne {row} : {exc}.")
    return {"kind": kind, "valid": valid, "errors": errors,
            "warnings": warnings}


def apply_preview(dossier, kind, preview_data):
    rows = preview_data.get("valid") or []
    created = updated = skipped = 0
    errors = list(preview_data.get("errors") or [])
    if kind in ("articles", "suppliers"):
        for row in rows:
            existing = dossier.item(row["id"]) if kind == "articles" else dossier.partner(row["id"])
            payload = {key: value for key, value in row.items() if key != "update"}
            if kind == "articles":
                ok, message, _id = dossier.save_item(
                    payload, row["id"] if existing else None)
            else:
                # Client/prospect existant : ne jamais changer son type.
                if existing and existing.get("kind") != "supplier":
                    errors.append(f"{row['id']} : ce code appartient déjà à un client.")
                    skipped += 1
                    continue
                payload["is_prospect"] = False
                ok, message, _id = dossier.save_partner(
                    payload, partner_id=existing.get("id") if existing else None)
            if ok:
                updated += 1 if existing else 0
                created += 0 if existing else 1
            else:
                errors.append(f"{row['id']} : {message}")
                skipped += 1
    elif kind == "planning":
        for row in rows:
            for colleague in row.get("colleagues") or []:
                if colleague and not any(
                        fold(c.get("name")) == fold(colleague)
                        for c in dossier.active_colleagues()):
                    dossier.save_colleague({"name": colleague, "active": True})
            payload = dict(row)
            payload.pop("update", None)
            ok, message, _id = dossier.save_planning_slot(payload, force=True)
            if ok:
                created += 1
            else:
                errors.append(f"{row.get('date')} {row.get('start')} : {message}")
                skipped += 1
    elif kind == "equipments":
        for row in rows:
            ok, message, _id = dossier.save_equipment(row)
            if ok:
                created += 1
            else:
                errors.append(f"{row.get('name')} : {message}")
                skipped += 1
    elif kind == "opening_balance":
        result = dossier.save_opening_entries(rows, [], replace=True)
        created = result["balance"]
    elif kind == "opening_commitments":
        result = dossier.save_opening_entries([], rows, replace=False)
        created = result["commitments"]
        skipped = result["skipped"]
    dossier.save()
    return {"created": created, "updated": updated, "skipped": skipped,
            "errors": errors}


def _next_item_code(dossier):
    numbers = []
    for item in dossier.items:
        match = re.match(r"ART(\d+)$", str(item.get("id") or ""), re.I)
        if match:
            numbers.append(int(match.group(1)))
    return f"ART{(max(numbers) if numbers else 0) + 1:03d}"


def _next_supplier_code(dossier):
    numbers = []
    for partner in dossier.partners:
        match = re.match(r"FOU(\d+)$", str(partner.get("id") or ""), re.I)
        if match:
            numbers.append(int(match.group(1)))
    return f"FOU{(max(numbers) if numbers else 0) + 1:03d}"


# ---------------------------------------------------------------------------
# exports
# ---------------------------------------------------------------------------
def export_table(dossier, kind, rows=None):
    if kind == "articles":
        headers = KINDS["articles"]["headers"]
        data = []
        for item in (rows if rows is not None else dossier.active_items()):
            stock, variation = model.item_stock_accounts(dossier, item)
            data.append([
                item.get("id", ""), item.get("caption", ""),
                item.get("family", ""), item.get("subfamily", ""),
                {0: "Bien", 1: "Service", 2: "Nomenclature commerciale",
                 3: "Nomenclature de fabrication"}.get(int(item.get("type", 0) or 0), "Bien"),
                item.get("unit", ""), item.get("unece", ""),
                model.number_fr(item.get("purchase_price"), 2),
                model.number_fr(item.get("sale_price_ht"), 2),
                model.number_fr(item.get("vat_rate"), 1),
                model.number_fr(item.get("real_stock"), 2),
                model.number_fr(item.get("min_stock"), 2),
                model.number_fr(item.get("reorder_level"), 2),
                "oui" if item.get("manage_stock") else "non",
                "oui" if item.get("allow_negative") else "non",
                item.get("barcode", ""), stock, variation,
            ])
        return headers, data, KINDS["articles"]["sheet"]
    if kind == "suppliers":
        headers = KINDS["suppliers"]["headers"]
        data = []
        for partner in (rows if rows is not None else dossier.suppliers(True)):
            data.append([
                partner.get("id", ""), partner.get("name", ""),
                partner.get("siret", ""), partner.get("vat_number", ""),
                partner.get("address1", ""), partner.get("address2", ""),
                partner.get("zip", ""), partner.get("city", ""),
                partner.get("country", ""),
                partner.get("contact_name", ""), partner.get("email", ""),
                partner.get("phone", ""), partner.get("settlement_mode", ""),
                partner.get("account", ""), partner.get("subsidiary", ""),
            ])
        return headers, data, KINDS["suppliers"]["sheet"]
    if kind == "planning":
        headers = KINDS["planning"]["headers"]
        data = []
        for slot in rows if rows is not None else dossier.planning_slots:
            items = dossier.planning_items_for(slot)
            item_text = "; ".join(
                f"{row.get('item_id')}" + (f" x {model.number_fr(row.get('quantity'), 2)}"
                                           if row.get("quantity") else "")
                + (f" @ {model.number_fr(row.get('unit_price'), 2)}"
                   if row.get("unit_price") is not None else "")
                for row in items)
            equipment = dossier.equipment(slot.get("equipment_id")) or {}
            data.append([
                model.fr_date(slot.get("date")), slot.get("start", ""),
                slot.get("end", ""), slot.get("client_id", ""),
                slot.get("status", ""), slot.get("event_type", ""),
                slot.get("mode", ""), slot.get("location", ""),
                "; ".join(dossier.planning_colleagues_for(slot)),
                item_text, model.number_fr(slot.get("vat_rate", 20), 1),
                equipment.get("id", ""),
                "oui" if slot.get("travel_billable") else "non",
                model.number_fr(slot.get("travel_amount"), 2),
                slot.get("notes", ""),
            ])
        return headers, data, KINDS["planning"]["sheet"]
    if kind == "equipments":
        headers = KINDS["equipments"]["headers"]
        data = []
        for equipment in (rows if rows is not None else dossier.data.get("equipments", [])):
            data.append([
                equipment.get("client_id", ""), equipment.get("name", ""),
                equipment.get("category", ""), equipment.get("serial", ""),
                equipment.get("site", ""), equipment.get("contract", ""),
                model.fr_date(equipment.get("contract_start")),
                model.fr_date(equipment.get("contract_end")),
                model.fr_date(equipment.get("warranty_end")),
                equipment.get("notes", ""),
                "oui" if equipment.get("active", True) else "non",
            ])
        return headers, data, KINDS["equipments"]["sheet"]
    if kind == "opening_balance":
        headers = KINDS["opening_balance"]["headers"]
        data = [[row.get("account", ""), row.get("label", ""),
                 model.number_fr(row.get("debit"), 2),
                 model.number_fr(row.get("credit"), 2),
                 row.get("analytic", ""), row.get("partner_id", ""),
                 model.fr_date(row.get("date"))]
                for row in (rows if rows is not None else dossier.opening_balance_rows())]
        return headers, data, KINDS["opening_balance"]["sheet"]
    if kind == "opening_commitments":
        headers = KINDS["opening_commitments"]["headers"]
        data = []
        for row in (rows if rows is not None else dossier.opening_commitment_rows()):
            data.append([
                "Client" if row.get("kind") == "customer" else "Fournisseur",
                row.get("partner_id", ""), row.get("number", ""),
                model.fr_date(row.get("date")), model.fr_date(row.get("due_date")),
                model.number_fr(row.get("amount"), 2),
                model.number_fr(row.get("remaining"), 2),
                row.get("account", "")])
        return headers, data, KINDS["opening_commitments"]["sheet"]
    raise ValueError("Type d'export inconnu.")


def write_export(path, dossier, kind, rows=None):
    headers, data, sheet = export_table(dossier, kind, rows=rows)
    path = os.path.abspath(os.path.expanduser(str(path or "")))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if os.path.splitext(path)[1].lower() in (".xlsx", ".xlsm"):
        xlsx.write_table(path, headers, data, name=sheet, title="")
    else:
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";", quotechar='"',
                                quoting=csv.QUOTE_MINIMAL)
            writer.writerow(headers)
            writer.writerows(data)
    return path, len(data)
