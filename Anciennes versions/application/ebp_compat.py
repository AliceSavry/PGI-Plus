# -*- coding: utf-8 -*-
"""Compatibilité avec les dossiers et sauvegardes EBP Gestion Commerciale.

Le format « Sauvegarde en fichier texte (à restaurer avec un autre moteur de
base de données) » d'EBP est une arborescence de fichiers CSV, un par table,
séparés par des points-virgules. Les chaînes sont encodées en Base64 UTF-8,
une chaîne vide vaut ``¤EMPTY¤`` et les dates sont au format
``MM/dd/yyyy HH:mm:ss.fff`` (EBP.Framework.Data.Database.DumpHelper).
Ce module lit ce format sans SQL Server, ainsi que les exports CSV de listes
et la base portable SQLite de Gestion Plus.
"""
from __future__ import annotations

import base64
import binascii
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
import unicodedata
import urllib.parse
import zipfile

import model

EMPTY_MARKER = "¤EMPTY¤"
SQLITE_FORMAT = "comptaplus-sqlite"
BACKUP_FORMAT = "comptaplus-backup"
MAX_IMPORT_BYTES = 1024 * 1024 * 1024
MAX_TABLE_ROWS = 250000
CORE_TABLES = {
    "customer", "supplier", "item", "stockitem", "stockmovement",
    "saledocument", "saledocumentline", "purchasedocument",
    "purchasedocumentline", "salecommitment", "purchasecommitment", "salesettlement",
    "ebpsysoptions", "vat", "settlementmode", "paymenttype",
    "pricelistcategory", "itemfamily", "unit", "ecotax", "contact", "address",
    "documentlineassociation", "itemcomponent",
}


# ---------------------------------------------------------------------------
# petits utilitaires
# ---------------------------------------------------------------------------
def _norm(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "", text)


def _text(value) -> str:
    return str(value or "").strip()


