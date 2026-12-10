# -*- coding: utf-8 -*-
"""Import en masse des clients (Excel, CSV, Notion, GridCraft, copier-coller).

Le module ne dépend que de la bibliothèque standard et du dossier métier.
Il ne touche à aucune donnée avant l'appel explicite à ``apply_preview`` :
l'interface peut donc montrer le mapping, l'avertissement et le contrôle des
doublons avant que la moindre fiche ne soit créée.

Trois sources sont lues de la même façon :

* un fichier ``.xlsx`` (Excel, LibreOffice, export Notion) ;
* un fichier ``.csv`` / ``.txt`` / ``.tsv`` (point-virgule, virgule,
  tabulation ou barre verticale) ;
* un texte collé depuis Excel, Notion ou GridCraft.

Les colonnes sont reconnues automatiquement par leurs titres, puis la
personne peut corriger chaque correspondance. Les doublons sont cherchés sur
le code, le nom, l'e-mail et le SIRET, y compris entre deux lignes du même
fichier.
"""
from __future__ import annotations

import copy
import csv
import datetime as dt
import io
import json
import os
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET

import model

# Champs proposés dans l'assistant. L'ordre est celui des listes déroulantes.
FIELD_DEFS = [
    ("code", "Code client",
     ("code", "code client", "n client", "no client", "numero client",
      "reference", "ref", "reference client", "identifiant", "id client")),
    ("name", "Nom / raison sociale",
     ("nom", "nom client", "raison sociale", "societe", "entreprise", "client",
      "company", "name", "nom ou raison sociale", "nom et prenom",
      "nom prenom", "nom complet", "denomination")),
    ("contact_name", "Nom du contact",
     ("nom du contact", "contact", "nom contact", "contact name",
      "interlocuteur", "nom de famille", "nom de naissance",
      "last name", "lastname", "surname")),
    ("first_name", "Prénom du contact",
     ("prenom", "prenom du contact", "first name", "firstname", "prenom contact")),
    ("civility", "Civilité du contact",
     ("civilite", "civility", "titre")),
    ("address1", "Adresse",
     ("adresse", "adresse 1", "adresse ligne 1", "address", "address1",
      "adresse principale", "rue")),
    ("address2", "Complément d'adresse",
     ("complement", "complement d adresse", "adresse 2", "address2",
      "ligne 2", "batiment", "zone")),
    ("zip", "Code postal",
     ("cp", "code postal", "postal code", "zip", "zipcode", "code postale")),
    ("city", "Ville",
     ("ville", "city", "commune", "localite")),
    ("country", "Pays",
     ("pays", "country", "code pays", "pays de facturation")),
    ("email", "E-mail",
     ("email", "e mail", "mail", "courriel", "adresse mail", "adresse email",
      "email client")),
    ("phone", "Téléphone",
     ("telephone", "tel", "phone", "fixe", "telephone fixe", "phone number")),
    ("mobile", "Portable",
     ("portable", "mobile", "gsm", "cellulaire", "telephone portable")),
    ("siren", "SIREN",
     ("siren", "n siren", "numero siren", "siren entreprise",
      "siren societe")),
    ("siret", "SIRET",
     ("siret", "n siret", "numero siret", "siret entreprise",
      "siret siren", "siret ou siren")),
    ("vat_number", "N° TVA intracommunautaire",
     ("tva", "n tva", "numero tva", "tva intracom", "tva intracommunautaire",
      "tva intra", "vat", "vat number", "numero de tva")),
    ("website", "Site web",
     ("site", "site web", "website", "web", "url", "site internet")),
    ("family", "Famille de clients",
     ("famille", "family", "categorie", "segment", "famille client")),
    ("colleague", "Commercial",
     ("commercial", "commerciale", "colleague", "representant", "vendeur",
      "charge de compte", "chargee de compte")),
    ("is_prospect", "Prospect (oui / non)",
     ("prospect", "is prospect", "type de fiche", "type")),
    ("notes", "Notes",
     ("notes", "note", "commentaire", "commentaires", "remarque", "remarques",
      "memo", "informations")),
    # Colonnes que l'on retrouve dans un classeur Tableur exporté, afin que
    # l'export Excel puisse être réimporté et mettre à jour la fiche entière.
    ("legal_form", "Forme juridique",
     ("forme", "forme juridique", "legal form", "statut juridique")),
    ("active_state", "Statut de la fiche",
     ("statut", "statut fiche", "etat", "etat fiche", "active state")),
    ("discount", "Remise client (%)",
     ("remise", "remise %", "remise client", "remise pied", "discount")),
    ("financial_discount", "Escompte (%)",
     ("escompte", "escompte %", "escompte financier",
      "financial discount")),
    ("settlement_mode", "Mode de règlement",
     ("mode de reglement", "reglement", "condition de paiement",
      "mode paiement", "payment mode")),
    ("due_days", "Délai de paiement (jours)",
     ("delai", "delai j", "delai de paiement", "delai paiement",
      "echeance jours", "due days")),
    ("allowed_amount", "Encours autorisé",
     ("encours autorise", "encours", "plafond encours",
      "montant autorise", "allowed amount")),
    ("account", "Compte comptable",
     ("compte", "compte comptable", "compte collectif", "account")),
    ("subsidiary", "Compte auxiliaire",
     ("auxiliaire", "compte auxiliaire", "subsidiary")),
    ("price_list", "Catégorie tarifaire",
     ("categorie tarifaire", "tarif", "liste de prix", "grille tarifaire",
      "price list")),
]
FIELD_KEYS = [key for key, _label, _aliases in FIELD_DEFS]
FIELD_LABELS = {key: label for key, label, _aliases in FIELD_DEFS}
FIELD_ALIASES = {key: aliases for key, _label, aliases in FIELD_DEFS}

# Un export de carnet de contacts présente souvent « Société (ou Client) »
# puis « Nom » et « Prénom » : ici le nom est celui de l'interlocuteur, pas
# celui de la fiche client. Sans cette distinction, la fiche prenait le nom de
# famille du contact et le vrai nom restait sur le contact existant, d'où des
# fiches mélangées (demande du 4 décembre 2026).
_COMPANY_HEADERS = frozenset((
    "societe", "entreprise", "client", "nom du client", "nom client",
    "raison sociale", "denomination", "tiers", "third", "company",
    "customer", "organisation", "organization",
))
_PERSON_LAST_HEADERS = frozenset((
    "nom", "nom du contact", "nom contact", "nom de famille",
    "nom de naissance", "last name", "lastname", "surname",
))
_PERSON_FIRST_HEADERS = frozenset((
    "prenom", "prenom du contact", "prenom contact", "first name",
    "firstname", "given name",
))
# Colonnes qui désignent explicitement l'interlocuteur (et non la société).
_EXPLICIT_CONTACT_HEADERS = frozenset((
    "contact", "nom du contact", "nom contact", "contact name",
    "interlocuteur",
))

DUPLICATE_POLICIES = ("skip", "update", "create")
DUPLICATE_LABELS = {
    "skip": "Ignorer les doublons",
    "update": "Mettre à jour la fiche existante",
    "create": "Créer une nouvelle fiche",
}
DUPLICATE_FIELD_LABELS = {
    "code": "code", "name": "nom", "email": "e-mail",
    "siret": "SIRET", "batch": "fichier",
}

