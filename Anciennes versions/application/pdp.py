# -*- coding: utf-8 -*-
"""Connexion aux plateformes de dématérialisation partenaires (PDP).

Gestion Plus produit un XML Factur-X conforme (facture ou avoir). Ce module
ajoute le maillon manquant : le dossier choisit sa PDP, saisit l'URL API et son
jeton, teste la liaison, puis dépose la pièce. Les API des PDP sont différentes ;
le connecteur générique envoie donc un JSON documenté, avec le XML Factur-X en
Base64 et les métadonnées utiles, à l'URL fournie par la plateforme. Aucune
adresse, aucun identifiant et aucun secret n'est imposé par le programme.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request

import model

# Les plateformes réellement choisies par les entreprises françaises. Le libellé
# sert au paramétrage ; l'URL et les identifiants sont toujours fournis par la
# PDP elle-même, car ils dépendent du contrat et de l'environnement (test/prod).
PROVIDERS = [
    {"id": "shine", "label": "PA Shine (EBP)"},
    {"id": "qonto", "label": "Qonto"},
    {"id": "tiime", "label": "Tiime"},
    {"id": "pennylane", "label": "Pennylane"},
    {"id": "sage", "label": "Sage"},
    {"id": "cegid", "label": "Cegid"},
    {"id": "docoon", "label": "Docoon"},
    {"id": "generix", "label": "Generix"},
    {"id": "custom", "label": "Autre PDP (API générique)"},
]

PROFILES = {
    "BASIC": "Factur-X BASIC (EN 16931 simplifié)",
    "EN16931": "Factur-X / EN 16931 complet",
}


class PDPError(RuntimeError):
    """Erreur lisible par l'écran de facturation électronique."""


def providers():
    return list(PROVIDERS)


def provider_labels():
    return [item["label"] for item in PROVIDERS]


def provider_by_label(label):
    for item in PROVIDERS:
        if item["label"] == label:
            return item
    return PROVIDERS[-1]


def provider_by_id(provider_id):
    for item in PROVIDERS:
        if item["id"] == provider_id:
            return item
    return PROVIDERS[0]


def config(dossier):
    return dossier.settings.setdefault("e_invoicing", {})


def issues(conf):
    """Contrôles de paramétrage, sans appel réseau."""
    conf = conf or {}
    problems = []
    if not conf.get("enabled"):
        problems.append("La facturation électronique n'est pas activée.")
    label = model._text(conf.get("provider_label") or provider_by_id(conf.get("provider")).get("label"))
    if not label:
        problems.append("Choisissez votre plateforme PDP.")
    endpoint = model._text(conf.get("endpoint"))
    if not endpoint:
        problems.append("Renseignez l'URL API fournie par votre PDP.")
    else:
        parsed = urllib.parse.urlparse(endpoint)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            problems.append("L'URL API n'est pas une adresse HTTP(S) valide.")
    if not model._text(conf.get("company_id")):
        problems.append("Renseignez l'identifiant de l'entreprise sur la PDP.")
    if not model._text(conf.get("token")):
        problems.append("Renseignez le jeton ou la clé API fourni par la PDP.")
    return problems


def _headers(conf):
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "GestionPlus/1.0 (PDP connector)",
        "X-PDP-Provider": model._text(conf.get("provider")) or "custom",
        "X-Company-Id": model._text(conf.get("company_id")),
    }
    token = model._text(conf.get("token"))
    if token:
        headers["Authorization"] = "Bearer " + token
    return headers


def _read_response(response):
    raw = response.read().decode("utf-8", "replace")
    try:
        return json.loads(raw) if raw.strip() else {}
    except ValueError:
        return {"raw": raw}


def test_connection(conf, timeout=20):
    """Teste l'URL de la PDP sans envoyer de facture.

    Une réponse 401/403 prouve que le service répond mais que le jeton doit être
    vérifié ; une réponse 2xx prouve la liaison. Les autres codes sont rendus
    avec leur signification, sans être transformés en faux succès.
    """
    problems = issues(conf)
    if problems:
        raise PDPError(" ; ".join(problems))
    request = urllib.request.Request(model._text(conf.get("endpoint")),
                                     headers=_headers(conf), method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = _read_response(response)
            return {"ok": True, "status_code": response.status, "reachable": True,
                    "message": f"PDP joignable (HTTP {response.status}).", "response": payload}
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"ok": False, "status_code": exc.code, "reachable": True,
                    "message": (f"La PDP répond (HTTP {exc.code}) mais refuse le jeton. "
                                "Vérifiez la clé API et l'environnement Test/Production."),
                    "response": {}}
        return {"ok": False, "status_code": exc.code, "reachable": True,
                "message": f"La PDP répond avec le code HTTP {exc.code}. Vérifiez l'URL API.",
                "response": {}}
    except urllib.error.URLError as exc:
        raise PDPError(f"PDP injoignable : {exc.reason}. Vérifiez l'URL, le réseau et le pare-feu.") from exc
    except OSError as exc:
        raise PDPError(f"Connexion à la PDP impossible : {exc}") from exc


