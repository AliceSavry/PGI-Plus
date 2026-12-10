# -*- coding: utf-8 -*-
"""Document — studio de documents de Gestion Plus.

Ce module est une réimplémentation indépendante, en Python, d'un traitement de
texte orienté gestion : modèles, courriers, contrats, relances, publipostage,
export .docx / PDF / HTML. Il s'inspire de l'ergonomie de Document
(https://github.com/storytold/wordcraft, ArtCraft, MIT OR Apache-2.0) sans
recopier son code ni ses ressources. Aucune dépendance externe n'est requise.

Le document est une suite de paragraphes ; chaque paragraphe porte un style,
un alignement et des segments (runs) avec leur mise en forme. Cette structure
se prête à la fois à l'éditeur Tk, au PDF A4 et au DOCX OOXML.
"""
from __future__ import annotations

import copy
import datetime as dt
import html
import io
import os
import re
import unicodedata
import uuid
import zipfile
from xml.sax.saxutils import escape as xml_escape

import doc_design as dd
import model
import model as model_module

APP = "Gestion Plus"
MODULE = "Document"
DATA_KEY = "wordcraft_docs"
META_KEY = "wordcraft_meta"
PAGE_W = dd.A4_W
PAGE_H = dd.A4_H
# WordCraft 0.20.1, SectionProps::default (crates/doc/src/section.rs) : marges
# de 72 pt = 1 pouce = 25,4 mm, en-tête et pied à 36 pt. La page reste A4
# (595,28 x 841,89 pt) pour les documents français de Gestion Plus.
DEFAULT_MARGIN = 72.0
DEFAULT_MARGIN_MM = 25.4
DEFAULT_HEADER_FOOTER = 36.0
# WordCraft 0.20.1, StyleSheet::builtin : corps Aptos 12 pt, titres Aptos Display.
BODY_FONT = "Aptos"
HEADING_FONT = "Aptos Display"
HEADING_BLUE = "#0F4761"
# Jeux de styles proposés par WordCraft 0.20.1 (galerie « Styles », chaîne
# « CraftAptos DisplayAptosStudioGeorgiaGalleryHelvetica NeueAtelier… »).
STYLE_SETS = ["Craft", "Aptos", "Studio", "Georgia", "Gallery", "Helvetica Neue",
              "Atelier", "Palatino", "Darkroom", "Futura", "Avenir Next",
              "Sketchbook", "Gill Sans"]
PAGE_BREAK = "\f"
PAGE_BREAK_LABEL = "··········  saut de page  ··········"
STATUSES = ["Brouillon", "Finalisé", "Archivé"]
KINDS = [
    ("document", "Document"),
    ("courrier", "Courrier"),
    ("contrat", "Contrat"),
    ("relance", "Relance"),
    ("attestation", "Attestation"),
    ("avenant", "Avenant"),
    ("modele", "Modèle"),
]
KIND_LABELS = dict(KINDS)
STYLE_LABELS = [
    ("body", "Normal"),
    ("title", "Titre"),
    ("subtitle", "Sous-titre"),
    ("h1", "Titre 1"),
    ("h2", "Titre 2"),
    ("h3", "Titre 3"),
    ("quote", "Citation"),
    ("signature", "Signature"),
    ("bullet", "Puce"),
    ("numbered", "Numérotation"),
]
STYLE_FROM_LABEL = {label: key for key, label in STYLE_LABELS}
FONT_CHOICES = ["Aptos", "Aptos Display", "Calibri", "Georgia", "Times New Roman",
                "Segoe UI", "Arial", "Courier New"]
SIZE_CHOICES = ["8", "9", "10", "11", "12", "14", "16", "18", "20", "24", "28"]
MARGIN_PRESETS = {"Normale (2,54 cm)": 72.0, "Étroite (1,27 cm)": 36.0,
                  "Modérée (2,54 / 1,91 cm)": 72.0, "Large (5,08 cm)": 144.0}

# ---------------------------------------------------------------------------
# Charte graphique commune à tous les documents Document
# ---------------------------------------------------------------------------
BRAND_KEY = "wordcraft_brand"
DEFAULT_BRAND = {
    "font": BODY_FONT,
    "base_size": 12.0,
    "accent": "#14263D",
    "header_style": "band",
    "header": "{{societe.nom}}",
    "header_note": "{{societe.adresse}} · {{societe.cpville}}",
    "footer": "{{societe.nom}} · {{societe.siret}} · {{societe.cpville}}",
    "show_logo": True,
    "logo_path": "",
    "show_header": True,
    "show_footer": True,
    "margin_mm": DEFAULT_MARGIN_MM,
}
HEADER_STYLES = [("band", "Bandeau société (comme les factures)"),
                 ("minimal", "Sobre, sans bandeau"),
                 ("split", "Deux colonnes")]



# ---------------------------------------------------------------------------
# Fabriques de paragraphes et de segments
# ---------------------------------------------------------------------------
def run(text="", bold=False, italic=False, underline=False, color="", size=0,
        font="", strike=False):
    return {"text": str(text), "bold": bool(bold), "italic": bool(italic),
            "underline": bool(underline), "strike": bool(strike),
            "color": str(color or ""), "size": int(size or 0), "font": str(font or "")}


def para(text="", style="body", align="left", bold=False, italic=False,
         underline=False, color="", size=0, font="", strike=False):
    paragraphs = []
    for index, line in enumerate(str(text).split("\n")):
        paragraphs.append({
            "style": style, "align": align,
            "runs": [run(line, bold=bold, italic=italic, underline=underline,
                         color=color, size=size, font=font, strike=strike)] if line else [],
        })
    return paragraphs


def block(text="", style="body", align="left", **kw):
    return para(text, style=style, align=align, **kw)[0]


def template_body(*items):
    out = []
    for item in items:
        if isinstance(item, list):
            out.extend(item)
        elif isinstance(item, dict):
            out.append(item)
        else:
            out.extend(para(str(item)))
    return out


# ---------------------------------------------------------------------------
# Champs de fusion
# ---------------------------------------------------------------------------
FIELD_GROUPS = [
    ("Société", [
        ("societe.nom", "Raison sociale"), ("societe.adresse", "Adresse"),
        ("societe.cpville", "Code postal et ville"), ("societe.siret", "SIRET"),
        ("societe.tva", "TVA intracommunautaire"), ("societe.rcs", "RCS"),
        ("societe.telephone", "Téléphone"), ("societe.email", "E-mail"),
        ("societe.iban", "IBAN"), ("societe.bic", "BIC"),
        ("societe.gerant", "Gérant / signataire"),
    ]),
    ("Tiers", [
        ("client.code", "Code tiers"), ("client.nom", "Nom du tiers"),
        ("client.adresse", "Adresse"), ("client.cpville", "Code postal et ville"),
        ("client.contact", "Contact"), ("client.email", "E-mail"),
        ("client.siret", "SIRET"), ("client.tva", "TVA"),
        ("client.encours", "Encours autorisé"), ("client.solde", "Solde dû"),
    ]),
    ("Pièce", [
        ("document.numero", "Numéro"), ("document.type", "Type"),
        ("document.date", "Date"), ("document.echeance", "Échéance"),
        ("document.ht", "Total HT"), ("document.tva", "TVA"),
        ("document.ttc", "Total TTC"), ("document.solde", "Restant dû"),
        ("document.validite", "Validité du devis"),
        ("document.objet", "Objet"),
    ]),
    ("Date et dossier", [
        ("date_longue", "Date en toutes lettres"), ("date_courte", "Date"),
        ("annee", "Année"), ("contrat.numero", "Numéro de contrat"),
        ("relance.niveau", "Niveau de relance"), ("relance.retard", "Jours de retard"),
        ("relance.taux", "Taux des pénalités (%)"), ("relance.indemnite", "Indemnité forfaitaire"),
        ("relance.mode", "Mode d'envoi"),
    ]),
]
FIELD_LABELS = {token: label for _group, rows in FIELD_GROUPS for token, label in rows}
TOKEN_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")


def _text(value):
    return str(value or "").strip()


def _inline(*parts):
    return " ".join(str(part).strip() for part in parts if _text(part))


def _address(partner):
    if not isinstance(partner, dict):
        return ""
    return "\n".join(part for part in (
        _text(partner.get("address1")), _text(partner.get("address2")),
        _inline(partner.get("zip"), partner.get("city"))) if part)


def _contact(partner, contact_id=None):
    """Contact destinataire : celui choisi, sinon le premier de la fiche."""
    if not isinstance(partner, dict):
        return ""
    chosen = model.partner_contact(partner, contact_id)
    if not chosen:
        return _text(partner.get("email"))
    name = model.contact_display(chosen)
    return name or _text(chosen.get("email")) or _text(partner.get("email"))


def _company_address(company):
    return "\n".join(part for part in (
        _text(company.get("address1")), _text(company.get("address2")),
        _inline(company.get("zip"), company.get("city"))) if part)


SUBCONTRACT_ROLES = ("sous_traitant", "donneur_ordres")
SUBCONTRACT_ROLE_LABELS = {
    "sous_traitant": "client donneur d'ordres · notre société sous-traitante",
    "donneur_ordres": "notre société donneur d'ordres · client sous-traitant",
}


def normalise_subcontract_role(value):
    """Rôle de notre société : sous-traitant (défaut) ou donneur d'ordres."""
    text = str(value or "").strip().lower().replace("'", "_").replace(" ", "_")
    if text in ("donneur_ordres", "donneur_d_ordres", "donneur", "client",
                "entrepreneur"):
        return "donneur_ordres"
    return "sous_traitant"


def _company_party(company):
    company = company or {}
    return {
        "nom": _text(company.get("name")) or APP,
        "adresse": _company_address(company),
        "cpville": _inline(company.get("zip"), company.get("city")),
        "siret": _text(company.get("siret")),
        "tva": _text(company.get("vat_number")),
        "gerant": _text(company.get("manager")) or "La direction",
        "email": _text(company.get("email")),
    }


def _partner_party(partner):
    partner = partner or {}
    contact = model.partner_contact(partner, "") if partner else None
    name = _text(partner.get("name")) or "Le client"
    return {
        "nom": name,
        "adresse": _address(partner),
        "cpville": _inline(partner.get("zip"), partner.get("city")),
        "siret": _text(partner.get("siret")),
        "tva": _text(partner.get("vat_number")),
        "gerant": (model.contact_display(contact) if contact else "") or name,
        "email": _text(partner.get("email")),
    }


def subcontract_role_values(dossier, partner=None, our_role="sous_traitant"):
    """Identités des deux parties, selon le rôle de notre société.

    Par défaut le client est le donneur d'ordres et notre société est le
    sous-traitant. ``our_role="donneur_ordres"`` inverse les deux rôles.
    """
    role = normalise_subcontract_role(our_role)
    company = ((dossier.settings.get("company") if dossier else {}) or {})
    company_party = _company_party(company)
    partner_party = _partner_party(partner)
    if role == "donneur_ordres":
        sous_traitant, donneur_ordres = partner_party, company_party
    else:
        sous_traitant, donneur_ordres = company_party, partner_party
    values = {
        "sous_traitance.notre_role": role,
        "sous_traitance.role_label": SUBCONTRACT_ROLE_LABELS[role],
        "sous_traitance.sous_traitant_nom": sous_traitant["nom"],
        "sous_traitance.donneur_ordres_nom": donneur_ordres["nom"],
    }
    for prefix, party in (("partie.sous_traitant", sous_traitant),
                          ("partie.donneur_ordres", donneur_ordres)):
        for key, value in party.items():
            values["%s.%s" % (prefix, key)] = value
    return values


def _date_long(value):
    date = model.parse_date(value, model.today())
    months = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
              "août", "septembre", "octobre", "novembre", "décembre"]
    return f"{date.day} {months[date.month - 1]} {date.year}"


def _document_balance(dossier, doc):
    if not isinstance(doc, dict):
        return 0.0
    doc_id = doc.get("id")
    number = doc.get("number")
    total = 0.0
    for commitment in (dossier.data.get("commitments") or []):
        if doc_id and commitment.get("doc_id") == doc_id:
            total += float(commitment.get("remaining") or 0)
        elif not doc_id and number and commitment.get("doc_number") == number:
            total += float(commitment.get("remaining") or 0)
    return total


def merge_values(dossier, doc=None, partner=None, extra=None, contact_id=None):
    """Valeurs courantes des champs de fusion, sans jamais inventer un tiers."""
    company = (dossier.settings.get("company") if dossier else {}) or {}
    partner = partner or ((dossier.partner(doc.get("partner_id")) if dossier and doc else None))
    wanted_contact = (contact_id if contact_id is not None
                      else (doc or {}).get("contact_id"))
    contact = model.partner_contact(partner, wanted_contact) if partner else None
    company_name = _text(company.get("name")) or APP
    values = {
        "societe.nom": company_name,
        "societe.adresse": _company_address(company),
        "societe.cpville": _inline(company.get("zip"), company.get("city")),
        "societe.siret": _text(company.get("siret")),
        "societe.tva": _text(company.get("vat_number")),
        "societe.rcs": _text(company.get("rcs")),
        "societe.telephone": _text(company.get("phone")),
        "societe.email": _text(company.get("email")),
        "societe.iban": _text(company.get("iban")),
        "societe.bic": _text(company.get("bic")),
        "societe.gerant": _text(company.get("manager")),
        "societe.ville": _text(company.get("city")),
        "date_longue": _date_long(model.today()),
        "date_courte": model.fr_date(model.today()),
        "annee": str(model.today().year),
        "contrat.numero": "",
        "relance.niveau": "",
        "relance.retard": "",
        "client.code": "",
        "client.nom": "",
        "client.adresse": "",
        "client.cpville": "",
        "client.contact": "",
        "client.contact.nom": "",
        "client.contact.fonction": "",
        "client.contact.email": "",
        "client.contact.telephone": "",
        "client.contact.civilite": "",
        "client.email": "",
        "client.siret": "",
        "client.tva": "",
        "client.encours": model.money(0),
        "client.solde": model.money(0),
        "document.numero": "",
        "document.type": "",
        "document.date": "",
        "document.echeance": "",
        "document.ht": model.money(0),
        "document.tva": model.money(0),
        "document.ttc": model.money(0),
        "document.solde": model.money(0),
        "document.objet": "",
        "document.validite": "",
    }
    if partner:
        contact_name = model.contact_display(contact) if contact else ""
        values.update({
            "client.code": _text(partner.get("id")),
            "client.nom": _text(partner.get("name")),
            "client.adresse": _address(partner),
            "client.cpville": _inline(partner.get("zip"), partner.get("city")),
            "client.contact": contact_name,
            "client.contact.nom": (str(contact.get("name") or "").strip()
                                   if contact else ""),
            "client.contact.fonction": (str(contact.get("function") or "").strip()
                                        if contact else ""),
            "client.contact.email": (str(contact.get("email") or "").strip()
                                     if contact else ""),
            "client.contact.telephone": (str(contact.get("phone") or contact.get("mobile")
                                             or "").strip() if contact else ""),
            "client.contact.civilite": (str(contact.get("civility") or "").strip()
                                        if contact else ""),
            "client.email": _text(partner.get("email")),
            "client.siret": _text(partner.get("siret")),
            "client.tva": _text(partner.get("vat_number")),
            "client.encours": model.money(partner.get("allowed_amount") or 0),
            "client.solde": model.money(_document_balance(dossier, doc) if doc else 0),
        })
    values.update(subcontract_role_values(
        dossier, partner, (extra or {}).get("sous_traitance.notre_role", "sous_traitant")))
    if doc:
        totals = doc.get("totals") or {}
        if not totals and dossier:
            try:
                totals = dossier.recalc(doc)
            except Exception:
                totals = {}
        values.update({
            "document.numero": _text(doc.get("number")) or "brouillon",
            "document.type": model.doc_type_label(int(doc.get("type") or 0)),
            "document.date": model.fr_date(doc.get("date")),
            "document.echeance": model.fr_date(doc.get("due_date")),
            "document.ht": model.money(totals.get("amount_ht") or doc.get("amount_ht") or 0),
            "document.tva": model.money(totals.get("vat_amount") or doc.get("vat_amount") or 0),
            "document.ttc": model.money(totals.get("amount_ttc") or doc.get("amount_ttc") or 0),
            "document.solde": model.money(_document_balance(dossier, doc)),
            "document.objet": _text(doc.get("reference")) or _text(doc.get("subject")),
            "document.validite": model.fr_date(model.quote_validity_date(doc)),
        })
        values["contrat.numero"] = (_text(doc.get("number")) or
                                    _text(doc.get("id"))[:12].upper())
        values["client.solde"] = values["document.solde"]
    for key, value in (extra or {}).items():
        if key in values or str(key).startswith(("relance.", "contrat.", "document.",
                                                 "sous_traitance.", "partie.")):
            values[str(key)] = str(value)
    return values