_DELIMITERS = ("\t", ";", ",", "|")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LEGAL_SUFFIXES = (" sarl", " sas", " sasu", " eurl", " sa", " sci", " scp",
                   " eirl", " sas u", " sasu", " gmbh", " ltd", " inc", " llc")


# ---------------------------------------------------------------------------
# texte et colonnes
# ---------------------------------------------------------------------------
def fold(value):
    """Comparaison sans accent, sans casse et sans ponctuation superflue."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.casefold().replace("&", " et ")
    text = re.sub(r"[^0-9a-z]+", " ", text)
    return " ".join(text.split())


def normalise_header(value):
    return fold(value)


def _ascii(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def cell_text(value):
    """Texte propre d'une cellule, sans le « .0 » des nombres Excel."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "oui" if value else "non"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return ("%.15g" % value).replace(",", ".")
    return str(value).strip()


def clean_code(value):
    """Code client compatible avec la clé de 20 caractères du dossier."""
    raw = _ascii(cell_text(value)).upper()
    raw = re.sub(r"[^A-Z0-9._-]+", "-", raw).strip("-._")
    raw = re.sub(r"-{2,}", "-", raw)
    return raw[:20]


def generate_code(dossier, used=None):
    """Code CLIxxx libre, sans collision avec le dossier ni avec le fichier."""
    used = {str(code).upper() for code in (used or set())}
    taken = {str(p.get("id", "")).upper() for p in dossier.partners}
    taken.update(used)
    highest = 0
    for code in taken:
        if code.startswith("CLI") and code[3:].isdigit():
            highest = max(highest, int(code[3:]))
    number = highest + 1
    while f"CLI{number:03d}" in taken:
        number += 1
    return f"CLI{number:03d}"


def guess_mapping(headers):
    """Correspondance proposée : chaque titre reconnu reçoit son champ."""
    mapping = {}
    used = set()
    folded = [normalise_header(header) for header in (headers or [])]
    # Liste de contacts : la société désigne la fiche, Nom/Prénom le contact.
    # On force cette lecture avant la correspondance générique, car « Nom »
    # est aussi un alias du nom de la fiche client.
    company = next((index for index, key in enumerate(folded)
                    if key in _COMPANY_HEADERS), None)
    person_last = next((index for index, key in enumerate(folded)
                        if key in _PERSON_LAST_HEADERS and index != company),
                       None)
    person_first = next((index for index, key in enumerate(folded)
                         if key in _PERSON_FIRST_HEADERS
                         and index not in (company, person_last)), None)
    explicit_contact = next((index for index, key in enumerate(folded)
                             if key in _EXPLICIT_CONTACT_HEADERS), None)
    if company is not None and person_last is not None:
        mapping[company] = "name"
        if explicit_contact is not None:
            # Une colonne « Contact » / « Nom du contact » nomme déjà
            # l'interlocuteur : elle prime sur un simple « Nom ».
            mapping[explicit_contact] = "contact_name"
        else:
            mapping[person_last] = "contact_name"
        if person_first is not None:
            mapping[person_first] = "first_name"
        used.update(mapping.values())
    for index, header in enumerate(headers or []):
        if index in mapping:
            continue
        key = normalise_header(header)
        if not key:
            continue
        chosen = ""
        # D'abord un titre exactement égal (le plus fiable).
        for field, aliases in FIELD_ALIASES.items():
            if field in used:
                continue
            if key in aliases:
                chosen = field
                break
        if not chosen:
            # Puis un titre qui contient l'alias, du plus long au plus court.
            candidates = []
            for field, aliases in FIELD_ALIASES.items():
                if field in used:
                    continue
                for alias in aliases:
                    if len(alias) >= 4 and alias in key:
                        candidates.append((len(alias), field))
            if candidates:
                candidates.sort(reverse=True)
                chosen = candidates[0][1]
        if chosen:
            mapping[index] = chosen
            used.add(chosen)
    return mapping


def mapping_field_list(mapping):
    return [FIELD_LABELS.get(mapping.get(i, ""), "") for i in range(max(mapping) + 1)] if mapping else []


def mapping_warnings(mapping):
    """Signale les colonnes qui pointent vers le même champ."""
    warnings = []
    seen = {}
    for index in sorted(mapping or {}):
        field = mapping[index]
        if not field:
            continue
        if field in seen:
            warnings.append(
                f"Les colonnes {seen[field] + 1} et {index + 1} visent le même "
                f"champ « {FIELD_LABELS.get(field, field)} » : la première est utilisée.")
        else:
            seen[field] = index
    return warnings


# ---------------------------------------------------------------------------
# lecture des sources
# ---------------------------------------------------------------------------
def detect_delimiter(text):
    """Choisit le séparateur le plus probable d'un texte tabulé ou CSV."""
    lines = [line for line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
             if line.strip()][:12]
    if not lines:
        return "\t"
    best = "\t"
    best_score = -1
    for delimiter in _DELIMITERS:
        counts = []
        for line in lines:
            # Les séparateurs entre guillemets ne comptent pas.
            in_quotes = False
            count = 0
            for ch in line:
                if ch == '"':
                    in_quotes = not in_quotes
                elif ch == delimiter and not in_quotes:
                    count += 1
            counts.append(count)
        if not counts or max(counts) == 0:
            continue
        non_zero = [count for count in counts if count > 0]
        # Un bon séparateur est présent sur presque toutes les lignes, avec
        # le même nombre de colonnes : c'est le cas d'un tableau collé.
        regularity = len(non_zero) * 2
        if len(set(non_zero)) == 1:
            regularity += 2
        score = regularity + min(counts) * 0.1
        if score > best_score:
            best_score = score
            best = delimiter
    return best


def parse_text(text, delimiter=None, has_header=True):
    """Transforme un texte collé en (titres, lignes, séparateur, notes)."""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip("\ufeff")
    if not raw.strip():
        return [], [], delimiter or "\t", ["Le texte est vide."]
    delimiter = delimiter or detect_delimiter(raw)
    reader = csv.reader(io.StringIO(raw), delimiter=delimiter,
                        quotechar='"', skipinitialspace=False)
    rows = []
    for row in reader:
        values = [cell_text(value) for value in row]
        if not any(values):
            continue
        rows.append(values)
    if not rows:
        return [], [], delimiter, ["Aucune ligne lisible."]
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    if has_header:
        headers = [cell_text(cell) or f"Colonne {index + 1}"
                   for index, cell in enumerate(rows[0])]
        body = rows[1:]
    else:
        headers = [f"Colonne {index + 1}" for index in range(width)]
        body = rows
    notes = []
    if len(headers) == 1:
        notes.append("Une seule colonne détectée : vérifiez le séparateur "
                     "(tabulation, point-virgule ou virgule).")
    return headers, body, delimiter, notes


def _decode_file(path):
    last_error = None
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=encoding, newline="") as handle:
                return handle.read(), encoding
        except (UnicodeDecodeError, UnicodeError) as exc:
            last_error = exc
    raise ValueError(f"Encodage du fichier illisible : {last_error}")


def _column_index(reference):
    letters = "".join(ch for ch in str(reference or "") if ch.isalpha()).upper()
    value = 0
    for ch in letters:
        value = value * 26 + (ord(ch) - 64)
    return max(0, value - 1)