def _decode_text(value) -> str:
    """Décode une chaîne d'une sauvegarde texte EBP (Base64 UTF-8)."""
    if value is None:
        return ""
    raw = str(value).strip()
    if not raw or raw in (EMPTY_MARKER, "\ufffdEMPTY\ufffd", "EMPTY"):
        return ""
    if "EMPTY" in raw:
        raw = raw.replace("\ufffdEMPTY\ufffd", "").replace(EMPTY_MARKER, "").replace("EMPTY", "")
        if not raw:
            return ""
    if len(raw) >= 4 and len(raw) % 4 == 0 and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", raw):
        try:
            decoded = base64.b64decode(raw, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            decoded = None
        if decoded is not None and decoded and all(
                ch.isprintable() or ch in "\r\n\t" for ch in decoded):
            return decoded
    return raw


def _decode_rtf(value) -> str:
    """Extrait le texte lisible d'un champ RTF EBP, sans dépendance."""
    raw = _decode_text(value)
    if not raw or not raw.lstrip().startswith("{\\rtf"):
        return raw
    text = raw
    text = re.sub(r"\\'([0-9a-fA-F]{2})",
                  lambda m: bytes([int(m.group(1), 16)]).decode("cp1252", "replace"), text)
    text = re.sub(r"\\par[d]?", "\n", text)
    text = re.sub(r"\\line", "\n", text)
    text = re.sub(r"\\tab", "\t", text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
    text = text.replace("\\{", "{").replace("\\}", "}").replace("\\\\", "\\")
    text = re.sub(r"[{}]", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return text.strip()


def _date(value, default=None):
    raw = str(value or "").strip()
    if not raw:
        return default
    for fmt in ("%m/%d/%Y %H:%M:%S.%f", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return model.parse_date(raw, default)


def _iso_date(value, default=None):
    parsed = _date(value, default)
    return parsed.isoformat() if parsed else ""


def _number(value, default=0.0) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)):
        return float(value)
    raw = str(value).strip().replace(" ", "").replace("\u00a0", "").replace("€", "")
    try:
        return float(raw)
    except ValueError:
        return model.parse_number(raw, default)


def _integer(value, default=0) -> int:
    try:
        return int(float(str(value).replace(",", ".")))
    except (TypeError, ValueError):
        return default


def _boolean(value, default=False) -> bool:
    if isinstance(value, bool):
        return value
    raw = str(value or "").strip().lower()
    if raw in ("true", "vrai", "1", "yes", "oui"):
        return True
    if raw in ("false", "faux", "0", "no", "non"):
        return False
    return default


def _money(value) -> float:
    return model.round2(_number(value))


def _read_text_bytes(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _decode_file(path: str) -> str:
    with open(path, "rb") as handle:
        return _read_text_bytes(handle.read())


def _rows_from_text(text: str, delimiter: str = ";") -> tuple[list[str], list[dict]]:
    stream = io.StringIO(text)
    reader = csv.reader(stream, delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration:
        return [], []
    header = [str(h).lstrip("\ufeff").strip() for h in header]
    rows = []
    for values in reader:
        if not values or all(not str(v).strip() for v in values):
            continue
        row = {}
        for idx, name in enumerate(header):
            row[name] = values[idx] if idx < len(values) else ""
        rows.append(row)
        if len(rows) >= MAX_TABLE_ROWS:
            break
    return header, rows


def _sniff_delimiter(text: str) -> str:
    sample = text[:65536]
    best = ";"
    best_score = -1
    for delimiter in (";", "\t", ",", "|"):
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=delimiter)
            score = sample.count(delimiter)
        except csv.Error:
            score = sample.count(delimiter)
        if score > best_score:
            best, best_score = delimiter, score
    return best


def _columns(row: dict) -> dict:
    return {_norm(k): k for k in row.keys()}


def _get(row: dict, *names, default=""):
    cols = _columns(row)
    for name in names:
        key = cols.get(_norm(name))
        if key is not None:
            value = row.get(key)
            if value is not None and str(value).strip() != "":
                return value
    return default


def _ident(row: dict, *names) -> str:
    """Champ identifiant : les Id EBP sont eux aussi encodés en Base64."""
    return _decode_text(_get(row, *names)).strip()


FILENAME_KINDS = {
    "customer.csv": "customer", "supplier.csv": "supplier", "item.csv": "item",
    "stockitem.csv": "stockitem", "stockmovement.csv": "stockmovement",
    "saledocument.csv": "saledocument", "purchasedocument.csv": "purchasedocument",
    "saledocumentline.csv": "saledocumentline",
    "purchasedocumentline.csv": "purchasedocumentline",
    "salecommitment.csv": "salecommitment", "purchasecommitment.csv": "purchasecommitment",
    "salesettlement.csv": "salesettlement",
    "ebpsysoptions.csv": "ebpsysoptions", "vat.csv": "vat",
    "settlementmode.csv": "settlementmode", "paymenttype.csv": "paymenttype",
    "pricelistcategory.csv": "pricelistcategory", "itemfamily.csv": "itemfamily",
    "unit.csv": "unit", "ecotax.csv": "ecotax", "contact.csv": "contact",
    "address.csv": "address", "documentlineassociation.csv": "documentlineassociation",
    "itemcomponent.csv": "itemcomponent",
}


def _table_kind(header: list[str], filename: str = "") -> str:
    base = os.path.basename(str(filename)).lower()
    if base in FILENAME_KINDS:
        return FILENAME_KINDS[base]
    cols = {_norm(c) for c in header}
    if {"optionname", "optionvalue"} <= cols:
        return "ebpsysoptions"
    # Les signatures restent strictes pour ne pas confondre un état ou une
    # table de détail avec la table principale.
    if {"documentid", "lineorder", "quantity", "netpricevatexcluded"} <= cols:
        if "supplierid" in cols and "customerid" not in cols:
            return "purchasedocumentline"
        return "saledocumentline"
    if {"documentnumber", "documenttype", "customerid", "amountvatincluded", "validationstate"} <= cols:
        return "saledocument"
    if {"documentnumber", "documenttype", "supplierid", "amountvatincluded", "validationstate"} <= cols:
        return "purchasedocument"
    if {"documentid", "duedate", "balancedue"} <= cols:
        return "salecommitment"
    if {"settlementdate", "thirdid", "amount", "paymenttypeid"} <= cols:
        return "salesettlement"
    if {"movementtype", "itemid", "documentdate", "quantity"} <= cols:
        return "stockmovement"
    if {"storehouseid", "itemid", "realstock", "virtualstock"} <= cols:
        return "stockitem"
    if {"itemtype", "caption", "salepricevatexcluded", "managestock"} <= cols:
        return "item"
    if {"siren", "nic", "maininvoicingaddressaddress1"} <= cols and "suppliertype" not in cols:
        return "customer"
    if {"siren", "nic", "maininvoicingaddressaddress1"} <= cols and "suppliertype" in cols:
        return "supplier"
    # tables de référence (noms de fichiers explicites)
    if {"id", "caption"} <= cols and any(w in base for w in
                                        ("settlementmode", "paymenttype", "unit", "family",
                                         "pricelistcategory", "ecotax", "colleague")):
        return "lookup"
    if {"rate", "territorialityid", "description"} <= cols or "vat.csv" in base:
        return "vat"
    if {"contactfieldsname", "contactfieldsemail"} & cols:
        return "contact"
    if {"originlineid", "transferedlineid"} <= cols:
        return "documentlineassociation"
    if {"itemid", "quantity", "parentitemid"} <= cols:
        return "itemcomponent"
    return ""


def _looks_like_ebp_table(header: list[str], filename: str = "") -> bool:
    kind = _table_kind(header, filename)
    if not kind:
        return False
    # un export de liste (Code;Nom;...) ne doit pas être pris pour une table
    cols = {_norm(c) for c in header}
    if kind == "customer" and "id" not in cols:
        return False
    if kind == "supplier" and "id" not in cols:
        return False
    if kind == "item" and "id" not in cols:
        return False
    return True


# ---------------------------------------------------------------------------
# analyse d'un fichier ou d'un dossier
# ---------------------------------------------------------------------------
def _file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _scan_sources(sources) -> tuple[list[dict], list[str]]:
    """sources = liste de tuples (nom, text). Compte les tables reconnues."""
    tables = []
    warnings = []
    seen = set()
    for name, text in sources:
        first_line = text.splitlines()[0] if text.splitlines() else ""
        delimiter = ";" if ";" in first_line else _sniff_delimiter(text)
        header, rows = _rows_from_text(text, delimiter=delimiter or ";")
        if not header:
            continue
        canonical = FILENAME_KINDS.get(os.path.basename(name).lower(), "")
        kind = canonical or _table_kind(header, name)
        recognized = bool(canonical) or _looks_like_ebp_table(header, name)
        key = (kind, tuple(header))
        if recognized and key in seen:
            continue
        if recognized:
            seen.add(key)
        tables.append({
            "file": name,
            "kind": kind or "unknown",
            "recognized": bool(recognized),
            "canonical": bool(canonical),
            "rows": len(rows),
            "columns": len(header),
            "header": header,
        })
    core = [t for t in tables if t["kind"] in CORE_TABLES]
    if not core and tables:
        warnings.append("Aucune table EBP reconnue dans ce fichier.")
    return tables, warnings


def _zip_sources(path):
    sources = []
    tables = []
    warnings = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        total = sum(info.file_size for info in archive.infolist())
        if total > MAX_IMPORT_BYTES:
            warnings.append("Archive très volumineuse : seules les tables reconnues seront lues.")
        csv_names = [n for n in names if n.lower().endswith(".csv")]
        for name in csv_names[:1000]:
            try:
                raw = archive.read(name)
            except (KeyError, OSError):
                continue
            text = _read_text_bytes(raw)
            header, rows = _rows_from_text(text, delimiter=";")
            if not header:
                continue
            base = os.path.basename(name)
            canonical = FILENAME_KINDS.get(base.lower(), "")
            kind = canonical or _table_kind(header, name)
            if kind:
                tables.append({
                    "file": base, "kind": kind,
                    "recognized": bool(canonical) or _looks_like_ebp_table(header, name),
                    "canonical": bool(canonical),
                    "rows": len(rows), "columns": len(header), "header": header,
                })
        embedded = [n for n in names
                    if n.lower().endswith((".ebp", ".bak", ".sqlite", ".db", ".json"))
                    and not n.lower().endswith((".xml.bak", ".xml.new", ".xml.json"))]
    return tables, warnings, embedded, names, csv_names, total


def _parse_shortcut(path):
    try:
        text = _decode_file(path)
    except OSError:
        text = ""
    info = {"database": "", "version": "", "schema_id": "", "database_id": "",
            "application_id": "", "server": "", "provider": "", "is_demo": False}
    if "<Shortcut" in text or "<DatabaseShortcut" in text:
        try:
            import xml.etree.ElementTree as ET
            root = ET.fromstring(text)
            for element in root.iter():
                tag = element.tag.split("}")[-1]
                if tag == "SchemaId":
                    info["schema_id"] = (element.text or "").strip()
                elif tag == "DatabaseId":
                    info["database_id"] = (element.text or "").strip()
                elif tag == "ApplicationId":
                    info["application_id"] = (element.text or "").strip()
                elif tag == "ApplicationVersion":
                    info["version"] = (element.text or "").strip()
                elif tag == "ConnectionString":
                    conn = (element.text or "").strip()
                    for part in conn.split(";"):
                        if "=" not in part:
                            continue
                        key, value = part.split("=", 1)
                        key = key.strip().lower()
                        if key == "database":
                            info["database"] = value.strip()
                        elif key == "data source":
                            info["server"] = value.strip()
                        elif key == "providerid":
                            info["provider"] = value.strip()
                    info["connection"] = re.sub(
                        r"(?i)(password|encryptedpassword|pwd)\s*=\s*[^;]*",
                        r"\1=•••", conn)
                elif tag == "IsDemoDatabase":
                    info["is_demo"] = _boolean(element.text)
        except Exception:
            pass
    if not info["database"]:
        match = re.search(r"database=([^;]+)", text, re.I)
        if match:
            info["database"] = match.group(1).strip()
    return info


def _parse_bak_header(path):
    info = {"database": "", "provider": "Microsoft SQL Server", "header": ""}
    try:
        with open(path, "rb") as handle:
            raw = handle.read(65536)
    except OSError:
        return info
    info["header"] = raw[:16].hex()
    if raw[:4] in (b"TAPE", b"SQLB"):
        info["format"] = "Sauvegarde physique SQL Server (MTF)"
    else:
        info["format"] = "Sauvegarde SQL Server"
    # Quelques chaînes ASCII/UTF-16 utiles, sans jamais tenter de restaurer.
    chunks = []
    for encoding in ("ascii", "utf-16-le"):
        text = raw.decode(encoding, "ignore")
        chunks.extend(re.findall(r"[ -~]{5,}", text))
    for value in chunks[:4000]:
        low = value.lower()
        if "database" in low and "=" in value:
            info["database"] = value.split("=", 1)[1].strip()[:120]
            break
    return info


def _sqlite_tables(path):
    try:
        con = sqlite3.connect(f"file:{urllib.parse.quote(os.path.abspath(path))}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
            return [r[0] for r in rows]
        finally:
            con.close()
    except Exception:
        return []


def analyze(path) -> dict:
    """Inspecte un fichier sans rien modifier et décrit ce qui est importable."""
    path = os.path.abspath(path)
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    size = _file_size(path)
    result = {
        "path": path, "name": os.path.basename(path), "size": size,
        "kind": "unknown", "label": "Fichier non reconnu", "details": {},
        "tables": [], "counts": {}, "warnings": [],
    }
    lower = path.lower()
    # dossier de sauvegarde texte
    if os.path.isdir(path):
        sources = []
        for name in sorted(os.listdir(path))[:2000]:
            full = os.path.join(path, name)
            if os.path.isfile(full) and name.lower().endswith((".csv", ".txt")):
                try:
                    sources.append((name, _decode_file(full)))
                except OSError:
                    continue
        tables, warnings = _scan_sources(sources)
        result["tables"] = tables
        result["warnings"] = warnings
        result["counts"] = _counts_from_tables(tables)
        result["kind"] = "ebp_text_backup" if any(t["recognized"] for t in tables) else "unknown"
        result["label"] = "Sauvegarde texte EBP (dossier CSV)" if result["kind"] != "unknown" else "Dossier de fichiers"
        result["details"] = {"files": len(sources), "format": "CSV ; (sauvegarde texte EBP)"}
        return result

    if zipfile.is_zipfile(path):
        try:
            tables, warnings, embedded, names, csv_names, total = _zip_sources(path)
        except (zipfile.BadZipFile, OSError) as exc:
            result["warnings"].append(str(exc))
            return result
        result["details"] = {"entries": len(names), "csv": len(csv_names),
                             "uncompressed": total}
        result["warnings"].extend(warnings)
        if any(n.lower().endswith("manifest.json") for n in names):
            # paquet Gestion Plus : on lit le manifeste
            try:
                with zipfile.ZipFile(path) as archive:
                    manifest_name = [n for n in names if n.lower().endswith("manifest.json")][0]
                    manifest = json.loads(archive.read(manifest_name).decode("utf-8"))
                if manifest.get("format") == BACKUP_FORMAT:
                    result.update({"kind": "portable_backup",
                                   "label": "Sauvegarde complète Gestion Plus",
                                   "details": {**result["details"], **manifest}})
                    return result
            except Exception:
                pass
        if embedded:
            result["details"]["embedded"] = embedded[:20]
            result["warnings"].append(
                "Cette archive contient aussi un fichier .bak ou .ebp ; l'import porte sur les CSV lisibles.")
        if any(t["recognized"] for t in tables):
            result["kind"] = "ebp_text_backup"
            result["label"] = "Sauvegarde texte EBP (archive CSV)"
            result["tables"] = tables
            result["counts"] = _counts_from_tables(tables)
            result["details"]["format"] = "CSV ; dans une archive ZIP"
            return result
        if embedded:
            first = embedded[0]
            if first.lower().endswith(".ebp"):
                with zipfile.ZipFile(path) as archive:
                    info = _parse_shortcut_from_bytes(archive.read(first))
                result.update({"kind": "ebp_shortcut", "label": "Raccourci de dossier EBP",
                               "details": {**result["details"], **info}})
                return result
            if any(item.lower().endswith(".bak") for item in embedded):
                import ebp_full_backup
                try:
                    full = ebp_full_backup.analyze_zip(path)
                except Exception as exc:
                    result["warnings"].append(
                        "L'archive contient un .bak mais sa structure n'a pas pu être lue : " + str(exc))
                    full = {"embedded": first}
                result["warnings"] = [
                    warning for warning in result["warnings"]
                    if "l'import porte sur les CSV lisibles" not in warning
                ]
                result.update({
                    "kind": "ebp_full_backup",
                    "label": "Sauvegarde complète EBP (ZIP SQL Server)",
                    "details": {**result["details"], **full},
                })
                result["warnings"].append(
                    "La restauration utilise une base SQL Server temporaire, puis la supprime. "
                    "Le dossier EBP d'origine n'est pas modifié.")
                return result
        return result

    if lower.endswith(".ebp"):
        info = _parse_shortcut(path)
        result.update({"kind": "ebp_shortcut", "label": "Raccourci de dossier EBP",
                       "details": info})
        if not info.get("database"):
            result["warnings"].append(
                "Ce fichier ne contient pas de chaîne de connexion lisible ; c'est peut-être un ancien format.")
        return result

    if lower.endswith(".bak"):
        info = _parse_bak_header(path)
        result.update({"kind": "ebp_physical_backup",
                       "label": "Sauvegarde physique SQL Server (.bak)",
                       "details": info})
        result["warnings"].append(
            "Un .bak est une image physique SQL Server : sans SQL Server, il ne peut pas être "
            "lu directement. Utilisez dans EBP « Sauvegarde en fichier texte » ou un export CSV.")
        return result

    if lower.endswith((".sqlite", ".db")):
        tables = _sqlite_tables(path)
        result["details"] = {"sqlite_tables": tables[:40], "table_count": len(tables)}
        if _is_compta_sqlite(path):
            result.update({"kind": "portable_sqlite", "label": "Base portable Gestion Plus (SQLite)"})
        elif any(t.lower() in ("customer", "saledocument", "item") for t in tables):
            result.update({"kind": "sqlite_ebp", "label": "Base SQLite contenant des tables EBP"})
        return result

    if lower.endswith(".json"):
        try:
            data = json.loads(_decode_file(path))
            if isinstance(data, dict) and "partners" in data and "settings" in data:
                result.update({"kind": "compta_json", "label": "Dossier Gestion Plus (JSON)",
                               "details": {"partners": len(data.get("partners", [])),
                                           "items": len(data.get("items", [])),
                                           "documents": len(data.get("documents", []))}})
        except Exception as exc:
            result["warnings"].append(str(exc))
        return result

    # CSV, TXT et exports de listes
    if lower.endswith((".csv", ".txt", ".tsv")):
        try:
            text = _decode_file(path)
        except OSError as exc:
            result["warnings"].append(str(exc))
            return result
        delimiter = _sniff_delimiter(text)
        header, rows = _rows_from_text(text, delimiter=delimiter or ";")
        kind = _table_kind(header, os.path.basename(path))
        if _looks_like_ebp_table(header, path):
            result.update({
                "kind": "ebp_table",
                "label": "Table EBP isolée",
                "details": {"format": "CSV ;", "delimiter": delimiter},
                "tables": [{"file": os.path.basename(path), "kind": kind,
                            "recognized": True, "rows": len(rows),
                            "columns": len(header), "header": header}],
                "counts": _counts_from_tables([{"kind": kind, "rows": len(rows)}]),
            })
            return result
        list_kind = detect_list_kind(header)
        result["details"] = {"delimiter": delimiter, "rows": len(rows),
                             "columns": len(header), "list_kind": list_kind}
        result["counts"] = {"rows": len(rows)}
        result["tables"] = [{"file": os.path.basename(path), "kind": list_kind or "list",
                             "recognized": bool(list_kind), "rows": len(rows),
                             "columns": len(header), "header": header}]
        if list_kind:
            result.update({"kind": "ebp_list", "label": "Export de liste EBP (CSV)"})
            result["details"]["suggested"] = list_kind
        else:
            result["label"] = "Fichier CSV (type à préciser)"
            result["warnings"].append(
                "Les colonnes ne correspondent à aucune liste connue. Choisissez le type à importer.")
            result["details"]["suggested"] = "customer"
        return result

    result["warnings"].append("Format non pris en charge.")
    return result


def _parse_shortcut_from_bytes(raw):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".ebp") as handle:
        handle.write(raw)
        temp = handle.name
    try:
        return _parse_shortcut(temp)
    finally:
        try:
            os.remove(temp)
        except OSError:
            pass


def _counts_from_tables(tables):
    mapping = {"customer": "customers", "supplier": "suppliers", "item": "items",
               "saledocument": "sale_documents", "purchasedocument": "purchase_documents",
               "saledocumentline": "sale_lines", "purchasedocumentline": "purchase_lines",
               "salecommitment": "commitments", "purchasecommitment": "purchase_commitments",
               "stockmovement": "stock_movements",

               "stockitem": "stock_rows"}
    counts = {}
    for table in tables:
        # Les états et tables de détail peuvent partager des colonnes avec les
        # tables principales : seuls les fichiers canoniques alimentent les
        # compteurs affichés.
        if "canonical" in table and not table.get("canonical"):
            continue
        key = mapping.get(table.get("kind"))
        if key:
            counts[key] = counts.get(key, 0) + int(table.get("rows", 0))
    return counts


def _is_compta_sqlite(path):
    try:
        con = sqlite3.connect(f"file:{urllib.parse.quote(os.path.abspath(path))}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT Value FROM Meta WHERE Key='format'").fetchone()
            return bool(row and row[0] == SQLITE_FORMAT)
        finally:
            con.close()
    except Exception:
        return False


# ---------------------------------------------------------------------------
# import de listes CSV (exports EBP et fichiers tiers)
# ---------------------------------------------------------------------------
LIST_ALIASES = {
    "code": ("code", "codeclient", "codefournisseur", "codearticle", "reference", "ref",
             "id", "identifiant", "n°client", "numero"),
    "name": ("nom", "raisonsociale", "intitule", "client", "fournisseur", "libelle",
             "designation", "caption", "nomclient", "nomfournisseur"),
    "siret": ("siret", "siren", "numerosiret", "n°siret"),
    "vat": ("tva", "numerotva", "nvapourcentage", "taux", "tva (%)", "tauxdetva",
            "numerotvaintracommunautaire"),
    "address": ("adresse", "adresse1", "rue", "adressefacturation", "address"),
    "zip": ("codepostal", "cp", "zip", "postal"),
    "city": ("ville", "city", "commune", "localite"),
    "email": ("email", "mail", "courriel", "adressemail"),
    "phone": ("telephone", "tel", "phone", "portable", "mobile"),
    "purchase": ("prixdachat", "prixdachatht", "pah", "paht", "prixachat", "cout"),
    "sale": ("prixdevente", "prixdeventeht", "pv", "pvht", "prixvente", "prixventeht",
             "prixdetarif", "tarif", "sale_price_ht"),
    "price_ttc": ("prixdeventettc", "pvttc", "prixttc", "prixventettc"),
    "stock": ("stock", "stockreel", "quantite", "qte", "quantiteenstock"),
    "reorder": ("seuil", "seuildereapprovisionnement", "stockmini", "stockminimum"),
    "family": ("famille", "categorie", "family", "rayon"),
    "type": ("type", "typearticle", "genre"),
    "discount": ("remise", "remiseclient", "tauxderemise", "discount"),
    "allowed": ("encours", "encoursautorise", "plafond", "allowedamount"),
    "mode": ("modedereglement", "reglement", "conditiondepaiement", "paiement"),
    "due": ("delai", "delais", "echeance", "jours"),
    "kind": ("nature", "type tiers", "client/fournisseur", "compte"),
    "typology": ("customertypology", "typologie", "typologiedutiers", "thirdtypology"),
}


def _header_lookup(header):
    return {_norm(h): h for h in header}


def _pick(row, header_map, key, default=""):
    for alias in LIST_ALIASES[key]:
        col = header_map.get(_norm(alias))
        if col is not None:
            value = row.get(col)
            if value is not None and str(value).strip() != "":
                return value
    return default


def detect_list_kind(header):
    cols = {_norm(h) for h in header}
    text = " ".join(cols)
    if any(k in cols for k in ("itemtype", "codearticle", "designation", "libelle")) and \
            any(k in cols for k in ("prixdevente", "prixdeventeht", "pvht", "salepriceht", "prixvente")):
        return "item"
    if any(k in cols for k in ("siret", "siren", "raisonsociale", "codeclient", "nomclient")):
        if any(k in cols for k in ("fournisseur", "codefournisseur", "nomfournisseur")):
            return "supplier"
        return "customer"
    if any(k in cols for k in ("code", "reference", "ref")) and \
            any(k in cols for k in ("libelle", "designation", "nom", "intitule")):
        if "prix" in text or "tarif" in text:
            return "item"
        return "customer"
    if "facture" in text or ("numero" in cols and "date" in cols):
        return "document"
    return ""


def _clean_siret(value):
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if len(digits) == 14:
        return digits
    if len(digits) == 9:
        return model.make_siret(digits)
    return ""


def _parse_list_rows(path, delimiter=None):
    text = _decode_file(path)
    delimiter = delimiter or _sniff_delimiter(text)
    header, rows = _rows_from_text(text, delimiter=delimiter)
    return header, rows, delimiter


def import_list_csv(dossier, path, kind=None, merge=True):
    header, rows, delimiter = _parse_list_rows(path)
    if not header:
        raise ValueError("Le fichier ne contient aucune ligne d'en-tête.")
    kind = kind or detect_list_kind(header)
    if kind not in ("customer", "supplier", "item", "document"):
        raise ValueError("Type de liste non reconnu. Choisissez Clients, Fournisseurs ou Articles.")
    header_map = _header_lookup(header)
    summary = {"source": path, "format": "Export CSV", "kind": kind,
               "added": 0, "updated": 0, "skipped": 0, "warnings": [],
               "counts": {"rows": len(rows)}}
    if kind in ("customer", "supplier"):
        for row in rows:
            code = _text(_pick(row, header_map, "code")).upper()
            name = _text(_pick(row, header_map, "name"))
            if not code or not name:
                summary["skipped"] += 1
                continue
            existing = dossier.partner(code)
            if existing and not merge:
                summary["skipped"] += 1
                continue
            if existing is None:
                existing = {
                    "id": code, "kind": kind, "name": name, "is_prospect": kind == "customer",
                    "active_state": 0, "contacts": [], "delivery_addresses": [],
                    "created": model.today().isoformat(),
                }
                dossier.data["partners"].append(existing)
                summary["added"] += 1
            else:
                existing["kind"] = kind
                summary["updated"] += 1
            existing["name"] = name
            siret = _clean_siret(_pick(row, header_map, "siret"))
            if siret:
                existing["siret"] = siret
                existing["siren"] = siret[:9]
            existing["vat_number"] = _text(_pick(row, header_map, "vat")) or existing.get("vat_number", "")
            existing["address1"] = _text(_pick(row, header_map, "address")) or existing.get("address1", "")
            existing["zip"] = _text(_pick(row, header_map, "zip")) or existing.get("zip", "")
            existing["city"] = _text(_pick(row, header_map, "city")) or existing.get("city", "")
            existing["email"] = _text(_pick(row, header_map, "email")) or existing.get("email", "")
            existing["phone"] = _text(_pick(row, header_map, "phone")) or existing.get("phone", "")
            existing["discount"] = _number(_pick(row, header_map, "discount"), existing.get("discount", 0))
            existing["allowed_amount"] = _number(_pick(row, header_map, "allowed"), existing.get("allowed_amount", 0))
            existing["settlement_mode"] = _text(_pick(row, header_map, "mode")) or existing.get("settlement_mode", "Virement")
            existing["due_days"] = _integer(_pick(row, header_map, "due"), existing.get("due_days", 30))
            # CustomerTypology d'EBP : 2 = personne physique, 0 = société.
            typology = _text(_pick(row, header_map, "typology")).strip().lower()
            if typology in ("2", "naturalperson", "personne physique", "particulier"):
                existing["customer_typology"] = 2
                existing["is_private_individual"] = True
            elif typology in ("0", "1", "company", "publicentity", "société", "societe"):
                existing["customer_typology"] = 0 if typology in ("0", "company", "société", "societe") else 1
                existing["is_private_individual"] = False
            existing["kind"] = kind
            existing["updated"] = model.today().isoformat()
    elif kind == "item":
        for row in rows:
            code = _text(_pick(row, header_map, "code")).upper()
            caption = _text(_pick(row, header_map, "name"))
            if not code or not caption:
                summary["skipped"] += 1
                continue
            existing = dossier.item(code)
            if existing and not merge:
                summary["skipped"] += 1
                continue
            payload = {
                "id": code, "caption": caption,
                "family": _text(_pick(row, header_map, "family")) or (existing or {}).get("family", "Divers"),
                "purchase_price": _number(_pick(row, header_map, "purchase"), (existing or {}).get("purchase_price", 0)),
                "sale_price_ht": _number(_pick(row, header_map, "sale"), (existing or {}).get("sale_price_ht", 0)),
                "vat_rate": _number(_pick(row, header_map, "vat"), (existing or {}).get("vat_rate", 20)),
                "real_stock": _number(_pick(row, header_map, "stock"), (existing or {}).get("real_stock", 0)),
                "reorder_level": _number(_pick(row, header_map, "reorder"), (existing or {}).get("reorder_level", 0)),
                "type": 0,
            }
            ttc = _number(_pick(row, header_map, "price_ttc"))
            if ttc and not payload["sale_price_ht"]:
                payload["sale_price_ht"] = ttc / (1 + payload["vat_rate"] / 100) if payload["vat_rate"] else ttc
            typ = _text(_pick(row, header_map, "type")).lower()
            if "service" in typ or "prestation" in typ:
                payload["type"] = 1
            ok, message, _ = dossier.save_item(payload, item_id=existing["id"] if existing else None)
            if ok:
                summary["updated" if existing else "added"] += 1
            else:
                summary["skipped"] += 1
                if len(summary["warnings"]) < 8:
                    summary["warnings"].append(message)
    else:
        raise ValueError("L'import de documents CSV n'est pas encore activé. Utilisez une sauvegarde texte EBP.")
    dossier.log("Import EBP", f"{summary['added']} ajout(s), {summary['updated']} mise(s) à jour, {summary['skipped']} ignoré(s) - {path}", path)
    dossier.save()
    summary["counts"].update({
        "customers": len(dossier.partners) if kind == "customer" else 0,
        "suppliers": len(dossier.partners) if kind == "supplier" else 0,
        "items": len(dossier.items),
    })
    return summary


# ---------------------------------------------------------------------------
# import d'une sauvegarde texte EBP
# ---------------------------------------------------------------------------
def _load_ebp_sources(path):
    """Retourne {kind: {'header': [...], 'rows': [...]}} pour un dossier/ZIP/fichier."""
    loaded = {}
    duplicates = []

    def add_text(name, text, allow_generic=False):
        header, rows = _rows_from_text(text, delimiter=";")
        if not header:
            return
        canonical = FILENAME_KINDS.get(os.path.basename(name).lower(), "")
        kind = canonical or (_table_kind(header, name) if allow_generic else "")
        if not kind or kind not in CORE_TABLES:
            return
        # Une table vide (état, table de détail) ne doit jamais masquer la
        # table principale du même type.
        if kind in loaded:
            if loaded[kind]["rows"] or not rows:
                duplicates.append(kind)
                return
        loaded[kind] = {"header": header, "rows": rows, "file": os.path.basename(name)}

    if os.path.isdir(path):
        for name in sorted(os.listdir(path))[:4000]:
            full = os.path.join(path, name)
            if os.path.isfile(full) and name.lower().endswith((".csv", ".txt")):
                try:
                    add_text(name, _decode_file(full))
                except OSError:
                    continue
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.file_size > MAX_IMPORT_BYTES // 4:
                    continue
                if info.filename.lower().endswith((".csv", ".txt")):
                    try:
                        add_text(info.filename, _read_text_bytes(archive.read(info)))
                    except (KeyError, OSError):
                        continue
    else:
        add_text(path, _decode_file(path), allow_generic=True)
    return loaded, duplicates


def _lookup_map(loaded, kind, id_col="Id", caption_col="Caption"):
    table = loaded.get(kind)
    if not table:
        return {}
    mapping = {}
    for row in table["rows"]:
        key = _ident(row, id_col)
        if not key:
            continue
        value = _decode_text(_get(row, caption_col, "Description", "Caption"))
        mapping[key] = value
    return mapping


def _vat_maps(loaded):
    table = loaded.get("vat")
    by_id = {}
    rates = {}
    if table:
        for row in table["rows"]:
            vid = _ident(row, "Id")
            rate = _number(_get(row, "Rate"), 0)
            caption = _decode_text(_get(row, "Description")) or f"TVA {rate:g} %"
            by_id[vid] = {"rate": rate, "caption": caption}
            rates[rate] = caption
    return by_id, rates


def _stock_map(loaded):
    table = loaded.get("stockitem")
    result = {}
    if not table:
        return result
    for row in table["rows"]:
        item_id = _ident(row, "ItemId")
        if not item_id:
            continue
        real = _number(_get(row, "RealStock"))
        virtual = _number(_get(row, "VirtualStock"))
        pump = _number(_get(row, "Pump"))
        entry = result.setdefault(item_id, {
            "real": 0.0, "virtual": 0.0, "pump": 0.0, "min": 0.0, "max": 0.0,
            "reorder": 0.0, "storehouse": _text(_get(row, "StorehouseId")),
        })
        entry["real"] += real
        entry["virtual"] += virtual
        if pump:
            entry["pump"] = pump
        entry["min"] += _number(_get(row, "MinStock"))
        entry["max"] += _number(_get(row, "MaxStock"))
        entry["reorder"] += _number(_get(row, "StockToOrderThreshold"))
    return result


def _unit_unece(caption):
    low = caption.lower()
    for key, code in (("kilo", "KGM"), ("kg", "KGM"), ("litre", "LTR"), ("l ", "LTR"),
                      ("heure", "HUR"), ("hour", "HUR"), ("jour", "DAY"), ("day", "DAY"),
                      ("mètre", "MTR"), ("metre", "MTR"), ("m3", "MTQ"),
                      ("année", "ANN"), ("an ", "ANN")):
        if key in low:
            return code
    return "U"


def _partner_payload_from_row(row, kind, lookup):
    code = _ident(row, "Id")
    name = _decode_text(_get(row, "Name")) or code
    siren = "".join(ch for ch in _decode_text(_get(row, "Siren")) if ch.isdigit())
    nic = "".join(ch for ch in _decode_text(_get(row, "Nic")) if ch.isdigit())
    siret = ""
    if len(siren) == 9 and nic:
        candidate = siren + nic.zfill(5)
        if len(candidate) == 14:
            siret = candidate
    if not siret:
        raw = "".join(ch for ch in _decode_text(_get(row, "Siret")) if ch.isdigit())
        if len(raw) == 14:
            siret = raw
        elif len(siren) == 9:
            siret = model.make_siret(siren)
    active = _integer(_get(row, "ActiveState"), 0)
    if active < 0 or active > 2:
        active = 0
    is_prospect = False
    if kind == "customer":
        # IsCustomerAccount ne signifie pas « prospect » dans les dossiers EBP :
        # on ne se base que sur un champ Prospect explicite s'il existe.
        raw_prospect = _get(row, "IsProspect", "Prospect", default="")
        if _text(raw_prospect):
            is_prospect = _boolean(raw_prospect, False)
    contacts = []
    for prefix, role in (("MainInvoicingContact", "Facture"), ("MainDeliveryContact", "Livraison")):
        first = _decode_text(_get(row, prefix + "_FirstName"))
        last = _decode_text(_get(row, prefix + "_Name"))
        email = _decode_text(_get(row, prefix + "_Email"))
        phone = _decode_text(_get(row, prefix + "_Phone")) or _decode_text(_get(row, prefix + "_CellPhone"))
        if first or last or email:
            contacts.append({
                "civility": _decode_text(_get(row, prefix + "_Civility")),
                "name": last, "first_name": first,
                "function": _decode_text(_get(row, prefix + "_Function")),
                "email": email, "phone": phone,
                "mobile": _decode_text(_get(row, prefix + "_CellPhone")),
                "doc_type": role,
            })
    addresses = []
    addr1 = _decode_text(_get(row, "MainDeliveryAddress_Address1"))
    if addr1:
        addresses.append({
            "label": "Livraison",
            "address1": addr1,
            "address2": _decode_text(_get(row, "MainDeliveryAddress_Address2")),
            "zip": _decode_text(_get(row, "MainDeliveryAddress_ZipCode")),
            "city": _decode_text(_get(row, "MainDeliveryAddress_City")),
            "country": _decode_text(_get(row, "MainDeliveryAddress_CountryIsoCode")) or "FR",
        })
    settlement = lookup.get("settlement", {}).get(_ident(row, "SettlementModeId"), "")
    price_list = lookup.get("price_list", {}).get(_ident(row, "PriceListCategoryId"), "Tarif général")
    # DueCommitmentsXDay n'est pas le délai de paiement : le schéma EBP le
    # nomme « Dont à moins de x jour(s) » (défaut 5) et
    # SaleDocumentEntityBase.DoCheckExceededCommitmentDate l'utilise comme
    # délai du contrôle de retard.
    # PaymentDate n'est pas non plus un délai : c'est le JOUR DU MOIS du tiers.
    # ThirdEntityBase.get_PaymentDate (0x0600D69B) renvoie un short? que
    # DocumentHelper.CalculateCommitments (0x06007052 / RVA 0x347A9C,
    # IL_0543..IL_0554) passe dans CommitmentCalculationArgs.DayOfMonth. Le
    # délai, lui, vient de la condition de règlement (SettlementMode) et de ses
    # lignes SettlementModeLine.DaysNumber.
    payment_day = model.normalise_payment_day(_get(row, "PaymentDate"))
    due_days = model.payment_term_days(settlement, 30)
    if due_days <= 0:
        due_days = _integer(_get(row, "DayNumberToFirstReminder"), 30)
    return {
        "id": code, "kind": kind, "name": name,
        "is_prospect": is_prospect, "active_state": active,
        "siren": siren, "siret": siret,
        "vat_number": _decode_text(_get(row, "IntracommunityVATNumber")),
        "country": _decode_text(_get(row, "MainInvoicingAddress_CountryIsoCode")) or "FR",
        "address1": _decode_text(_get(row, "MainInvoicingAddress_Address1")),
        "address2": _decode_text(_get(row, "MainInvoicingAddress_Address2")),
        "zip": _decode_text(_get(row, "MainInvoicingAddress_ZipCode")),
        "city": _decode_text(_get(row, "MainInvoicingAddress_City")),
        "email": _decode_text(_get(row, "MainInvoicingContact_Email")),
        "phone": _decode_text(_get(row, "MainInvoicingContact_Phone")),
        "territoriality": "France",
        "price_list": price_list or "Tarif général",
        "discount": _number(_get(row, "DiscountRate")),
        "financial_discount": _number(_get(row, "FinancialDiscountRate")),
        "colleague": lookup.get("colleague", {}).get(_ident(row, "ColleagueId"), ""),
        "invoicing_customer": _ident(row, "InvoicingThirdId"),
        "settlement_mode": settlement or "Virement",
        "due_days": due_days,
        "payment_day": payment_day,
        "iban": _decode_text(_get(row, "Iban")) or _decode_text(_get(row, "BankAccount_IBAN")),
        "bic": _decode_text(_get(row, "Bic")) or _decode_text(_get(row, "BankAccount_BIC")),
        "sepa_mandate": _decode_text(_get(row, "SepaMandateRum")),
        "allowed_amount": _number(_get(row, "AllowedAmount")),
        "initial_amount": _number(_get(row, "InitialAmount")),
        "check_exceed_commitment_date": _boolean(_get(row, "CheckExceedCommitmentDate"), False),
        "due_commitments_x_days": _integer(_get(row, "DueCommitmentsXDay"), 5),
        "reminder_days_1": _integer(_get(row, "DayNumberToFirstReminder"), 0),
        "reminder_days_2": _integer(_get(row, "DayNumberToSecondReminder"), 15),
        "reminder_days_3": _integer(_get(row, "DayNumberToThirdReminder"), 30),
        "account": _decode_text(_get(row, "Accounts_Account")) or ("411000" if kind == "customer" else "401000"),
        "subsidiary": _decode_text(_get(row, "Accounts_AuxiliaryAccount")) or model.partner_auxiliary_account(
            "customer" if kind == "customer" else "supplier", code),
        "notes": _decode_text(_get(row, "NotesClear")),
        "contacts": contacts,
        "delivery_addresses": addresses,
        "created": _iso_date(_get(row, "sysCreatedDate"), model.today()),
        "ebp_id": code,
    }


def _item_payload_from_row(row, vat_by_id, stock, families, units, ecotax):
    code = _ident(row, "Id")
    caption = _decode_text(_get(row, "Caption")) or code
    item_type = _integer(_get(row, "ItemType"), 0)
    vat_id = _ident(row, "VatId")
    vat_rate = vat_by_id.get(vat_id, {}).get("rate", 20.0)
    stock_info = stock.get(code, {})
    manage = _boolean(_get(row, "ManageStock"), item_type == 0)
    unit_id = _ident(row, "UnitId")
    unit_caption = units.get(unit_id, "")
    return {
        "id": code, "caption": caption, "type": item_type,
        "family": families.get(_ident(row, "FamilyId"), "Divers"),
        "subfamily": families.get(_ident(row, "SubFamilyId"), ""),
        "description": _decode_text(_get(row, "DesComClear")) or _decode_rtf(_get(row, "DesCom")),
        "unit": _unit_unece(unit_caption),
        "unece": _unit_unece(unit_caption),
        "purchase_price": _number(_get(row, "PurchasePrice")),
        "conversion": 1.0,
        "charge_rate": _number(_get(row, "ChargeRate")),
        "fixed_mode": "Aucun",
        "sale_price_ht": _number(_get(row, "SalePriceVatExcluded")),
        "vat_rate": vat_rate,
        "manage_stock": bool(manage and item_type == 0),
        "allow_negative": _boolean(_get(row, "AllowNegativeStock")),
        "storehouse": stock_info.get("storehouse") or "Dépôt principal",
        "location": "A1",
        "real_stock": stock_info.get("real", _number(_get(row, "RealStock"))),
        "virtual_stock": stock_info.get("virtual", _number(_get(row, "VirtualStock"))),
        # Valeur virtuelle calculée par EBP : reprise comme base, puis
        # recalibrée une fois les commandes importées (voir
        # Dossier.refresh_virtual_stock et virtual_adjustment).
        "ebp_virtual_stock": stock_info.get("virtual", _number(_get(row, "VirtualStock"))),
        "min_stock": stock_info.get("min", 0.0),
        "max_stock": stock_info.get("max", 0.0),
        "reorder_level": stock_info.get("reorder", 0.0),
        "pump": stock_info.get("pump", _number(_get(row, "CostPrice")) or _number(_get(row, "PurchasePrice"))),
        "barcode": _decode_text(_get(row, "BarCode")),
        "packaging": _number(_get(row, "NumberOfItemByPackage"), 1.0),
        "weight": _number(_get(row, "Weight")),
        "volume": _number(_get(row, "Volume")),
        "ecotax": ecotax.get(_ident(row, "EcotaxId"), 0.0),
        "ecotax_deee": 0.0,
        "stock_destination": _decode_text(_get(row, "StockDestination")) or "Marchandise",
        "account_sale": _decode_text(_get(row, "SellingAccount")) or "701000",
        "account_purchase": _decode_text(_get(row, "PurchaseAccount")) or "607000",
        "exclude_discount": _boolean(_get(row, "ExcludedFromFooterDiscount")),
        "exclude_financial": _boolean(_get(row, "ExcludedFromFinancialDiscount")),
        "suppliers": [],
        "components": [],
        "created": _iso_date(_get(row, "sysCreatedDate"), model.today()),
        "ebp_id": code,
    }


def _document_payload_from_row(row, flow, partners, vat_by_id, lookup):
    raw_type = _integer(_get(row, "DocumentType"), 1)
    typ = model.internal_document_type(flow, raw_type)
    partner_id = _ident(row, "CustomerId" if flow == "sale" else "SupplierId")
    part = partners.get(partner_id)
    date = _iso_date(_get(row, "DocumentDate"), model.today())
    validation = _integer(_get(row, "ValidationState"), 0)
    sealed = validation > 0
    number = _decode_text(_get(row, "DocumentNumber"))
    return {
        "id": model.uid("DOC"), "flow": flow, "type": typ,
        "ebp_document_type": raw_type,
        "series": model.SERIES.get(typ, "XX"), "number": number,
        "date": date, "due_date": "",
        "partner_id": partner_id,
        "partner_name": part.get("name") if part else _decode_text(_get(row, "CustomerName")) or partner_id,
        "state": _integer(_get(row, "DocumentState"), 0),
        "validation_state": validation,
        "validated_at": _decode_text(_get(row, "ValidationDate")) or (_iso_date(_get(row, "sysModifiedDate")) if sealed else ""),
        "validated_by": "",
        "payment_mode": lookup.get("settlement", {}).get(
            _ident(row, "SettlementModeId"), lookup.get("payment", {}).get(
                _ident(row, "PaymentTypeId"), "Virement")),
        "colleague": lookup.get("colleague", {}).get(_ident(row, "ColleagueId"), ""),
        "price_list": lookup.get("price_list", {}).get(_ident(row, "PriceListCategory"), "Tarif général"),
        "discount_rate": _number(_get(row, "DiscountRate")),
        "financial_discount_rate": _number(_get(row, "FinancialDiscountRate")),
        "shipping_ht": _number(_get(row, "ShippingAmountVatExcluded")),
        "shipping_vat_rate": vat_by_id.get(_ident(row, "ShippingVatId"), {}).get("rate", 20.0),
        "ecotax_ht": _number(_get(row, "EcotaxAmountVatExcluded")),
        "ecotax_vat_rate": vat_by_id.get(_ident(row, "EcotaxVatId"), {}).get("rate", 20.0),
        "notes": _decode_text(_get(row, "NotesClear")),
        "reference": _decode_text(_get(row, "Reference")),
        "origin_type": (model.internal_document_type(
            flow, _integer(_get(row, "OriginDocumentType"), 0))
            if _integer(_get(row, "OriginDocumentType"), 0) else 0),
        "origin_number": _decode_text(_get(row, "OriginDocumentNumber")),
        "origin_id": "",
        "lines": [], "deposit_ids": [], "deposit_amount": _number(_get(row, "PreviousDepositAmount")),
        "remaining_to_deliver": 0.0,
        "do_not_create_movement": False, "sealed": sealed,
        # Catégorie d'opérations : les dumps EBP 24.1 ne portent pas encore ce
        # champ (absent de SaleDocument.csv). S'il existe dans une version
        # ultérieure, il est un octet 1/2 ; sinon la pièce reste sans catégorie
        # et le contrôle RFE la signale, au lieu de lui en inventer une.
        "operation_category": model.normalise_operation_category(
            _get(row, "CategoryOperation") or _get(row, "OperationCategory")),
        "rfe_status": 0, "target_pa": "",
        "history": [], "totals": {}, "ebp_id": _ident(row, "Id"),
        "imported": True,
    }


def _line_payload_from_row(row, vat_by_id, default_vat=20.0, doc_discount=0.0):
    item_id = _ident(row, "ItemId")
    caption = _decode_text(_get(row, "DescriptionClear")) or _decode_rtf(_get(row, "Description"))
    qty = _number(_get(row, "Quantity"), 1.0)
    pu = _number(_get(row, "NetPriceVatExcluded"))
    if not pu:
        pu = _number(_get(row, "PurchasePrice"))
    # EBP stocke parfois la remise dans TotalDiscountRate (remise de pied
    # intégrée à la ligne) et parfois dans le champ d'en-tête. On évite de
    # l'appliquer deux fois.
    unit_discount = _number(_get(row, "UnitDiscountRate"))
    total_discount = _number(_get(row, "TotalDiscountRate"))
    discount = unit_discount if doc_discount else (total_discount or unit_discount)
    vat_id = _ident(row, "VatId")
    vat_rate = vat_by_id.get(vat_id, {}).get("rate", default_vat)
    line_type = _integer(_get(row, "LineType"), 0)
    if not item_id:
        return {
            "id": model.uid("LIN"), "item_id": "", "type": "text",
            "caption": caption or "Ligne libre", "qty": qty if qty else 1.0, "unit": "U",
            "pu_ht": pu, "pu": pu, "discount": discount, "vat_rate": vat_rate,
            "amount_ht": 0.0, "exclude_footer": False, "exclude_finance": False,
        }
    return {
        "id": model.uid("LIN"), "item_id": item_id,
        "type": "item" if line_type != 4 else "text",
        "caption": caption or item_id, "qty": qty,
        "unit": "U", "pu_ht": pu, "pu": pu, "discount": discount,
        "vat_rate": vat_rate, "amount_ht": 0.0,
        "exclude_footer": False, "exclude_finance": False,
        "ebp_id": _ident(row, "Id"),
    }


def _import_tables(dossier, loaded, replace=False, include_company=True):
    warnings = []
    summary = {"source": "", "format": "Sauvegarde texte EBP",
               "counts": {}, "warnings": warnings, "tables": sorted(loaded.keys())}
    had_documents = bool(dossier.documents)
    if replace:
        for key in ("partners", "items", "documents", "commitments", "settlements",
                    "remittances", "stock_movements"):
            dossier.data[key] = []
        dossier.data["events"] = []
    # référentiels
    vat_by_id, vat_rates = _vat_maps(loaded)
    families = _lookup_map(loaded, "itemfamily")
    units = _lookup_map(loaded, "unit")
    price_list = _lookup_map(loaded, "pricelistcategory")
    settlement = _lookup_map(loaded, "settlementmode")
    payment = _lookup_map(loaded, "paymenttype")
    ecotax = {key: _number(_get(row, "AmountVatExcluded"))
              for key, row in ((_ident(r, "Id"), r) for r in (loaded.get("ecotax") or {}).get("rows", []))}
    lookup = {"price_list": price_list, "settlement": settlement,
              "payment": payment, "colleague": {}}
    # société
    options_table = loaded.get("ebpsysoptions")
    if include_company and options_table:
        options = {}
        for row in options_table["rows"]:
            key = _decode_text(_get(row, "OptionName"))
            if not key:
                continue
            raw_value = _get(row, "OptionValue")
            value = _decode_text(raw_value)
            options[key] = value
        mapping = {
            "CompanyInformationsOptions.Coordinates.Name": "name",
            "CompanyInformationsOptions.Coordinates.LegalForm": "legal_form",
            "CompanyInformationsOptions.Coordinates.Address.Address1": "address1",
            "CompanyInformationsOptions.Coordinates.Address.Address2": "address2",
            "CompanyInformationsOptions.Coordinates.Address.ZipCode": "zip",
            "CompanyInformationsOptions.Coordinates.Address.City": "city",
            "CompanyInformationsOptions.Coordinates.Address.CountryIsoCode": "country",
            "CompanyInformationsOptions.Coordinates.Phone": "phone",
            "CompanyInformationsOptions.Coordinates.Email": "email",
            "CompanyInformationsOptions.Coordinates.WebSite": "website",
            "CompanyInformationsOptions.Coordinates.ContactName": "manager",
            "CompanyInformationsOptions.AdministrativesInformations.Siret": "siret",
            "CompanyInformationsOptions.AdministrativesInformations.NafApeCode": "naf",
            "CompanyInformationsOptions.AdministrativesInformations.Capital": "capital",
            "CompanyInformationsOptions.VatInformations.IntraCommunityVatNumber": "vat_number",
        }
        for key, field in mapping.items():
            if key in options and options[key] and options[key] != EMPTY_MARKER:
                dossier.settings["company"][field] = options[key]
        siret = "".join(ch for ch in dossier.settings["company"].get("siret", "") if ch.isdigit())
        if len(siret) >= 9:
            dossier.settings["company"]["siren"] = siret[:9]
        city = options.get("CompanyInformationsOptions.Coordinates.Address.City")
        if city:
            dossier.settings["company"]["city"] = city
        # Le RCS n'est jamais inventé à partir de la ville et du SIREN : une
        # micro-entreprise, une EI ou une profession libérale (BNC) n'y est pas
        # immatriculée. Seule une valeur réellement fournie par la sauvegarde
        # est conservée.
        dossier.settings["company"]["ape"] = dossier.settings["company"].get("naf", "")
    if vat_rates:
        dossier.settings["vat"]["rates"] = sorted(vat_rates.keys(), reverse=True)
    # tiers
    partners = {}
    for kind, table_kind in (("customer", "customer"), ("supplier", "supplier")):
        table = loaded.get(table_kind)
        if not table:
            continue
        for row in table["rows"]:
            payload = _partner_payload_from_row(row, kind, lookup)
            if not payload["id"] or not payload["name"]:
                continue
            existing = dossier.partner(payload["id"])
            if existing:
                payload["contacts"] = existing.get("contacts") or payload["contacts"]
                payload["delivery_addresses"] = existing.get("delivery_addresses") or payload["delivery_addresses"]
                existing.update(payload)
                partners[payload["id"]] = existing
            else:
                payload.setdefault("created", model.today().isoformat())
                dossier.data["partners"].append(payload)
                partners[payload["id"]] = payload
    # articles
    stock = _stock_map(loaded)
    items = {}
    table = loaded.get("item")
    if table:
        for row in table["rows"]:
            payload = _item_payload_from_row(row, vat_by_id, stock, families, units, ecotax)
            if not payload["id"] or not payload["caption"]:
                continue
            existing = dossier.item(payload["id"])
            if existing:
                existing.update(payload)
                items[payload["id"]] = existing
            else:
                dossier.data["items"].append(payload)
                items[payload["id"]] = payload
            supplier_id = _ident(row, "SupplierId")
            if supplier_id and dossier.partner(supplier_id):
                payload["suppliers"] = [{
                    "supplier_id": supplier_id,
                    "ref": _decode_text(_get(row, "SupplierItemReference")),
                    "price": payload["purchase_price"], "main": True,
                }]
    # documents et lignes
    for flow, doc_kind, line_kind in (
            ("sale", "saledocument", "saledocumentline"),
            ("purchase", "purchasedocument", "purchasedocumentline")):
        table = loaded.get(doc_kind)
        if not table:
            continue
        lines_by_doc = {}
        for row in (loaded.get(line_kind) or {}).get("rows", []):
            doc_ref = _ident(row, "DocumentId")
            if doc_ref:
                lines_by_doc.setdefault(doc_ref, []).append(row)
        for row in table["rows"]:
            ebp_id = _ident(row, "Id")
            if not ebp_id:
                continue
            if any(d.get("ebp_id") == ebp_id for d in dossier.documents):
                continue
            doc = _document_payload_from_row(row, flow, partners, vat_by_id, lookup)
            note = model.ebp_type_warning(flow, doc.get("ebp_document_type"))
            if note and note not in warnings:
                warnings.append(note)
            doc["source"] = "EBP"
            for line_row in lines_by_doc.get(ebp_id, []):
                doc["lines"].append(_line_payload_from_row(
                    line_row, vat_by_id, doc_discount=doc.get("discount_rate", 0)))
            if doc.get("shipping_ht") and not _text(_get(row, "ShippingVatId")) and doc["lines"]:
                # Le port suit en général le taux principal du document.
                rates = [model.parse_number(l.get("vat_rate")) for l in doc["lines"]
                         if model.parse_number(l.get("vat_rate")) > 0]
                if rates:
                    doc["shipping_vat_rate"] = max(rates)
            if not doc["partner_id"]:
                # document sans tiers : ne pas perdre la pièce, créer un tiers générique
                placeholder = f"EBP-{ebp_id[:8].upper()}"
                if not dossier.partner(placeholder):
                    dossier.data["partners"].append({
                        "id": placeholder, "kind": "customer" if flow == "sale" else "supplier",
                        "name": "Tiers importé EBP", "is_prospect": False, "active_state": 0,
                        "contacts": [], "delivery_addresses": [], "created": model.today().isoformat(),
                    })
                doc["partner_id"] = placeholder
                doc["partner_name"] = "Tiers importé EBP"
            dossier.data["documents"].append(doc)
            try:
                dossier.recalc(doc)
            except Exception as exc:
                warnings.append(f"Recalcul impossible pour {doc.get('number')}: {exc}")
            # les montants d'origine restent disponibles pour contrôle
            doc["imported_totals"] = {
                "amount_ht": _money(_get(row, "AmountVatExcluded")),
                "vat": _money(_get(row, "VatAmount")),
                "amount_ttc": _money(_get(row, "AmountVatIncluded")),
            }
            # Le dossier EBP fait foi : on conserve ses totaux d'origine pour
            # l'affichage et les états, tout en gardant les lignes recalculables.
            orig_ht = doc["imported_totals"]["amount_ht"]
            orig_vat = doc["imported_totals"]["vat"]
            orig_ttc = doc["imported_totals"]["amount_ttc"]
            if orig_ttc or orig_ht:
                totals = doc.get("totals") or {}
                totals.update({
                    "amount_ht": orig_ht, "vat": orig_vat, "amount_ttc": orig_ttc,
                    "net_to_pay": model.round2(orig_ttc - model.parse_number(doc.get("deposit_amount"))),
                    "subtotal": totals.get("subtotal", orig_ht),
                })
                doc["totals"] = totals
                doc["totals_source"] = "EBP"
    # échéances clients et fournisseurs
    for commitment_kind in ("salecommitment", "purchasecommitment"):
        table = loaded.get(commitment_kind)
        if not table:
            continue
        for row in table["rows"]:
            ebp_id = _ident(row, "Id")
            doc_id = _ident(row, "DocumentId")
            doc = next((d for d in dossier.documents if d.get("ebp_id") == doc_id), None)
            if not doc or any(c.get("ebp_id") == ebp_id for c in dossier.commitments):
                continue
            amount = _number(_get(row, "Amount"))
            remaining = _number(_get(row, "BalanceDue"), amount)
            if amount <= 0 and remaining <= 0:
                continue
            third = _ident(row, "ThirdId") or doc.get("partner_id", "")
            dossier.commitments.append({
                "id": model.uid("ECH"), "doc_id": doc["id"], "doc_number": doc.get("number", ""),
                "partner_id": third, "partner_name": (dossier.partner(third) or {}).get("name", doc.get("partner_name", "")),
                "date": doc.get("date", ""), "due_date": _iso_date(_get(row, "DueDate"), doc.get("date")),
                "amount": _money(amount), "paid": _money(amount - remaining),
                "remaining": _money(remaining), "kind": "customer" if doc.get("flow") == "sale" else "supplier",
                "payment_mode": doc.get("payment_mode", "Virement"), "ebp_id": ebp_id,
            })
    # règlements historiques (sans recalculer les soldes déjà repris)
    table = loaded.get("salesettlement")
    if table:
        for row in table["rows"]:
            ebp_id = _ident(row, "Id")
            if not ebp_id or any(s.get("ebp_id") == ebp_id for s in dossier.data["settlements"]):
                continue
            amount = _money(_get(row, "Amount"))
            if amount <= 0:
                continue
            third = _ident(row, "ThirdId")
            dossier.data["settlements"].append({
                "id": model.uid("REG"), "date": _iso_date(_get(row, "SettlementDate"), model.today()),
                "amount": amount, "mode": lookup.get("payment", {}).get(
                    _ident(row, "PaymentTypeId"), _decode_text(_get(row, "PaymentTypeCaption")) or "Virement"),
                "bank": "", "reference": _decode_text(_get(row, "Reference")),
                "partner_id": third, "allocations": [], "kind": "customer",
                "imported": True, "ebp_id": ebp_id,
            })
    # mouvements de stock (journal de lecture seule). On les range du plus
    # récent au plus ancien, comme le journal local, pour que le solde après
    # chaque mouvement reste calculable.
    table = loaded.get("stockmovement")
    if table:
        imported_movements = []
        for row in table["rows"]:
            ebp_id = _ident(row, "Id")
            if not ebp_id or any(m.get("ebp_id") == ebp_id for m in dossier.data["stock_movements"]):
                continue
            qty = _number(_get(row, "Quantity"))
            imported_movements.append({
                "id": model.uid("MVT"), "date": _iso_date(_get(row, "DocumentDate"), model.today()),
                "item_id": _ident(row, "ItemId"), "qty": qty,
                "type": "Entrée" if qty >= 0 else "Sortie",
                "document": _decode_text(_get(row, "DocumentNumber")) or "Mouvement EBP",
                "storehouse": _text(_get(row, "StorehouseId")) or "Dépôt principal",
                "unit_cost": _money(_get(row, "UnitCost")), "ebp_id": ebp_id,
                "source": "import",
            })
        imported_movements.sort(key=lambda movement: movement.get("date") or "")
        dossier.data["stock_movements"][0:0] = list(reversed(imported_movements))
    # exercice : si le dossier était vide, se caler sur l'année des pièces
    # importées, sinon le tableau de bord resterait vide.
    if not had_documents or replace:
        years = []
        for doc in dossier.documents:
            parsed = model.parse_date(doc.get("date"))
            if parsed:
                years.append(parsed.year)
        if years:
            exercise = max(years)
            dossier.settings["exercise_start"] = f"{exercise}-01-01"
            dossier.settings["exercise_end"] = f"{exercise}-12-31"
    # compteurs de numérotation : au moins ne pas réutiliser un numéro existant
    for doc in dossier.documents:
        number = str(doc.get("number") or "")
        m = re.search(r"(\d+)\s*$", number)
        if m:
            series = doc.get("series") or "XX"
            current = int(dossier.settings.setdefault("numbering", {}).get(series, 0) or 0)
            dossier.settings["numbering"][series] = max(current, int(m.group(1)))
    dossier._upgrade()
    dossier.log("Import EBP", f"{len(dossier.partners)} tiers, {len(dossier.items)} articles, "
                              f"{len(dossier.documents)} documents - {summary.get('source','')}",
                summary.get("source", ""))
    dossier.save()
    summary["counts"] = {
        "customers": len([p for p in dossier.partners if p.get("kind") == "customer"]),
        "suppliers": len([p for p in dossier.partners if p.get("kind") == "supplier"]),
        "items": len(dossier.items), "documents": len(dossier.documents),
        "lines": sum(len(d.get("lines", [])) for d in dossier.documents),
        "commitments": len([c for c in dossier.commitments if c.get("kind") == "customer"]),
        "purchase_commitments": len([c for c in dossier.commitments if c.get("kind") == "supplier"]),
        "settlements": len(dossier.data.get("settlements", [])),
        "stock_movements": len(dossier.data["stock_movements"]),
    }
    summary["loaded_tables"] = sorted(loaded.keys())
    if not loaded:
        warnings.append("Aucune table exploitable n'a été trouvée.")
    return summary


def import_file(dossier, path, options=None):
    options = options or {}
    analysis = options.get("analysis") or analyze(path)
    kind = options.get("kind") or analysis.get("kind")
    summary = {"source": os.path.abspath(path), "format": analysis.get("label", ""),
               "kind": kind, "counts": {}, "warnings": list(analysis.get("warnings", []))}
    if kind in ("ebp_text_backup", "ebp_table"):
        loaded, duplicates = _load_ebp_sources(path)
        if not loaded:
            raise ValueError("Aucune table EBP reconnue. Vérifiez que la sauvegarde est bien au format texte EBP.")
        result = _import_tables(dossier, loaded, replace=options.get("replace", False),
                                include_company=options.get("include_company", True))
        result["source"] = os.path.abspath(path)
        result["warnings"] = summary["warnings"] + result.get("warnings", [])
        if duplicates:
            result["warnings"].append("Tables en double ignorées : " + ", ".join(sorted(set(duplicates))))
        return result
    if kind == "ebp_list":
        return import_list_csv(dossier, path, kind=options.get("list_kind") or
                               analysis.get("details", {}).get("suggested"),
                               merge=options.get("merge", True))
    if kind == "portable_sqlite":
        return import_sqlite(dossier, path, replace=options.get("replace", False))
    if kind == "portable_backup":
        return import_backup_zip(dossier, path)
    if kind == "compta_json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict) or "partners" not in data:
            raise ValueError("Ce fichier n'est pas un dossier Gestion Plus.")
        dossier.data = data
        dossier._upgrade()
        dossier.save()
        return {"source": path, "format": "Dossier Gestion Plus", "kind": kind,
                "counts": {"partners": len(dossier.partners), "items": len(dossier.items),
                           "documents": len(dossier.documents)}, "warnings": []}
    if kind == "ebp_shortcut":
        raise ValueError("Un fichier .ebp est un raccourci de connexion, pas les données. "
                         "Importez la sauvegarde texte du dossier.")
    if kind == "ebp_physical_backup":
        raise ValueError("Un fichier .bak est une image physique SQL Server. "
                         "Dans EBP, choisissez « Sauvegarde en fichier texte » puis importez le dossier obtenu.")
    raise ValueError("Ce format n'est pas encore importable.")


# ---------------------------------------------------------------------------
# base portable SQLite, sauvegarde complète et paquet EBP
# ---------------------------------------------------------------------------
SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS Meta (Key TEXT PRIMARY KEY, Value TEXT);
CREATE TABLE IF NOT EXISTS DossierPayload (Id INTEGER PRIMARY KEY CHECK (Id = 1), Json TEXT NOT NULL, Sha256 TEXT);
CREATE TABLE IF NOT EXISTS CompanySettings (
    Id TEXT PRIMARY KEY, Name TEXT, LegalForm TEXT, Siret TEXT, Siren TEXT, VatNumber TEXT,
    NafId TEXT, CountryIsoCode TEXT, Address1 TEXT, Address2 TEXT, ZipCode TEXT, City TEXT,
    Phone TEXT, Email TEXT, Iban TEXT, Bic TEXT);
CREATE TABLE IF NOT EXISTS Customer (
    Id TEXT PRIMARY KEY, Name TEXT, ActiveState INTEGER, IsProspect INTEGER, Siren TEXT, Siret TEXT,
    IntraCommunityVatNumber TEXT, Email TEXT, Phone TEXT, Address1 TEXT, Address2 TEXT,
    ZipCode TEXT, City TEXT, CountryIsoCode TEXT, PriceListCategoryId TEXT, DiscountRate REAL,
    FinancialDiscountRate REAL, AllowedAmount REAL, SettlementModeId TEXT, DueDays INTEGER,
    Iban TEXT, Bic TEXT, SepaMandateRum TEXT, Account TEXT, SubsidiaryAccount TEXT);
CREATE TABLE IF NOT EXISTS Supplier (
    Id TEXT PRIMARY KEY, Name TEXT, ActiveState INTEGER, Siren TEXT, Siret TEXT,
    IntraCommunityVatNumber TEXT, Email TEXT, Phone TEXT, Address1 TEXT, Address2 TEXT,
    ZipCode TEXT, City TEXT, CountryIsoCode TEXT, DiscountRate REAL, FinancialDiscountRate REAL,
    SettlementModeId TEXT, DueDays INTEGER, Iban TEXT, Bic TEXT, Account TEXT, SubsidiaryAccount TEXT);
CREATE TABLE IF NOT EXISTS Item (
    Id TEXT PRIMARY KEY, Caption TEXT, ItemType INTEGER, FamilyId TEXT, SubFamilyId TEXT,
    UnitId TEXT, UneceCode TEXT, PurchasePrice REAL, SalePriceVatExcluded REAL, VatRate REAL,
    ManageStock INTEGER, AllowNegativeStock INTEGER, RealStock REAL, VirtualStock REAL,
    Pump REAL, ReorderLevel REAL, MinStock REAL, MaxStock REAL, BarCode TEXT, Ecotax REAL,
    Description TEXT);
CREATE TABLE IF NOT EXISTS StockItem (
    StorehouseId TEXT, ItemId TEXT, RealStock REAL, VirtualStock REAL, Pump REAL,
    MinStock REAL, MaxStock REAL, ReorderLevel REAL, PRIMARY KEY (StorehouseId, ItemId));
CREATE TABLE IF NOT EXISTS SaleDocument (
    Id TEXT PRIMARY KEY, EBPId TEXT, DocumentNumber TEXT, DocumentDate TEXT, DocumentType INTEGER,
    DocumentState INTEGER, ValidationState INTEGER, CustomerId TEXT, PartnerName TEXT,
    PaymentTypeId TEXT, AmountVatExcluded REAL, VatAmount REAL, AmountVatIncluded REAL,
    RemainingToDeliver REAL, Flow TEXT, OriginDocumentNumber TEXT, ValidatedAt TEXT);
CREATE TABLE IF NOT EXISTS SaleDocumentLine (
    Id TEXT PRIMARY KEY, DocumentId TEXT, LineOrder INTEGER, ItemId TEXT, Description TEXT,
    Quantity REAL, UnitId TEXT, PurchasePrice REAL, NetPriceVatExcluded REAL, DiscountRate REAL,
    VatRate REAL, NetAmountVatExcludedWithDiscount REAL);
CREATE TABLE IF NOT EXISTS SaleCommitment (
    Id TEXT PRIMARY KEY, EBPId TEXT, DocumentId TEXT, ThirdId TEXT, DueDate TEXT, Amount REAL,
    BalanceDue REAL, PaymentTypeId TEXT, Kind TEXT);
CREATE TABLE IF NOT EXISTS SaleSettlement (
    Id TEXT PRIMARY KEY, ThirdId TEXT, SettlementDate TEXT, PaymentTypeId TEXT, Amount REAL,
    Reference TEXT, BankId TEXT);
CREATE TABLE IF NOT EXISTS StockMovement (
    Id TEXT PRIMARY KEY, EBPId TEXT, ItemId TEXT, DocumentDate TEXT, Quantity REAL,
    MovementType INTEGER, StorehouseId TEXT, UnitCost REAL, DocumentNumber TEXT);
CREATE TABLE IF NOT EXISTS Vat (
    Id TEXT PRIMARY KEY, Rate REAL, Description TEXT, TerritorialityId TEXT);
"""


def _write_sqlite(dossier, path):
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    try:
        con.executescript(SQLITE_SCHEMA)
        payload = json.dumps(dossier.data, ensure_ascii=False)
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        con.executemany("INSERT INTO Meta(Key, Value) VALUES(?, ?)", [
            ("format", SQLITE_FORMAT), ("version", "1"), ("app", "Gestion Plus"),
            ("exported_at", dt.datetime.now().isoformat(timespec="seconds")),
            ("source_format", "comptaplus-dossier"),
        ])
        con.execute("INSERT INTO DossierPayload(Id, Json, Sha256) VALUES(1, ?, ?)", (payload, digest))
        c = dossier.company
        con.execute("INSERT INTO CompanySettings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            "company", c.get("name", ""), c.get("legal_form", ""), c.get("siret", ""),
            c.get("siren", ""), c.get("vat_number", ""), c.get("naf", ""), c.get("country", ""),
            c.get("address1", ""), c.get("address2", ""), c.get("zip", ""), c.get("city", ""),
            c.get("phone", ""), c.get("email", ""), c.get("iban", ""), c.get("bic", "")))
        for p in dossier.partners:
            values = (
                p.get("id", ""), p.get("name", ""), int(p.get("active_state", 0) or 0),
                int(bool(p.get("is_prospect"))), p.get("siren", ""), p.get("siret", ""),
                p.get("vat_number", ""), p.get("email", ""), p.get("phone", ""),
                p.get("address1", ""), p.get("address2", ""), p.get("zip", ""), p.get("city", ""),
                p.get("country", "FR"), p.get("price_list", ""), float(p.get("discount", 0) or 0),
                float(p.get("financial_discount", 0) or 0), float(p.get("allowed_amount", 0) or 0),
                p.get("settlement_mode", ""), int(p.get("due_days", 30) or 30),
                p.get("iban", ""), p.get("bic", ""), p.get("sepa_mandate", ""),
                p.get("account", ""), p.get("subsidiary", ""))
            if p.get("kind") == "supplier":
                con.execute("""INSERT OR REPLACE INTO Supplier VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                    values[0], values[1], values[2], values[4], values[5], values[6], values[7],
                    values[8], values[9], values[10], values[11], values[12], values[13],
                    values[15], values[16], values[18], values[19], values[20], values[21],
                    values[23], values[24]))
            else:
                con.execute("""INSERT OR REPLACE INTO Customer VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", values)
        for it in dossier.items:
            con.execute("""INSERT OR REPLACE INTO Item VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                it.get("id", ""), it.get("caption", ""), int(it.get("type", 0) or 0),
                it.get("family", ""), it.get("subfamily", ""), it.get("unit", ""),
                it.get("unece", ""), float(it.get("purchase_price", 0) or 0),
                float(it.get("sale_price_ht", 0) or 0), float(it.get("vat_rate", 20) or 0),
                int(bool(it.get("manage_stock"))), int(bool(it.get("allow_negative"))),
                float(it.get("real_stock", 0) or 0), float(it.get("virtual_stock", 0) or 0),
                float(it.get("pump", 0) or 0), float(it.get("reorder_level", 0) or 0),
                float(it.get("min_stock", 0) or 0), float(it.get("max_stock", 0) or 0),
                it.get("barcode", ""), float(it.get("ecotax", 0) or 0), it.get("description", "")))
            con.execute("""INSERT OR REPLACE INTO StockItem VALUES (?,?,?,?,?,?,?,?)""", (
                it.get("storehouse", "Dépôt principal"), it.get("id", ""),
                float(it.get("real_stock", 0) or 0), float(it.get("virtual_stock", 0) or 0),
                float(it.get("pump", 0) or 0), float(it.get("min_stock", 0) or 0),
                float(it.get("max_stock", 0) or 0), float(it.get("reorder_level", 0) or 0)))
        for d in dossier.documents:
            totals = d.get("totals") or {}
            con.execute("""INSERT OR REPLACE INTO SaleDocument VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                d.get("id", ""), d.get("ebp_id", ""), d.get("number", ""), d.get("date", ""),
                int(d.get("type", 0) or 0), int(d.get("state", 0) or 0),
                int(d.get("validation_state", 0) or 0), d.get("partner_id", ""),
                d.get("partner_name", ""), d.get("payment_mode", ""),
                float(totals.get("amount_ht", 0) or 0), float(totals.get("vat", 0) or 0),
                float(totals.get("amount_ttc", 0) or 0), float(d.get("remaining_to_deliver", 0) or 0),
                d.get("flow", ""), d.get("origin_number", ""), d.get("validated_at", "")))
            for idx, line in enumerate(d.get("lines", [])):
                con.execute("""INSERT OR REPLACE INTO SaleDocumentLine VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?)""", (
                    line.get("id", ""), d.get("id", ""), idx * 10, line.get("item_id", ""),
                    line.get("caption", ""), float(line.get("qty", 0) or 0), line.get("unit", ""),
                    float(line.get("pu", 0) or 0), float(line.get("pu", 0) or 0),
                    float(line.get("discount", 0) or 0), float(line.get("vat_rate", 0) or 0),
                    float(line.get("amount_ht", 0) or 0)))
        for c in dossier.commitments:
            con.execute("""INSERT OR REPLACE INTO SaleCommitment VALUES
                (?,?,?,?,?,?,?,?,?)""", (
                c.get("id", ""), c.get("ebp_id", ""), c.get("doc_id", ""), c.get("partner_id", ""),
                c.get("due_date", ""), float(c.get("amount", 0) or 0),
                float(c.get("remaining", 0) or 0), c.get("payment_mode", ""), c.get("kind", "")))
        for s in dossier.data.get("settlements", []):
            con.execute("""INSERT OR REPLACE INTO SaleSettlement VALUES
                (?,?,?,?,?,?,?)""", (
                s.get("id", ""), s.get("partner_id", ""), s.get("date", ""),
                s.get("mode", ""), float(s.get("amount", 0) or 0), s.get("reference", ""),
                s.get("bank", "")))
        for m in dossier.data.get("stock_movements", []):
            con.execute("""INSERT OR REPLACE INTO StockMovement VALUES
                (?,?,?,?,?,?,?,?,?)""", (
                m.get("id", ""), m.get("ebp_id", ""), m.get("item_id", ""), m.get("date", ""),
                float(m.get("qty", 0) or 0), int(1 if m.get("type") == "Entrée" else -1),
                m.get("storehouse", ""), float(m.get("unit_cost", 0) or 0), m.get("document", "")))
        for vat in dossier.settings.get("vat", {}).get("rates", []):
            con.execute("INSERT OR REPLACE INTO Vat VALUES (?,?,?,?)",
                        (f"rate-{vat}", float(vat), f"TVA {vat:g} %", "France"))
        con.commit()
    finally:
        con.close()
    return path


def export_sqlite(dossier, path):
    if not path.lower().endswith((".sqlite", ".db")):
        path += ".sqlite"
    _write_sqlite(dossier, path)
    dossier.log("Export base portable", path, path)
    dossier.save()
    return path


def import_sqlite(dossier, path, replace=False):
    if not _is_compta_sqlite(path):
        raise ValueError("Cette base SQLite n'est pas une base portable Gestion Plus.")
    con = sqlite3.connect(f"file:{urllib.parse.quote(os.path.abspath(path))}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT Json, Sha256 FROM DossierPayload WHERE Id=1").fetchone()
    finally:
        con.close()
    if not row:
        raise ValueError("La base ne contient pas de dossier Gestion Plus.")
    payload, expected = row
    if hashlib.sha256(payload.encode("utf-8")).hexdigest() != expected:
        raise ValueError("La base portable est altérée (empreinte différente).")
    data = json.loads(payload)
    if not isinstance(data, dict) or "partners" not in data:
        raise ValueError("Contenu de dossier invalide.")
    if replace:
        pass
    dossier.data = data
    dossier._upgrade()
    dossier.save()
    dossier.log("Import base portable", path, path)
    return {"source": os.path.abspath(path), "format": "Base portable SQLite", "kind": "portable_sqlite",
            "counts": {"partners": len(dossier.partners), "items": len(dossier.items),
                       "documents": len(dossier.documents)}, "warnings": []}


def _csv_text(value, ebp_style=False):
    if ebp_style:
        return value
    return value


def _ebp_encode_text(value):
    """Encode une chaîne comme EBP le fait dans une sauvegarde texte."""
    text = str(value or "")
    if text == "":
        return EMPTY_MARKER
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _ebp_date(value):
    d = model.parse_date(value)
    return d.strftime("%m/%d/%Y 00:00:00.000") if d else ""


def export_backup_zip(dossier, path):
    """Sauvegarde complète : dossier JSON, base SQLite et tables CSV EBP."""
    if not path.lower().endswith(".zip"):
        path += ".zip"
    full = dossier.data
    payload = json.dumps(full, ensure_ascii=False, indent=1)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    db_path = path + ".sqlite.tmp"
    try:
        _write_sqlite(dossier, db_path)
        manifest = {
            "format": BACKUP_FORMAT, "version": 1, "app": "Gestion Plus",
            "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            "dossier_sha256": digest,
            "counts": {"partners": len(dossier.partners), "items": len(dossier.items),
                       "documents": len(dossier.documents),
                       "attachments": len(dossier.attachment_files())},
        }
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.writestr("dossier.json", payload)
            archive.write(db_path, "comptaplus.sqlite")
            for name, header, rows in _ebp_table_exports(dossier):
                buffer = io.StringIO()
                writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n",
                                    quoting=csv.QUOTE_MINIMAL)
                writer.writerow(header)
                writer.writerows(rows)
                archive.writestr(name, buffer.getvalue())
            # Les pièces jointes des fiches tiers suivent la sauvegarde
            # complète, sous attachments/<code_tiers>/<fichier>.
            dossier.add_attachments_to_zip(archive)
    finally:
        try:
            os.remove(db_path)
        except OSError:
            pass
    dossier.log("Sauvegarde complète", path, path)
    dossier.save()
    return path


def import_backup_zip(dossier, path):
    with zipfile.ZipFile(path) as archive:
        try:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        except KeyError:
            raise ValueError(
                "Cette archive n'est pas une sauvegarde Gestion Plus. "
                "Si c'est une sauvegarde EBP complète (par exemple Oria Natura), "
                "elle contient $Config/backup.xml et $Data/*.bak : utilisez "
                "l'écran Compatibilité EBP, qui la restaure dans un nouveau dossier.")
        if manifest.get("format") != BACKUP_FORMAT:
            raise ValueError("Format de sauvegarde inconnu.")
        try:
            payload = archive.read("dossier.json").decode("utf-8")
        except KeyError:
            raise ValueError("Le dossier JSON manque dans la sauvegarde.")
        expected = manifest.get("dossier_sha256", "")
        if expected and hashlib.sha256(payload.encode("utf-8")).hexdigest() != expected:
            raise ValueError("La sauvegarde est altérée (empreinte différente).")
        data = json.loads(payload)
        if not isinstance(data, dict) or "partners" not in data:
            raise ValueError("Contenu de dossier invalide.")
        restored_attachments = dossier.import_attachments_from_zip(archive)
    dossier.data = data
    dossier._upgrade()
    dossier.save()
    dossier.log("Restauration sauvegarde complète", path, path)
    return {"source": os.path.abspath(path), "format": "Sauvegarde complète Gestion Plus",
            "kind": "portable_backup",
            "counts": {"partners": len(dossier.partners), "items": len(dossier.items),
                       "documents": len(dossier.documents),
                       "attachments": restored_attachments}, "warnings": []}


def _ebp_table_exports(dossier):
    """Génère des CSV aux noms de colonnes EBP, utilisables par un outil tiers."""
    customer_header = ["Id", "Name", "ActiveState", "IsCustomerAccount", "Siren", "Nic",
                       "IntracommunityVATNumber", "MainInvoicingAddress_Address1",
                       "MainInvoicingAddress_ZipCode", "MainInvoicingAddress_City",
                       "MainInvoicingAddress_CountryIsoCode", "MainInvoicingContact_Email",
                       "MainInvoicingContact_Phone", "DiscountRate", "FinancialDiscountRate",
                       "AllowedAmount", "SettlementModeId", "Accounts_Account"]
    rows = []
    for p in dossier.partners:
        if p.get("kind") != "customer":
            continue
        siret = str(p.get("siret") or "")
        rows.append([_ebp_encode_text(p.get("id")), _ebp_encode_text(p.get("name")),
                     int(p.get("active_state", 0) or 0), "False" if p.get("is_prospect") else "True",
                     _ebp_encode_text(siret[:9]), _ebp_encode_text(siret[9:]),
                     _ebp_encode_text(p.get("vat_number", "")),
                     _ebp_encode_text(p.get("address1", "")), _ebp_encode_text(p.get("zip", "")),
                     _ebp_encode_text(p.get("city", "")), _ebp_encode_text(p.get("country", "FR")),
                     _ebp_encode_text(p.get("email", "")), _ebp_encode_text(p.get("phone", "")),
                     f"{float(p.get('discount', 0) or 0):.8f}",
                     f"{float(p.get('financial_discount', 0) or 0):.8f}",
                     f"{float(p.get('allowed_amount', 0) or 0):.8f}",
                     _ebp_encode_text(p.get("settlement_mode", "")),
                     _ebp_encode_text(p.get("account", ""))])
    yield "Customer.csv", customer_header, rows
    supplier_header = ["Id", "Name", "ActiveState", "Siren", "Nic",
                       "IntracommunityVATNumber", "MainInvoicingAddress_Address1",
                       "MainInvoicingAddress_ZipCode", "MainInvoicingAddress_City",
                       "MainInvoicingAddress_CountryIsoCode", "MainInvoicingContact_Email",
                       "MainInvoicingContact_Phone", "DiscountRate", "FinancialDiscountRate",
                       "SettlementModeId", "Accounts_Account"]
    rows = []
    for p in dossier.partners:
        if p.get("kind") != "supplier":
            continue
        siret = str(p.get("siret") or "")
        rows.append([_ebp_encode_text(p.get("id")), _ebp_encode_text(p.get("name")),
                     int(p.get("active_state", 0) or 0), _ebp_encode_text(siret[:9]),
                     _ebp_encode_text(siret[9:]), _ebp_encode_text(p.get("vat_number", "")),
                     _ebp_encode_text(p.get("address1", "")), _ebp_encode_text(p.get("zip", "")),
                     _ebp_encode_text(p.get("city", "")), _ebp_encode_text(p.get("country", "FR")),
                     _ebp_encode_text(p.get("email", "")), _ebp_encode_text(p.get("phone", "")),
                     f"{float(p.get('discount', 0) or 0):.8f}",
                     f"{float(p.get('financial_discount', 0) or 0):.8f}",
                     _ebp_encode_text(p.get("settlement_mode", "")),
                     _ebp_encode_text(p.get("account", ""))])
    yield "Supplier.csv", supplier_header, rows
    item_header = ["Id", "Caption", "ItemType", "FamilyId", "SubFamilyId", "UnitId",
                   "PurchasePrice", "SalePriceVatExcluded", "VatId", "ManageStock",
                   "AllowNegativeStock", "BarCode", "EcotaxId", "NumberOfItemByPackage",
                   "Weight", "Volume", "StockDestination"]
    rows = []
    for it in dossier.items:
        rows.append([_ebp_encode_text(it.get("id")), _ebp_encode_text(it.get("caption")),
                     int(it.get("type", 0) or 0), _ebp_encode_text(it.get("family", "")),
                     _ebp_encode_text(it.get("subfamily", "")),
                     _ebp_encode_text(it.get("unit", "")),
                     f"{float(it.get('purchase_price', 0) or 0):.8f}",
                     f"{float(it.get('sale_price_ht', 0) or 0):.8f}",
                     _ebp_encode_text(str(it.get("vat_rate", 20))),
                     "True" if it.get("manage_stock") else "False",
                     "True" if it.get("allow_negative") else "False",
                     _ebp_encode_text(it.get("barcode", "")), "",
                     f"{float(it.get('packaging', 1) or 1):.8f}",
                     f"{float(it.get('weight', 0) or 0):.8f}",
                     f"{float(it.get('volume', 0) or 0):.8f}",
                     _ebp_encode_text(it.get("stock_destination", ""))])
    yield "Item.csv", item_header, rows
    doc_header = ["Id", "DocumentNumber", "DocumentType", "DocumentState", "ValidationState",
                  "CustomerId", "SupplierId", "DocumentDate", "DiscountRate",
                  "FinancialDiscountRate", "ShippingAmountVatExcluded",
                  "EcotaxAmountVatExcluded", "AmountVatExcluded", "VatAmount",
                  "AmountVatIncluded", "PreviousDepositAmount", "PaymentTypeId"]
    rows = []
    for d in dossier.documents:
        totals = d.get("totals") or {}
        flow = d.get("flow") or ("purchase" if int(d.get("type", 0) or 0) >= 20 else "sale")
        raw_type = d.get("ebp_document_type")
        # Une pièce importée garde son byte d'origine (y compris un sous-type
        # sans équivalent local) tant que son type interne n'a pas été changé.
        if raw_type is not None and d.get("imported") and int(d.get("type", 0) or 0) == model.internal_document_type(flow, raw_type):
            out_type = int(raw_type)
        else:
            out_type = model.ebp_document_type(flow, d.get("type", 0))
        rows.append([d.get("ebp_id") or d.get("id"), _ebp_encode_text(d.get("number", "")),
                     out_type,
                     int(d.get("state", 0) or 0),
                     "3" if d.get("sealed") else "0",
                     _ebp_encode_text(d.get("partner_id", "")) if d.get("flow") == "sale" else "",
                     _ebp_encode_text(d.get("partner_id", "")) if d.get("flow") == "purchase" else "",
                     _ebp_date(d.get("date")),
                     f"{float(d.get('discount_rate', 0) or 0):.8f}",
                     f"{float(d.get('financial_discount_rate', 0) or 0):.8f}",
                     f"{float(d.get('shipping_ht', 0) or 0):.8f}",
                     f"{float(d.get('ecotax_ht', 0) or 0):.8f}",
                     f"{float(totals.get('amount_ht', 0) or 0):.8f}",
                     f"{float(totals.get('vat', 0) or 0):.8f}",
                     f"{float(totals.get('amount_ttc', 0) or 0):.8f}",
                     f"{float(d.get('deposit_amount', 0) or 0):.8f}", ""])
    yield "SaleDocument.csv", doc_header, rows


def export_ebp_package(dossier, path):
    if not path.lower().endswith(".zip"):
        path += ".zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        manifest = {"format": "comptaplus-ebp-package", "version": 1,
                    "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                    "note": "CSV de compatibilité (séparateur ;). Ce paquet est lisible par Gestion Plus; "
                            "une restauration directe dans EBP dépend de la version et des tables."}
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for name, header, rows in _ebp_table_exports(dossier):
            buffer = io.StringIO()
            writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
            writer.writerow(header)
            writer.writerows(rows)
            archive.writestr(name, buffer.getvalue())
    dossier.log("Export paquet EBP", path, path)
    dossier.save()
    return path
