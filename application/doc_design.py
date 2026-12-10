# -*- coding: utf-8 -*-
"""Mise en page des documents commerciaux (A4).

Ce module ne dessine rien : il produit une suite d'operations exprimees en
points A4, avec l'origine en haut a gauche. L'apercu Tk et le PDF partagent
ainsi exactement la meme composition, y compris le pied de page fixe et la
pagination des documents qui contiennent beaucoup de lignes.
"""
from __future__ import annotations

import math
import os
import re
import struct
import zlib

import model

A4_W = 595.0
A4_H = 842.0
MARGIN = 36.0
CONTENT_W = A4_W - 2 * MARGIN

# Le pied de page commence toujours ici : il ne depend jamais du nombre de
# lignes du document.
FOOTER_TOP = 796.0
CONTENT_BOTTOM = FOOTER_TOP - 8.0

TEXT = "#1D2B3A"
MUTED = "#6F7F91"
SOFT_MUTED = "#8A99A8"
BORDER = "#E1E7EF"
CARD_ALT = "#F7F9FC"
WHITE = "#FFFFFF"
AMBER = "#B87916"
AMBER_SOFT = "#FFF6DF"

_ROW_H = 18.0
_COMPACT_ROW_H = 15.0
_TABLE_HEAD_H = 22.0
_NOTES_LINE_H = 7.6
_NOTES_SIZE = 5.9

# Largeur utile de la designation dans le tableau des lignes : elle s'arrete
# avant la colonne Quantite, qui commence a 300 pt. Les libelles longs et les
# dates des sessions de planification sont coupes a cette largeur, puis
# replies sur plusieurs lignes (la hauteur de la ligne suit le texte).
_CAPTION_X = MARGIN + 11
_CAPTION_W = 238.0
_CAPTION_SIZE = 6.8
_CAPTION_LINE_H = 8.4
_DATE_SIZE = 5.8
_DATE_LINE_H = 7.8
_DATE_PREFIX = "· "
_COMPANY_PREFIXES = {"SARL", "SAS", "SASU", "SA", "EURL", "SCI", "SELARL",
                     "SNC", "SCS", "SCA", "SCOP", "SCIC", "SELAS", "SELASU", "SELARLU",
                     "SE", "GIE", "GAEC", "EARL", "SCEA"}


def _blend(color, other, ratio):
    """Melange deux couleurs hex (0 = color, 1 = other)."""
    color = str(color or "#14263D").lstrip("#")
    other = str(other or WHITE).lstrip("#")
    try:
        a = [int(color[i:i + 2], 16) for i in (0, 2, 4)]
        b = [int(other[i:i + 2], 16) for i in (0, 2, 4)]
    except (ValueError, IndexError):
        return WHITE
    return "#" + "".join(
        f"{int(a[i] + (b[i] - a[i]) * ratio):02X}" for i in range(3))


# ---------------------------------------------------------------------------
# largeur des textes (approximation Helvetica, suffisante pour couper/wrapper)
# ---------------------------------------------------------------------------
_NARROW = set("ilI.,:;'|!`")
_WIDE = set("mMW@%")
_CAPS = set("ABCDEFGHJKLMNOPQRSTUVWXYZ0123456789")


def text_width(value, size, bold=False):
    total = 0.0
    for char in str(value or ""):
        if char in _NARROW:
            factor = 0.25
        elif char in _WIDE:
            factor = 0.86
        elif char in _CAPS:
            factor = 0.65
        elif char == " ":
            factor = 0.28
        else:
            factor = 0.53
        total += factor * size
    return total * (1.04 if bold else 1.0)


def fit_text(value, max_width, size, bold=False):
    value = str(value or "")
    if not max_width or text_width(value, size, bold) <= max_width:
        return value
    suffix = "…"
    while value and text_width(value + suffix, size, bold) > max_width:
        value = value[:-1]
    return (value.rstrip() + suffix) if value else suffix


def wrap_text(value, max_width, size, bold=False):
    words = str(value or "").split()
    if not words:
        return [""]
    lines, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if not current or text_width(candidate, size, bold) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


# ---------------------------------------------------------------------------
# operations de page
# ---------------------------------------------------------------------------
class Page:
    def __init__(self, kind="first"):
        self.kind = kind
        self.ops = []
        self.watermark = ""

    def rect(self, x, y, w, h, fill, stroke=None, width=0.6):
        self.ops.append({"op": "rect", "x": x, "y": y, "w": w, "h": h,
                         "fill": fill, "stroke": stroke, "width": width})

    def round(self, x, y, w, h, radius, fill, stroke=None, width=0.6):
        self.ops.append({"op": "round", "x": x, "y": y, "w": w, "h": h,
                         "r": radius, "fill": fill, "stroke": stroke, "width": width})

    def line(self, x1, y1, x2, y2, color=BORDER, width=0.6):
        self.ops.append({"op": "line", "x1": x1, "y1": y1, "x2": x2,
                         "y2": y2, "color": color, "width": width})

    def text(self, x, y, value, size=7, bold=False, color=TEXT, anchor="nw",
             max_width=None, italic=False):
        value = str(value or "")
        if max_width:
            value = fit_text(value, max_width, size, bold)
        if not value:
            return
        self.ops.append({"op": "text", "x": x, "y": y, "text": value, "size": size,
                         "bold": bool(bold), "color": color, "anchor": anchor,
                         "italic": bool(italic)})

    def image(self, path, x, y, w, h):
        self.ops.append({"op": "image", "path": path, "x": x, "y": y,
                         "w": w, "h": h})


def _jpeg_dimensions(data):
    if not data.startswith(b"\xff\xd8"):
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            i += 2
            continue
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if length < 2:
            return None
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            height = int.from_bytes(data[i + 5:i + 7], "big")
            width = int.from_bytes(data[i + 7:i + 9], "big")
            components = data[i + 9]
            colorspace = {1: "/DeviceGray", 3: "/DeviceRGB",
                          4: "/DeviceCMYK"}.get(components)
            if width and height and colorspace:
                return width, height, colorspace
            return None
        i += 2 + length
    return None


def image_dimensions(path):
    """Largeur et hauteur d'un PNG ou JPEG, sans dépendance externe."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(200000)
    except OSError:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return (width, height) if width and height else None
    dims = _jpeg_dimensions(data)
    return (dims[0], dims[1]) if dims else None


def fit_image_box(path, max_w, max_h):
    """Taille d'affichage d'un logo dans une boîte, sans le déformer."""
    dims = image_dimensions(path)
    if not dims:
        return float(max_w), float(max_h)
    width, height = dims
    factor = min(float(max_w) / width, float(max_h) / height, 1.0)
    return width * factor, height * factor


def _png_rgb(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    pos = 8
    idat = []
    palette = None
    width = height = bit_depth = color_type = interlace = None
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        ctype = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR" and len(payload) >= 13:
            width, height, bit_depth, color_type, _c, _f, interlace = struct.unpack(
                ">IIBBBBB", payload[:13])
        elif ctype == b"IDAT":
            idat.append(payload)
        elif ctype == b"PLTE":
            palette = payload
        elif ctype == b"IEND":
            break
    if not width or not height or bit_depth != 8 or interlace != 0 or not idat:
        return None
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if not channels:
        return None
    stride = width * channels
    expected = height * (stride + 1)
    if expected > 32_000_000:
        return None
    try:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(b"".join(idat), expected + 1)
    except zlib.error:
        return None
    if len(raw) != expected or not decoder.eof:
        return None
    rgb = bytearray()
    prev = bytearray(stride)
    p = 0
    for _y in range(height):
        filt = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if filt == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif filt == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif filt == 3:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif filt == 4:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                predictor = a + b - c
                pa, pb, pc = abs(predictor - a), abs(predictor - b), abs(predictor - c)
                nearest = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + nearest) & 0xFF
        if color_type == 2:
            rgb += line
        elif color_type == 6:
            for x in range(0, stride, 4):
                r, g, b, a = line[x:x + 4]
                rgb += bytes(((r * a + 255 * (255 - a)) // 255,
                              (g * a + 255 * (255 - a)) // 255,
                              (b * a + 255 * (255 - a)) // 255))
        elif color_type in (0, 4):
            step = 1 if color_type == 0 else 2
            for x in range(0, stride, step):
                value = line[x]
                if step == 2:
                    alpha = line[x + 1]
                    value = (value * alpha + 255 * (255 - alpha)) // 255
                rgb += bytes((value, value, value))
        elif color_type == 3:
            if not palette:
                return None
            for index in line:
                off = index * 3
                if off + 2 >= len(palette):
                    return None
                rgb += palette[off:off + 3]
        prev = line
    return width, height, rgb


def load_logo_image(path):
    """Prépare un logo (JPEG ou PNG) pour l'écriture PDF."""
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return None
    return logo_from_bytes(data)