def _row_index(reference):
    digits = "".join(ch for ch in str(reference or "") if ch.isdigit())
    return max(0, int(digits or 1) - 1)


_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def workbook_sheets(path):
    """Feuilles d'un classeur, dans l'ordre de ses onglets.

    Le nom affiché dans Excel ne suit pas forcément le numéro du fichier
    ``sheetN.xml`` : on lit donc la table des relations du classeur pour
    retrouver le bon onglet, y compris après un déplacement de feuille.
    """
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        if "xl/workbook.xml" not in names:
            raise ValueError("Le classeur Excel ne contient pas de sommaire lisible.")
        root = ET.fromstring(archive.read("xl/workbook.xml"))
        targets = {}
        rels_name = "xl/_rels/workbook.xml.rels"
        if rels_name in names:
            try:
                rels = ET.fromstring(archive.read(rels_name))
                for rel in rels.findall("{%s}Relationship" % _PKG_REL_NS):
                    targets[rel.get("Id")] = rel.get("Target") or ""
            except ET.ParseError:
                targets = {}
        available = sorted(name for name in names
                           if re.match(r"xl/worksheets/sheet\d+\.xml$", name))
        sheets = []
        for index, node in enumerate(root.findall("m:sheets/m:sheet", ns)):
            name = (node.get("name") or f"Feuille {index + 1}").strip()
            target = targets.get(node.get("{%s}id" % _REL_NS), "")
            member = ""
            if target:
                member = target.lstrip("/")
                if not member.startswith("xl/"):
                    member = "xl/" + member
                member = member.replace("\\", "/")
            if member not in names:
                member = ""
            if not member and index < len(available):
                member = available[index]
            sheets.append({
                "name": name or f"Feuille {index + 1}",
                "member": member,
                "hidden": (node.get("state") or "visible") != "visible",
            })
        if not sheets and available:
            sheets = [{"name": f"Feuille {index + 1}", "member": member,
                       "hidden": False} for index, member in enumerate(available)]
        if not sheets:
            raise ValueError("Le classeur ne contient aucune feuille lisible.")
        return sheets


def read_sheet_names(path):
    """Noms des onglets d'un classeur, dans l'ordre affiché par Excel."""
    return [sheet["name"] for sheet in workbook_sheets(path)]


def _client_sheet_score(rows):
    """Note un onglet d'après ses titres : un onglet clients a un nom."""
    if not rows:
        return 0
    sample = _drop_title_row([[cell_text(value) for value in row]
                              for row in rows[:4]])
    if not sample:
        return 0
    headers = [cell_text(value) for value in sample[0]]
    mapping = guess_mapping(headers)
    score = len(mapping)
    if "name" in mapping.values():
        score += 6
    if "code" in mapping.values():
        score += 2
    # Les feuilles de synthèse « Élément / Valeur » ou les tableaux de bord
    # ne doivent jamais être choisis à la place de la liste des clients.
    first = normalise_header(headers[0]) if headers else ""
    if first in ("element", "indicateur", "rubrique", "valeur"):
        score -= 8
    return score


def best_client_sheet(path, sheets=None):
    """Onglet le plus probable pour une liste de clients, ou "".

    Un classeur exporté par Tableur commence souvent par une feuille
    « Dossier » de synthèse. Sans ce choix automatique, l'assistant lisait
    cette première feuille et refusait l'import (« nom manquant »). On lit
    donc les titres de chaque onglet et on garde celui qui ressemble le plus
    à une liste de clients.
    """
    try:
        sheets = list(sheets or read_sheet_names(path))
    except Exception:
        return ""
    if not sheets:
        return ""
    best_name = ""
    best_score = 0
    for name in sheets:
        try:
            rows = read_xlsx_rows(path, sheet_name=name)
        except Exception:
            continue
        score = _client_sheet_score(rows)
        if score > best_score:
            best_name, best_score = name, score
    return best_name if best_score >= 6 else ""


def looks_like_client_table(headers):
    """Vrai si ces titres permettent déjà de reconnaître des clients."""
    mapping = guess_mapping([cell_text(value) for value in (headers or [])])
    return "name" in mapping.values() and len(mapping) >= 2


def read_xlsx_rows(path, sheet_index=1, sheet_name=None):
    """Lecture d'un classeur Excel, chaînes partagées comprises.

    ``sheet_name`` est prioritaire sur ``sheet_index`` (1 = premier onglet).
    Une feuille masquée reste lisible si son nom est demandé.
    """
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    sheets = workbook_sheets(path)
    chosen = None
    if sheet_name:
        wanted = fold(sheet_name)
        for sheet in sheets:
            if fold(sheet["name"]) == wanted:
                chosen = sheet
                break
        if chosen is None:
            raise ValueError(
                "La feuille « %s » n'existe pas dans ce classeur. Feuilles "
                "disponibles : %s." % (sheet_name, ", ".join(
                    item["name"] for item in sheets)))
    else:
        index = max(1, int(sheet_index or 1))
        chosen = sheets[index - 1] if index <= len(sheets) else sheets[0]
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root.findall("m:si", ns):
                parts = [node.text or "" for node in item.iter(
                    "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")]
                shared.append("".join(parts))
        sheet = chosen["member"] or "xl/worksheets/sheet1.xml"
        if sheet not in names:
            raise ValueError(
                "La feuille « %s » n'a pas de contenu lisible." % chosen["name"])
        root = ET.fromstring(archive.read(sheet))
    cells = {}
    max_row = 0
    max_col = 0
    for cell in root.findall(".//m:c", ns):
        reference = cell.get("r") or ""
        row = _row_index(reference)
        col = _column_index(reference)
        kind = cell.get("t")
        value_node = cell.find("m:v", ns)
        inline = cell.find("m:is/m:t", ns)
        value = ""
        if inline is not None:
            value = inline.text or ""
        elif kind == "s" and value_node is not None and value_node.text is not None:
            try:
                value = shared[int(value_node.text)]
            except (ValueError, IndexError):
                value = value_node.text
        elif value_node is not None and value_node.text is not None:
            if kind == "str":
                value = value_node.text
            elif kind == "b":
                value = "oui" if value_node.text == "1" else "non"
            elif kind == "e":
                value = ""
            else:
                try:
                    number = float(value_node.text)
                    value = int(number) if number.is_integer() else number
                except ValueError:
                    value = value_node.text
        cells[(row, col)] = value
        max_row = max(max_row, row)
        max_col = max(max_col, col)
    # Cellules fusionnées verticalement : Excel ne garde la valeur que dans la
    # cellule du haut (par exemple un code client répété sur plusieurs
    # contacts). On la recopie vers le bas, sinon les lignes suivantes
    # paraissent vides et sont rattachées au mauvais client ou refusées.
    for merge in root.findall(".//m:mergeCell", ns):
        reference = merge.get("ref") or ""
        if ":" not in reference:
            continue
        start, end = reference.split(":", 1)
        first_row, first_col = _row_index(start), _column_index(start)
        last_row, last_col = _row_index(end), _column_index(end)
        if first_col != last_col or last_row <= first_row:
            continue
        value = cells.get((first_row, first_col))
        if not cell_text(value):
            continue
        for row in range(first_row + 1, last_row + 1):
            if not cell_text(cells.get((row, first_col))):
                cells[(row, first_col)] = value
                max_row = max(max_row, row)
                max_col = max(max_col, first_col)
    if not cells:
        raise ValueError(
            "La feuille « %s » du classeur est vide." % chosen["name"])
    rows = []
    for row in range(max_row + 1):
        rows.append([cell_text(cells.get((row, col), "")) for col in range(max_col + 1)])
    return rows


