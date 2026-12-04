# -*- coding: utf-8 -*-
"""Suite Plus — liens entre les dossiers des logiciels de la suite.

Gestion Plus, Compta Plus, Projet Plus, Risk Plus et les logiciels qui
arriveront ensuite travaillent chacun sur leur propre dossier. Pour reconnaître
qu'il s'agit du **même dossier d'entreprise**, chaque logiciel dépose à côté de
son dossier une petite carte lisible par les autres :

- dossier-fichier ``C:\\...\\dossier.json``  ->  ``C:\\...\\dossier.suite.json``
- dossier-répertoire ``C:\\...\\Projet Plus`` ->  ``C:\\...\\Projet Plus\\dossier-suite.json``

La carte contient le code commun du dossier (par exemple ``ATELIERDEMO-4F2A``),
le nom de l'entreprise et le logiciel qui l'a écrite. Comme le format est du
JSON simple, un logiciel futur n'a besoin d'aucune dépendance à Gestion Plus
pour lire cette carte : il peut adopter le même code, puis écrire la sienne.

Le partage facultatif des tiers dépose, à côté de la carte, un fichier
``<dossier>.partage.json`` (ou ``partage-suite.json`` pour un répertoire) avec
les fiches clients et fournisseurs. Gestion Plus ne remplace jamais une fiche
existante : il ajoute seulement les fiches absentes.

Ce module ne dépend que de la bibliothèque standard et ne connaît pas le modèle
métier : il peut être testé seul.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import secrets
import unicodedata
import uuid

FORMAT = "suite-plus-dossier"
PARTAGE_FORMAT = "suite-plus-partage"
VERSION = 1
MARKER_NAME = "dossier-suite.json"
PARTAGE_NAME = "partage-suite.json"
CODE_MAX = 40
JSON_LIMIT = 64 * 1024 * 1024

# Logiciels connus de la suite. L'ordre est celui du menu de liaison. Un
# logiciel futur se déclare librement : la clé « other » ouvre un champ nom.
SOFTWARES = [
    {"key": "gestion", "label": "Gestion Plus", "family": "Gestion commerciale",
     "color": "#DF8770"},
    {"key": "compta", "label": "Compta Plus", "family": "Comptabilité",
     "color": "#7D9CE8"},
    {"key": "projet", "label": "Projet Plus", "family": "Projets, tâches et temps",
     "color": "#5FB99E"},
    {"key": "risk", "label": "Risk Plus", "family": "Risques, conformité et audits",
     "color": "#C39B62"},
    {"key": "paie", "label": "Paie Plus", "family": "Paie et ressources humaines",
     "color": "#9B8AE0"},
    {"key": "crm", "label": "CRM Plus", "family": "Relation client",
     "color": "#A79AE8"},
    {"key": "other", "label": "Autre logiciel de la suite", "family": "Nom libre",
     "color": "#847C9C"},
]


def _text(value):
    return str(value or "").strip()


def ascii_text(value):
    """Retire les accents sans dépendre d'une locale."""
    return unicodedata.normalize("NFKD", str(value or "")).encode(
        "ascii", "ignore").decode("ascii")


