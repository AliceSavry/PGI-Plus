# -*- coding: utf-8 -*-
"""Écriture de classeurs Excel (.xlsx) sans dépendance externe.

Le format XLSX est un ensemble de parties XML rangées dans une archive ZIP.
Ce module écrit le sous-ensemble nécessaire à Gestion Plus et à Gridcraft :
plusieurs feuilles, en-têtes stylés, largeurs de colonnes, figeage de la
première ligne, filtre automatique, formats de nombres (€, %, date, quantité),
lignes alternées, formules avec leur valeur calculée, et mise en page A4
paysage.

Aucun paquet Python supplémentaire n'est requis : `zipfile` et `xml` suffisent.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import zipfile
from xml.sax.saxutils import escape

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
%s
</Types>"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

WORKBOOK_HEAD = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<fileVersion appName="xl" lastEdited="7" lowestEdited="7" rupBuild="9303"/>
<workbookPr defaultThemeVersion="166925"/>
<bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="15000"/></bookViews>
<sheets>%s</sheets>
<calcPr calcId="191029" fullCalcOnLoad="1"/>
</workbook>"""

WORKBOOK_RELS_HEAD = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
%s
</Relationships>"""

CORE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/"
 xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dc:creator>Gestion Plus</dc:creator>
<cp:lastModifiedBy>Gestion Plus</cp:lastModifiedBy>
<dc:title>%s</dc:title>
<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created>
<dcterms:modified xsi:type="dcterms:W3CDTF">%s</dcterms:modified>
</cp:coreProperties>"""

APP = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
 xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