def logo_from_bytes(data):
    dims = _jpeg_dimensions(data)
    if dims:
        return {"width": dims[0], "height": dims[1], "data": data,
                "filter": "/DCTDecode", "colorspace": dims[2]}
    decoded = _png_rgb(data)
    if not decoded:
        return None
    width, height, rgb = decoded
    # Les logos très grands sont réduits : au-delà de 900 px de large, le PDF
    # n'y gagne rien en qualité d'impression.
    factor = max(1, int(math.ceil(width / 900.0)))
    if factor > 1:
        new_w, new_h = max(1, width // factor), max(1, height // factor)
        reduced = bytearray()
        for yy in range(new_h):
            row = (yy * factor) * width * 3
            for xx in range(new_w):
                off = row + (xx * factor) * 3
                reduced += rgb[off:off + 3]
        width, height, rgb = new_w, new_h, reduced
    return {"width": width, "height": height,
            "data": zlib.compress(bytes(rgb), 9),
            "filter": "/FlateDecode", "colorspace": "/DeviceRGB"}


def _theme(template, epure=False):
    accent = template.get("accent", "#14263D")
    accent2 = template.get("accent2", "#F5821F")
    header = template.get("header", "band")
    minimal = header == "minimal"
    transparent = header in ("minimal", "split")
    density = float(template.get("density", 1.0) or 1.0)
    dense = density < 0.9
    # 0,82 reproduit la ligne compacte historique (15 pt) et 1,00 la ligne
    # normale (18 pt) ; entre les deux, la hauteur suit le réglage.
    row_h = (_COMPACT_ROW_H * (density / 0.82) if dense else _ROW_H * density)
    row_h = max(11.5, min(22.0, row_h))
    return {
        "epure": epure,
        "accent": accent,
        "accent2": accent2,
        "header": header,
        "minimal": minimal,
        "transparent": transparent,
        "footer": template.get("footer", "columns"),
        "tagline": str(template.get("tagline") or "").strip(),
        "footer_note": template.get("footer_note") or "",
        "show_logo": bool(template.get("show_logo", True)),
        "show_bank": bool(template.get("show_bank", True)),
        "show_payment_card": bool(template.get("show_payment_card", True)),
        "signature": bool(template.get("signature")),
        "signature_label": template.get("signature_label") or "Signature et cachet",
        "dense": dense,
        "table": template.get("table", "band"),
        "soft": _blend(accent, WHITE, 0.93),
        "softer": _blend(accent, WHITE, 0.97),
        "line": _blend(accent, WHITE, 0.80),
        "header_text": TEXT if transparent else WHITE,
        "header_muted": (MUTED if transparent else _blend(accent, WHITE, 0.80)),
        "row_h": row_h,
        # Hauteur de la barre de titres du tableau : la mise en page
        # « une page » peut la resserrer avec les lignes.
        "head_h": _TABLE_HEAD_H,
        # Espace ajouté au texte d'une ligne : la mise en page « une page »
        # peut le réduire sans jamais rogner le texte lui-même.
        "row_pad": 7.0,
    }


def _party_lines(lines, limit=7):
    return [str(line) for line in lines if str(line or "").strip()][:limit]


def _invoice_totals_rows(totals):
    """Récapitulatif de droite : les totaux publiés, sans redite du détail.

    La chaîne complète (net commercial, net financier, frais accessoires)
    est imprimée à gauche par `_draw_discount_detail` ; ici on garde les
    totaux que le client doit retrouver d'un coup d'œil.
    """
    rows = [("Total HT", totals.get("amount_ht", 0), False)]
    groups = totals.get("vat_groups") or []
    for group in groups:
        rows.append((f"TVA {model.number_fr(group.get('rate'), 1)} %",
                     group.get("vat", 0), False))
    rows.append(("Total TTC", totals.get("amount_ttc", 0), True))
    if model.parse_number(totals.get("deposit")) > 0:
        rows.append(("Acomptes déduits", -model.parse_number(totals.get("deposit")), False))
    if model.parse_number(totals.get("labor_ht")) > 0:
        rows.append(("dont main d'œuvre =", totals.get("labor_ht", 0), False))
    return rows


def _totals_height(rows):
    return 24 + len(rows) * 12.5 + 34


def _discount_detail_rows(doc, totals):
    """Chaîne imprimée du net à payer, telle que calculée par `Dossier.recalc`.

    Chaque ligne du détail conditionnel devient une ligne du pied ; une ligne
    de section (Frais accessoires) porte `None` comme valeur. Les étapes
    absentes ne sont pas ajoutées : une pièce sans remise, escompte, port,
    éco-contribution ni acompte n'imprime que Total HT, TVA et Total TTC.
    """
    rows = []
    for row in totals.get("breakdown") or []:
        if row.get("kind") == "section":
            rows.append((str(row.get("label", "")).upper(), None, True))
            continue
        rows.append((str(row.get("label", "")),
                     model.parse_number(row.get("value")),
                     row.get("kind") in ("subtotal", "total")))
    if not rows:
        # Dossier importé sans détail recalculé : on garde un pied minimal.
        rows = [("Total HT", totals.get("amount_ht", 0), True),
                ("TVA", totals.get("vat", 0), False),
                ("Total TTC", totals.get("amount_ttc", 0), True)]
    return rows


def _discount_detail_height(doc, totals):
    return 22 + len(_discount_detail_rows(doc, totals)) * 11.2 + 8


def _vat_table_height(totals, exemption_note=""):
    groups = totals.get("vat_groups") or []
    # 26 pt d'en-tête, une ligne par taux, une ligne de total, puis la note
    # de bas de tableau : 12 pt de plus pour ne jamais la superposer au total,
    # et une ligne supplementaire pour la mention d'exoneration imprimee en
    # clair sous le tableau.
    return (26 + (max(1, len(groups)) + 1) * 11.5 + 24
            + (12 if exemption_note else 0))


def _draw_discount_detail(page, doc, totals, top, width, theme):
    accent = theme["accent"]
    rows = _discount_detail_rows(doc, totals)
    height = _discount_detail_height(doc, totals)
    page.round(MARGIN, top, width, height, 8, CARD_ALT, BORDER, 0.55)
    page.text(MARGIN + 12, top + 8, "DÉTAIL DU NET À PAYER", 5.9, True, MUTED)
    y = top + 22
    for label, value, bold in rows:
        if value is None:
            page.text(MARGIN + 12, y, label, 5.3, True, accent)
            y += 10.5
            continue
        page.text(MARGIN + 12, y, label, 6.4, bold, TEXT if bold else MUTED,
                  "nw", max_width=width - 95)
        amount = model.parse_number(value)
        text = (("- " if amount < 0 else "") + model.money(abs(amount)))
        page.text(MARGIN + width - 12, y, text, 6.6, bold,
                  accent if amount < 0 else TEXT, "ne")
        y += 11.2
    return top + height


def _epure_fr(value, formatter, minimum=0):
    """Retire seulement les zéros de présentation, sans arrondir un montant."""
    text=formatter(value)
    digits,space,suffix=text.partition(" €")
    head,comma,decimals=digits.partition(",")
    if comma and decimals.isdecimal():
        kept=decimals.rstrip("0").ljust(minimum,"0")
        digits=head+(","+kept if kept else "")
    return digits+space+suffix


def _print_money(value, theme):
    return _epure_fr(value,model.money,2) if theme["epure"] else model.money(value)


def _draw_vat_table(page, totals, top, theme, exemption_note=""):
    """Tableau de TVA par taux, au pied de la pièce.

    Colonnes : taux, base HT avant remise de pied, quote-part de remise,
    net HT, montant de TVA et TTC. La remise de pied est répartie par taux,
    sans modifier les totaux publiés. La mention de franchise en base est
    imprimée ici, une seule fois et en clair, juste sous le tableau.
    """
    accent = theme["accent"]
    epure = theme["epure"]
    groups = totals.get("vat_groups") or []
    width = CONTENT_W
    height = _vat_table_height(totals, exemption_note)
    page.round(MARGIN, top, width, height, 8, theme["softer"] if epure else CARD_ALT,
               theme["line"] if epure else BORDER, 0.55)
    page.text(MARGIN + 12, top + 8, "TABLEAU DE TVA", 7.2 if epure else 5.9,
              True, accent if epure else MUTED)
    header_y = top + 22
    cols = (
        ("TAUX", MARGIN + 12, "nw"),
        ("BASE HT", MARGIN + 105, "ne"),
        ("REMISE PIED", MARGIN + 195, "ne"),
        ("ESCOMPTE", MARGIN + 283, "ne"),
        ("NET FIN.", MARGIN + 368, "ne"),
        ("TVA", MARGIN + 448, "ne"),
        ("TTC", MARGIN + width - 12, "ne"),
    )
    for label, x, anchor in cols:
        page.text(x, header_y, label, 6.1 if epure else 5.0, True,
                  MUTED if epure else SOFT_MUTED, anchor)
    page.line(MARGIN + 12, header_y + 10, MARGIN + width - 12, header_y + 10, BORDER, 0.45)
    y = header_y + 14
    total_base = total_footer = total_finance = total_net = total_vat = total_ttc = 0.0
    for group in groups:
        base = model.parse_number(group.get("base_before_discount"))
        footer = model.parse_number(group.get("footer_discount"))
        finance = model.parse_number(group.get("financial_discount"))
        net = model.parse_number(group.get("base"))
        vat = model.parse_number(group.get("vat"))
        ttc = model.parse_number(group.get("ttc"))
        total_base += base
        total_footer += footer
        total_finance += finance
        total_net += net
        total_vat += vat
        total_ttc += ttc
        page.text(MARGIN + 12, y, model.number_fr(group.get("rate"), 1) + " %",
                  6.4, False, TEXT)
        page.text(MARGIN + 105, y, _print_money(base, theme), 6.4, False, TEXT, "ne")
        page.text(MARGIN + 195, y, "- " + _print_money(footer, theme), 6.4, False, MUTED, "ne")
        page.text(MARGIN + 283, y, "- " + _print_money(finance, theme), 6.4, False, MUTED, "ne")
        page.text(MARGIN + 368, y, _print_money(net, theme), 6.4, False, TEXT, "ne")
        page.text(MARGIN + 448, y, _print_money(vat, theme), 6.4, False, TEXT, "ne")
        page.text(MARGIN + width - 12, y, _print_money(ttc, theme), 6.4, True, TEXT, "ne")
        y += 11.5
    if not groups:
        page.text(MARGIN + 12, y, "Aucune ligne taxée.", 6.4, False, MUTED)
        y += 11.5
    page.line(MARGIN + 12, y - 2, MARGIN + width - 12, y - 2, BORDER, 0.55)
    page.text(MARGIN + 12, y + 2, "TOTAL", 5.9, True, accent)
    page.text(MARGIN + 105, y + 2, _print_money(total_base, theme), 6.2, True, TEXT, "ne")
    page.text(MARGIN + 195, y + 2, "- " + _print_money(total_footer, theme), 6.2, True, MUTED, "ne")
    page.text(MARGIN + 283, y + 2, "- " + _print_money(total_finance, theme), 6.2, True, MUTED, "ne")
    page.text(MARGIN + 368, y + 2, _print_money(total_net, theme), 6.2, True, TEXT, "ne")
    page.text(MARGIN + 448, y + 2, _print_money(total_vat, theme), 6.2, True, TEXT, "ne")
    page.text(MARGIN + width - 12, y + 2, _print_money(total_ttc, theme), 6.2, True, TEXT, "ne")
    note = ("Remise de pied et escompte répartis par taux · escompte déduit "
            "du net commercial pour former le net financier.")
    deposit = model.parse_number(totals.get("deposit"))
    if deposit:
        note += f" · acomptes TTC déduits : {_print_money(deposit, theme)}"
    if exemption_note:
        page.text(MARGIN + 12, top + height - 20, note,
                  4.8, False, SOFT_MUTED, "nw", max_width=width - 24)
        page.text(MARGIN + 12, top + height - 10, exemption_note,
                  6.2, True, accent, "nw", max_width=width - 24)
    else:
        page.text(MARGIN + 12, top + height - 10, note,
                  4.8, False, SOFT_MUTED, "nw", max_width=width - 24)
    return top + height


def _draw_footer(page, index, total, company, settings, education, theme):
    accent = theme["accent"]
    footer_bg = _blend(accent, WHITE, 0.965)
    page.rect(0, FOOTER_TOP, A4_W, A4_H - FOOTER_TOP, footer_bg)
    page.rect(0, FOOTER_TOP, A4_W, 1.3, accent)
    page.rect(0, A4_H - 3, A4_W, 3, theme["accent2"])

    siret = str(company.get("siret", "") or "")
    # La mention de franchise en base n'est plus répétée ici : elle figure une
    # seule fois, sous le tableau de TVA. Le pied ne garde que SIRET et RCS.
    rcs = str(company.get("rcs", "") or "")
    legal = "  ·  ".join(part for part in (
        f"SIRET {siret}" if siret else "",
        f"NDA {company.get('nda')}" if company.get("nda") else "", rcs) if part)
    if theme["epure"]:
        legal_form = str(company.get("legal_form") or "").strip()
        capital = str(company.get("capital") or "").strip()
        legal = " · ".join(part for part in (
            legal_form, f"Capital social {capital}" if capital and not model.legal_form_without_rcs(legal_form) else "", legal
        ) if part)
        name = _printed_name(company)
        note = str(theme.get("footer_note") or "").strip()
        bank = " · ".join(f"{key.upper()} {company[key]}" for key in ("iban", "bic") if company.get(key))
        bank = bank if theme.get("show_bank", True) and (settings.get("documents") or {}).get("show_bank_details", True) else ""
        if education:
            name = "DOCUMENT ÉDUCATION — pièce de formation, sans valeur contractuelle."
        page.text(MARGIN, FOOTER_TOP + 6, name, 7.3, True, AMBER if education else TEXT, max_width=420)
        page.text(MARGIN, FOOTER_TOP + 16, legal, 6.4, color=MUTED, max_width=CONTENT_W)
        page.text(MARGIN, FOOTER_TOP + 26, bank, 6.1, color=MUTED, max_width=345)
        page.text(A4_W - MARGIN, FOOTER_TOP + 6, f"Page {index} / {total}", 7, True, accent, "ne")
        page.text(A4_W - MARGIN, FOOTER_TOP + 26, note, 6.1, color=MUTED, anchor="ne", max_width=165)
        return
    bank = ""
    if theme.get("show_bank", True) and (settings.get("documents") or {}).get(
            "show_bank_details", True):
        bank = "  ·  ".join(part for part in (
            f"IBAN {company.get('iban', '')}" if company.get("iban") else "",
            f"BIC {company.get('bic', '')}" if company.get("bic") else "") if part)
    note = str(theme.get("footer_note") or "").strip()
    name = str(company.get("name", "") or "").upper()
    style = theme.get("footer", "columns")
    website = str(company.get("website", "") or "")

    if style == "plain":
        page.line(MARGIN, FOOTER_TOP + 7, A4_W - MARGIN, FOOTER_TOP + 7, BORDER, 0.6)
        page.text(MARGIN, FOOTER_TOP + 12,
                  "DOCUMENT ÉDUCATION — pièce de formation, sans valeur contractuelle."
                  if education else name,
                  5.8, True, AMBER if education else TEXT, "nw", max_width=300)
        page.text(MARGIN, FOOTER_TOP + 22, legal, 5.1, False, MUTED, "nw", max_width=360)
        if bank:
            page.text(MARGIN, FOOTER_TOP + 31, bank, 5.1, False, SOFT_MUTED, "nw",
                      max_width=360)
        page.text(A4_W - MARGIN, FOOTER_TOP + 12, website, 5.1, False, MUTED, "ne",
                  max_width=170)
        page.text(A4_W - MARGIN, FOOTER_TOP + 22, f"Page {index} / {total}",
                  5.8, True, accent, "ne")
        if note:
            page.text(A4_W - MARGIN, FOOTER_TOP + 31, note, 4.9, False, SOFT_MUTED, "ne",
                      max_width=190)
        return

    if style == "box":
        page.round(MARGIN, FOOTER_TOP + 7, CONTENT_W, A4_H - FOOTER_TOP - 18, 6,
                   WHITE, _blend(accent, WHITE, 0.85), 0.6)
        page.rect(MARGIN, FOOTER_TOP + 7, 3.5, A4_H - FOOTER_TOP - 18, accent)
        page.text(MARGIN + 12, FOOTER_TOP + 12,
                  "DOCUMENT ÉDUCATION — pièce de formation." if education else name,
                  5.7, True, AMBER if education else TEXT, "nw", max_width=270)
        page.text(MARGIN + 12, FOOTER_TOP + 22, legal, 5.0, False, MUTED, "nw",
                  max_width=350)
        if bank:
            page.text(MARGIN + 12, FOOTER_TOP + 31, bank, 5.0, False, SOFT_MUTED, "nw",
                      max_width=350)
        page.text(A4_W - MARGIN - 8, FOOTER_TOP + 12,
                  website or str(company.get("email", "") or ""), 5.0, False, MUTED,
                  "ne", max_width=150)
        page.text(A4_W - MARGIN - 8, FOOTER_TOP + 22, f"Page {index} / {total}",
                  5.8, True, accent, "ne")
        if note:
            page.text(A4_W - MARGIN - 8, FOOTER_TOP + 31, note, 4.8, False,
                      SOFT_MUTED, "ne", max_width=150)
        return

    if education:
        page.text(MARGIN, FOOTER_TOP + 6,
                  "DOCUMENT ÉDUCATION — pièce de formation, sans valeur contractuelle.",
                  5.4, True, AMBER, "nw", max_width=350)
        left_y = FOOTER_TOP + 16
    else:
        page.text(MARGIN, FOOTER_TOP + 6, name,
                  5.8, True, TEXT, "nw", max_width=350)
        left_y = FOOTER_TOP + 16
    page.text(MARGIN, left_y, legal, 5.2, False, MUTED, "nw", max_width=355)
    if bank:
        page.text(MARGIN, left_y + 9, bank, 5.2, False, SOFT_MUTED, "nw", max_width=355)

    page.text(A4_W - MARGIN, FOOTER_TOP + 6, website, 5.2, False, MUTED, "ne",
              max_width=180)
    page.text(A4_W - MARGIN, FOOTER_TOP + 16, f"Page {index} / {total}",
              5.8, True, accent, "ne")
    if note:
        page.text(A4_W - MARGIN, FOOTER_TOP + 26, note, 4.9, False, SOFT_MUTED, "ne",
                  max_width=180)


# ---------------------------------------------------------------------------
# en-tetes
# ---------------------------------------------------------------------------
def _draw_logo(page, company, settings, theme):
    accent = theme["accent"]
    accent2 = theme["accent2"]
    show_logo = bool(theme.get("show_logo", True) and
                     (settings.get("documents") or {}).get("show_logo", True))
    path = str(company.get("logo_path", "") or "")
    has_logo = bool(show_logo and path and os.path.isfile(path))
    if not show_logo:
        return MARGIN
    box_x, box_y, box_w, box_h = MARGIN, 22.0, 52.0, 48.0
    card_fill = WHITE if not theme["transparent"] else _blend(accent, WHITE, 0.96)
    page.round(box_x, box_y, box_w, box_h, 9, card_fill,
               _blend(accent, WHITE, 0.72) if theme["transparent"] else None, 0.7)
    if has_logo:
        page.image(path, box_x + 5, box_y + 5, box_w - 10, box_h - 10)
    else:
        initials = "".join(part[0] for part in str(company.get("name", "")).split()
                           if part)[:2].upper() or "GP"
        page.round(box_x + 4, box_y + 4, box_w - 8, box_h - 8, 7,
                   accent2 if not theme["transparent"] else accent)
        page.text(box_x + box_w / 2, box_y + 15, initials, 13, True, WHITE, "n")
    return box_x + box_w + 18


def _draw_header(page, company, doc, settings, theme):
    accent = theme["accent"]
    accent2 = theme["accent2"]
    header = theme.get("header", "band")
    if theme["minimal"]:
        page.rect(0, 0, A4_W, 6, accent)
        page.line(MARGIN, 82, A4_W - MARGIN, 82, BORDER, 0.7)
    elif header == "split":
        page.rect(0, 0, A4_W, 92, _blend(accent, WHITE, 0.975))
        page.rect(0, 0, 10, 92, accent)
        page.rect(10, 0, 4, 92, accent2)
        page.line(MARGIN, 82, A4_W - MARGIN, 82, _blend(accent, WHITE, 0.80), 0.7)
    else:
        page.rect(0, 0, A4_W, 92, accent)
        page.rect(0, 92, A4_W, 3, accent2)
    name_x = _draw_logo(page, company, settings, theme)
    header_text = theme["header_text"]
    header_muted = theme["header_muted"]
    page.text(name_x, 26, str(company.get("name", "")).upper(), 13, True,
              header_text, "nw", max_width=250)
    address = " · ".join(part for part in (
        company.get("address1", ""), company.get("address2", "")) if part)
    page.text(name_x, 44, address, 6.8, False, header_muted, "nw", max_width=250)
    page.text(name_x, 55, f"{company.get('zip', '')} {company.get('city', '')}".strip(),
              6.8, False, header_muted, "nw", max_width=250)
    contact = "  ·  ".join(part for part in (
        company.get("phone", ""), company.get("email", "")) if part)
    page.text(name_x, 66, contact, 6.5, False, header_muted, "nw", max_width=250)

    # Plus de mention de franchise en base dans l'en-tete : elle est imprimee
    # uniquement sous le tableau de TVA. Le numero de TVA intracommunautaire
    # reste affiche quand le dossier en possede un.
    identity = f"SIRET {company.get('siret', '')}"
    if company.get("nda"):
        identity += f"  ·  NDA {company.get('nda')}"
    page.text(A4_W - MARGIN, 28, identity, 6.5, False,
              header_muted, "ne", max_width=250)
    if company.get("vat_number") and not company.get("vat_exempt"):
        page.text(A4_W - MARGIN, 40, f"TVA {company.get('vat_number')}", 6.5, False,
                  header_muted, "ne")
    page.text(A4_W - MARGIN, 52, str(company.get("website", "") or ""), 6.2, False,
              header_muted, "ne")
    if theme.get("tagline"):
        page.text(A4_W - MARGIN, 68, theme["tagline"],
                  5.9, True, accent2, "ne", max_width=180)


def _printed_name(entity):
    name = str(entity.get("name") or "").strip()
    form = str(entity.get("legal_form") or "").strip()
    prefix = str(entity.get("civility") or "").strip()
    if not prefix and form.upper() in _COMPANY_PREFIXES:
        prefix = form.upper()
    if not prefix or not name:
        return name
    equivalent = {"m": r"(?:M\.?|Monsieur)", "monsieur": r"(?:M\.?|Monsieur)",
                  "mme": r"(?:Mme\.?|Madame)", "madame": r"(?:Mme\.?|Madame)",
                  "mlle": r"(?:Mlle\.?|Mademoiselle)", "mademoiselle": r"(?:Mlle\.?|Mademoiselle)"}
    leading = equivalent.get(prefix.casefold().rstrip("."), re.escape(prefix))
    return name if re.match(leading + r"(?=$|[\s\-–—])", name, re.I) else f"{prefix} {name}"


def _draw_epure_head(page, dossier, doc, partner, theme, logo):
    accent = theme["accent"]
    company = dossier.company
    right = A4_W - MARGIN
    page.rect(0, 0, A4_W, 4, accent)
    name_x = MARGIN
    if logo:
        page.image(company["logo_path"], MARGIN, 18, 38, 29)
        name_x += 48
    page.text(name_x, 26, _printed_name(company), 12, True, accent,
              max_width=right - name_x - 186)
    page.text(right, 28, theme.get("tagline") or company.get("website"), 8,
              color=MUTED, anchor="ne", max_width=178)
    page.line(MARGIN, 49, right, 49, theme["line"], 0.6)

    heading = model.doc_type_label(doc.get("type"))
    size = 25 if text_width(heading, 25, True) <= 325 else 19
    title_lines = wrap_text(heading, 325, size, True)
    y = 62
    for line in title_lines:
        page.text(MARGIN, y, line, size, True, accent)
        y += size + 3
    number = "N° " + str(doc["number"]) if doc.get("number") else "Brouillon"
    width = min(171, max(78, text_width(number, 9.2, True) + 22))
    page.round(right - width, 62, width, 25, 7, theme["soft"])
    page.text(right - 11, 69, number, 9.2, True, accent, "ne", max_width=width - 22)
    issue = model.fr_date(doc.get("date"))
    page.text(MARGIN, y + 3, "Date d’émission  " + issue, 8.2, color=MUTED)
    if model.is_quote(doc.get("type")):
        date_label = "Validité"
        day = model.quote_validity_date(doc)
    elif model.is_price_request(doc):
        date_label = "Réponse attendue"
        day = model.quote_validity_date(doc) or doc.get("due_date")
    else:
        date_label, day = "Échéance", doc.get("due_date")
    if day:
        page.text(right, y + 3, date_label + "  " + model.fr_date(day), 8.2,
                  True, accent, "ne")
    y += 14
    if doc.get("reference"):
        for line in wrap_text("Référence  " + str(doc["reference"]), CONTENT_W, 8.2):
            page.text(MARGIN, y, line, 8.2, color=MUTED)
            y += 11

    top = y + 8
    gap = 12
    card_w = (CONTENT_W - gap) / 2
    sale = doc.get("flow") != "purchase"
    parties = [
        ("VENDEUR" if sale else "ACHETEUR",
         [_printed_name(company), *model.company_legal_identity(dossier, doc)[1:]]),
        ("CLIENT" if sale else "FOURNISSEUR",
         [_printed_name(partner), *model.partner_legal_identity(partner)[1:]]),
    ]
    cards = []
    for label, identity in parties:
        rows = []
        for index, value in enumerate(filter(None, identity)):
            bold = index == 0
            size = 10 if bold else 8
            rows.extend((line, size, bold) for line in wrap_text(value, card_w - 24, size, bold))
        cards.append((label, rows))
    height = 28 + max(sum(size + 3 for _, size, _ in rows) for _, rows in cards)
    for index, (label, rows) in enumerate(cards):
        x = MARGIN + index * (card_w + gap)
        page.round(x, top, card_w, height, 8, theme["softer"] if index else theme["soft"],
                   theme["line"], 0.55)
        page.text(x + 12, top + 8, label, 7, True, accent)
        line_y = top + 22
        for line, size, bold in rows:
            page.text(x + 12, line_y, line, size, bold, TEXT if bold else MUTED)
            line_y += size + 3
    return top + height


def _draw_free_text(page, value, top, theme, label=""):
    """Bloc de texte libre saisi dans les paramètres société.

    Le texte est replié sur la largeur utile et imprimé dans un cadre discret :
    il sert aux informations qui n'ont pas de champ légal (assurance décennale,
    NDA, mention particulière). Renvoie le bas du bloc pour la pagination.
    """
    value = str(value or "").strip()
    if not value:
        return top
    size = 6.4
    max_width = CONTENT_W - 20
    paragraphs = []
    for raw in value.splitlines():
        paragraphs.extend(wrap_text(raw, max_width, size) if raw.strip() else [""])
    line_h = 8.4
    height = 12 + max(1, len(paragraphs)) * line_h
    page.round(MARGIN, top, CONTENT_W, height, 5, theme.get("soft", "#F4F7FB"),
               _blend(theme["accent"], WHITE, 0.82), 0.5)
    page.rect(MARGIN, top, 3, height, theme["accent"])
    y = top + 6
    if label:
        page.text(MARGIN + 12, y, str(label).upper(), 5.6, True,
                  theme.get("accent2", MUTED))
        y += 8
    for line in paragraphs:
        if line:
            page.text(MARGIN + 12, y, line, size, False, TEXT, "nw",
                      max_width=max_width)
        y += line_h
    return top + height


def _draw_continuation_header(page, company, doc, theme, annex=False):
    accent = theme["accent"]
    accent2 = theme["accent2"]
    if theme["minimal"]:
        page.rect(0, 0, A4_W, 5, accent)
        page.line(MARGIN, 48, A4_W - MARGIN, 48, BORDER, 0.7)
        color, muted = TEXT, MUTED
    elif theme.get("header") == "split":
        page.rect(0, 0, A4_W, 48, _blend(accent, WHITE, 0.975))
        page.rect(0, 0, 7, 48, accent)
        page.rect(7, 0, 3, 48, accent2)
        color, muted = TEXT, MUTED
    else:
        page.rect(0, 0, A4_W, 48, accent)
        page.rect(0, 48, A4_W, 2.5, accent2)
        color, muted = WHITE, _blend(accent, WHITE, 0.78)
    name = _printed_name(company) if theme["epure"] else str(company.get("name", "")).upper()
    page.text(MARGIN, 14, name, 8.5, True, color, max_width=255 if theme["epure"] else None)
    title = ("Annexe — conditions & mentions" if annex
             else f"{model.doc_type_label(doc.get('type')).upper()} n° {doc.get('number') or 'brouillon'} — suite")
    page.text(A4_W - MARGIN, 15, title, 7.5, True, color, "ne")
    page.text(MARGIN, 31, ("Suite et fin des mentions obligatoires" if annex
                           else "Détail des lignes et récapitulatif"),
              5.9, False, muted)
    return 62.0


# ---------------------------------------------------------------------------
# blocs de contenu
# ---------------------------------------------------------------------------
def _draw_hero(page, doc, partner, totals, theme, template_name=""):
    accent = theme["accent"]
    accent2 = theme["accent2"]
    label_color = accent2 if not theme["minimal"] else accent
    # Le surtitre n'est imprimé que si l'utilisateur en a saisi un : plus de
    # mention générique « document commercial ».
    if theme.get("tagline"):
        page.text(MARGIN, 112, theme["tagline"], 5.9, True,
                  label_color, "nw", max_width=290)
    title = model.doc_type_label(doc.get("type")).upper()
    page.text(MARGIN, 122, fit_text(title, 300, 21, True), 21, True, TEXT)

    number = str(doc.get("number") or "Brouillon")
    chip_text = "N° " + number
    chip_w = min(210, text_width(chip_text, 7.8, True) + 18)
    page.round(MARGIN, 154, chip_w, 18, 9, accent)
    page.text(MARGIN + chip_w / 2, 158, chip_text, 7.8, True, WHITE, "n")
    date_text = model.fr_date(doc.get("date"))
    page.text(MARGIN + chip_w + 9, 158, date_text, 8, False, MUTED)

    # Carte de droite : validite ou echeance, toujours alignee avec le titre.
    card_x, card_y, card_w, card_h = 344.0, 108.0, 215.0, 64.0
    page.round(card_x, card_y, card_w, card_h, 10, theme["soft"])
    page.rect(card_x, card_y + 12, 3, card_h - 24, accent2)
    if model.is_quote(doc.get("type")):
        page.text(card_x + 13, card_y + 9, "VALIDITÉ DE L'OFFRE", 5.9, True, MUTED)
        page.text(card_x + 13, card_y + 19,
                  model.fr_date(model.quote_validity_date(doc)), 9.5, True, accent)
        page.text(card_x + 13, card_y + 34,
                  "Règlement : " + model.payment_term_for_document(doc, partner) + " (sans date)",
                  5.9, False, MUTED, "nw", max_width=185)
    else:
        if model.is_price_request(doc):
            page.text(card_x + 13, card_y + 9, "RÉPONSE ATTENDUE", 5.9, True, MUTED)
            page.text(card_x + 13, card_y + 19,
                      model.fr_date(model.quote_validity_date(doc)
                                    or doc.get("due_date")) or "—", 9.5, True, accent)
            page.text(card_x + 13, card_y + 34,
                      "Merci de nous adresser votre meilleure offre.",
                      5.9, False, MUTED, "nw", max_width=185)
        else:
            page.text(card_x + 13, card_y + 9, "ÉCHÉANCE DE PAIEMENT", 5.9, True, MUTED)
            page.text(card_x + 13, card_y + 19,
                      model.fr_date(doc.get("due_date")) or "—", 9.5, True, accent)
            page.text(card_x + 13, card_y + 34,
                      "Règlement : " + (doc.get("payment_mode") or "—"),
                      5.9, False, MUTED, "nw", max_width=185)
    page.line(MARGIN, 184, A4_W - MARGIN, 184, accent, 0.9)
    return 194


def _draw_parties(page, dossier, doc, theme, top):
    accent = theme["accent"]
    accent2 = theme["accent2"]
    seller_lines = _party_lines(model.company_legal_identity(dossier, doc))
    partner = dossier.partner(doc.get("partner_id")) or {}
    partner_lines = _party_lines(model.partner_legal_identity(partner))
    count = max(len(seller_lines), len(partner_lines), 3)
    card_h = max(78.0, 27.0 + count * 9.2)
    gap = 11.0
    card_w = (CONTENT_W - gap) / 2
    cards = (
        (MARGIN, theme["soft"], "ACHETEUR" if doc.get("flow") == "purchase" else "VENDEUR",
         seller_lines, accent),
        (MARGIN + card_w + gap, CARD_ALT, "FOURNISSEUR" if doc.get("flow") == "purchase" else "CLIENT",
         partner_lines, accent2),
    )
    for x, fill, title, lines, dot_color in cards:
        page.round(x, top, card_w, card_h, 8, fill, BORDER, 0.55)
        page.rect(x + 13, top + 11, 4, 4, dot_color)
        page.text(x + 21, top + 9, title, 6.0, True, dot_color)
        y = top + 22
        for index, line in enumerate(lines):
            page.text(x + 13, y, line, 8.2 if index == 0 else 6.0,
                      index == 0, TEXT if index == 0 else MUTED,
                      "nw", max_width=card_w - 24)
            y += 9.2 if index else 10.0
    return top + card_h


def _draw_origin_trace(page, dossier, doc, theme, top):
    """Bloc « Transféré de » : toute l'antériorité, avant les lignes.

    Chaque pièce antérieure est nommée avec son numéro, sa date et son
    montant TTC, dans l'ordre chronologique. Les pièces sont relues sur le
    dossier : un document renommé ou revalorisé reste exact.
    """
    trace = model.document_origin_trace(dossier, doc)
    if not trace:
        return top
    accent = theme["accent"]
    accent2 = theme["accent2"]
    row_h = 10.2
    height = 20.0 + row_h * len(trace) + 3.0
    page.round(MARGIN, top, CONTENT_W, height, 7, theme["soft"], BORDER, 0.5)
    page.rect(MARGIN, top + 7, 3.2, height - 14, accent2)
    page.text(MARGIN + 12, top + 6, "TRANSFÉRÉ DE", 6.2, True, accent)
    page.text(A4_W - MARGIN - 10, top + 6,
              f"ANTÉRIORITÉ COMPLÈTE · {len(trace)} PIÈCE" +
              ("S" if len(trace) > 1 else ""), 5.0, True, SOFT_MUTED, "ne")
    y = top + 17
    for entry in trace:
        page.rect(MARGIN + 14, y + 2.6, 2.8, 2.8, accent2)
        label = f"{entry.get('label')} n° {entry.get('number') or 'brouillon'}"
        page.text(MARGIN + 22, y, fit_text(label, 205, 6.5, True),
                  6.5, True, TEXT)
        page.text(MARGIN + 224, y, model.fr_date(entry.get("date")) or "—",
                  5.9, False, MUTED)
        page.text(A4_W - MARGIN - 12, y,
                  (model.money(entry.get("amount_ttc"))
                   if entry.get("amount_known", True) else "—"),
                  6.3, True, accent, "ne")
        y += row_h
    page.text(MARGIN + 22, y - 1,
              "Ce document reprend la suite de cette chaîne ; les pièces "
              "antérieures restent consultables.", 5.2, False, SOFT_MUTED,
              "nw", max_width=CONTENT_W - 40)
    return top + height + 9.0


def _line_caption_lines(line, width=_CAPTION_W, size=_CAPTION_SIZE):
    """Lignes d'une designation, coupees a la largeur de la colonne.

    Un intitule long est replie mot par mot (aucune troncature) ; un retour a
    la ligne explicite dans le libelle est conserve. C'est ce qui permet aux
    dates des sessions de la planification de se placer sous le produit.
    """
    paragraphs = [p for p in str(line.get("caption", "") or "").replace(
        "\r", "").split("\n") if p.strip()]
    lines = []
    for paragraph in paragraphs:
        lines.extend(wrap_text(paragraph, width, size))
    return lines or [""]


def _line_date_lines(line, width=_CAPTION_W - 8, size=_DATE_SIZE):
    """Dates des sessions rattachees a une ligne de facturation planifiee."""
    dates = line.get("planning_dates") or []
    if isinstance(dates, str):
        dates = [dates]
    lines = []
    for value in dates:
        text = str(value or "").strip()
        if not text:
            continue
        lines.extend(wrap_text(_DATE_PREFIX + text, width, size))
    return lines


def _line_type(theme):
    return (8.0, 9.6, 6.7, 8.4) if theme["epure"] else (
        _CAPTION_SIZE, _CAPTION_LINE_H, _DATE_SIZE, _DATE_LINE_H)


def _wrap_detail(value, width, size):
    """Replie aussi les mots longs, les références et les URL."""
    for paragraph in str(value or "").splitlines():
        if not paragraph.strip():
            yield ""
            continue
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if text_width(candidate, size) <= width:
                line = candidate
                continue
            if line:
                yield line
            while text_width(word, size) > width:
                cut = max(1, int(width / size))
                while text_width(word[:cut + 1], size) <= width:
                    cut += 1
                yield word[:cut]
                word = word[cut:]
            line = word
        if line:
            yield line


def _line_content(line, theme):
    stored = line.get("_printed_content")
    if stored is not None:
        return stored
    title_size, title_leading, date_size, date_leading = _line_type(theme)
    captions = (_wrap_detail(line.get("caption"), _CAPTION_W, title_size) if theme["epure"]
                else _line_caption_lines(line, size=title_size))
    result = [(value, title_size, title_leading, False) for value in captions]
    if not result:
        result.append(("", title_size, title_leading, False))
    if theme["epure"]:
        result.extend((value, 7.2, 9.0, True) for value in
                      _wrap_detail(line.get("description"), _CAPTION_W - 8, 7.2))
    result.extend((value, date_size, date_leading, True) for value in _line_date_lines(line, size=date_size))
    return result


def _line_discount_height(line):
    return 7.5 if (not line.get("_printed_continuation") and model.parse_number(line.get("discount"))
                   and model.parse_number(line.get("line_discount_amount")) > 0) else 0


def _line_row_height(line, theme):
    """Hauteur reelle d'une ligne : le texte replie agrandit la ligne."""
    base = float(theme.get("row_h", _ROW_H))
    text_h = sum(leading for _, _, leading, _ in _line_content(line, theme))
    height = max(base, text_h + float(theme.get("row_pad", 7.0)))
    return height + _line_discount_height(line)


def _split_epure_lines(lines, theme, maximum):
    """Découpe uniquement les détails qui occupent plus d'une page."""
    output = []
    for line in lines:
        parts = _line_content(line, theme)
        height = theme["row_pad"] + _line_discount_height(line)
        part, continued = [], False
        for content in parts:
            if part and height + content[2] > maximum:
                output.append({**line, "_printed_content": part, "_printed_continuation": continued})
                part = [("Suite du détail", 7.4, 9.5, False)]
                height, continued = theme["row_pad"] + 9.5, True
            part.append(content)
            height += content[2]
        output.append({**line, "_printed_content": part, "_printed_continuation": continued})
    return output


def _draw_table(page, doc, lines, top, theme):
    accent = theme["accent"]
    epure = theme["epure"]
    row_h = theme["row_h"]
    head_h = float(theme.get("head_h", _TABLE_HEAD_H))
    table_right = A4_W - MARGIN
    # Demande de prix « sans tarif » : les colonnes de prix restent vides,
    # le fournisseur les complète à la main sur le document imprimé.
    no_prices = (model.is_price_request(doc)
                 and not model.price_request_with_prices(doc))
    if theme["table"] in ("band", "accent"):
        head_fill, head_text = accent, WHITE
    else:
        head_fill, head_text = CARD_ALT, TEXT
    page.round(MARGIN, top, CONTENT_W, head_h, 5, head_fill,
               accent if theme["table"] == "line" else None, 0.8)
    heads = (("DÉSIGNATION", MARGIN + 11, "w"), ("QTÉ", 300, "e"),
             ("UNITÉ", 338, "e"), ("PU HT", 395, "e"),
             ("REM.", 438, "e"), ("TVA", 480, "e"),
             ("MONTANT HT", table_right - 10, "e"))
    for label, x, _anchor in heads:
        anchor = "nw" if _anchor == "w" else "ne"
        page.text(x, top + (6.0 if epure else 7.5), label, 6.6 if epure else 5.9,
                  True, head_text, anchor)
    y = top + head_h
    if not lines:
        page.text(MARGIN + 11, y + 14, "Aucune ligne à afficher.", 6.5, False,
                  MUTED, "nw")
        return y + 32, 0
    for index, line in enumerate(lines):
        height = _line_row_height(line, theme)
        if index % 2 == 0 and theme["table"] != "line":
            page.rect(MARGIN, y, CONTENT_W, height, theme["softer"])
        page.line(MARGIN, y, table_right, y,
                  BORDER if index else _blend(accent, WHITE, 0.86), 0.45)
        # Désignation repliée, puis les dates des sessions juste en dessous.
        # Le retrait du haut suit la hauteur réelle de la ligne : une ligne
        # resserrée pour tenir sur une page ne fait jamais déborder le texte
        # sur la ligne suivante.
        parts = _line_content(line, theme)
        text_h = sum(leading for _, _, leading, _ in parts)
        top_pad = min(4.5, max(2.0, height - text_h - 1.2))
        text_y = y + top_pad
        for value, size, leading, subline in parts:
            color = (MUTED if epure else SOFT_MUTED) if subline else TEXT
            page.text(_CAPTION_X + (8 if subline else 0), text_y, value, size, color=color)
            text_y += leading
        if line.get("_printed_continuation"):
            y += height
            continue
        # Les colonnes de valeurs restent alignées sur la première ligne.
        value_y = y + (top_pad if epure else (row_h - 7.4) / 2)
        page.text(300, value_y, (_epure_fr(line.get("qty"), model.qty_text) if epure else model.qty_text(line.get("qty"))),
                  6.7, False, TEXT, "ne")
        page.text(338, value_y, str(line.get("unit", "") or ""),
                  6.4, False, MUTED, "ne")
        page.text(395, value_y,
                  "……………" if no_prices else (_epure_fr(line.get("pu_ht"), model.price_text, 2) if epure else model.price_text(line.get("pu_ht"))),
                  6.7, False, SOFT_MUTED if no_prices else TEXT, "ne")
        discount = model.parse_number(line.get("discount"))
        page.text(438, value_y,
                  "-" if no_prices else
                  ((model.number_fr(discount, 1) + " %") if discount else "—"),
                  6.4, False, SOFT_MUTED if no_prices else (MUTED if not discount else TEXT), "ne")
        discount_amount = model.parse_number(line.get("line_discount_amount"))
        if discount and discount_amount > 0 and not no_prices:
            # Le détail de la remise de ligne est imprimé sous la désignation,
            # sans élargir le tableau : le pied reprend le total par ligne.
            page.text(MARGIN + 11, y + height - 7.2,
                      f"Remise {model.number_fr(discount, 1)} % : "
                      f"-{_print_money(discount_amount, theme)}",
                      4.7, False, SOFT_MUTED, "nw", max_width=190)
        page.text(480, value_y,
                  "" if no_prices else
                  (model.number_fr(line.get("vat_rate"), 1) + " %"),
                  6.7, False, TEXT, "ne")
        page.text(table_right - 10, value_y,
                  "……………" if no_prices else _print_money(line.get("amount_ht"), theme),
                  6.8, True, SOFT_MUTED if no_prices else TEXT, "ne")
        y += height
    page.line(MARGIN, y, table_right, y, _blend(accent, WHITE, 0.80), 0.8)
    return y, len(lines)


def _payment_rows(doc, partner, theme, settings):
    rows = []
    rows.append(("Mode", doc.get("payment_mode") or "—"))
    if model.is_quote(doc.get("type")):
        rows.append(("Validité", model.fr_date(model.quote_validity_date(doc)) or "—"))
        rows.append(("Condition", model.payment_term_for_document(doc, partner)))
    else:
        # L'échéance passe avant la condition : dans la colonne de gauche,
        # partagée avec le détail des réductions, les deux premières lignes
        # restent lisibles même sur une pièce courte.
        rows.append(("Échéance", model.fr_date(doc.get("due_date")) or "—"))
        rows.append(("Condition", model.payment_term_for_document(doc, partner)))
    if theme.get("show_bank", True) and (settings.get("documents") or {}).get(
            "show_bank_details", True):
        company = settings.get("company") or {}
        if company.get("iban"):
            rows.append(("IBAN", company.get("iban", "")))
        if company.get("bic"):
            rows.append(("BIC", company.get("bic", "")))
    return rows


def _draw_payment_card(page, doc, partner, totals, top, height, theme, settings):
    accent = theme["accent"]
    epure = theme["epure"]
    x, w = MARGIN, 290.0
    page.round(x, top, w, height, 8, theme["softer"] if epure else CARD_ALT,
               theme["line"] if epure else BORDER, 0.55)
    page.text(x + 14, top + 9, "RÈGLEMENT" if epure else "RÈGLEMENT & COORDONNÉES",
              7.2 if epure else 5.9, True, accent if epure else MUTED)
    y = top + 23
    max_y = top + height - 15
    for label, value in _payment_rows(doc, partner, theme, settings):
        if y + 9 > max_y:
            break
        page.text(x + 14, y, label.upper(), 6.3 if epure else 5.1, True,
                  MUTED if epure else SOFT_MUTED)
        page.text(x + 74, y, str(value), 7.6 if epure else 6.2, False,
                  TEXT, "nw", max_width=w - 86)
        y += 12.0
    if theme.get("signature"):
        page.line(x + 14, top + height - 16, x + 122, top + height - 16,
                  _blend(accent, WHITE, 0.55), 0.6)
        page.text(x + 14, top + height - 14, theme.get("signature_label"),
                  5.4, False, MUTED, "nw", max_width=180)
    else:
        page.text(x + 14, top + height - 12, "Merci de votre confiance.", 5.7, False,
                  accent, "nw", max_width=w - 28, italic=True)


def _draw_offer_card(page, doc, top, theme):
    """Cadre « Votre offre » d'une demande de prix sans tarif.

    Aucun prix n'est imprimé : le fournisseur chiffre les lignes du tableau
    puis complète ici ses prix, son délai et la validité de son offre.
    """
    accent = theme["accent"]
    page.round(MARGIN, top, CONTENT_W, 58, 8, CARD_ALT, BORDER, 0.55)
    page.text(MARGIN + 14, top + 9, "VOTRE OFFRE", 6.0, True, accent)
    page.text(MARGIN + 14, top + 22,
              "Prix unitaire HT : ________________________     "
              "Total HT : ________________________", 6.6, False, TEXT)
    page.text(MARGIN + 14, top + 34,
              "Délai de livraison : ______________________     "
              "Validité de l'offre : ______________", 6.6, False, TEXT)
    page.text(MARGIN + 14, top + 46,
              "Date, cachet et signature du fournisseur : "
              "______________________________________________", 6.6, False, TEXT)
    return top + 58


def _draw_totals(page, totals, top, theme):
    accent = theme["accent"]
    epure = theme["epure"]
    rows = _invoice_totals_rows(totals)
    height = _totals_height(rows)
    x = A4_W - MARGIN - 215
    w = 215
    page.round(x, top, w, height, 8, theme["softer"] if epure else CARD_ALT,
               theme["line"] if epure else BORDER, 0.55)
    page.text(x + 13, top + 9, "RÉCAPITULATIF", 7.2 if epure else 5.9,
              True, accent if epure else MUTED)
    y = top + 24
    for label, value, bold in rows:
        page.text(x + 13, y, label, 8.0 if epure else 6.9, bold, TEXT if bold else MUTED)
        page.text(x + w - 13, y, _print_money(value, theme), 8.4 if epure else 7.2, bold,
                  TEXT if bold else MUTED, "ne")
        y += 12.5
    net_y = top + height - 30
    page.round(x + 7, net_y, w - 14, 24, 6, accent if epure else theme["soft"])
    net_color = WHITE if epure else accent
    page.text(x + 15, net_y + 7, "Net à payer", 8.2, True, net_color)
    page.text(x + w - 15, net_y + 6, _print_money(totals.get("net_to_pay"), theme),
              12.0 if epure else 10.2, True, net_color, "ne")
    return top + height


def _wrapped_notes(notes, width, size=_NOTES_SIZE):
    groups = []
    for note in notes:
        lines = wrap_text("• " + str(note), width, size)
        if lines:
            groups.append(lines)
    return groups


def _pack_notes(groups, columns, max_lines):
    """Repartit des notes entieres par colonne, sans couper une phrase.

    Une note exceptionnellement longue est decoupee en troncons de la hauteur
    d'une colonne ; les notes qui ne tiennent pas sont renvoyees pour une page
    d'annexe.
    """
    chunks = []
    for group in groups:
        group = list(group)
        while len(group) > max_lines:
            chunks.append(group[:max_lines])
            group = group[max_lines:]
        if group:
            chunks.append(group)
    packed = [[] for _ in range(columns)]
    col, used, index = 0, 0, 0
    while index < len(chunks):
        group = chunks[index]
        if used + len(group) > max_lines:
            col += 1
            used = 0
            if col >= columns:
                break
        packed[col].extend(group)
        used += len(group)
        index += 1
    return packed, chunks[index:]


def _draw_notes(page, groups, top, theme, title="CONDITIONS & MENTIONS OBLIGATOIRES",
                divider=True):
    accent = theme["accent"]
    size, leading = (7.2, 9.5) if theme["epure"] else (_NOTES_SIZE, _NOTES_LINE_H)
    max_lines = int((CONTENT_BOTTOM - (top + 14)) // leading)
    if max_lines < 1:
        return groups
    if divider:
        page.line(MARGIN, top - 10, A4_W - MARGIN, top - 10, BORDER, 0.6)
    page.text(MARGIN, top, title, 7.6 if theme["epure"] else 6.2, True, accent)
    col_gap = 18
    col_w = (CONTENT_W - col_gap) / 2
    packed, leftover = _pack_notes(groups, 2, max_lines)
    for index, lines in enumerate(packed):
        x = MARGIN + index * (col_w + col_gap)
        y = top + 15
        for line in lines:
            page.text(x, y, line, size, False, MUTED, "nw", max_width=col_w)
            y += leading
    return leftover


def _notes_height(groups, leading=_NOTES_LINE_H):
    total = sum(len(group) for group in groups)
    return 15 + max(1, math.ceil(total / 2.0)) * leading


# ---------------------------------------------------------------------------
# composition
# ---------------------------------------------------------------------------
def _cgv_theme(template=None):
    theme = _theme(template or {"name": "CGV", "accent": "#14263D"})
    theme["footer"] = "plain"
    theme["show_bank"] = False
    theme["footer_note"] = "CGV"
    return theme


def cgv_pages(dossier, doc=None, template=None):
    """Pages A4 des conditions générales de vente.

    Le texte vient de `model.cgv_text` (Paramètres → CGV) : la première page
    porte l'identité de la société, les suivantes un rappel « suite ». Les
    paragraphes sont repliés à la largeur utile et les titres d'article sont
    détachés pour rester lisibles à l'impression.
    """
    company = dossier.company or {}
    theme = _cgv_theme(template)
    title = str(model.cgv_settings(dossier).get("title")
                or "Conditions générales de vente").upper()
    text = model.cgv_text(dossier)
    blocks = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if not blocks and line.upper().startswith("CONDITIONS GÉNÉRALES"):
            continue
        if line.lower().startswith("article "):
            blocks.append(("heading", line))
        else:
            blocks.append(("body", line))
    pages = []

    def new_page(first):
        page = Page("first" if first else "annex")
        if first:
            page.text(MARGIN, 42, str(company.get("name") or ""), 13, True,
                      theme["accent"], max_width=CONTENT_W)
            identity = " · ".join(part for part in (
                f"SIRET {company.get('siret')}" if company.get("siret") else "",
                str(company.get("rcs") or ""),
                "NDA " + str(company.get("nda") or "") if company.get("nda") else "",
                "TVA " + str(company.get("vat_number") or "")
                if company.get("vat_number") else "") if part)
            page.text(MARGIN, 60, identity, 6.2, False, MUTED, max_width=CONTENT_W)
            page.text(MARGIN, 82, title, 12, True, theme["accent"],
                      max_width=CONTENT_W)
            page.line(MARGIN, 100, A4_W - MARGIN, 100, theme["accent"], 1.1)
            return page, 116.0
        page.text(MARGIN, 44, str(company.get("name") or ""), 8.4, True,
                  theme["accent"], max_width=CONTENT_W)
        page.text(MARGIN, 57, title + " — suite", 7.4, True, theme["accent"])
        page.line(MARGIN, 68, A4_W - MARGIN, 68, BORDER, 0.6)
        return page, 80.0

    page, y = new_page(True)
    pages.append(page)
    width = CONTENT_W
    for kind, value in blocks:
        size = 7.4 if kind == "heading" else 6.9
        leading = 10.0 if kind == "heading" else 9.1
        gap_before = 8.0 if kind == "heading" else 4.0
        lines = wrap_text(value, width, size, kind == "heading")
        needed = gap_before + len(lines) * leading
        if y + needed > CONTENT_BOTTOM - 8:
            page, y = new_page(False)
            pages.append(page)
            gap_before = 0.0
        y += gap_before
        for chunk in lines:
            page.text(MARGIN, y, chunk, size, kind == "heading",
                      theme["accent"] if kind == "heading" else TEXT,
                      max_width=width)
            y += leading
    return pages


def build_cgv_pages(dossier, doc=None):
    """CGV seules, prêtes pour l'aperçu, le PDF ou l'impression."""
    theme = _cgv_theme()
    company = dossier.company or {}
    pages = cgv_pages(dossier, doc)
    total = len(pages)
    education = model.education_enabled(dossier)
    for index, page in enumerate(pages, 1):
        _draw_footer(page, index, total, company, dossier.settings or {},
                     education, theme)
    return pages


def _paginate_chunks(lines, heights, first_full, cont_full, cont_last, total):
    """Répartit les lignes sur le nombre minimal de pages, à hauteur égale.

    L'ancienne pagination remplissait la dernière page à l'envers : une pièce
    de trois lignes pouvait laisser une première page presque vide et tout le
    reste sur la seconde. On calcule d'abord le nombre minimal de pages, puis
    on répartit les lignes équitablement ; la dernière page garde la place du
    pied de document. Aucune page intermédiaire n'est laissée à moitié vide.
    """
    count = 2
    capacity = first_full + cont_last
    while capacity < total - 0.01 and count < len(lines):
        count += 1
        capacity = first_full + cont_full * (count - 2) + cont_last
    count = max(1, min(count, len(lines)))
    caps = ([first_full] + [cont_full] * (count - 2) + [cont_last]
            if count > 1 else [first_full])
    chunks, offset, remaining = [], 0, total
    for index in range(count):
        left = count - index
        if left == 1:
            take = len(lines) - offset
        else:
            rest_cap = sum(caps[index + 1:])
            minimum = max(0.0, remaining - rest_cap)
            target = remaining / left
            cap = caps[index]
            used, take = 0.0, 0
            while offset + take < len(lines):
                height = heights[offset + take]
                if used + height > cap + 0.01:
                    break
                if used >= minimum - 0.01 and used >= target - 0.01:
                    break
                used += height
                take += 1
            take = max(1, take)
            take = min(take, len(lines) - offset - (left - 1))
            take = max(1, take)
        chunks.append(lines[offset:offset + take])
        remaining -= sum(heights[offset:offset + take])
        offset += take
    return chunks


def _paginate_epure(lines, heights, first_full, cont_full, cont_last):
    remaining = sum(heights)
    chunks = []
    offset = 0
    while offset < len(lines):
        if chunks and remaining <= cont_last + 0.01:
            return [*chunks, lines[offset:]]
        capacity = first_full if not chunks else cont_full
        end, used = offset, 0.0
        while end < len(lines) and used + heights[end] <= capacity + 0.01:
            if end == len(lines) - 1 and end > offset:
                break
            used += heights[end]
            end += 1
        if end == offset and chunks:
            raise ValueError("Le détail de la pièce dépasse la hauteur utile d’une page.")
        chunks.append(lines[offset:end])
        remaining -= used
        offset = end
    # Une ligne indivisible peut occuper seule la place des totaux.
    return [*chunks, []]


def build_document_pages(dossier, doc, totals=None, template_override=None, *, epure=False, logo=None):

    """Construit les pages A4 d'une piece commerciale.

    Le pied de page est ajoute en dernier sur chaque page, a une position
    strictement fixe (FOOTER_TOP). Les lignes sont paginees : la premiere page
    contient l'en-tete, les parties et le debut du tableau ; les suivantes
    reprennent un en-tete compact. Les totaux et les mentions se placent sur la
    derniere page, au-dessus du pied fixe.

    `template_override` sert a l'editeur de modeles : il montre le brouillon
    en cours sans l'enregistrer ni le rattacher au document.
    """
    totals = totals if isinstance(totals, dict) else dossier.recalc(doc)
    settings = dossier.settings or {}
    company = dossier.company
    partner = dossier.partner(doc.get("partner_id")) or {}
    template = (model.normalise_template(template_override)
                if template_override else model.document_template(doc, settings))
    if epure and template["builtin"]:
        template = {**template, "accent": "#243C34", "accent2": "#527B68",
                    "header": "minimal", "table": "accent", "footer": "plain"}
    theme = _theme(template, epure)
    education = model.education_enabled(dossier)
    lines = list(doc.get("lines") or [])
    if model.formation_vat(doc):
        lines = [{**line, "vat_rate": 0.0} for line in lines]
    # Demande de prix « sans tarif » : ni totaux, ni TVA, ni règlement.
    no_prices = (model.is_price_request(doc)
                 and not model.price_request_with_prices(doc))

    total_rows = _invoice_totals_rows(totals) if not no_prices else []
    totals_h = _totals_height(total_rows) if not no_prices else 0
    # Le pied de document réunit trois blocs sur la dernière page : le
    # récapitulatif à droite, le détail des réductions et le règlement à
    # gauche, puis le tableau de TVA sur toute la largeur. La hauteur réservée
    # dans la pagination est celle de cet ensemble, jamais celle des seuls
    # totaux, pour qu'aucun bloc ne chevauche les mentions légales.
    detail = not no_prices and (not epure or any(row.get("key") not in
        {"amount_ht", "vat", "amount_ttc", "deposit", "net_to_pay"} for row in totals.get("breakdown", [])))
    discount_h = _discount_detail_height(doc, totals) if detail else 0
    exempt_note = model.vat_exemption_note(dossier, doc)
    vat_h = 0 if no_prices else _vat_table_height(totals, exempt_note)
    payment_h = (38 + 12 * len(_payment_rows(doc, partner, theme, settings))) if epure else 60
    left_h = discount_h
    if theme["show_payment_card"]:
        left_h += (8 if discount_h else 0) + payment_h
    left_top_h = 58 if no_prices else max(totals_h, left_h if epure else discount_h + 8 + payment_h)
    footer_h = (left_top_h if no_prices else left_top_h + 10 + vat_h)
    notes = [str(note) for note in model.legal_notes(dossier, doc) if str(note or "").strip()
             and not (exempt_note and model.is_vat_exemption_mention(note))]
    footer_extra = str(company.get("doc_footer_text") or "").strip()
    if footer_extra:
        notes.append(footer_extra)
    note_groups = _wrapped_notes(notes, (CONTENT_W - 18) / 2, 7.2 if epure else _NOTES_SIZE)
    notes_h = _notes_height(note_groups, 9.5 if epure else _NOTES_LINE_H)

    # Pages : on reserve sur la derniere page la place des totaux et d'un
    # bloc de mentions lisible. Le reste des lignes remplit les pages.
    cont_top = 62.0
    first_page = Page("first")
    if epure:
        parties_bottom = _draw_epure_head(first_page, dossier, doc, partner, theme, logo)
    else:
        _draw_header(first_page, company, doc, settings, theme)
        table_top = _draw_hero(first_page, doc, partner, totals, theme, template["name"])
        parties_bottom = _draw_parties(first_page, dossier, doc, theme, table_top)
    # Texte libre d'en-tête, saisi dans Paramètres société : il se place sous
    # les parties et avant le détail des lignes, sans jamais recouvrir le
    # tableau (la hauteur du bloc décale le tableau).
    header_extra = str(company.get("doc_header_text") or "").strip()
    if header_extra:
        parties_bottom = _draw_free_text(first_page, header_extra,
                                         parties_bottom + 8, theme)
    # L'antériorité complète est présentée AVANT le détail des lignes.
    table_top = _draw_origin_trace(first_page, dossier, doc, theme, parties_bottom + 12)
    table_top += 4

    # Hauteur disponible pour le tableau sur une page qui porte les totaux.
    # La reserve des mentions ne garde que leur hauteur reelle (plus une
    # petite respiration) : l'ancien minimum fixe de 76 pt laissait une bande
    # vide sous les totaux et poussait des lignes sur une seconde page alors
    # qu'elles tenaient sur la premiere.
    totals_gap = 13.0 if epure else 22.0
    notes_gap = 18.0 if epure else 26.0
    notes_reserve = min(notes_h + 6.0, 150.0) if epure and note_groups else (
        0.0 if epure else max(34.0, min(notes_h + 6.0, 150.0)))

    def _caps(variant, gap_totals, gap_notes):
        """Hauteurs utiles du tableau : premiere/continuation, avec/sans pied."""
        head = float(variant.get("head_h", _TABLE_HEAD_H))
        bottom = (CONTENT_BOTTOM - gap_totals - footer_h - gap_notes
                  - notes_reserve)
        return (
            max(0.0, bottom - (table_top + head)),
            max(0.0, CONTENT_BOTTOM - 4 - (table_top + head)),
            max(0.0, bottom - (cont_top + head)),
            max(0.0, CONTENT_BOTTOM - 4 - (cont_top + head)),
        )

    # « Une page si possible » : on essaie d'abord la presentation normale,
    # puis on resserre progressivement les lignes, le titre du tableau et les
    # ecarts du pied. On garde le premier reglage qui tient sur une seule
    # page, donc une piece courte garde toute sa respiration.
    fit_levels = (
        (1.00, 22.0, 26.0, _TABLE_HEAD_H, 7.0),
        (0.96, 19.0, 22.0, 21.0, 6.4),
        (0.92, 17.0, 19.0, 20.0, 5.8),
        (0.88, 15.0, 17.0, 19.0, 5.2),
        (0.84, 13.0, 15.0, 18.0, 4.6),
        (0.80, 12.0, 13.0, 17.5, 4.0),
        (0.76, 11.0, 12.0, 17.0, 3.6),
    )
    if epure:
        fit_levels = ((1.0, 13.0, 18.0, 21.0, 7.0), (0.9, 11.0, 16.0, 19.0, 5.2),
                      (0.8, 10.0, 15.0, 17.0, 3.8))
    line_heights = [_line_row_height(line, theme) for line in lines]
    single_page = False
    for scale, gap_totals, gap_notes, head_h, row_pad in fit_levels:
        variant = dict(theme)
        variant["row_h"] = max(11.2, round(theme["row_h"] * scale, 2))
        variant["head_h"] = head_h
        variant["row_pad"] = row_pad
        heights = [_line_row_height(line, variant) for line in lines]
        caps = _caps(variant, gap_totals, gap_notes)
        if sum(heights) <= caps[0] + 0.01:
            theme, line_heights = variant, heights
            totals_gap, notes_gap = gap_totals, gap_notes
            single_page = True
            break

    first_cap_last, first_cap_full, cont_cap_last, cont_cap_full = _caps(
        theme, totals_gap, notes_gap)

    # Hauteur reelle de chaque ligne : un intitule replie ou les dates d'une
    # facture de planification prennent plusieurs lignes. La pagination suit
    # donc les hauteurs, pas un nombre fixe de lignes par page.
    total_height = sum(line_heights)
    if single_page or total_height <= first_cap_last + 0.01:
        chunks = [lines]
    elif epure:
        maximum = min(cont_cap_full, cont_cap_last, first_cap_full if first_cap_full >= 80 else cont_cap_full)
        lines = _split_epure_lines(lines, theme, max(80, maximum))
        heights = [_line_row_height(line, theme) for line in lines]
        chunks = _paginate_epure(lines, heights, first_cap_full, cont_cap_full, cont_cap_last)
    else:
        chunks = _paginate_chunks(lines, line_heights, first_cap_full,
                                  cont_cap_full, cont_cap_last, total_height)
    if not chunks:
        chunks = [[]]

    pages = []
    for index, page_lines in enumerate(chunks):
        if index == 0:
            page = first_page
            top = table_top
        else:
            page = Page("continuation")
            _draw_continuation_header(page, company, doc, theme)
            top = cont_top
        pages.append(page)
        table_bottom = top
        if page_lines or not epure or not lines:
            table_bottom, _count = _draw_table(page, doc, page_lines, top, theme)

        if index < len(chunks) - 1:
            page.text(A4_W - MARGIN, CONTENT_BOTTOM - 6, "Suite page suivante  ›",
                      5.6, False, SOFT_MUTED, "ne")
            continue

        # Derniere page : récapitulatif, détail des réductions, règlement,
        # tableau de TVA, puis mentions — tous ancrés au-dessus du pied fixe.
        totals_top = table_bottom + totals_gap
        if no_prices:
            vat_bottom = _draw_offer_card(page, doc, totals_top, theme)
        else:
            _draw_totals(page, totals, totals_top, theme)
            discount_bottom = (_draw_discount_detail(page, doc, totals, totals_top, 280.0, theme)
                               if detail else totals_top)
            if theme.get("show_payment_card", True):
                payment_top = discount_bottom + (8 if detail else 0)
                payment_height = payment_h if epure else max(48.0, left_top_h - discount_h - 8)
                _draw_payment_card(page, doc, partner, totals,
                                   payment_top, payment_height, theme, settings)
            vat_top = totals_top + left_top_h + 10
            vat_bottom = _draw_vat_table(page, totals, vat_top, theme, exempt_note)
        residual_groups = note_groups
        if residual_groups:
            notes_top = vat_bottom + notes_gap
            if not epure:
                notes_top = min(max(notes_top, CONTENT_BOTTOM - notes_h), CONTENT_BOTTOM - 24)
            residual_groups = _draw_notes(page, residual_groups, notes_top, theme)
        # Mentions restantes : annexes, egalement avec un pied fixe.
        while residual_groups:
            annex = Page("annex")
            _draw_continuation_header(annex, company, doc, theme, annex=True)
            pages.append(annex)
            residual_groups = _draw_notes(
                annex, residual_groups, 72.0, theme,
                title="ANNEXE — CONDITIONS & MENTIONS (suite)", divider=False)

    # Les conditions générales de vente, lorsqu'elles sont demandées à
    # l'impression, suivent la pièce en annexe : même pied de page et même
    # pagination, donc le PDF et l'aperçu restent identiques.
    flow = doc.get("flow") or ("purchase" if int(doc.get("type", 0) or 0) >= 20
                               else "sale")
    if doc.get("attach_cgv") and flow == "sale":
        pages.extend(cgv_pages(dossier, doc, template))

    total_pages = len(pages)
    for index, page in enumerate(pages, 1):
        if education:
            page.watermark = "ÉDUCATION"
        _draw_footer(page, index, total_pages, company, settings, education, theme)
    return pages


# ---------------------------------------------------------------------------
# ecriture PDF
# ---------------------------------------------------------------------------
def _pdf_rgb(color):
    color = str(color or TEXT).lstrip("#")
    try:
        return tuple(int(color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return (0.11, 0.17, 0.23)


def pages_to_pdf(pages, logo=None):
    """Assemble une suite de Page en PDF A4 (meme rendu que l'apercu Tk).

    `logo` est un dictionnaire prepare par l'appelant (largeur, hauteur,
    donnees, filtre, espace colorimetrique) ; None laisse les images de cote.
    """

    def esc(value):
        # Les flux PDF sont ecrits en latin-1, mais les octets doivent suivre
        # l'encodage WinAnsi des polices : on passe par cp1252 puis on relit
        # octet par octet pour conserver 0x80 (€) et 0x9C (oe).
        raw = str(value or "").encode("cp1252", "replace")
        value = raw.decode("latin-1")
        return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def render_page(page):
        content = []
        if page.watermark:
            content.append("0.905 0.918 0.936 rg")
            content.append(f"BT /F2 54 Tf 0.866 0.5 -0.5 0.866 150 360 Tm "
                           f"({esc(page.watermark)}) Tj ET")

        def put(x, y, value, size, bold, color, anchor="nw", italic=False):
            value = str(value or "")
            if not value:
                return
            width = text_width(value, size, bold)
            if anchor == "ne":
                x -= width
            elif anchor == "n":
                x -= width / 2.0
            baseline = A4_H - (float(y) + float(size) * 0.80)
            r, g, b = _pdf_rgb(color)
            font = "F2" if bold else ("F3" if italic else "F1")
            content.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
            content.append(f"BT /{font} {float(size):.2f} Tf 1 0 0 1 "
                           f"{float(x):.2f} {baseline:.2f} Tm ({esc(value)}) Tj ET")

        def rect(x, y, w, h, fill, stroke=None, width=0.6):
            r, g, b = _pdf_rgb(fill)
            content.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
            yb = A4_H - (float(y) + float(h))
            if stroke:
                sr, sg, sb = _pdf_rgb(stroke)
                content.append(f"{sr:.3f} {sg:.3f} {sb:.3f} RG "
                               f"{float(width):.2f} w")
                content.append(f"{float(x):.2f} {yb:.2f} {float(w):.2f} "
                               f"{float(h):.2f} re B")
            else:
                content.append(f"{float(x):.2f} {yb:.2f} {float(w):.2f} "
                               f"{float(h):.2f} re f")

        def line(x1, y1, x2, y2, color, width=0.6):
            r, g, b = _pdf_rgb(color)
            content.append(f"{r:.3f} {g:.3f} {b:.3f} RG {float(width):.2f} w")
            content.append(f"{float(x1):.2f} {A4_H - float(y1):.2f} m "
                           f"{float(x2):.2f} {A4_H - float(y2):.2f} l S")

        def rounded(x, y, w, h, radius, fill, stroke=None, width=0.6):
            r = max(0.0, min(float(radius), float(w) / 2.0, float(h) / 2.0))
            if r <= 0.2:
                rect(x, y, w, h, fill, stroke, width)
                return
            yb = A4_H - (float(y) + float(h))
            k = 0.5522847498 * r
            x, y, w, h = float(x), float(y), float(w), float(h)
            path = [
                f"{x + r:.2f} {yb:.2f} m",
                f"{x + w - r:.2f} {yb:.2f} l",
                f"{x + w - r + k:.2f} {yb:.2f} {x + w:.2f} {yb + r - k:.2f} "
                f"{x + w:.2f} {yb + r:.2f} c",
                f"{x + w:.2f} {yb + h - r:.2f} l",
                f"{x + w:.2f} {yb + h - r + k:.2f} {x + w - r + k:.2f} "
                f"{yb + h:.2f} {x + w - r:.2f} {yb + h:.2f} c",
                f"{x + r:.2f} {yb + h:.2f} l",
                f"{x + r - k:.2f} {yb + h:.2f} {x:.2f} {yb + h - r + k:.2f} "
                f"{x:.2f} {yb + h - r:.2f} c",
                f"{x:.2f} {yb + r:.2f} l",
                f"{x:.2f} {yb + r - k:.2f} {x + r - k:.2f} {yb:.2f} "
                f"{x + r:.2f} {yb:.2f} c",
                "h",
            ]
            if fill:
                fr, fg, fb = _pdf_rgb(fill)
                content.append(f"{fr:.3f} {fg:.3f} {fb:.3f} rg")
            if stroke:
                sr, sg, sb = _pdf_rgb(stroke)
                content.append(f"{sr:.3f} {sg:.3f} {sb:.3f} RG "
                               f"{float(width):.2f} w")
            content.append(" ".join(path) + (" B" if fill and stroke else
                                             " f" if fill else " S"))

        for op in page.ops:
            kind = op.get("op")
            if kind == "rect":
                rect(op["x"], op["y"], op["w"], op["h"], op.get("fill") or WHITE,
                     op.get("stroke"), op.get("width") or 0.6)
            elif kind == "round":
                rounded(op["x"], op["y"], op["w"], op["h"], op.get("r", 6),
                        op.get("fill") or WHITE, op.get("stroke"),
                        op.get("width") or 0.6)
            elif kind == "line":
                line(op["x1"], op["y1"], op["x2"], op["y2"],
                     op.get("color") or BORDER, op.get("width") or 0.6)
            elif kind == "text":
                put(op["x"], op["y"], op.get("text", ""), op.get("size", 7),
                    bool(op.get("bold")), op.get("color") or TEXT,
                    op.get("anchor", "nw"), bool(op.get("italic")))
            elif kind == "image" and logo:
                factor = min(op["w"] / float(logo["width"]),
                             op["h"] / float(logo["height"]), 1.0)
                iw, ih = logo["width"] * factor, logo["height"] * factor
                ix = float(op["x"]) + (float(op["w"]) - iw) / 2.0
                iy = float(op["y"]) + (float(op["h"]) - ih) / 2.0
                content.append(f"q {iw:.2f} 0 0 {ih:.2f} {ix:.2f} "
                               f"{A4_H - iy - ih:.2f} cm /Im1 Do Q")
        return "\n".join(content).encode("latin-1", "replace")

    streams = [render_page(page) for page in pages]
    count = len(streams)
    logo_num = 6 if logo else None
    first_page = 7 if logo else 6
    page_nums = [first_page + 2 * index for index in range(count)]
    kids = " ".join(f"{number} 0 R" for number in page_nums)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique /Encoding /WinAnsiEncoding >>",
    ]
    if logo:
        header = (f"<< /Type /XObject /Subtype /Image /Width {logo['width']} "
                  f"/Height {logo['height']} /ColorSpace {logo['colorspace']} "
                  f"/BitsPerComponent 8 /Filter {logo['filter']} "
                  f"/Length {len(logo['data'])} >>\nstream\n").encode("ascii")
        objects.append(header + logo["data"] + b"\nendstream")
    for index, stream in enumerate(streams):
        page_num = first_page + 2 * index
        content_num = page_num + 1
        xobject = f" /XObject << /Im1 {logo_num} 0 R >>" if logo else ""
        resources = (f"<< /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >>"
                     f"{xobject} >>")
        objects.append(
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
             f"/Resources {resources} /Contents {content_num} 0 R >>").encode("ascii"))
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
                       + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode("ascii")
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode("ascii")
    return bytes(out)
