# -*- coding: utf-8 -*-
"""Lecture locale des factures fournisseurs (portail des dépenses).

Le portail accepte trois familles de pièces :

* **Factur-X / XML EN 16931** : lecture exacte du vendeur, du numéro, des
  dates, des montants, de la TVA, du port et des lignes ;
* **PDF texte** : extraction des flux de texte (FlateDecode compris) puis
  reconnaissance des mêmes rubriques par les libellés français courants ;
* **images** (JPEG, PNG, TIFF) : aucune reconnaissance optique n'est embarquée
  dans cette version ; la pièce est conservée et signalée comme à saisir.

Aucune donnée n'est envoyée à un service externe. Les heuristiques sont
volontairement prudentes : chaque valeur incertaine est signalée dans
``warnings`` et la confiance est affichée à l'écran. Le module ne modifie
jamais le dossier : il rend un dictionnaire que l'interface applique.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
import zlib

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif"}
TEXT_EXTENSIONS = {".txt", ".csv"}

# Un montant français : 1 234,56 / 1234.56 / 12,5 / 1.234,56.
_AMOUNT = (r"(?:\d{1,3}(?:[ \u00a0\u202f.]\d{3})+(?:,\d{1,4})?"
           r"|\d+(?:[.,]\d{1,4})?)")
_AMOUNT_RE = re.compile(_AMOUNT)
_DATE_RE = re.compile(r"\b(\d{2})[./-](\d{2})[./-](\d{4})\b")
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_SIRET_RE = re.compile(r"\b(\d{3})[ .]?(\d{3})[ .]?(\d{3})[ .]?(\d{5})\b")
_VAT_RE = re.compile(
    r"\b(FR|BE|LU|DE|IT|ES|NL|PT)\s?((?=[0-9A-Z]*[0-9])[0-9A-Z]{2,12})\b", re.I)
_INVOICE_RE = re.compile(
    r"(?:facture|invoice|note\s+de\s+d[ée]bit)\s*"
    r"(?:n[°o]\s*|num[ée]ro\s*|n[o.]?\s*|[:#-]\s*)?"
    r"([A-Z0-9][A-Z0-9._/-]{2,24})", re.I)
_NUMBER_RE = re.compile(
    r"(?:n[°o]|num[ée]ro)\s*[:#-]?\s*([A-Z0-9][A-Z0-9._/-]{2,24})", re.I)
_STOP_WORDS = {
    "facture", "factures", "fournisseur", "fournisseurs", "client", "clients",
    "commande", "commande", "date", "du", "de", "des", "le", "la", "les", "no",
    "numero", "num", "ttc", "ht", "tva", "total", "net", "page", "original",
    "duplicata", "proforma", "avoir", "echeance", "reglement", "paiement",
}


# ---------------------------------------------------------------------------
# petits utilitaires
# ---------------------------------------------------------------------------
def _text(value):
    return "" if value is None else str(value).strip()


def _digits(value):
    return re.sub(r"\D", "", _text(value))


def normalise(value):
    """Minuscules sans accents ni ponctuation, pour comparer des libellés."""
    value = unicodedata.normalize("NFKD", _text(value))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower()
    value = re.sub(r"&[a-z]+;", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _parse_amount(raw):
    """Convertit un montant français ou anglo-saxon en nombre."""
    raw = _text(raw).replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
    if not raw:
        return None
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".")
    elif raw.count(".") > 1:
        raw = raw.replace(".", "")
    elif "." in raw:
        # En français le point sépare les milliers : 1.234,56 a déjà été
        # traité ; un seul point suivi de trois chiffres est un millier.
        left, right = raw.rsplit(".", 1)
        if len(right) == 3 and left.isdigit():
            raw = left + right
    try:
        return float(raw)
    except ValueError:
        return None


def _amounts(line, keep_percent=False):
    out = []
    for match in _AMOUNT_RE.finditer(_text(line)):
        after = line[match.end():match.end() + 1]
        if after == "%" and not keep_percent:
            continue
        value = _parse_amount(match.group(0))
        if value is not None:
            out.append(value)
    return out


def _last_amount(line):
    values = _amounts(line)
    return values[-1] if values else None


def _iso_date(value):
    value = _text(value)
    if not value:
        return ""
    french = re.fullmatch(r"(\d{2})[./-](\d{2})[./-](\d{4})", value)
    if french:
        return f"{french.group(3)}-{french.group(2)}-{french.group(1)}"
    if re.fullmatch(r"\d{8}", value):
        value = value[:4] + "-" + value[4:6] + "-" + value[6:8]
    elif re.fullmatch(r"\d{14}", value):
        value = value[:4] + "-" + value[4:6] + "-" + value[6:8]
    try:
        return dt.date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        return ""


def _fr_date(value):
    """Date ISO -> JJ/MM/AAAA (pour les messages)."""
    iso = _iso_date(value)
    if not iso:
        return _text(value)
    year, month, day = iso.split("-")
    return f"{day}/{month}/{year}"


def _find_date(text, labels):
    for label in labels:
        for match in re.finditer(label, text, re.I):
            window = text[match.end():match.end() + 80]
            found = _DATE_RE.search(window) or _ISO_DATE_RE.search(window)
            if found:
                return _iso_date(found.group(0))
    return ""


def _find_total(lines, labels):
    # Les totaux sont en bas de la pièce ; un en-tête de tableau porte souvent
    # « Désignation … Total HT » sans montant. On lit donc de bas en haut.
    for label in labels:
        for index in range(len(lines) - 1, -1, -1):
            line = lines[index]
            if not re.search(label, line, re.I):
                continue
            if re.search(r"d[ée]signation|description|quantit[ée]|prix unitaire", line, re.I):
                continue
            value = _last_amount(line)
            if value is not None:
                return value
            # Le montant est parfois seul sur la ligne suivante.
            if index + 1 < len(lines):
                value = _last_amount(lines[index + 1])
                if value is not None:
                    return value
    return None


def _empty(source="", kind="Inconnu"):
    return {
        "source": _text(source), "kind": kind, "supplier_name": "",
        "supplier_siren": "", "supplier_siret": "", "supplier_vat": "",
        "invoice_number": "", "date": "", "due_date": "",
        "amount_ht": None, "vat_amount": None, "amount_ttc": None,
        "shipping_ht": 0.0, "lines": [], "warnings": [], "confidence": 0.1,
        "text": "",
    }


# ---------------------------------------------------------------------------
# XML Factur-X / EN 16931
# ---------------------------------------------------------------------------
def _local(tag):
    return str(tag).rsplit("}", 1)[-1].lower()


def _first(node, *names):
    if node is None:
        return None
    wanted = {name.lower() for name in names}
    for element in node.iter():
        if _local(element.tag) in wanted:
            return element
    return None


def _all(node, *names):
    if node is None:
        return []
    wanted = {name.lower() for name in names}
    return [element for element in node.iter() if _local(element.tag) in wanted]


def _element_text(node, *names):
    element = _first(node, *names)
    return _text(element.text) if element is not None else ""


def _xml_extract(path):
    result = _empty(path, "Factur-X")
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
        root = ET.fromstring(raw)
    except (OSError, ET.ParseError) as exc:
        result["warnings"].append(f"XML illisible : {exc}")
        result["confidence"] = 0.05
        return result

    exchanged = _first(root, "exchangeddocument")
    if exchanged is None:
        result["warnings"].append(
            "Ce fichier XML n'est pas une facture Factur-X reconnue.")
        result["confidence"] = 0.1
        return result

    result["invoice_number"] = _element_text(exchanged, "id")
    issue = _first(exchanged, "issuedatetime")
    result["date"] = _iso_date(_element_text(issue, "datetimestring"))
    if not result["date"]:
        result["date"] = _iso_date(_element_text(exchanged, "issuedate"))

    seller = _first(root, "sellertradeparty")
    if seller is not None:
        result["supplier_name"] = (_element_text(seller, "name")
                                   or _element_text(seller, "tradingbusinessname"))
        legal = _first(seller, "specifiedlegalorganization")
        identifiers = []
        if legal is not None:
            identifiers += [_digits(el.text) for el in _all(legal, "id")]
        identifiers += [_digits(el.text) for el in _all(seller, "id")]
        for value in identifiers:
            if len(value) == 14 and not result["supplier_siret"]:
                result["supplier_siret"] = value
            elif len(value) == 9 and not result["supplier_siren"]:
                result["supplier_siren"] = value
        if result["supplier_siret"] and not result["supplier_siren"]:
            result["supplier_siren"] = result["supplier_siret"][:9]
        address = _first(seller, "postaltradeaddress")
        if address is not None and not result["supplier_name"]:
            result["supplier_name"] = _element_text(address, "lineone")
        vat = _first(seller, "specifiedtaxregistration")
        if vat is not None:
            result["supplier_vat"] = _element_text(vat, "id")

    settlement = _first(root, "applicableheadertradesettlement")
    if settlement is not None:
        due = _first(settlement, "duedatedatetime") or _first(settlement, "duedatetime")
        result["due_date"] = _iso_date(_element_text(due, "datetimestring"))

    summation = _first(root, "specifiedtradesettlementheadermonetarysummation")
    if summation is not None:
        result["amount_ht"] = _parse_amount(_element_text(summation, "taxbasistotalamount"))
        if result["amount_ht"] is None:
            result["amount_ht"] = _parse_amount(_element_text(summation, "linetotalamount"))
        taxes = [_parse_amount(el.text) for el in _all(summation, "taxtotalamount")]
        taxes = [value for value in taxes if value is not None]
        result["vat_amount"] = round(sum(taxes), 4) if taxes else None
        result["amount_ttc"] = _parse_amount(_element_text(summation, "grandtotalamount"))
        if result["amount_ttc"] is None:
            result["amount_ttc"] = _parse_amount(_element_text(summation, "duepayableamount"))
        charge = _parse_amount(_element_text(summation, "chargetotalamount"))
        if charge:
            result["shipping_ht"] = round(charge, 4)

    lines = []
    for item in _all(root, "supplychaintradelineitem"):
        product = _first(item, "specifiedtradeproduct")
        description = (_element_text(product, "name")
                       or _element_text(product, "description"))
        reference = (_element_text(product, "sellerassignedid")
                     or _element_text(product, "globalid"))
        agreement = _first(item, "specifiedtradeagreement")
        net_price = _first(agreement, "netpricetradeprice")
        unit_price = _parse_amount(_element_text(net_price, "chargeamount"))
        delivery = _first(item, "specifiedlinetradedelivery")
        quantity_el = _first(delivery, "billedquantity")
        quantity = _parse_amount(_text(quantity_el.text) if quantity_el is not None else "")
        unit = _text(quantity_el.attrib.get("unitCode")) if quantity_el is not None else ""
        vat_el = _first(item, "rateapplicablepercent")
        vat_rate = _parse_amount(_text(vat_el.text)) if vat_el is not None else None
        line_sum = _first(item, "specifiedtradesettlementlinemonetarysummation")
        amount = _parse_amount(_element_text(line_sum, "linetotalamount"))
        if amount is None and quantity is not None and unit_price is not None:
            amount = round(quantity * unit_price, 4)
        if not description and not reference and amount is None:
            continue
        lines.append({
            "description": description or reference,
            "reference": reference,
            "qty": quantity if quantity is not None else 1.0,
            "pu_ht": unit_price if unit_price is not None else (
                round(amount / quantity, 6) if amount is not None and quantity else None),
            "vat_rate": vat_rate,
            "amount_ht": amount,
            "unit": unit,
        })
    result["lines"] = lines

    # Une ligne « Port » ou « Livraison » est replacée dans le champ port pour
    # ne pas être comptée deux fois par le calcul de la pièce. La ligne est
    # prioritaire sur le total de frais de l'en-tête, qui peut englober
    # d'autres frais.
    shipping = result["shipping_ht"]
    port_line = None
    kept = []
    for line in lines:
        caption = normalise(line.get("description"))
        if (line.get("amount_ht") is not None
                and any(word in caption for word in
                        ("port", "frais de livraison", "frais de port",
                         "transport"))):
            port_line = round(line["amount_ht"], 4)
            continue
        kept.append(line)
    if port_line is not None:
        shipping = port_line
    result["lines"] = kept
    result["shipping_ht"] = round(shipping, 4)

    result["confidence"] = 0.95
    if not result["invoice_number"]:
        result["warnings"].append("Numéro de facture absent du XML.")
        result["confidence"] -= 0.1
    if not result["date"]:
        result["warnings"].append("Date de facture absente du XML.")
        result["confidence"] -= 0.1
    if result["amount_ht"] is None and result["amount_ttc"] is None:
        result["warnings"].append("Aucun montant total dans le XML.")
        result["confidence"] -= 0.2
    result["confidence"] = max(0.05, round(result["confidence"], 2))
    _check_totals(result)
    return result


# ---------------------------------------------------------------------------
# PDF : lecture des flux de texte
# ---------------------------------------------------------------------------
_PDF_ESCAPES = {
    b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f",
    b"(": b"(", b")": b")", b"\\": b"\\",
}


def _decode_pdf_string(raw):
    out = bytearray()
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == 0x5C and index + 1 < len(raw):
            following = raw[index + 1]
            if following in _PDF_ESCAPES:
                out += _PDF_ESCAPES[following]
                index += 2
                continue
            if 0x30 <= following <= 0x37:
                octal = bytearray()
                index += 1
                while index < len(raw) and len(octal) < 3 and 0x30 <= raw[index] <= 0x37:
                    octal.append(raw[index])
                    index += 1
                try:
                    out.append(int(octal.decode("ascii"), 8) & 0xFF)
                except ValueError:
                    pass
                continue
            if following in (0x0A, 0x0D):
                index += 2
                continue
            out.append(following)
            index += 2
            continue
        out.append(char)
        index += 1
    return out.decode("cp1252", "replace")


def _pdf_streams(data):
    for match in re.finditer(rb"(\d+\s+\d+\s+obj)(.*?)endobj", data, re.S):
        body = match.group(2)
        marker = body.find(b"stream")
        if marker < 0:
            continue
        header = body[:marker]
        content = body[marker + 6:]
        if content.startswith(b"\r\n"):
            content = content[2:]
        elif content[:1] in (b"\n", b"\r"):
            content = content[1:]
        end = content.rfind(b"endstream")
        if end < 0:
            continue
        content = content[:end].rstrip(b"\r\n")
        if b"FlateDecode" in header:
            try:
                content = zlib.decompress(content)
            except zlib.error:
                try:
                    content = zlib.decompressobj().decompress(content)
                except zlib.error:
                    continue
        yield content


def _pdf_text(data):
    pieces = []
    token_re = re.compile(
        rb"\((?:[^()\\]|\\.)*\)\s*Tj"
        rb"|\[(?:[^\[\]\\]|\\.)*\]\s*TJ"
        rb"|ET|Td|TD|T\*", re.S)
    for stream in _pdf_streams(data):
        if b"BT" not in stream:
            continue
        for match in token_re.finditer(stream):
            token = match.group(0)
            if token.startswith(b"ET"):
                pieces.append("\n")
            elif token.startswith(b"T"):
                pieces.append(" ")
            elif token.endswith(b"Tj"):
                start = token.find(b"(")
                end = token.rfind(b")")
                if 0 <= start < end:
                    pieces.append(_decode_pdf_string(token[start + 1:end]))
            elif token.endswith(b"TJ"):
                inner = token[token.find(b"[") + 1:token.rfind(b"]")]
                for part in re.finditer(rb"\((?:[^()\\]|\\.)*\)|(-?\d+(?:\.\d+)?)", inner):
                    value = part.group(0)
                    if value.startswith(b"("):
                        pieces.append(_decode_pdf_string(value[1:-1]))
                    else:
                        try:
                            if float(value) < -120:
                                pieces.append(" ")
                        except ValueError:
                            pass
                pieces.append(" ")
    return "".join(pieces)


def _extract_pdf(path):
    result = _empty(path, "PDF texte")
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        result["warnings"].append(f"PDF illisible : {exc}")
        return result
    text = _pdf_text(data)
    if not normalise(text):
        result["warnings"].append(
            "PDF sans texte exploitable (facture scannée ou image) : "
            "la saisie reste à faire, ou déposez le Factur-X XML.")
        result["kind"] = "PDF image"
        result["confidence"] = 0.1
        return result
    result["text"] = text
    parsed = _parse_invoice_text(text)
    result.update(parsed)
    result["kind"] = "PDF texte"
    _check_totals(result)
    return result


# ---------------------------------------------------------------------------
# texte (PDF, TXT, CSV)
# ---------------------------------------------------------------------------
def _clean_lines(text):
    lines = []
    for line in re.split(r"[\r\n]+", _text(text)):
        line = line.replace("\u00a0", " ").replace("\u202f", " ")
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            lines.append(line)
    return lines


def _looks_like_supplier_name(line):
    value = _text(line)
    if not 3 <= len(value) <= 70:
        return False
    if "@" in value or "www." in value.lower():
        return False
    if re.search(r"\d{4,}", value):
        return False
    if _amounts(value):
        return False
    low = normalise(value)
    if not low or low in _STOP_WORDS:
        return False
    if any(low.startswith(word) for word in (
            "facture", "date", "client", "commande", "livraison", "bon de",
            "tva", "total", "siret", "siren", "rcs", "iban", "bic", "tel",
            "telephone", "mail", "adresse", "page", "echeance", "reglement")):
        return False
    if re.search(r"\b(rue|avenue|boulevard|impasse|chemin|route|cedex|bp)\b", low):
        return False
    letters = len(re.findall(r"[A-Za-zÀ-ÿ]", value))
    return letters >= 3


def _extract_table_lines(lines):
    """Reconnaît un tableau Désignation / Qté / P.U. / Total simple."""
    start = None
    for index, line in enumerate(lines):
        low = normalise(line)
        has_description = any(word in low for word in
                              ("designation", "description", "libelle", "article"))
        has_quantity = any(word in low for word in ("qte", "quantite", "qt"))
        has_price = any(word in low for word in ("p u", "prix unitaire", "pu ht", "prix"))
        has_total = ("total" in low or "montant" in low)
        if has_description and has_quantity and (has_price or has_total):
            start = index + 1
            break
    if start is None:
        return []
    row_re = re.compile(
        r"^(?P<desc>.{3,90}?)\s+"
        r"(?P<qty>\d+(?:[.,]\d{1,3})?)\s+"
        r"(?P<pu>" + _AMOUNT + r")\s+"
        r"(?P<total>" + _AMOUNT + r")\s*$")
    found = []
    for line in lines[start:start + 40]:
        low = normalise(line)
        if low.startswith(("total", "sous total", "net a payer", "tva")):
            break
        match = row_re.match(line)
        if not match:
            continue
        qty = _parse_amount(match.group("qty"))
        pu = _parse_amount(match.group("pu"))
        total = _parse_amount(match.group("total"))
        if qty is None or pu is None or total is None:
            continue
        if abs(qty * pu - total) > max(0.08, abs(total) * 0.02):
            # Une remise ou un taux intercalé peut expliquer l'écart ; on ne
            # garde pas une ligne douteuse.
            continue
        found.append({
            "description": match.group("desc").strip(),
            "reference": "", "qty": qty, "pu_ht": pu,
            "vat_rate": None, "amount_ht": total, "unit": "",
        })
    return found


def _parse_invoice_text(text):
    lines = _clean_lines(text)
    joined = "\n".join(lines)
    data = {
        "supplier_name": "", "supplier_siren": "", "supplier_siret": "",
        "supplier_vat": "", "invoice_number": "", "date": "", "due_date": "",
        "amount_ht": None, "vat_amount": None, "amount_ttc": None,
        "shipping_ht": 0.0, "lines": [], "warnings": [], "confidence": 0.3,
    }
    siret = _SIRET_RE.search(joined.replace("\n", " "))
    if siret:
        data["supplier_siret"] = "".join(siret.groups())
        data["supplier_siren"] = data["supplier_siret"][:9]
    vat = _VAT_RE.search(joined)
    if vat:
        data["supplier_vat"] = (vat.group(1) + vat.group(2)).upper()

    for match in _INVOICE_RE.finditer(joined):
        candidate = match.group(1).strip(" .,;:-")
        if normalise(candidate) in _STOP_WORDS:
            continue
        if not re.search(r"\d", candidate):
            continue
        data["invoice_number"] = candidate
        break
    if not data["invoice_number"]:
        for match in _NUMBER_RE.finditer(joined):
            candidate = match.group(1).strip(" .,;:-")
            if (normalise(candidate) not in _STOP_WORDS
                    and re.search(r"\d", candidate)):
                data["invoice_number"] = candidate
                break

    data["date"] = _find_date(joined, (
        r"date\s+(?:de\s+)?facture", r"facture\s+du", r"date\s+d\s*[ée]mission",
        r"^date", r"invoice\s+date"))
    if not data["date"]:
        first = _DATE_RE.search(joined) or _ISO_DATE_RE.search(joined)
        data["date"] = _iso_date(first.group(0)) if first else ""
    data["due_date"] = _find_date(joined, (
        r"[ée]ch[ée]ance", r"date\s+d\s*[ée]ch[ée]ance", r"due\s+date",
        r"payable\s+avant", r"date\s+de\s+r[èe]glement"))

    data["amount_ht"] = _find_total(lines, (
        r"total\s+ht", r"montant\s+ht", r"total\s+hors\s+taxes?",
        r"base\s+ht", r"sous[- ]total\s+ht"))
    data["vat_amount"] = _find_total(lines, (
        r"total\s+tva", r"montant\s+tva", r"tva\s+due", r"total\s+taxe"))
    data["amount_ttc"] = _find_total(lines, (
        r"total\s+ttc", r"net\s+[àa]\s+payer", r"montant\s+ttc",
        r"total\s+g[ée]n[ée]ral", r"total\s+facture"))

    shipping_line = None
    for line in lines:
        low = normalise(line)
        if any(word in low for word in
               ("frais de port", "port ht", "frais de livraison", "transport")):
            value = _last_amount(line)
            if value is not None:
                shipping_line = value
                break
    if shipping_line:
        data["shipping_ht"] = round(shipping_line, 4)

    if data["amount_ttc"] is not None and data["amount_ht"] is None:
        if data["vat_amount"] is not None:
            data["amount_ht"] = round(data["amount_ttc"] - data["vat_amount"], 4)
    if data["amount_ht"] is not None and data["vat_amount"] is None \
            and data["amount_ttc"] is not None:
        data["vat_amount"] = round(data["amount_ttc"] - data["amount_ht"], 4)
    if data["amount_ttc"] is None and data["amount_ht"] is not None:
        data["amount_ttc"] = round(
            data["amount_ht"] + (data["vat_amount"] or 0.0), 4)

    for line in lines[:10]:
        if _looks_like_supplier_name(line):
            data["supplier_name"] = line
            break
    if not data["supplier_name"]:
        for index, line in enumerate(lines[:10]):
            if normalise(line).startswith("facture") and index:
                previous = lines[index - 1]
                if _looks_like_supplier_name(previous):
                    data["supplier_name"] = previous
                    break

    data["lines"] = _extract_table_lines(lines)
    if not data["lines"] and data["amount_ht"] is not None:
        data["warnings"].append(
            "Lignes non reconnues dans le PDF : une ligne de synthèse sera "
            "proposée, à détailler si nécessaire.")
    score = 0.25
    if data["supplier_name"]:
        score += 0.1
    if data["supplier_siret"] or data["supplier_vat"]:
        score += 0.1
    if data["invoice_number"]:
        score += 0.15
    if data["date"]:
        score += 0.1
    if data["amount_ht"] is not None:
        score += 0.15
    if data["lines"]:
        score += 0.15
    data["confidence"] = round(min(score, 0.9), 2)
    return data


# ---------------------------------------------------------------------------
# contrôles de cohérence et API
# ---------------------------------------------------------------------------
def _check_totals(result):
    lines_total = sum(line.get("amount_ht") or 0.0 for line in result.get("lines") or [])
    shipping = result.get("shipping_ht") or 0.0
    ht = result.get("amount_ht")
    ttc = result.get("amount_ttc")
    vat = result.get("vat_amount")
    if ht is not None and lines_total and shipping:
        expected = lines_total + shipping
        if abs(expected - ht) > max(0.05, abs(ht) * 0.005):
            result["warnings"].append(
                f"La somme des lignes et du port ({expected:.2f}) diffère du "
                f"HT lu ({ht:.2f}) : vérifier remises et frais.")
    if ht is not None and ttc is not None and vat is not None:
        if abs((ht + vat) - ttc) > max(0.05, abs(ttc) * 0.005):
            result["warnings"].append(
                f"HT + TVA ({ht + vat:.2f}) diffère du TTC lu ({ttc:.2f}).")
    if ht is not None and ht < 0:
        result["warnings"].append("Le HT lu est négatif : vérifier s'il s'agit d'un avoir.")


def extract(path):
    """Lit une pièce fournisseur et rend les champs reconnus.

    Le dictionnaire rendu contient toujours les mêmes clés ; les valeurs non
    reconnues valent ``None`` ou une chaîne vide et sont expliquées dans
    ``warnings``. Aucune exception n'est levée pour un fichier illisible.
    """
    path = _text(path)
    if not path or not os.path.isfile(path):
        result = _empty(path, "Fichier absent")
        result["warnings"].append("Le fichier n'existe pas ou n'est plus accessible.")
        return result
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension == ".xml":
            return _xml_extract(path)
        if extension == ".pdf":
            return _extract_pdf(path)
        if extension in IMAGE_EXTENSIONS:
            result = _empty(path, "Image")
            result["warnings"].append(
                "Image reçue : la reconnaissance optique n'est pas embarquée. "
                "Saisissez les champs ou déposez le Factur-X XML de la même facture.")
            result["confidence"] = 0.05
            return result
        with open(path, "rb") as handle:
            raw = handle.read(4_000_000)
        text = raw.decode("utf-8", "replace")
        if extension in TEXT_EXTENSIONS or normalise(text):
            result = _empty(path, "Texte")
            result.update(_parse_invoice_text(text))
            _check_totals(result)
            return result
    except Exception as exc:  # fichier protégé, encodage, archive…
        result = _empty(path, "Illisible")
        result["warnings"].append(f"Lecture impossible : {exc}")
        return result
    result = _empty(path, "Inconnu")
    result["warnings"].append("Format non reconnu : Factur-X XML et PDF texte sont lus.")
    return result


def match_supplier(partners, extracted):
    """Rapproche le vendeur lu d'une fiche fournisseur (SIRET, SIREN, TVA, nom)."""
    siret = _digits(extracted.get("supplier_siret"))
    siren = _digits(extracted.get("supplier_siren")) or siret[:9]
    vat = normalise(extracted.get("supplier_vat"))
    name = normalise(extracted.get("supplier_name"))
    suppliers = [p for p in partners or [] if _text(p.get("kind")) == "supplier"]
    for partner in suppliers:
        if siret and _digits(partner.get("siret")) == siret:
            return partner
    for partner in suppliers:
        if siren and _digits(partner.get("siren")) == siren:
            return partner
    for partner in suppliers:
        if vat and normalise(partner.get("vat_number")) == vat:
            return partner
    if name:
        for partner in suppliers:
            candidate = normalise(partner.get("name"))
            if candidate and (candidate == name
                              or (len(candidate) >= 5 and candidate in name)
                              or (len(name) >= 5 and name in candidate)):
                return partner
    return None