<Application>Gestion Plus</Application>
<DocSecurity>0</DocSecurity>
<ScaleCrop>false</ScaleCrop>
<Company>Gestion Plus</Company>
<AppVersion>1.0</AppVersion>
</Properties>"""

# Identifiants de formats de nombres intégrés ou personnalisés.
NUM_FORMATS = {
    "general": 0,
    "text": 0,
    "integer": 1,          # 0
    "number": 167,         # #,##0.00
    "quantity": 166,       # #,##0.###
    "money": 164,          # #,##0.00 €
    "percent": 10,         # 0.00%
    "date": 165,           # dd/mm/yyyy
    "datetime": 168,       # dd/mm/yyyy hh:mm
    "time": 169,           # hh:mm
}

CUSTOM_FORMATS = [
    (164, '#,##0.00\\ "€"'),
    (165, "dd/mm/yyyy"),
    (166, "#,##0.###"),
    (167, "#,##0.00"),
    (168, "dd/mm/yyyy hh:mm"),
    (169, "hh:mm"),
]

NAVY = "FF14263D"
ORANGE = "FFF5821F"
BORDER_COLOR = "FFDCE3EB"
BAND = "FFF2F5F9"
TOTAL_FILL = "FFFFF1E2"
WHITE = "FFFFFFFF"
TEXT = "FF1D2B3A"
MUTED = "FF6F7F91"


def column_letters(index):
    """0 -> A, 25 -> Z, 26 -> AA."""
    index = int(index)
    letters = ""
    while True:
        index, rest = divmod(index, 26)
        letters = chr(65 + rest) + letters
        if index == 0:
            return letters


def is_date(value):
    return isinstance(value, (dt.date, dt.datetime))


def excel_serial(value):
    """Date -> numéro de série Excel (base 1899-12-30)."""
    if isinstance(value, dt.datetime):
        value = value.date()
    base = dt.date(1899, 12, 30)
    return (value - base).days


def _number(value):
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        try:
            if value != value or value in (float("inf"), float("-inf")):
                return 0
            return value
        except Exception:
            return 0
    return 0


def _clean_text(value):
    # Les caractères de contrôle ne sont pas admis dans le XML d'Excel.
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))
    return text


def _attr(value):
    return escape(_clean_text(value), {'"': "&quot;"})


def _sanitize_sheet_name(value, used):
    name = re.sub(r"[\[\]:*?/\\]", "-", str(value or "Feuille")).strip()
    name = name[:31] or "Feuille"
    base = name
    n = 2
    while name.lower() in used:
        suffix = f" ({n})"
        name = (base[:31 - len(suffix)] + suffix)
        n += 1
    used.add(name.lower())
    return name


class StyleRegistry:
    """Fabrique les styles de cellule et leurs index XF."""

    def __init__(self):
        self.fonts = []
        self.fills = []
        self.borders = []
        self.xfs = []
        self._font_ids = {}
        self._fill_ids = {}
        self._border_ids = {}
        self._xf_ids = {}
        self._add_font({"size": 11, "color": TEXT, "name": "Calibri"})
        self._add_fill("none", None)
        self._add_fill("gray125", None)
        self._add_border(False, BORDER_COLOR)
        # Style par défaut.
        self._xf(font=0, fill=0, border=0, numfmt=0, align="", wrap=False)

    # -- listes -----------------------------------------------------------
    def _add_font(self, spec):
        font = {
            "size": spec.get("size", 11),
            "color": spec.get("color", TEXT),
            "bold": bool(spec.get("bold")),
            "italic": bool(spec.get("italic")),
            "underline": bool(spec.get("underline")),
            "name": spec.get("name", "Calibri"),
        }
        key = tuple(sorted(font.items()))
        if key not in self._font_ids:
            self._font_ids[key] = len(self.fonts)
            self.fonts.append(font)
        return self._font_ids[key]

    def _add_fill(self, pattern, color):
        if pattern == "none":
            key = ("none", None)
            if key not in self._fill_ids:
                self._fill_ids[key] = len(self.fills)
                self.fills.append(("none", None))
            return self._fill_ids[key]
        if pattern == "gray125":
            key = ("gray125", None)
            if key not in self._fill_ids:
                self._fill_ids[key] = len(self.fills)
                self.fills.append(("gray125", None))
            return self._fill_ids[key]
        key = ("solid", color)
        if key not in self._fill_ids:
            self._fill_ids[key] = len(self.fills)
            self.fills.append(("solid", color))
        return self._fill_ids[key]

    def _add_border(self, all_sides=True, color=BORDER_COLOR, bottom_medium=False):
        key = (bool(all_sides), color, bool(bottom_medium))
        if key in self._border_ids:
            return self._border_ids[key]
        self._border_ids[key] = len(self.borders)
        self.borders.append(key)
        return self._border_ids[key]

    def _xf(self, font=0, fill=0, border=0, numfmt=0, align="", wrap=False,
            text_color=None):
        key = (font, fill, border, numfmt, align, bool(wrap))
        if key not in self._xf_ids:
            self._xf_ids[key] = len(self.xfs)
            self.xfs.append({"font": font, "fill": fill, "border": border,
                             "numfmt": numfmt, "align": align, "wrap": bool(wrap)})
        return self._xf_ids[key]

    # -- styles nommés ----------------------------------------------------
    def header(self):
        font = self._add_font({"bold": True, "color": WHITE, "size": 10})
        fill = self._add_fill("solid", NAVY)
        border = self._add_border(True, BORDER_COLOR)
        return self._xf(font, fill, border, 0, "center", True)

    def body(self, fmt="text", align="", bold=False, italic=False, banded=False,
             color=None, wrap=False, border=True):
        font = self._add_font({"bold": bold, "italic": italic,
                               "color": color or TEXT, "size": 10})
        fill = self._add_fill("solid", BAND) if banded else 0
        bd = self._add_border(border, BORDER_COLOR) if border else 0
        if not align:
            align = "right" if fmt in ("money", "number", "integer", "percent",
                                       "quantity", "date", "datetime", "time") else "left"
        return self._xf(font, fill, bd, NUM_FORMATS.get(fmt, 0), align, wrap)

    def total(self, fmt="money"):
        font = self._add_font({"bold": True, "color": TEXT, "size": 10})
        fill = self._add_fill("solid", TOTAL_FILL)
        bd = self._add_border(True, BORDER_COLOR)
        return self._xf(font, fill, bd, NUM_FORMATS.get(fmt, 0), "right", False)

    def title(self):
        font = self._add_font({"bold": True, "color": WHITE, "size": 14})
        fill = self._add_fill("solid", NAVY)
        return self._xf(font, fill, 0, 0, "left", False)

    # -- XML --------------------------------------------------------------
    def xml(self):
        fonts = []
        for f in self.fonts:
            fonts.append(
                '<font><sz val="%s"/><color rgb="%s"/>%s%s<name val="%s"/>'
                '<family val="2"/><scheme val="minor"/></font>' % (
                    f["size"], f["color"],
                    '<b/>' if f["bold"] else "",
                    '<i/>' if f["italic"] else "",
                    escape(f["name"])))
        fills = []
        for kind, color in self.fills:
            if kind == "none":
                fills.append('<fill><patternFill patternType="none"/></fill>')
            elif kind == "gray125":
                fills.append('<fill><patternFill patternType="gray125"/></fill>')
            else:
                fills.append('<fill><patternFill patternType="solid"><fgColor rgb="%s"/>'
                             '<bgColor indexed="64"/></patternFill></fill>' % color)
        borders = []
        for all_sides, color, bottom_medium in self.borders:
            side = ('<left style="thin"><color rgb="%s"/></left>' % color if all_sides
                    else '<left/>')
            right = ('<right style="thin"><color rgb="%s"/></right>' % color if all_sides
                     else '<right/>')
            top = ('<top style="thin"><color rgb="%s"/></top>' % color if all_sides
                   else '<top/>')
            bottom = ('<bottom style="%s"><color rgb="%s"/></bottom>' % (
                "medium" if bottom_medium else "thin", color) if all_sides
                else '<bottom/>')
            borders.append('<border diagonalUp="false" diagonalDown="false">%s%s%s%s'
                           '<diagonal/></border>' % (side, right, top, bottom))
        xfs = []
        for xf in self.xfs:
            align = ""
            if xf["align"] or xf["wrap"]:
                align = '<alignment horizontal="%s" vertical="center"%s/>' % (
                    xf["align"] or "general",
                    ' wrapText="1"' if xf["wrap"] else "")
            xfs.append('<xf numFmtId="%s" fontId="%s" fillId="%s" borderId="%s" '
                       'xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" '
                       'applyBorder="1" applyAlignment="1">%s</xf>' % (
                           xf["numfmt"], xf["font"], xf["fill"], xf["border"], align))
        numfmts = ('<numFmts count="%d">%s</numFmts>' % (
            len(CUSTOM_FORMATS),
            "".join('<numFmt numFmtId="%d" formatCode="%s"/>' % (i, _attr(code))
                    for i, code in CUSTOM_FORMATS)))
        return ("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
%s
<fonts count="%d">%s</fonts>
<fills count="%d">%s</fills>
<borders count="%d">%s</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="%d">%s</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
<dxfs count="0"/>
<tableStyles count="0" defaultTableStyle="TableStyleMedium2" defaultPivotStyle="PivotStyleLight16"/>
</styleSheet>""" % (
            numfmts, len(fonts), "".join(fonts), len(fills), "".join(fills),
            len(borders), "".join(borders), len(xfs), "".join(xfs)))