def _drop_title_row(rows):
    """Retire la ligne de titre isolée de certains exports Excel / Notion."""
    if len(rows) < 2:
        return rows
    first_filled = sum(1 for value in rows[0] if cell_text(value))
    second_filled = sum(1 for value in rows[1] if cell_text(value))
    if (first_filled <= 1 and second_filled >= 2
            and len(guess_mapping(rows[1])) >= 2):
        return rows[1:]
    return rows


def read_table(path, has_header=True, sheet_index=1, sheet_name=None,
               auto_sheet=False):
    """Lit un fichier client et renvoie titres, lignes, source et notes.

    Pour un classeur, ``sheets`` liste les onglets et ``sheet_name`` celui qui
    a été lu. ``auto_sheet`` choisit l'onglet qui ressemble le plus à une liste
    de clients (utile pour un classeur exporté par Tableur, dont la première
    feuille est une synthèse du dossier). Les autres formats renvoient une
    liste vide.
    """
    path = os.path.abspath(os.path.expanduser(str(path or "")))
    if not os.path.isfile(path):
        raise ValueError("Fichier introuvable.")
    extension = os.path.splitext(path)[1].lower()
    notes = []
    sheets = []
    chosen_name = ""
    if extension in (".xlsx", ".xlsm"):
        sheets = read_sheet_names(path)
        index = max(1, int(sheet_index or 1))
        chosen_name = sheet_name or ""
        if not chosen_name and auto_sheet and len(sheets) > 1:
            chosen_name = best_client_sheet(path, sheets)
            if chosen_name:
                index = sheets.index(chosen_name) + 1
                notes.append(
                    f"Onglet « {chosen_name} » choisi automatiquement : c'est "
                    "la feuille qui ressemble le plus à une liste de clients.")
        if not chosen_name:
            chosen_name = sheets[index - 1] if index <= len(sheets) else sheets[0]
        rows = read_xlsx_rows(path, sheet_index=index, sheet_name=chosen_name)
        width = max(len(row) for row in rows)
        rows = [row + [""] * (width - len(row)) for row in rows]
        if has_header:
            rows = _drop_title_row(rows)
        if has_header:
            headers = [cell_text(cell) or f"Colonne {index + 1}"
                       for index, cell in enumerate(rows[0])]
            body = rows[1:]
        else:
            headers = [f"Colonne {index + 1}" for index in range(width)]
            body = rows
        if len(sheets) > 1:
            notes.append(
                f"Classeur Excel lu : {os.path.basename(path)} — feuille "
                f"« {chosen_name} » ({index} sur {len(sheets)}).")
        else:
            notes.append(f"Classeur Excel lu : {os.path.basename(path)}.")
    elif extension in (".xls", ".ods"):
        raise ValueError(
            "Ce format n'est pas lisible directement. Enregistrez le fichier "
            "en .xlsx (Excel) ou en .csv, puis recommencez.")
    else:
        text, encoding = _decode_file(path)
        delimiter = "\t" if extension in (".tsv", ".tab") else None
        headers, body, delimiter, text_notes = parse_text(
            text, delimiter=delimiter, has_header=has_header)
        notes.extend(text_notes)
        notes.append(f"Fichier lu : {os.path.basename(path)} ({encoding}, "
                     f"séparateur « {'tabulation' if delimiter == chr(9) else delimiter} »).")
    return {
        "headers": headers, "rows": body, "source": os.path.basename(path),
        "path": path, "notes": notes, "sheet": sheet_index,
        "sheet_name": chosen_name, "sheets": sheets,
    }


def template_rows():
    """Modèle d'import : titres et deux lignes d'exemple fictives."""
    headers = [
        "Code client", "Nom ou raison sociale", "Nom du contact",
        "Prénom du contact", "Civilité du contact", "Adresse",
        "Complément d'adresse", "Code postal", "Ville", "Pays", "E-mail",
        "Téléphone", "Portable", "SIRET", "N° TVA intracommunautaire",
        "Site web", "Famille de clients", "Commercial", "Prospect (oui / non)",
        "Notes",
    ]
    rows = [
        ["CLI900", "Atelier des Lilas", "Martin", "Claire", "Mme",
         "12 rue des Tilleuls", "Bâtiment B", "44000", "Nantes", "France",
         "contact@atelier-des-lilas.example", "02 40 00 00 00", "",
         "73282932000074", "", "", "Famille clients", "Camille Morel", "non",
         "Exemple : remplacez cette ligne par vos données."],
        ["CLI901", "Studio Mistral", "Bernard", "Lucas", "M.",
         "8 avenue du Port", "", "13002", "Marseille", "France",
         "lucas.bernard@studio-mistral.example", "04 91 00 00 00",
         "06 00 00 00 00", "", "", "", "", "Inès Perrin", "non",
         "Deuxième exemple."],
    ]
    return headers, rows


def write_template(path):
    """Écrit le modèle en CSV (Excel l'ouvre) ou en classeur .xlsx."""
    path = os.path.abspath(os.path.expanduser(str(path or "")))
    headers, rows = template_rows()
    extension = os.path.splitext(path)[1].lower()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if extension in (".xlsx", ".xlsm"):
        import xlsx
        xlsx.write_table(path, headers, rows, name="Clients", title="")
    else:
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";", quotechar='"',
                                quoting=csv.QUOTE_MINIMAL)
            writer.writerow(headers)
            writer.writerows(rows)
    return path


# ---------------------------------------------------------------------------
# profils de correspondance enregistrés avec le dossier
# ---------------------------------------------------------------------------
PROFILE_FORMAT = "comptaplus-import-profiles"
PROFILE_VERSION = 1
PROFILE_MATCH_THRESHOLD = 0.8


def profile_store_path(dossier):
    """Fichier des profils, à côté du dossier métier (portable avec lui).

    Pour un dossier ``.../dossier.json``, les profils vivent dans
    ``.../dossier.import-profiles.json``. Ils ne sont pas inclus dans le
    partage réseau du dossier : c'est un réglage de poste, sans incidence sur
    les fiches.
    """
    path = str(getattr(dossier, "path", "") or "").strip()
    if path.lower().endswith(".json"):
        base = path[:-5]
    elif path:
        base = os.path.join(path, "dossier")
    else:
        base = os.path.join(model.data_path(), "dossier")
    return base + ".import-profiles.json"


def _clean_profile_name(value):
    name = " ".join(str(value or "").split()).strip()
    return name[:80]


def _clean_mapping(mapping):
    cleaned = {}
    for key, field in (mapping or {}).items():
        try:
            index = int(key)
        except (TypeError, ValueError):
            continue
        if index < 0 or field not in FIELD_LABELS:
            continue
        cleaned[index] = field
    return cleaned