def normalise_code(value):
    """Code commun : majuscules, chiffres et tirets, 40 caractères au plus."""
    text = ascii_text(value).upper()
    text = re.sub(r"[^A-Z0-9]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text[:CODE_MAX].strip("-")


def valid_code(value):
    code = normalise_code(value)
    return bool(3 <= len(code) <= CODE_MAX and re.match(r"^[A-Z0-9][A-Z0-9-]*[A-Z0-9]$", code))


def generate_code(company_name):
    """Code lisible et stable en apparence : ATELIERDEMO-4F2A."""
    slug = normalise_code(company_name).replace("-", "")[:16] or "DOSSIER"
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    suffix = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{slug}-{suffix}"


def software(key):
    for row in SOFTWARES:
        if row["key"] == key:
            return dict(row)
    return dict(SOFTWARES[-1])


def software_label(key, custom=""):
    row = software(key)
    if row["key"] == "other":
        return _text(custom) or "Autre logiciel"
    return row["label"]


def software_family(key, custom=""):
    row = software(key)
    if row["key"] == "other":
        return "Logiciel de la suite"
    return row["family"]


def is_known_software(key):
    return any(row["key"] == key for row in SOFTWARES)


# ---------------------------------------------------------------------------
# chemins des cartes et des partages
# ---------------------------------------------------------------------------
def marker_path(path):
    """Carte du dossier : à côté du fichier, ou dans le répertoire."""
    path = os.path.abspath(path)
    if os.path.isdir(path):
        return os.path.join(path, MARKER_NAME)
    stem, _ext = os.path.splitext(path)
    return stem + ".suite.json"


def partage_path(path, software_key="gestion"):
    """Fichier de partage d'un logiciel : un nom par logiciel, jamais écrasé.

    Gestion Plus écrit ``*.partage-gestion.json`` ; Projet Plus écrira
    ``*.partage-projet.json`` dans le même dossier. Chacun lit les fichiers des
    autres sans jamais réécrire le sien par-dessus.
    """
    path = os.path.abspath(path)
    key = re.sub(r"[^a-z0-9]+", "-", ascii_text(software_key).lower()).strip("-") or "autre"
    if os.path.isdir(path):
        return os.path.join(path, f"partage-{key}.json")
    stem, _ext = os.path.splitext(path)
    return f"{stem}.partage-{key}.json"


def other_partage_paths(path, software_key="gestion"):
    """Tous les fichiers de partage des autres logiciels, dans le même coin."""
    path = os.path.abspath(path)
    if os.path.isdir(path):
        folder = path
        pattern = re.compile(r"^partage-[a-z0-9-]+\.json$")
    else:
        folder = os.path.dirname(path) or "."
        stem = os.path.splitext(os.path.basename(path))[0]
        pattern = re.compile(r"^" + re.escape(stem) + r"\.partage-[a-z0-9-]+\.json$")
    own = os.path.normcase(os.path.abspath(partage_path(path, software_key)))
    found = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    for name in names:
        if not pattern.match(name.lower()):
            continue
        candidate = os.path.abspath(os.path.join(folder, name))
        if os.path.normcase(candidate) == own:
            continue
        found.append(candidate)
    return found



def same_path(left, right):
    try:
        return os.path.normcase(os.path.realpath(left)) == os.path.normcase(
            os.path.realpath(right))
    except OSError:
        return os.path.normcase(os.path.abspath(left)) == os.path.normcase(
            os.path.abspath(right))


def now_text():
    return dt.datetime.now().isoformat(timespec="seconds")


def _atomic_write_json(path, payload):
    folder = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(folder, exist_ok=True)
    tmp = f"{path}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def _read_json(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > JSON_LIMIT:
            return None
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except (OSError, ValueError, UnicodeDecodeError):
        return None


# ---------------------------------------------------------------------------
# lecture d'un dossier d'un autre logiciel
# ---------------------------------------------------------------------------
def _company_name(data):
    if not isinstance(data, dict):
        return ""
    company = data.get("company")
    if isinstance(company, dict) and _text(company.get("name")):
        return _text(company.get("name"))
    settings = data.get("settings")
    if isinstance(settings, dict):
        company = settings.get("company")
        if isinstance(company, dict) and _text(company.get("name")):
            return _text(company.get("name"))
    for key in ("company_name", "companyName", "raison_sociale", "name"):
        if _text(data.get(key)):
            return _text(data.get(key))
    return ""


def _software_name(data):
    if not isinstance(data, dict):
        return ""
    for key in ("software", "module", "app", "application"):
        value = data.get(key)
        if isinstance(value, dict):
            value = value.get("name") or value.get("label")
        if _text(value):
            return _text(value)
    return ""


def _count(value):
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict):
        for key in ("items", "rows", "records"):
            if isinstance(value.get(key), list):
                return len(value[key])
    return 0