def _cell_xml(ref, value, style_id, formula=None):
    if formula:
        formula = str(formula).lstrip("=")
        formula = escape(formula)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return ('<c r="%s" s="%s"><f>%s</f><v>%s</v></c>' % (
                ref, style_id, formula, _number(value)))
        if isinstance(value, bool):
            return ('<c r="%s" s="%s" t="b"><f>%s</f><v>%d</v></c>' % (
                ref, style_id, formula, 1 if value else 0))
        text = _clean_text(value if value is not None else "")
        return ('<c r="%s" s="%s" t="str"><f>%s</f><v>%s</v></c>' % (
            ref, style_id, formula, escape(text)))
    if value is None or value == "":
        return '<c r="%s" s="%s"/>' % (ref, style_id)
    if isinstance(value, bool):
        return '<c r="%s" s="%s" t="b"><v>%d</v></c>' % (
            ref, style_id, 1 if value else 0)
    if is_date(value):
        return '<c r="%s" s="%s"><v>%s</v></c>' % (
            ref, style_id, excel_serial(value))
    if isinstance(value, (int, float)):
        return '<c r="%s" s="%s"><v>%s</v></c>' % (
            ref, style_id, _number(value))
    return '<c r="%s" s="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (
        ref, style_id, escape(_clean_text(value)))