def load_mapping_profiles(store_path):
    """Lit les profils sans jamais faire échouer l'assistant d'import."""
    path = str(store_path or "")
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return []
    if not isinstance(payload, dict) or payload.get("format") != PROFILE_FORMAT:
        return []
    profiles = []
    for item in payload.get("profiles") or []:
        if not isinstance(item, dict):
            continue
        name = _clean_profile_name(item.get("name"))
        headers = [str(value or "") for value in (item.get("headers") or [])]
        mapping = _clean_mapping(item.get("mapping"))
        if not name or not mapping:
            continue
        profiles.append({
            "name": name, "headers": headers, "mapping": mapping,
            "updated_at": str(item.get("updated_at") or ""),
        })
    profiles.sort(key=lambda profile: profile["name"].casefold())
    return profiles


def save_mapping_profile(store_path, name, headers, mapping):
    """Enregistre ou remplace un profil nommé. Renvoie le profil écrit."""
    clean_name = _clean_profile_name(name)
    if not clean_name:
        raise ValueError("Donnez un nom au profil de correspondance.")
    clean_map = _clean_mapping(mapping)
    if not clean_map:
        raise ValueError("Associez au moins une colonne avant d'enregistrer "
                         "le profil.")
    path = str(store_path or "")
    if not path:
        raise ValueError("Le dossier ne permet pas d'enregistrer un profil.")
    profiles = [profile for profile in load_mapping_profiles(path)
                if profile["name"].casefold() != clean_name.casefold()]
    profile = {
        "name": clean_name,
        "headers": [str(value or "") for value in (headers or [])],
        "mapping": {str(index): field for index, field in sorted(clean_map.items())},
        "updated_at": dt.datetime.now().replace(microsecond=0).isoformat(),
    }
    profiles.append(profile)
    profiles.sort(key=lambda item: item["name"].casefold())
    payload = {"format": PROFILE_FORMAT, "version": PROFILE_VERSION,
               "profiles": profiles}
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
    os.replace(temporary, path)
    return {
        "name": profile["name"], "headers": profile["headers"],
        "mapping": {int(index): field for index, field in profile["mapping"].items()},
        "updated_at": profile["updated_at"],
    }


def delete_mapping_profile(store_path, name):
    """Supprime un profil nommé ; renvoie True s'il existait."""
    path = str(store_path or "")
    wanted = _clean_profile_name(name).casefold()
    profiles = load_mapping_profiles(path)
    kept = [profile for profile in profiles
            if profile["name"].casefold() != wanted]
    if len(kept) == len(profiles):
        return False
    payload = {"format": PROFILE_FORMAT, "version": PROFILE_VERSION,
               "profiles": [{
                   "name": profile["name"],
                   "headers": profile["headers"],
                   "mapping": {str(index): field
                               for index, field in profile["mapping"].items()},
                   "updated_at": profile["updated_at"],
               } for profile in kept]}
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
    os.replace(temporary, path)
    return True


def apply_mapping_profile(profile, headers):
    """Retrouve les colonnes d'un profil dans un fichier aux titres voisins.

    Les titres sont d'abord comparés sans accent ni casse. Une colonne du
    profil absente du nouveau fichier est simplement ignorée : la personne
    peut corriger la correspondance avant d'importer.
    """
    headers = [str(value or "") for value in (headers or [])]
    by_header = {}
    for index, header in enumerate(headers):
        key = normalise_header(header)
        if key and key not in by_header:
            by_header[key] = index
    profile_headers = list(profile.get("headers") or [])
    mapping = {}
    for index, field in _clean_mapping(profile.get("mapping")).items():
        wanted = normalise_header(
            profile_headers[index] if index < len(profile_headers) else "")
        target = by_header.get(wanted)
        if target is None:
            # Repli : le même numéro de colonne, si le titre est vide.
            if not wanted and index < len(headers):
                target = index
        if target is not None and target not in mapping:
            mapping[target] = field
    return mapping


def profile_match_score(profile, headers):
    """Part des champs du profil retrouvés dans les titres du fichier."""
    mapping = apply_mapping_profile(profile, headers)
    expected = len(_clean_mapping(profile.get("mapping")))
    if not expected:
        return 0.0
    return len(mapping) / float(expected)


def best_mapping_profile(profiles, headers):
    """Meilleur profil pour ces titres, ou None sous le seuil de 80 %."""
    best = None
    best_score = 0.0
    for profile in profiles or []:
        score = profile_match_score(profile, headers)
        if score > best_score:
            best, best_score = profile, score
    if best is None or best_score < PROFILE_MATCH_THRESHOLD:
        return None
    return {"profile": best, "score": best_score,
            "mapping": apply_mapping_profile(best, headers)}


# ---------------------------------------------------------------------------
# aperçu, doublons et avertissements
# ---------------------------------------------------------------------------
def _customer_indexes(dossier):
    by_code = {}
    by_name = {}
    by_email = {}
    by_siret = {}
    for partner in dossier.partners:
        code = str(partner.get("id") or "").strip().upper()
        if code:
            by_code[code] = partner
        if partner.get("kind") != "customer":
            continue
        name = fold(partner.get("name"))
        if name:
            by_name.setdefault(name, []).append(partner)
        email = str(partner.get("email") or "").strip().casefold()
        if email:
            by_email.setdefault(email, []).append(partner)
        siret = "".join(ch for ch in str(partner.get("siret") or "") if ch.isdigit())
        if siret:
            by_siret.setdefault(siret, []).append(partner)
    return by_code, by_name, by_email, by_siret


def _bool_value(value):
    text = fold(value)
    if not text:
        return None
    if text in ("oui", "o", "yes", "y", "true", "vrai", "1", "prospect"):
        return True
    if text in ("non", "n", "no", "false", "faux", "0", "client"):
        return False
    return None


def _country(value):
    text = cell_text(value)
    if not text:
        return "FR"
    key = text.casefold().strip()
    aliases = {
        "fr": "FR", "fra": "FR", "france": "FR",
        "be": "BE", "belgique": "BE", "belgium": "BE",
        "es": "ES", "espagne": "ES", "spain": "ES",
        "lu": "LU", "luxembourg": "LU",
        "de": "DE", "allemagne": "DE", "germany": "DE",
        "it": "IT", "italie": "IT", "italy": "IT",
        "ch": "CH", "suisse": "CH", "switzerland": "CH",
        "mc": "MC", "monaco": "MC", "ma": "MA", "maroc": "MA",
        "pt": "PT", "portugal": "PT", "gb": "GB", "royaume uni": "GB",
    }
    if key in aliases:
        return aliases[key]
    if len(text) == 2 and text.isalpha():
        return text.upper()
    return text


def _territoriality(country):
    code = str(country or "FR").upper()
    if code in ("FR", "MC"):
        return "France"
    if code in ("BE", "LU", "DE", "IT", "ES", "PT", "NL", "AT", "IE"):
        return "Union européenne"
    return "Export"


def _contact_person_key(contact):
    """Identité lisible d'un contact : prénom + nom, sans accent ni casse."""
    return fold(" ".join((cell_text((contact or {}).get("first_name")),
                          cell_text((contact or {}).get("name")))))