def resolve(text, dossier, doc=None, partner=None, extra=None, blank="—",
            contact_id=None):
    values = merge_values(dossier, doc, partner, extra, contact_id)

    def repl(match):
        token = match.group(1)
        value = values.get(token)
        return value if value not in (None, "") else blank
    return TOKEN_RE.sub(repl, str(text or ""))


def resolve_paragraphs(paragraphs, dossier, doc=None, partner=None, extra=None,
                       contact_id=None):
    out = copy.deepcopy(paragraphs or [])
    for paragraph in out:
        for item in paragraph.get("runs") or []:
            item["text"] = resolve(item.get("text", ""), dossier, doc, partner, extra,
                                   contact_id=contact_id)
    return out


def paragraph_text(paragraph):
    return "".join(item.get("text", "") for item in (paragraph.get("runs") or []))


def plain_text(doc, resolve_tokens=False, dossier=None):
    paragraphs = doc.get("paragraphs") or []
    if resolve_tokens and dossier is not None:
        partner = dossier.partner(doc.get("partner_id"))
        linked = dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
        paragraphs = resolve_paragraphs(paragraphs, dossier, linked, partner,
                                        doc.get("merge_extra") or {})
    out = []
    for paragraph in paragraphs:
        text = paragraph_text(paragraph)
        if paragraph.get("style") == "pagebreak" or text == PAGE_BREAK:
            out.append("")
            continue
        style = paragraph.get("style", "body")
        prefix = ""
        if style == "bullet":
            prefix = "• "
        elif style == "numbered":
            prefix = "1. "
        out.append(prefix + text)
    return "\n".join(out)


def words(text):
    return len(re.findall(r"[0-9A-Za-zÀ-ÖØ-öø-ÿ'’_-]+", str(text or "")))