def _fill_from_json(info, path):
    data = _read_json(path)
    if not isinstance(data, dict):
        return False
    info["company"] = _company_name(data) or info["company"]
    info["software"] = _software_name(data) or info["software"]
    info["partners"] = _count(data.get("partners")) or _count(data.get("tiers")) or _count(
        data.get("third_parties"))
    info["documents"] = _count(data.get("documents"))
    info["projects"] = _count(data.get("projects")) or _count(data.get("projets"))
    info["risks"] = _count(data.get("risks")) or _count(data.get("risques"))
    if info["company"]:
        info["label"] = info["company"]
    return True


def dossier_info(path):
    """Décrit un dossier visé : entreprise, logiciel, code et contenus."""
    path = os.path.abspath(str(path or ""))
    info = {
        "path": path, "exists": bool(path and os.path.exists(path)),
        "is_dir": os.path.isdir(path), "label": os.path.basename(path.rstrip("\\/")) or path,
        "company": "", "software": "", "partners": 0, "documents": 0,
        "projects": 0, "risks": 0, "marker": None, "marker_path": "",
    }
    if not info["exists"]:
        return info
    info["marker_path"] = marker_path(path)
    info["marker"] = read_marker(path)
    if not info["is_dir"]:
        _fill_from_json(info, path)
        return info
    # Un dossier-répertoire : on cherche un fichier de dossier évident, puis
    # le premier JSON lisible qui ressemble à un dossier (sans jamais lire une
    # carte ni un partage).
    candidates = ("dossier.json", "data.json", "dossier-suite-donnees.json",
                  "base.json", "database.json")
    for name in candidates:
        candidate = os.path.join(path, name)
        if os.path.isfile(candidate) and _fill_from_json(info, candidate):
            break
    else:
        try:
            names = sorted(os.listdir(path))
        except OSError:
            names = []
        for name in names[:80]:
            lower = name.lower()
            if not lower.endswith(".json") or lower.endswith(".suite.json") \
                    or lower == PARTAGE_NAME or lower.endswith(".partage.json"):
                continue
            if _fill_from_json(info, os.path.join(path, name)):
                break
    if not info["company"] and info["marker"]:
        info["company"] = _text(info["marker"].get("company")) or _text(
            info["marker"].get("label"))
    if info["company"]:
        info["label"] = info["company"]
    return info


# ---------------------------------------------------------------------------
# carte du dossier
# ---------------------------------------------------------------------------
def read_marker(path):
    marker = _read_json(marker_path(path))
    if not isinstance(marker, dict):
        return None
    code = normalise_code(marker.get("code"))
    if not code:
        return None
    return {
        "format": _text(marker.get("format")) or FORMAT,
        "version": marker.get("version") or VERSION,
        "code": code,
        "label": _text(marker.get("label")),
        "company": _text(marker.get("company")),
        "software": _text(marker.get("software")),
        "software_key": _text(marker.get("software_key")),
        "dossier_path": _text(marker.get("dossier_path")),
        "updated_at": _text(marker.get("updated_at")),
    }


def build_marker(code, label="", company="", software_name="", software_key="",
                 dossier_path=""):
    return {
        "format": FORMAT,
        "version": VERSION,
        "code": normalise_code(code),
        "label": _text(label),
        "company": _text(company),
        "software": _text(software_name),
        "software_key": _text(software_key),
        "dossier_path": os.path.abspath(dossier_path) if dossier_path else "",
        "updated_at": now_text(),
    }