def _contact_from_data(dossier, data, existing=None):
    """Contact de la ligne, retrouvé par son nom ou ajouté à la fiche.

    L'ancien code réécrivait toujours le premier contact de la fiche : un
    fichier de contacts remplaçait donc le nom d'un interlocuteur par le
    prénom d'un autre, et le nom de famille restait celui de la fiche
    existante. On cherche maintenant le même interlocuteur (nom complet, nom
    seul, ou e-mail) et on l'ajoute s'il est inconnu : les contacts de deux
    clients ne peuvent plus se mélanger.
    """
    contacts = [dict(row) for row in ((existing or {}).get("contacts") or [])
                if isinstance(row, dict)]
    first_name = cell_text(data.get("first_name"))
    contact_name = cell_text(data.get("contact_name"))
    civility = cell_text(data.get("civility"))
    email = cell_text(data.get("email"))
    phone = cell_text(data.get("phone"))
    mobile = cell_text(data.get("mobile"))
    if not any((first_name, contact_name)):
        return contacts
    wanted = _contact_person_key({"first_name": first_name,
                                  "name": contact_name})
    target = None
    for contact in contacts:
        existing_key = _contact_person_key(contact)
        same_person = bool(wanted and existing_key == wanted)
        if not same_person and contact_name and not first_name:
            same_person = fold(contact.get("name")) == fold(contact_name)
        if not same_person and first_name and not contact_name:
            same_person = fold(contact.get("first_name")) == fold(first_name)
        if same_person:
            target = contact
            break
    if target is None and email:
        for contact in contacts:
            if (str(contact.get("email") or "").strip().casefold()
                    == email.casefold()):
                target = contact
                break
    if target is None:
        target = {}
        contacts.append(target)
    if civility:
        target["civility"] = civility
    if first_name:
        target["first_name"] = first_name
    if contact_name:
        target["name"] = contact_name
    if email and not cell_text(target.get("email")):
        target["email"] = email
    if phone and not cell_text(target.get("phone")):
        target["phone"] = phone
    if mobile and not cell_text(target.get("mobile")):
        target["mobile"] = mobile
    target.setdefault("function", "")
    target.setdefault("doc_type", "")
    target.setdefault("email", "")
    target.setdefault("phone", "")
    target.setdefault("mobile", "")
    return contacts


def _number_value(value):
    """Nombre lu dans une cellule Excel (espaces, € et virgule acceptés)."""
    text = cell_text(value)
    if not text:
        return None
    text = (text.replace("\u00a0", " ").replace(" ", "")
            .replace("€", "").replace("%", "").replace(",", "."))
    text = re.sub(r"[^0-9+\-.]", "", text)
    if text in ("", "+", "-", "."):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _percent_points(value):
    """Pourcentage de la fiche : 0,12 et 12 veulent tous deux dire 12 %."""
    number = _number_value(value)
    if number is None:
        return None
    if abs(number) <= 1.0:
        number *= 100.0
    return max(-100.0, min(100.0, number))


def _state_value(value):
    """0 actif · 1 en sommeil · 2 bloqué, depuis un mot ou un nombre."""
    text = fold(value)
    if not text:
        return None
    if "sommeil" in text or "dormant" in text:
        return 1
    if "bloqu" in text or "suspend" in text or "inactif" in text:
        return 2
    if "actif" in text:
        return 0
    number = _number_value(value)
    if number in (0, 1, 2):
        return int(number)
    return None


def _payload_for(dossier, data, code, name, existing, options):
    """Fiche complète envoyée à save_partner (création ou mise à jour)."""
    if existing:
        payload = copy.deepcopy(existing)
    else:
        payload = {
            "id": code, "name": name, "kind": "customer",
            "is_prospect": bool(options.get("prospects")),
            "active_state": 0, "legal_form": "SARL",
            "siren": "", "siret": "", "vat_number": "", "naf": "",
            "country": "FR", "address1": "", "address2": "", "zip": "",
            "city": "", "email": "", "phone": "", "website": "",
            "territoriality": "France", "family": "", "family_id": "",
            "price_list": "Tarif général", "discount": 0,
            "financial_discount": 0, "colleague": "",
            "invoicing_customer": "", "settlement_mode": "Virement",
            "due_days": 30, "payment_day": 0, "payment_term": "",
            "iban": "", "bic": "", "sepa_mandate": "", "allowed_amount": 0,
            "initial_amount": 0, "check_exceed_commitment_date": False,
            "due_commitments_x_days": 5, "reminder_days_1": 5,
            "reminder_days_2": 5, "reminder_days_3": 5,
            "account": "411000", "subsidiary": "", "notes": "",
            "contacts": [], "delivery_addresses": [], "attachments": [],
        }
    payload["id"] = code
    payload["name"] = name
    payload["kind"] = "customer"
    contact_row = bool(cell_text(data.get("contact_name"))
                       or cell_text(data.get("first_name")))
    # Seules les valeurs réellement fournies remplacent celles de la fiche.
    for field in ("address1", "address2", "zip", "city", "email", "phone",
                  "mobile", "website", "notes", "family"):
        value = cell_text(data.get(field))
        if not value:
            continue
        if (contact_row and existing and field in ("email", "phone", "mobile")
                and cell_text(payload.get(field))):
            # La colonne e-mail/téléphone d'une ligne de contact appartient à
            # l'interlocuteur : elle ne remplace pas la coordonnée de la fiche.
            continue
        payload[field] = value
    country = _country(data.get("country")) if (
        cell_text(data.get("country")) or not existing) else str(
            payload.get("country") or "FR")
    payload["country"] = country
    if cell_text(data.get("country")) or not existing:
        payload["territoriality"] = _territoriality(country)
    if cell_text(data.get("colleague")):
        payload["colleague"] = cell_text(data.get("colleague"))
    if cell_text(data.get("vat_number")):
        payload["vat_number"] = cell_text(data.get("vat_number")).replace(" ", "")
    raw_siren = "".join(ch for ch in str(data.get("siren") or "")
                        if ch.isdigit())
    raw_siret = "".join(ch for ch in str(data.get("siret") or "")
                        if ch.isdigit())
    siret = raw_siret
    if len(raw_siren) == 9:
        payload["siren"] = raw_siren
    if siret:
        if len(siret) == 9:
            # Une colonne « SIRET » qui ne porte que le SIREN reste utile.
            payload["siren"] = siret
            siret = ""
        elif len(siret) == 14:
            problem = model.siret_problem(siret, {
                "country": country, "territoriality": payload["territoriality"]})
            if problem:
                siret = ""
            else:
                payload["siret"] = siret
                payload["siren"] = siret[:9]
        else:
            siret = ""
    if not siret:
        if existing:
            # Une colonne SIRET absente ou invalide ne doit pas effacer le
            # numéro déjà porté par la fiche existante.
            payload.setdefault("siret", "")
        else:
            payload["siret"] = ""
    prospect = _bool_value(data.get("is_prospect"))
    if prospect is not None:
        payload["is_prospect"] = bool(prospect)
    elif not existing:
        payload["is_prospect"] = bool(options.get("prospects"))
    if options.get("private_individual"):
        payload["is_private_individual"] = True
        payload["customer_typology"] = 2
        payload["siret"] = ""
        payload["siren"] = ""
    family = cell_text(data.get("family"))
    if family:
        resolved = dossier.partner_family_by_name(family, "customer")
        payload["family"] = family
        payload["family_id"] = str((resolved or {}).get("id", ""))
    # Champs de la fiche que le classeur Tableur exporte et que l'import doit
    # savoir remettre en place (statut, tarif, règlement, comptes…).
    for field in ("legal_form", "price_list", "settlement_mode",
                  "account", "subsidiary"):
        value = cell_text(data.get(field))
        if value:
            payload[field] = value
    state = _state_value(data.get("active_state"))
    if state is not None:
        payload["active_state"] = state
    due_days = _number_value(data.get("due_days"))
    if due_days is not None:
        payload["due_days"] = max(0, min(365, int(round(due_days))))
    allowed = _number_value(data.get("allowed_amount"))
    if allowed is not None:
        payload["allowed_amount"] = max(0.0, allowed)
    for field in ("discount", "financial_discount"):
        points = _percent_points(data.get(field))
        if points is not None:
            payload[field] = points
    payload["contacts"] = _contact_from_data(dossier, data, existing)
    return payload