def _sheet_xml(sheet, styles, title):
    columns = sheet.get("columns") or []
    rows = list(sheet.get("rows") or [])
    formulas = sheet.get("formulas") or {}
    custom = sheet.get("cell_styles") or {}
    ncols = max([len(columns)] + [len(r) for r in rows] + [1])
    widths = []
    for index in range(ncols):
        width = 12
        if index < len(columns):
            width = columns[index].get("width") or 12
        widths.append('<col min="%d" max="%d" width="%s" customWidth="1"/>' % (
            index + 1, index + 1, round(float(width), 2)))
    header_style = styles.header()
    body_styles = {}
    for fmt in set([c.get("format", "text") for c in columns] +
                   list(custom.values()) + ["text"]):
        body_styles[fmt] = styles.body(fmt=fmt)
    row_xml = []
    row_index = 1
    last_col = column_letters(ncols - 1)
    if sheet.get("title"):
        cells = [_cell_xml("A%d" % row_index, _clean_text(sheet.get("title")),
                           styles.title())]
        for c in range(2, ncols + 1):
            cells.append(_cell_xml("%s%d" % (column_letters(c - 1), row_index),
                                   "", styles.title()))
        row_xml.append('<row r="%d" ht="28" customHeight="1">%s</row>' % (
            row_index, "".join(cells)))
        row_index += 1

    header_row = None
    header_index = None
    if sheet.get("header") and rows:
        header_row = rows[0]
        header_index = row_index
        cells = []
        for c, value in enumerate(header_row):
            cells.append(_cell_xml("%s%d" % (column_letters(c), row_index),
                                   value, header_style))
        for c in range(len(header_row), ncols):
            cells.append(_cell_xml("%s%d" % (column_letters(c), row_index),
                                   "", header_style))
        row_xml.append('<row r="%d" ht="24" customHeight="1">%s</row>' % (
            row_index, "".join(cells)))
        row_index += 1
        rows = rows[1:]

    data_start = row_index
    for r, values in enumerate(rows):
        excel_row = row_index + r
        cells = []
        banded = bool(sheet.get("banded")) and (r % 2 == 1)
        for c in range(ncols):
            value = values[c] if c < len(values) else None
            fmt = "text"
            if c < len(columns):
                fmt = columns[c].get("format", "text")
            ref = "%s%d" % (column_letters(c), excel_row)
            fmt = custom.get(ref, fmt)
            style_id = body_styles.get(fmt) or body_styles["text"]
            if banded:
                style_id = styles.body(fmt=fmt, banded=True)
            cells.append(_cell_xml(ref, value, style_id, formulas.get(ref)))
        row_xml.append('<row r="%d" ht="20" customHeight="1">%s</row>' % (
            excel_row, "".join(cells)))
    data_end = row_index + len(rows) - 1 if rows else row_index - 1

    if sheet.get("totals") and rows:
        cells = []
        for c in range(ncols):
            fmt = columns[c].get("format", "text") if c < len(columns) else "text"
            if c == 0:
                cells.append(_cell_xml("A%d" % row_index, "Total", styles.total()))
            elif fmt in ("money", "number", "integer", "percent", "quantity"):
                values = []
                for r in range(len(rows)):
                    value = rows[r][c] if c < len(rows[r]) else None
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        values.append(value)
                cells.append(_cell_xml("%s%d" % (column_letters(c), row_index),
                                       sum(values), styles.total(fmt)))
            else:
                cells.append(_cell_xml("%s%d" % (column_letters(c), row_index),
                                       "", styles.total()))
        row_xml.append('<row r="%d" ht="22" customHeight="1">%s</row>' % (
            row_index, "".join(cells)))
        data_end = row_index
        row_index += 1

    ref = "A1:%s%d" % (last_col, max(1, row_index - 1))
    freeze = int(sheet.get("freeze") or 0)
    pane = ""
    selection = ""
    if freeze:
        top = min(freeze + 1, max(1, row_index))
        pane = ('<pane ySplit="%d" topLeftCell="A%d" activePane="bottomLeft" state="frozen"/>'
                % (freeze, top))
        selection = ('<selection pane="bottomLeft" activeCell="A%d" sqref="A%d"/>'
                     % (top, top))
    filter_xml = ""
    if sheet.get("filter") and header_row and data_end >= header_index + 1:
        filter_ref = "A%d:%s%d" % (header_index,
                                   column_letters(max(0, len(header_row) - 1)),
                                   data_end)
        filter_xml = '<autoFilter ref="%s"/>' % filter_ref
    landscape = sheet.get("landscape", True)
    return ("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheetPr><outlinePr summaryBelow="1" summaryRight="1"/><pageSetUpPr fitToPage="1"/></sheetPr>
<dimension ref="%s"/>
<sheetViews><sheetView tabSelected="%d" workbookViewId="0">%s%s</sheetView></sheetViews>
<sheetFormatPr defaultRowHeight="20"/>
<cols>%s</cols>
<sheetData>%s</sheetData>
%s
<printOptions horizontalCentered="0"/>
<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>
<pageSetup paperSize="9" orientation="%s" fitToWidth="1" fitToHeight="0"/>
<headerFooter><oddFooter>&amp;LGestion Plus&amp;RPage &amp;P / &amp;N</oddFooter></headerFooter>
</worksheet>""" % (
        ref, 1 if sheet.get("active") else 0, pane, selection,
        "".join(widths), "".join(row_xml), filter_xml,
        "landscape" if landscape else "portrait"))


def write_workbook(path, sheets, title="Gestion Plus"):
    """Écrit un classeur .xlsx.

    `sheets` est une liste de dictionnaires :
      name      nom de l'onglet
      columns   [{"label", "width", "format"}]
      rows      lignes (la première est l'en-tête si header=True)
      header    True pour styler la première ligne
      freeze    nombre de lignes figées
      filter    True pour le filtre automatique
      banded    True pour les lignes alternées
      totals    True pour une ligne de total
      title     titre facultatif au-dessus de l'en-tête
      cell_styles {(ligne, colonne): format}
    """
    sheets = list(sheets or [])
    if not sheets:
        raise ValueError("Un classeur doit contenir au moins une feuille.")
    used = set()
    normalized = []
    for sheet in sheets:
        item = dict(sheet)
        item["name"] = _sanitize_sheet_name(item.get("name"), used)
        normalized.append(item)
    styles = StyleRegistry()
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    overrides = "".join(
        '<Override PartName="/xl/worksheets/sheet%d.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        % (i + 1) for i in range(len(normalized)))
    sheet_entries = "".join(
        '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (
            _attr(s["name"]), i + 1, i + 2) for i, s in enumerate(normalized))
    rels = "".join(
        '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>'
        % (i + 2, i + 1) for i in range(len(normalized)))
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    # Les feuilles d'abord : elles enregistrent les polices, remplissages et
    # formats de nombres dont styles.xml a besoin. Un style.xml écrit avant
    # elles ne contiendrait que les styles par défaut et Excel refuserait les
    # identifiants de style des cellules.
    sheet_xml = [_sheet_xml(sheet, styles, title) for sheet in normalized]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES % overrides)
        zf.writestr("_rels/.rels", ROOT_RELS)
        zf.writestr("docProps/core.xml", CORE % (escape(_clean_text(title)), now, now))
        zf.writestr("docProps/app.xml", APP)
        zf.writestr("xl/workbook.xml", WORKBOOK_HEAD % sheet_entries)
        zf.writestr("xl/_rels/workbook.xml.rels", WORKBOOK_RELS_HEAD % rels)
        zf.writestr("xl/styles.xml", styles.xml())
        for i, xml in enumerate(sheet_xml):
            zf.writestr("xl/worksheets/sheet%d.xml" % (i + 1), xml)
    return path


DATE_TEXT_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
NUMBER_TEXT_RE = re.compile(r"^-?\d+(?:,\d+)?$")


def _coerce_export_value(value):
    """Repère les nombres, montants, pourcentages et dates d'une liste."""
    if is_date(value):
        return value, "date"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value, "number"
    if not isinstance(value, str):
        return value, None
    text = value.strip()
    if not text:
        return value, None
    match = DATE_TEXT_RE.match(text)
    if match:
        try:
            return dt.date(int(match.group(3)), int(match.group(2)),
                           int(match.group(1))), "date"
        except ValueError:
            pass
    if text.endswith("%"):
        cleaned = text[:-1].replace(" ", "").replace("\u00a0", "").replace(",", ".")
        try:
            return float(cleaned) / 100.0, "percent"
        except ValueError:
            return value, None
    if text.endswith("€"):
        cleaned = (text[:-1].replace(" ", "").replace("\u00a0", "")
                   .replace("\u202f", "").replace(",", "."))
        try:
            return float(cleaned), "money"
        except ValueError:
            return value, None
    cleaned = text.replace(" ", "").replace("\u00a0", "")
    if NUMBER_TEXT_RE.match(cleaned) and "," in cleaned:
        return float(cleaned.replace(",", ".")), "number"
    return value, None


def write_table(path, headers, rows, name="Export", title=""):
    """Cas simple : une feuille de données.

    Les montants « 1 830,00 € », les pourcentages et les dates JJ/MM/AAAA
    des listes sont convertis en vrais nombres et dates Excel, afin que les
    totaux et les filtres fonctionnent dans le tableur.
    """
    headers = list(headers)
    rows = [list(r) for r in rows]
    converted = []
    kinds = [[] for _ in headers]
    for row in rows:
        line = []
        for index in range(len(headers)):
            value = row[index] if index < len(row) else ""
            coerced, kind = _coerce_export_value(value)
            line.append(coerced)
            if kind:
                kinds[index].append(kind)
        converted.append(line)
    columns = []
    for index, label in enumerate(headers):
        counts = {}
        for kind in kinds[index]:
            counts[kind] = counts.get(kind, 0) + 1
        fmt = "text"
        if counts:
            best = max(counts, key=counts.get)
            if counts[best] >= max(1, len(rows) * 0.5):
                fmt = best
        width = max(11, min(38, len(str(label)) + 4))
        if fmt in ("money", "number", "percent"):
            width = max(width, 13)
        columns.append({"label": label, "width": width, "format": fmt})
    return write_workbook(path, [{
        "name": name, "columns": columns,
        "rows": [headers] + converted,
        "header": True, "freeze": 1, "filter": True, "banded": True,
        "title": title,
    }], title=title or name)


def read_sheet_names(path):
    """Relit les noms de feuilles d'un .xlsx (contrôle et import simple)."""
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("xl/workbook.xml").decode("utf-8")
    return re.findall(r'<sheet name="([^"]+)"', xml)


def read_cells(path, sheet_index=1):
    """Relit les valeurs d'une feuille : {ref: valeur} (texte ou nombre)."""
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    out = {}
    with zipfile.ZipFile(path) as zf:
        root = ET.fromstring(zf.read("xl/worksheets/sheet%d.xml" % sheet_index))
    for cell in root.findall(".//m:c", ns):
        ref = cell.get("r")
        kind = cell.get("t")
        value_node = cell.find("m:v", ns)
        inline = cell.find("m:is/m:t", ns)
        if inline is not None:
            out[ref] = inline.text or ""
        elif value_node is not None and value_node.text is not None:
            if kind == "str":
                out[ref] = value_node.text
            elif kind == "b":
                out[ref] = value_node.text == "1"
            else:
                try:
                    out[ref] = float(value_node.text)
                except ValueError:
                    out[ref] = value_node.text
    return out