def build_payload(dossier, doc, xml_path, conf, filename=None):
    """Construit le dépôt JSON générique (métadonnées + XML Factur-X)."""
    with open(xml_path, "rb") as handle:
        xml_bytes = handle.read()
    digest = hashlib.sha256(xml_bytes).hexdigest()
    totals = dossier.document_total(doc)
    partner = dossier.partner(doc.get("partner_id")) or {}
    company = dossier.company
    payload = {
        "format": "factur-x",
        "profile": model._text(conf.get("profile", "BASIC")) or "BASIC",
        "environment": model._text(conf.get("environment", "Test")) or "Test",
        "company_id": model._text(conf.get("company_id")),
        "invoice": {
            "number": doc.get("number", ""),
            "date": doc.get("date", ""),
            "due_date": doc.get("due_date", ""),
            "type": int(doc.get("type", 0) or 0),
            "flow": doc.get("flow", "sale"),
            "currency": "EUR",
            "amounts": {
                "ht": totals.get("amount_ht", 0),
                "vat": totals.get("vat", 0),
                "ttc": totals.get("amount_ttc", 0),
                "due": totals.get("net_to_pay", 0),
            },
            "seller": {
                "name": company.get("name", ""),
                "siret": company.get("siret", ""),
                "vat_number": company.get("vat_number", ""),
            },
            "buyer": {
                "name": partner.get("name", ""),
                "siret": partner.get("siret", ""),
                "vat_number": partner.get("vat_number", ""),
            },
            "origin_number": doc.get("origin_number", ""),
            "buyer_reference": doc.get("buyer_reference", ""),
        },
        "facturx": {
            "filename": filename or (str(doc.get("number") or "facture") + ".xml"),
            "sha256": digest,
            "size": len(xml_bytes),
            "content_base64": base64.b64encode(xml_bytes).decode("ascii"),
        },
    }
    return payload


def send_invoice(conf, dossier, doc, xml_path, timeout=45):
    """Dépose le XML Factur-X sur l'API de la PDP choisie.

    Retourne un dictionnaire ``ok``, ``status_code``, ``reference`` et
    ``message``. Toute erreur réseau ou refus de la PDP est remontée : le
    programme ne marque jamais une pièce comme déposée sans réponse du service.
    """
    problems = issues(conf)
    if problems:
        raise PDPError(" ; ".join(problems))
    if int(doc.get("type", 0)) not in (2, 9):
        raise PDPError("Seules les factures et les avoirs peuvent être transmis à la PDP.")
    if not model._text(doc.get("number")) or str(doc.get("number")).startswith("TMP"):
        raise PDPError("Validez la pièce pour obtenir son numéro définitif avant l'envoi.")
    payload = build_payload(dossier, doc, xml_path, conf)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(model._text(conf.get("endpoint")), data=data,
                                     headers=_headers(conf), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = _read_response(response)
            reference = _find_reference(body)
            return {
                "ok": True, "status_code": response.status, "reference": reference,
                "message": f"Pièce déposée sur {conf.get('provider_label', 'la PDP')} "
                           f"(HTTP {response.status}).",
                "response": body, "sent_at": dt.datetime.now().isoformat(timespec="seconds"),
            }
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = _read_response(exc)
            detail = (body.get("message") or body.get("error") or body.get("detail") or
                      body.get("raw") or "")
        except Exception:
            detail = ""
        raise PDPError(f"La PDP a refusé la pièce (HTTP {exc.code}). "
                       + (str(detail)[:500] if detail else "Vérifiez l'URL, le jeton et le contrat.")) from exc
    except urllib.error.URLError as exc:
        raise PDPError(f"PDP injoignable : {exc.reason}. Vérifiez l'URL, le réseau et le pare-feu.") from exc
    except OSError as exc:
        raise PDPError(f"Envoi à la PDP impossible : {exc}") from exc


def _find_reference(body):
    if not isinstance(body, dict):
        return ""
    for key in ("reference", "id", "invoice_id", "document_id", "number", "external_id"):
        value = body.get(key)
        if value:
            return str(value)
    for container in ("data", "invoice", "document", "result"):
        nested = body.get(container)
        if isinstance(nested, dict):
            for key in ("reference", "id", "invoice_id", "document_id", "number"):
                value = nested.get(key)
                if value:
                    return str(value)
    return ""


def result_label(result):
    if not result:
        return ""
    if result.get("ok"):
        return result.get("message", "Pièce déposée.")
    return result.get("message", "Envoi non confirmé.")