def _match_duplicate(dossier, data, code, name, indexes):
    """Toutes les fiches existantes qui ressemblent à la ligne importée."""
    by_code, by_name, by_email, by_siret = indexes
    matches = {}

    def add(partner, field):
        partner_id = str(partner.get("id") or "")
        if not partner_id:
            return
        entry = matches.setdefault(partner_id, {
            "partner_id": partner_id, "name": partner.get("name", ""),
            "kind": partner.get("kind", ""), "fields": [],
        })
        if field not in entry["fields"]:
            entry["fields"].append(field)

    if code and code.upper() in by_code:
        add(by_code[code.upper()], "code")
    if name:
        for partner in by_name.get(fold(name), []):
            add(partner, "name")
    email = cell_text(data.get("email")).casefold()
    if email:
        for partner in by_email.get(email, []):
            add(partner, "email")
    siret = "".join(ch for ch in str(data.get("siret") or "") if ch.isdigit())
    if siret:
        for partner in by_siret.get(siret, []):
            add(partner, "siret")
    return list(matches.values())


def build_preview(dossier, headers, rows, mapping, options=None):
    """Analyse les lignes sans rien enregistrer.

    Renvoie un dictionnaire sérialisable : lignes, actions, doublons,
    avertissements et totaux. ``apply_preview`` fait ensuite les écritures.
    """
    options = dict(options or {})
    policy = str(options.get("policy") or "skip")
    if policy not in DUPLICATE_POLICIES:
        policy = "skip"
    headers = [cell_text(header) for header in (headers or [])]
    rows = [list(row) for row in (rows or [])]
    mapping = {int(index): str(field) for index, field in (mapping or {}).items()
               if str(field) in FIELD_KEYS}
    warnings = mapping_warnings(mapping)
    if "name" not in mapping.values():
        return {
            "headers": headers, "rows": rows, "mapping": mapping,
            "entries": [], "summary": {"rows": 0, "new": 0, "updates": 0,
                                       "skipped": 0, "errors": 0,
                                       "duplicates": 0, "warnings": 0},
            "warnings": warnings + ["Associez une colonne au champ « Nom / "
                                    "raison sociale » pour continuer."],
            "options": options, "fatal": "nom",
        }
    if not rows:
        return {
            "headers": headers, "rows": rows, "mapping": mapping,
            "entries": [], "summary": {"rows": 0, "new": 0, "updates": 0,
                                       "skipped": 0, "errors": 0,
                                       "duplicates": 0, "warnings": 0},
            "warnings": warnings + ["Aucune ligne de données à importer."],
            "options": options, "fatal": "vide",
        }
    indexes = _customer_indexes(dossier)
    used_codes = {str(p.get("id", "")).upper() for p in dossier.partners}
    batch_codes = {}
    batch_names = {}
    batch_emails = {}
    batch_sirets = {}
    # Fiche client déjà vue dans le fichier : ses lignes de contact suivantes
    # doivent compléter la même fiche, pas créer une seconde fiche ni être
    # refusées comme doublon.
    batch_identities = {}
    entries = []
    for row_number, row in enumerate(rows, start=1):
        data = {}
        for index, field in mapping.items():
            if field in data or index >= len(row):
                continue
            data[field] = cell_text(row[index])
        if not any(cell_text(value) for value in row):
            continue
        entry_warnings = []
        entry_errors = []
        name = cell_text(data.get("name"))
        if not name:
            entry_errors.append("Le nom ou la raison sociale est vide.")
        raw_code = cell_text(data.get("code"))
        code = clean_code(raw_code)
        if raw_code and code != raw_code.upper():
            entry_warnings.append(
                f"Code « {raw_code} » normalisé en « {code} » (20 caractères, "
                "lettres, chiffres, point, tiret).")
        if code and code in used_codes:
            # Un code déjà pris peut désigner une mise à jour, pas une création.
            pass
        email = cell_text(data.get("email"))
        if email and not _EMAIL_RE.match(email):
            entry_warnings.append(f"E-mail « {email} » : format inhabituel, "
                                  "il sera conservé tel quel.")
        siret_digits = "".join(ch for ch in str(data.get("siret") or "")
                               if ch.isdigit())
        if siret_digits and len(siret_digits) not in (9, 14):
            entry_warnings.append(
                f"SIRET/SIREN « {data.get('siret')} » ignoré : 9 ou 14 chiffres "
                "attendus. La fiche est importée sans ce numéro.")
        elif len(siret_digits) == 14:
            problem = model.siret_problem(siret_digits, {
                "country": _country(data.get("country")),
                "territoriality": _territoriality(data.get("country"))})
            if problem:
                entry_warnings.append(f"SIRET « {siret_digits} » ignoré : {problem}")
        duplicates = _match_duplicate(dossier, data, code, name, indexes)
        customer_duplicates = [row for row in duplicates
                               if row.get("kind") == "customer"]
        other_duplicates = [row for row in duplicates
                            if row.get("kind") != "customer"]
        if other_duplicates:
            entry_warnings.append(
                "Le code ou le nom correspond aussi à un tiers non client : "
                + ", ".join(f"{row['name']} ({row['partner_id']})"
                            for row in other_duplicates[:2])
                + ". Il n'est pas modifié.")
        if duplicates and not customer_duplicates:
            entry_errors.append(
                f"Le code « {code} » est déjà utilisé par un fournisseur ou "
                "une fiche non cliente.")
            duplicates = []
        else:
            duplicates = customer_duplicates + other_duplicates
        batch_duplicate = []
        contact_row = bool(cell_text(data.get("contact_name"))
                           or cell_text(data.get("first_name")))
        batch_match = None
        for key in (("code", code.upper()) if code else None,
                    ("siret", siret_digits) if siret_digits else None,
                    ("name", fold(name)) if name else None):
            if key and key in batch_identities:
                batch_match = batch_identities[key]
                break
        merged_contact = bool(batch_match and contact_row and name
                              and not entry_errors)
        if not merged_contact:
            if code and code.upper() in batch_codes:
                batch_duplicate.append(("code", batch_codes[code.upper()]))
            if name and fold(name) in batch_names:
                batch_duplicate.append(("name", batch_names[fold(name)]))
            if email and email.casefold() in batch_emails:
                batch_duplicate.append(("email", batch_emails[email.casefold()]))
            if siret_digits and siret_digits in batch_sirets:
                batch_duplicate.append(("siret", batch_sirets[siret_digits]))
        if batch_duplicate:
            fields = sorted({field for field, _row in batch_duplicate})
            previous = min(row for _field, row in batch_duplicate)
            entry_errors.append(
                "Doublon dans le fichier : même "
                + " et ".join(DUPLICATE_FIELD_LABELS.get(field, field)
                              for field in fields)
                + f" que la ligne {previous}.")
        if merged_contact:
            # Même fiche, nouvelle ligne de contact : on la traite comme une
            # mise à jour de cette fiche (les contacts s'ajoutent).
            partner_id = str(batch_match.get("code") or "")
            duplicate_kind = "même fiche"
            entry_warnings.append(
                f"La fiche « {batch_match.get('name') or partner_id} » figure "
                f"aussi ligne {batch_match.get('row')} : les contacts des deux "
                "lignes sont réunis sur la même fiche.")
            if batch_match.get("action") == "error":
                action = "error"
            elif policy == "skip":
                action = "skip"
            else:
                action = "update"
            code = partner_id or code
            payload = (_payload_for(dossier, data, code, name,
                                    dossier.partner(partner_id), options)
                       if action in ("create", "update") else None)
            entries.append({
                "row": row_number, "values": [cell_text(value) for value in row],
                "data": data, "name": name, "code": code, "email": email,
                "action": action, "partner_id": partner_id,
                "duplicates": duplicates, "duplicate_kind": duplicate_kind,
                "warnings": entry_warnings, "errors": entry_errors,
                "payload": payload,
            })
            continue
        partner_id = ""
        duplicate_kind = ""
        if duplicates and customer_duplicates:
            chosen = customer_duplicates[0]
            duplicate_kind = " + ".join(
                DUPLICATE_FIELD_LABELS.get(field, field)
                for field in chosen["fields"])
            if len(customer_duplicates) > 1:
                entry_warnings.append(
                    "Plusieurs fiches existantes correspondent ("
                    + ", ".join(f"{row['name']} ({row['partner_id']})"
                                for row in customer_duplicates[:3])
                    + ") : la première est proposée.")
            partner_id = chosen["partner_id"]
        action = "create"
        if entry_errors:
            action = "error"
        elif duplicates:
            if policy == "skip":
                action = "skip"
            elif policy == "update":
                action = "update"
            else:
                action = "create"
                if code and code.upper() in used_codes:
                    code = generate_code(dossier, used_codes)
                    entry_warnings.append(
                        f"Code déjà utilisé : la nouvelle fiche reçoit « {code} ».")
        elif code and code.upper() in used_codes:
            # Le code existe alors qu'aucun doublon n'a été trouvé : le code
            # appartient à un fournisseur ou à une fiche hors clients.
            entry_errors.append(f"Le code « {code} » est déjà utilisé par un "
                                "autre tiers (fournisseur ou archive).")
            action = "error"
        if action == "create" and not code:
            code = generate_code(dossier, used_codes)
        if action == "update":
            code = partner_id
        if action in ("create", "update"):
            if code and code.upper() in used_codes and action == "create":
                code = generate_code(dossier, used_codes)
                entry_warnings.append(f"Code déjà utilisé : « {code} » retenu.")
            used_codes.add(code.upper())
        if action == "create" and name:
            batch_codes.setdefault(code.upper(), row_number)
            batch_names.setdefault(fold(name), row_number)
            if email:
                batch_emails.setdefault(email.casefold(), row_number)
            if siret_digits:
                batch_sirets.setdefault(siret_digits, row_number)
        if action in ("create", "update"):
            info = {"code": code, "row": row_number, "action": action,
                    "name": name}
            if code:
                batch_identities.setdefault(("code", code.upper()), info)
            if name:
                batch_identities.setdefault(("name", fold(name)), info)
            if siret_digits:
                batch_identities.setdefault(("siret", siret_digits), info)
        if action in ("create", "update"):
            payload = _payload_for(dossier, data, code, name, None
                                   if action == "create" else dossier.partner(partner_id),
                                   options)
        else:
            payload = None
        entries.append({
            "row": row_number, "values": [cell_text(value) for value in row],
            "data": data, "name": name, "code": code, "email": email,
            "action": action, "partner_id": partner_id,
            "duplicates": duplicates, "duplicate_kind": duplicate_kind,
            "warnings": entry_warnings, "errors": entry_errors,
            "payload": payload,
        })
    summary = {
        "rows": len(entries),
        "new": sum(1 for entry in entries if entry["action"] == "create"),
        "updates": sum(1 for entry in entries if entry["action"] == "update"),
        "skipped": sum(1 for entry in entries if entry["action"] == "skip"),
        "errors": sum(1 for entry in entries if entry["action"] == "error"),
        "duplicates": sum(1 for entry in entries if entry["duplicates"]),
        "warnings": sum(len(entry["warnings"]) for entry in entries),
    }
    return {
        "headers": headers, "rows": rows, "mapping": mapping,
        "entries": entries, "summary": summary,
        "warnings": warnings + (["Associez une colonne au champ « Nom / "
                                 "raison sociale »."] if not rows else []),
        "options": options, "policy": policy, "fatal": "",
    }


