# -*- coding: utf-8 -*-
"""Gestion Plus - acces navigateur et conteneur.

Le meme dossier JSON que l'application de bureau est servi par une petite
interface web, sans dependance Python supplementaire et sans SQL Server.
Le serveur n'ecoute que l'adresse demandee (127.0.0.1 par defaut) et peut etre
protege par un mot de passe (HTTP Basic) pour un usage dans Docker.

Commandes :
    python webapp.py
    python webapp.py --host 0.0.0.0 --port 8765 --password secret
    python webapp.py --self-test resultat.json
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import hmac
import ipaddress
import io
import json
import mimetypes
import os
import posixpath
import re
import shutil
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import model
import suite_plus
import xlsx
import client_import
import assistant as assistant_api


ROOT = os.path.dirname(os.path.abspath(__file__))
WEB_ROOT = os.path.join(ROOT, "web")
APP_TITLE = "Gestion Plus"
MAX_BODY = 4 * 1024 * 1024


# ---------------------------------------------------------------------------
# utilitaires
# ---------------------------------------------------------------------------
def _clean(value):
    """Rend une valeur JSON-safe (pas de NaN, dates en texte)."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return 0.0
        return value
    return value


def _json_bytes(payload):
    return json.dumps(_clean(payload), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _status_text(state):
    return {0: "Actif", 1: "En sommeil", 2: "Bloqu\u00e9"}.get(int(state or 0), "Actif")


def _type_options():
    return {
        "sale": [{"value": k, "label": v} for k, v in model.SALE_TYPES.items()],
        "purchase": [{"value": k, "label": v} for k, v in model.PURCHASE_TYPES.items()],
    }


def _vat_rates(dossier):
    rates = (dossier.settings.get("vat") or {}).get("rates")
    if not isinstance(rates, list) or not rates:
        rates = list(model.VAT_RATES)
    out = []
    for rate in rates:
        try:
            value = float(rate)
        except (TypeError, ValueError):
            continue
        if value not in out:
            out.append(value)
    return out


def _payment_terms(dossier):
    values = list(model.PAYMENT_TERMS) if hasattr(model, "PAYMENT_TERMS") else []
    if not values:
        values = ["Comptant", "30 jours \u00e0 r\u00e9ception", "30 jours fin de mois",
                  "45 jours", "60 jours", "Sur \u00e9ch\u00e9ance"]
    configured = dossier.configured_payment_terms()
    values.extend(configured)
    # Un délai saisi sur une fiche tiers (25, 40 jours…) doit rester
    # sélectionnable dans le navigateur.
    for partner in getattr(dossier, "partners", []) or []:
        raw = (partner or {}).get("payment_term")
        term = raw if raw in configured else model.normalise_payment_term(raw)
        if term and term not in values:
            values.append(term)
    for doc in getattr(dossier, "documents", []) or []:
        raw = (doc or {}).get("payment_term")
        term = raw if raw in configured else model.normalise_payment_term(raw)
        if term and term not in values:
            values.append(term)
    return values


def _settlement_modes(dossier):
    values = dossier.choice_values("payment_modes")
    if not values:
        values = list(getattr(model, "PAYMENT_MODES", []) or [])
    return values


def _option_lists(dossier):
    """Toutes les listes proposées, avec leurs valeurs et leur usage.

    Le navigateur les affiche dans « Paramètres > Options & listes » et s'en
    sert pour remplir les sélecteurs des fiches, comme l'application de bureau.
    """
    rows = []
    for name, spec in model.CHOICE_LIST_SPECS.items():
        values = dossier.choice_list(name)
        if spec.get("units"):
            formatted = [{
                "value": str(unit.get("code", "")),
                "label": str(unit.get("label", "")),
                "used": dossier.choice_usage(name, str(unit.get("code", ""))),
            } for unit in values if isinstance(unit, dict)]
        else:
            formatted = [{
                "value": str(value),
                "label": str(value),
                "used": dossier.choice_usage(name, str(value)),
            } for value in values if not isinstance(value, dict)]
        group = next(({"key": key, "label": label, "subtitle": subtitle}
                      for key, label, subtitle in model.CHOICE_LIST_GROUPS
                      if key == spec.get("group")), {})
        rows.append({
            "name": name,
            "label": spec.get("label", name),
            "description": spec.get("description", ""),
            "usage": spec.get("usage", ""),
            "group": group,
            "units": bool(spec.get("units")),
            "modified": dossier.choice_list_modified(name),
            "values": formatted,
        })
    return rows


def _find_dossier_path(explicit=None):
    if explicit:
        return os.path.abspath(os.path.expanduser(explicit))
    env = os.environ.get("COMPTA_PLUS_DOSSIER") or os.environ.get("GESTION_PLUS_DOSSIER")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    try:
        known = model.known_dossiers()
        default = next((k for k in known if k.get("is_default") and k.get("path")), None)
        if default and os.path.isfile(default["path"]):
            return default["path"]
    except Exception:
        pass
    return model.data_path()


def load_dossier(explicit=None, demo=False):
    path = _find_dossier_path(explicit)
    if demo:
        dossier = model.Dossier(demo=True)
        dossier.demo = True
        return dossier
    if not os.path.isfile(path):
        try:
            # Un premier lancement ne doit pas mélanger de fausses fiches avec
            # les vraies données de la personne : on ouvre un dossier vierge.
            dossier = model.Dossier.create_blank(path, company={"name": "Mon dossier"})
            return dossier
        except Exception:
            pass
    dossier = model.Dossier(path=path, demo=False, autosave=True)
    try:
        model.register_dossier(path, company=dossier.company.get("name", ""), action="open")
    except Exception:
        pass
    return dossier


def _partner_row(dossier, p):
    state = int(p.get("active_state", 0) or 0)
    balance = (dossier.partner_current_amount(p["id"])
               if p.get("kind") == "customer" else 0.0)
    return {
        "id": p.get("id", ""),
        "name": p.get("name", ""),
        "kind": p.get("kind", "customer"),
        "is_prospect": bool(p.get("is_prospect")),
        "is_private_individual": model.is_private_individual(p),
        "customer_typology": int(model.parse_number(p.get("customer_typology"), 0)),
        "legal_form": p.get("legal_form", ""),
        "civility": p.get("civility", ""),
        "active_state": state,
        "status": _status_text(state),
        "archived": bool(p.get("archived")),
        "email": p.get("email", ""),
        "phone": p.get("phone", ""),
        "mobile": p.get("mobile", ""),
        "contact": p.get("contact", ""),
        "address1": p.get("address1", ""),
        "address2": p.get("address2", ""),
        "zip": p.get("zip", ""),
        "city": p.get("city", ""),
        "country": p.get("country", "France"),
        "siret": p.get("siret", ""),
        "siren": p.get("siren", ""),
        "vat_number": p.get("vat_number", ""),
        "naf": p.get("naf", ""),
        "family": p.get("family", ""),
        "family_id": p.get("family_id", ""),
        "discount": model.parse_number(p.get("discount")),
        "financial_discount": model.parse_number(p.get("financial_discount")),
        "settlement_mode": p.get("settlement_mode", "Virement"),
        "payment_term": p.get("payment_term", ""),
        "payment_day": model.normalise_payment_day(p.get("payment_day")),
        "colleague": p.get("colleague", ""),
        "price_list": p.get("price_list", "Tarif g\u00e9n\u00e9ral"),
        "allowed_amount": model.parse_number(p.get("allowed_amount")),
        "initial_amount": model.parse_number(p.get("initial_amount")),
        "check_exceed_commitment_date": model.as_bool(p.get("check_exceed_commitment_date")),
        "due_commitments_x_days": model.clamp_due_commitments_x_days(
            p.get("due_commitments_x_days")),
        "balance": balance,
        "exceed": dossier.partner_exceed_amount(p["id"]) if p.get("kind") == "customer" else 0.0,
        "account": p.get("account", ""),
        "subsidiary": p.get("subsidiary", ""),
        "notes": p.get("notes", ""),
        "attachments": len(p.get("attachments") or []),
        # Liaison optionnelle article ↔ client : le navigateur affiche et
        # modifie la même liste que le bureau.
        "linked_items": dossier.partner_linked_items(p["id"]),
    }


ITEM_TYPE_LABELS = {0: "Bien", 1: "Service", 2: "Nomenclature commerciale",
                    3: "Nomenclature de fabrication"}


def _item_row(dossier, it):
    stock_value = dossier.stock_value(it) if it.get("manage_stock") else 0.0
    return {
        "id": it.get("id", ""),
        "caption": it.get("caption", ""),
        "type": int(it.get("type", 0) or 0),
        "type_label": ITEM_TYPE_LABELS.get(int(it.get("type", 0) or 0), "Bien"),
        "usage": model.item_usage(it),
        "usage_label": model.ITEM_USAGES[model.item_usage(it)],
        "usage_short": model.ITEM_USAGE_SHORT[model.item_usage(it)],
        "family": it.get("family", ""),
        "subfamily": it.get("subfamily", ""),
        "description": it.get("description", ""),
        "unit": it.get("unit", "U"),
        "unece": it.get("unece", ""),
        "purchase_price": model.parse_number(it.get("purchase_price")),
        "sale_price_ht": model.parse_number(it.get("sale_price_ht")),
        "vat_rate": model.parse_number(it.get("vat_rate"), 20),
        "vat_accounts_by_rate": it.get("vat_accounts_by_rate") or {},
        "sale_price_ttc": model.round2(
            model.parse_number(it.get("sale_price_ht"))
            * (1 + model.parse_number(it.get("vat_rate"), 20) / 100)),
        "manage_stock": bool(it.get("manage_stock", True)),
        "allow_negative": bool(it.get("allow_negative")),
        "storehouse": it.get("storehouse", ""),
        "location": it.get("location", ""),
        "real_stock": model.parse_number(it.get("real_stock")),
        "virtual_stock": model.parse_number(it.get("virtual_stock")),
        "reserved_stock": model.parse_number(it.get("reserved_stock")),
        "min_stock": model.parse_number(it.get("min_stock")),
        "reorder_level": model.parse_number(it.get("reorder_level")),
        "pump": model.parse_number(it.get("pump")),
        "barcode": it.get("barcode", ""),
        "ecotax": model.parse_number(it.get("ecotax")),
        "ecotax_deee": model.parse_number(it.get("ecotax_deee")),
        "stock_value": stock_value,
        "low_stock": bool(it.get("manage_stock")
                          and model.parse_number(it.get("real_stock"))
                          <= model.parse_number(it.get("reorder_level"))),
        "archived": bool(it.get("archived")),
        "active_state": int(it.get("active_state", 0) or 0),
        "linked_customers": [
            {"id": row["partner"].get("id", ""),
             "name": row["partner"].get("name", ""),
             "reference": row["link"].get("reference", ""),
             "price": row["link"].get("price"),
             "discount": row["link"].get("discount", 0)}
            for row in dossier.item_linked_customers(it.get("id"))
        ] if it.get("id") else [],
    }


def _doc_summary(dossier, doc):
    totals = dossier.document_total(doc)
    validated = bool(doc.get("validation_state"))
    state = "Valid\u00e9e" if validated else "Brouillon"
    if doc.get("credited"):
        state = "Cr\u00e9dit\u00e9e"
    elif doc.get("invoiced"):
        state = "Factur\u00e9e"
    elif doc.get("transfer_sealed"):
        state = "Transf\u00e9r\u00e9e"
    return {
        "id": doc.get("id", ""),
        "flow": doc.get("flow", "sale"),
        "type": int(doc.get("type", 0) or 0),
        "type_label": model.doc_type_label(doc.get("type")),
        "number": doc.get("number") or "Brouillon",
        "date": doc.get("date", ""),
        "due_date": doc.get("due_date", ""),
        "partner_id": doc.get("partner_id", ""),
        "partner_name": doc.get("partner_name", ""),
        "total_ht": model.parse_number(totals.get("amount_ht")),
        "vat": model.parse_number(totals.get("vat")),
        "total_ttc": model.parse_number(totals.get("amount_ttc")),
        "net_to_pay": model.parse_number(totals.get("net_to_pay")),
        "margin": model.parse_number(totals.get("margin")),
        "validated": validated,
        "state": state,
        "sealed": bool(doc.get("sealed") or doc.get("transfer_sealed")),
        "rfe_status": dossier.rfe_label(doc.get("rfe_status", 0)),
        "payment_mode": doc.get("payment_mode", ""),
        "remaining_to_deliver": model.parse_number(doc.get("remaining_to_deliver")),
        "attach_cgv": bool(doc.get("attach_cgv")),
    }


def _doc_detail(dossier, doc):
    totals = dossier.document_total(doc)
    partner = dossier.partner(doc.get("partner_id")) or {}
    lines = []
    for line in doc.get("lines", []):
        lines.append({
            "id": line.get("id", ""),
            "item_id": line.get("item_id", ""),
            "caption": line.get("caption", ""),
            "description": line.get("description", ""),
            "planning_dates": _planning_dates(line),
            "qty": model.parse_number(line.get("qty")),
            "unit": line.get("unit", "U"),
            "pu_ht": model.parse_number(line.get("pu_ht")),
            "discount": model.parse_number(line.get("discount")),
            "customer_reference": line.get("customer_reference", ""),
            "vat_rate": model.parse_number(line.get("vat_rate"), 20),
            "vat_profile_snapshot": line.get("vat_profile_snapshot") or {},
            "amount_ht": model.parse_number(line.get("amount_ht")),
            "purchase_nature": model.line_purchase_nature(line),
            "purchase_account": model.line_purchase_account(
                line, dossier.item(line.get("item_id"))),
            "exclude_footer": bool(line.get("exclude_footer")),
            "exclude_finance": bool(line.get("exclude_finance")),
            "delivered_qty": model.parse_number(line.get("delivered_qty")),
            "invoiced_qty": model.parse_number(line.get("invoiced_qty")),
        })
    vat_breakdown = []
    for group in (totals.get("vat_groups") or totals.get("vat_breakdown") or []):
        vat_breakdown.append({
            "rate": model.parse_number(group.get("rate")),
            "base_before_discount": model.parse_number(group.get("base_before_discount")),
            "footer_discount": model.parse_number(group.get("footer_discount")),
            "financial_discount": model.parse_number(group.get("financial_discount")),
            "base": model.parse_number(group.get("base")),
            "amount": model.parse_number(group.get("vat")),
            "ttc": model.parse_number(group.get("ttc")),
        })
    return {
        "document": _doc_summary(dossier, doc),
        "vat_regime": doc.get("vat_regime") or model.VAT_REGIME_DEFAULT,
        "due_date_mode": dossier.commercial_due_mode(doc),
        "payment_received_date": doc.get("payment_received_date", ""),
        "partner": _partner_row(dossier, partner) if partner else None,
        "date": doc.get("date", ""),
        "due_date": doc.get("due_date", ""),
        "delivery_date": doc.get("delivery_date", ""),
        "validity_date": doc.get("validity_date", ""),
        "validity_days": model.quote_validity_days(doc),
        "payment_term": doc.get("payment_term", ""),
        "payment_mode": doc.get("payment_mode", ""),
        "reference": doc.get("reference", ""),
        "notes": doc.get("notes", ""),
        "buyer_reference": doc.get("buyer_reference", ""),
        "service_code": doc.get("service_code", ""),
        "operation_category": doc.get("operation_category", ""),
        "discount_rate": model.parse_number(doc.get("discount_rate")),
        "financial_discount_rate": model.parse_number(doc.get("financial_discount_rate")),
        "shipping_ht": model.parse_number(doc.get("shipping_ht")),
        "shipping_vat_rate": model.parse_number(doc.get("shipping_vat_rate"), 20),
        "ecotax_ht": model.parse_number(doc.get("ecotax_ht")),
        "deposit_amount": model.parse_number(doc.get("deposit_amount")),
        "origin_number": doc.get("origin_number", ""),
        "lines": lines,
        "totals": {
            "base_before_discount": model.parse_number(totals.get("base_before_discount")),
            "line_discount_total": model.parse_number(totals.get("line_discount_total")),
            "line_discount_count": int(totals.get("line_discount_count") or 0),
            "total_discount": model.parse_number(totals.get("total_discount")),
            "amount_ht": model.parse_number(totals.get("amount_ht")),
            "vat": model.parse_number(totals.get("vat")),
            "amount_ttc": model.parse_number(totals.get("amount_ttc")),
            "discount": model.parse_number(totals.get("discount")),
            "footer_discount": model.parse_number(totals.get("footer_discount")),
            "financial_discount": model.parse_number(totals.get("financial_discount")),
            "net_commercial": model.parse_number(totals.get("net_commercial")),
            "net_financier": model.parse_number(totals.get("net_financier")),
            "accessories_ht": model.parse_number(totals.get("accessories_ht")),
            "net_to_pay": model.parse_number(totals.get("net_to_pay")),
            "margin": model.parse_number(totals.get("margin")),
            "ecotax": model.parse_number(totals.get("ecotax")),
            "deposit": model.parse_number(totals.get("deposit")),
            "breakdown": [dict(row) for row in (totals.get("breakdown") or [])],
            "vat_breakdown": vat_breakdown,
        },
        "targets": [{"value": t, "label": model.doc_type_label(t)}
                    for t in model.transform_targets(doc, dossier)],
        "can_edit": not (doc.get("sealed") or doc.get("transfer_sealed") or doc.get("validation_state")),
        "can_validate": not doc.get("validation_state"),
        "can_revalidate": bool(doc.get("validation_state")),
        "can_devalidate": bool(doc.get("validation_state") or doc.get("sealed")
                              or doc.get("transfer_sealed")),
        "devalidation_reason": doc.get("devalidation_reason", ""),
        "devalidation_history": (doc.get("devalidation_history") or [])[-4:],
        "can_deliver": int(doc.get("type", 0) or 0) in (4, 21) and not doc.get("transfer_sealed"),
        "can_credit": int(doc.get("type", 0) or 0) in (2, 7, 10) and not doc.get("credited"),
        "history": (doc.get("history") or [])[-12:],
        "validation_history": (doc.get("validation_history") or [])[-6:],
    }


def _commitment_row(dossier, c):
    due = model.parse_date(c.get("due_date"), model.today())
    late = max(0, (model.today() - due).days) if due else 0
    return {
        "id": c.get("id", ""),
        "doc_id": c.get("doc_id", ""),
        "doc_number": c.get("doc_number", c.get("number", "")),
        "partner_id": c.get("partner_id", ""),
        "partner_name": c.get("partner_name", ""),
        "kind": c.get("kind", "customer"),
        "due_date": c.get("due_date", ""),
        "amount": model.parse_number(c.get("amount")),
        "paid": model.parse_number(c.get("paid")),
        "remaining": model.parse_number(c.get("remaining")),
        "mode": c.get("mode", ""),
        "remittance_mode": c.get("remittance_mode", ""),
        "days_late": late,
        "is_late": late > 0 and model.parse_number(c.get("remaining")) > 0,
        "open": model.parse_number(c.get("remaining")) > 0,
    }


def _lookups(dossier):
    customers, suppliers = [], []
    for p in dossier.partners:
        if p.get("archived"):
            continue
        row = {"value": p.get("id", ""), "label": f"{p.get('id','')} \u2014 {p.get('name','')}",
               "balance": dossier.partner_current_amount(p.get("id"))
               if p.get("kind") == "customer" else 0.0,
               "blocked": int(p.get("active_state", 0) or 0) == 2}
        if p.get("kind") == "customer":
            customers.append(row)
        else:
            suppliers.append(row)
    items = []
    for it in dossier.items:
        if it.get("archived"):
            continue
        items.append({
            "value": it.get("id", ""),
            "label": f"{it.get('id','')} \u2014 {it.get('caption','')}",
            "caption": it.get("caption", ""),
            "price": model.parse_number(it.get("sale_price_ht")),
            "purchase_price": model.parse_number(it.get("purchase_price")),
            "vat_rate": model.parse_number(it.get("vat_rate"), 20),
            "vat_accounts_by_rate": it.get("vat_accounts_by_rate") or {},
            "unit": it.get("unit", "U"),
            "real_stock": model.parse_number(it.get("real_stock")),
            "type": int(it.get("type", 0) or 0),
            "usage": model.item_usage(it),
            "usage_label": model.ITEM_USAGES[model.item_usage(it)],
        })
    return {
        "solution_projects": [{"value": project["section"], "label": project["nom"]}
                              for project in dossier.data.get("solution_projects", {}).values()
                              if dossier.analytical_section(project.get("section"))],
        "customers": sorted(customers, key=lambda x: x["label"]),
        "suppliers": sorted(suppliers, key=lambda x: x["label"]),
        "items": sorted(items, key=lambda x: x["label"]),
        # Articles liés par client : le navigateur s'en sert pour ordonner et
        # préremplir les lignes de pièce sans restreindre le catalogue.
        "linked_items": {
            p.get("id", ""): [
                {"item_id": row.get("item_id", ""),
                 "reference": row.get("reference", ""),
                 "price": row.get("price"),
                 "discount": row.get("discount", 0)}
                for row in dossier.partner_linked_items(p.get("id"))
            ]
            for p in dossier.partners
            if p.get("kind") == "customer" and not p.get("archived")
        },
        "vat_rates": _vat_rates(dossier),
        "vat_regimes": model.VAT_REGIMES,
        "vat_regime_formation": model.VAT_REGIME_FORMATION,
        "payment_terms": _payment_terms(dossier),
        "payment_modes": _settlement_modes(dossier),
        "remittance_modes": dossier.choice_values("remittance_modes"),
        "legal_forms": dossier.choice_values("legal_forms"),
        "price_lists": dossier.choice_values("price_lists"),
        "civilities": dossier.choice_values("contact_civilities"),
        "contact_functions": dossier.choice_values("contact_functions"),
        "planning_event_types": dossier.choice_values("planning_event_types"),
        "planning_modes": dossier.choice_values("planning_modes"),
        "storehouses": dossier.choice_values("storehouses"),
        "stock_destinations": dossier.choice_values("stock_destinations"),
        "colleague_roles": dossier.choice_values("colleague_roles"),
        "colleague_teams": dossier.choice_values("colleague_teams"),
        "units": [{"value": unit.get("code", ""), "label": unit.get("label", "")}
                  for unit in dossier.unit_choices()],
        "option_lists": _option_lists(dossier),
        "item_usages": [{"value": key, "label": label}
                        for key, label in model.ITEM_USAGES.items()],
        "colleagues": [{"value": c.get("id", ""),
                        "label": c.get("name", ""),
                        "role": c.get("role", ""),
                        "team": c.get("team", "")}
                       for c in dossier.active_colleagues()],
        "types": _type_options(),
        "family_names": sorted({p.get("family", "") for p in dossier.partners
                                if p.get("family")}),
        "item_families": sorted({it.get("family", "") for it in dossier.items
                                 if it.get("family")}),
        "documents": [{"value": d.get("id", ""),
                       "label": f"{d.get('number') or 'Brouillon'} \u2014 "
                                f"{model.doc_type_label(d.get('type'))} \u2014 "
                                f"{d.get('partner_name','')}"}
                      for d in sorted(dossier.documents,
                                      key=lambda x: x.get("date", ""), reverse=True)[:300]],
    }


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def api_bootstrap(dossier):
    settings = dossier.settings or {}
    company = dossier.company or {}
    data = {
        "app": APP_TITLE,
        "company": {
            "name": company.get("name", ""),
            "legal_form": company.get("legal_form", ""),
            "civility": company.get("civility", ""),
            "siren": company.get("siren", ""),
            "siret": company.get("siret", ""),
            "vat_number": company.get("vat_number", ""),
            "city": company.get("city", ""),
            "zip": company.get("zip", ""),
            "address1": company.get("address1", ""),
            "phone": company.get("phone", ""),
            "email": company.get("email", ""),
            "website": company.get("website", ""),
            "iban": company.get("iban", ""),
            "bic": company.get("bic", ""),
            "bank": company.get("bank", ""),
            "country": company.get("country", "FR"),
            "address2": company.get("address2", ""),
            "naf": company.get("naf", ""),
            "ape": company.get("ape", ""),
            "rcs": company.get("rcs", ""),
            "capital": company.get("capital", ""),
            "manager": company.get("manager", ""),
            "nda": company.get("nda", ""),
            "nova": company.get("nova", ""),
            "doc_header_text": company.get("doc_header_text", ""),
            "doc_footer_text": company.get("doc_footer_text", ""),
        },
        "exercise": {
            "start": settings.get("exercise_start", ""),
            "end": settings.get("exercise_end", ""),
            "year": dossier.exercise_year(),
        },
        "kpis": dossier.kpis(),
        "top_clients": [{"id": row["partner"].get("id", ""),
                         "name": row["partner"].get("name", ""),
                         "value": row["value"]} for row in dossier.top_clients(5)],
        "top_items": [{"id": row["item"].get("id", ""),
                       "caption": row["item"].get("caption", ""),
                       "value": row["value"]} for row in dossier.top_items(5)],
        "dashboard": {
            "quotes": [_doc_summary(dossier, d) for d in dossier.dashboard_lists()["quotes"]],
            "orders": [_doc_summary(dossier, d) for d in dossier.dashboard_lists()["orders"]],
            "bls": [_doc_summary(dossier, d) for d in dossier.dashboard_lists()["bls"]],
            "late": [_commitment_row(dossier, c) for c in dossier.dashboard_lists()["late"]],
            "low": [_item_row(dossier, it) for it in dossier.dashboard_lists()["low"]],
        },
        "counts": {
            "clients": sum(1 for p in dossier.partners
                           if p.get("kind") == "customer" and not p.get("archived")),
            "suppliers": sum(1 for p in dossier.partners
                             if p.get("kind") == "supplier" and not p.get("archived")),
            "items": sum(1 for it in dossier.items if not it.get("archived")),
            "documents": len(dossier.documents),
            "open_commitments": len(dossier.open_commitments("customer")),
            "late_commitments": len(dossier.open_commitments("customer", late_only=True)),
        },
        "lookups": _lookups(dossier),
        "settings": {
            "display": settings.get("display", {}),
            "vat_payment_mode": (settings.get("vat") or {}).get("payment_mode", "D\u00e9bits"),
            "currency": "EUR",
        },
        "dossier_path": dossier.path,
        "today": model.today().isoformat(),
    }
    return data


def api_suite(dossier):
    """État complet de la Suite Plus pour le navigateur."""
    code = dossier.suite_code()
    # La carte du dossier courant est la première chose qu'un autre logiciel
    # lit pour retrouver le code commun. Elle est idempotente et sans effet
    # pour un dossier de démonstration.
    try:
        dossier.ensure_suite_marker()
    except OSError:
        pass
    rows = dossier.suite_link_rows()
    return {
        "ok": True,
        "code": code,
        "company": dossier.company.get("name", ""),
        "dossier_path": dossier.path,
        "marker_path": suite_plus.marker_path(dossier.path),
        "softwares": dossier.suite_software_options(),
        "links": rows,
        "counts": {
            "links": len(rows),
            "linked": sum(1 for row in rows if row["status"] == "linked"),
            "missing": sum(1 for row in rows if row["status"] == "missing"),
            "partners": len(dossier.partners),
        },
    }


def api_partners(dossier, query):
    kind = query.get("kind") or "customer"
    show_archived = query.get("archived", "0") in ("1", "true", "oui")
    only_prospects = query.get("prospects", "0") in ("1", "true", "oui")
    q = (query.get("q") or "").strip().lower()
    rows = []
    for p in dossier.partners:
        if p.get("kind") != kind:
            continue
        if p.get("archived") and not show_archived:
            continue
        if only_prospects and not p.get("is_prospect"):
            continue
        row = _partner_row(dossier, p)
        if q and q not in (row["id"] + " " + row["name"] + " " + row["city"]
                           + " " + row["email"] + " " + row["siret"]).lower():
            continue
        rows.append(row)
    rows.sort(key=lambda r: (r["name"] or "").lower())
    return {"kind": kind, "partners": rows, "count": len(rows)}


def api_items(dossier, query):
    show_archived = query.get("archived", "0") in ("1", "true", "oui")
    q = (query.get("q") or "").strip().lower()
    family = (query.get("family") or "").strip()
    rows = []
    for it in dossier.items:
        if (it.get("archived") or int(it.get("active_state", 0) or 0) != 0) \
                and not show_archived:
            continue
        if family and it.get("family") != family:
            continue
        row = _item_row(dossier, it)
        if q and q not in (row["id"] + " " + row["caption"] + " " + row["family"]
                           + " " + row["barcode"]).lower():
            continue
        rows.append(row)
    rows.sort(key=lambda r: (r["caption"] or "").lower())
    return {"items": rows, "count": len(rows)}


def api_documents(dossier, query):
    flow = (query.get("flow") or "").strip()
    types = query.get("types") or ""
    wanted = {int(x) for x in types.split(",") if x.strip().isdigit()}
    q = (query.get("q") or "").strip().lower()
    rows = []
    for d in dossier.documents:
        if flow and d.get("flow") != flow:
            continue
        if wanted and int(d.get("type", 0) or 0) not in wanted:
            continue
        row = _doc_summary(dossier, d)
        if q and q not in (row["number"] + " " + row["partner_name"] + " "
                           + row["type_label"]).lower():
            continue
        rows.append(row)
    rows.sort(key=lambda r: (r["date"], r["id"]), reverse=True)
    return {"documents": rows, "count": len(rows)}


def api_document(dossier, doc_id):
    doc = dossier.doc(doc_id)
    if not doc:
        return None, "Document introuvable."
    return _doc_detail(dossier, doc), None


def _planning_dates(line):
    dates = line.get("planning_dates")
    if isinstance(dates, str):
        return [dates] if dates else []
    return list(dates or [])


def _line_description(payload):
    value = payload.get("description")
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 16000:
        raise ValueError("Le détail de la ligne doit contenir au plus 16 000 caractères.")
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def api_create_document(dossier, payload):
    try:
        typ = int(payload.get("type") or 0)
    except (TypeError, ValueError):
        typ = 0
    if typ not in model.ALL_TYPES:
        return None, "Type de document inconnu."
    flow = "purchase" if typ >= 20 else "sale"
    partner_id = str(payload.get("partner_id") or "").strip()
    partner = dossier.partner(partner_id)
    if not partner:
        return None, "S\u00e9lectionnez un tiers."
    if flow == "sale" and partner.get("kind") != "customer":
        return None, "Le tiers s\u00e9lectionn\u00e9 n'est pas un client."
    if flow == "purchase" and partner.get("kind") != "supplier":
        return None, "Le tiers s\u00e9lectionn\u00e9 n'est pas un fournisseur."
    if int(partner.get("active_state", 0) or 0) == 2 and flow == "sale":
        return None, "Ce tiers est bloqu\u00e9 : la vente est interdite."
    section = str(payload.get("section_projet") or "")
    if section and not any(p.get("section") == section for p in dossier.data.get("solution_projects", {}).values()):
        return None, "Projet analytique introuvable."
    if section and not dossier.analytical_section(section):
        return None, "Section analytique du projet introuvable."
    lines = [raw for raw in payload.get("lines") or [] if isinstance(raw, dict)]
    try:
        descriptions = [_line_description(raw) for raw in lines]
    except ValueError as exc:
        return None, str(exc)
    day = model.parse_date(payload.get("date")) if payload.get("date") else model.today()
    if not day:
        return None, "Renseignez une date de pièce valide."
    schedule={k:payload[k] for k in ("due_date","due_date_mode","payment_term","payment_received_date","validity_days") if k in payload}
    try:
        dates=dossier.commercial_dates(dict(type=typ,partner_id=partner["id"],date=day.isoformat()),
                                      schedule,creating=True)
    except ValueError as exc:
        return None,str(exc)
    doc_id = dossier.new_document(typ, partner["id"], date=day, save=False)
    doc = dossier.doc(doc_id)
    if section:
        doc["analytical_section_id"] = section
    doc["attach_cgv"] = bool(model.cgv_settings(dossier).get("attach_by_default"))
    for raw, description in zip(lines, descriptions):
        item_id = str(raw.get("item_id") or "").strip()
        caption = str(raw.get("caption") or "").strip()
        if not item_id and not caption:
            continue
        qty = model.parse_number(raw.get("qty"), 1.0)
        pu = raw.get("pu_ht")
        pu = None if pu in (None, "") else model.parse_number(pu)
        disc = (None if raw.get("discount") in (None, "")
                else model.parse_number(raw.get("discount")))
        vat = raw.get("vat_rate")
        vat = None if vat in (None, "") else model.parse_number(vat)
        line = dossier.add_line_to_doc(doc_id, item_id=item_id, qty=qty, pu=pu,
                                       discount=disc, vat=vat, caption=caption or None,
                                       save=False, description=description)
        if line is not None and flow == "purchase":
            nature = str(raw.get("purchase_nature") or "").strip()
            if nature in model.PURCHASE_LINE_NATURES:
                line["purchase_nature"] = nature
                line["purchase_account"] = model.PURCHASE_NATURE_ACCOUNTS.get(nature, "")
    for key in ("notes", "reference", "buyer_reference", "service_code",
                "operation_category", "payment_mode", "payment_term"):
        if payload.get(key) not in (None, ""):
            doc[key] = str(payload.get(key))
    for key in ("discount_rate", "financial_discount_rate", "shipping_ht",
                "shipping_vat_rate", "ecotax_ht"):
        if payload.get(key) not in (None, ""):
            doc[key] = model.parse_number(payload.get(key))
    doc.update(dates)
    dossier.recalc(doc)
    dossier.save()
    _attach_document_pdf(dossier, doc)
    return _doc_detail(dossier, doc), None


def api_update_document(dossier, doc_id, payload):
    doc = dossier.doc(doc_id)
    if not doc:
        return None, "Document introuvable."
    if doc.get("sealed") or doc.get("transfer_sealed") or doc.get("validation_state"):
        # Une pièce scellée reste figée, sauf pour la seule option d'impression
        # « Joindre les CGV », qui ne change ni ses lignes ni ses montants.
        extra = set(payload) - {"attach_cgv"}
        if extra:
            return None, "Cette pi\u00e8ce est scell\u00e9e : son contenu ne peut plus \u00eatre modifi\u00e9."
        doc["attach_cgv"] = bool(payload.get("attach_cgv"))
        dossier.save()
        return _doc_detail(dossier, doc), None
    allowed = {"date", "due_date", "due_date_mode", "payment_received_date", "validity_days",
               "delivery_date", "payment_mode", "payment_term", "reference",
               "notes", "buyer_reference", "service_code", "operation_category",
               "discount_rate", "financial_discount_rate", "shipping_ht",
               "shipping_vat_rate", "ecotax_ht", "attach_cgv", "vat_regime"}
    if "vat_regime" in payload:
        regime = payload.get("vat_regime")
        if regime not in model.VAT_REGIMES or (regime == model.VAT_REGIME_FORMATION and doc.get("flow") != "sale"):
            return None, "Choisissez un régime de TVA compatible avec cette pièce."
    old_regime = doc.get("vat_regime")
    values = {}
    for key, value in payload.items():
        if key not in allowed:
            continue
        if key in ("date", "due_date"):
            values[key] = str(value or "")
        elif key == "delivery_date":
            parsed_delivery = model.parse_date(value)
            values[key] = parsed_delivery.isoformat() if parsed_delivery else ""
        elif key == "attach_cgv":
            values[key] = bool(value)
        elif key in ("discount_rate", "financial_discount_rate", "shipping_ht",
                     "shipping_vat_rate", "ecotax_ht"):
            values[key] = model.parse_number(value)
        else:
            values[key] = str(value)
    ok, message = dossier.save_document(doc_id, values)
    if not ok:
        return None, message
    if doc.get("vat_regime") != old_regime:
        _attach_document_pdf(dossier, doc)
    return _doc_detail(dossier, doc), None


def api_refresh_document(dossier, doc_id):
    """Bouton navigateur « Mettre à jour depuis les fiches »."""
    ok, message = dossier.refresh_document_from_records(doc_id, force_prices=True)
    if not ok:
        return None, message
    detail, error = api_document(dossier, doc_id)
    if error:
        return None, error
    return {"ok": True, "message": message, "data": detail}, None


def api_add_line(dossier, doc_id, payload):
    doc = dossier.doc(doc_id)
    if not doc:
        return None, "Document introuvable."
    if doc.get("sealed") or doc.get("transfer_sealed") or doc.get("validation_state"):
        return None, "Cette pi\u00e8ce est scell\u00e9e."
    try:
        description = _line_description(payload)
    except ValueError as exc:
        return None, str(exc)
    item_id = str(payload.get("item_id") or "").strip()
    caption = str(payload.get("caption") or "").strip()
    if not item_id and not caption:
        return None, "Choisissez un article ou saisissez un libell\u00e9."
    if item_id:
        item = dossier.item(item_id)
        if item and not model.item_allowed_in_flow(item, doc.get("flow")):
            usage = model.item_usage(item)
            if usage == "none":
                reason = "n'est s\u00e9lectionnable ni dans les achats ni dans les ventes"
            else:
                reason = ("est r\u00e9serv\u00e9 aux ventes" if usage == "sale"
                          else "est r\u00e9serv\u00e9 aux achats")
            return None, (f"L'article {item.get('id', '')} \u2014 "
                          f"{item.get('caption', '')} {reason} : il ne peut pas \u00eatre "
                          "ajout\u00e9 \u00e0 cette pi\u00e8ce.")
    qty = model.parse_number(payload.get("qty"), 1.0)
    pu = payload.get("pu_ht")
    pu = None if pu in (None, "") else model.parse_number(pu)
    disc = (None if payload.get("discount") in (None, "")
            else model.parse_number(payload.get("discount")))
    vat = payload.get("vat_rate")
    vat = None if vat in (None, "") else model.parse_number(vat)
    dossier.add_line_to_doc(doc_id, item_id=item_id, qty=qty, pu=pu,
                            discount=disc, vat=vat, caption=caption or None,
                            description=description)
    return _doc_detail(dossier, doc), None


def api_update_line(dossier, doc_id, line_id, payload):
    doc = dossier.doc(doc_id)
    if not doc:
        return None, "Document introuvable."
    if doc.get("sealed") or doc.get("transfer_sealed") or doc.get("validation_state"):
        return None, "Seules les lignes d’une pièce en brouillon peuvent être modifiées."
    line = next((row for row in doc.get("lines", []) if row["id"] == line_id), None)
    if line is None:
        return None, "Ligne introuvable."
    values = {}
    if "description" in payload:
        try:
            values["description"] = _line_description(payload) or ""
        except ValueError as exc:
            return None, str(exc)
    if "planning_date" in payload:
        change = payload["planning_date"]
        if not isinstance(change, dict):
            return None, "Date de session invalide."
        index, new_label = change.get("index"), change.get("value")
        dates = _planning_dates(line)
        if type(index) is not int or not 0 <= index < len(dates) or change.get("previous") != dates[index]:
            return None, "La date d’origine a changé. Rechargez la facture."
        if not isinstance(new_label, str) or not new_label.strip() or len(new_label) > 160 or len(new_label.splitlines()) != 1:
            return None, "Vérifiez la date et les horaires affichés."
        dates[index] = new_label.strip()
        values["planning_dates"] = dates
    for key in ("qty", "pu_ht", "discount", "vat_rate"):
        if key in payload:
            values[key] = model.parse_number(payload.get(key))
    if "caption" in payload:
        values["caption"] = str(payload.get("caption") or "")
    for key in ("exclude_footer", "exclude_finance"):
        if key in payload:
            values[key] = bool(payload.get(key))
    if payload.get("reprendre_imputation_tva") is True:
        values["reprendre_imputation_tva"]=True
    if "purchase_nature" in payload:
        nature = str(payload.get("purchase_nature") or "").strip()
        values["purchase_nature"] = nature if nature in model.PURCHASE_LINE_NATURES else ""
        values["purchase_account"] = model.PURCHASE_NATURE_ACCOUNTS.get(
            values["purchase_nature"], "")
    if values and values.keys() <= {"description", "planning_dates"}:
        line.update(values)
        dossier.save()
    else:
        dossier.update_line(doc_id, line_id, values)
    return _doc_detail(dossier, doc), None


def api_remove_line(dossier, doc_id, line_id):
    doc = dossier.doc(doc_id)
    if not doc:
        return None, "Document introuvable."
    dossier.remove_line(doc_id, line_id)
    return _doc_detail(dossier, doc), None


def _document_pdf(dossier, doc):
    import doc_design

    epure = getattr(dossier, "commercial_pdf_epure", False)
    logo = None
    settings = dossier.settings
    if epure and (settings.get("documents") or {}).get("show_logo", True):
        template = model.document_template(doc, settings)
        if template["show_logo"]:
            stored = dossier.company.get("logo_data")
            logo = (doc_design.logo_from_bytes(base64.b64decode(stored["content"])) if stored
                    else doc_design.load_logo_image(dossier.company.get("logo_path")))
    pages = doc_design.build_document_pages(dossier, doc, dossier.recalc(doc), epure=epure, logo=logo)
    return doc_design.pages_to_pdf(pages, logo)


def _attach_document_pdf(dossier, doc):
    """Référence la pièce dans les documents joints du tiers (comme le bureau)."""
    partner = dossier.partner((doc or {}).get("partner_id"))
    if not partner:
        return None
    try:
        pdf = _document_pdf(dossier, doc)
    except Exception:
        return None
    existing = next(
        (a for a in dossier.partner_attachments(partner["id"])
         if a.get("doc_id") == doc.get("id")
         and a.get("note") == "PDF de la pièce"), None)
    folder = dossier.partner_attachments_folder(partner["id"])
    os.makedirs(folder, exist_ok=True)
    if existing:
        path = dossier.partner_attachment_path(partner["id"], existing)
        try:
            with open(path, "wb") as handle:
                handle.write(pdf)
            existing["size"] = os.path.getsize(path)
            existing["sha256"] = dossier._file_digest(path)
            existing["doc_number"] = str(doc.get("number") or "")
            existing["name"] = "%s.pdf" % (doc.get("number") or "document")
            dossier.save()
            return existing
        except OSError:
            return None
    fd, temp_path = tempfile.mkstemp(suffix=".pdf", prefix="compta-pj-")
    os.close(fd)
    try:
        with open(temp_path, "wb") as handle:
            handle.write(pdf)
        added = dossier.attach_partner_files(
            partner["id"], [temp_path], doc=doc, note="PDF de la pièce")
        return added[0] if added else None
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass


def api_validate(dossier, doc_id):
    ok, message, code = dossier.validate_document(doc_id)
    if ok:
        _attach_document_pdf(dossier, dossier.doc(doc_id))
    detail, _ = api_document(dossier, doc_id)
    return {"ok": bool(ok), "message": message, "code": code, "detail": detail}, None


def api_devalidate(dossier, doc_id, payload):
    """Devalidation exceptionnelle : motif obligatoire + code developpeur.

    Cette route n'est appelee qu'apres l'avertissement de suppression affiche
    par le navigateur ; le modele refuse un code errone, un motif vide, une
    piece liee ou une piece deja reglee.
    """
    ok, message = dossier.devalidate_document(
        doc_id, str(payload.get("reason") or ""), str(payload.get("code") or ""))
    if not ok:
        return None, message
    detail, _ = api_document(dossier, doc_id)
    return {"ok": True, "message": message, "detail": detail}, None


def api_transform(dossier, doc_id, payload):
    target = payload.get("target_type")
    try:
        target = int(target) if target not in (None, "") else None
    except (TypeError, ValueError):
        target = None
    new_id, message = dossier.transform_document(doc_id, target_type=target)
    if not new_id:
        return None, message
    detail, _ = api_document(dossier, new_id)
    return {"ok": True, "message": message, "detail": detail}, None


def api_deliver(dossier, doc_id, payload):
    quantities = payload.get("quantities")
    if quantities and not isinstance(quantities, dict):
        return None, "Quantit\u00e9s de livraison invalides."
    new_id, message = dossier.deliver_order(doc_id, quantities=quantities)
    if not new_id:
        return None, message
    detail, _ = api_document(dossier, new_id)
    return {"ok": True, "message": message, "detail": detail}, None


def api_commitments(dossier, query):
    kind = query.get("kind") or "customer"
    status = (query.get("status") or "open").strip()
    if status == "all":
        rows = dossier.all_commitments(kind)
    else:
        rows = dossier.open_commitments(kind, late_only=(status == "late"))
    return {"kind": kind, "status": status,
            "commitments": [_commitment_row(dossier, c) for c in rows]}


def api_record_payment(dossier, payload):
    ids = payload.get("commitment_ids") or []
    if isinstance(ids, str):
        ids = [ids]
    ids = [str(x) for x in ids if x]
    if not ids:
        return None, "S\u00e9lectionnez au moins une \u00e9ch\u00e9ance."
    amount = model.parse_number(payload.get("amount"))
    if amount <= 0:
        return None, "Le montant doit \u00eatre sup\u00e9rieur \u00e0 z\u00e9ro."
    mode = str(payload.get("mode") or "Virement")
    date = model.parse_date(payload.get("date"), model.today())
    reference = str(payload.get("reference") or "")
    ok, message = dossier.record_payment(ids, amount, mode=mode, date=date,
                                         reference=reference)
    return ({"ok": True, "message": message} if ok else None), (None if ok else message)


def api_stock(dossier):
    items = [_item_row(dossier, it) for it in dossier.items
             if int(it.get("type", 0) or 0) == 0 and not it.get("archived")]
    items.sort(key=lambda r: (r["caption"] or "").lower())
    movements = []
    for movement in (dossier.data.get("stock_movements") or [])[:120]:
        movements.append({
            "date": movement.get("date", ""),
            "document": movement.get("document", ""),
            "item_id": movement.get("item_id", ""),
            "caption": movement.get("caption", ""),
            "qty": model.parse_number(movement.get("qty")),
            "type": model.MOVEMENT_TYPES.get(int(movement.get("movement_type", 0) or 0),
                                             "R\u00e9el"),
            "source": model.STOCK_MOVEMENT_SOURCE_LABELS.get(
                movement.get("source", ""), movement.get("source", "")),
            "storehouse": movement.get("storehouse", ""),
        })
    return {"items": items, "movements": movements,
            "inventories": [{
                "number": inv.get("number", ""), "date": inv.get("date", ""),
                "kind": inv.get("kind", ""), "changed": inv.get("changed", 0),
                "value": model.parse_number(inv.get("value")),
            } for inv in (dossier.inventories or [])[:12]]}


def api_save_inventory(dossier, payload):
    lines = payload.get("lines") or []
    if not isinstance(lines, list) or not lines:
        return None, "Aucune ligne d'inventaire."
    clean = []
    for line in lines:
        if not isinstance(line, dict):
            continue
        item_id = str(line.get("item_id") or "")
        if not dossier.item(item_id):
            continue
        clean.append({"item_id": item_id,
                      "new_qty": model.parse_number(line.get("new_qty")),
                      "unit_price": model.parse_number(line.get("unit_price"))})
    if not clean:
        return None, "Aucun article valide dans l'inventaire."
    record, changed = dossier.save_inventory(
        clean, date=model.parse_date(payload.get("date"), model.today()),
        storehouse=str(payload.get("storehouse") or "D\u00e9p\u00f4t principal"),
        transfer=bool(payload.get("transfer")),
        kind=str(payload.get("kind") or "P\u00e9riodique"))
    return {"ok": True, "record": record, "changed": changed}, None


def _colleague_row(dossier, colleague):
    usage = dossier.colleague_usage(colleague)
    return {
        "id": colleague.get("id", ""),
        "name": colleague.get("name", ""),
        "role": colleague.get("role", ""),
        "team": colleague.get("team", ""),
        "email": colleague.get("email", ""),
        "phone": colleague.get("phone", "") or colleague.get("mobile", ""),
        "mobile": colleague.get("mobile", ""),
        "active": bool(colleague.get("active", True)),
        "notes": colleague.get("notes", ""),
        "usage": usage,
    }


def api_colleagues(dossier):
    rows = [_colleague_row(dossier, colleague) for colleague in dossier.colleagues]
    rows.sort(key=lambda row: row["name"].casefold())
    return {"ok": True, "data": {"colleagues": rows,
                                 "roles": dossier.choice_values("colleague_roles"),
                                 "teams": dossier.choice_values("colleague_teams")}}, None


def api_save_colleague(dossier, payload):
    ok, message, colleague_id = dossier.save_colleague(payload,
                                                       payload.get("colleague_id"))
    if not ok:
        return None, message
    colleague = dossier.colleague(colleague_id)
    return {"ok": True, "message": message, "id": colleague_id,
            "colleague": _colleague_row(dossier, colleague)}, None


def api_save_partner(dossier, payload):
    partner_id = payload.get("partner_id") or None
    data = {k: v for k, v in payload.items() if k not in ("partner_id",)}
    ok, message, new_id = dossier.save_partner(data, partner_id=partner_id)
    if not ok:
        return None, message
    return {"ok": True, "message": message, "id": new_id,
            "partner": _partner_row(dossier, dossier.partner(new_id))}, None


def api_delete_partners(dossier, payload):
    """Supprime plusieurs tiers cochés ; les fiches utilisées sont archivées."""
    if not payload.get("confirmed"):
        return None, "Confirmez la suppression des fiches sélectionnées."
    ids = payload.get("ids")
    if not isinstance(ids, list) or not ids:
        return None, "Sélectionnez au moins une fiche."
    if len(ids) > 500:
        return None, "Supprimez au plus 500 fiches à la fois."
    report = dossier.delete_partners(ids)
    message = (f"{report.get('deleted', 0)} fiche(s) supprimée(s) · "
               f"{report.get('archived', 0)} archivée(s) car utilisée(s)")
    if report.get("missing"):
        message += f" · {report['missing']} introuvable(s)"
    return {"ok": True, "message": message + ".", "result": report}, None


MAX_IMPORT_FILE = 12 * 1024 * 1024


def _read_partner_import_source(payload):
    """Lit un collage ou un vrai fichier Excel/CSV envoyé par le navigateur.

    Le fichier est écrit dans un dossier temporaire privé, lu avec le même
    lecteur que l'application de bureau (choix automatique de la feuille
    « Clients »), puis supprimé par l'appelant.
    """
    file_b64 = str(payload.get("file_b64") or "")
    has_header = payload.get("has_header", True) not in (False, "0", "false", 0)
    if file_b64:
        filename = os.path.basename(str(payload.get("filename") or "clients.xlsx"))
        extension = os.path.splitext(filename)[1].lower()
        if extension not in (".xlsx", ".xlsm", ".csv", ".tsv", ".txt"):
            raise ValueError("Formats acceptés : .xlsx, .xlsm, .csv, .tsv ou .txt.")
        try:
            raw = base64.b64decode(file_b64.split(",", 1)[-1], validate=True)
        except Exception:
            raise ValueError("Le fichier envoyé n'est pas lisible.")
        if len(raw) > MAX_IMPORT_FILE:
            raise ValueError("Le fichier dépasse 12 Mo.")
        fd, path = tempfile.mkstemp(suffix=extension, prefix="compta-import-")
        os.close(fd)
        try:
            with open(path, "wb") as handle:
                handle.write(raw)
            table = client_import.read_table(
                path, has_header=has_header, auto_sheet=True)
            notes = list(table.get("notes") or [])
            if table.get("sheet_name"):
                notes.append("Feuille lue : « %s »." % table["sheet_name"])
            return (table.get("headers") or [], table.get("rows") or [],
                    "fichier", notes, path)
        except Exception:
            try:
                os.remove(path)
            except OSError:
                pass
            raise
    text = str(payload.get("text") or "")
    if not text.strip():
        raise ValueError("Choisissez un fichier Excel/CSV ou collez vos lignes.")
    headers, rows, delimiter, notes = client_import.parse_text(
        text, has_header=has_header)
    if not rows:
        raise ValueError("Aucune ligne lisible dans le texte collé.")
    return headers, rows, delimiter, notes, None


def _partner_import_mapping(payload, headers):
    mapping = payload.get("mapping")
    if isinstance(mapping, dict):
        return {int(key): str(value) for key, value in mapping.items()
                if str(value) in client_import.FIELD_KEYS}
    return client_import.guess_mapping(headers)


def _partner_import_options(payload):
    return {
        "policy": payload.get("policy") or "update",
        "prospects": bool(payload.get("prospects")),
        "private_individual": bool(payload.get("private_individual")),
    }


def api_import_partners_preview(dossier, payload):
    """Aperçu d'un import de clients collé ou choisi dans un fichier."""
    try:
        headers, rows, delimiter, notes, temp_path = _read_partner_import_source(payload)
    except ValueError as exc:
        return None, str(exc)
    try:
        mapping = _partner_import_mapping(payload, headers)
        options = _partner_import_options(payload)
        preview = client_import.build_preview(dossier, headers, rows, mapping,
                                              options)
        entries = []
        for entry in preview.get("entries") or []:
            entries.append({
                "row": entry.get("row"), "name": entry.get("name"),
                "code": entry.get("code"), "action": entry.get("action"),
                "duplicate_kind": entry.get("duplicate_kind") or "",
                "duplicates": entry.get("duplicates") or [],
                "warnings": entry.get("warnings") or [],
                "errors": entry.get("errors") or [],
            })
        return {
            "ok": True,
            "headers": headers,
            "delimiter": delimiter,
            "mapping": {str(key): value for key, value in mapping.items()},
            "sample": rows[:5],
            "notes": notes,
            "summary": preview.get("summary") or {},
            "warnings": preview.get("warnings") or [],
            "entries": entries,
            "fields": [{"key": key, "label": client_import.FIELD_LABELS[key]}
                       for key in client_import.FIELD_KEYS],
            "policies": [{"key": key, "label": client_import.DUPLICATE_LABELS[key]}
                         for key in client_import.DUPLICATE_POLICIES],
            "fatal": preview.get("fatal") or "",
        }, None
    finally:
        if temp_path:
            try:
                os.remove(temp_path)
            except OSError:
                pass


def api_import_partners_apply(dossier, payload):
    """Importe les clients après accord explicite de la personne."""
    if not payload.get("confirmed"):
        return None, "Cochez l'avertissement avant d'importer les fiches."
    try:
        headers, rows, _delimiter, _notes, temp_path = _read_partner_import_source(payload)
    except ValueError as exc:
        return None, str(exc)
    try:
        mapping = _partner_import_mapping(payload, headers)
        options = _partner_import_options(payload)
        preview = client_import.build_preview(dossier, headers, rows, mapping,
                                              options)
        if preview.get("fatal"):
            return None, "La correspondance des colonnes est incomplète."
        result = client_import.apply_preview(dossier, preview)
        result["message"] = (f"{result.get('created', 0)} fiche(s) créée(s), "
                             f"{result.get('updated', 0)} mise(s) à jour, "
                             f"{result.get('failed', 0)} échec(s).")
        return {"ok": True, "result": result}, None
    finally:
        if temp_path:
            try:
                os.remove(temp_path)
            except OSError:
                pass


def api_save_item(dossier, payload):
    item_id = payload.get("item_id") or None
    data = {k: v for k, v in payload.items() if k not in ("item_id",)}
    ok, message, new_id = dossier.save_item(data, item_id=item_id)
    if not ok:
        return None, message
    return {"ok": True, "message": message, "id": new_id,
            "item": _item_row(dossier, dossier.item(new_id))}, None


def api_item_status(dossier, payload):
    """Statut de plusieurs articles en une fois (sélection multiple)."""
    ids = payload.get("ids") or []
    if isinstance(ids, str):
        ids = [part for part in ids.split(",") if part]
    state = int(payload.get("active_state", 0) or 0)
    changed = 0
    for item_id in ids:
        item = dossier.item(str(item_id))
        if not item:
            continue
        item["active_state"] = state
        item["updated"] = model.today().isoformat()
        changed += 1
    if changed:
        dossier.log("Statut d'articles modifié",
                    f"{changed} article(s) depuis le navigateur")
        dossier.save()
    return {"ok": True, "changed": changed, "active_state": state}, None


def api_purge_items(dossier, payload):
    """Purge EBP des articles : suppression (1) ou mise en sommeil (2)."""
    def flag(value, default):
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("1", "true", "oui", "yes", "on"):
            return True
        if text in ("0", "false", "non", "no", "off", ""):
            return False
        return default

    report = dossier.purge_items(
        mode=payload.get("mode", model.ITEM_PURGE_SLEEP),
        include_goods=flag(payload.get("include_goods"), True),
        include_services=flag(payload.get("include_services"), True),
        include_nomenclatures=flag(payload.get("include_nomenclatures"), True),
        include_active=flag(payload.get("include_active"), True),
        include_sleeping=flag(payload.get("include_sleeping"), True),
        exclude_item_without_stock=flag(payload.get("exclude_item_without_stock"), False),
        family=payload.get("family") or None,
        supplier_id=payload.get("supplier_id") or None,
        vat_rate=payload.get("vat_rate"),
        created_from=payload.get("created_from") or None,
        created_to=payload.get("created_to") or None,
        show_unsold_items=flag(payload.get("show_unsold_items"), False),
        date_from=payload.get("date_from") or None,
        date_to=payload.get("date_to") or None,
        item_ids=payload.get("item_ids") or None,
        dry_run=flag(payload.get("dry_run"), False))
    if not report.get("ok"):
        return None, report.get("error") or "Purge impossible."
    return {"ok": True, "report": report}, None


def api_search(dossier, query):
    q = (query.get("q") or "").strip().lower()
    if len(q) < 2:
        return {"query": q, "partners": [], "items": [], "documents": []}
    partners = [r for r in (_partner_row(dossier, p) for p in dossier.partners)
                if q in (r["id"] + " " + r["name"] + " " + r["city"]).lower()][:12]
    items = [r for r in (_item_row(dossier, it) for it in dossier.items)
             if q in (r["id"] + " " + r["caption"]).lower()][:12]
    documents = [r for r in (_doc_summary(dossier, d) for d in dossier.documents)
                 if q in (r["number"] + " " + r["partner_name"]).lower()][:12]
    return {"query": q, "partners": partners, "items": items, "documents": documents}


def api_cgv(dossier):
    cgv = model.cgv_settings(dossier)
    return {
        "title": cgv.get("title") or "Conditions générales de vente",
        "text": cgv.get("text") or model.CGV_DEFAULT_TEXT,
        "rendered": model.cgv_text(dossier),
        "version": cgv.get("version", 1),
        "updated": cgv.get("updated", ""),
        "attach_by_default": bool(cgv.get("attach_by_default")),
    }


def api_save_cgv(dossier, payload):
    text = str(payload.get("text") or "").strip()
    if not text:
        return None, "Le texte des CGV est vide."
    cgv = model.save_cgv(
        dossier, text,
        title=str(payload.get("title") or "").strip() or None,
        attach_by_default=bool(payload.get("attach_by_default")))
    return {"ok": True, "message": "CGV enregistrées.", "cgv": api_cgv(dossier)}, None


def api_save_company(dossier, payload):
    company = dict(dossier.company)
    allowed = ("name", "legal_form", "civility", "siret", "vat_number", "naf", "address1",
               "address2", "zip", "city", "country", "phone", "email", "website",
               "iban", "bic", "bank", "capital", "manager", "rcs", "ape",
               "nda", "nova", "doc_header_text", "doc_footer_text")
    for key in allowed:
        if key in payload:
            company[key] = str(payload.get(key) or "").strip()
    siret = re.sub(r"\s", "", company.get("siret", ""))
    if siret and not re.fullmatch(r"[0-9]+",siret):
        return None, "Le SIRET doit contenir uniquement des chiffres et des espaces."
    if siret and not model.education_enabled(dossier):
        # Même règle pays qu'au bureau : FR 14 chiffres, ES 9, autres pays
        # non contrôlés (Utils.CheckSiret 0x06000038).
        problem = model.siret_problem(siret, company)
        if problem:
            return None, problem
    siren = re.sub(r"\s", "",str(payload.get("siren") or "")) if "siren" in payload else ""
    if siren and not re.fullmatch(r"[0-9]{9}",siren):
        return None, "Le SIREN doit comporter 9 chiffres."
    if siren and siret and str(company.get("country","FR")).upper()=="FR" and siren != siret[:9]:
        return None, "Le SIREN doit correspondre aux neuf premiers chiffres du SIRET."
    company["siret"] = siret
    company["siren"] = siret[:9] if len(siret) >= 9 else (siren if "siren" in payload else company.get("siren",""))
    if model.legal_form_without_rcs(company.get("legal_form")):
        company["rcs"] = ""
    dossier.settings["company"] = company
    dossier.log("Param\u00e8tres soci\u00e9t\u00e9 modifi\u00e9s", "Depuis l'interface navigateur")
    dossier.save()
    return {"ok": True, "company": api_bootstrap(dossier)["company"]}, None


def api_save_display(dossier, payload):
    display = dossier.settings.setdefault("display", {})
    bounds = {"amount_decimals": (0, 3), "price_decimals": (0, 5),
              "quantity_decimals": (0, 5)}
    for key, (low, high) in bounds.items():
        if key in payload:
            try:
                value = int(payload[key])
            except (TypeError, ValueError):
                continue
            display[key] = max(low, min(high, value))
    model.apply_display_settings(dossier.settings)
    dossier.save()
    return {"ok": True, "display": display}, None


def api_option_action(dossier, name, payload):
    """Ajoute, renomme, déplace, retire ou rétablit une option."""
    if name not in model.CHOICE_LIST_SPECS:
        return None, "Cette liste d'options n'existe pas."
    action = str(payload.get("action") or "add").strip().lower()
    if action == "add":
        if model.CHOICE_LIST_SPECS[name].get("units"):
            ok, message = dossier.add_unit(payload.get("code", ""),
                                           payload.get("label", ""))
        else:
            ok, message = dossier.add_choice(name, payload.get("value", ""))
    elif action == "rename":
        if model.CHOICE_LIST_SPECS[name].get("units"):
            old = str(payload.get("value") or payload.get("code") or "")
            ok, message = dossier.rename_unit(
                old, payload.get("code", ""), payload.get("label", ""))
        else:
            ok, message = dossier.rename_choice(
                name, payload.get("value", ""), payload.get("new", ""))
    elif action == "delete":
        value = str(payload.get("value") or payload.get("code") or "")
        ok, message = (dossier.delete_unit(value)
                       if model.CHOICE_LIST_SPECS[name].get("units")
                       else dossier.delete_choice(name, value))
    elif action == "move":
        ok, message = dossier.move_choice(
            name, payload.get("value", ""), int(payload.get("direction") or 0))
    elif action == "reset":
        ok, message = (dossier.reset_units()
                       if model.CHOICE_LIST_SPECS[name].get("units")
                       else dossier.reset_choice_list(name))
    else:
        return None, "Action inconnue."
    if not ok:
        return None, message
    return {"ok": True, "message": message, "lists": _option_lists(dossier)}, None


def api_export_csv(dossier, query):
    table = (query.get("table") or "partners").strip()
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    if table == "partners":
        writer.writerow(["Code", "Type", "Nom", "Statut", "SIRET", "TVA", "Ville",
                         "Email", "T\u00e9l\u00e9phone", "Encours", "Compte"])
        for p in dossier.partners:
            row = _partner_row(dossier, p)
            writer.writerow([row["id"], "Client" if row["kind"] == "customer" else "Fournisseur",
                             row["name"], row["status"], row["siret"], row["vat_number"],
                             row["city"], row["email"], row["phone"],
                             model.number_fr(row["balance"]), row["account"]])
    elif table == "items":
        writer.writerow(["Code", "Libell\u00e9", "Type", "S\u00e9lection", "Famille", "Unit\u00e9",
                         "PA HT", "PV HT", "TVA", "Stock r\u00e9el", "PUMP",
                         "Seuil", "Code-barres"])
        for it in dossier.items:
            row = _item_row(dossier, it)
            writer.writerow([row["id"], row["caption"], row["type_label"],
                             row["usage_label"], row["family"],
                             row["unit"], model.number_fr(row["purchase_price"]),
                             model.number_fr(row["sale_price_ht"]),
                             model.number_fr(row["vat_rate"]),
                             model.number_fr(row["real_stock"]),
                             model.number_fr(row["pump"]),
                             model.number_fr(row["reorder_level"]), row["barcode"]])
    elif table == "documents":
        writer.writerow(["Type", "Num\u00e9ro", "Date", "Tiers", "HT", "TVA", "TTC",
                         "\u00c9tat", "Statut RFE"])
        for d in dossier.documents:
            row = _doc_summary(dossier, d)
            writer.writerow([row["type_label"], row["number"], row["date"],
                             row["partner_name"], model.number_fr(row["total_ht"]),
                             model.number_fr(row["vat"]), model.number_fr(row["total_ttc"]),
                             row["state"], row["rfe_status"]])
    elif table == "commitments":
        writer.writerow(["Type", "\u00c9ch\u00e9ance", "Document", "Tiers", "Montant",
                         "R\u00e9gl\u00e9", "Restant", "Retard (jours)"])
        for c in dossier.all_commitments():
            row = _commitment_row(dossier, c)
            writer.writerow([row["kind"], row["due_date"], row["doc_number"],
                             row["partner_name"], model.number_fr(row["amount"]),
                             model.number_fr(row["paid"]), model.number_fr(row["remaining"]),
                             row["days_late"]])
    else:
        return None, "Table inconnue."
    return out.getvalue().encode("utf-8-sig"), None


def api_export_xlsx(dossier, query):
    """Exporte une liste vers un vrai classeur Excel (.xlsx).

    Les montants, quantités, dates et pourcentages restent numériques pour
    que les totaux et les filtres fonctionnent dans Excel, LibreOffice Calc
    et les suites compatibles. Aucun paquet Python supplémentaire n'est
    nécessaire : app/xlsx.py écrit le classeur avec la bibliothèque standard.
    """
    table = (query.get("table") or "partners").strip()
    if table == "all":
        # Toutes les bases du dossier, avec une feuille par table.
        import gridcraft as gc
        fd, temp_path = tempfile.mkstemp(suffix=".xlsx", prefix="compta-")
        os.close(fd)
        try:
            gc.export_database(temp_path, dossier)
            with open(temp_path, "rb") as fh:
                body = fh.read()
        finally:
            try:
                os.remove(temp_path)
            except OSError:
                pass
        return body, "bases-gestion-plus"
    headers = []
    rows = []
    name = "Export"
    if table == "customers":
        # Même colonnes que la base « Clients » du Tableur : le fichier peut
        # être réimporté tel quel (Code, Nom, Ville, Remise, Encours…).
        import gridcraft as gc
        data = gc.dataset("customers", dossier)
        name = "Clients"
        headers = [column[0] for column in data["columns"]]
        rows = [list(row) for row in data["rows"]]
    elif table == "partners":
        name = "Tiers"
        headers = ["Code", "Type", "Nom", "Statut", "SIRET", "TVA", "Ville",
                   "Email", "Téléphone", "Encours", "Compte"]
        for p in dossier.partners:
            row = _partner_row(dossier, p)
            rows.append([row["id"],
                         "Client" if row["kind"] == "customer" else "Fournisseur",
                         row["name"], row["status"], row["siret"], row["vat_number"],
                         row["city"], row["email"], row["phone"],
                         row["balance"], row["account"]])
    elif table == "items":
        name = "Articles"
        headers = ["Code", "Libellé", "Type", "Sélection", "Famille", "Unité",
                   "PA HT", "PV HT", "TVA", "Stock réel", "PUMP",
                   "Seuil", "Code-barres"]
        for it in dossier.items:
            row = _item_row(dossier, it)
            rows.append([row["id"], row["caption"], row["type_label"],
                         row["usage_label"], row["family"], row["unit"],
                         row["purchase_price"], row["sale_price_ht"],
                         row["vat_rate"] / 100.0, row["real_stock"],
                         row["pump"], row["reorder_level"], row["barcode"]])
    elif table == "documents":
        name = "Documents"
        headers = ["Type", "Numéro", "Date", "Tiers", "HT", "TVA", "TTC",
                   "État", "Statut RFE"]
        for d in dossier.documents:
            row = _doc_summary(dossier, d)
            rows.append([row["type_label"], row["number"], row["date"],
                         row["partner_name"], row["total_ht"], row["vat"],
                         row["total_ttc"], row["state"], row["rfe_status"]])
    elif table == "commitments":
        name = "Échéancier"
        headers = ["Type", "Échéance", "Document", "Tiers", "Montant",
                   "Réglé", "Restant", "Retard (jours)"]
        for c in dossier.all_commitments():
            row = _commitment_row(dossier, c)
            rows.append([row["kind"], row["due_date"], row["doc_number"],
                         row["partner_name"], row["amount"], row["paid"],
                         row["remaining"], row["days_late"]])
    elif table == "planning":
        name = "Planification"
        headers = ["Numéro", "Date", "Début", "Fin", "Durée (h)", "Client",
                   "Produit / service", "Intervenant", "Statut", "Type", "Mode",
                   "Lieu", "Quantité", "Prix HT", "Montant HT", "À facturer",
                   "Facture"]
        for slot in dossier.planning_slots:
            client = dossier.partner(slot.get("client_id")) or {}
            item = dossier.item(slot.get("item_id")) or {}
            duration = dossier.planning_duration_hours(slot)
            quantity = model.parse_number(slot.get("quantity"))
            price = model.parse_number(slot.get("unit_price"))
            rows.append([
                slot.get("number", ""), model.parse_date(slot.get("date")),
                slot.get("start", ""), slot.get("end", ""), duration,
                client.get("name", ""), item.get("caption", ""),
                slot.get("colleague", ""), slot.get("status", ""),
                slot.get("event_type", ""), slot.get("mode", ""),
                slot.get("location", ""), quantity, price, quantity * price,
                "Oui" if slot.get("to_invoice", True) else "Non",
                slot.get("invoice_number", ""),
            ])
    else:
        return None, "Table inconnue."
    fd, temp_path = tempfile.mkstemp(suffix=".xlsx", prefix="compta-")
    os.close(fd)
    try:
        xlsx.write_table(temp_path, headers, rows, name=name[:31], title=name)
        with open(temp_path, "rb") as fh:
            body = fh.read()
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass
    return body, table


# ---------------------------------------------------------------------------
# serveur HTTP
# ---------------------------------------------------------------------------
class WebHandler(BaseHTTPRequestHandler):
    server_version = "GestionPlusWeb/1.0"
    protocol_version = "HTTP/1.1"

    # -- reponses ---------------------------------------------------------
    def _send(self, status, body=b"", content_type="text/plain; charset=utf-8",
              extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        if "Cache-Control" not in (extra_headers or {}):
            self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError):
                pass

    def _json(self, status, payload, headers=None):
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8",
                   headers)

    def _error(self, status, message):
        self._json(status, {"ok": False, "error": message})

    def _authorized(self):
        password = getattr(self.server, "password", "") or ""
        if not password:
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(header[6:], validate=True)
        except ValueError:
            return False
        _, separator, supplied = raw.partition(b":")
        return bool(separator) and hmac.compare_digest(supplied, password.encode("utf-8"))

    def _require_auth(self):
        if self.server.local_hosts and self.headers.get("Host", "").lower() not in self.server.local_hosts:
            self.close_connection = True
            self._error(403, "Adresse du serveur local non autorisée.")
            return False
        if self._authorized():
            return True
        self.close_connection = True
        self._send(401, b"Authentification requise.",
                   "text/plain; charset=utf-8",
                   {"WWW-Authenticate": 'Basic realm="Gestion Plus"'})
        return False

    def _read_json(self, max_body=MAX_BODY):
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") or len(lengths) > 1:
            raise ValueError("Format de requête non pris en charge.")
        length = int(lengths[0]) if lengths else 0
        if length == 0:
            return {}
        path = urllib.parse.urlsplit(self.path).path
        limit = (MAX_IMPORT_FILE * 4 // 3 + 65536 if path in (
            "/api/partners/import/file/preview", "/api/partners/import/apply"
        ) else max_body)
        if not 0 < length <= limit:
            raise ValueError("Requ\u00eate trop volumineuse.")
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Le corps de la requête doit être au format JSON.")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError):
            raise ValueError("JSON invalide.")
        if not isinstance(payload, dict):
            raise ValueError("Le corps de la requête doit être un objet JSON.")
        return payload

    # -- fichiers statiques ----------------------------------------------
    def _static(self, path):
        rel = path.lstrip("/")
        if not rel:
            rel = "index.html"
        safe = posixpath.normpath(rel)
        if safe.startswith("../") or safe.startswith("/") or ".." in safe.split("/"):
            self._error(404, "Fichier introuvable.")
            return
        root = Path(WEB_ROOT).resolve()
        full = (root / safe).resolve()
        if not full.is_relative_to(root):
            self._error(404, "Fichier introuvable.")
            return
        if not full.is_file():
            # application monopage : toute route inconnue rend l'index
            full = root / "index.html"
            safe = "index.html"
            if not full.is_file():
                self._error(404, "Interface web absente.")
                return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",
                                                  "application/json",
                                                  "image/svg+xml"):
            ctype += "; charset=utf-8"
        try:
            with open(full, "rb") as fh:
                body = fh.read()
        except OSError:
            self._error(404, "Fichier introuvable.")
            return
        cache = ("no-store" if safe in ("index.html", "app.js", "style.css")
                 else "public, max-age=300")
        self._send(200, body, ctype, {"Cache-Control": cache})

    # -- GET --------------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._require_auth():
            return
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            query = {k: v[-1] for k, v in urllib.parse.parse_qs(
                parsed.query, keep_blank_values=True).items()}
            if not path.startswith("/api/"):
                self._static(path)
                return
            dossier = self.server.dossier
            with self.server.lock:
                if path == "/api/health":
                    self._json(200, {"ok": True, "app": APP_TITLE,
                                     "dossier": dossier.company.get("name", "")})
                elif path == "/api/bootstrap":
                    self._json(200, {"ok": True, "data": api_bootstrap(dossier)})
                elif path == "/api/lookups":
                    self._json(200, {"ok": True, "data": _lookups(dossier)})
                elif path == "/api/options":
                    self._json(200, {"ok": True, "data": {"lists": _option_lists(dossier)}})
                elif path == "/api/suite":
                    self._json(200, {"ok": True, "data": api_suite(dossier)})
                elif path == "/api/partners":
                    self._json(200, {"ok": True, "data": api_partners(dossier, query)})
                elif path == "/api/colleagues":
                    data, _error = api_colleagues(dossier)
                    self._json(200, data)
                elif path.startswith("/api/partners/"):
                    partner_id = urllib.parse.unquote(path[len("/api/partners/"):])
                    p = dossier.partner(partner_id)
                    if not p:
                        self._error(404, "Tiers introuvable.")
                    else:
                        self._json(200, {"ok": True, "partner": _partner_row(dossier, p)})
                elif path == "/api/items":
                    self._json(200, {"ok": True, "data": api_items(dossier, query)})
                elif path.startswith("/api/items/"):
                    item_id = urllib.parse.unquote(path[len("/api/items/"):])
                    it = dossier.item(item_id)
                    if not it:
                        self._error(404, "Article introuvable.")
                    else:
                        self._json(200, {"ok": True, "item": _item_row(dossier, it)})
                elif path == "/api/documents":
                    self._json(200, {"ok": True, "data": api_documents(dossier, query)})
                elif path.startswith("/api/documents/") and path.endswith("/pdf"):
                    doc_id = urllib.parse.unquote(
                        path[len("/api/documents/"):-len("/pdf")])
                    self._send_pdf(dossier, doc_id)
                elif path.startswith("/api/documents/"):
                    doc_id = urllib.parse.unquote(path[len("/api/documents/"):])
                    detail, error = api_document(dossier, doc_id)
                    if error:
                        self._error(404, error)
                    else:
                        self._json(200, {"ok": True, "data": detail})
                elif path == "/api/commitments":
                    self._json(200, {"ok": True, "data": api_commitments(dossier, query)})
                elif path == "/api/stock":
                    self._json(200, {"ok": True, "data": api_stock(dossier)})
                elif path == "/api/search":
                    self._json(200, {"ok": True, "data": api_search(dossier, query)})
                elif path == "/api/assistant":
                    self._json(200, {"ok": True, "data": assistant_api.ask(
                        dossier, query.get("q", ""))})
                elif path == "/api/export/fec":
                    start = query.get("start") or dossier.settings.get("exercise_start")
                    end = query.get("end") or dossier.settings.get("exercise_end")
                    fd, temp_path = tempfile.mkstemp(suffix=".txt", prefix="fec-")
                    os.close(fd)
                    try:
                        _, rows = dossier.fec_export(temp_path, start, end)
                        with open(temp_path, "rb") as fh:
                            body = fh.read()
                    finally:
                        try:
                            os.remove(temp_path)
                        except OSError:
                            pass
                    filename = f"FEC_{str(start)[:4]}_{str(end)[:4]}.txt"
                    self._send(200, body, "text/plain; charset=utf-8", {
                        "Content-Disposition": f'attachment; filename="{filename}"',
                        "X-Fec-Rows": str(rows),
                    })
                elif path == "/api/export/xlsx":
                    body, table = api_export_xlsx(dossier, query)
                    if body is None:
                        self._error(400, table)
                    else:
                        self._send(
                            200, body,
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            {"Content-Disposition": f'attachment; filename="{table}.xlsx"'})
                elif path == "/api/export/csv":
                    body, error = api_export_csv(dossier, query)
                    if error:
                        self._error(400, error)
                    else:
                        table = query.get("table", "partners")
                        self._send(200, body, "text/csv; charset=utf-8", {
                            "Content-Disposition": f'attachment; filename="{table}.csv"',
                        })
                elif path == "/api/export/json":
                    body = _json_bytes(dossier.data)
                    self._send(200, body, "application/json; charset=utf-8", {
                        "Content-Disposition": 'attachment; filename="dossier-compta-plus.json"',
                    })
                elif path == "/api/cgv":
                    self._json(200, {"ok": True, "data": api_cgv(dossier)})
                elif path == "/api/cgv/docx":
                    import wordcraft as wc
                    fd, temp_path = tempfile.mkstemp(suffix=".docx", prefix="cgv-")
                    os.close(fd)
                    try:
                        cgv = api_cgv(dossier)
                        doc = wc.create_from_text(dossier, cgv["title"],
                                                  cgv["rendered"], register=False)
                        wc.export_docx(doc, dossier, temp_path)
                        with open(temp_path, "rb") as fh:
                            body = fh.read()
                    finally:
                        try:
                            os.remove(temp_path)
                        except OSError:
                            pass
                    self._send(
                        200, body,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        {"Content-Disposition": 'attachment; filename="Conditions-generales-de-vente.docx"'})
                elif path == "/api/backups":
                    self._json(200, {"ok": True, "backups": [
                        {"name": os.path.basename(p), "path": p,
                         "size": os.path.getsize(p)}
                        for p in dossier.backups()[:30]]})
                else:
                    self._error(404, "Route inconnue.")
        except (BrokenPipeError, ConnectionAbortedError):
            return
        except Exception as exc:
            self._error(500, f"Erreur interne : {exc}")

    def _send_pdf(self, dossier, doc_id):
        doc = dossier.doc(doc_id)
        if not doc:
            self._error(404, "Document introuvable.")
            return
        try:
            pdf = _document_pdf(dossier, doc)
            number = (doc.get("number") or "brouillon").replace("/", "-")
            mode = "inline" if urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("apercu") == ["1"] else "attachment"
            filename = urllib.parse.quote(number + ".pdf", safe="")
            self._send(200, pdf, "application/pdf", {
                "Content-Disposition": f"{mode}; filename*=UTF-8''{filename}",
            })
        except Exception as exc:
            self._error(500, f"PDF impossible : {exc}")

    # -- POST / PUT / DELETE ----------------------------------------------
    def do_POST(self):
        self._write("POST")

    def do_PUT(self):
        self._write("PUT")

    def do_DELETE(self):
        self._write("DELETE")

    def _write(self, method):
        if not self._require_auth():
            return
        if not self._write_origin_allowed():
            self.close_connection = True
            self._error(403, "Les modifications depuis un autre site sont bloquées.")
            return
        try:
            payload = self._read_json() if method in ("POST", "PUT") else {}
        except ValueError as exc:
            self.close_connection = True
            self._error(400, str(exc))
            return
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            dossier = self.server.dossier
            with self.server.lock:
                if method == "POST" and path == "/api/assistant":
                    data = {"ok": True, "data": assistant_api.ask(
                        dossier, str(payload.get("question") or "")[:500]
                    )}
                    error = None
                elif method == "POST" and path == "/api/suite/code":
                    ok, message = dossier.set_suite_code(
                        payload.get("code"), cascade=payload.get("cascade", True))
                    data = api_suite(dossier) if ok else None
                    error = None if ok else message
                elif method == "POST" and path == "/api/suite/links":
                    ok, message, link = dossier.link_suite_dossier(
                        payload.get("software", "other"),
                        payload.get("path", ""),
                        label=payload.get("label", ""),
                        custom_software=payload.get("custom_software", ""),
                        share_partners=payload.get("share_partners", True),
                        adopt_code=bool(payload.get("adopt_code")))
                    if not ok and isinstance(link, dict) and link.get("code_conflict"):
                        self._json(409, {
                            "ok": False, "error": message,
                            "code_conflict": link.get("code_conflict"),
                            "label": link.get("label", ""),
                        })
                        return
                    data = api_suite(dossier) if ok else None
                    error = None if ok else message
                elif method == "POST" and path == "/api/suite/sync":
                    ok, message, _done = dossier.sync_all_suite_links()
                    data = api_suite(dossier) if ok else None
                    error = None if ok else message
                elif method == "POST" and path.startswith("/api/suite/links/") \
                        and path.endswith("/sync"):
                    link_id = urllib.parse.unquote(
                        path[len("/api/suite/links/"):-len("/sync")])
                    ok, message, _link = dossier.sync_suite_link(link_id)
                    data = api_suite(dossier) if ok else None
                    error = None if ok else message
                elif method == "DELETE" and path.startswith("/api/suite/links/"):
                    link_id = urllib.parse.unquote(path[len("/api/suite/links/"):])
                    ok, message = dossier.unlink_suite_dossier(link_id)
                    data = api_suite(dossier) if ok else None
                    error = None if ok else message
                elif method == "POST" and path in (
                        "/api/partners/import/preview",
                        "/api/partners/import/file/preview"):
                    data, error = api_import_partners_preview(dossier, payload)
                elif method == "POST" and path == "/api/partners/import/apply":
                    data, error = api_import_partners_apply(dossier, payload)
                elif method == "POST" and path == "/api/partners/bulk-delete":
                    data, error = api_delete_partners(dossier, payload)
                elif method == "POST" and path == "/api/partners":
                    data, error = api_save_partner(dossier, payload)
                elif method == "POST" and path == "/api/colleagues":
                    data, error = api_save_colleague(dossier, payload)
                elif method == "POST" and path.startswith("/api/partners/") \
                        and path.endswith("/status"):
                    partner_id = urllib.parse.unquote(
                        path[len("/api/partners/"):-len("/status")])
                    state = int(payload.get("active_state", 0) or 0)
                    ok = dossier.set_partner_status(partner_id, state)
                    data = {"ok": True, "status": _status_text(state)} if ok else None
                    error = None if ok else "Tiers introuvable."
                elif method == "POST" and path == "/api/items":
                    data, error = api_save_item(dossier, payload)
                elif method == "POST" and path == "/api/items/purge":
                    data, error = api_purge_items(dossier, payload)
                elif method == "POST" and path == "/api/items/status":
                    data, error = api_item_status(dossier, payload)
                elif method == "POST" and path == "/api/documents":
                    detail, error = api_create_document(dossier, payload)
                    data = {"ok": True, "data": detail} if detail else None
                elif method == "POST" and path.startswith("/api/documents/") \
                        and path.endswith("/refresh"):
                    doc_id = urllib.parse.unquote(
                        path[len("/api/documents/"):-len("/refresh")])
                    data, error = api_refresh_document(dossier, doc_id)
                elif method == "POST" and path.startswith("/api/documents/") \
                        and path.endswith("/devalidate"):
                    doc_id = urllib.parse.unquote(
                        path[len("/api/documents/"):-len("/devalidate")])
                    data, error = api_devalidate(dossier, doc_id, payload)
                elif method == "POST" and path.startswith("/api/documents/") \
                        and path.endswith("/validate"):
                    doc_id = urllib.parse.unquote(
                        path[len("/api/documents/"):-len("/validate")])
                    data, error = api_validate(dossier, doc_id)
                elif method == "POST" and path.startswith("/api/documents/") \
                        and path.endswith("/transform"):
                    doc_id = urllib.parse.unquote(
                        path[len("/api/documents/"):-len("/transform")])
                    data, error = api_transform(dossier, doc_id, payload)
                elif method == "POST" and path.startswith("/api/documents/") \
                        and path.endswith("/deliver"):
                    doc_id = urllib.parse.unquote(
                        path[len("/api/documents/"):-len("/deliver")])
                    data, error = api_deliver(dossier, doc_id, payload)
                elif method == "POST" and path.startswith("/api/documents/") \
                        and path.endswith("/lines"):
                    doc_id = urllib.parse.unquote(
                        path[len("/api/documents/"):-len("/lines")])
                    detail, error = api_add_line(dossier, doc_id, payload)
                    data = {"ok": True, "data": detail} if detail else None
                elif method in ("PUT", "POST") and path.startswith("/api/documents/") \
                        and "/lines/" in path:
                    head, _, line_id = path[len("/api/documents/"):].partition("/lines/")
                    doc_id = urllib.parse.unquote(head)
                    line_id = urllib.parse.unquote(line_id)
                    detail, error = api_update_line(dossier, doc_id, line_id, payload)
                    data = {"ok": True, "data": detail} if detail else None
                elif method == "DELETE" and path.startswith("/api/documents/") \
                        and "/lines/" in path:
                    head, _, line_id = path[len("/api/documents/"):].partition("/lines/")
                    doc_id = urllib.parse.unquote(head)
                    line_id = urllib.parse.unquote(line_id)
                    detail, error = api_remove_line(dossier, doc_id, line_id)
                    data = {"ok": True, "data": detail} if detail else None
                elif method in ("PUT", "POST") and path.startswith("/api/documents/"):
                    doc_id = urllib.parse.unquote(path[len("/api/documents/"):])
                    detail, error = api_update_document(dossier, doc_id, payload)
                    data = {"ok": True, "data": detail} if detail else None
                elif method == "POST" and path == "/api/payments":
                    data, error = api_record_payment(dossier, payload)
                elif method == "POST" and path == "/api/inventory":
                    data, error = api_save_inventory(dossier, payload)
                elif method == "POST" and path == "/api/settings/company":
                    data, error = api_save_company(dossier, payload)
                elif method == "POST" and path == "/api/settings/display":
                    data, error = api_save_display(dossier, payload)
                elif method == "POST" and path == "/api/cgv":
                    data, error = api_save_cgv(dossier, payload)
                elif method == "POST" and path.startswith("/api/options/"):
                    name = urllib.parse.unquote(path[len("/api/options/"):])
                    data, error = api_option_action(dossier, name, payload)
                elif method == "POST" and path == "/api/backup":
                    target = dossier.backup()
                    data = {"ok": True, "message": "Sauvegarde cr\u00e9\u00e9e.",
                            "path": target}
                    error = None
                elif method == "POST" and path == "/api/logout":
                    data = {"ok": True}
                    error = None
                else:
                    self._error(404, "Route inconnue.")
                    return
                if error:
                    self._error(400, error)
                else:
                    self._json(200, data if data is not None else {"ok": True})
        except (BrokenPipeError, ConnectionAbortedError):
            return
        except Exception as exc:
            self._error(500, f"Erreur interne : {exc}")

    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose", False):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


    def _write_origin_allowed(self):
        if self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            return False
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        try:
            parsed = urllib.parse.urlsplit(origin)
        except ValueError:
            return False
        return (parsed.scheme in ("http", "https")
                and parsed.netloc.lower() == self.headers.get("Host", "").lower()
                and not (parsed.path or parsed.query or parsed.fragment))


class GestionPlusServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, dossier, password="", verbose=False):
        super().__init__(address, WebHandler)
        host, port = self.server_address[:2]
        self.local_hosts = ({f"{name}:{port}" for name in (host, "localhost")}
                            if ipaddress.ip_address(host).is_loopback else set())
        if self.local_hosts and port == 80:
            self.local_hosts.update((host, "localhost"))
        self.dossier = dossier
        self.password = password or ""
        self.verbose = verbose
        self.lock = threading.RLock()


# ---------------------------------------------------------------------------
# autotest sans navigateur
# ---------------------------------------------------------------------------
def _http(base, path, method="GET", payload=None, timeout=20):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(base + path, data=data, headers=headers,
                                     method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


def _json_response(base, path, method="GET", payload=None):
    status, body, headers = _http(base, path, method, payload)
    try:
        decoded = json.loads(body.decode("utf-8")) if body else {}
    except ValueError:
        decoded = {}
    return status, decoded, headers, body


def run_self_test(output_path):
    dossier = model.Dossier(demo=True)
    server = GestionPlusServer(("127.0.0.1", 0), dossier)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    steps = []

    def step(name, passed, detail):
        steps.append({"step": name, "passed": bool(passed), "detail": detail})

    try:
        status, body, _, _ = _json_response(base, "/api/health")
        status_index, body_index, _ = _http(base, "/")
        step("serve", status == 200 and body.get("ok")
             and status_index == 200 and b"Gestion Plus" in body_index,
             f"sant\u00e9 {status}, page {status_index}, interface "
             f"{'présente' if b'Gestion Plus' in body_index else 'absente'}")

        status, body, _, _ = _json_response(base, "/api/bootstrap")
        data = body.get("data") or {}
        kpis = data.get("kpis") or {}
        lookups = data.get("lookups") or {}
        step("bootstrap", status == 200 and data.get("company", {}).get("name")
             and lookups.get("customers") and lookups.get("items")
             and "ca" in kpis,
             f"soci\u00e9t\u00e9 {data.get('company', {}).get('name', '')} \u00b7 "
             f"{data.get('counts', {}).get('clients', 0)} client(s) \u00b7 "
             f"CA {model.money(kpis.get('ca', 0))} \u00b7 "
             f"{len(lookups.get('items') or [])} article(s)")

        # Assistant : la meme reponse doit sortir en POST et en GET, et le CA
        # annonce doit egaler le KPI du dossier.
        status_a, body_a, _, _ = _json_response(base, "/api/assistant", "POST", {
            "question": "Quel est mon chiffre d'affaires de l'exercice ?",
        })
        answer_a = body_a.get("data") or {}
        status_b, body_b, _, _ = _json_response(
            base, "/api/assistant?q=" + urllib.parse.quote("Quelles factures sont échues ?"))
        answer_b = body_b.get("data") or {}
        revenue_ok = (status_a == 200 and answer_a.get("intent") == "revenue"
                      and abs((answer_a.get("facts") or {}).get("ht", -1)
                              - kpis.get("ca", 0)) < 0.01)
        overdue_ok = (status_b == 200 and answer_b.get("intent") == "overdue"
                      and len(answer_b.get("cards") or []) == 4)
        step("assistant", revenue_ok and overdue_ok,
             f"CA assistant {model.money((answer_a.get('facts') or {}).get('ht', 0))} "
             f"= KPI {model.money(kpis.get('ca', 0))} \u00b7 "
             f"{answer_b.get('facts', {}).get('count', 0)} "
             f"\u00e9ch\u00e9ance(s) \u00b7 {len(answer_b.get('cards') or [])} carte(s)")

        status, body, _, _ = _json_response(base, "/api/partners", "POST", {
            "id": "WEBSUP1", "name": "Fournisseur Web", "kind": "supplier",
            "email": "web@example.test", "city": "Lyon",
            "settlement_mode": "Virement", "payment_term": "30 jours", "payment_day": 19,
        })
        created_partner = body.get("partner") or {}
        read_status, read_body, _, _ = _json_response(base, "/api/partners/WEBSUP1")
        step("partner-payment-day", read_status == 200 and
             (read_body.get("partner") or {}).get("payment_day") == 19,
             "Le jour de paiement enregistré est restitué par la fiche fournisseur.")
        status_customer, body_customer, _, _ = _json_response(base, "/api/partners", "POST", {
            "id": "WEBCLI1", "name": "Client Web", "kind": "customer",
            "siret": "73282932000074", "email": "client@example.test",
            "city": "Paris", "address1": "12 rue de la Paix", "zip": "75002",
            "country": "France", "settlement_mode": "Virement",
            "payment_term": "30 jours", "allowed_amount": 0,
        })
        customer_partner = body_customer.get("partner") or {}
        step("partner", status == 200 and created_partner.get("id") == "WEBSUP1"
             and status_customer == 200 and customer_partner.get("id") == "WEBCLI1",
             f"fournisseur {created_partner.get('id', '')} et client "
             f"{customer_partner.get('id', '')} cr\u00e9\u00e9s")

        status, body, _, _ = _json_response(base, "/api/items", "POST", {
            "id": "WEBSERV", "caption": "Prestation web", "type": 1,
            "sale_price_ht": 100.0, "purchase_price": 40.0, "vat_rate": 20.0,
            "unit": "HUR", "unece": "HUR", "manage_stock": False,
            "family": "Services", "description": "Cr\u00e9\u00e9e depuis le navigateur",
        })
        created_item = body.get("item") or {}
        step("item", status == 200 and created_item.get("id") == "WEBSERV"
             and abs(created_item.get("sale_price_ht", 0) - 100.0) < 0.001,
             f"article {created_item.get('id', '')} \u00b7 "
             f"{model.money(created_item.get('sale_price_ht', 0))} HT")

        # Articles liés : une possibilité facultative. Le prix négocié et la
        # référence du client priment sur la pièce, le catalogue reste ouvert.
        other_item = next((row for row in (lookups.get("items") or [])
                           if row.get("value") != "WEBSERV"), None)
        status_link, body_link, _, _ = _json_response(base, "/api/partners", "POST", {
            "id": "WEBCLI1", "name": "Client Web", "kind": "customer",
            "siret": "73282932000074", "email": "client@example.test",
            "city": "Paris", "address1": "12 rue de la Paix", "zip": "75002",
            "country": "France", "settlement_mode": "Virement",
            "payment_term": "30 jours", "allowed_amount": 0,
            "linked_items": json.dumps([
                {"item_id": "WEBSERV", "reference": "REF-WEB",
                 "price": 90, "discount": 5, "note": "Prix web"},
            ]),
        })
        linked_partner = body_link.get("partner") or {}
        linked_rows = linked_partner.get("linked_items") or []
        status_link_doc, body_link_doc, _, _ = _json_response(base, "/api/documents", "POST", {
            "type": 1, "partner_id": "WEBCLI1",
            "date": model.today().isoformat(),
            "lines": [{"item_id": "WEBSERV", "qty": 2, "vat_rate": 20}],
        })
        linked_detail = (body_link_doc.get("data") or {})
        linked_doc = linked_detail.get("document") or {}
        linked_lines = linked_detail.get("lines") or []
        first_linked = linked_lines[0] if linked_lines else {}
        catalogue_ok = False
        if other_item and linked_doc.get("id"):
            status_other, body_other, _, _ = _json_response(
                base, f"/api/documents/{urllib.parse.quote(linked_doc['id'])}/lines",
                "POST", {"item_id": other_item["value"], "qty": 1,
                         "pu_ht": 10, "discount": 0, "vat_rate": 20})
            catalogue_ok = bool(status_other == 200
                                and len(((body_other.get("data") or {}).get("lines") or [])) == 2)
        status_reprice, body_reprice, _, _ = _json_response(
            base, "/api/partners", "POST", {
                "id": "WEBCLI1", "name": "Client Web", "kind": "customer",
                "siret": "73282932000074", "email": "client@example.test",
                "city": "Paris", "address1": "12 rue de la Paix", "zip": "75002",
                "country": "France", "settlement_mode": "Virement",
                "payment_term": "30 jours", "allowed_amount": 0,
                "linked_items": json.dumps([
                    {"item_id": "WEBSERV", "reference": "REF-WEB",
                     "price": 80, "discount": 0, "note": "Prix web"},
                ]),
            })
        status_relu, body_relu, _, _ = _json_response(
            base, f"/api/documents/{urllib.parse.quote(linked_doc.get('id', ''))}")
        relu_lines = (body_relu.get("data") or {}).get("lines") or []
        reprice_ok = bool(
            status_reprice == 200 and relu_lines
            and abs(model.parse_number(relu_lines[0].get("pu_ht")) - 80) < 1e-9
            and abs(model.parse_number(relu_lines[0].get("discount"))) < 1e-9)
        step("linked-items",
             status_link == 200 and len(linked_rows) == 1
             and status_link_doc == 200
             and abs(model.parse_number(first_linked.get("pu_ht")) - 90) < 1e-9
             and abs(model.parse_number(first_linked.get("discount")) - 5) < 1e-9
             and first_linked.get("customer_reference") == "REF-WEB"
             and catalogue_ok and reprice_ok,
             f"liaison {len(linked_rows)} article(s) · prix négocié 90 € et remise 5 % "
             f"repris · référence REF-WEB · catalogue complet {catalogue_ok} · "
             f"prix suivi à 80 € {reprice_ok}")
        # On retire la liaison pour la suite du parcours : l'étape doc-refresh
        # vérifie la reprise du prix de la fiche article, hors prix négocié.
        _json_response(base, "/api/partners", "POST", {
            "id": "WEBCLI1", "name": "Client Web", "kind": "customer",
            "linked_items": "[]",
        })

        # Purge des articles : type 2 (sommeil) par défaut, suppression sur
        # demande. Règles lues dans ItemPurgeOperation (0x06008FE9-0x06008FEB,
        # 0x06008FF5) : le sommeil ne prend que les actives, la suppression
        # n'emporte qu'une fiche libre.
        _json_response(base, "/api/items", "POST", {
            "id": "WEBPURGE1", "caption": "Article à mettre en sommeil",
            "type": 0, "sale_price_ht": 12.0, "vat_rate": 20.0,
            "manage_stock": False, "family": "Divers",
        })
        _json_response(base, "/api/items", "POST", {
            "id": "WEBPURGE2", "caption": "Article à supprimer",
            "type": 0, "sale_price_ht": 15.0, "vat_rate": 20.0,
            "manage_stock": False, "family": "Divers",
        })

        def _purge_call(payload):
            return _json_response(base, "/api/items/purge", "POST", payload)

        status_pv, body_pv, _, _ = _purge_call(
            {"mode": 2, "item_ids": ["WEBPURGE1"], "dry_run": True})
        pv_report = body_pv.get("report") or {}
        status_before, body_before, _, _ = _json_response(base, "/api/items/WEBPURGE1")
        before_item = body_before.get("item") or {}
        status_sl, body_sl, _, _ = _purge_call(
            {"item_ids": ["WEBPURGE1"], "include_sleeping": False})
        sl_report = body_sl.get("report") or {}
        _, body_after, _, _ = _json_response(base, "/api/items/WEBPURGE1")
        after_item = body_after.get("item") or {}
        status_again, body_again, _, _ = _purge_call(
            {"item_ids": ["WEBPURGE1"], "include_sleeping": False})
        again_report = body_again.get("report") or {}
        status_del, body_del, _, _ = _purge_call(
            {"mode": 1, "item_ids": ["WEBPURGE2"]})
        del_report = body_del.get("report") or {}
        status_gone, _, _, _ = _json_response(base, "/api/items/WEBPURGE2")
        step("item-purge",
             status_pv == 200 and pv_report.get("mode") == 2
             and pv_report.get("slept") == 1 and not before_item.get("archived")
             and status_sl == 200 and sl_report.get("slept") == 1
             and after_item.get("archived") is True
             and status_again == 200 and again_report.get("slept") == 0
             and status_del == 200 and del_report.get("deleted") == 1
             and status_gone == 404,
             f"aperçu sans écriture {pv_report.get('slept') == 1} · "
             f"sommeil par défaut {sl_report.get('slept') == 1} · "
             f"déjà en sommeil ignoré {again_report.get('slept') == 0} · "
             f"suppression {del_report.get('deleted') == 1} · "
             f"fiche supprimée absente {status_gone == 404}")

        # Sélection multiple : le statut de plusieurs articles en une requête
        # (même règle que la purge en sommeil, sans passer par une fiche).
        for suffix, caption in (("A", "Article groupé A"), ("B", "Article groupé B")):
            _json_response(base, "/api/items", "POST", {
                "id": "WEBBULK" + suffix, "caption": caption,
                "type": 0, "sale_price_ht": 10.0, "vat_rate": 20.0,
                "manage_stock": False, "family": "Divers",
            })
        status_bulk, body_bulk, _, _ = _json_response(
            base, "/api/items/status", "POST",
            {"ids": ["WEBBULKA", "WEBBULKB"], "active_state": 1})
        _, body_bulk_a, _, _ = _json_response(base, "/api/items/WEBBULKA")
        _, body_bulk_b, _, _ = _json_response(base, "/api/items/WEBBULKB")
        bulk_ok = bool(status_bulk == 200
                       and (body_bulk.get("changed") == 2)
                       and (body_bulk_a.get("item") or {}).get("active_state") == 1
                       and (body_bulk_b.get("item") or {}).get("active_state") == 1)
        step("bulk-status", bulk_ok,
             f"statut groupé : {(body_bulk or {}).get('changed')} article(s) en sommeil "
             f"en une requête.")

        customers = lookups.get("customers") or []
        customer = {"value": "WEBCLI1", "label": "WEBCLI1 \u2014 Client Web"}
        if not customer_partner:
            customer = customers[0] if customers else {}
        status, body, _, _ = _json_response(base, "/api/documents", "POST", {
            "type": 1, "partner_id": customer.get("value", ""),
            "date": model.today().isoformat(),
            "lines": [{"item_id": "WEBSERV", "qty": 2, "pu_ht": 100,
                       "discount": 0, "vat_rate": 20}],
        })
        created = body.get("data") or {}
        doc_id = (created.get("document") or {}).get("id", "")
        total_ttc = (created.get("totals") or {}).get("amount_ttc", 0)
        step("document", status == 200 and doc_id and abs(total_ttc - 240.0) < 0.01,
             f"devis {((created.get('document') or {}).get('number',''))} \u00b7 "
             f"{model.money(total_ttc)} TTC \u00b7 {len(created.get('lines') or [])} ligne(s)")

        # Détail du net à payer exposé par l'API : net commercial, escompte,
        # net financier, frais accessoires. Les lignes absentes ne doivent pas
        # apparaître ; les nombres doivent s'enchaîner jusqu'au net à payer.
        status_bd, body_bd, _, _ = _json_response(base, "/api/documents", "POST", {
            "type": 1, "partner_id": "WEBCLI1",
            "date": model.today().isoformat(),
            "discount_rate": 5, "financial_discount_rate": 2, "shipping_ht": 25,
            "lines": [{"item_id": "WEBSERV", "qty": 2, "pu_ht": 100,
                       "discount": 0, "vat_rate": 20}],
        })
        bd_totals = ((body_bd.get("data") or {}).get("totals") or {})
        bd_rows = bd_totals.get("breakdown") or []
        bd_keys = [row.get("key") for row in bd_rows]
        bd_chain = bool(
            status_bd == 200
            and abs(model.parse_number(bd_totals.get("net_commercial")) - 190) < 0.002
            and abs(model.parse_number(bd_totals.get("financial_discount")) - 3.8) < 0.002
            and abs(model.parse_number(bd_totals.get("net_financier")) - 186.2) < 0.002
            and abs(model.parse_number(bd_totals.get("accessories_ht")) - 25) < 0.002
            and abs(model.parse_number(bd_totals.get("amount_ht")) - 211.2) < 0.002
            and abs(model.parse_number(bd_totals.get("net_to_pay")) - 253.44) < 0.002
            and all(key in bd_keys for key in (
                "net_commercial", "financial_discount", "net_financier",
                "accessories", "shipping", "amount_ht", "net_to_pay"))
            and bd_keys.index("net_commercial") < bd_keys.index("financial_discount")
            < bd_keys.index("net_financier") < bd_keys.index("accessories")
            < bd_keys.index("amount_ht")
            and "ecotax" not in bd_keys and "deposit" not in bd_keys)
        step("net-breakdown", bd_chain,
             f"détail {len(bd_rows)} ligne(s) \u00b7 net commercial "
             f"{model.money(bd_totals.get('net_commercial'))} \u00b7 net financier "
             f"{model.money(bd_totals.get('net_financier'))} \u00b7 frais "
             f"{model.money(bd_totals.get('accessories_ht'))} \u00b7 net à payer "
             f"{model.money(bd_totals.get('net_to_pay'))}")

        # Les pi\u00e8ces d\u00e9j\u00e0 cr\u00e9\u00e9es suivent les fiches : nom et remise du
        # client, libell\u00e9 et prix de l'article. La route /refresh force la
        # relecture sur un brouillon, comme le bouton du navigateur.
        if doc_id:
            partner_payload = {
                "id": "WEBCLI1", "name": "Client Web renomm\u00e9",
                "kind": "customer", "siret": "73282932000074",
                "email": "client@example.test", "city": "Paris",
                "address1": "12 rue de la Paix", "zip": "75002",
                "country": "France", "settlement_mode": "Virement",
                "payment_term": "30 jours", "allowed_amount": 0,
                "discount": 10,
            }
            ok_partner, body_partner, _, _ = _json_response(
                base, "/api/partners", "POST", partner_payload)
            item_payload = {
                "id": "WEBSERV", "caption": "Prestation web renomm\u00e9e",
                "type": 1, "sale_price_ht": 120.0, "purchase_price": 40.0,
                "vat_rate": 20.0, "unit": "HUR", "unece": "HUR",
                "manage_stock": False, "family": "Services",
                "description": "Cr\u00e9\u00e9e depuis le navigateur",
            }
            ok_item, body_item, _, _ = _json_response(
                base, "/api/items", "POST", item_payload)
            status_doc, body_doc, _, _ = _json_response(
                base, f"/api/documents/{urllib.parse.quote(doc_id)}")
            detail_doc = body_doc.get("data") or {}
            document_doc = detail_doc.get("document") or {}
            first_line = (detail_doc.get("lines") or [{}])[0]
            auto_ok = bool(
                ok_partner and ok_item
                and document_doc.get("partner_name") == "Client Web renomm\u00e9"
                and abs(model.parse_number(detail_doc.get("discount_rate")) - 10) < 1e-9
                and first_line.get("caption") == "Prestation web renomm\u00e9e"
                and abs(model.parse_number(first_line.get("pu_ht")) - 120.0) < 1e-9)
            status_refresh, body_refresh, _, _ = _json_response(
                base, f"/api/documents/{urllib.parse.quote(doc_id)}/refresh",
                "POST", {})
            refresh_detail = body_refresh.get("data") or {}
            refresh_ok = bool(
                status_refresh == 200 and body_refresh.get("ok")
                and ((refresh_detail.get("document") or {}).get("id") == doc_id))
            # Retour aux valeurs d'origine pour la suite du parcours.
            partner_payload["name"] = "Client Web"
            partner_payload["discount"] = 0
            _json_response(base, "/api/partners", "POST", partner_payload)
            item_payload["caption"] = "Prestation web"
            item_payload["sale_price_ht"] = 100.0
            _json_response(base, "/api/items", "POST", item_payload)
            step("doc-refresh", auto_ok and refresh_ok,
                 f"brouillon suivi depuis le client et l'article {auto_ok} \u00b7 "
                 f"route /refresh {refresh_ok} \u00b7 "
                 f"{body_refresh.get('message', '')}")

        if doc_id:
            status, body, _, _ = _json_response(
                base, f"/api/documents/{urllib.parse.quote(doc_id)}/validate", "POST", {})
            valid = bool(body.get("ok"))
            detail = body.get("detail") or {}
            step("validate", status == 200 and valid
                 and (detail.get("document") or {}).get("validated"),
                 f"validation {'acceptée' if valid else 'refusée'} \u00b7 "
                 f"{body.get('message', '')}")

            status, pdf, headers = _http(
                base, f"/api/documents/{urllib.parse.quote(doc_id)}/pdf")
            step("pdf", status == 200 and pdf.startswith(b"%PDF"),
                 f"PDF {len(pdf)} octets")
        else:
            step("validate", False, "aucun document \u00e0 valider")
            step("pdf", False, "aucun document \u00e0 imprimer")

        status, body, _, _ = _json_response(base, "/api/commitments?status=open")
        commitments = (body.get("data") or {}).get("commitments") or []
        payment_failure = ""
        if not commitments and customers:
            # Une échéance naît de la validation d'une facture, pas d'un devis.
            status, body, _, _ = _json_response(base, "/api/documents", "POST", {
                "type": 2, "partner_id": customer.get("value", ""),
                "date": model.today().isoformat(),
                "lines": [{"item_id": "WEBSERV", "qty": 1, "pu_ht": 75,
                           "discount": 0, "vat_rate": 20}],
            })
            invoice = (body.get("data") or {}).get("document") or {}
            invoice_message = ""
            if invoice.get("id"):
                status_invoice, body_invoice, _, _ = _json_response(
                    base, f"/api/documents/{urllib.parse.quote(invoice['id'])}/validate",
                    "POST", {})
                invoice_message = body_invoice.get("message", "")
                status, body, _, _ = _json_response(base, "/api/commitments?status=open")
                commitments = (body.get("data") or {}).get("commitments") or []
                if not commitments:
                    payment_failure = f"facture non valid\u00e9e : {invoice_message or status_invoice}"
        if commitments:
            target = commitments[0]
            amount = min(1.0, target.get("remaining", 0))
            status, body, _, _ = _json_response(base, "/api/payments", "POST", {
                "commitment_ids": [target["id"]], "amount": amount,
                "mode": "Virement", "date": model.today().isoformat(),
                "reference": "WEB-SELFTEST",
            })
            step("payment", status == 200 and body.get("ok"),
                 f"r\u00e8glement de {model.money(amount)} sur "
                 f"{target.get('doc_number', '')}")
        else:
            step("payment", False, payment_failure or "aucune \u00e9ch\u00e9ance ouverte")

        # D\u00e9validation exceptionnelle : l'avertissement de suppression pr\u00e9c\u00e8de
        # le code d\u00e9veloppeur, le code faux et le motif vide sont refus\u00e9s,
        # puis la pi\u00e8ce est rouverte et son \u00e9ch\u00e9ance retir\u00e9e.
        try:
            status, body, _, _ = _json_response(base, "/api/documents", "POST", {
                "type": 2, "partner_id": customer.get("value", ""),
                "date": model.today().isoformat(),
                "lines": [{"item_id": "WEBSERV", "qty": 1, "pu_ht": 50,
                           "discount": 0, "vat_rate": 20}],
            })
            candidate = ((body.get("data") or {}).get("document") or {})
            candidate_id = candidate.get("id", "")
            validated_status = 0
            if candidate_id:
                validated_status, _, _, _ = _json_response(
                    base, f"/api/documents/{urllib.parse.quote(candidate_id)}/validate",
                    "POST", {})
            wrong_status, _, _, _ = _json_response(
                base, f"/api/documents/{urllib.parse.quote(candidate_id)}/devalidate",
                "POST", {"reason": "Doublon de test", "code": "sims"})
            empty_status, _, _, _ = _json_response(
                base, f"/api/documents/{urllib.parse.quote(candidate_id)}/devalidate",
                "POST", {"reason": "", "code": "rosebud"})
            open_status, open_body, _, _ = _json_response(
                base, f"/api/documents/{urllib.parse.quote(candidate_id)}/devalidate",
                "POST", {"reason": "Doublon de test", "code": "rosebud"})
            opened_detail = open_body.get("detail") or {}
            opened = opened_detail.get("document") or {}
            step("devalidate",
                 bool(status == 200 and candidate_id and validated_status == 200
                      and wrong_status == 400 and empty_status == 400
                      and open_status == 200 and open_body.get("ok")
                      and not opened.get("validation_state")
                      and opened_detail.get("can_edit")
                      and (opened_detail.get("devalidation_reason")
                           == "Doublon de test")),
                 f"code faux {wrong_status} \u00b7 motif vide {empty_status} \u00b7 "
                 f"d\u00e9validation {open_status} \u00b7 "
                 f"{open_body.get('message', '')} \u00b7 "
                 f"creation {bool(candidate_id)} validate {validated_status} "
                 f"ok {open_body.get('ok')} state {opened.get('validation_state')} "
                 f"editable {opened_detail.get('can_edit')} "
                 f"motif {opened_detail.get('devalidation_reason')!r}")
        except Exception as exc:
            step("devalidate", False, f"d\u00e9validation impossible : {exc}")

        status, body, headers = _http(base, "/api/export/fec")
        step("fec", status == 200 and b"JournalCode" in body,
             f"FEC {len(body)} octets \u00b7 {headers.get('X-Fec-Rows', '?')} ligne(s)")

        # Export Excel : articles, documents et planification, en vrai .xlsx.
        excel_tables = ("items", "documents", "planning", "commitments", "all")
        excel_ok = True
        excel_parts = []
        for table in excel_tables:
            status, xlsx_body, xlsx_headers = _http(
                base, f"/api/export/xlsx?table={table}")
            good = bool(status == 200 and xlsx_body.startswith(b"PK")
                        and "spreadsheetml" in (xlsx_headers.get("Content-Type") or ""))
            excel_ok = excel_ok and good
            excel_parts.append(f"{table} {'ok' if good else 'invalide'} "
                               f"({len(xlsx_body)} octets)")
        step("excel", excel_ok, " · ".join(excel_parts))

        status, body, _, _ = _json_response(base, "/api/stock")
        stock = (body.get("data") or {}).get("items") or []
        step("stock", status == 200 and bool(stock),
             f"{len(stock)} article(s) suivis en stock")

        if stock:
            counted = stock[0]
            new_qty = model.parse_number(counted.get("real_stock")) + 1
            status, body, _, _ = _json_response(base, "/api/inventory", "POST", {
                "date": model.today().isoformat(), "kind": "P\u00e9riodique",
                "storehouse": counted.get("storehouse") or "D\u00e9p\u00f4t principal",
                "transfer": False,
                "lines": [{"item_id": counted["id"], "new_qty": new_qty}],
            })
            record = body.get("record") or {}
            step("inventory", status == 200 and body.get("changed") == 1
                 and str(record.get("number", "")).startswith("INV"),
                 f"inventaire {record.get('number', '')} \u00b7 "
                 f"{counted.get('caption', '')} \u2192 {model.number_fr(new_qty)}")
        else:
            step("inventory", False, "aucun article \u00e0 inventorier")

        status, body, _, _ = _json_response(base, "/api/search?q=web")
        found = body.get("data") or {}
        step("search", status == 200 and (found.get("items") or found.get("partners")),
             f"{len(found.get('partners') or [])} tiers, "
             f"{len(found.get('items') or [])} article(s), "
             f"{len(found.get('documents') or [])} document(s)")

        # Options & listes : le navigateur règle les mêmes valeurs que le bureau.
        status, body, _, _ = _json_response(base, "/api/options")
        option_lists = ((body.get("data") or {}).get("lists") or [])
        roles = next((row for row in option_lists if row.get("name") == "colleague_roles"), {})
        units = next((row for row in option_lists if row.get("name") == "units"), {})
        step("options-list", status == 200 and roles.get("values") and units.get("values"),
             f"{len(option_lists)} liste(s) · {len(roles.get('values') or [])} fonction(s) · "
             f"{len(units.get('values') or [])} unité(s)")

        status_add, body_add, _, _ = _json_response(
            base, "/api/options/colleague_roles", "POST",
            {"action": "add", "value": "Auditeur web"})
        status_ren, body_ren, _, _ = _json_response(
            base, "/api/options/colleague_roles", "POST",
            {"action": "rename", "value": "Auditeur web",
             "new": "Auditeur web interne"})
        status_used, body_used, _, _ = _json_response(
            base, "/api/colleagues", "POST",
            {"name": "Intervenant Web", "role": "Auditeur web interne",
             "team": "Formation", "active": True})
        status_delete, body_delete, _, _ = _json_response(
            base, "/api/options/colleague_roles", "POST",
            {"action": "delete", "value": "Auditeur web interne"})
        status_colleagues, body_colleagues, _, _ = _json_response(base, "/api/colleagues")
        colleague_rows = ((body_colleagues.get("data") or {}).get("colleagues") or [])
        created_colleague = next((row for row in colleague_rows
                                  if row.get("name") == "Intervenant Web"), {})
        step("options-colleague",
             status_add == 200 and status_ren == 200 and status_used == 200
             and status_delete == 400 and status_colleagues == 200
             and created_colleague.get("role") == "Auditeur web interne",
             f"ajout {status_add}, renommage {status_ren}, fiche {status_used} · "
             f"suppression utilisée refusée {status_delete == 400} · "
             f"rôle relu {created_colleague.get('role', '')}")
        # Suite Plus : lier un dossier Projet Plus depuis le navigateur,
        # écrire la carte commune, reprendre ses tiers puis délier.
        suite_root = os.path.join(ROOT, "_selftest_tmp", "web-suite")
        shutil.rmtree(suite_root, ignore_errors=True)
        os.makedirs(suite_root, exist_ok=True)
        projet_dir = os.path.join(suite_root, "Projet Plus")
        os.makedirs(projet_dir, exist_ok=True)
        with open(os.path.join(projet_dir, "dossier.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"app": "Projet Plus",
                       "settings": {"company": {"name": "Atelier web"}},
                       "partners": [{"id": "PRJ-WEB", "name": "Client Projet Web",
                                     "kind": "customer", "city": "Rennes"}],
                       "projects": [{"id": "P1"}, {"id": "P2"}]}, fh)
        status_suite, body_suite, _, _ = _json_response(base, "/api/suite")
        suite_data = body_suite.get("data") or {}
        suite_code = suite_data.get("code") or ""
        status_link_suite, body_link_suite, _, _ = _json_response(
            base, "/api/suite/links", "POST",
            {"software": "projet", "path": projet_dir, "label": "Projet navigateur"})
        suite_links = body_link_suite.get("links") or []
        link_row = next((row for row in suite_links
                         if row.get("label") == "Projet navigateur"), {})
        marker = suite_plus.read_marker(projet_dir) or {}
        imported = any(p.get("name") == "Client Projet Web"
                       for p in dossier.partners)
        status_sync_suite, body_sync_suite, _, _ = _json_response(
            base, f"/api/suite/links/{urllib.parse.quote(link_row.get('id', ''))}/sync",
            "POST", {})
        status_unlink_suite, body_unlink_suite, _, _ = _json_response(
            base, f"/api/suite/links/{urllib.parse.quote(link_row.get('id', ''))}",
            "DELETE")
        unlinked = not any(row.get("id") == link_row.get("id")
                           for row in ((body_unlink_suite.get("links")) or []))
        step("suite-links",
             status_suite == 200 and bool(suite_code) and status_link_suite == 200
             and marker.get("code") == suite_code and imported
             and status_sync_suite == 200 and status_unlink_suite == 200 and unlinked,
             f"code {suite_code} · lien Projet Plus {status_link_suite} · carte "
             f"{marker.get('code', '')} · tiers repris {imported} · synchro "
             f"{status_sync_suite} · déliaison {status_unlink_suite == 200} "
             f"({unlinked})")
        shutil.rmtree(suite_root, ignore_errors=True)
        # CGV : lecture, enregistrement et export Word.
        status_cgv, body_cgv, _, _ = _json_response(base, "/api/cgv")
        cgv_data = body_cgv.get("data") or {}
        new_text = (cgv_data.get("text") or "") + "\n\nArticle de test web."
        status_save, body_save, _, _ = _json_response(
            base, "/api/cgv", "POST",
            {"title": cgv_data.get("title") or "CGV",
             "text": new_text, "attach_by_default": True})
        saved_cgv = (body_save.get("cgv") or {})
        status_docx, _docx_json, _, docx_body = _json_response(base, "/api/cgv/docx")
        step("cgv",
             status_cgv == 200 and len(cgv_data.get("text") or "") > 1200
             and status_save == 200 and saved_cgv.get("attach_by_default") is True
             and status_docx == 200 and len(docx_body) > 1500,
             f"lecture {status_cgv} ({len(cgv_data.get('text') or '')} caractères) · "
             f"enregistrement {status_save} · attachement "
             f"{saved_cgv.get('attach_by_default')} · Word {status_docx} "
             f"({len(docx_body)} octets)")
        # Identité : NDA, textes libres et absence de RCS pour une micro-entreprise.
        status_id, body_id, _, _ = _json_response(
            base, "/api/settings/company", "POST",
            {"legal_form": "Micro-entreprise", "city": "Cordemais",
             "rcs": "RCS Cordemais 123456789", "nda": "11751234567",
             "doc_header_text": "Assurance décennale AXA 987",
             "doc_footer_text": "Pied libre navigateur"})
        _, boot_after, _, _ = _json_response(base, "/api/bootstrap")
        company_after = ((boot_after.get("data") or {}).get("company") or {})
        identity_ok = bool(
            status_id == 200
            and company_after.get("nda") == "11751234567"
            and company_after.get("doc_header_text") == "Assurance décennale AXA 987"
            and company_after.get("doc_footer_text") == "Pied libre navigateur"
            and not str(company_after.get("rcs") or "").strip()
            and company_after.get("legal_form") == "Micro-entreprise")
        step("company-identity", identity_ok,
             f"NDA relu {company_after.get('nda')!r} · en-tête "
             f"{company_after.get('doc_header_text')!r} · "
             f"RCS vidé {not bool(company_after.get('rcs'))}")
        # Forme juridique libre et client particulier, sur les routes que
        #utilise le navigateur : la forme inconnue doit être conservée, et
        # une facture d'un particulier doit se valider sans SIRET.
        status_free, body_free, _, _ = _json_response(
            base, "/api/settings/company", "POST",
            {"legal_form": "SCIC — forme libre navigateur",
             "rcs": "RCS Nantes 123456789", "capital": "1 000 €"})
        _, boot_free, _, _ = _json_response(base, "/api/bootstrap")
        free_value = (((boot_free.get("data") or {}).get("company") or {})
                      .get("legal_form", ""))
        status_bad, body_bad, _, _ = _json_response(
            base, "/api/partners", "POST",
            {"id": "WEBPART-BAD", "name": "Sans case", "kind": "customer",
             "siret": "123"})
        private_payload = {
            "id": "WEBPART-PRIVE", "name": "Dupont Jean", "kind": "customer",
            "siret": "123", "is_private_individual": True,
            "legal_form": "SCOP — forme libre navigateur",
            "address1": "1 rue des Particuliers", "zip": "44000",
            "city": "Nantes", "country": "France",
            "settlement_mode": "Virement", "payment_term": "30 jours",
        }
        status_private, body_private, _, _ = _json_response(
            base, "/api/partners", "POST", private_payload)
        status_read, body_read, _, _ = _json_response(
            base, "/api/partners/WEBPART-PRIVE")
        private_row = body_read.get("partner") or {}
        status_private_doc, body_private_doc, _, _ = _json_response(
            base, "/api/documents", "POST", {
                "type": 2, "partner_id": "WEBPART-PRIVE",
                "date": model.today().isoformat(),
                "lines": [{"item_id": "WEBSERV", "qty": 1, "vat_rate": 20}],
            })
        private_doc = ((body_private_doc.get("data") or {}).get("document") or {})
        status_validate, body_validate, _, _ = _json_response(
            base, "/api/documents/" + urllib.parse.quote(private_doc.get("id", ""))
            + "/validate", "POST", {})
        status_js, _body_js, _headers_js, js_bytes = _json_response(
            base, "/app.js")
        js_text = js_bytes.decode("utf-8", "replace") if isinstance(js_bytes, bytes) else ""
        ui_fields = ("partner-legal-form-list" in js_text
                     and "is_private_individual" in js_text
                     and "company-legal-form-list" in js_text)
        private_ok = bool(
            status_free == 200 and free_value == "SCIC — forme libre navigateur"
            and status_bad == 400
            and status_private == 200
            and private_row.get("is_private_individual") is True
            and private_row.get("customer_typology") == 2
            and private_row.get("legal_form") == "SCOP — forme libre navigateur"
            and status_read == 200
            and status_private_doc == 200
            and status_validate == 200
            and body_validate.get("ok")
            and status_js == 200 and ui_fields)
        step("legal-form-private", private_ok,
             f"forme libre société {free_value!r} ({status_free}) · fiche sans case "
             f"refusée {status_bad == 400} · particulier accepté sans SIRET "
             f"{status_private == 200} et relu {private_row.get('is_private_individual')} · "
             f"facture validée sans contrôle SIRET {status_validate == 200} / "
             f"réponse {body_validate.get('ok')} · champs navigateur {ui_fields}")

        import_text = (
            "Code;Nom;Adresse;Ville;E-mail;Téléphone;SIRET\n"
            "WEBIMPORT1;Client Importé;1 rue du Web;Nantes;"
            "importe@example.test;02 00 00 00 00;\n"
            "WEBCLI1;Client Web;2 rue de la Paix;Paris;"
            "client@example.test;01 00 00 00 00;\n"
        )
        status_prev, body_prev, _h, _b = _json_response(
            base, "/api/partners/import/preview", "POST", {
                "text": import_text, "has_header": True, "policy": "skip",
            })
        preview = body_prev if isinstance(body_prev, dict) else {}
        preview_summary = preview.get("summary") or {}
        status_denied, body_denied, _h, _b = _json_response(
            base, "/api/partners/import/apply", "POST", {
                "text": import_text, "has_header": True, "policy": "skip",
            })
        status_apply, body_apply, _h, _b = _json_response(
            base, "/api/partners/import/apply", "POST", {
                "text": import_text, "has_header": True, "policy": "skip",
                "mapping": preview.get("mapping") or {}, "confirmed": True,
            })
        applied = body_apply.get("result") or {}
        imported_partner = dossier.partner("WEBIMPORT1") or {}
        import_ok = bool(
            status_prev == 200
            and preview_summary.get("new") == 1
            and preview_summary.get("skipped") == 1
            and preview_summary.get("duplicates") == 1
            and preview.get("fields") and preview.get("policies")
            and status_denied == 400
            and status_apply == 200 and applied.get("created") == 1
            and applied.get("skipped") == 1
            and imported_partner.get("city") == "Nantes"
            and "openClientImport" in js_text
            and "partners/import/preview" in js_text)
        step("partner-import", import_ok,
             f"aperçu {preview_summary.get('new')} nouvelle(s) / "
             f"{preview_summary.get('skipped')} ignorée(s) / "
             f"{preview_summary.get('duplicates')} doublon(s) · refus sans "
             f"confirmation {status_denied == 400} · import {applied.get('created')} "
             f"création(s) et {applied.get('skipped')} doublon(s) ignoré(s) · "
             f"fiche {imported_partner.get('id', '')} en {imported_partner.get('city', '')}")
        # Import d'un vrai fichier .xlsx dans le navigateur, puis export de la
        # liste clients réimportable telle quelle.
        temp_files = []
        try:
            fd, import_path = tempfile.mkstemp(suffix=".xlsx", prefix="web-import-")
            os.close(fd)
            temp_files.append(import_path)
            xlsx.write_table(
                import_path,
                ["Code", "Nom", "Ville", "Statut", "Remise %"],
                [["WEBFILE1", "Client Fichier", "Lyon", "Actif", "15"],
                 ["WEBCLI1", "Client Web", "Marseille", "Actif", "5"]],
                name="Clients", title="Clients")
            with open(import_path, "rb") as handle:
                file_b64 = base64.b64encode(handle.read()).decode("ascii")
            status_file, body_file, _h, _b = _json_response(
                base, "/api/partners/import/file/preview", "POST", {
                    "file_b64": file_b64, "filename": "clients.xlsx",
                    "has_header": True, "policy": "update",
                })
            file_preview = body_file if isinstance(body_file, dict) else {}
            file_mapping = file_preview.get("mapping") or {}
            status_file_apply, body_file_apply, _h, _b = _json_response(
                base, "/api/partners/import/apply", "POST", {
                    "file_b64": file_b64, "filename": "clients.xlsx",
                    "has_header": True, "policy": "update",
                    "mapping": file_mapping, "confirmed": True,
                })
            file_applied = body_file_apply.get("result") or {}
            file_client = dossier.partner("WEBCLI1") or {}
            new_file_client = dossier.partner("WEBFILE1") or {}
            export_status, export_body, export_headers, export_bytes = _json_response(
                base, "/api/export/xlsx?table=customers")
            if isinstance(export_body, (bytes, bytearray)):
                export_raw = bytes(export_body)
            elif isinstance(export_bytes, (bytes, bytearray)):
                export_raw = bytes(export_bytes)
            else:
                export_raw = b""
            fd, export_path = tempfile.mkstemp(suffix=".xlsx", prefix="web-export-")
            os.close(fd)
            temp_files.append(export_path)
            with open(export_path, "wb") as handle:
                handle.write(export_raw)
            exported = client_import.read_table(export_path, auto_sheet=True)
            exported_preview = client_import.build_preview(
                dossier, exported.get("headers") or [],
                exported.get("rows") or [],
                client_import.guess_mapping(exported.get("headers") or []),
                {"policy": "update"})
            file_ok = bool(
                status_file == 200
                and file_preview.get("summary", {}).get("new") == 1
                and file_preview.get("summary", {}).get("updates") == 1
                and status_file_apply == 200
                and file_applied.get("created") == 1
                and file_applied.get("updated") == 1
                and file_client.get("city") == "Marseille"
                and new_file_client.get("discount") == 15
                and export_status == 200 and export_raw.startswith(b"PK")
                and exported.get("sheet_name") == "Clients"
                and "name" in client_import.guess_mapping(
                    exported.get("headers") or []).values()
                and not exported_preview.get("fatal")
                and "ci-file" in js_text and "file_b64" in js_text)
            step("partner-import-file", file_ok,
                 f"fichier Excel lu ({file_preview.get('summary', {}).get('rows', 0)} "
                 f"ligne(s)) · aperçu {file_preview.get('summary', {}).get('new', 0)} "
                 f"nouvelle(s) / {file_preview.get('summary', {}).get('updates', 0)} "
                 f"mise(s) à jour · import {file_applied.get('created', 0)} créé(s), "
                 f"{file_applied.get('updated', 0)} mis à jour · WEBCLI1 "
                 f"{file_client.get('city', '')}, WEBFILE1 remise "
                 f"{new_file_client.get('discount', '')} · export clients "
                 f"{len(export_raw)} octets, feuille {exported.get('sheet_name', '')}, "
                 f"réimportable {not exported_preview.get('fatal')} · interface "
                 f"fichier {'ci-file' in js_text and 'file_b64' in js_text}")
            # Suppression de plusieurs fiches : refus sans confirmation, puis
            # suppression des fiches libres et archivage d'une fiche utilisée.
            for partner_id, partner_name in (
                    ("WEBDEL1", "Web suppression 1"),
                    ("WEBDEL2", "Web suppression 2")):
                _json_response(base, "/api/partners", "POST", {
                    "id": partner_id, "name": partner_name,
                    "kind": "customer", "active_state": 0})
            status_no_confirm, _body_no, _h, _b = _json_response(
                base, "/api/partners/bulk-delete", "POST",
                {"ids": ["WEBDEL1"]})
            status_bulk, body_bulk, _h, _b = _json_response(
                base, "/api/partners/bulk-delete", "POST",
                {"ids": ["WEBDEL1", "WEBDEL2"], "confirmed": True})
            bulk_result = (body_bulk or {}).get("result") or {}
            bulk_ok = bool(
                status_no_confirm == 400
                and status_bulk == 200
                and bulk_result.get("deleted") == 2
                and dossier.partner("WEBDEL1") is None
                and dossier.partner("WEBDEL2") is None)
            # Une fiche citée par une échéance ne peut pas disparaître :
            # elle est archivée, son historique reste lisible.
            dossier.save_partner({
                "id": "WEBDELUSED", "name": "Web fiche utilisée",
                "kind": "customer", "active_state": 0}, None)
            dossier.data.setdefault("commitments", []).append({
                "partner_id": "WEBDELUSED", "due_date": "2026-01-01",
                "amount": 10})
            status_used, body_used, _h, _b = _json_response(
                base, "/api/partners/bulk-delete", "POST",
                {"ids": ["WEBDELUSED"], "confirmed": True})
            used_result = (body_used or {}).get("result") or {}
            used_ok = bool(
                status_used == 200
                and used_result.get("archived") == 1
                and (dossier.partner("WEBDELUSED") or {}).get("archived"))
            dossier.data["commitments"] = [
                row for row in dossier.data.get("commitments", [])
                if row.get("partner_id") != "WEBDELUSED"]
            dossier.partners[:] = [
                p for p in dossier.partners if p.get("id") != "WEBDELUSED"]
            dossier.save()
            step("partner-bulk-delete", bool(
                    bulk_ok and used_ok
                    and "partner-bulk-delete" in js_text
                    and "/api/partners/bulk-delete" in js_text),
                 f"refus sans confirmation {status_no_confirm == 400} · "
                 f"{bulk_result.get('deleted', 0)} fiche(s) libre(s) supprimée(s) "
                 f"{bulk_ok} · fiche utilisée archivée {used_ok} · bouton et route "
                 f"dans l'interface {'partner-bulk-delete' in js_text}")
        finally:
            for temp_path in temp_files:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
    except Exception as exc:
        import traceback
        traceback.print_exc()
        step("exception", False, f"{type(exc).__name__}: {exc}")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)

    result = {"version": 1, "steps": steps}
    if output_path:
        output_path = os.path.abspath(output_path)
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=1)
    return result