def item_supplier_references(item):
    refs = []
    for supplier in (item or {}).get("suppliers") or []:
        ref = normalise(supplier.get("ref"))
        if ref:
            refs.append(ref)
    return refs


def match_item(items, line):
    """Rapproche une ligne lue d'un article (référence fournisseur, code, libellé)."""
    reference = normalise(line.get("reference"))
    description = normalise(line.get("description"))
    catalogue = [item for item in items or [] if _text(item.get("id"))]
    if reference:
        for item in catalogue:
            if reference == normalise(item.get("id")):
                return item
            if reference in item_supplier_references(item):
                return item
    if description:
        for item in catalogue:
            if description == normalise(item.get("caption")):
                return item
        for item in catalogue:
            caption = normalise(item.get("caption"))
            if caption and len(caption) >= 5 and (
                    caption in description or description in caption):
                return item
    return None


def confidence_label(confidence):
    value = float(confidence or 0)
    if value >= 0.8:
        return "élevée"
    if value >= 0.5:
        return "moyenne"
    return "faible"


def summary(extracted, matched_supplier=None, line_count=0, matched_lines=0):
    """Phrase courte pour l'écran et les journaux."""
    kind = _text(extracted.get("kind")) or "pièce"
    number = _text(extracted.get("invoice_number")) or "sans numéro"
    supplier = (_text((matched_supplier or {}).get("name"))
                or _text(extracted.get("supplier_name")) or "fournisseur non reconnu")
    parts = [f"{kind} lu", f"{supplier}", number,
             f"{matched_lines}/{line_count} ligne(s) rapprochée(s)",
             f"confiance {confidence_label(extracted.get('confidence'))}"]
    if extracted.get("amount_ttc") is not None:
        parts.append(f"TTC {extracted['amount_ttc']:.2f} €")
    if extracted.get("warnings"):
        parts.append(f"{len(extracted['warnings'])} point(s) à vérifier")
    return " · ".join(parts)