def write_marker(path, payload):
    """Écrit la carte, sans écraser un fichier qui n'en est pas une."""
    target = marker_path(path)
    if os.path.exists(target):
        existing = _read_json(target)
        if not isinstance(existing, dict):
            raise OSError(
                f"Le fichier {os.path.basename(target)} existe déjà et n'est pas "
                "une carte de dossier Suite Plus.")
    return _atomic_write_json(target, payload)


def ensure_marker(path, code, label="", company="", software_name="Gestion Plus",
                  software_key="gestion", dossier_path=""):
    """Écrit la carte, sans écraser un code différent sans le dire."""
    current = read_marker(path)
    if current and current.get("code") and normalise_code(code) != current["code"]:
        return False, current
    payload = build_marker(code, label=label, company=company,
                           software_name=software_name, software_key=software_key,
                           dossier_path=dossier_path or path)
    return True, write_marker(path, payload)


# ---------------------------------------------------------------------------
# partage des tiers
# ---------------------------------------------------------------------------
def shared_partners(partners):
    """Fiches clients/fournisseurs publiques, sans donnée interne inutile."""
    rows = []
    for partner in partners or []:
        if not isinstance(partner, dict) or partner.get("archived"):
            continue
        name = _text(partner.get("name"))
        if not name:
            continue
        code = _text(partner.get("id")).upper()
        kind = _text(partner.get("kind")) or "customer"
        if kind not in ("customer", "supplier"):
            continue
        siret = "".join(ch for ch in _text(partner.get("siret")) if ch.isdigit())
        rows.append({
            "id": code,
            "name": name,
            "kind": kind,
            "city": _text(partner.get("city")),
            "zip": _text(partner.get("zip")),
            "country": _text(partner.get("country")),
            "address1": _text(partner.get("address1")),
            "address2": _text(partner.get("address2")),
            "email": _text(partner.get("email")),
            "phone": _text(partner.get("phone")),
            "mobile": _text(partner.get("mobile")),
            "website": _text(partner.get("website")),
            "siret": siret if len(siret) == 14 else "",
            "vat_number": _text(partner.get("vat_number")),
            "source_software": "Gestion Plus",
        })
    return rows


def build_partage(code, company, partners):
    return {
        "format": PARTAGE_FORMAT,
        "version": VERSION,
        "code": normalise_code(code),
        "company": _text(company),
        "software": "Gestion Plus",
        "generated_at": now_text(),
        "partners": shared_partners(partners),
    }


def write_partage(path, payload, software_key="gestion"):
    return _atomic_write_json(partage_path(path, software_key), payload)


def read_partage(path, software_key="gestion"):
    data = _read_json(partage_path(path, software_key))
    if not isinstance(data, dict):
        return None
    rows = data.get("partners")
    if not isinstance(rows, list):
        rows = []
    return {
        "code": normalise_code(data.get("code")),
        "company": _text(data.get("company")),
        "software": _text(data.get("software")),
        "generated_at": _text(data.get("generated_at")),
        "partners": [row for row in rows if isinstance(row, dict)],
    }


def read_other_partages(path, current_code, software_key="gestion"):
    """Partages des autres logiciels, limités au même dossier commun."""
    expected = normalise_code(current_code)
    rows = []
    for candidate in other_partage_paths(path, software_key):
        data = _read_json(candidate)
        if not isinstance(data, dict):
            continue
        code = normalise_code(data.get("code"))
        if code and expected and code != expected:
            continue
        partners = data.get("partners")
        if not isinstance(partners, list):
            continue
        rows.append({
            "path": candidate,
            "software": _text(data.get("software")),
            "company": _text(data.get("company")),
            "generated_at": _text(data.get("generated_at")),
            "partners": [row for row in partners if isinstance(row, dict)],
        })
    return rows