def stats(doc):
    text = plain_text(doc)
    return {
        "words": words(text),
        "characters": len(text),
        "paragraphs": len([p for p in (doc.get("paragraphs") or [])
                           if paragraph_text(p).strip()]),
        "pages": max(1, (len(text) + 2399) // 2400),
    }


# ---------------------------------------------------------------------------
# Modèles fournis
# ---------------------------------------------------------------------------
def _letter_head():
    return [
        block("{{societe.nom}}", "body", bold=True, size=11),
        block("{{societe.adresse}}", "body", size=9, color="#6F7F91"),
        block("{{societe.cpville}}", "body", size=9, color="#6F7F91"),
        block("{{societe.telephone}}  ·  {{societe.email}}", "body", size=9, color="#6F7F91"),
        block(""),
    ]


def _recipient(extra_title=""):
    return [
        block(extra_title or "À l'attention de {{client.contact}}", "body", size=9, color="#6F7F91"),
        block("{{client.nom}}", "body", bold=True),
        block("{{client.adresse}}", "body"),
        block("{{client.cpville}}", "body"),
        block(""),
    ]


def _signature():
    return [
        block(""),
        block("Fait à {{societe.ville}}, le {{date_longue}}.", "body"),
        block(""),
        block("{{societe.gerant}}", "signature"),
        block("{{societe.nom}}", "signature", size=9),
    ]


TEMPLATES = []


def _recipient_company():
    """Destinataire sans ligne « à l'attention de » (fournisseurs, tiers muets)."""
    return [
        block("{{client.nom}}", "body", bold=True),
        block("{{client.adresse}}", "body"),
        block("{{client.cpville}}", "body"),
        block(""),
    ]


def _template(id_, name, kind, category, description, title, paragraphs, accent="#14263D"):
    TEMPLATES.append({
        "id": id_, "name": name, "kind": kind, "category": category,
        "description": description, "title": title,
        "paragraphs": paragraphs, "accent": accent, "builtin": True,
    })


_template(
    "lettre", "Lettre simple", "courrier", "Courriers",
    "En-tête société, destinataire, objet, corps et signature.",
    "Lettre du {{date_courte}}",
    template_body(
        _letter_head(), _recipient(),
        block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
        block(""),
        block("Objet : votre dossier", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("Nous vous remercions de votre confiance et vous adressons, ci-joint, "
              "les éléments relatifs à votre dossier.", "body"),
        block(""),
        block("Nous restons à votre disposition pour toute précision complémentaire.", "body"),
        block(""),
        block("Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.", "body"),
        *_signature(),
    ),
)

_template(
    "courrier_type", "Courrier type", "courrier", "Courriers",
    "Courrier neutre avec objet, date et formule de politesse.",
    "Courrier — {{client.nom}}",
    template_body(
        _letter_head(), _recipient(),
        block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
        block(""),
        block("Objet : ", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("", "body"),
        block(""),
        block("Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.", "body"),
        *_signature(),
    ),
)

_template(
    "reclamation_fournisseur", "Réclamation fournisseur", "courrier", "Courriers",
    "Courrier de réclamation adressé à un fournisseur, avec référence de commande.",
    "Réclamation — {{client.nom}}",
    template_body(
        _letter_head(), _recipient_company(),
        block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
        block(""),
        block("Objet : réclamation sur votre commande {{document.numero}}", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("Nous avons bien reçu votre livraison du {{date_courte}} et constatons un écart "
              "par rapport à notre commande : quantité, référence ou état des marchandises "
              "ne correspondent pas à ce qui a été commandé.", "body"),
        block(""),
        block("Nous vous demandons de bien vouloir nous indiquer sous huit jours la solution "
              "que vous proposez : remplacement, avoir ou nouvelle livraison. Les marchandises "
              "concernées restent à votre disposition dans nos locaux.", "body"),
        block(""),
        block("Dans l'attente de votre retour, nous vous prions d'agréer, Madame, Monsieur, "
              "l'expression de nos salutations distinguées.", "body"),
        *_signature(),
    ),
)

_template(
    "demande_tarif", "Demande de tarif fournisseur", "courrier", "Courriers",
    "Demande de prix ou de conditions d'achat à un fournisseur.",
    "Demande de tarif — {{client.nom}}",
    template_body(
        _letter_head(), _recipient_company(),
        block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
        block(""),
        block("Objet : demande de tarif et de conditions d'achat", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("Dans le cadre de nos prochains approvisionnements, nous souhaitons recevoir "
              "votre meilleure offre de prix pour les articles suivants :", "body"),
        block(""),
        block("• ", "bullet"),
        block("• ", "bullet"),
        block(""),
        block("Merci de préciser vos délais de livraison, vos conditions de règlement, "
              "vos remises éventuelles par quantité et la durée de validité de votre offre.", "body"),
        block(""),
        block("Nous restons à votre disposition pour tout complément et vous remercions par "
              "avance de votre réponse. Veuillez agréer, Madame, Monsieur, l'expression de "
              "nos salutations distinguées.", "body"),
        *_signature(),
    ),
)

_template(
    "contrat_prestation", "Contrat de prestation de services", "contrat", "Contrats",
    "Contrat cadre : parties, objet, durée, prix, obligations et résiliation.",
    "Contrat de prestation — {{client.nom}}",
    template_body(
        block("CONTRAT DE PRESTATION DE SERVICES", "title"),
        block("Contrat n° {{contrat.numero}}", "subtitle"),
        block(""),
        block("Entre les soussignés :", "h2"),
        block("{{societe.nom}}, dont le siège est situé {{societe.adresse}}, "
              "{{societe.cpville}}, immatriculée sous le numéro SIRET {{societe.siret}}, "
              "représentée par {{societe.gerant}}, ci-après « le Prestataire »,", "body"),
        block(""),
        block("et {{client.nom}}, dont l'adresse est {{client.adresse}}, {{client.cpville}}, "
              "SIRET {{client.siret}}, ci-après « le Client »,", "body"),
        block(""),
        block("il a été convenu ce qui suit.", "body"),
        block(""),
        block("Article 1 — Objet", "h2"),
        block("Le Prestataire s'engage à réaliser pour le Client les prestations suivantes : "
              "{{document.objet}}. Les modalités détaillées figurent en annexe ou dans le devis "
              "accepté, qui fait partie intégrante du présent contrat.", "body"),
        block(""),
        block("Article 2 — Durée et exécution", "h2"),
        block("Le contrat prend effet à sa date de signature. Les prestations sont réalisées "
              "selon le calendrier convenu entre les parties. Tout report demandé par le Client "
              "doit être confirmé par écrit.", "body"),
        block(""),
        block("Article 3 — Prix et règlement", "h2"),
        block("En contrepartie, le Client versera la somme de {{document.ttc}} TTC, "
              "correspondant à {{document.ht}} HT et {{document.tva}} de TVA. "
              "Le règlement interviendra à l'échéance du {{document.echeance}}. "
              "Tout retard entraîne l'application des pénalités légales et de l'indemnité "
              "forfaitaire de 40 €.", "body"),
        block(""),
        block("Article 4 — Obligations réciproques", "h2"),
        block("Le Prestataire exécute sa mission avec diligence et selon les règles de l'art. "
              "Le Client fournit les informations, accès et validations nécessaires. "
              "Chaque partie conserve la confidentialité des informations échangées.", "body"),
        block(""),
        block("Article 5 — Résiliation", "h2"),
        block("En cas de manquement grave non réparé dans un délai de quinze jours après mise "
              "en demeure écrite, l'autre partie peut résilier le contrat. Les prestations "
              "réalisées restent dues.", "body"),
        block(""),
        block("Article 6 — Droit applicable", "h2"),
        block("Le présent contrat est soumis au droit français. Les parties rechercheront une "
              "solution amiable avant toute action judiciaire.", "body"),
        block(""),
        block("Fait en deux exemplaires originaux.", "body"),
        block(""),
        block("Le Prestataire", "body", bold=True),
        block("{{societe.nom}}", "signature"),
        block("{{societe.gerant}}", "signature"),
        block(""),
        block("Le Client", "body", bold=True),
        block("{{client.nom}}", "signature"),
        block("Bon pour accord", "signature", size=9),
    ),
    accent="#244A6B",
)

_template(
    "contrat_vente", "Contrat de vente", "contrat", "Contrats",
    "Vente de biens : désignation, prix, livraison, réserve de propriété et garantie.",
    "Contrat de vente — {{client.nom}}",
    template_body(
        block("CONTRAT DE VENTE", "title"),
        block("Référence {{contrat.numero}}", "subtitle"),
        block(""),
        block("Entre {{societe.nom}}, {{societe.adresse}}, {{societe.cpville}}, "
              "SIRET {{societe.siret}}, ci-après « le Vendeur »,", "body"),
        block("et {{client.nom}}, {{client.adresse}}, {{client.cpville}}, "
              "SIRET {{client.siret}}, ci-après « l'Acheteur ».", "body"),
        block(""),
        block("Article 1 — Désignation", "h2"),
        block("Le Vendeur vend à l'Acheteur les biens décrits dans le devis ou la commande "
              "n° {{document.numero}}, dont les quantités, caractéristiques et prix sont "
              "repris ci-après.", "body"),
        block(""),
        block("Article 2 — Prix", "h2"),
        block("Le prix total s'élève à {{document.ttc}} TTC, soit {{document.ht}} HT et "
              "{{document.tva}} de TVA. Il est payable au plus tard le {{document.echeance}}.", "body"),
        block(""),
        block("Article 3 — Livraison", "h2"),
        block("La livraison intervient à l'adresse {{client.adresse}}, {{client.cpville}}. "
              "Les délais sont indiqués sur la commande. Les risques sont transférés à "
              "l'Acheteur à la remise des biens.", "body"),
        block(""),
        block("Article 4 — Réserve de propriété", "h2"),
        block("Les biens restent la propriété du Vendeur jusqu'au paiement intégral du prix. "
              "L'Acheteur s'interdit de les revendre ou de les donner en gage avant ce paiement.", "body"),
        block(""),
        block("Article 5 — Garantie", "h2"),
        block("Les biens bénéficient de la garantie légale de conformité et de la garantie "
              "des vices cachés. Toute réclamation doit être adressée par écrit dans les "
              "délais légaux.", "body"),
        block(""),
        block("Fait à {{societe.ville}}, le {{date_longue}}, en deux exemplaires.", "body"),
        *_signature(),
        block(""),
        block("L'Acheteur", "body", bold=True),
        block("{{client.nom}}", "signature"),
        block("Bon pour accord", "signature", size=9),
    ),
    accent="#6E2239",
)

_template(
    "contrat_sous_traitance", "Contrat de sous-traitance", "contrat", "Contrats",
    "Sous-traitance : mission confiée, calendrier, prix, obligations et confidentialité.",
    "Contrat de sous-traitance — {{client.nom}}",
    template_body(
        block("CONTRAT DE SOUS-TRAITANCE", "title"),
        block("Contrat n° {{contrat.numero}}", "subtitle"),
        block(""),
        block("Entre les soussignés :", "h2"),
        block("{{partie.donneur_ordres.nom}}, dont le siège est situé "
              "{{partie.donneur_ordres.adresse}}, "
              "identifiée sous le numéro SIRET {{partie.donneur_ordres.siret}}, "
              "représentée par {{partie.donneur_ordres.gerant}}, ci-après "
              "« le Donneur d'ordres »,", "body"),
        block(""),
        block("et {{partie.sous_traitant.nom}}, dont l'adresse est "
              "{{partie.sous_traitant.adresse}}, "
              "identifiée sous le numéro SIRET {{partie.sous_traitant.siret}}, "
              "représentée par {{partie.sous_traitant.gerant}}, ci-après "
              "« le Sous-traitant »,", "body"),
        block(""),
        block("il a été convenu ce qui suit.", "body"),
        block(""),
        block("Article 1 — Objet de la sous-traitance", "h2"),
        block("Le Donneur d'ordres confie au Sous-traitant, qui l'accepte, l'exécution des "
              "prestations suivantes : {{document.objet}}. Le présent contrat porte sur "
              "les créneaux et quantités réservés dans la planification, repris au devis "
              "n° {{document.numero}} annexé.", "body"),
        block(""),
        block("Article 2 — Calendrier et lieux d'exécution", "h2"),
        block("Les prestations sont réalisées aux dates et horaires convenus entre les "
              "parties, tels qu'ils figurent dans la planification et le devis annexé. "
              "Tout report doit être confirmé par écrit avant la date d'intervention.", "body"),
        block(""),
        block("Article 3 — Prix et règlement", "h2"),
        block("En contrepartie, le Donneur d'ordres versera au Sous-traitant la somme de "
              "{{document.ttc}} TTC, correspondant à {{document.ht}} HT et {{document.tva}} "
              "de TVA. Le règlement interviendra à l'échéance du {{document.echeance}}. "
              "Les frais de déplacement et de matériel ne sont dus que s'ils ont été "
              "acceptés par écrit.", "body"),
        block(""),
        block("Article 4 — Obligations du Sous-traitant", "h2"),
        block("Le Sous-traitant exécute la mission avec diligence et selon les règles de "
              "l'art. Il respecte les consignes de sécurité, la confidentialité des "
              "informations et les délais convenus. Il justifie des assurances "
              "professionnelles nécessaires à son activité.", "body"),
        block(""),
        block("Article 5 — Responsabilité et confidentialité", "h2"),
        block("Chaque partie répond de ses propres dommages dans les conditions du droit "
              "commun. Les informations, fichiers et données transmis restent "
              "confidentiels et ne peuvent être utilisés pour un autre objet.", "body"),
        block(""),
        block("Article 6 — Résiliation et droit applicable", "h2"),
        block("En cas de manquement grave non réparé dans un délai de quinze jours après "
              "mise en demeure écrite, l'autre partie peut résilier le contrat. Les "
              "prestations déjà réalisées restent dues. Le contrat est soumis au droit "
              "français ; les parties rechercheront une solution amiable avant toute "
              "action judiciaire.", "body"),
        block(""),
        block("Fait en deux exemplaires originaux.", "body"),
        block(""),
        block("Le Donneur d'ordres", "body", bold=True),
        block("{{partie.donneur_ordres.nom}}", "signature"),
        block("{{partie.donneur_ordres.gerant}}", "signature"),
        block("Bon pour accord", "signature", size=9),
        block(""),
        block("Le Sous-traitant", "body", bold=True),
        block("{{partie.sous_traitant.nom}}", "signature"),
        block("{{partie.sous_traitant.gerant}}", "signature"),
    ),
    accent="#4E5B31",
)

_relance_tone = {
    1: ("Rappel amiable", "Nous nous permettons de vous rappeler que la facture ci-dessous "
        "semble rester impayée. Il s'agit peut-être d'un simple oubli de votre part."),
    2: ("Relance ferme", "Sauf erreur de notre part, la facture ci-dessous demeure impayée "
        "à ce jour. Nous vous remercions de bien vouloir procéder à son règlement sans délai."),
    3: ("Dernier rappel avant poursuites", "Malgré nos précédentes relances, la facture "
        "ci-dessous reste impayée. Sans règlement sous huit jours, nous saisirons le "
        "tribunal compétent pour recouvrer la somme due."),
    4: ("Mise en demeure", "Malgré nos précédentes relances, la facture ci-dessous reste "
        "impayée. La présente vaut mise en demeure de payer. Sans règlement sous huit "
        "jours, nous engagerons toute action de recouvrement, y compris judiciaire."),
}
for _level in (1, 2, 3, 4):
    _title, _tone = _relance_tone[_level]
    _template(
        "relance_%d" % _level, "Relance niveau %d — %s" % (_level, _title), "relance",
        "Relances",
        "Lettre de relance niveau %d avec facture, échéance, montant et intérêts." % _level,
        "Relance %d — {{client.nom}}" % _level,
        template_body(
            _letter_head(), _recipient(),
            block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
            block(""),
            block("Objet : relance niveau {{relance.niveau}} — facture {{document.numero}}",
                  "body", bold=True),
            block(""),
            block("Madame, Monsieur,", "body"),
            block(""),
            block(_tone, "body"),
            block(""),
            block("Facture : {{document.numero}}", "body"),
            block("Date de la facture : {{document.date}}", "body"),
            block("Échéance : {{document.echeance}}", "body"),
            block("Montant TTC : {{document.ttc}}", "body"),
            block("Restant dû : {{document.solde}}", "body"),
            block("Retard : {{relance.retard}} jours", "body"),
            block(""),
            block("Conformément aux dispositions légales, des pénalités de retard au "
                  "taux de {{relance.taux}} % et une indemnité forfaitaire de "
                  "{{relance.indemnite}} pour frais de recouvrement pourront s'appliquer.", "body"),
            block(""),
            block("Si ce règlement a déjà été effectué, merci de ne pas tenir compte de ce courrier.",
                  "body"),
            block(""),
            block("Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.",
                  "body"),
            *_signature(),
        ),
        accent="#B87916" if _level == 1 else ("#D96A0B" if _level == 2 else "#D64545"),
    )

_template(
    "mise_en_demeure", "Mise en demeure", "relance", "Relances",
    "Courrier recommandé de mise en demeure avant action judiciaire.",
    "Mise en demeure — {{client.nom}}",
    template_body(
        _letter_head(), _recipient(),
        block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
        block(""),
        block("LETTRE RECOMMANDÉE AVEC ACCUSÉ DE RÉCEPTION", "body", bold=True, size=9),
        block(""),
        block("Objet : mise en demeure de payer la facture {{document.numero}}", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("Par la présente, nous vous mettons en demeure de régler la somme de "
              "{{document.solde}} correspondant à la facture {{document.numero}}, "
              "échue le {{document.echeance}}.", "body"),
        block(""),
        block("À défaut de paiement dans un délai de huit jours à compter de la réception "
              "de ce courrier, nous nous réservons le droit d'engager toute action de "
              "recouvrement, y compris judiciaire, et de réclamer les intérêts de retard "
              "au taux de {{relance.taux}} % ainsi que l'indemnité forfaitaire de "
              "{{relance.indemnite}}.", "body"),
        block(""),
        block("Nous vous invitons à nous contacter sans délai si vous rencontrez une "
              "difficulté de paiement.", "body"),
        block(""),
        block("Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.",
              "body"),
        *_signature(),
    ),
    accent="#D64545",
)

_template(
    "devis_lettre", "Lettre d'accompagnement de devis", "courrier", "Courriers",
    "Présente un devis, son montant, sa validité et la marche à suivre.",
    "Devis {{document.numero}} — {{client.nom}}",
    template_body(
        _letter_head(), _recipient(),
        block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
        block(""),
        block("Objet : votre devis {{document.numero}}", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("Vous trouverez ci-joint notre devis {{document.numero}} d'un montant de "
              "{{document.ttc}} TTC, soit {{document.ht}} HT.", "body"),
        block(""),
        block("Ce devis est valable jusqu'au {{document.echeance}}. Pour le confirmer, "
              "il vous suffit de nous le retourner signé avec la mention « Bon pour accord ».", "body"),
        block(""),
        block("Nous restons à votre disposition pour adapter la proposition à vos besoins.", "body"),
        block(""),
        block("Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.",
              "body"),
        *_signature(),
    ),
    accent="#1F5C4A",
)

_template(
    "attestation", "Attestation de travaux", "attestation", "Autres",
    "Attestation de réalisation ou de prestation, avec montant et date.",
    "Attestation — {{client.nom}}",
    template_body(
        block("{{societe.nom}}", "h2"),
        block("{{societe.adresse}} · {{societe.cpville}}", "body", size=9, color="#6F7F91"),
        block(""),
        block("ATTESTATION", "title"),
        block(""),
        block("Je soussigné, {{societe.gerant}}, agissant en qualité de représentant de "
              "{{societe.nom}}, atteste que les prestations suivantes ont été réalisées "
              "pour le compte de {{client.nom}} :", "body"),
        block(""),
        block("{{document.objet}}", "quote"),
        block(""),
        block("Ces prestations ont été facturées pour un montant de {{document.ttc}} TTC "
              "selon la facture {{document.numero}} datée du {{document.date}}.", "body"),
        block(""),
        block("La présente attestation est délivrée pour servir et valoir ce que de droit.", "body"),
        block(""),
        block("Fait à {{societe.ville}}, le {{date_longue}}.", "body"),
        *_signature(),
    ),
    accent="#46346E",
)

_template(
    "avenant", "Avenant à un contrat", "avenant", "Contrats",
    "Avenant qui révise l'objet, le prix ou le délai d'un contrat existant.",
    "Avenant n° 1 — {{client.nom}}",
    template_body(
        block("AVENANT N° 1", "title"),
        block("Au contrat {{contrat.numero}}", "subtitle"),
        block(""),
        block("Entre {{societe.nom}}, {{societe.adresse}}, {{societe.cpville}}, "
              "SIRET {{societe.siret}}, et {{client.nom}}, {{client.adresse}}, "
              "{{client.cpville}}, SIRET {{client.siret}},", "body"),
        block(""),
        block("il a été convenu de modifier le contrat initial comme suit.", "body"),
        block(""),
        block("Article 1 — Modification", "h2"),
        block("Les parties conviennent de modifier les éléments suivants : ", "body"),
        block(""),
        block("Article 2 — Prix", "h2"),
        block("Le montant actualisé s'élève à {{document.ttc}} TTC, soit {{document.ht}} HT.", "body"),
        block(""),
        block("Article 3 — Maintien des autres clauses", "h2"),
        block("Toutes les autres clauses du contrat initial demeurent inchangées. "
              "En cas de contradiction, le présent avenant prévaut.", "body"),
        block(""),
        block("Fait à {{societe.ville}}, le {{date_longue}}, en deux exemplaires.", "body"),
        *_signature(),
        block(""),
        block("Le Client", "body", bold=True),
        block("{{client.nom}}", "signature"),
        block("Bon pour accord", "signature", size=9),
    ),
    accent="#B87916",
)

_template(
    "modele_vierge", "Modèle vierge", "modele", "Modèles",
    "Base personnalisable avec en-tête, destinataire, objet, corps et signature.",
    "Modèle — {{client.nom}}",
    template_body(
        _letter_head(), _recipient(),
        block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
        block(""),
        block("Objet : ", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("", "body"),
        block(""),
        block("Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.", "body"),
        *_signature(),
    ),
)

def brand_settings(dossier):
    """Charte Document du dossier, complétée par les valeurs par défaut."""
    saved = {}
    try:
        saved = ((dossier.data.get(META_KEY) or {}).get(BRAND_KEY) or {})
    except Exception:
        saved = {}
    values = dict(DEFAULT_BRAND)
    for key, value in saved.items():
        if key in values:
            values[key] = value
    company = ((dossier.settings or {}).get("company") or {})
    if not values.get("logo_path"):
        values["logo_path"] = str(company.get("logo_path") or "")
    return values


def save_brand_settings(dossier, values):
    """Enregistre la charte et la renvoie complétée."""
    meta = dossier.data.setdefault(META_KEY, {"version": 1})
    brand = meta.setdefault(BRAND_KEY, {})
    brand.update({key: value for key, value in (values or {}).items()
                  if key in DEFAULT_BRAND})
    try:
        dossier.save()
    except Exception:
        pass
    return brand_settings(dossier)


def apply_brand(doc, dossier):
    """Applique la charte à un document : police, taille, logo, en-tête, pied."""
    brand = brand_settings(dossier)
    doc["accent"] = str(brand.get("accent") or DEFAULT_BRAND["accent"])
    paper = doc.setdefault("paper", {})
    paper["font"] = str(brand.get("font") or DEFAULT_BRAND["font"])
    paper["font_size"] = float(brand.get("base_size") or DEFAULT_BRAND["base_size"])
    paper["header"] = str(brand.get("header") or "")
    paper["footer"] = str(brand.get("footer") or "")
    paper["header_note"] = str(brand.get("header_note") or "")
    paper["header_style"] = str(brand.get("header_style") or "band")
    paper["show_logo"] = bool(brand.get("show_logo", True))
    paper["logo_path"] = str(brand.get("logo_path") or "")
    paper["show_header"] = bool(brand.get("show_header", True))
    paper["show_footer"] = bool(brand.get("show_footer", True))
    try:
        paper["margin_mm"] = int(brand.get("margin_mm") or DEFAULT_MARGIN_MM)
        paper["margin"] = float(paper["margin_mm"]) * 2.8
    except (TypeError, ValueError):
        pass
    doc["brand"] = {
        "font": paper["font"], "base_size": paper["font_size"],
        "accent": doc["accent"], "logo_path": paper["logo_path"],
        "header_style": paper["header_style"],
    }
    return doc


def apply_brand_to_all(dossier):
    """Applique la charte à tous les documents Document non archivés."""
    count = 0
    for doc in ensure(dossier):
        if doc.get("status") == "Archivé":
            continue
        apply_brand(doc, dossier)
        doc["updated"] = dt.datetime.now().isoformat(timespec="seconds")
        count += 1
    try:
        dossier.save()
    except Exception:
        pass
    return count


def tender_kits(dossier):
    ensure(dossier)
    meta = dossier.data.get(META_KEY) or {}
    return list(meta.get("tender_kits") or [])


TENDER_TEMPLATE_IDS = [
    "ao_lettre_soumission", "ao_acte_engagement", "ao_memoire_technique",
    "ao_presentation_societe", "ao_references", "ao_cv_intervenants",
    "ao_attestations", "ao_bordereau_prix", "ao_planning",
]


def create_tender_kit(dossier, title="", buyer="", reference="", deadline="",
                      partner_id=""):
    """Crée le dossier complet d'un appel d'offres : un document par pièce.

    Le dossier est un ensemble de documents Document partageant un
    identifiant de dossier (`tender_kit_id`), listé dans l'onglet
    « Appels d'offres » de la bibliothèque.
    """
    kit_id = "AO-" + uuid.uuid4().hex[:8].upper()
    title = _text(title) or "Appel d'offres"
    reference = _text(reference) or kit_id
    extra = {
        "document.numero": reference,
        "document.objet": "Appel d'offres %s" % title,
        "document.echeance": deadline,
        "client.nom": _text(buyer) or "{{client.nom}}",
    }
    docs = []
    for template_id in TENDER_TEMPLATE_IDS:
        template = TEMPLATE_BY_ID.get(template_id)
        if not template:
            continue
        doc = create_from_template(
            dossier, template_id, partner_id=partner_id,
            title="AO %s — %s" % (reference,
                                  template["name"].replace("AO — ", "")),
            extra=extra, no_partner=not partner_id)
        doc["tender_kit_id"] = kit_id
        doc["tender_kit_title"] = title
        doc["tender_buyer"] = _text(buyer)
        doc["tender_reference"] = reference
        doc["tender_deadline"] = _text(deadline)
        docs.append(doc)
    meta = dossier.data.setdefault(META_KEY, {"version": 1})
    meta.setdefault("tender_kits", []).insert(0, {
        "id": kit_id, "title": title, "buyer": _text(buyer),
        "reference": reference, "deadline": _text(deadline),
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "doc_ids": [doc.get("id") for doc in docs],
    })
    try:
        dossier.log("Document — dossier d'appel d'offres", title, kit_id)
        dossier.save()
    except Exception:
        pass
    return {"id": kit_id, "title": title, "doc_ids": [d.get("id") for d in docs]}


# ---------------------------------------------------------------------------
# Modèles d'envoi : un courrier d'accompagnement pour chaque pièce
# ---------------------------------------------------------------------------
_TRANSMISSIONS = [
    ("envoi_devis", "Envoi d'un devis", "sale", "votre devis {{document.numero}}",
     "Vous trouverez ci-joint notre devis {{document.numero}} d'un montant de "
     "{{document.ttc}} TTC, soit {{document.ht}} HT.",
     "Pièce jointe : devis {{document.numero}} du {{document.date}}, valable "
     "jusqu'au {{document.validite}}.",
     "Pour le confirmer, il vous suffit de nous le retourner signé avec la "
     "mention « Bon pour accord ». Nous restons à votre disposition pour "
     "adapter la proposition à vos besoins.", "#1F5C4A"),
    ("envoi_commande_client", "Envoi d'une commande client", "sale",
     "votre commande {{document.numero}}",
     "Nous vous confirmons votre commande {{document.numero}} du "
     "{{document.date}}, d'un montant de {{document.ttc}} TTC.",
     "Pièce jointe : commande {{document.numero}} — {{document.ttc}} TTC.",
     "Nous préparons sa livraison et reviendrons vers vous pour la date "
     "d'expédition. Merci de nous signaler sans délai toute erreur de "
     "référence ou de quantité.", "#244A6B"),
    ("envoi_bl", "Envoi d'un bon de livraison", "sale",
     "votre bon de livraison {{document.numero}}",
     "Vous trouverez ci-joint le bon de livraison {{document.numero}} "
     "correspondant à votre commande.",
     "Pièce jointe : bon de livraison {{document.numero}} du {{document.date}}.",
     "Merci de vérifier les marchandises à réception et de nous signaler toute "
     "anomalie sous huit jours. La facture suivra selon les conditions convenues.",
     "#244A6B"),
    ("envoi_facture", "Envoi d'une facture", "sale",
     "votre facture {{document.numero}}",
     "Vous trouverez ci-joint notre facture {{document.numero}} du "
     "{{document.date}}, d'un montant de {{document.ttc}} TTC "
     "({{document.ht}} HT).",
     "Pièce jointe : facture {{document.numero}} — échéance "
     "{{document.echeance}} — {{document.ttc}} TTC.",
     "Le règlement est attendu au plus tard le {{document.echeance}}. "
     "Si vous avez déjà procédé au paiement, merci de ne pas tenir compte de "
     "ce courrier.", "#6E2239"),
    ("envoi_avoir", "Envoi d'un avoir", "sale",
     "votre avoir {{document.numero}}",
     "Vous trouverez ci-joint notre avoir {{document.numero}} d'un montant de "
     "{{document.ttc}} TTC.",
     "Pièce jointe : avoir {{document.numero}} du {{document.date}} — "
     "{{document.ttc}} TTC.",
     "Cet avoir est imputable sur vos prochaines factures ou remboursable sur "
     "simple demande. Nous restons à votre disposition pour toute précision.",
     "#46346E"),
    ("envoi_demande_prix", "Envoi d'une demande de prix", "purchase",
     "notre demande de prix {{document.numero}}",
     "Vous trouverez ci-joint notre demande de prix {{document.numero}} pour "
     "les articles ou prestations listés.",
     "Pièce jointe : demande de prix {{document.numero}} du {{document.date}}.",
     "Merci de nous retourner votre meilleure offre en précisant vos prix "
     "unitaires, vos délais de livraison, vos conditions de règlement et la "
     "durée de validité de votre proposition.", "#1F5C4A"),
    ("envoi_commande_fournisseur", "Envoi d'une commande fournisseur", "purchase",
     "notre commande {{document.numero}}",
     "Nous vous adressons notre commande {{document.numero}} d'un montant de "
     "{{document.ttc}} TTC, soit {{document.ht}} HT.",
     "Pièce jointe : commande fournisseur {{document.numero}} — "
     "{{document.ttc}} TTC.",
     "Merci de nous confirmer sa prise en compte et la date de livraison "
     "prévue. Toute modification de délai ou de quantité doit nous être "
     "signalée par écrit.", "#244A6B"),
    ("envoi_reception", "Accusé de réception d'une livraison", "purchase",
     "réception de la commande {{document.numero}}",
     "Nous accusons réception de la livraison correspondant à la commande "
     "{{document.numero}}.",
     "Pièce jointe : bon de réception {{document.numero}} du {{document.date}}.",
     "Merci de nous adresser votre facture en rappelant la référence de "
     "commande. Les réserves éventuelles sont précisées sur le bon de réception.",
     "#244A6B"),
    ("envoi_facture_achat", "Réception d'une facture fournisseur", "purchase",
     "votre facture {{document.numero}}",
     "Nous confirmons la bonne réception de votre facture {{document.numero}} "
     "du {{document.date}}, d'un montant de {{document.ttc}} TTC.",
     "Pièce jointe : facture {{document.numero}} — {{document.ttc}} TTC.",
     "Elle est transmise pour règlement selon les conditions convenues. Merci "
     "de nous signaler toute correction nécessaire en rappelant sa référence.",
     "#6E2239"),
    ("envoi_avoir_achat", "Réception d'un avoir fournisseur", "purchase",
     "votre avoir {{document.numero}}",
     "Nous avons bien reçu votre avoir {{document.numero}} d'un montant de "
     "{{document.ttc}} TTC.",
     "Pièce jointe : avoir fournisseur {{document.numero}} du "
     "{{document.date}}.",
     "Il est imputé sur nos prochains règlements. Nous vous remercions de "
     "votre diligence et restons à votre disposition.", "#46346E"),
]
for _tid, _name, _flow, _subject, _intro, _attach, _closing, _accent in _TRANSMISSIONS:
    _template(
        _tid, _name, "courrier", "Envois & transmissions",
        "Courrier d'accompagnement pour %s." % _name.lower(),
        "%s — {{document.numero}}" % _name,
        template_body(
            _letter_head(),
            _recipient() if _flow == "sale" else _recipient_company(),
            block("{{societe.ville}}, le {{date_longue}}", "body", align="right"),
            block(""),
            block("Objet : " + _subject, "body", bold=True),
            block(""),
            block("Madame, Monsieur,", "body"),
            block(""),
            block(_intro, "body"),
            block(""),
            block(_attach, "body"),
            block(""),
            block(_closing, "body"),
            block(""),
            block("Veuillez agréer, Madame, Monsieur, l'expression de nos "
                  "salutations distinguées.", "body"),
            *_signature(),
        ),
        accent=_accent,
    )


# ---------------------------------------------------------------------------
# Dossier d'appel d'offres : les pièces d'une réponse complète
# ---------------------------------------------------------------------------
def _ao_template(id_, name, description, title, paragraphs):
    _template(id_, name, "document", "Appels d'offres", description, title,
              template_body(
                  block("DOSSIER D'APPEL D'OFFRES", "title"),
                  block("Réponse au marché {{document.numero}}", "subtitle"),
                  block(""),
                  *paragraphs,
              ),
              accent="#14263D")


_AO_HEADER = [
    block("Pouvoir adjudicateur : {{client.nom}}", "body", bold=True),
    block("Référence du marché : {{document.numero}}", "body"),
    block("Date limite de remise : {{document.echeance}}", "body"),
    block(""),
]
_AO_SIGN = [
    block(""),
    block("Fait à {{societe.ville}}, le {{date_longue}}.", "body"),
    block(""),
    block("{{societe.gerant}}", "signature"),
    block("{{societe.nom}}", "signature", size=9),
]

_ao_template(
    "ao_lettre_soumission", "AO — Lettre de soumission",
    "Lettre de candidature et de soumission au pouvoir adjudicateur.",
    "AO — Lettre de soumission {{document.numero}}",
    _AO_HEADER + [
        block("Objet : soumission pour le marché {{document.numero}}", "body", bold=True),
        block(""),
        block("Madame, Monsieur,", "body"),
        block(""),
        block("Par la présente, nous avons l'honneur de vous soumettre notre "
              "offre pour le marché désigné en objet, conformément au règlement "
              "de consultation et au cahier des charges.", "body"),
        block(""),
        block("Nous déclarons avoir pris connaissance de l'ensemble des pièces "
              "du dossier et accepter sans réserve les conditions qui y sont "
              "décrites. Notre offre reste valable quatre-vingt-dix (90) jours "
              "à compter de la date limite de remise.", "body"),
        block(""),
        block("Le dossier de candidature et l'offre technique et financière "
              "sont joints à la présente lettre.", "body"),
        block(""),
        block("Nous vous prions d'agréer, Madame, Monsieur, l'expression de nos "
              "salutations distinguées.", "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_acte_engagement", "AO — Acte d'engagement",
    "Engagement du candidat sur le prix, le délai et les conditions du marché.",
    "AO — Acte d'engagement {{document.numero}}",
    _AO_HEADER + [
        block("Je soussigné, {{societe.gerant}}, agissant en qualité de "
              "représentant légal de {{societe.nom}}, SIRET {{societe.siret}}, "
              "m'engage à exécuter le marché dans les conditions suivantes.",
              "body"),
        block(""),
        block("Article 1 — Objet et étendue de l'engagement", "h2"),
        block("Le marché porte sur : ______________________________________________. "
              "Il comprend les prestations décrites au mémoire technique joint "
              "et au bordereau des prix annexé.", "body"),
        block(""),
        block("Article 2 — Prix", "h2"),
        block("Le montant total de l'offre s'élève à : ______________________ € HT, "
              "soit ______________________ € TTC. Les prix sont fermes pendant "
              "toute la durée d'exécution, sauf révision prévue au contrat.", "body"),
        block(""),
        block("Article 3 — Délais", "h2"),
        block("Le délai d'exécution proposé est de ______ jours à compter de la "
              "notification du marché. Le planning prévisionnel est joint.",
              "body"),
        block(""),
        block("Article 4 — Pièces annexées", "h2"),
        block("Mémoire technique, bordereau des prix, planning, références, "
              "curriculum vitae des intervenants et attestations administratives.",
              "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_memoire_technique", "AO — Mémoire technique",
    "Réponse méthode : compréhension du besoin, moyens et qualité.",
    "AO — Mémoire technique {{document.numero}}",
    _AO_HEADER + [
        block("1. Compréhension du besoin", "h2"),
        block("Le pouvoir adjudicateur souhaite : _______________________________"
              "______________________________________________________________.",
              "body"),
        block("Notre analyse du contexte, des contraintes et des risques : "
              "_____________________________________________________________.",
              "body"),
        block(""),
        block("2. Méthode et organisation", "h2"),
        block("Phasage proposé : cadrage, conception, réalisation, recette et "
              "accompagnement. Les points de validation avec le maître d'ouvrage "
              "sont fixés à chaque fin de phase.", "body"),
        block(""),
        block("3. Moyens humains et techniques", "h2"),
        block("Équipe affectée : ____________________________________________. "
              "Moyens matériels et logiciels : _______________________________. "
              "Sous-traitance éventuelle : __________________________________.",
              "body"),
        block(""),
        block("4. Démarche qualité et suivi", "h2"),
        block("Indicateurs de suivi, réunions de pilotage, compte rendu mensuel "
              "et gestion des écarts. Les livrables sont soumis à validation "
              "avant diffusion.", "body"),
        block(""),
        block("5. Engagements de service", "h2"),
        block("Délai de prise en charge, disponibilité, confidentialité et "
              "réversibilité en fin de marché.", "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_presentation_societe", "AO — Présentation de la société",
    "Identité, organisation, chiffres clés et moyens de l'entreprise.",
    "AO — Présentation de la société {{document.numero}}",
    _AO_HEADER + [
        block("1. Identité", "h2"),
        block("Raison sociale : {{societe.nom}} · SIRET {{societe.siret}} · "
              "TVA {{societe.tva}} · RCS {{societe.rcs}}.", "body"),
        block("Siège : {{societe.adresse}}, {{societe.cpville}}. Contact : "
              "{{societe.telephone}} · {{societe.email}}.", "body"),
        block(""),
        block("2. Activité et savoir-faire", "h2"),
        block("Présentation de l'activité, des métiers et des domaines "
              "d'intervention : ______________________________________________.",
              "body"),
        block(""),
        block("3. Chiffres clés", "h2"),
        block("Effectif : ______ · Chiffre d'affaires : ______ € · "
              "Exercice de référence : ______ · Nombre de clients actifs : ______.",
              "body"),
        block(""),
        block("4. Organisation et moyens", "h2"),
        block("Organigramme, services supports, certifications et partenariats. "
              "Moyens dédiés au marché : _______________________________.",
              "body"),
        block(""),
        block("5. Démarche RSE et environnement", "h2"),
        block("Actions conduites en matière d'emploi, de formation, "
              "d'insertion et de réduction de l'impact environnemental.", "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_references", "AO — Références et réalisations",
    "Liste des marchés comparables avec montants, dates et contacts.",
    "AO — Références {{document.numero}}",
    _AO_HEADER + [
        block("Références de marchés similaires réalisés au cours des trois "
              "dernières années.", "body"),
        block(""),
        block("Référence 1", "h2"),
        block("Client : ______________________ · Objet : ______________________ "
              "· Montant : __________ € HT · Année : ______ · Contact : "
              "______________________.", "body"),
        block(""),
        block("Référence 2", "h2"),
        block("Client : ______________________ · Objet : ______________________ "
              "· Montant : __________ € HT · Année : ______ · Contact : "
              "______________________.", "body"),
        block(""),
        block("Référence 3", "h2"),
        block("Client : ______________________ · Objet : ______________________ "
              "· Montant : __________ € HT · Année : ______ · Contact : "
              "______________________.", "body"),
        block(""),
        block("Chaque référence peut être attestée sur demande. Les certificats "
              "de bonne exécution sont joints en annexe.", "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_cv_intervenants", "AO — CV des intervenants",
    "Compétences et expérience de l'équipe affectée au marché.",
    "AO — CV des intervenants {{document.numero}}",
    _AO_HEADER + [
        block("Intervenant 1 — Chef de projet", "h2"),
        block("Nom : ______________________ · Formation : ______________________ "
              "· Expérience : ______ ans.", "body"),
        block("Missions comparables : ___________________________________________"
              "_____________________________.", "body"),
        block("Rôle sur le marché : pilotage, planning, relation avec le pouvoir "
              "adjudicateur.", "body"),
        block(""),
        block("Intervenant 2 — Expert technique", "h2"),
        block("Nom : ______________________ · Formation : ______________________ "
              "· Expérience : ______ ans.", "body"),
        block("Missions comparables : ___________________________________________"
              "_____________________________.", "body"),
        block("Rôle sur le marché : réalisation, qualité et recette.", "body"),
        block(""),
        block("Intervenant 3 — Appui / référent qualité", "h2"),
        block("Nom : ______________________ · Formation : ______________________ "
              "· Expérience : ______ ans.", "body"),
        block("Rôle sur le marché : suivi qualité, documentation et reporting.",
              "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_attestations", "AO — Attestations et conformité",
    " Liste des attestations administratives et fiscales à joindre.",
    "AO — Attestations {{document.numero}}",
    _AO_HEADER + [
        block("Le candidat joint les attestations et justificatifs suivants :",
              "body"),
        block(""),
        block("• Extrait d'immatriculation (Kbis ou équivalent) de moins de trois mois", "bullet"),
        block("• Attestation de régularité fiscale", "bullet"),
        block("• Attestation de vigilance URSSAF", "bullet"),
        block("• Attestation d'assurance responsabilité civile professionnelle", "bullet"),
        block("• Déclaration sur l'honneur de non-condamnation", "bullet"),
        block("• Attestation relative à l'égalité professionnelle", "bullet"),
        block("• Liste des salariés étrangers soumis à autorisation de travail", "bullet"),
        block("• Certificats de qualité ou labels éventuels", "bullet"),
        block(""),
        block("Chaque pièce est datée et signée. Les originaux peuvent être "
              "demandés par le pouvoir adjudicateur avant attribution.", "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_bordereau_prix", "AO — Bordereau des prix",
    "Détail chiffré des prestations, totaux HT, TVA et TTC.",
    "AO — Bordereau des prix {{document.numero}}",
    _AO_HEADER + [
        block("Le bordereau ci-dessous détaille les prix unitaires et les "
              "quantités de l'offre. Le total constitue le montant de "
              "l'engagement.", "body"),
        block(""),
        block("Désignation | Unité | Quantité | PU HT | Total HT", "body", bold=True),
        block("____________________________________________________________", "body"),
        block("____________________________________________________________", "body"),
        block("____________________________________________________________", "body"),
        block("____________________________________________________________", "body"),
        block("____________________________________________________________", "body"),
        block(""),
        block("Total HT : ______________________ €", "body", bold=True),
        block("TVA (____ %) : ______________________ €", "body"),
        block("Total TTC : ______________________ €", "body", bold=True),
        block(""),
        block("Le tableau Excel détaillé est joint en annexe. Les prix "
              "s'entendent hors taxes, emballage, transport et mise en service "
              "inclus sauf mention contraire.", "body"),
        *_AO_SIGN,
    ])

_ao_template(
    "ao_planning", "AO — Planning prévisionnel",
    "Phasage, durées et jalons de la réponse au marché.",
    "AO — Planning {{document.numero}}",
    _AO_HEADER + [
        block("1. Phasage proposé", "h2"),
        block("Phase 1 — Cadrage : ______ jours · Livrables : note de cadrage, "
              "plan de charge.", "body"),
        block("Phase 2 — Réalisation : ______ jours · Livrables : productions "
              "intermédiaires et recette partielle.", "body"),
        block("Phase 3 — Recette et mise en service : ______ jours · Livrables : "
              "procès-verbal de recette et documentation.", "body"),
        block("Phase 4 — Garantie et accompagnement : ______ mois.", "body"),
        block(""),
        block("2. Jalons contractuels", "h2"),
        block("Jalon 1 : réunion de lancement le __/__/____.", "body"),
        block("Jalon 2 : validation intermédiaire le __/__/____.", "body"),
        block("Jalon 3 : livraison finale le __/__/____.", "body"),
        block(""),
        block("3. Charges et ressources", "h2"),
        block("Charges par phase et par profil : _______________________________."
              " Les moyens sont adaptés en cas de contrainte de calendrier.",
              "body"),
        *_AO_SIGN,
    ])

TEMPLATE_BY_ID = {item["id"]: item for item in TEMPLATES}
CATEGORIES = ["Tous", "Courriers", "Envois & transmissions", "Appels d'offres",
              "Contrats", "Relances", "Autres", "Modèles"]


# ---------------------------------------------------------------------------
# Stockage
# ---------------------------------------------------------------------------
def ensure(dossier):
    if dossier is None:
        return []
    data = dossier.data
    data.setdefault(DATA_KEY, [])
    data.setdefault(META_KEY, {"version": 1, "created": dt.datetime.now().isoformat(timespec="seconds")})
    for doc in data[DATA_KEY]:
        normalise(doc)
    return data[DATA_KEY]


def normalise(doc):
    doc.setdefault("id", "WC-" + uuid.uuid4().hex[:10].upper())
    doc.setdefault("title", "Document sans titre")
    doc.setdefault("kind", "document")
    doc["kind"] = doc["kind"] if doc["kind"] in KIND_LABELS else "document"
    doc.setdefault("status", "Brouillon")
    doc["status"] = doc["status"] if doc["status"] in STATUSES else "Brouillon"
    doc.setdefault("template_id", "")
    doc.setdefault("model_id", "")
    doc.setdefault("template_category", "Mes modèles")
    doc.setdefault("template_description", "")
    doc.setdefault("is_default_model", False)
    doc.setdefault("partner_id", "")
    doc.setdefault("contact_id", "")
    doc.setdefault("document_id", "")
    # Une pièce liée (facture, demande de prix, devis…) suit le courrier dans
    # l'aperçu, le PDF et l'impression. La case est activée par défaut et peut
    # être retirée depuis l'aperçu.
    doc.setdefault("attach_linked", True)
    doc.setdefault("accent", "#14263D")
    doc.setdefault("created", dt.datetime.now().isoformat(timespec="seconds"))
    doc.setdefault("updated", doc.get("created"))
    paper = doc.setdefault("paper", {})
    paper.setdefault("margin", DEFAULT_MARGIN)
    paper.setdefault("margin_mm", DEFAULT_MARGIN_MM)
    paper.setdefault("header", "{{societe.nom}}")
    paper.setdefault("footer", "{{societe.nom}}  ·  {{societe.siret}}  ·  {{societe.cpville}}")
    paper.setdefault("show_header", True)
    paper.setdefault("show_footer", True)
    paper.setdefault("watermark_draft", False)
    paper.setdefault("page_size", "A4")
    doc.setdefault("paragraphs", [])
    doc.setdefault("history", [])
    doc.setdefault("merge_extra", {})
    doc.setdefault("merge_snapshot", {})
    doc.setdefault("version", 1)
    for paragraph in doc["paragraphs"]:
        paragraph.setdefault("style", "body")
        paragraph.setdefault("align", "left")
        runs = paragraph.setdefault("runs", [])
        for item in runs:
            item.setdefault("text", "")
            item.setdefault("bold", False)
            item.setdefault("italic", False)
            item.setdefault("underline", False)
            item.setdefault("strike", False)
            item.setdefault("color", "")
            item.setdefault("size", 0)
            item.setdefault("font", "")
    return doc


def all_documents(dossier):
    docs = list(ensure(dossier))
    docs.sort(key=lambda d: (str(d.get("updated") or ""), str(d.get("created") or "")),
              reverse=True)
    return docs


def get(dossier, doc_id):
    for doc in ensure(dossier):
        if doc.get("id") == doc_id:
            return doc
    return None


def save_document(dossier, doc_id, title=None, paragraphs=None, status=None,
                  kind=None, partner_id=None, document_id=None, contact_id=None,
                  action="Enregistré"):
    doc = get(dossier, doc_id)
    if doc is None:
        return None
    if title is not None:
        doc["title"] = _text(title) or "Document sans titre"
    if paragraphs is not None:
        doc["paragraphs"] = paragraphs
    if status is not None and status in STATUSES:
        doc["status"] = status
    if kind is not None and kind in KIND_LABELS:
        doc["kind"] = kind
    if partner_id is not None:
        previous_partner = _text(doc.get("partner_id"))
        doc["partner_id"] = _text(partner_id)
        if partner_id != previous_partner or not doc.get("contact_id"):
            first = model.partner_contact(dossier.partner(partner_id))
            doc["contact_id"] = str((first or {}).get("id") or "")
    if contact_id is not None:
        doc["contact_id"] = _text(contact_id)
    if document_id is not None:
        doc["document_id"] = _text(document_id)
    doc["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    doc["version"] = int(doc.get("version") or 0) + 1
    doc.setdefault("history", []).insert(0, {
        "at": dt.datetime.now().isoformat(timespec="seconds"),
        "action": action, "user": "Administrateur",
        "words": stats(doc)["words"],
    })
    doc["history"] = doc["history"][:40]
    try:
        dossier.log("Document — " + action, doc.get("title", ""), doc.get("id", ""))
        dossier.save()
    except Exception:
        pass
    return doc


def create_from_template(dossier, template_id="lettre", partner_id="", document_id="",
                         title="", resolve_now=True, kind=None, extra=None,
                         contact_id="", no_partner=False):
    template = TEMPLATE_BY_ID.get(template_id) or TEMPLATE_BY_ID["lettre"]
    partner = dossier.partner(partner_id) if partner_id else None
    linked = dossier.doc(document_id) if document_id else None
    if not partner and linked:
        partner = dossier.partner(linked.get("partner_id"))
    if not partner and not no_partner:
        partner = next((p for p in dossier.partners
                        if p.get("kind") == "customer" and p.get("active_state", 0) == 0), None)
    chosen_contact = model.partner_contact(partner, contact_id) if partner else None
    new_id = "WC-" + uuid.uuid4().hex[:10].upper()
    merge_extra = dict(extra or {})
    if template_id == "contrat_sous_traitance":
        merge_extra["sous_traitance.notre_role"] = normalise_subcontract_role(
            merge_extra.get("sous_traitance.notre_role"))
    if not linked:
        reference = "CTR-" + new_id[-6:]
        merge_extra.setdefault("contrat.numero", reference)
        merge_extra.setdefault("document.numero", reference)
        if template.get("kind") == "contrat":
            merge_extra.setdefault("document.objet", "Prestation de services")
        elif template.get("kind") == "attestation":
            merge_extra.setdefault("document.objet", "Travaux et prestations réalisés")
        else:
            merge_extra.setdefault("document.objet", "Votre dossier")
    paragraphs = copy.deepcopy(template["paragraphs"])
    if resolve_now:
        paragraphs = resolve_paragraphs(paragraphs, dossier, linked, partner, merge_extra,
                                        contact_id=str((chosen_contact or {}).get("id") or ""))
    doc = normalise({
        "id": new_id,
        "title": resolve(title or template["title"], dossier, linked, partner, merge_extra,
                         blank="", contact_id=str((chosen_contact or {}).get("id") or "")),
        "kind": kind or (template["kind"] if template["kind"] != "modele" else "document"),
        "status": "Brouillon",
        "template_id": template_id,
        "partner_id": partner.get("id") if partner else "",
        "contact_id": str((chosen_contact or {}).get("id") or ""),
        "document_id": linked.get("id") if linked else "",
        "accent": template.get("accent", "#14263D"),
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "paragraphs": paragraphs,
        "merge_extra": merge_extra,
        "merge_snapshot": merge_values(dossier, linked, partner, merge_extra,
                                       contact_id=str((chosen_contact or {}).get("id") or "")),
        "history": [{
            "at": dt.datetime.now().isoformat(timespec="seconds"),
            "action": "Créé depuis le modèle « %s »" % template["name"],
            "user": "Administrateur",
        }],
    })
    if template_id == "contrat_sous_traitance":
        role = normalise_subcontract_role(
            (doc.get("merge_extra") or {}).get("sous_traitance.notre_role"))
        doc["subcontract_role"] = role
        doc["subcontract_role_label"] = SUBCONTRACT_ROLE_LABELS[role]
    apply_brand(doc, dossier)
    ensure(dossier).insert(0, doc)
    try:
        dossier.log("Document — document créé",
                    "%s · %s" % (doc["title"], template["name"]), doc["id"])
        dossier.save()
    except Exception:
        pass
    return doc


def model_documents(dossier):
    """Modèles personnalisés enregistrés dans le dossier (kind = modele)."""
    docs = [doc for doc in ensure(dossier)
            if doc.get("kind") == "modele" and doc.get("status") != "Archivé"]
    docs.sort(key=lambda doc: (not bool(doc.get("is_default_model")),
                               str(doc.get("title") or "").lower()))
    return docs


def default_model(dossier):
    models = model_documents(dossier)
    return next((doc for doc in models if doc.get("is_default_model")),
                models[0] if models else None)


def set_default_model(dossier, model_id):
    """Un seul modèle par défaut ; None retire le drapeau."""
    for doc in model_documents(dossier):
        doc["is_default_model"] = bool(model_id and doc.get("id") == model_id)
    try:
        dossier.save()
    except Exception:
        pass
    return next((doc for doc in model_documents(dossier)
                 if doc.get("is_default_model")), None)


def new_model(dossier, title="Nouveau modèle", description="",
              category="Mes modèles"):
    """Modèle vierge éditable : il conserve les champs de fusion."""
    doc = normalise({
        "id": "WC-" + uuid.uuid4().hex[:10].upper(),
        "title": _text(title) or "Nouveau modèle",
        "kind": "modele",
        "status": "Brouillon",
        "template_id": "",
        "template_category": _text(category) or "Mes modèles",
        "template_description": _text(description),
        "paragraphs": [
            block("TITRE DU MODÈLE", style="title", align="left"),
            block("{{societe.nom}}", style="body", align="left"),
            block("", style="body", align="left"),
            block("Objet : {{document.objet}}", style="body", align="left"),
            block("", style="body", align="left"),
            block("{{client.nom}}", style="body", align="left"),
            block("{{client.adresse}}", style="body", align="left"),
            block("{{client.cpville}}", style="body", align="left"),
            block("", style="body", align="left"),
            block("Madame, Monsieur,", style="body", align="left"),
            block("", style="body", align="left"),
            block("Rédigez ici le corps de votre modèle. Les champs entre "
                  "doubles accolades sont remplacés à la création du document.", "body"),
            block("", style="body", align="left"),
            block("Nous vous prions d'agréer, Madame, Monsieur, l'expression de "
                  "nos salutations distinguées.", "body"),
            block("", style="body", align="left"),
            block("{{societe.nom}}", style="signature"),
        ],
        "history": [{"at": dt.datetime.now().isoformat(timespec="seconds"),
                     "action": "Modèle créé", "user": "Administrateur"}],
    })
    apply_brand(doc, dossier)
    ensure(dossier).insert(0, doc)
    try:
        dossier.log("Document — modèle créé", doc["title"], doc["id"])
        dossier.save()
    except Exception:
        pass
    return doc


def create_from_model(dossier, model_id, partner_id="", document_id="",
                      contact_id="", title="", resolve_now=True):
    """Crée un document à partir d'un modèle personnalisé (pas un modèle intégré)."""
    source = get(dossier, model_id)
    if not source or source.get("kind") != "modele":
        return None
    partner = dossier.partner(partner_id) if partner_id else None
    linked = dossier.doc(document_id) if document_id else None
    if not partner and linked:
        partner = dossier.partner(linked.get("partner_id"))
    if not partner:
        partner = next((p for p in dossier.partners
                        if p.get("kind") == "customer" and p.get("active_state", 0) == 0),
                       None)
    chosen_contact = model.partner_contact(partner, contact_id) if partner else None
    paragraphs = copy.deepcopy(source.get("paragraphs") or [])
    merge_extra = copy.deepcopy(source.get("merge_extra") or {})
    if resolve_now:
        paragraphs = resolve_paragraphs(
            paragraphs, dossier, linked, partner, merge_extra,
            contact_id=str((chosen_contact or {}).get("id") or ""))
    base_title = re.sub(r"^(?:Modèle|Modele)\s*[—\-:]\s*", "",
                        str(source.get("title") or "Document"), flags=re.I)
    if not title:
        title = resolve(base_title, dossier, linked, partner, merge_extra, blank="",
                        contact_id=str((chosen_contact or {}).get("id") or ""))
    doc = normalise({
        "id": "WC-" + uuid.uuid4().hex[:10].upper(),
        "title": title or base_title or "Document",
        "kind": "document",
        "status": "Brouillon",
        "template_id": source.get("template_id") or "",
        "model_id": model_id,
        "template_category": source.get("template_category") or "Mes modèles",
        "template_description": source.get("template_description") or "",
        "partner_id": partner.get("id") if partner else "",
        "contact_id": str((chosen_contact or {}).get("id") or ""),
        "document_id": linked.get("id") if linked else "",
        "accent": source.get("accent") or "#14263D",
        "paper": copy.deepcopy(source.get("paper") or {}),
        "paragraphs": paragraphs,
        "merge_extra": merge_extra,
        "merge_snapshot": merge_values(
            dossier, linked, partner, merge_extra,
            contact_id=str((chosen_contact or {}).get("id") or "")),
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "history": [{"at": dt.datetime.now().isoformat(timespec="seconds"),
                     "action": "Créé depuis le modèle Â« %s Â»" % source.get("title", ""),
                     "user": "Administrateur"}],
    })
    ensure(dossier).insert(0, doc)
    try:
        dossier.log("Document — document créé depuis un modèle",
                    "%s · %s" % (doc["title"], source.get("title", "")), doc["id"])
        dossier.save()
    except Exception:
        pass
    return doc


def new_blank(dossier, kind="document", title="Nouveau document"):
    return normalise({
        "id": "WC-" + uuid.uuid4().hex[:10].upper(),
        "title": title, "kind": kind, "status": "Brouillon", "template_id": "",
        "paragraphs": [{"style": "body", "align": "left", "runs": []}],
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "history": [{"at": dt.datetime.now().isoformat(timespec="seconds"),
                     "action": "Création", "user": "Administrateur"}],
    })


def add_blank(dossier, kind="document", title="Nouveau document"):
    doc = new_blank(dossier, kind, title)
    apply_brand(doc, dossier)
    ensure(dossier).insert(0, doc)
    want_save = not dossier.demo
    if want_save:
        try:
            dossier.log("Document — document créé", doc["title"], doc["id"])
            dossier.save()
        except Exception:
            pass
    return doc


def duplicate(dossier, doc_id):
    source = get(dossier, doc_id)
    if not source:
        return None
    copy_doc = copy.deepcopy(source)
    copy_doc["id"] = "WC-" + uuid.uuid4().hex[:10].upper()
    copy_doc["title"] = source.get("title", "Document") + " (copie)"
    copy_doc["status"] = "Brouillon"
    copy_doc["created"] = dt.datetime.now().isoformat(timespec="seconds")
    copy_doc["updated"] = copy_doc["created"]
    copy_doc["version"] = 1
    copy_doc["history"] = [{"at": copy_doc["created"], "action": "Dupliqué",
                            "user": "Administrateur"}]
    ensure(dossier).insert(0, copy_doc)
    try:
        dossier.save()
    except Exception:
        pass
    return copy_doc


def delete(dossier, doc_id):
    docs = ensure(dossier)
    doc = get(dossier, doc_id)
    if not doc:
        return False
    docs.remove(doc)
    try:
        dossier.save()
    except Exception:
        pass
    return True


def archive(dossier, doc_id):
    doc = get(dossier, doc_id)
    if not doc:
        return False
    doc["status"] = "Archivé"
    doc["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    try:
        dossier.save()
    except Exception:
        pass
    return True


def create_from_text(dossier, title, text, kind="document", partner_id="",
                     register=True):
    """Crée un document Document à partir d'un texte brut (CGV, courrier)."""
    paragraphs = []
    heading_seen = False
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if not heading_seen:
            heading_seen = True
            paragraphs.append(block(line, "title"))
            continue
        if line.lower().startswith(("article ", "titre ", "chapitre ")):
            paragraphs.append(block(line, "h2"))
        else:
            paragraphs.append(block(line, "body"))
    if not paragraphs:
        paragraphs = [block("", "body")]
    new_id = "WC-" + uuid.uuid4().hex[:10].upper()
    doc = normalise({
        "id": new_id,
        "title": _text(title) or "Document",
        "kind": kind if kind in KIND_LABELS else "document",
        "status": "Brouillon",
        "template_id": "",
        "partner_id": _text(partner_id),
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "paragraphs": paragraphs,
        "history": [{
            "at": dt.datetime.now().isoformat(timespec="seconds"),
            "action": "Créé depuis un texte",
            "user": "Administrateur",
        }],
    })
    if register:
        ensure(dossier).insert(0, doc)
        try:
            dossier.log("Document — document créé", doc["title"], doc["id"])
            dossier.save()
        except Exception:
            pass
    return doc


def refresh_document(dossier, doc_id):
    """« Mettre à jour depuis les fiches » pour un document Document.

    Les valeurs figées à la création sont conservées dans `merge_snapshot` ;
    on remplace uniquement ce qui a changé (nom, adresse, contact, société)
    sans toucher au texte écrit à la main. Renvoie (nombre, message).
    """
    doc = get(dossier, doc_id)
    if not doc:
        return 0, "Document introuvable."
    partner = dossier.partner(doc.get("partner_id"))
    linked = dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    old = dict(doc.get("merge_snapshot") or {})
    if not old:
        return 0, ("Ce document a été créé avant le suivi des champs : "
                   "recréez-le depuis un modèle pour activer la mise à jour.")
    new = merge_values(dossier, linked, partner, doc.get("merge_extra") or {},
                       contact_id=doc.get("contact_id"))
    pairs = []
    for key, before in old.items():
        after = new.get(key)
        if not isinstance(before, str) or not isinstance(after, str):
            continue
        before, after = before.strip(), after.strip()
        if len(before) < 5 or before == after:
            continue
        if key in ("document.numero", "document.date", "document.echeance",
                   "date_longue", "date_courte", "annee"):
            continue
        pairs.append((before, after))
    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    changed = 0
    for paragraph in doc.get("paragraphs") or []:
        for item in paragraph.get("runs") or []:
            text = str(item.get("text") or "")
            original = text
            for before, after in pairs:
                text = text.replace(before, after)
            if text != original:
                item["text"] = text
                changed += 1
    title = str(doc.get("title") or "")
    for before, after in pairs:
        title = title.replace(before, after)
    if title != doc.get("title"):
        doc["title"] = title
        changed += 1
    doc["merge_snapshot"] = new
    doc["contact_id"] = str((model.partner_contact(
        partner, doc.get("contact_id")) or {}).get("id") or doc.get("contact_id") or "")
    doc["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    doc["version"] = int(doc.get("version") or 0) + 1
    doc.setdefault("history", []).insert(0, {
        "at": doc["updated"],
        "action": "Mise à jour depuis les fiches" if changed
        else "Mise à jour vérifiée",
        "user": "Administrateur",
    })
    doc["history"] = doc["history"][:40]
    try:
        dossier.save()
    except Exception:
        pass
    if not changed:
        return 0, "Aucune valeur de fiche n'a changé."
    return changed, ("%d passage(s) mis à jour depuis la fiche du tiers "
                     "et la société." % changed)


def merge_document(dossier, doc_id, extra=None):
    doc = get(dossier, doc_id)
    if not doc:
        return 0
    partner = dossier.partner(doc.get("partner_id"))
    linked = dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    merged = dict(doc.get("merge_extra") or {})
    merged.update(extra or {})
    values = merge_values(dossier, linked, partner, merged)
    count = 0
    for paragraph in doc.get("paragraphs") or []:
        for item in paragraph.get("runs") or []:
            original = item.get("text", "")
            if not TOKEN_RE.search(original):
                continue
            item["text"] = TOKEN_RE.sub(
                lambda m: values.get(m.group(1), m.group(0)) or m.group(0), original)
            count += 1
    if count:
        doc["merge_extra"] = merged
        doc["merge_snapshot"] = values
        doc["updated"] = dt.datetime.now().isoformat(timespec="seconds")
        doc["version"] = int(doc.get("version") or 0) + 1
        doc.setdefault("history", []).insert(0, {
            "at": doc["updated"], "action": "Champs fusionnés",
            "user": "Administrateur", "words": stats(doc)["words"]})
        try:
            dossier.save()
        except Exception:
            pass
    return count


def create_reminder(dossier, candidate, model="Modèle courtois", level=None):
    """Crée une relance Document depuis une échéance de l'écran Relances.

    Le niveau est borné à 1..4 et les mentions de pénalités viennent des
    réglages de relance du dossier, eux-mêmes lus dans l'IL de l'original
    (SettlementReminderLetterOptionsComplexEntityMember.CreateMembers
    0x06005E90 / RVA 0x217B78 : taux 0..100, indemnité 40 € par défaut).
    """
    commitment = candidate.get("commitment") or {}
    partner = candidate.get("partner") or {}
    settings = dossier.reminder_settings()
    linked = dossier.doc(commitment.get("doc_id")) if commitment.get("doc_id") else None
    level = model_module.clamp_reminder_level(level or candidate.get("level") or 1)
    template_id = "relance_%d" % level
    extra = {
        "relance.niveau": str(level),
        "relance.retard": str(candidate.get("days") or 0),
        "relance.taux": model_module.number_fr(settings["late_penalties_rate"], 2),
        "relance.indemnite": model_module.money(settings["lump_sum_recovery"]),
        "relance.mode": candidate.get("sending_mode_label")
                        or dossier.reminder_sending_mode_label(),
        "document.objet": "Relance facture %s" % commitment.get("doc_number", ""),
    }
    title = "%s — %s" % (TEMPLATE_BY_ID[template_id]["name"], partner.get("name", "client"))
    doc = create_from_template(dossier, template_id, partner.get("id", ""),
                               commit_doc_id(linked), title, extra=extra)
    doc["merge_extra"].update(extra)
    return doc


def commit_doc_id(doc):
    return doc.get("id") if isinstance(doc, dict) else ""


def sample_documents(dossier):
    """Quelques pièces de démonstration, uniquement pour le dossier DÉMO."""
    if not dossier.demo:
        return []
    if ensure(dossier):
        return all_documents(dossier)
    client = next((p for p in dossier.partners
                   if p.get("kind") == "customer" and p.get("name") == "Atelier Brique"), None)
    if not client:
        client = next((p for p in dossier.partners if p.get("kind") == "customer"), None)
    other = next((p for p in dossier.partners
                  if p.get("kind") == "customer" and p.get("name") == "Maison Lumen"), client)
    create_from_template(dossier, "lettre", partner_id=other.get("id") if other else "",
                         title="Courrier de bienvenue — %s" % (other.get("name") if other else "Client"),
                         resolve_now=True)
    doc = create_from_template(dossier, "contrat_prestation",
                               partner_id=client.get("id") if client else "",
                               title="Contrat de prestation — %s" % (client.get("name") if client else "Client"),
                               resolve_now=True)
    doc["status"] = "Brouillon"
    return all_documents(dossier)


# ---------------------------------------------------------------------------
# Import / export .docx
# ---------------------------------------------------------------------------
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XML_NS = "http://www.w3.org/XML/1998/namespace"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _q(tag):
    return "{%s}%s" % (W_NS, tag)


def import_docx(path):
    """Lit un .docx simple et renvoie des paragraphes Document.

    Les tableaux sont aplatis en lignes « cellule | cellule » ; les images et
    les champs complexes sont ignorés. Le but est de reprendre le texte et sa
    mise en forme courante, pas de reproduire un document lourd.
    """
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        if "word/document.xml" not in names:
            raise ValueError("Ce fichier n'est pas un document Word (.docx) lisible.")
        root = ET.fromstring(zf.read("word/document.xml"))
    body = root.find(_q("body"))
    if body is None:
        return []
    paragraphs = []
    style_map = {"Title": "title", "Subtitle": "subtitle", "Heading1": "h1",
                 "Heading2": "h2", "Heading3": "h3", "Quote": "quote"}
    for element in list(body):
        if element.tag == _q("p"):
            paragraph = _docx_paragraph(element, style_map)
            if paragraph:
                paragraphs.append(paragraph)
            if len(paragraphs) > 4000:
                break
        elif element.tag == _q("tbl"):
            for row in element.findall(_q("tr")):
                cells = []
                for cell in row.findall(_q("tc")):
                    text = " ".join(t for p in cell.findall(_q("p"))
                                    for t in [''.join(node.text or "" for node in p.iter(_q("t")))] if t)
                    cells.append(text.strip())
                if any(cells):
                    paragraphs.append({"style": "body", "align": "left",
                                       "runs": [run(" | ".join(cells))]})
    if not paragraphs:
        paragraphs = [{"style": "body", "align": "left", "runs": []}]
    return paragraphs


def _docx_paragraph(element, style_map):
    ppr = element.find(_q("pPr"))
    style = "body"
    align = "left"
    if ppr is not None:
        pstyle = ppr.find(_q("pStyle"))
        if pstyle is not None:
            style = style_map.get(pstyle.get(_q("val"), ""), "body")
        jc = ppr.find(_q("jc"))
        if jc is not None:
            align = {"center": "center", "right": "right", "both": "justify",
                     "distribute": "justify"}.get(jc.get(_q("val"), ""), "left")
        numpr = ppr.find(_q("numPr"))
        if numpr is not None:
            style = "bullet"
    runs = []
    for child in list(element):
        if child.tag == _q("r"):
            text = ""
            for node in child.iter():
                if node.tag == _q("t"):
                    text += node.text or ""
                elif node.tag == _q("tab"):
                    text += "\t"
                elif node.tag == _q("br") or node.tag == _q("cr"):
                    text += "\n"
            if text == "":
                continue
            rpr = child.find(_q("rPr"))
            bold = italic = underline = strike = False
            color = ""
            size = 0
            if rpr is not None:
                bold = rpr.find(_q("b")) is not None
                italic = rpr.find(_q("i")) is not None
                underline = rpr.find(_q("u")) is not None
                strike = rpr.find(_q("strike")) is not None
                colour = rpr.find(_q("color"))
                if colour is not None:
                    value = colour.get(_q("val"), "")
                    if re.fullmatch(r"[0-9A-Fa-f]{6}", value or ""):
                        color = "#" + value.upper()
                sz = rpr.find(_q("sz"))
                if sz is not None:
                    try:
                        size = max(0, int(sz.get(_q("val"), "0")) // 2)
                    except ValueError:
                        size = 0
            runs.append(run(text, bold=bold, italic=italic, underline=underline,
                            strike=strike, color=color, size=size))
    return {"style": style, "align": align, "runs": runs}


def _run_xml(item, default_font="Aptos"):
    text = str(item.get("text", ""))
    props = []
    if item.get("bold"):
        props.append("<w:b/>")
    if item.get("italic"):
        props.append("<w:i/>")
    if item.get("underline"):
        props.append("<w:u w:val=\"single\"/>")
    if item.get("strike"):
        props.append("<w:strike/>")
    if item.get("color"):
        colour = str(item.get("color", "")).lstrip("#")
        if re.fullmatch(r"[0-9A-Fa-f]{6}", colour):
            props.append("<w:color w:val=\"%s\"/>" % colour.upper())
    if item.get("size"):
        try:
            props.append("<w:sz w:val=\"%d\"/>" % int(float(item.get("size")) * 2))
        except (TypeError, ValueError):
            pass
    font = item.get("font") or default_font or "Aptos"
    props.append("<w:rFonts w:ascii=\"%s\" w:hAnsi=\"%s\"/>" % (
        xml_escape(font), xml_escape(font)))
    rpr = "<w:rPr>%s</w:rPr>" % "".join(props) if props else ""
    chunks = []
    for part in re.split(r"(\t|\n)", text):
        if part == "\t":
            chunks.append("<w:tab/>")
        elif part == "\n":
            chunks.append("<w:br/>")
        elif part:
            chunks.append("<w:t xml:space=\"preserve\">%s</w:t>" % xml_escape(part))
    return "<w:r>%s%s</w:r>" % (rpr, "".join(chunks))


DOCX_STYLE_IDS = {
    "title": "Title", "subtitle": "Subtitle", "h1": "Heading1", "h2": "Heading2",
    "h3": "Heading3", "quote": "Quote", "signature": "Signature",
}
DOCX_STYLE_SPACING = {
    "title": ("0", "160"), "subtitle": ("0", "160"), "h1": ("360", "80"),
    "h2": ("160", "80"), "h3": ("160", "80"), "quote": ("80", "160"),
    "signature": ("80", "40"), "body": ("0", "160"), "bullet": ("0", "80"),
    "numbered": ("0", "80"),
}


def _paragraph_xml(paragraph, default_font="Aptos"):
    style = paragraph.get("style", "body")
    if style == "pagebreak" or paragraph_text(paragraph) == PAGE_BREAK:
        return "<w:p><w:r><w:br w:type=\"page\"/></w:r></w:p>"
    align = paragraph.get("align", "left")
    jc = {"center": "center", "right": "right", "justify": "both"}.get(align)
    ppr = []
    style_id = DOCX_STYLE_IDS.get(style)
    if style_id:
        ppr.append("<w:pStyle w:val=\"%s\"/>" % style_id)
    if jc:
        ppr.append("<w:jc w:val=\"%s\"/>" % jc)
    before, after = DOCX_STYLE_SPACING.get(style, ("0", "100"))
    ppr.append("<w:spacing w:before=\"%s\" w:after=\"%s\" w:line=\"276\" w:lineRule=\"auto\"/>"
               % (before, after))
    if style in ("bullet", "numbered"):
        ppr.append("<w:ind w:left=\"425\" w:hanging=\"284\"/>")
    prefix = ""
    if style == "bullet":
        prefix = "• "
    elif style == "numbered":
        prefix = "1. "
    runs = []
    if prefix:
        runs.append(_run_xml(run(prefix), default_font))
    for item in paragraph.get("runs") or []:
        runs.append(_run_xml(item, default_font))
    return "<w:p><w:pPr>%s</w:pPr>%s</w:p>" % ("".join(ppr), "".join(runs))


def _docx_styles(font="Aptos", base_size=12.0, accent="#0F4761"):
    font = xml_escape(font or "Aptos")
    half = max(16, int(round(float(base_size or 12.0) * 2)))
    accent = accent.lstrip("#").upper() or "0F4761"
    # WordCraft 0.20.1 : Title 28 pt, Subtitle 14 pt, titres 1 à 3 20/16/14 pt.
    title_size = max(half + 8, 56)
    subtitle_size = max(half + 2, 28)
    h1_size = max(half + 4, 40)
    h2_size = max(half + 2, 32)
    h3_size = max(half, 28)
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="%s" w:hAnsi="%s"/><w:sz w:val="%d"/><w:color w:val="141414"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="160"/></w:pPr><w:rPr><w:b/><w:sz w:val="%d"/><w:color w:val="141414"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="160"/></w:pPr><w:rPr><w:sz w:val="%d"/><w:color w:val="595959"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="360" w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="%d"/><w:color w:val="%s"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="160" w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="%d"/><w:color w:val="%s"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="160" w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="%d"/><w:color w:val="%s"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="80" w:after="160"/><w:ind w:left="480"/></w:pPr><w:rPr><w:i/><w:color w:val="595959"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Signature"><w:name w:val="Signature"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="80" w:after="40"/></w:pPr><w:rPr><w:i/><w:color w:val="595959"/></w:rPr></w:style>
</w:styles>""" % (font, font, half, title_size, subtitle_size,
                 h1_size, accent, h2_size, accent, h3_size, accent)


def _docx_logo_xml(path):
    """Image de logo pour l'en-tête Word (.docx), dimensionnée sans déformer."""
    if not path or not os.path.isfile(path):
        return ""
    if os.path.splitext(path)[1].lower() not in (".png", ".jpg", ".jpeg"):
        return ""
    dims = dd.image_dimensions(path)
    if not dims:
        return ""
    width, height = dims
    box_w = 90.0 * 12700  # 90 pt utiles
    factor = min(box_w / float(width), (36.0 * 12700) / float(height))
    cx, cy = int(width * factor), int(height * factor)
    return (
        '<w:p><w:pPr><w:jc w:val="right"/></w:pPr><w:r><w:drawing>'
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        '<wp:extent cx="%d" cy="%d"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
        '<wp:docPr id="7" name="Logo"/>'
        '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/>'
        '</wp:cNvGraphicFramePr>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:nvPicPr><pic:cNvPr id="7" name="Logo"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="rIdLogo"/><a:stretch><a:fillRect/>'
        '</a:stretch></pic:blipFill>'
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
        % (cx, cy, cx, cy))


def _docx_header(doc, dossier):
    lines = []
    paper = doc.get("paper") or {}
    logo_xml = ""
    if paper.get("show_logo", True):
        logo_xml = _docx_logo_xml(str(
            paper.get("logo_path")
            or ((dossier.settings or {}).get("company") or {}).get("logo_path")
            or ""))
    partner = dossier.partner(doc.get("partner_id"))
    linked = dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    values = merge_values(dossier, linked, partner, doc.get("merge_extra") or {})
    header = paper.get("header", "")
    title = doc.get("title", "")
    if header:
        lines.append(TOKEN_RE.sub(lambda m: values.get(m.group(1), ""), header))
    if title and title not in lines:
        lines.append(title)
    out = [logo_xml] if logo_xml else []
    for line in lines:
        if not line.strip():
            continue
        out.append("<w:p><w:pPr><w:pStyle w:val=\"Normal\"/><w:jc w:val=\"right\"/></w:pPr>"
                   "<w:r><w:rPr><w:sz w:val=\"17\"/><w:color w:val=\"6F7F91\"/></w:rPr>"
                   "<w:t xml:space=\"preserve\">%s</w:t></w:r></w:p>" % xml_escape(line))
    out.append("<w:p><w:pPr><w:pBdr><w:bottom w:val=\"single\" w:sz=\"4\" w:space=\"4\" "
               "w:color=\"DCE3EB\"/></w:pBdr></w:pPr></w:p>")
    return "".join(out)


def _docx_footer(doc, dossier):
    partner = dossier.partner(doc.get("partner_id"))
    linked = dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    values = merge_values(dossier, linked, partner, doc.get("merge_extra") or {})
    footer = doc.get("paper", {}).get("footer", "")
    left = TOKEN_RE.sub(lambda m: values.get(m.group(1), ""), footer) if footer else APP
    return ("""<w:p><w:pPr><w:pBdr><w:top w:val="single" w:sz="4" w:space="4" w:color="DCE3EB"/></w:pBdr>"""
            """<w:tabs><w:tab w:val="right" w:pos="9350"/></w:tabs></w:pPr>"""
            """<w:r><w:rPr><w:sz w:val="16"/><w:color w:val="6F7F91"/></w:rPr>"""
            """<w:t xml:space="preserve">%s</w:t></w:r>"""
            """<w:r><w:tab/></w:r>"""
            """<w:r><w:rPr><w:sz w:val="16"/><w:color w:val="6F7F91"/></w:rPr>"""
            """<w:t xml:space="preserve">Page </w:t></w:r>"""
            """<w:r><w:fldChar w:fldCharType="begin"/></w:r>"""
            """<w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>"""
            """<w:r><w:fldChar w:fldCharType="separate"/></w:r>"""
            """<w:r><w:t>1</w:t></w:r>"""
            """<w:r><w:fldChar w:fldCharType="end"/></w:r>"""
            """<w:r><w:rPr><w:sz w:val="16"/><w:color w:val="6F7F91"/></w:rPr>"""
            """<w:t xml:space="preserve"> / </w:t></w:r>"""
            """<w:r><w:fldChar w:fldCharType="begin"/></w:r>"""
            """<w:r><w:instrText xml:space="preserve"> NUMPAGES </w:instrText></w:r>"""
            """<w:r><w:fldChar w:fldCharType="separate"/></w:r>"""
            """<w:r><w:t>1</w:t></w:r>"""
            """<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>""" % xml_escape(left))


def export_docx(doc, dossier, path):
    paper = doc.get("paper") or {}
    margin_mm = int(paper.get("margin_mm") or DEFAULT_MARGIN_MM)
    margin = max(720, int(margin_mm * 56.6929))
    body_font = str(paper.get("font") or "Aptos")
    body_size = float(paper.get("font_size") or 12.0)
    accent = str(doc.get("accent") or "#14263D")
    body = "".join(_paragraph_xml(p, body_font) for p in doc.get("paragraphs") or [])
    logo_path = str(paper.get("logo_path")
                    or ((dossier.settings or {}).get("company") or {}).get(
                        "logo_path") or "")
    logo_ext = os.path.splitext(logo_path)[1].lower()
    logo_ok = bool(paper.get("show_logo", True) and logo_path
                   and os.path.isfile(logo_path)
                   and logo_ext in (".png", ".jpg", ".jpeg"))
    header = _docx_header(doc, dossier)
    footer = _docx_footer(doc, dossier)
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<w:body>%s<w:sectPr><w:headerReference w:type="default" r:id="rIdHeader1"/><w:footerReference w:type="default" r:id="rIdFooter1"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="%d" w:right="%d" w:bottom="%d" w:left="%d" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>""" % (
        body, margin, margin, margin, margin)
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>
<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""
    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rIdHeader1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>
<Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
</Relationships>"""
    header_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                  '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                  'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                  'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                  'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
                  + header + '</w:hdr>')
    footer_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                  '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                  + footer + '</w:ftr>')
    now = dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
    title = xml_escape(doc.get("title", "Document"))
    core = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dc:title>%s</dc:title><dc:creator>Gestion Plus — Document</dc:creator><cp:lastModifiedBy>Administrateur</cp:lastModifiedBy>
<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">%s</dcterms:modified>
</cp:coreProperties>""" % (title, now, now)
    app = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
<Application>Gestion Plus Document</Application><DocSecurity>0</DocSecurity><ScaleCrop>false</ScaleCrop>
<Company>Gestion Plus</Company><AppVersion>1.0</AppVersion>
</Properties>"""
    if isinstance(path,(str,bytes,os.PathLike)):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    logo_bytes = None
    if logo_ok:
        try:
            with open(logo_path, "rb") as handle:
                logo_bytes = handle.read()
        except OSError:
            logo_bytes = None
        if logo_bytes:
            content_type = ("image/png" if logo_ext == ".png" else "image/jpeg")
            content_types = content_types.replace(
                "</Types>", '<Default Extension="%s" ContentType="%s"/>\n</Types>'
                % (logo_ext.lstrip("."), content_type))
            doc_rels = doc_rels.replace(
                "</Relationships>",
                '<Relationship Id="rIdLogo" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/image" Target="media/logo%s"/>\n'
                '</Relationships>' % logo_ext)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document)
        zf.writestr("word/styles.xml", _docx_styles(body_font, body_size, accent))
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/header1.xml", header_xml)
        zf.writestr("word/footer1.xml", footer_xml)
        if logo_bytes:
            zf.writestr("word/media/logo%s" % logo_ext, logo_bytes)
        zf.writestr("docProps/core.xml", core)
        zf.writestr("docProps/app.xml", app)
    return path


# ---------------------------------------------------------------------------
# Mise en page A4 et PDF
# ---------------------------------------------------------------------------
# Largeurs AFM Helvetica / Helvetica-Bold (en millièmes de cadratin). Elles
# servent au calcul des lignes du PDF et de l'aperçu, qui utilisent tous deux
# une police de la famille Helvetica/Arial. Sans elles, les mots se touchent
# dans l'aperçu : une approximation globale est trop courte sur le gras.
_HELV = {
    " ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667,
    "'": 191, "(": 333, ")": 333, "*": 389, "+": 584, ",": 278, "-": 333,
    ".": 278, "/": 278, ":": 278, ";": 278, "<": 584, "=": 584, ">": 584,
    "?": 556, "@": 1015, "A": 667, "B": 667, "C": 722, "D": 722, "E": 667,
    "F": 611, "G": 778, "H": 722, "I": 278, "J": 500, "K": 667, "L": 556,
    "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667,
    "T": 611, "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611,
    "[": 278, "\\": 278, "]": 278, "^": 469, "_": 556, "`": 333,
    "a": 556, "b": 556, "c": 500, "d": 556, "e": 556, "f": 278, "g": 556,
    "h": 556, "i": 222, "j": 222, "k": 500, "l": 222, "m": 833, "n": 556,
    "o": 556, "p": 556, "q": 556, "r": 333, "s": 500, "t": 278, "u": 556,
    "v": 500, "w": 722, "x": 500, "y": 500, "z": 500, "{": 334, "|": 260,
    "}": 334, "~": 584, "€": 556, "œ": 944, "Œ": 1000,
}
_HELV_BOLD = {
    " ": 278, "!": 333, '"': 474, "#": 556, "$": 556, "%": 889, "&": 722,
    "'": 238, "(": 333, ")": 333, "*": 389, "+": 584, ",": 278, "-": 333,
    ".": 278, "/": 278, ":": 333, ";": 333, "<": 584, "=": 584, ">": 584,
    "?": 611, "@": 975, "A": 722, "B": 722, "C": 722, "D": 722, "E": 667,
    "F": 611, "G": 778, "H": 722, "I": 278, "J": 556, "K": 722, "L": 611,
    "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667,
    "T": 611, "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611,
    "[": 333, "\\": 278, "]": 333, "^": 584, "_": 556, "`": 333,
    "a": 556, "b": 611, "c": 556, "d": 611, "e": 556, "f": 333, "g": 611,
    "h": 611, "i": 278, "j": 278, "k": 556, "l": 278, "m": 889, "n": 611,
    "o": 611, "p": 611, "q": 611, "r": 389, "s": 556, "t": 333, "u": 611,
    "v": 556, "w": 778, "x": 556, "y": 556, "z": 500, "{": 389, "|": 280,
    "}": 389, "~": 584, "€": 556, "œ": 1000, "Œ": 1000,
}


def text_width(value, size, bold=False):
    table = _HELV_BOLD if bold else _HELV
    total = 0
    for char in str(value or ""):
        width = table.get(char)
        if width is None:
            decomposed = unicodedata.normalize("NFKD", char)
            width = table.get(decomposed[:1], 556) if decomposed else 556
        total += width
    return total * float(size) / 1000.0


STYLE_METRICS = {
    # WordCraft 0.20.1, StyleSheet::builtin (crates/doc/src/styles.rs) :
    # Normal = Aptos 12 pt, interligne 1,15, 8 pt après ; Title = 28 pt ;
    # Subtitle = 14 pt #595959 ; titres 1 à 3 = 20/16/14 pt, 18/8/8 pt avant,
    # 4 pt après, couleur #0F4761.
    "title": {"size": 28.0, "bold": True, "line": 32.2, "before": 0.0, "after": 8.0,
              "color": "#141414"},
    "subtitle": {"size": 14.0, "bold": False, "italic": False, "line": 16.1,
                 "before": 0.0, "after": 8.0, "color": "#595959"},
    "h1": {"size": 20.0, "bold": True, "line": 23.0, "before": 18.0, "after": 4.0,
           "color": HEADING_BLUE},
    "h2": {"size": 16.0, "bold": True, "line": 18.4, "before": 8.0, "after": 4.0,
           "color": HEADING_BLUE},
    "h3": {"size": 14.0, "bold": True, "line": 16.1, "before": 8.0, "after": 4.0,
           "color": HEADING_BLUE},
    "body": {"size": 12.0, "line": 13.8, "before": 0.0, "after": 8.0, "color": "#141414"},
    "quote": {"size": 12.0, "italic": True, "line": 13.8, "before": 4.0, "after": 8.0,
              "color": "#595959", "indent": 24.0},
    "signature": {"size": 12.0, "italic": True, "line": 13.8, "before": 4.0, "after": 2.0,
                  "color": "#595959"},
    "bullet": {"size": 12.0, "line": 13.8, "before": 0.0, "after": 4.0,
               "color": "#141414", "indent": 18.0},
    "numbered": {"size": 12.0, "line": 13.8, "before": 0.0, "after": 4.0,
                 "color": "#141414", "indent": 18.0},
    "pagebreak": {"size": 12.0, "line": 1.0, "before": 0.0, "after": 0.0,
                  "color": "#141414"},
}


def _paragraph_tokens(paragraph):
    """Découpe les runs en mots en conservant leur mise en forme."""
    tokens = []
    for item in paragraph.get("runs") or []:
        text = item.get("text", "")
        base = {
            "bold": bool(item.get("bold")),
            "italic": bool(item.get("italic")),
            "underline": bool(item.get("underline")),
            "strike": bool(item.get("strike")),
            "color": str(item.get("color") or ""),
            "size": int(item.get("size") or 0),
            "font": str(item.get("font") or ""),
        }
        for part in re.findall(r"\S+\s*|\s+", text):
            style = dict(base)
            tokens.append((part, style))
    return tokens


def _token_size(style, metric):
    size = style.get("size") or metric.get("size", 10.0)
    return float(size)


def _layout_line(tokens, max_width, metric):
    lines = []
    current = []
    width = 0.0
    for text, style in tokens:
        if "\n" in text:
            pieces = text.split("\n")
            for index, piece in enumerate(pieces):
                if piece:
                    current.append((piece, style))
                    width += text_width(piece, _token_size(style, metric), style["bold"])
                if index < len(pieces) - 1:
                    lines.append((current, width))
                    current, width = [], 0.0
            continue
        w = text_width(text, _token_size(style, metric), style["bold"])
        if text.isspace():
            if current:
                current.append((text, style))
                width += w
            continue
        if current and width + w > max_width:
            lines.append((current, width))
            current, width = [], 0.0
        current.append((text, style))
        width += w
    if current:
        lines.append((current, width))
    return lines or [([], 0.0)]


def _draw_header_footer(page, doc, dossier, index, total):
    paper = doc.get("paper") or {}
    margin = float(paper.get("margin") or DEFAULT_MARGIN)
    accent = doc.get("accent") or "#14263D"
    partner = dossier.partner(doc.get("partner_id"))
    linked = dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    values = merge_values(dossier, linked, partner, doc.get("merge_extra") or {})
    if paper.get("show_header", True):
        header = str(paper.get("header") or "")
        if header:
            header = TOKEN_RE.sub(lambda m: values.get(m.group(1), ""), header)
        else:
            header = values.get("societe.nom", "")
        style = str(paper.get("header_style") or "band")
        if style == "band":
            # Même bandeau que les factures : logo, société et titre blancs
            # sur la couleur d'accent de la charte.
            page.rect(0, 0, dd.A4_W, 46, accent)
            x = margin
            logo_path = str(paper.get("logo_path")
                            or ((dossier.settings or {}).get("company") or {}).get(
                                "logo_path") or "")
            if paper.get("show_logo", True) and logo_path and os.path.isfile(logo_path):
                lw, lh = dd.fit_image_box(logo_path, 96, 30)
                page.image(logo_path, margin, (46 - lh) / 2.0, lw, lh)
                x = margin + lw + 10
            page.text(x, 9, header, 11.0, True, dd.WHITE, "nw", max_width=250)
            note = str(paper.get("header_note") or "")
            if note:
                note = TOKEN_RE.sub(lambda m: values.get(m.group(1), ""), note)
                if note.strip():
                    page.text(x, 26, note, 6.2, False, "#D8E3EE", "nw",
                              max_width=250)
            page.text(dd.A4_W - margin, 10, doc.get("title", ""), 7.6, True,
                      dd.WHITE, "ne", max_width=190)
            page.text(dd.A4_W - margin, 26,
                      "Document %s" % (values.get("date_courte") or ""),
                      6.2, False, "#D8E3EE", "ne")
        else:
            page.text(margin, 26, header, 7.2, False, "#6F7F91", "nw",
                      max_width=dd.A4_W - 2 * margin - 90)
            page.text(dd.A4_W - margin, 26, doc.get("title", ""), 7.2, True,
                      "#40536A", "ne", max_width=90)
            page.line(margin, 42, dd.A4_W - margin, 42, "#DCE3EB", 0.7)
    if paper.get("show_footer", True):
        footer = str(paper.get("footer") or "")
        if footer:
            footer = TOKEN_RE.sub(lambda m: values.get(m.group(1), ""), footer)
        else:
            footer = APP
        page.text(margin, dd.A4_H - 34, footer, 6.4, False, "#8A99A8", "nw",
                  max_width=dd.A4_W - 2 * margin - 80)
        page.text(dd.A4_W - margin, dd.A4_H - 34, "Page %d / %d" % (index, total),
                  6.4, False, "#8A99A8", "ne")
        page.line(margin, dd.A4_H - 40, dd.A4_W - margin, dd.A4_H - 40, "#E1E7EF", 0.5)
    if paper.get("watermark_draft") and doc.get("status") == "Brouillon":
        page.watermark = "BROUILLON"


def build_pages(doc, dossier):
    normalise(doc)
    paper = doc.get("paper") or {}
    margin = float(paper.get("margin") or DEFAULT_MARGIN)
    max_width = dd.A4_W - 2 * margin
    accent = doc.get("accent") or "#14263D"
    pages = [dd.Page()]
    page = pages[-1]
    y = 58.0

    def new_page():
        nonlocal page, y
        page = dd.Page("next")
        pages.append(page)
        y = 58.0

    y += 10
    numbered = 0
    for paragraph in doc.get("paragraphs") or []:
        style = paragraph.get("style", "body")
        if style == "pagebreak" or paragraph_text(paragraph) == PAGE_BREAK:
            if y > 60:
                new_page()
            continue
        metric = STYLE_METRICS.get(style, STYLE_METRICS["body"])
        text = paragraph_text(paragraph)
        if not text.strip() and style not in ("title", "subtitle"):
            y += max(4.0, metric.get("after", 4.0))
            continue
        tokens = _paragraph_tokens(paragraph)
        if style == "bullet":
            tokens = [("• ", dict(tokens[0][1] if tokens else {"bold": False}))] + tokens
        elif style == "numbered":
            numbered += 1
            tokens = [("%d. " % numbered, dict(tokens[0][1] if tokens else {"bold": False}))] + tokens
        indent = metric.get("indent", 0.0)
        lines = _layout_line(tokens, max_width - indent, metric)
        line_h = metric.get("line", 14.0)
        block_height = metric.get("before", 0.0) + len(lines) * line_h
        # Un titre ne doit pas rester seul en bas de page ; le bloc de
        # signatures reste groupé.
        if y > 120 and style in ("h1", "h2", "h3", "title", "subtitle"):
            if y + block_height + 44 > dd.A4_H - 58:
                new_page()
        if style == "signature" and y > 120 and y + block_height + 3 * line_h > dd.A4_H - 58:
            new_page()
        if (y > 120 and text.strip() in ("Le Prestataire", "Le Client", "Bon pour accord")
                and y + block_height + 3 * line_h > dd.A4_H - 58):
            new_page()
        y += metric.get("before", 0.0)
        align = paragraph.get("align", "left")
        for line_tokens, line_width in lines:
            line_h = metric.get("line", 14.0)
            if y + line_h > dd.A4_H - 58:
                new_page()
            x = margin + indent
            if align == "center":
                x = margin + indent + max(0.0, (max_width - indent - line_width) / 2.0)
            elif align == "right":
                x = margin + indent + max(0.0, (max_width - indent - line_width))
            justify_extra = 0.0
            gaps = len([1 for t, _s in line_tokens if t.endswith(" ") and not t.isspace()])
            if align == "justify" and gaps:
                justify_extra = max(0.0, (max_width - indent - line_width) / float(gaps))
            for token_text, token_style in line_tokens:
                size = _token_size(token_style, metric)
                bold = bool(token_style.get("bold") or metric.get("bold"))
                italic = bool(token_style.get("italic") or metric.get("italic"))
                color = token_style.get("color") or metric.get("color") or "#1D2B3A"
                if token_text:
                    page.text(x, y, token_text, size, bold, color, "nw", italic=italic)
                    width = text_width(token_text, size, bold)
                    if token_style.get("underline"):
                        page.line(x, y + size * 0.98, x + max(1.0, width - 1.0),
                                  y + size * 0.98, color, 0.5)
                    if token_style.get("strike"):
                        page.line(x, y + size * 0.55, x + max(1.0, width - 1.0),
                                  y + size * 0.55, color, 0.5)
                    x += width
                    if token_text.endswith(" ") and justify_extra:
                        x += justify_extra
            y += line_h
        y += metric.get("after", 4.0)
    total = len(pages)
    for index, item in enumerate(pages, 1):
        _draw_header_footer(item, doc, dossier, index, total)
    return pages


def linked_document(doc, dossier):
    """Pièce commerciale liée au document (facture, demande de prix…), si elle existe."""
    if not doc or dossier is None:
        return None
    doc_id = str(doc.get("document_id") or "").strip()
    if not doc_id:
        return None
    try:
        return dossier.doc(doc_id)
    except Exception:
        return None


def linked_pages(doc, dossier, linked=None):
    """Pages A4 de la pièce liée, imprimées à la suite du courrier.

    La pièce garde sa propre mise en page, son en-tête et son pied de page :
    l'aperçu et le PDF montrent donc deux documents à la suite, comme le fait
    l'original EBP lorsqu'une lettre accompagne une facture ou une demande de
    prix. Les pages sont marquées pour que l'aperçu les dessine avec le même
    rendu que la pièce elle-même (cartes, logo, montants alignés à droite).
    """
    linked = linked or linked_document(doc, dossier)
    if not linked:
        return []
    totals = dossier.recalc(linked)
    pages = dd.build_document_pages(dossier, linked, totals)
    label = ("%s %s" % (model.doc_type_label(linked.get("type")),
                        linked.get("number") or "")).strip()
    for page in pages:
        page.from_linked_document = True
        page.source_label = label
    return pages


def build_preview_pages(doc, dossier):
    """Pages de l'aperçu, du PDF et de l'impression : le document puis sa pièce liée."""
    normalise(doc)
    pages = build_pages(doc, dossier)
    if doc.get("attach_linked", True) and doc.get("document_id"):
        pages.extend(linked_pages(doc, dossier))
    return pages


def export_pdf(doc, dossier, path):
    pages = build_preview_pages(doc, dossier)
    paper = doc.get("paper") or {}
    logo = None
    if paper.get("show_logo", True):
        logo = dd.load_logo_image(str(
            paper.get("logo_path")
            or ((dossier.settings or {}).get("company") or {}).get("logo_path")
            or ""))
    data = dd.pages_to_pdf(pages, logo)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def render_html(doc, dossier, standalone=True):
    partner = dossier.partner(doc.get("partner_id"))
    linked = dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    paragraphs = resolve_paragraphs(doc.get("paragraphs") or [], dossier, linked, partner,
                                    doc.get("merge_extra") or {})
    body = []
    for paragraph in paragraphs:
        style = paragraph.get("style", "body")
        if style == "pagebreak" or paragraph_text(paragraph) == PAGE_BREAK:
            body.append('<div class="pagebreak"></div>')
            continue
        if not paragraph_text(paragraph).strip():
            body.append('<p class="body">&nbsp;</p>')
            continue
        classes = "p %s %s" % (style, "align-" + paragraph.get("align", "left"))
        parts = []
        for item in paragraph.get("runs") or []:
            text = html.escape(item.get("text", ""))
            if item.get("bold"):
                text = "<strong>%s</strong>" % text
            if item.get("italic"):
                text = "<em>%s</em>" % text
            if item.get("underline"):
                text = "<u>%s</u>" % text
            if item.get("strike"):
                text = "<s>%s</s>" % text
            if item.get("color"):
                text = '<span style="color:%s">%s</span>' % (
                    html.escape(str(item.get("color"))), text)
            if item.get("size"):
                text = '<span style="font-size:%spx">%s</span>' % (item.get("size"), text)
            parts.append(text)
        prefix = ""
        if style == "bullet":
            prefix = "• "
        elif style == "numbered":
            prefix = "1. "
        body.append('<p class="%s">%s%s</p>' % (classes, prefix, "".join(parts)))
    paper = doc.get("paper") or {}
    margin_mm = int(paper.get("margin_mm") or DEFAULT_MARGIN_MM)
    css = """
    @page { size: A4; margin: %dmm; }
    body { font-family: Aptos, Calibri, 'Segoe UI', Arial, sans-serif; color:#141414; font-size:12pt; line-height:1.15; }
    .page { background:white; max-width: 170mm; margin: 0 auto; padding: 6mm 0; }
    .p { margin: 0 0 4pt; line-height:1.4; }
    .title { font-size:28pt; font-weight:bold; color:#141414; margin-bottom:8pt; }
    .subtitle { font-size:14pt; color:#595959; margin-bottom:8pt; }
    .h1 { font-size:13pt; font-weight:bold; margin:12pt 0 5pt; }
    .h2 { font-size:11.2pt; font-weight:bold; margin:9pt 0 4pt; }
    .h3 { font-size:10.4pt; font-weight:bold; margin:7pt 0 3pt; }
    .quote { font-style:italic; color:#595959; margin-left:24pt; }
    .signature { font-style:italic; color:#40536A; }
    .bullet { margin-left:14pt; }
    .numbered { margin-left:14pt; }
    .align-center { text-align:center; } .align-right { text-align:right; }
    .align-justify { text-align:justify; }
    .pagebreak { page-break-after: always; height:0; }
    header, footer { font-size:7pt; color:#6F7F91; display:flex; justify-content:space-between; }
    header { border-bottom:1px solid #DCE3EB; padding-bottom:4pt; margin-bottom:12pt; }
    footer { border-top:1px solid #DCE3EB; padding-top:4pt; margin-top:16pt; }
    """
    title = html.escape(doc.get("title", "Document"))
    header = resolve(paper.get("header") or "{{societe.nom}}", dossier, linked, partner,
                     doc.get("merge_extra"))
    footer = resolve(paper.get("footer") or APP, dossier, linked, partner,
                     doc.get("merge_extra"))
    page = ('<div class="page"><header><span>%s</span><span>%s</span></header>'
            '<h1 class="title-doc" style="display:none">%s</h1>%s'
            '<footer><span>%s</span><span>Page 1</span></footer></div>'
            % (html.escape(header), title, title, "".join(body), html.escape(footer)))
    if not standalone:
        return page
    return ("<!DOCTYPE html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
            "<title>%s</title><style>%s</style></head><body>%s</body></html>"
            % (title, css, page))


def export_html(doc, dossier, path):
    data = render_html(doc, dossier)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(data)
    return path


def export_text(doc, dossier, path, markdown=False):
    text = plain_text(doc, resolve_tokens=True, dossier=dossier)
    if markdown:
        lines = []
        for paragraph in (doc.get("paragraphs") or []):
            style = paragraph.get("style", "body")
            value = resolve(paragraph_text(paragraph), dossier,
                            dossier.doc(doc.get("document_id")) if doc.get("document_id") else None,
                            dossier.partner(doc.get("partner_id")), doc.get("merge_extra"))
            if style == "pagebreak":
                lines.append("\n---\n")
            elif style == "title":
                lines.append("# " + value)
            elif style in ("h1", "h2", "h3"):
                lines.append("## " + value)
            elif style == "quote":
                lines.append("> " + value)
            elif style == "bullet":
                lines.append("- " + value)
            else:
                lines.append(value)
        text = "\n".join(lines)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def default_filename(doc, extension):
    base = "".join(c if c.isalnum() or c in " -_" else "-" for c in doc.get("title", "document"))
    base = re.sub(r"\s+", "-", base).strip("-").lower() or "document"
    return base + extension