# ---------------------------------------------------------------------------
# lancement
# ---------------------------------------------------------------------------
def run_server(host="127.0.0.1", port=8765, dossier_path=None, password="",
               demo=False, verbose=False):
    dossier = load_dossier(dossier_path, demo=demo)
    server = GestionPlusServer((host, int(port)), dossier,
                              password=password, verbose=verbose)
    url_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{url_host}:{server.server_address[1]}/"
    print(f"Gestion Plus \u2014 interface navigateur : {url}")
    print(f"Dossier : {dossier.path}")
    if password:
        print("Protection : mot de passe HTTP Basic actif.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArr\u00eat demand\u00e9.")
    finally:
        server.server_close()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Gestion Plus - interface navigateur")
    parser.add_argument("--host", default=os.environ.get("COMPTA_PLUS_WEB_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("COMPTA_PLUS_WEB_PORT", "8765")))
    parser.add_argument("--dossier", default=None)
    parser.add_argument("--password", default=os.environ.get("COMPTA_PLUS_WEB_PASSWORD", ""))
    parser.add_argument("--demo", action="store_true",
                        help="ouvre le dossier de d\u00e9monstration en m\u00e9moire")
    parser.add_argument("--self-test", default=None,
                        help="teste l'API et \u00e9crit le r\u00e9sultat JSON")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        result = run_self_test(args.self_test)
        print(json.dumps(result, ensure_ascii=True))
        return 0 if all(s.get("passed") for s in result["steps"]) else 1
    return run_server(host=args.host, port=args.port, dossier_path=args.dossier,
                      password=args.password, demo=args.demo, verbose=args.verbose)


if __name__ == "__main__":
    raise SystemExit(main())