def read_partners_from_dossier(path):
    """Fiches d'un dossier JSON d'un autre logiciel, quand il en publie."""
    target = path
    if os.path.isdir(path):
        target = ""
        for name in ("dossier.json", "data.json", "dossier-suite-donnees.json",
                     "base.json", "database.json"):
            candidate = os.path.join(path, name)
            if os.path.isfile(candidate):
                target = candidate
                break
    data = _read_json(target) if target else None
    if not isinstance(data, dict):
        return []
    partners = data.get("partners")
    if not isinstance(partners, list):
        partners = data.get("tiers")
    if not isinstance(partners, list):
        return []
    return [row for row in partners if isinstance(row, dict)
            and _text(row.get("name"))]



def merge_partners(existing, incoming):
    """Ajoute les fiches inconnues, sans jamais écraser une fiche existante.

    Une fiche est reconnue par son code (id) puis par son nom et son type. Le
    SIRET invalide est retiré : la fiche doit pouvoir être enregistrée dans
    Gestion Plus sans être refusée.
    """
    known_ids = {_text(p.get("id")).upper() for p in existing or [] if isinstance(p, dict)}
    known_names = {
        (_text(p.get("name")).casefold(), _text(p.get("kind")) or "customer")
        for p in existing or [] if isinstance(p, dict)
    }
    additions = []
    skipped = 0
    for row in incoming or []:
        if not isinstance(row, dict):
            skipped += 1
            continue
        name = _text(row.get("name"))
        if not name:
            skipped += 1
            continue
        kind = _text(row.get("kind")) or "customer"
        if kind not in ("customer", "supplier"):
            kind = "customer"
        key = (name.casefold(), kind)
        ident = _text(row.get("id")).upper()
        if key in known_names or (ident and ident in known_ids):
            skipped += 1
            continue
        siret = "".join(ch for ch in _text(row.get("siret")) if ch.isdigit())
        payload = {
            "id": "",
            "name": name,
            "kind": kind,
            "city": _text(row.get("city")),
            "zip": _text(row.get("zip")),
            "country": _text(row.get("country")) or "France",
            "address1": _text(row.get("address1")),
            "address2": _text(row.get("address2")),
            "email": _text(row.get("email")),
            "phone": _text(row.get("phone")),
            "mobile": _text(row.get("mobile")),
            "website": _text(row.get("website")),
            "siret": siret if len(siret) == 14 else "",
            "vat_number": _text(row.get("vat_number")),
            "active_state": 0,
        }
        additions.append(payload)
        known_names.add(key)
        if ident:
            known_ids.add(ident)
    return additions, skipped


def unique_partner_id(existing, software_key=""):
    prefix = {"projet": "PRJ", "risk": "RSK", "compta": "CPT",
              "paie": "PAI", "crm": "CRM"}.get(software_key, "SUITE")
    known = {_text(p.get("id")).upper() for p in existing or [] if isinstance(p, dict)}
    while True:
        candidate = f"{prefix}-{uuid.uuid4().hex[:8].upper()}"
        if candidate not in known:
            return candidate


# ---------------------------------------------------------------------------
# état d'un lien
# ---------------------------------------------------------------------------
STATUS_LABELS = {
    "linked": "Lié",
    "to_link": "Carte à créer",
    "other_code": "Autre code",
    "missing": "Introuvable",
    "folder": "Dossier",
    "unreadable": "Illisible",
}


def link_status(link, info, current_code):
    """État lisible d'un lien, calculé à chaque affichage."""
    if not info.get("exists"):
        return "missing", STATUS_LABELS["missing"]
    marker = info.get("marker") or {}
    marker_code = normalise_code(marker.get("code"))
    if not marker_code:
        return "to_link", STATUS_LABELS["to_link"]
    if marker_code != normalise_code(current_code):
        return "other_code", f"Code {marker_code}"
    return "linked", STATUS_LABELS["linked"]


def format_datetime(value):
    """Date lisible JJ/MM/AAAA HH:MM, ou un tiret."""
    text = _text(value)
    if not text:
        return "—"
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return text[:16]


def new_link_id():
    return "LNK-" + uuid.uuid4().hex[:10].upper()