def apply_preview(dossier, preview):
    """Enregistre les lignes « create » et « update » de l'aperçu."""
    if not preview or preview.get("fatal"):
        return {"created": 0, "updated": 0, "skipped": 0, "failed": 0,
                "errors": ["Aperçu incomplet : rien n'a été importé."],
                "ids": []}
    created = updated = skipped = failed = 0
    errors = []
    ids = []
    for entry in preview.get("entries") or []:
        action = entry.get("action")
        if action == "skip":
            skipped += 1
            continue
        if action == "error" or not entry.get("payload"):
            failed += 1
            continue
        partner_id = entry.get("partner_id") if action == "update" else None
        if action == "update":
            # La fiche a pu être créée ou modifiée par une ligne précédente du
            # même fichier (plusieurs contacts pour un client) : on repart de
            # son état courant pour ne pas perdre les contacts déjà ajoutés.
            current = dossier.partner(partner_id) if partner_id else None
            if current is None:
                failed += 1
                errors.append(
                    f"Ligne {entry.get('row')} ({entry.get('name')}) : "
                    "la fiche à mettre à jour est introuvable.")
                continue
            payload = _payload_for(
                dossier, entry.get("data") or {}, entry.get("code") or
                current.get("id", ""), entry.get("name") or
                current.get("name", ""), current,
                preview.get("options") or {})
        else:
            payload = copy.deepcopy(entry["payload"])
        try:
            ok, message, saved_id = dossier.save_partner(payload, partner_id=partner_id)
        except Exception as exc:  # une fiche ne doit pas arrêter tout l'import
            ok, message, saved_id = False, str(exc), partner_id
        if ok:
            entry["result"] = {"ok": True, "partner_id": saved_id,
                               "message": message}
            ids.append(saved_id)
            if action == "create":
                created += 1
            else:
                updated += 1
        else:
            entry["result"] = {"ok": False, "message": message}
            errors.append(f"Ligne {entry.get('row')} ({entry.get('name')}) : {message}")
            failed += 1
    return {
        "created": created, "updated": updated, "skipped": skipped,
        "failed": failed, "errors": errors, "ids": ids,
        "rows": len(preview.get("entries") or []),
    }


def summary_text(preview):
    """Phrase courte pour le bandeau de l'assistant."""
    summary = (preview or {}).get("summary") or {}
    return (f"{summary.get('rows', 0)} ligne(s) · "
            f"{summary.get('new', 0)} nouveau(x) · "
            f"{summary.get('updates', 0)} mise(s) à jour · "
            f"{summary.get('duplicates', 0)} doublon(s) · "
            f"{summary.get('errors', 0)} erreur(s)")
