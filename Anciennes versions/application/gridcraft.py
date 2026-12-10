# -*- coding: utf-8 -*-
"""Tableur — moteur de tableur et de bases de données pour Gestion Plus.

Réimplémentation indépendante, en Python standard, inspirée des fonctions
décrites dans le README public de GridCraft (ArtCraft, MIT OR Apache-2.0) :
classeurs multi-feuilles, saisie de formules, tableaux structurés, tri,
totaux, formats de nombres et export XLSX. Aucun code, aucune police et
aucune ressource de GridCraft ne sont repris.

Le module ne dépend pas de Tkinter : il porte les classeurs, le calcul et les
jeux de données exportables. `gridcraft_ui.py` s'occupe de l'écran.
"""
from __future__ import annotations

import copy
import datetime as dt
import math
import os
import re
import uuid

import model
import xlsx

DATA_VERSION = 1
DEFAULT_ROWS = 40
DEFAULT_COLS = 12
MAX_ROWS = 500
MAX_COLS = 60
ROW_HEIGHT = 24
HEADER_HEIGHT = 26
GUTTER_WIDTH = 46
DEFAULT_COL_WIDTH = 104
DEFAULT_STYLE = {"bold": False, "italic": False, "fill": "", "color": "",
                 "align": "", "fmt": "general", "decimals": None, "wrap": False}

ERROR_CYCLE = "#CYCLE!"
ERROR_VALUE = "#VALEUR!"
ERROR_REF = "#REF!"
ERROR_DIV = "#DIV/0!"
ERROR_NAME = "#NOM?"
ERROR_NUM = "#NOMBRE!"

ERROR_TEXT = {ERROR_CYCLE, ERROR_VALUE, ERROR_REF, ERROR_DIV, ERROR_NAME, ERROR_NUM}

COLUMN_LETTERS = [xlsx.column_letters(i) for i in range(MAX_COLS)]

# ---------------------------------------------------------------------------
# utilitaires de cellules
# ---------------------------------------------------------------------------
def col_index(letters):
    value = 0
    for char in str(letters or "").upper().replace("$", ""):
        if "A" <= char <= "Z":
            value = value * 26 + (ord(char) - 64)
    return max(1, value)


def col_letters(index):
    return xlsx.column_letters(max(0, int(index) - 1))


def cell_ref(row, col):
    """row et col commencent à 1."""
    return "%s%d" % (col_letters(col), max(1, int(row)))


REF_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+)$")


def parse_ref(ref):
    match = REF_RE.match(str(ref or "").strip())
    if not match:
        return None
    col = col_index(match.group(1))
    row = int(match.group(2))
    if row < 1 or col < 1 or col > MAX_COLS or row > MAX_ROWS:
        return None
    return row, col


def normalize_ref(ref):
    parsed = parse_ref(ref)
    return cell_ref(*parsed) if parsed else str(ref or "").upper()


def empty_style():
    return dict(DEFAULT_STYLE)


def style_of(sheet, ref):
    cell = (sheet.get("cells") or {}).get(normalize_ref(ref)) or {}
    style = empty_style()
    style.update(cell.get("style") or {})
    return style


def set_style(sheet, ref, **values):
    ref = normalize_ref(ref)
    cells = sheet.setdefault("cells", {})
    cell = cells.setdefault(ref, {"v": ""})
    style = dict(cell.get("style") or {})
    for key, value in values.items():
        if value in (None, "") and key not in ("fill", "color", "align"):
            style.pop(key, None)
        else:
            style[key] = value
    cell["style"] = style
    return cell


def set_cell(sheet, ref, raw, style=None, formula=None):
    ref = normalize_ref(ref)
    parsed = parse_ref(ref)
    if not parsed:
        raise ValueError("Référence de cellule invalide : %s" % ref)
    row, col = parsed
    cells = sheet.setdefault("cells", {})
    cell = cells.setdefault(ref, {})
    cell["v"] = "" if raw is None else raw
    if formula is not None:
        cell["f"] = formula
    elif isinstance(raw, str) and raw.startswith("="):
        cell["f"] = raw
    else:
        cell.pop("f", None)
    if style:
        current = dict(cell.get("style") or {})
        current.update({k: v for k, v in style.items() if v not in (None, "")})
        cell["style"] = current
    sheet["rows"] = max(int(sheet.get("rows") or DEFAULT_ROWS), row)
    sheet["cols"] = max(int(sheet.get("cols") or DEFAULT_COLS), col)
    return cell


def get_raw(sheet, ref):
    cell = (sheet.get("cells") or {}).get(normalize_ref(ref)) or {}
    return cell.get("v", "")


def is_formula(raw):
    return isinstance(raw, str) and raw.startswith("=") and len(raw) > 1


# ---------------------------------------------------------------------------
# valeurs, formats, dates
# ---------------------------------------------------------------------------
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$")
FR_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def to_date(value):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    match = ISO_DATE_RE.match(text)
    if match:
        try:
            return dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    match = FR_DATE_RE.match(text)
    if match:
        try:
            return dt.date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        except ValueError:
            return None
    return None


def date_serial(value):
    return xlsx.excel_serial(value)


def parse_literal(raw):
    """Convertit une saisie en nombre, date, booléen, texte ou None."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return raw
    if isinstance(raw, (dt.date, dt.datetime)):
        return raw.date() if isinstance(raw, dt.datetime) else raw
    text = str(raw).strip()
    if text == "":
        return None
    upper = text.upper()
    if upper in ("VRAI", "TRUE"):
        return True
    if upper in ("FAUX", "FALSE"):
        return False
    date = to_date(text)
    if date is not None:
        return date
    cleaned = text.replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
    cleaned = cleaned.replace("€", "").replace("%", "")
    if not cleaned:
        return None
    if cleaned.count(",") and not cleaned.count("."):
        cleaned = cleaned.replace(",", ".")
    elif cleaned.count(",") and cleaned.count("."):
        cleaned = cleaned.replace(",", "")
    try:
        number = float(cleaned)
    except ValueError:
        return text
    if text.endswith("%"):
        number = number / 100.0
    return number


def format_number(value, decimals=2, thousands=True):
    if value is None:
        return ""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(value):
        return ""
    text = ("{:,.%df}" % max(0, int(decimals))).format(value)
    if not thousands:
        text = text.replace(",", "")
    text = text.replace(",", " ").replace(".", ",")
    return text


def display_value(value, style=None, formula=False):
    style = style or {}
    if isinstance(value, str) and value in ERROR_TEXT:
        return value
    fmt = style.get("fmt") or "general"
    decimals = style.get("decimals")
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "VRAI" if value else "FAUX"
    if isinstance(value, (dt.date, dt.datetime)):
        value = value.date() if isinstance(value, dt.datetime) else value
        return value.strftime("%d/%m/%Y")
    if isinstance(value, (int, float)):
        if fmt == "money":
            return format_number(value, 2 if decimals is None else decimals) + " €"
        if fmt == "percent":
            return format_number(value * 100.0, 1 if decimals is None else decimals) + " %"
        if fmt == "integer":
            return format_number(round(value), 0)
        if fmt == "quantity":
            number = format_number(value, 3 if decimals is None else decimals)
            if "," in number:
                number = number.rstrip("0").rstrip(",")
            return number
        if fmt == "number":
            return format_number(value, 2 if decimals is None else decimals)
        if fmt == "date":
            return (dt.date(1899, 12, 30) + dt.timedelta(days=int(value))).strftime("%d/%m/%Y")
        if float(value).is_integer():
            return str(int(value))
        return format_number(value, 5 if decimals is None else decimals).rstrip("0").rstrip(",")
    return str(value)


def text_value(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "VRAI" if value else "FAUX"
    if isinstance(value, dt.date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def number_value(value):
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, (dt.date, dt.datetime)):
        date = value.date() if isinstance(value, dt.datetime) else value
        return float(date_serial(date))
    text = str(value).strip().replace("\u00a0", "").replace(" ", "").replace("€", "")
    if not text:
        return 0.0
    percentage = text.endswith("%")
    text = text.replace("%", "")
    if text.count(",") and not text.count("."):
        text = text.replace(",", ".")
    elif text.count(",") and text.count("."):
        text = text.replace(",", "")
    try:
        number = float(text)
    except ValueError:
        raise FormulaError(ERROR_VALUE)
    return number / 100.0 if percentage else number


# ---------------------------------------------------------------------------
# formules
# ---------------------------------------------------------------------------
class FormulaError(Exception):
    def __init__(self, code=ERROR_VALUE):
        super().__init__(code)
        self.code = code


TOKEN_RE = re.compile(r"""
    (?P<space>\s+)
  | (?P<string>"(?:[^"]|"")*")
  | (?P<number>\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)
  | (?P<ident>\$?[A-Za-z_][A-Za-z0-9_.$]*)
  | (?P<op><=|>=|<>|[-+*/^&=<>%(),;:!\[\]])
""", re.X)

FR_FUNCTIONS = {
    "SOMME": "SUM", "MOYENNE": "AVERAGE", "NB": "COUNT", "NBM": "COUNTA",
    "NBVAL": "COUNTA", "NB.VIDE": "COUNTBLANK", "SI": "IF", "SIERREUR": "IFERROR",
    "ET": "AND", "OU": "OR", "NON": "NOT", "OUVRAGE": "CONCAT",
    "CONCATENER": "CONCATENATE", "GAUCHE": "LEFT", "DROITE": "RIGHT",
    "STXT": "MID", "NBCAR": "LEN", "MAJUSCULE": "UPPER", "MINUSCULE": "LOWER",
    "SUPPRESPACE": "TRIM", "SUBSTITUE": "SUBSTITUTE", "TROUVE": "FIND",
    "CHERCHE": "SEARCH", "TEXTE": "TEXT", "VALEUR": "VALUE", "DATE": "DATE",
    "AUJOURDHUI": "TODAY", "MAINTENANT": "NOW", "ANNEE": "YEAR", "MOIS": "MONTH",
    "JOUR": "DAY", "RECHERCHEV": "VLOOKUP", "RECHERCHEH": "HLOOKUP",
    "INDEX": "INDEX", "EQUIV": "MATCH", "NB.SI": "COUNTIF",
    "SOMME.SI": "SUMIF", "SOMME.SI.ENS": "SUMIFS", "NB.SI.ENS": "COUNTIFS",
    "MAX": "MAX", "MIN": "MIN", "ARRONDI": "ROUND", "ARRONDI.SUP": "ROUNDUP",
    "ARRONDI.INF": "ROUNDDOWN", "ABS": "ABS", "ENT": "INT", "MOD": "MOD",
    "PUISSANCE": "POWER", "RACINE": "SQRT", "PRODUIT": "PRODUCT",
    "ESTVIDE": "ISBLANK", "ESTERREUR": "ISERROR", "ESTNUM": "ISNUMBER",
    "UNIQUE": "UNIQUE", "TRIER": "SORT", "JOINDRE": "TEXTJOIN",
}


def canonical_function(name):
    upper = str(name or "").upper()
    return FR_FUNCTIONS.get(upper, upper)


def tokenize(formula):
    text = str(formula or "").lstrip("=")
    tokens = []
    pos = 0
    while pos < len(text):
        match = TOKEN_RE.match(text, pos)
        if not match:
            raise FormulaError(ERROR_VALUE)
        pos = match.end()
        kind = match.lastgroup
        value = match.group()
        if kind == "space":
            continue
        if kind == "number":
            tokens.append(("number", value.replace(",", ".")))
        elif kind == "string":
            tokens.append(("string", value[1:-1].replace('""', '"')))
        elif kind == "ident":
            tokens.append(("ident", value))
        else:
            tokens.append(("op", value))
    tokens.append(("eof", ""))
    return tokens


class Parser:
    def __init__(self, formula, evaluator, sheet_name):
        self.tokens = tokenize(formula)
        self.pos = 0
        self.ev = evaluator
        self.sheet_name = sheet_name

    def peek(self):
        return self.tokens[self.pos]

    def take(self):
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def accept(self, value):
        if self.peek() == ("op", value):
            self.pos += 1
            return True
        return False

    def expect(self, value):
        if not self.accept(value):
            raise FormulaError(ERROR_VALUE)

    def parse(self):
        node = self.compare()
        if self.peek()[0] != "eof":
            raise FormulaError(ERROR_VALUE)
        return node

    def compare(self):
        node = self.concat()
        while self.peek()[0] == "op" and self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            node = ("bin", op, node, self.concat())
        return node

    def concat(self):
        node = self.add()
        while self.peek() == ("op", "&"):
            self.take()
            node = ("bin", "&", node, self.add())
        return node

    def add(self):
        node = self.mul()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            node = ("bin", op, node, self.mul())
        return node

    def mul(self):
        node = self.power()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            node = ("bin", op, node, self.power())
        return node

    def power(self):
        node = self.unary()
        while self.peek() == ("op", "^"):
            self.take()
            node = ("bin", "^", node, self.unary())
        return node

    def unary(self):
        if self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            return ("un", op, self.unary())
        return self.postfix()

    def postfix(self):
        node = self.primary()
        while self.accept("%"):
            node = ("percent", node)
        return node

    def primary(self):
        kind, value = self.peek()
        if kind == "number":
            self.take()
            return ("num", float(value))
        if kind == "string":
            self.take()
            return ("str", value)
        if kind == "op" and value == "(":
            self.take()
            node = self.compare()
            self.expect(")")
            return node
        if kind == "ident":
            self.take()
            upper = value.upper()
            if upper in ("VRAI", "TRUE"):
                return ("bool", True)
            if upper in ("FAUX", "FALSE"):
                return ("bool", False)
            # Fonction : identificateur suivi de « ( ».
            if self.peek() == ("op", "("):
                self.take()
                args = []
                if not self.accept(")"):
                    while True:
                        args.append(self.compare())
                        if self.accept(";"):
                            continue
                        if self.accept(","):
                            continue
                        break
                    self.expect(")")
                return ("func", canonical_function(value), args)
            # Référence structurée de tableau : Tableau[Colonne].
            if self.peek() == ("op", "["):
                self.take()
                parts = []
                while self.peek()[0] != "eof" and self.peek() != ("op", "]"):
                    parts.append(self.take()[1])
                self.expect("]")
                return ("table", value, "".join(parts).strip("[]@# "))
            if REF_RE.match(value):
                sheet = self.sheet_name
                ref = normalize_ref(value)
                if self.accept(":"):
                    kind2, value2 = self.take()
                    if kind2 != "ident" or not REF_RE.match(value2):
                        raise FormulaError(ERROR_REF)
                    return ("range", sheet, ref, normalize_ref(value2))
                if self.accept("!"):
                    # Feuille!A1 : le nom de feuille précède déjà « ! ».
                    pass
                return ("ref", sheet, ref)
            # Feuille!A1 : l'identificateur est un nom de feuille.
            if self.accept("!"):
                kind2, value2 = self.take()
                if kind2 != "ident" or not REF_RE.match(value2):
                    raise FormulaError(ERROR_REF)
                ref = normalize_ref(value2)
                if self.accept(":"):
                    kind3, value3 = self.take()
                    if kind3 != "ident" or not REF_RE.match(value3):
                        raise FormulaError(ERROR_REF)
                    return ("range", value, ref, normalize_ref(value3))
                return ("ref", value, ref)
            raise FormulaError(ERROR_NAME)
        if kind == "op" and value == "!":
            raise FormulaError(ERROR_REF)
        raise FormulaError(ERROR_VALUE)


class Evaluator:
    """Calcule une feuille en résolvant les références et les dépendances."""

    def __init__(self, workbook, sheet_name):
        self.workbook = workbook
        self.sheet_name = sheet_name
        self.cache = {}
        self.visiting = set()

    # -- cellules ---------------------------------------------------------
    def sheet(self, name=None):
        name = name or self.sheet_name
        if name not in (self.workbook.get("sheets") or {}):
            raise FormulaError(ERROR_REF)
        return self.workbook["sheets"][name]

    def raw(self, sheet_name, ref):
        sheet = self.sheet(sheet_name)
        cell = (sheet.get("cells") or {}).get(normalize_ref(ref)) or {}
        return cell.get("v", ""), cell

    def value(self, sheet_name, ref):
        ref = normalize_ref(ref)
        key = (sheet_name, ref)
        if key in self.cache:
            return self.cache[key]
        if key in self.visiting:
            return ERROR_CYCLE
        self.visiting.add(key)
        try:
            sheet = self.sheet(sheet_name)
            cell = (sheet.get("cells") or {}).get(ref) or {}
            raw = cell.get("v", "")
            if is_formula(raw):
                parser = Parser(raw, self, sheet_name)
                node = parser.parse()
                result = self.eval_node(node, cell)
            else:
                result = parse_literal(raw)
            self.cache[key] = result
            return result
        except FormulaError as exc:
            self.cache[key] = exc.code
            return exc.code
        except RecursionError:
            return ERROR_CYCLE
        finally:
            self.visiting.discard(key)

    def eval_node(self, node, cell=None):
        kind = node[0]
        if kind == "num":
            return node[1]
        if kind == "str":
            return node[1]
        if kind == "bool":
            return node[1]
        if kind == "ref":
            return self.value(node[1], node[2])
        if kind == "range":
            start = parse_ref(node[2])
            end = parse_ref(node[3])
            if not start or not end:
                raise FormulaError(ERROR_REF)
            r1, c1 = min(start[0], end[0]), min(start[1], end[1])
            r2, c2 = max(start[0], end[0]), max(start[1], end[1])
            values = []
            for row in range(r1, r2 + 1):
                for col in range(c1, c2 + 1):
                    values.append(self.value(node[1], cell_ref(row, col)))
            return values
        if kind == "table":
            return self.table_values(node[1], node[2])
        if kind == "percent":
            return number_value(self.eval_node(node[1], cell)) / 100.0
        if kind == "un":
            value = number_value(self.eval_node(node[2], cell))
            return value if node[1] == "+" else -value
        if kind == "bin":
            return self.eval_binary(node[1], node[2], node[3], cell)
        if kind == "func":
            return self.eval_function(node[1], node[2], cell)
        raise FormulaError(ERROR_VALUE)

    def eval_binary(self, op, left_node, right_node, cell):
        if op == "&":
            return text_value(self.eval_node(left_node, cell)) + text_value(
                self.eval_node(right_node, cell))
        left = self.scalar(self.eval_node(left_node, cell))
        right = self.scalar(self.eval_node(right_node, cell))
        if op in ("=", "<>", "<", ">", "<=", ">="):
            return compare_values(left, right, op)
        a = number_value(left)
        b = number_value(right)
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if abs(b) < 1e-15:
                raise FormulaError(ERROR_DIV)
            return a / b
        if op == "^":
            try:
                return a ** b
            except (OverflowError, ValueError):
                raise FormulaError(ERROR_NUM)
        raise FormulaError(ERROR_VALUE)

    def scalar(self, value):
        if isinstance(value, list):
            for item in value:
                if item not in (None, ""):
                    return item
            return None
        return value

    def table_values(self, table_name, column_name):
        found = find_table(self.workbook, table_name)
        if not found:
            raise FormulaError(ERROR_NAME)
        sheet, meta = found
        rows = table_rows(sheet, meta)
        if not rows:
            return []
        header = [text_value(v).strip().lower() for v in rows[0]]
        wanted = column_name.strip().lower()
        index = None
        for i, label in enumerate(header):
            if label == wanted:
                index = i
                break
        if index is None:
            raise FormulaError(ERROR_REF)
        values = []
        for row in rows[1:]:
            values.append(parse_literal(row[index]) if index < len(row) else None)
        return values

    def eval_function(self, name, arg_nodes, cell=None):
        # Fonctions paresseuses : IF, IFERROR, AND/OR courts-circuits.
        if name == "IF":
            if len(arg_nodes) < 2:
                raise FormulaError(ERROR_VALUE)
            condition = self.eval_node(arg_nodes[0], cell)
            truth = truthy(self.scalar(condition))
            if truth:
                return self.eval_node(arg_nodes[1], cell)
            if len(arg_nodes) > 2:
                return self.eval_node(arg_nodes[2], cell)
            return False
        if name == "IFERROR":
            try:
                value = self.eval_node(arg_nodes[0], cell)
                if isinstance(value, str) and value in ERROR_TEXT:
                    raise FormulaError(value)
                return value
            except FormulaError:
                return self.eval_node(arg_nodes[1], cell) if len(arg_nodes) > 1 else ""
        args = [self.eval_node(node, cell) for node in arg_nodes]
        return call_function(name, args)


def truthy(value):
    if isinstance(value, str):
        upper = value.strip().upper()
        if upper in ("FAUX", "FALSE", ""):
            return False
        if upper in ("VRAI", "TRUE"):
            return True
        try:
            return float(value.replace(",", ".")) != 0
        except ValueError:
            return True
    return bool(value)


def compare_values(left, right, op):
    if isinstance(left, str) and isinstance(right, str):
        a, b = left.lower(), right.lower()
    else:
        try:
            a, b = number_value(left), number_value(right)
        except FormulaError:
            a, b = text_value(left).lower(), text_value(right).lower()
    if op == "=":
        return a == b
    if op == "<>":
        return a != b
    if op == "<":
        return a < b
    if op == ">":
        return a > b
    if op == "<=":
        return a <= b
    return a >= b


def _flat(args):
    out = []
    for arg in args:
        if isinstance(arg, list):
            for item in arg:
                out.extend(_flat([item]))
        else:
            out.append(arg)
    return out


def _numbers(args, keep_text=False):
    values = []
    for item in _flat(args):
        if isinstance(item, str) and item in ERROR_TEXT:
            raise FormulaError(item)
        if isinstance(item, bool):
            values.append(1.0 if item else 0.0)
        elif isinstance(item, (int, float)):
            values.append(float(item))
        elif isinstance(item, dt.date):
            values.append(float(date_serial(item)))
        elif keep_text and item not in (None, ""):
            values.append(item)
    return values


def _texts(args):
    return [text_value(v) for v in _flat(args) if v not in (None, "")]


def call_function(name, args):
    if name == "SUM":
        return sum(_numbers(args))
    if name == "PRODUCT":
        values = _numbers(args)
        result = 1.0
        for value in values:
            result *= value
        return result if values else 0.0
    if name == "AVERAGE":
        values = _numbers(args)
        if not values:
            raise FormulaError(ERROR_DIV)
        return sum(values) / len(values)
    if name == "COUNT":
        return float(len(_numbers(args)))
    if name == "COUNTA":
        return float(len([v for v in _flat(args) if v not in (None, "")]))
    if name == "COUNTBLANK":
        return float(len([v for v in _flat(args) if v in (None, "")]))
    if name in ("MIN", "MAX"):
        values = _numbers(args)
        if not values:
            return 0.0
        return min(values) if name == "MIN" else max(values)
    if name == "ROUND":
        return round(number_value(args[0]), int(number_value(args[1])) if len(args) > 1 else 0)
    if name == "ROUNDUP":
        decimals = int(number_value(args[1])) if len(args) > 1 else 0
        factor = 10 ** decimals
        value = number_value(args[0])
        return math.ceil(abs(value) * factor) / factor * (1 if value >= 0 else -1)
    if name == "ROUNDDOWN":
        decimals = int(number_value(args[1])) if len(args) > 1 else 0
        factor = 10 ** decimals
        value = number_value(args[0])
        return math.floor(abs(value) * factor) / factor * (1 if value >= 0 else -1)
    if name == "ABS":
        return abs(number_value(args[0]))
    if name == "INT":
        return float(math.floor(number_value(args[0])))
    if name == "MOD":
        a, b = number_value(args[0]), number_value(args[1])
        if abs(b) < 1e-15:
            raise FormulaError(ERROR_DIV)
        return a - b * math.floor(a / b)
    if name == "POWER":
        return number_value(args[0]) ** number_value(args[1])
    if name == "SQRT":
        value = number_value(args[0])
        if value < 0:
            raise FormulaError(ERROR_NUM)
        return math.sqrt(value)
    if name == "AND":
        return all(truthy(v) for v in _flat(args))
    if name == "OR":
        return any(truthy(v) for v in _flat(args))
    if name == "NOT":
        return not truthy(args[0])
    if name == "ISBLANK":
        return len(_flat(args)) == 0 or all(v in (None, "") for v in _flat(args))
    if name == "ISERROR":
        return any(isinstance(v, str) and v in ERROR_TEXT for v in _flat(args))
    if name == "ISNUMBER":
        values = _flat(args)
        return bool(values) and isinstance(values[0], (int, float))
    if name in ("CONCAT", "CONCATENATE"):
        return "".join(text_value(v) for v in _flat(args))
    if name == "TEXTJOIN":
        separator = text_value(args[0]) if args else ""
        ignore = truthy(args[1]) if len(args) > 1 else True
        parts = []
        for value in _flat(args[2:]):
            if ignore and value in (None, ""):
                continue
            parts.append(text_value(value))
        return separator.join(parts)
    if name == "LEN":
        return float(len(text_value(args[0])))
    if name == "LEFT":
        count = int(number_value(args[1])) if len(args) > 1 else 1
        return text_value(args[0])[:max(0, count)]
    if name == "RIGHT":
        count = int(number_value(args[1])) if len(args) > 1 else 1
        return text_value(args[0])[-max(0, count):] if count else ""
    if name == "MID":
        start = int(number_value(args[1])) - 1 if len(args) > 1 else 0
        count = int(number_value(args[2])) if len(args) > 2 else 1
        return text_value(args[0])[max(0, start):max(0, start) + max(0, count)]
    if name == "UPPER":
        return text_value(args[0]).upper()
    if name == "LOWER":
        return text_value(args[0]).lower()
    if name == "TRIM":
        return re.sub(r"\s+", " ", text_value(args[0])).strip()
    if name == "SUBSTITUTE":
        text = text_value(args[0])
        old = text_value(args[1])
        new = text_value(args[2])
        occurrence = int(number_value(args[3])) if len(args) > 3 else 0
        if occurrence <= 0:
            return text.replace(old, new)
        parts = text.split(old)
        if occurrence >= len(parts):
            return text
        return old.join(parts[:occurrence]) + new + old.join(parts[occurrence:])
    if name in ("FIND", "SEARCH"):
        needle = text_value(args[0])
        haystack = text_value(args[1])
        start = int(number_value(args[2])) - 1 if len(args) > 2 else 0
        if name == "SEARCH":
            index = haystack.lower().find(needle.lower(), max(0, start))
        else:
            index = haystack.find(needle, max(0, start))
        if index < 0:
            raise FormulaError(ERROR_VALUE)
        return float(index + 1)
    if name == "VALUE":
        return number_value(args[0])
    if name == "TEXT":
        value = number_value(args[0])
        pattern = text_value(args[1]) if len(args) > 1 else "0.00"
        decimals = 0
        if "." in pattern:
            decimals = len(pattern.split(".", 1)[1].replace("%", ""))
        text = format_number(value, decimals)
        if "%" in pattern:
            text += " %"
        if "€" in pattern:
            text += " €"
        return text
    if name == "DATE":
        try:
            return dt.date(int(number_value(args[0])), int(number_value(args[1])),
                           int(number_value(args[2])))
        except ValueError:
            raise FormulaError(ERROR_NUM)
    if name == "TODAY":
        return model.today()
    if name == "NOW":
        return dt.datetime.now()
    if name == "YEAR":
        value = args[0]
        date = value if isinstance(value, dt.date) else to_date(text_value(value))
        if not date:
            raise FormulaError(ERROR_VALUE)
        return float(date.year)
    if name == "MONTH":
        date = args[0] if isinstance(args[0], dt.date) else to_date(text_value(args[0]))
        if not date:
            raise FormulaError(ERROR_VALUE)
        return float(date.month)
    if name == "DAY":
        date = args[0] if isinstance(args[0], dt.date) else to_date(text_value(args[0]))
        if not date:
            raise FormulaError(ERROR_VALUE)
        return float(date.day)
    if name in ("VLOOKUP", "HLOOKUP"):
        needle = args[0]
        table = _flat([args[1]])
        index = int(number_value(args[2])) - 1
        exact = not truthy(args[3]) if len(args) > 3 else True
        if not isinstance(args[1], list):
            raise FormulaError(ERROR_VALUE)
        rows = chunk(args[1], guess_columns(args[1]))
        if name == "VLOOKUP":
            for row in rows:
                if not row:
                    continue
                if (compare_values(row[0], needle, "=") if exact
                        else number_value(row[0]) >= number_value(needle)):
                    return row[index] if 0 <= index < len(row) else ERROR_REF
            raise FormulaError(ERROR_VALUE)
        # HLOOKUP : première ligne, colonnes.
        if not rows:
            raise FormulaError(ERROR_VALUE)
        header = rows[0]
        for i, value in enumerate(header):
            if compare_values(value, needle, "="):
                return rows[index][i] if 0 <= index < len(rows) and i < len(rows[index]) else ERROR_REF
        raise FormulaError(ERROR_VALUE)
    if name == "INDEX":
        table = args[0]
        row = int(number_value(args[1])) if len(args) > 1 else 1
        col = int(number_value(args[2])) if len(args) > 2 else 1
        if not isinstance(table, list):
            return table if row == 1 and col == 1 else ERROR_REF
        columns = guess_columns(table)
        rows = chunk(table, columns)
        if not rows or row < 1 or row > len(rows):
            raise FormulaError(ERROR_REF)
        line = rows[row - 1]
        return line[col - 1] if 0 < col <= len(line) else ERROR_REF
    if name == "MATCH":
        needle = args[0]
        values = _flat([args[1]])
        mode = int(number_value(args[2])) if len(args) > 2 else 1
        for i, value in enumerate(values):
            if mode == 0:
                if compare_values(value, needle, "="):
                    return float(i + 1)
            elif number_value(value) >= number_value(needle):
                return float(i + 1)
        raise FormulaError(ERROR_VALUE)
    if name in ("COUNTIF", "SUMIF", "COUNTIFS", "SUMIFS"):
        values = _flat([args[0] if name in ("COUNTIF", "SUMIF") else args[1]])
        criteria = args[1] if name in ("COUNTIF", "SUMIF") else args[2]
        test = lambda v: matches_criteria(v, criteria)
        if name in ("COUNTIF", "COUNTIFS"):
            return float(len([v for v in values if test(v)]))
        total = 0.0
        for v in values:
            if test(v):
                total += number_value(v)
        return total
    if name == "UNIQUE":
        values = _flat([args[0]])
        seen, out = set(), []
        for value in values:
            key = text_value(value)
            if key not in seen:
                seen.add(key)
                out.append(value)
        return out
    if name == "SORT":
        values = _flat([args[0]])
        order = -1 if len(args) > 1 and truthy(args[1]) else 1
        try:
            return sorted(values, key=lambda v: number_value(v), reverse=order < 0)
        except FormulaError:
            return sorted(values, key=text_value, reverse=order < 0)
    raise FormulaError(ERROR_NAME)


def guess_columns(values):
    if not values:
        return 1
    return max(1, int(round(math.sqrt(len(values)))))


def chunk(values, columns):
    columns = max(1, int(columns))
    return [values[i:i + columns] for i in range(0, len(values), columns)]


def matches_criteria(value, criteria):
    text = str(criteria)
    if text.startswith((">=", "<=", "<>", ">", "<", "=")):
        op = "="
        for candidate in (">=", "<=", "<>", ">", "<", "="):
            if text.startswith(candidate):
                op = candidate
                text = text[len(candidate):]
                break
        return compare_values(value, parse_literal(text), op)
    if "*" in text or "?" in text:
        pattern = "^" + re.escape(text).replace(r"\*", ".*").replace(r"\?", ".") + "$"
        return bool(re.match(pattern, text_value(value), re.I))
    return compare_values(value, parse_literal(text), "=")


# ---------------------------------------------------------------------------
# classeurs et feuilles
# ---------------------------------------------------------------------------
def new_id():
    return "GC-" + uuid.uuid4().hex[:10].upper()


def new_sheet(name="Feuille1", rows=DEFAULT_ROWS, cols=DEFAULT_COLS):
    return {
        "name": name,
        "rows": max(1, int(rows)),
        "cols": max(1, int(cols)),
        "cells": {},
        "col_widths": {},
        "row_heights": {},
        "freeze": 1,
        "table": None,
        "merged": [],
        "hidden_rows": [],
        "hidden_cols": [],
    }


def new_workbook(name="Nouveau classeur", kind="classeur", sheets=None):
    book = {
        "version": DATA_VERSION,
        "id": new_id(),
        "name": str(name or "Nouveau classeur").strip() or "Nouveau classeur",
        "kind": kind,
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "sheets": {},
        "sheet_order": [],
        "source": {},
        "theme": "marine",
    }
    for sheet in (sheets or [new_sheet("Feuille1")]):
        add_sheet(book, sheet)
    return book


def add_sheet(book, sheet=None, name=None):
    sheet = sheet or new_sheet(name or unique_sheet_name(book))
    if name:
        sheet["name"] = name
    sheet.setdefault("cells", {})
    sheet.setdefault("col_widths", {})
    sheet.setdefault("row_heights", {})
    sheet.setdefault("table", None)
    sheet.setdefault("rows", DEFAULT_ROWS)
    sheet.setdefault("cols", DEFAULT_COLS)
    sheet["name"] = unique_sheet_name(book, sheet["name"])
    book.setdefault("sheets", {})[sheet["name"]] = sheet
    book.setdefault("sheet_order", []).append(sheet["name"])
    return sheet


def unique_sheet_name(book, wanted="Feuille"):
    names = {str(n).lower() for n in (book.get("sheet_order") or [])}
    base = re.sub(r"[\[\]:*?/\\]", "-", str(wanted or "Feuille")).strip()[:31] or "Feuille"
    name, i = base, 2
    while name.lower() in names:
        suffix = " (%d)" % i
        name = base[:31 - len(suffix)] + suffix
        i += 1
    return name


def delete_sheet(book, name):
    if len(book.get("sheet_order") or []) <= 1:
        return False
    book["sheets"].pop(name, None)
    if name in book.get("sheet_order", []):
        book["sheet_order"].remove(name)
    return True


def rename_sheet(book, old, new):
    new = unique_sheet_name(book, new)
    sheet = book["sheets"].pop(old, None)
    if sheet is None:
        return False
    sheet["name"] = new
    book["sheets"][new] = sheet
    order = book.get("sheet_order") or []
    if old in order:
        order[order.index(old)] = new
    return new


def sheet(book, name=None):
    name = name or (book.get("sheet_order") or [None])[0]
    return (book.get("sheets") or {}).get(name)


def used_range(sheet):
    cells = sheet.get("cells") or {}
    if not cells:
        return 1, 1, 1, 1
    rows, cols = [], []
    for ref, cell in cells.items():
        value = cell.get("v", "")
        if value in (None, ""):
            continue
        parsed = parse_ref(ref)
        if not parsed:
            continue
        rows.append(parsed[0])
        cols.append(parsed[1])
    if not rows:
        return 1, 1, 1, 1
    return min(rows), min(cols), max(rows), max(cols)


def table_bounds(sheet):
    meta = sheet.get("table")
    if not meta:
        return None
    match = re.match(r"^\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)$",
                     str(meta.get("range") or "").replace("$", ""))
    if not match:
        return None
    c1, r1 = col_index(match.group(1)), int(match.group(2))
    c2, r2 = col_index(match.group(3)), int(match.group(4))
    return min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def table_rows(sheet, meta=None):
    bounds = table_bounds(sheet) if meta is None else None
    if meta is not None:
        match = re.match(r"^\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)$",
                         str(meta.get("range") or "").replace("$", ""))
        if match:
            bounds = (int(match.group(2)), col_index(match.group(1)),
                      int(match.group(4)), col_index(match.group(3)))
    if not bounds:
        return []
    r1, c1, r2, c2 = bounds
    rows = []
    for row in range(r1, r2 + 1):
        rows.append([get_raw(sheet, cell_ref(row, col)) for col in range(c1, c2 + 1)])
    return rows


def find_table(book, name):
    wanted = str(name or "").strip().lower()
    for sheet_name in book.get("sheet_order") or []:
        meta = (book["sheets"].get(sheet_name) or {}).get("table")
        if meta and str(meta.get("name") or "").lower() == wanted:
            return book["sheets"][sheet_name], meta
    return None


def make_table(sheet, name="Tableau", range_ref=None, banded=True, totals=False):
    if range_ref:
        r1, c1, r2, c2 = _bounds_from_ref(range_ref)
    else:
        r1, c1, r2, c2 = used_range(sheet)
    if r2 <= r1 or c2 < c1:
        r2 = max(r2, r1 + 1)
    meta = {"name": str(name or "Tableau").strip() or "Tableau",
            "range": "%s%d:%s%d" % (col_letters(c1), r1, col_letters(c2), r2),
            "banded": bool(banded), "totals": bool(totals), "filter": True,
            "created": dt.datetime.now().isoformat(timespec="seconds")}
    sheet["table"] = meta
    for row in range(r1, r2 + 1):
        for col in range(c1, c2 + 1):
            style = style_of(sheet, cell_ref(row, col))
            if row == r1:
                style.update({"bold": True, "fill": "#14263D", "color": "#FFFFFF",
                              "align": "center"})
            elif banded and (row - r1) % 2 == 0:
                style["fill"] = "#F2F5F9"
            sheet.setdefault("cells", {}).setdefault(cell_ref(row, col), {"v": ""})["style"] = style
    return meta


def _bounds_from_ref(range_ref):
    match = re.match(r"^\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?$",
                     str(range_ref or "").upper())
    if not match:
        return 1, 1, 1, 1
    c1, r1 = col_index(match.group(1)), int(match.group(2))
    c2 = col_index(match.group(3) or match.group(1))
    r2 = int(match.group(4) or match.group(2))
    return min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def clear_table(sheet):
    bounds = table_bounds(sheet)
    sheet["table"] = None
    if bounds:
        r1, c1, r2, c2 = bounds
        for row in range(r1, r2 + 1):
            for col in range(c1, c2 + 1):
                cell = (sheet.get("cells") or {}).get(cell_ref(row, col))
                if cell:
                    style = dict(cell.get("style") or {})
                    for key in ("fill",):
                        style.pop(key, None)
                    if row == r1:
                        style.pop("bold", None)
                        style.pop("color", None)
                    cell["style"] = style


def table_totals(sheet):
    meta = sheet.get("table")
    if not meta:
        return None
    bounds = table_bounds(sheet)
    if not bounds:
        return None
    r1, c1, r2, c2 = bounds
    row = r2 + 1
    set_cell(sheet, cell_ref(row, c1), "Total", {"bold": True, "fill": "#FFF1E2"})
    for col in range(c1 + 1, c2 + 1):
        ref = cell_ref(row, col)
        fmt = style_of(sheet, cell_ref(r2, col)).get("fmt", "text")
        if fmt in ("money", "number", "quantity", "integer", "percent"):
            set_cell(sheet, ref, "=SOMME(%s%d:%s%d)" % (
                col_letters(col), r1 + 1, col_letters(col), r2),
                {"bold": True, "fill": "#FFF1E2", "fmt": fmt})
        else:
            set_cell(sheet, ref, "", {"fill": "#FFF1E2"})
    meta["range"] = "%s%d:%s%d" % (col_letters(c1), r1, col_letters(c2), row)
    meta["totals"] = True
    return row


def sort_table(sheet, column_index, descending=False, has_header=True):
    bounds = table_bounds(sheet) or used_range(sheet)
    r1, c1, r2, c2 = bounds
    start = r1 + 1 if has_header else r1
    rows = []
    for row in range(start, r2 + 1):
        rows.append([get_raw(sheet, cell_ref(row, col)) for col in range(c1, c2 + 1)])
    column = max(0, int(column_index) - c1)

    def key(row):
        value = parse_literal(row[column]) if column < len(row) else ""
        if value is None:
            return (2, 0, "")
        if isinstance(value, (int, float)):
            return (0, value, "")
        if isinstance(value, dt.date):
            return (0, date_serial(value), "")
        return (1, 0, text_value(value).lower())

    rows.sort(key=key, reverse=bool(descending))
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            set_cell(sheet, cell_ref(start + i, c1 + j), value)
    return len(rows)


def compute_sheet(book, sheet_name):
    """Renvoie {ref: valeur} pour toutes les cellules non vides."""
    evaluator = Evaluator(book, sheet_name)
    target = sheet(book, sheet_name)
    if not target:
        return {}
    result = {}
    for ref, cell in (target.get("cells") or {}).items():
        if cell.get("v") in (None, ""):
            continue
        result[ref] = evaluator.value(sheet_name, ref)
    return result


def display_cell(book, sheet_name, ref, values=None):
    target = sheet(book, sheet_name)
    if not target:
        return ""
    cell = (target.get("cells") or {}).get(normalize_ref(ref)) or {}
    raw = cell.get("v", "")
    if raw in (None, ""):
        return ""
    values = values if values is not None else compute_sheet(book, sheet_name)
    value = values.get(normalize_ref(ref))
    return display_value(value, cell.get("style"), is_formula(raw))


def print_ast(node):
    """Réécrit une formule analysée en syntaxe Excel (anglais, virgules)."""
    kind = node[0]
    if kind == "num":
        value = float(node[1])
        return str(int(value)) if value.is_integer() else repr(value)
    if kind == "str":
        return '"' + str(node[1]).replace('"', '""') + '"'
    if kind == "bool":
        return "TRUE" if node[1] else "FALSE"
    if kind == "ref":
        if node[1] and node[1] != "":
            return "%s!%s" % (node[1], node[2])
        return node[2]
    if kind == "range":
        prefix = (node[1] + "!") if node[1] else ""
        return "%s%s:%s" % (prefix, node[2], node[3])
    if kind == "table":
        return "%s[%s]" % (node[1], node[2])
    if kind == "percent":
        return "(%s%%)" % print_ast(node[1])
    if kind == "un":
        return "(%s%s)" % (node[1], print_ast(node[2]))
    if kind == "bin":
        return "(%s%s%s)" % (print_ast(node[2]), node[1], print_ast(node[3]))
    if kind == "func":
        args = ",".join(print_ast(arg) for arg in node[2])
        return "%s(%s)" % (node[1], args)
    raise FormulaError(ERROR_VALUE)


def to_excel_formula(formula):
    """Traduit une formule Tableur en formule XLSX canonique.

    L'analyseur interne connaît les noms français, les points-virgules et la
    virgule décimale ; le texte produit utilise les noms anglais, la virgule
    comme séparateur et le point décimal, comme l'exige le format XLSX.
    """
    text = str(formula or "").lstrip("=")
    try:
        ast = Parser("=" + text, None, "").parse()
        return "=" + print_ast(ast)
    except Exception:
        # Repli tolérant : noms français reconnus et séparateurs convertis.
        def repl(match):
            return canonical_function(match.group(1)) + "("
        text = re.sub(r"\b([A-Za-z_][A-Za-z0-9_.]*)\s*\(", repl, text)
        return "=" + text.replace(";", ",")


def to_excel_value(value, fmt):
    if isinstance(value, str) and value in ERROR_TEXT:
        return 0
    if fmt == "date" and isinstance(value, str):
        date = to_date(value)
        if date:
            return date
    if isinstance(value, dt.datetime):
        return value.date()
    return value


SHIFT_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_.$])(\$?)([A-Za-z]{1,3})(\$?)(\d+)(?![A-Za-z0-9_(])")


def shift_formula(formula, row_delta=0, col_delta=0):
    """Décale les références A1 d'une formule (export vers une autre origine)."""
    parts = re.split(r'("(?:[^"]|"")*")', str(formula or ""))

    def repl(match):
        dollar_col, letters, dollar_row, digits = match.groups()
        col = col_index(letters) + int(col_delta)
        row = int(digits) + int(row_delta)
        col = max(1, min(MAX_COLS, col))
        row = max(1, min(MAX_ROWS, row))
        return "%s%s%s%d" % (dollar_col, col_letters(col), dollar_row, row)

    for i in range(0, len(parts), 2):
        parts[i] = SHIFT_REF_RE.sub(repl, parts[i])
    return "".join(parts)


# ---------------------------------------------------------------------------
# modèles de classeurs
# ---------------------------------------------------------------------------
def _put(sheet, row, col, value, fmt="text", bold=False, fill="", align=""):
    style = {"fmt": fmt}
    if bold:
        style["bold"] = True
    if fill:
        style["fill"] = fill
    if align:
        style["align"] = align
    return set_cell(sheet, cell_ref(row, col), value, style)


def _headers(sheet, row, labels, widths=None):
    for i, label in enumerate(labels, start=1):
        _put(sheet, row, i, label, "text", True, "#14263D")
        style = style_of(sheet, cell_ref(row, i))
        style["color"] = "#FFFFFF"
        style["align"] = "center"
        set_style(sheet, cell_ref(row, i), **style)
    if widths:
        for i, width in enumerate(widths, start=1):
            sheet.setdefault("col_widths", {})[col_letters(i)] = width


def template_budget():
    sheet = new_sheet("Budget", 34, 8)
    book = new_workbook("Budget prévisionnel", sheets=[sheet])
    sheet = book["sheets"]["Budget"]
    _put(sheet, 1, 1, "Budget prévisionnel", "text", True)
    set_style(sheet, "A1", fill="#14263D", color="#FFFFFF")
    _put(sheet, 2, 1, "Poste", "text", True, "#EAF1FF")
    _put(sheet, 2, 2, "Prévu", "text", True, "#EAF1FF")
    _put(sheet, 2, 3, "Réalisé", "text", True, "#EAF1FF")
    _put(sheet, 2, 4, "Écart", "text", True, "#EAF1FF")
    _put(sheet, 2, 5, "Consommation", "text", True, "#EAF1FF")
    rows = [
        ("Loyer", 1450, 1450), ("Assurances", 210, 198), ("Logiciels", 149, 149),
        ("Salaires", 8600, 8420), ("Publicité", 650, 720), ("Déplacements", 380, 410),
        ("Fournitures", 220, 186), ("Énergie", 310, 352),
    ]
    for i, (label, planned, actual) in enumerate(rows, start=3):
        _put(sheet, i, 1, label)
        _put(sheet, i, 2, planned, "money")
        _put(sheet, i, 3, actual, "money")
        _put(sheet, i, 4, "=B%d-C%d" % (i, i), "money")
        _put(sheet, i, 5, "=SI(B%d=0;0;C%d/B%d)" % (i, i, i), "percent")
    _put(sheet, 11, 1, "Total", "text", True, "#FFF1E2")
    _put(sheet, 11, 2, "=SOMME(B3:B10)", "money", True, "#FFF1E2")
    _put(sheet, 11, 3, "=SOMME(C3:C10)", "money", True, "#FFF1E2")
    _put(sheet, 11, 4, "=B11-C11", "money", True, "#FFF1E2")
    _put(sheet, 11, 5, "=SI(B11=0;0;C11/B11)", "percent", True, "#FFF1E2")
    sheet["col_widths"] = {"A": 150, "B": 100, "C": 100, "D": 100, "E": 120}
    make_table(sheet, "Budget", "A2:E11", totals=False)
    # La ligne 11 reste un total écrit à la main.
    sheet["table"]["range"] = "A2:E10"
    book["kind"] = "classeur"
    return book


def template_suivi():
    sheet = new_sheet("Suivi", 30, 9)
    book = new_workbook("Suivi des factures", sheets=[sheet])
    sheet = book["sheets"]["Suivi"]
    labels = ["Numéro", "Date", "Client", "Montant HT", "TVA", "Total TTC",
              "Encaissé", "Reste", "Statut"]
    _headers(sheet, 1, labels, [100, 90, 180, 110, 90, 110, 110, 110, 100])
    rows = [
        ("FA00000001", "18/01/2025", "Maison Lumen", 1525.00, 305.00, 1830.00, 1830.00, 0.00, "Payée"),
        ("FA00000002", "03/02/2025", "Atelier Brique", 2480.00, 496.00, 2976.00, 1200.00, 1776.00, "Partielle"),
        ("FA00000003", "21/02/2025", "Studio Nord", 940.00, 188.00, 1128.00, 1128.00, 0.00, "Payée"),
        ("FA00000004", "15/03/2025", "Maison Lumen", 3120.00, 624.00, 3744.00, 0.00, 3744.00, "À relancer"),
        ("FA00000005", "02/04/2025", "Galerie Rive", 680.00, 136.00, 816.00, 816.00, 0.00, "Payée"),
    ]
    for i, row in enumerate(rows, start=2):
        for j, value in enumerate(row, start=1):
            fmt = ("date" if j == 2 else "money" if 4 <= j <= 8 else "text")
            _put(sheet, i, j, value, fmt)
        _put(sheet, i, 8, "=F%d-G%d" % (i, i), "money")
    _put(sheet, 7, 1, "Total", "text", True, "#FFF1E2")
    for col in "DEFGH":
        _put(sheet, 7, "ABCDEFGH".index(col) + 1,
             "=SOMME(%s2:%s6)" % (col, col), "money", True, "#FFF1E2")
    make_table(sheet, "Factures", "A1:I6")
    sheet["table"]["range"] = "A1:I6"
    return book


def template_stock():
    sheet = new_sheet("Stock", 30, 8)
    book = new_workbook("Valorisation du stock", sheets=[sheet])
    sheet = book["sheets"]["Stock"]
    labels = ["Code", "Article", "Dépôt", "Stock", "PUMP", "Valeur", "Seuil", "Alerte"]
    _headers(sheet, 1, labels, [100, 200, 140, 80, 100, 110, 80, 90])
    rows = [
        ("ART001", "Fauteuil Lumen", "Dépôt principal", 24, 182.40, 8),
        ("ART002", "Table Orme massif", "Dépôt principal", 7, 604.00, 3),
        ("ART003", "Lampe Halo", "Dépôt principal", 42, 46.50, 12),
        ("ART006", "Étagère Rive", "Dépôt principal", 11, 205.00, 4),
    ]
    for i, (code, label, depot, stock, pump, seuil) in enumerate(rows, start=2):
        _put(sheet, i, 1, code)
        _put(sheet, i, 2, label)
        _put(sheet, i, 3, depot)
        _put(sheet, i, 4, stock, "quantity")
        _put(sheet, i, 5, pump, "money")
        _put(sheet, i, 6, "=D%d*E%d" % (i, i), "money")
        _put(sheet, i, 7, seuil, "quantity")
        _put(sheet, i, 8, '=SI(D%d<=G%d;"À commander";"OK")' % (i, i))
    _put(sheet, 7, 1, "Total", "text", True, "#FFF1E2")
    _put(sheet, 7, 6, "=SOMME(F2:F5)", "money", True, "#FFF1E2")
    make_table(sheet, "Stock", "A1:H5")
    sheet["table"]["range"] = "A1:H5"
    return book


def template_facture():
    sheet = new_sheet("Facture", 30, 6)
    book = new_workbook("Calcul de facture", sheets=[sheet])
    sheet = book["sheets"]["Facture"]
    _put(sheet, 1, 1, "Calcul de facture", "text", True)
    set_style(sheet, "A1", fill="#14263D", color="#FFFFFF")
    _put(sheet, 3, 1, "Désignation", "text", True, "#EAF1FF")
    _put(sheet, 3, 2, "Qté", "text", True, "#EAF1FF")
    _put(sheet, 3, 3, "PU HT", "text", True, "#EAF1FF")
    _put(sheet, 3, 4, "TVA", "text", True, "#EAF1FF")
    _put(sheet, 3, 5, "Montant HT", "text", True, "#EAF1FF")
    _put(sheet, 3, 6, "Montant TTC", "text", True, "#EAF1FF")
    rows = [("Fauteuil Lumen", 4, 349, 0.20), ("Table Orme", 1, 990, 0.20),
            ("Livraison", 1, 120, 0.20)]
    for i, (label, qty, pu, tv) in enumerate(rows, start=4):
        _put(sheet, i, 1, label)
        _put(sheet, i, 2, qty, "quantity")
        _put(sheet, i, 3, pu, "money")
        _put(sheet, i, 4, tv, "percent")
        _put(sheet, i, 5, "=B%d*C%d" % (i, i), "money")
        _put(sheet, i, 6, "=E%d*(1+D%d)" % (i, i), "money")
    _put(sheet, 7, 1, "Total HT", "text", True)
    _put(sheet, 7, 5, "=SOMME(E4:E6)", "money", True)
    _put(sheet, 7, 6, "=SOMME(F4:F6)", "money", True)
    _put(sheet, 8, 1, "TVA", "text", True)
    _put(sheet, 8, 5, "=F7-E7", "money", True)
    _put(sheet, 9, 1, "Total TTC", "text", True)
    _put(sheet, 9, 6, "=F7", "money", True)
    sheet["col_widths"] = {"A": 180, "B": 70, "C": 100, "D": 70, "E": 110, "F": 110}
    make_table(sheet, "Lignes", "A3:F6")
    sheet["table"]["range"] = "A3:F6"
    return book


def template_appel_offres():
    """Dossier d'appel d'offres : checklist, mémoire, prix, planning.

    Le classeur réunit les tableaux qu'un candidat doit produire pour une
    réponse normale : pièces administratives, mémoire technique, références,
    bordereau des prix et planning.
    """
    checklist = new_sheet("Checklist AO", 40, 6)
    memo = new_sheet("Mémoire technique", 30, 5)
    refs = new_sheet("Références", 25, 6)
    prices = new_sheet("Bordereau des prix", 34, 7)
    planning = new_sheet("Planning", 28, 5)
    book = new_workbook("Dossier d'appel d'offres",
                        sheets=[checklist, memo, refs, prices, planning])
    checklist = book["sheets"]["Checklist AO"]
    _put(checklist, 1, 1, "Dossier d'appel d'offres — checklist des pièces",
         "text", True)
    set_style(checklist, "A1", fill="#14263D", color="#FFFFFF")
    _headers(checklist, 2, ["Pièce à produire", "Obligatoire", "Responsable",
                            "Statut", "Date", "Remarque"],
             [300, 100, 150, 110, 100, 220])
    pieces = [
        ("Lettre de soumission signée", "Oui", "Direction", "À faire"),
        ("Acte d'engagement", "Oui", "Direction", "À faire"),
        ("Mémoire technique", "Oui", "Technique", "En cours"),
        ("Présentation de la société", "Oui", "Commercial", "À faire"),
        ("Références et certificats", "Oui", "Commercial", "En cours"),
        ("CV des intervenants", "Oui", "RH", "À faire"),
        ("Kbis de moins de 3 mois", "Oui", "Administratif", "À faire"),
        ("Attestation fiscale", "Oui", "Comptabilité", "À faire"),
        ("Attestation URSSAF", "Oui", "Comptabilité", "À faire"),
        ("Assurance RC professionnelle", "Oui", "Administratif", "À faire"),
        ("Bordereau des prix", "Oui", "Commercial", "À faire"),
        ("Planning prévisionnel", "Oui", "Technique", "À faire"),
    ]
    for i, (label, required, owner, status) in enumerate(pieces, start=3):
        _put(checklist, i, 1, label)
        _put(checklist, i, 2, required, "text", False, "", "center")
        _put(checklist, i, 3, owner)
        _put(checklist, i, 4, status)
        _put(checklist, i, 5, "", "date")
        _put(checklist, i, 6, "")
    make_table(checklist, "Checklist", "A2:F15")
    checklist["table"]["range"] = "A2:F14"

    memo = book["sheets"]["Mémoire technique"]
    _put(memo, 1, 1, "Mémoire technique — réponse aux critères", "text", True)
    set_style(memo, "A1", fill="#14263D", color="#FFFFFF")
    _headers(memo, 2, ["Critère d'évaluation", "Pondération", "Réponse proposée",
                       "Preuve / référence", "Score"], [260, 100, 420, 220, 80])
    criteria = [
        ("Compréhension du besoin", "20 %", "Analyse du contexte et des enjeux"),
        ("Méthode et organisation", "25 %", "Phasage, gouvernance, livrables"),
        ("Moyens humains", "20 %", "Équipe, profils, disponibilité"),
        ("Moyens techniques", "15 %", "Outils, plateformes, locaux"),
        ("Qualité et suivi", "10 %", "Indicateurs, réunions, comptes rendus"),
        ("Démarche RSE", "10 %", "Emploi, formation, environnement"),
    ]
    for i, (label, weight, answer) in enumerate(criteria, start=3):
        _put(memo, i, 1, label)
        _put(memo, i, 2, weight, "text", False, "", "center")
        _put(memo, i, 3, answer)
        _put(memo, i, 4, "")
        _put(memo, i, 5, "")
    _put(memo, 9, 1, "Total", "text", True, "#FFF1E2")
    _put(memo, 9, 2, "100 %", "text", True, "#FFF1E2")
    make_table(memo, "Critères", "A2:E8")
    memo["table"]["range"] = "A2:E8"

    refs = book["sheets"]["Références"]
    _put(refs, 1, 1, "Références de marchés comparables", "text", True)
    set_style(refs, "A1", fill="#14263D", color="#FFFFFF")
    _headers(refs, 2, ["Client", "Objet du marché", "Montant HT", "Année",
                       "Contact", "Pièce jointe"], [180, 320, 120, 80, 180, 160])
    examples = [
        ("Mairie de Vannes", "Accompagnement formation", 42000, 2025),
        ("Maison Lumen", "Prestation de conseil", 18500, 2024),
        ("Atelier Brique", "Réalisation et suivi", 27600, 2024),
        ("", "", 0, 0),
    ]
    for i, (client, label, amount, year) in enumerate(examples, start=3):
        _put(refs, i, 1, client)
        _put(refs, i, 2, label)
        _put(refs, i, 3, amount, "money")
        _put(refs, i, 4, year, "integer")
        _put(refs, i, 5, "")
        _put(refs, i, 6, "")
    _put(refs, 7, 1, "Total des références", "text", True, "#FFF1E2")
    _put(refs, 7, 3, "=SOMME(C3:C6)", "money", True, "#FFF1E2")
    make_table(refs, "Références", "A2:F6")
    refs["table"]["range"] = "A2:F6"

    prices = book["sheets"]["Bordereau des prix"]
    _put(prices, 1, 1, "Bordereau des prix — offre financière", "text", True)
    set_style(prices, "A1", fill="#14263D", color="#FFFFFF")
    _headers(prices, 2, ["Désignation", "Unité", "Quantité", "PU HT",
                         "Total HT", "TVA %", "Total TTC"],
             [300, 80, 90, 110, 120, 80, 120])
    lines = [
        ("Prestation principale", "forfait", 1, 0),
        ("Journée d'intervention", "jour", 10, 0),
        ("Déplacements", "forfait", 1, 0),
        ("Option — maintenance annuelle", "an", 1, 0),
    ]
    for i, (label, unit, qty, price) in enumerate(lines, start=3):
        _put(prices, i, 1, label)
        _put(prices, i, 2, unit)
        _put(prices, i, 3, qty, "quantity")
        _put(prices, i, 4, price, "money")
        _put(prices, i, 5, "=C%d*D%d" % (i, i), "money")
        _put(prices, i, 6, 20, "number")
        _put(prices, i, 7, "=E%d*(1+F%d/100)" % (i, i), "money")
    _put(prices, 8, 1, "Total HT", "text", True, "#FFF1E2")
    _put(prices, 8, 5, "=SOMME(E3:E6)", "money", True, "#FFF1E2")
    _put(prices, 9, 1, "TVA", "text", True)
    _put(prices, 9, 5, "=SOMME(G3:G6)-E8", "money", True)
    _put(prices, 10, 1, "Total TTC", "text", True)
    _put(prices, 10, 5, "=SOMME(G3:G6)", "money", True)
    make_table(prices, "Bordereau", "A2:G6")
    prices["table"]["range"] = "A2:G6"

    planning = book["sheets"]["Planning"]
    _put(planning, 1, 1, "Planning prévisionnel de la réponse", "text", True)
    set_style(planning, "A1", fill="#14263D", color="#FFFFFF")
    _headers(planning, 2, ["Phase / jalon", "Responsable", "Début",
                           "Durée (jours)", "Fin"], [300, 180, 120, 120, 120])
    phases = [
        ("Réunion de lancement", "Chef de projet", "", 1),
        ("Analyse du cahier des charges", "Technique", "", 5),
        ("Rédaction du mémoire", "Technique", "", 10),
        ("Chiffrage et bordereau", "Commercial", "", 4),
        ("Relecture et signature", "Direction", "", 2),
        ("Remise de l'offre", "Direction", "", 1),
    ]
    for i, (label, owner, start, days) in enumerate(phases, start=3):
        _put(planning, i, 1, label)
        _put(planning, i, 2, owner)
        _put(planning, i, 3, start, "date")
        _put(planning, i, 4, days, "integer")
        _put(planning, i, 5, "", "date")
    make_table(planning, "Planning", "A2:E9")
    planning["table"]["range"] = "A2:E8"
    book["kind"] = "classeur"
    return book


def template_dashboard():
    """Tableau de bord commercial : ventes par mois, écarts et régions.

    Le classeur d'exemple de Gridcraft : un tableau de bord avec une ligne de
    totaux, des écarts colorés et une feuille de détail par région.
    """
    dash = new_sheet("Tableau de bord", 34, 9)
    detail = new_sheet("Ventes par région", 34, 7)
    book = new_workbook("Tableau de bord commercial", sheets=[dash, detail])
    dash = book["sheets"]["Tableau de bord"]
    _put(dash, 1, 1, "TABLEAU DE BORD", "text", True)
    for col in range(1, 7):
        set_style(dash, cell_ref(1, col), fill="#147A40", color="#FFFFFF")
    _put(dash, 2, 1, "Exercice 2026 — ventes mensuelles et objectifs",
         "text")
    _put(dash, 3, 1, "Mois", "text", True, "#147A40")
    _put(dash, 3, 2, "Ventes HT", "text", True, "#147A40")
    _put(dash, 3, 3, "Objectif", "text", True, "#147A40")
    _put(dash, 3, 4, "Écart", "text", True, "#147A40")
    _put(dash, 3, 5, "Taux", "text", True, "#147A40")
    _put(dash, 3, 6, "Marge", "text", True, "#147A40")
    for col in range(1, 7):
        set_style(dash, cell_ref(3, col), color="#FFFFFF")
    months = [
        ("Janvier", 12400, 12000, 5208), ("Février", 13850, 13000, 5817),
        ("Mars", 15200, 14500, 6384), ("Avril", 14100, 15000, 5922),
        ("Mai", 16800, 15500, 7056), ("Juin", 17450, 16000, 7329),
    ]
    for index, (month, sales, target, margin) in enumerate(months, start=4):
        _put(dash, index, 1, month)
        _put(dash, index, 2, sales, "money")
        _put(dash, index, 3, target, "money")
        _put(dash, index, 4, "=B%d-C%d" % (index, index), "money")
        _put(dash, index, 5, "=SI(C%d=0;0;B%d/C%d)" % (index, index, index),
             "percent")
        _put(dash, index, 6, margin, "money")
        positif = sales >= target
        set_style(dash, "D%d" % index,
                  fill="#E6F4EC" if positif else "#FDE8E8",
                  color="#0E5A2E" if positif else "#B42318")
    _put(dash, 10, 1, "Total", "text", True, "#E6F4EC")
    for col, letter in ((2, "B"), (3, "C"), (4, "D"), (6, "F")):
        _put(dash, 10, col, "=SOMME(%s4:%s9)" % (letter, letter), "money",
             True, "#E6F4EC")
    _put(dash, 10, 5, "=SI(C10=0;0;B10/C10)", "percent", True, "#E6F4EC")
    _put(dash, 3, 7, "Indicateur", "text", True, "#14263D")
    _put(dash, 3, 8, "Valeur", "text", True, "#14263D")
    for col in (7, 8):
        set_style(dash, cell_ref(3, col), color="#FFFFFF")
    _put(dash, 4, 7, "CA réalisé")
    _put(dash, 4, 8, "=B10", "money", True)
    _put(dash, 5, 7, "Objectif")
    _put(dash, 5, 8, "=C10", "money")
    _put(dash, 6, 7, "Écart")
    _put(dash, 6, 8, "=B10-C10", "money", True)
    _put(dash, 7, 7, "Taux de réalisation")
    _put(dash, 7, 8, "=SI(C10=0;0;B10/C10)", "percent", True)
    _put(dash, 8, 7, "Marge totale")
    _put(dash, 8, 8, "=F10", "money")
    set_style(dash, "H8", fill="#E6F4EC")
    dash["col_widths"] = {"A": 150, "B": 120, "C": 120, "D": 110,
                          "E": 90, "F": 120, "G": 170, "H": 120}
    make_table(dash, "Ventes mensuelles", "A3:F9", totals=False)
    dash["table"]["range"] = "A3:F9"

    detail = book["sheets"]["Ventes par région"]
    _put(detail, 1, 1, "Ventes par région et par produit", "text", True)
    set_style(detail, "A1", fill="#147A40", color="#FFFFFF")
    _put(detail, 3, 1, "Région", "text", True, "#E6F4EC")
    _put(detail, 3, 2, "Produit", "text", True, "#E6F4EC")
    _put(detail, 3, 3, "CA HT", "text", True, "#E6F4EC")
    _put(detail, 3, 4, "Marge", "text", True, "#E6F4EC")
    _put(detail, 3, 5, "Taux de marge", "text", True, "#E6F4EC")
    rows = [
        ("Île-de-France", "Fauteuil Lumen", 24800, 10416),
        ("Île-de-France", "Table Orme", 18600, 7812),
        ("Auvergne-Rhône-Alpes", "Fauteuil Lumen", 16400, 6888),
        ("Auvergne-Rhône-Alpes", "Lampe Halo", 9200, 3864),
        ("Nouvelle-Aquitaine", "Table Orme", 13800, 5796),
        ("Nouvelle-Aquitaine", "Étagère Rive", 7400, 3108),
        ("Occitanie", "Lampe Halo", 6800, 2856),
        ("Occitanie", "Fauteuil Lumen", 8100, 3402),
    ]
    for index, (region, product, ca, margin) in enumerate(rows, start=4):
        _put(detail, index, 1, region)
        _put(detail, index, 2, product)
        _put(detail, index, 3, ca, "money")
        _put(detail, index, 4, margin, "money")
        _put(detail, index, 5, "=SI(C%d=0;0;D%d/C%d)" % (index, index, index),
             "percent")
    _put(detail, 12, 1, "Total", "text", True, "#E6F4EC")
    _put(detail, 12, 3, "=SOMME(C4:C11)", "money", True, "#E6F4EC")
    _put(detail, 12, 4, "=SOMME(D4:D11)", "money", True, "#E6F4EC")
    _put(detail, 12, 5, "=SI(C12=0;0;D12/C12)", "percent", True, "#E6F4EC")
    detail["col_widths"] = {"A": 220, "B": 180, "C": 120, "D": 110, "E": 120}
    make_table(detail, "Ventes", "A3:E11", totals=False)
    detail["table"]["range"] = "A3:E11"
    return book


TEMPLATES = [
    {"id": "vide", "name": "Classeur vierge", "description": "Feuille de calcul vide, prête à saisir.",
     "factory": None},
    {"id": "dashboard", "name": "Tableau de bord commercial",
     "description": "Ventes mensuelles, objectifs, écarts, marge et détail par région.",
     "factory": template_dashboard},
    {"id": "appel_offres", "name": "Dossier d'appel d'offres",
     "description": "Checklist des pièces, mémoire technique, références, bordereau des prix et planning.",
     "factory": template_appel_offres},
    {"id": "budget", "name": "Budget prévisionnel", "description": "Postes, prévu, réalisé, écart et consommation.",
     "factory": template_budget},
    {"id": "suivi", "name": "Suivi des factures", "description": "Factures, encaissements, reste dû et statut.",
     "factory": template_suivi},
    {"id": "stock", "name": "Valorisation du stock", "description": "Stock réel, PUMP, valeur et alerte de seuil.",
     "factory": template_stock},
    {"id": "facture", "name": "Calcul de facture", "description": "Lignes, TVA, total HT et TTC avec formules.",
     "factory": template_facture},
]
TEMPLATE_BY_ID = {t["id"]: t for t in TEMPLATES}


def from_template(template_id="vide"):
    template = TEMPLATE_BY_ID.get(str(template_id)) or TEMPLATE_BY_ID["vide"]
    book = template["factory"]() if template["factory"] else new_workbook("Nouveau classeur")
    book["id"] = new_id()
    book["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    return book


# ---------------------------------------------------------------------------
# jeux de données du dossier
# ---------------------------------------------------------------------------
FMT_MONEY = "money"
FMT_DATE = "date"
FMT_QTY = "quantity"
FMT_TEXT = "text"
FMT_PERCENT = "percent"
FMT_INT = "integer"


def _doc_type(typ):
    typ = int(typ or 0)
    return model.SALE_TYPES.get(typ) or model.PURCHASE_TYPES.get(typ) or "Document %s" % typ


def _state(doc):
    try:
        return model.DOC_STATE.get(int(doc.get("state", 0)), "En cours")
    except (TypeError, ValueError):
        return "En cours"


def _status(partner):
    try:
        return model.STATUS_LABELS.get(int(partner.get("active_state", 0)), "Actif")
    except (TypeError, ValueError):
        return "Actif"


def _p(partner, key, default=""):
    value = (partner or {}).get(key, default)
    return "" if value is None else value


def _date(value):
    return to_date(value) or value or ""


def dataset_articles(dossier):
    columns = [
        ("Code", 12, FMT_TEXT), ("Désignation", 34, FMT_TEXT), ("Type", 16, FMT_TEXT),
        ("Famille", 16, FMT_TEXT), ("Sous-famille", 16, FMT_TEXT), ("Unité", 8, FMT_TEXT),
        ("PA HT", 11, FMT_MONEY), ("Frais %", 9, FMT_PERCENT), ("PV HT", 11, FMT_MONEY),
        ("TVA %", 8, FMT_PERCENT), ("Stock réel", 10, FMT_QTY),
        ("Stock virtuel", 11, FMT_QTY), ("Réservé", 10, FMT_QTY),
        ("Seuil", 9, FMT_QTY), ("Dépôt", 16, FMT_TEXT),
        ("Emplacement", 11, FMT_TEXT), ("Code-barres", 15, FMT_TEXT),
        ("Éco-contribution", 13, FMT_MONEY), ("Compte vente", 13, FMT_TEXT),
        ("Compte achat", 13, FMT_TEXT),
    ]
    rows = []
    for item in dossier.items:
        rows.append([
            _p(item, "id"), _p(item, "caption"),
            model.ITEM_TYPES.get(int(item.get("type", 0)), "Bien"),
            _p(item, "family"), _p(item, "subfamily"), _p(item, "unit"),
            item.get("purchase_price") or 0, (item.get("charge_rate") or 0) / 100.0,
            item.get("sale_price_ht") or 0, (item.get("vat_rate") or 0) / 100.0,
            item.get("real_stock") or 0, item.get("virtual_stock") or 0,
            item.get("reserved_stock") or 0,
            item.get("reorder_level") or 0, _p(item, "storehouse"), _p(item, "location"),
            _p(item, "barcode"), item.get("ecotax") or 0, _p(item, "account_sale"),
            _p(item, "account_purchase"),
        ])
    return {"name": "Articles", "columns": columns, "rows": rows}


def _partner_dataset(dossier, kind, name):
    columns = [
        ("Code", 12, FMT_TEXT), ("Nom", 30, FMT_TEXT), ("Type", 11, FMT_TEXT),
        ("Statut", 12, FMT_TEXT), ("Forme", 12, FMT_TEXT), ("SIREN", 12, FMT_TEXT),
        ("SIRET", 16, FMT_TEXT), ("TVA intra.", 16, FMT_TEXT), ("Adresse", 30, FMT_TEXT),
        ("Code postal", 10, FMT_TEXT), ("Ville", 18, FMT_TEXT), ("Pays", 7, FMT_TEXT),
        ("Email", 28, FMT_TEXT), ("Téléphone", 16, FMT_TEXT), ("Commercial", 16, FMT_TEXT),
        ("Remise %", 9, FMT_PERCENT), ("Escompte %", 10, FMT_PERCENT),
        ("Mode de règlement", 20, FMT_TEXT), ("Délai (j)", 9, FMT_INT),
        ("Encours autorisé", 14, FMT_MONEY), ("Compte", 11, FMT_TEXT),
        ("Auxiliaire", 15, FMT_TEXT),
    ]
    rows = []
    for partner in dossier.partners:
        if partner.get("kind") != kind:
            continue
        rows.append([
            _p(partner, "id"), _p(partner, "name"),
            "Prospect" if partner.get("is_prospect") else ("Client" if kind == "customer" else "Fournisseur"),
            _status(partner), _p(partner, "legal_form"), _p(partner, "siren"),
            _p(partner, "siret"), _p(partner, "vat_number"), _p(partner, "address1"),
            _p(partner, "zip"), _p(partner, "city"), _p(partner, "country"),
            _p(partner, "email"), _p(partner, "phone"), _p(partner, "colleague"),
            (partner.get("discount") or 0) / 100.0,
            (partner.get("financial_discount") or 0) / 100.0,
            _p(partner, "settlement_mode"), partner.get("due_days") or 0,
            partner.get("allowed_amount") or 0, _p(partner, "account"),
            _p(partner, "subsidiary"),
        ])
    return {"name": name, "columns": columns, "rows": rows}


def dataset_customers(dossier):
    return _partner_dataset(dossier, "customer", "Clients")


def dataset_suppliers(dossier):
    return _partner_dataset(dossier, "supplier", "Fournisseurs")


def _document_dataset(dossier, flow, name):
    columns = [
        ("Numéro", 14, FMT_TEXT), ("Type", 20, FMT_TEXT), ("Date", 11, FMT_DATE),
        ("Échéance", 11, FMT_DATE), ("Tiers", 30, FMT_TEXT), ("Référence", 16, FMT_TEXT),
        ("État", 12, FMT_TEXT), ("Validation", 11, FMT_TEXT), ("Total HT", 13, FMT_MONEY),
        ("TVA", 12, FMT_MONEY), ("Total TTC", 13, FMT_MONEY),
        ("Net à payer", 13, FMT_MONEY), ("Commercial", 16, FMT_TEXT),
        ("Mode de règlement", 20, FMT_TEXT), ("Série", 7, FMT_TEXT),
    ]
    rows = []
    for doc in dossier.documents:
        if doc.get("flow") != flow:
            continue
        totals = doc.get("totals") or {}
        rows.append([
            _p(doc, "number"), _doc_type(doc.get("type")), _date(doc.get("date")),
            _date(doc.get("due_date")), _p(doc, "partner_name"),
            _p(doc, "reference"), _state(doc),
            "Validée" if doc.get("validation_state") else "Brouillon",
            totals.get("amount_ht") or 0, totals.get("vat") or 0,
            totals.get("amount_ttc") or 0, totals.get("net_to_pay") or 0,
            _p(doc, "colleague"), _p(doc, "payment_mode"), _p(doc, "series"),
        ])
    return {"name": name, "columns": columns, "rows": rows}


def dataset_sale_docs(dossier):
    return _document_dataset(dossier, "sale", "Documents de vente")


def dataset_purchase_docs(dossier):
    return _document_dataset(dossier, "purchase", "Documents achats")


def _line_dataset(dossier, flow, name):
    columns = [
        ("Numéro", 14, FMT_TEXT), ("Type", 18, FMT_TEXT), ("Date", 11, FMT_DATE),
        ("Tiers", 28, FMT_TEXT), ("Code article", 12, FMT_TEXT),
        ("Désignation", 32, FMT_TEXT), ("Qté", 8, FMT_QTY), ("Unité", 8, FMT_TEXT),
        ("PU HT", 11, FMT_MONEY), ("Remise %", 9, FMT_PERCENT),
        ("TVA %", 8, FMT_PERCENT), ("Montant HT", 13, FMT_MONEY),
        ("TVA", 11, FMT_MONEY), ("TTC", 12, FMT_MONEY),
    ]
    rows = []
    for doc in dossier.documents:
        if doc.get("flow") != flow:
            continue
        for line in doc.get("lines") or []:
            qty = line.get("qty") or 0
            pu = line.get("pu_ht") or 0
            discount = (line.get("discount") or 0) / 100.0
            vat = (line.get("vat_rate") or 0) / 100.0
            net_ht = line.get("net_ht")
            if net_ht is None:
                net_ht = qty * pu * (1 - discount)
            tax = float(net_ht) * vat
            rows.append([
                _p(doc, "number"), _doc_type(doc.get("type")), _date(doc.get("date")),
                _p(doc, "partner_name"), _p(line, "item_id"), _p(line, "caption"),
                qty, _p(line, "unit"), pu, discount, vat, net_ht, tax,
                float(net_ht) + tax,
            ])
    return {"name": name, "columns": columns, "rows": rows}


def dataset_sale_lines(dossier):
    return _line_dataset(dossier, "sale", "Lignes clients")


def dataset_purchase_lines(dossier):
    return _line_dataset(dossier, "purchase", "Lignes achats")


def dataset_commitments(dossier):
    columns = [
        ("Type", 13, FMT_TEXT), ("Numéro", 14, FMT_TEXT), ("Tiers", 30, FMT_TEXT),
        ("Date", 11, FMT_DATE), ("Échéance", 11, FMT_DATE), ("Montant", 13, FMT_MONEY),
        ("Réglé", 12, FMT_MONEY), ("Reste dû", 13, FMT_MONEY), ("En retard", 10, FMT_TEXT),
        ("Mode", 20, FMT_TEXT),
    ]
    today = model.today()
    rows = []
    for item in dossier.data.get("commitments") or []:
        due = to_date(item.get("due_date"))
        remaining = float(item.get("remaining") or 0)
        rows.append([
            "Client" if item.get("kind") == "customer" else "Fournisseur",
            _p(item, "doc_number"), _p(item, "partner_name"), _date(item.get("date")),
            _date(item.get("due_date")), item.get("amount") or 0, item.get("paid") or 0,
            remaining, "Oui" if due and due < today and remaining > 0.005 else "Non",
            _p(item, "mode"),
        ])
    return {"name": "Échéancier", "columns": columns, "rows": rows}


def dataset_settlements(dossier):
    columns = [
        ("Date", 11, FMT_DATE), ("Type", 13, FMT_TEXT), ("Tiers", 30, FMT_TEXT),
        ("Montant", 13, FMT_MONEY), ("Mode", 20, FMT_TEXT), ("Banque", 24, FMT_TEXT),
        ("Référence", 16, FMT_TEXT),
    ]
    rows = []
    for item in dossier.data.get("settlements") or []:
        rows.append([
            _date(item.get("date")),
            "Client" if item.get("kind") == "customer" else "Fournisseur",
            _p(item, "partner_name"), item.get("amount") or 0, _p(item, "mode"),
            _p(item, "bank"), _p(item, "reference"),
        ])
    return {"name": "Règlements", "columns": columns, "rows": rows}


def dataset_stock(dossier):
    columns = [
        ("Code", 12, FMT_TEXT), ("Désignation", 32, FMT_TEXT), ("Dépôt", 18, FMT_TEXT),
        ("Stock réel", 10, FMT_QTY), ("Stock virtuel", 11, FMT_QTY),
        ("Réservé", 10, FMT_QTY),
        ("PUMP", 11, FMT_MONEY), ("Valeur", 13, FMT_MONEY), ("Seuil", 9, FMT_QTY),
        ("Alerte", 11, FMT_TEXT),
    ]
    rows = []
    for item in dossier.items:
        pump = float(item.get("pump") or item.get("purchase_price") or 0)
        stock = float(item.get("real_stock") or 0)
        rows.append([
            _p(item, "id"), _p(item, "caption"), _p(item, "storehouse"), stock,
            item.get("virtual_stock") or 0, item.get("reserved_stock") or 0,
            pump, stock * pump,
            item.get("reorder_level") or 0,
            "À commander" if stock <= float(item.get("reorder_level") or 0) else "OK",
        ])
    return {"name": "Stocks", "columns": columns, "rows": rows}


def dataset_families(dossier):
    columns = [
        ("Famille", 26, FMT_TEXT), ("Type", 12, FMT_TEXT), ("Parent", 20, FMT_TEXT),
        ("TVA %", 8, FMT_PERCENT), ("Frais %", 9, FMT_PERCENT),
        ("Marge %", 9, FMT_PERCENT), ("Géré en stock", 12, FMT_TEXT),
        ("Compte vente", 13, FMT_TEXT), ("Compte achat", 13, FMT_TEXT),
    ]
    rows = []
    for family in dossier.data.get("item_families") or []:
        rows.append([
            _p(family, "name"), "Article", _p(family, "parent_id"),
            (family.get("vat_rate") or 0) / 100.0 if family.get("vat_rate") is not None else "",
            (family.get("charge_rate") or 0) / 100.0 if family.get("charge_rate") is not None else "",
            (family.get("margin_rate") or 0) / 100.0 if family.get("margin_rate") is not None else "",
            "" if family.get("manage_stock") is None else ("Oui" if family.get("manage_stock") else "Non"),
            _p(family, "account_sale"), _p(family, "account_purchase"),
        ])
    for family in dossier.data.get("partner_families") or []:
        rows.append([
            _p(family, "name"), "Client / fournisseur", _p(family, "parent_id"),
            "", "", "", "", "", "",
        ])
    return {"name": "Familles", "columns": columns, "rows": rows}


def dataset_remittances(dossier):
    columns = [
        ("Référence", 24, FMT_TEXT), ("Date", 11, FMT_DATE),
        ("Banque", 26, FMT_TEXT), ("Montant", 13, FMT_MONEY),
        ("Règlements", 11, FMT_INT), ("Identifiants des règlements", 44, FMT_TEXT),
    ]
    rows = []
    for remittance in dossier.data.get("remittances") or []:
        rows.append([
            _p(remittance, "reference"), _date(remittance.get("date")),
            _p(remittance, "bank"), remittance.get("amount") or 0,
            int(remittance.get("count") or 0),
            ", ".join(remittance.get("settlement_ids") or []),
        ])
    return {"name": "Remises en banque", "columns": columns, "rows": rows}


def dataset_stock_movements(dossier):
    columns = [
        ("Date", 11, FMT_DATE), ("Article", 34, FMT_TEXT), ("Type", 9, FMT_TEXT),
        ("Quantité", 10, FMT_QTY), ("Dépôt", 18, FMT_TEXT),
        ("Document", 16, FMT_TEXT), ("Origine", 12, FMT_TEXT),
        ("Coût unitaire", 13, FMT_MONEY), ("Stock après", 11, FMT_QTY),
    ]
    rows = []
    for movement in dossier.data.get("stock_movements") or []:
        item = dossier.item(movement.get("item_id")) or {}
        rows.append([
            _date(movement.get("date")), _p(item, "caption"),
            _p(movement, "type"), movement.get("qty") or 0,
            _p(movement, "storehouse"), _p(movement, "document"),
            _p(movement, "source"), movement.get("unit_cost") or 0,
            movement.get("stock_after") or 0,
        ])
    return {"name": "Mouvements de stock", "columns": columns, "rows": rows}


def dataset_inventories(dossier):
    columns = [
        ("Numéro", 14, FMT_TEXT), ("Date", 11, FMT_DATE), ("Type", 12, FMT_TEXT),
        ("Dépôt", 18, FMT_TEXT), ("Lignes comptées", 14, FMT_INT),
        ("Articles ajustés", 14, FMT_INT), ("Valeur", 13, FMT_MONEY),
        ("Comptabilisé", 13, FMT_TEXT),
    ]
    rows = []
    for inventory in dossier.inventories:
        rows.append([
            _p(inventory, "number"), _date(inventory.get("date")),
            _p(inventory, "kind"), _p(inventory, "storehouse"),
            len(inventory.get("lines") or []), int(inventory.get("changed") or 0),
            inventory.get("value") or 0,
            "Oui" if inventory.get("transferred_to_accounting") else "Non",
        ])
    return {"name": "Inventaires", "columns": columns, "rows": rows}


def dataset_planning(dossier):
    columns = [
        ("Numéro", 14, FMT_TEXT), ("Date", 11, FMT_DATE), ("Début", 8, FMT_TEXT),
        ("Fin", 8, FMT_TEXT), ("Durée (h)", 9, FMT_QTY), ("Client", 30, FMT_TEXT),
        ("Produit / service", 30, FMT_TEXT), ("Intervenant", 18, FMT_TEXT),
        ("Statut", 12, FMT_TEXT), ("Type", 14, FMT_TEXT), ("Mode", 12, FMT_TEXT),
        ("Lieu", 24, FMT_TEXT), ("Quantité", 9, FMT_QTY), ("Prix HT", 11, FMT_MONEY),
        ("Montant HT", 13, FMT_MONEY), ("À facturer", 11, FMT_TEXT),
        ("Facture", 14, FMT_TEXT),
    ]
    rows = []
    for slot in dossier.planning_slots:
        client = dossier.partner(slot.get("client_id")) or {}
        item = dossier.item(slot.get("item_id")) or {}
        quantity = model.parse_number(slot.get("quantity"))
        price = model.parse_number(slot.get("unit_price"))
        rows.append([
            _p(slot, "number"), _date(slot.get("date")), _p(slot, "start"),
            _p(slot, "end"), dossier.planning_duration_hours(slot),
            _p(client, "name"), _p(item, "caption"), _p(slot, "colleague"),
            _p(slot, "status"), _p(slot, "event_type"), _p(slot, "mode"),
            _p(slot, "location"), quantity, price, quantity * price,
            "Oui" if slot.get("to_invoice", True) else "Non",
            _p(slot, "invoice_number"),
        ])
    return {"name": "Planification", "columns": columns, "rows": rows}


def dataset_colleagues(dossier):
    columns = [
        ("Code", 10, FMT_TEXT), ("Nom", 26, FMT_TEXT), ("Fonction", 18, FMT_TEXT),
        ("Équipe", 16, FMT_TEXT), ("Email", 28, FMT_TEXT), ("Téléphone", 16, FMT_TEXT),
        ("Mobile", 16, FMT_TEXT), ("Actif", 8, FMT_TEXT), ("Notes", 40, FMT_TEXT),
    ]
    rows = []
    for colleague in dossier.colleagues:
        rows.append([
            _p(colleague, "id"), _p(colleague, "name"), _p(colleague, "role"),
            _p(colleague, "team"), _p(colleague, "email"), _p(colleague, "phone"),
            _p(colleague, "mobile"), "Oui" if colleague.get("active", True) else "Non",
            _p(colleague, "notes"),
        ])
    return {"name": "Intervenants", "columns": columns, "rows": rows}


def dataset_analytical_sections(dossier):
    columns = [
        ("Code", 12, FMT_TEXT), ("Libellé", 30, FMT_TEXT), ("Axe", 22, FMT_TEXT),
        ("Section parente", 22, FMT_TEXT), ("Active", 8, FMT_TEXT),
        ("Notes", 40, FMT_TEXT),
    ]
    axes = {axis.get("id"): axis for axis in dossier.analytical_axes}
    sections = {section.get("id"): section for section in dossier.analytical_sections}
    rows = []
    for section in dossier.analytical_sections:
        axis = axes.get(section.get("axis_id")) or {}
        parent = sections.get(section.get("parent_id")) or {}
        rows.append([
            _p(section, "code"), _p(section, "label"),
            _p(axis, "label") or _p(axis, "code"), _p(parent, "label"),
            "Oui" if section.get("active", True) else "Non", _p(section, "notes"),
        ])
    return {"name": "Sections analytiques", "columns": columns, "rows": rows}


def dataset_analytical_axes(dossier):
    columns = [
        ("Code", 12, FMT_TEXT), ("Libellé", 30, FMT_TEXT), ("Nature", 16, FMT_TEXT),
        ("Active", 8, FMT_TEXT),
    ]
    rows = []
    for axis in dossier.analytical_axes:
        rows.append([
            _p(axis, "code"), _p(axis, "label"), _p(axis, "kind"),
            "Oui" if axis.get("active", True) else "Non",
        ])
    return {"name": "Axes analytiques", "columns": columns, "rows": rows}


DATASETS = [
    ("customers", "Clients", dataset_customers),
    ("suppliers", "Fournisseurs", dataset_suppliers),
    ("articles", "Articles", dataset_articles),
    ("families", "Familles", dataset_families),
    ("sale_docs", "Documents de vente", dataset_sale_docs),
    ("sale_lines", "Lignes clients", dataset_sale_lines),
    ("purchase_docs", "Documents achats", dataset_purchase_docs),
    ("purchase_lines", "Lignes achats", dataset_purchase_lines),
    ("commitments", "Échéancier", dataset_commitments),
    ("settlements", "Règlements", dataset_settlements),
    ("remittances", "Remises en banque", dataset_remittances),
    ("stock", "Stocks", dataset_stock),
    ("stock_movements", "Mouvements de stock", dataset_stock_movements),
    ("inventories", "Inventaires", dataset_inventories),
    ("planning", "Planification", dataset_planning),
    ("colleagues", "Intervenants", dataset_colleagues),
    ("analytical", "Sections analytiques", dataset_analytical_sections),
    ("analytical_axes", "Axes analytiques", dataset_analytical_axes),
]
DATASET_BY_KEY = {key: (name, func) for key, name, func in DATASETS}


def dataset(key, dossier):
    entry = DATASET_BY_KEY.get(str(key))
    if not entry:
        return None
    return entry[1](dossier)


def database_sheets(dossier, keys=None):
    keys = keys or [key for key, _name, _func in DATASETS]
    out = []
    for key in keys:
        data = dataset(key, dossier)
        if not data:
            continue
        out.append({
            "key": key,
            "name": data["name"],
            "columns": [{"label": c[0], "width": c[1], "format": c[2]} for c in data["columns"]],
            "rows": [[c[0] for c in data["columns"]]] + data["rows"],
            "header": True, "freeze": 1, "filter": True, "banded": True,
        })
    return out


def summary_sheet(dossier):
    company = dossier.company or {}
    counts = [
        ("Articles", len(dossier.items)),
        ("Clients et prospects", len([p for p in dossier.partners if p.get("kind") == "customer"])),
        ("Fournisseurs", len([p for p in dossier.partners if p.get("kind") == "supplier"])),
        ("Documents de vente", len([d for d in dossier.documents if d.get("flow") == "sale"])),
        ("Documents achats", len([d for d in dossier.documents if d.get("flow") == "purchase"])),
        ("Échéances", len(dossier.data.get("commitments") or [])),
        ("Règlements", len(dossier.data.get("settlements") or [])),
        ("Remises en banque", len(dossier.data.get("remittances") or [])),
        ("Mouvements de stock", len(dossier.data.get("stock_movements") or [])),
        ("Inventaires", len(dossier.inventories)),
        ("Planification", len(dossier.planning_slots)),
        ("Intervenants", len(dossier.colleagues)),
    ]
    rows = [
        ("Société", company.get("name", "")),
        ("SIRET", company.get("siret", "")),
        ("TVA intracommunautaire", company.get("vat_number", "")),
        ("Adresse", " ".join(x for x in (company.get("address1", ""), company.get("zip", ""),
                                         company.get("city", "")) if x)),
        ("Exercice", "%s – %s" % (dossier.settings.get("exercise_start", ""),
                                   dossier.settings.get("exercise_end", ""))),
        ("Exporté le", model.fr_date(model.today())),
    ]
    rows.extend(counts)
    return {
        "name": "Dossier",
        "columns": [{"label": "Élément", "width": 30, "format": "text"},
                    {"label": "Valeur", "width": 48, "format": "text"}],
        "rows": [["Élément", "Valeur"]] + [[a, b] for a, b in rows],
        "header": True, "freeze": 1, "filter": False, "banded": True,
    }


def export_database(path, dossier, keys=None):
    sheets = [summary_sheet(dossier)] + database_sheets(dossier, keys)
    xlsx.write_workbook(path, sheets, title=dossier.company.get("name", "Gestion Plus"))
    return sheets


def workbook_from_datasets(dossier, keys=None, name="Base de données"):
    keys = keys or [key for key, _n, _f in DATASETS]
    book = new_workbook(name, kind="base")
    # Le classeur de base ne garde pas la feuille vide créée par défaut.
    book["sheets"] = {}
    book["sheet_order"] = []
    book["source"] = {"type": "database", "keys": list(keys),
                      "generated": dt.datetime.now().isoformat(timespec="seconds")}
    for key in keys:
        data = dataset(key, dossier)
        if not data:
            continue
        sheet = new_sheet(data["name"], max(len(data["rows"]) + 12, 30),
                          max(len(data["columns"]), 8))
        book["sheets"].pop(sheet["name"], None)
        add_sheet(book, sheet)
        for col, (label, width, fmt) in enumerate(data["columns"], start=1):
            _put(sheet, 1, col, label, "text", True, "#14263D")
            style = style_of(sheet, cell_ref(1, col))
            style["color"] = "#FFFFFF"
            style["align"] = "center"
            set_style(sheet, cell_ref(1, col), **style)
            sheet["col_widths"][col_letters(col)] = max(70, int(width * 9))
        for row_index, row in enumerate(data["rows"], start=2):
            for col, value in enumerate(row, start=1):
                fmt = data["columns"][col - 1][2]
                if isinstance(value, dt.date):
                    value = value.isoformat()
                elif isinstance(value, float):
                    value = repr(value)
                _put(sheet, row_index, col, value, fmt)
        last_row = max(2, len(data["rows"]) + 1)
        last_col = max(1, len(data["columns"]))
        sheet["table"] = {
            "name": "T_" + re.sub(r"[^A-Za-z0-9]", "_", data["name"]),
            "range": "A1:%s%d" % (col_letters(last_col), last_row),
            "banded": True, "filter": True, "totals": False,
        }
        for row in range(2, last_row + 1):
            if row % 2 == 0:
                for col in range(1, last_col + 1):
                    style = style_of(sheet, cell_ref(row, col))
                    style["fill"] = "#F8FAFC"
                    set_style(sheet, cell_ref(row, col), **style)
    book["sheet_order"] = [s["name"] for s in book["sheets"].values()]
    return book


def refresh_database_workbook(dossier, book):
    if (book.get("source") or {}).get("type") != "database":
        return False
    fresh = workbook_from_datasets(dossier, (book.get("source") or {}).get("keys"),
                                   book.get("name"))
    book["sheets"] = fresh["sheets"]
    book["sheet_order"] = fresh["sheet_order"]
    book["source"] = fresh["source"]
    book["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    return True


# ---------------------------------------------------------------------------
# persistance dans le dossier
# ---------------------------------------------------------------------------
def all_workbooks(dossier):
    docs = dossier.data.setdefault("gridcraft_docs", [])
    return [book for book in docs if isinstance(book, dict) and book.get("sheets")]


def get(dossier, book_id):
    for book in all_workbooks(dossier):
        if book.get("id") == book_id:
            return book
    return None


def save(dossier, book, silent=True):
    book["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    docs = dossier.data.setdefault("gridcraft_docs", [])
    for i, existing in enumerate(docs):
        if existing.get("id") == book.get("id"):
            docs[i] = book
            break
    else:
        docs.insert(0, book)
    dossier.data.setdefault("gridcraft_meta", {"version": DATA_VERSION})["version"] = DATA_VERSION
    if not silent:
        dossier.save()
    return book


def add(dossier, book, save_now=True):
    save(dossier, book)
    docs = dossier.data.setdefault("gridcraft_docs", [])
    docs.sort(key=lambda b: str(b.get("updated") or ""), reverse=True)
    if save_now:
        dossier.save()
    return book


def create(dossier, name="Nouveau classeur", template="vide", kind="classeur",
           partner_id=""):
    book = from_template(template) if template and template != "vide" else new_workbook(name)
    book["name"] = str(name or book.get("name") or "Nouveau classeur")
    book["kind"] = kind
    if partner_id:
        partner = dossier.partner(partner_id)
        if partner:
            book["partner_id"] = partner.get("id", "")
            book["partner_name"] = partner.get("name", "")
    add(dossier, book)
    return book


def set_partner(dossier, book_id, partner_id):
    """Lie (ou delie) un classeur a un client du dossier.

    Le lien est stocke dans le classeur lui-meme (`partner_id` et
    `partner_name`), donc il suit le dossier JSON, les exports et les copies.
    Un identifiant vide retire le lien.
    """
    book = get(dossier, book_id)
    if not book:
        return None
    partner = dossier.partner(partner_id) if partner_id else None
    if partner:
        book["partner_id"] = partner.get("id", "")
        book["partner_name"] = partner.get("name", "")
    else:
        book["partner_id"] = ""
        book["partner_name"] = ""
    save(dossier, book)
    dossier.save()
    return book


def duplicate(dossier, book_id):
    source = get(dossier, book_id)
    if not source:
        return None
    book = copy.deepcopy(source)
    book["id"] = new_id()
    book["name"] = str(source.get("name") or "Classeur") + " (copie)"
    book["created"] = dt.datetime.now().isoformat(timespec="seconds")
    add(dossier, book)
    return book


def delete(dossier, book_id):
    docs = dossier.data.setdefault("gridcraft_docs", [])
    before = len(docs)
    docs[:] = [book for book in docs if book.get("id") != book_id]
    if len(docs) != before:
        dossier.save()
        return True
    return False


def rename(dossier, book_id, name):
    book = get(dossier, book_id)
    if not book:
        return False
    book["name"] = str(name or book.get("name") or "Classeur")
    save(dossier, book)
    dossier.save()
    return True


def count_workbooks(dossier):
    return len(all_workbooks(dossier))


# ---------------------------------------------------------------------------
# export d'un classeur Tableur
# ---------------------------------------------------------------------------
def workbook_sheets(book):
    out = []
    for name in book.get("sheet_order") or []:
        sheet = book["sheets"].get(name)
        if not sheet:
            continue
        values = compute_sheet(book, name)
        used = used_range(sheet)
        r1, c1, r2, c2 = used
        meta = sheet.get("table")
        if meta:
            bounds = table_bounds(sheet)
            if bounds:
                # Le tableau fixe le début (sa ligne d'en-tête) ; les lignes de
                # total et les notes placées au-dessous restent exportées.
                r1, c1 = bounds[0], bounds[1]
                r2, c2 = max(r2, bounds[2]), max(c2, bounds[3])
        # Étend aux colonnes formatées sans valeur pour conserver les largeurs.
        c2 = max(c2, max([parse_ref(r)[1] for r in (sheet.get("cells") or {})
                          if parse_ref(r)] or [1]))
        rows = []
        formats = []
        styles_map = {}
        formulas = {}
        for row in range(r1, r2 + 1):
            line = []
            for col in range(c1, c2 + 1):
                ref = cell_ref(row, col)
                cell = (sheet.get("cells") or {}).get(ref) or {}
                raw = cell.get("v", "")
                style = style_of(sheet, ref)
                value = values.get(ref, "")
                fmt = style.get("fmt") or "text"
                if fmt in ("general", "") and ((row - r1) == 0):
                    fmt = "text"
                line.append(to_excel_value(value, fmt))
                out_ref = cell_ref(row - r1 + 1, col - c1 + 1)
                if is_formula(raw):
                    formulas[out_ref] = shift_formula(
                        to_excel_formula(raw), 1 - r1, 1 - c1)
                if (row - r1) == 0:
                    formats.append(fmt if fmt != "general" else "text")
                styles_map[out_ref] = fmt
            rows.append(line)
        widths = []
        for col in range(c1, c2 + 1):
            px = (sheet.get("col_widths") or {}).get(col_letters(col), DEFAULT_COL_WIDTH)
            widths.append(round(max(8, float(px) / 8.2), 1))
        entries = []
        for col in range(c1, c2 + 1):
            fmt = formats[col - c1] if col - c1 < len(formats) else "text"
            entries.append({"label": "", "width": widths[col - c1],
                            "format": fmt if fmt != "general" else "text"})
        out.append({
            "name": name,
            "columns": entries,
            "rows": rows,
            "header": True,
            "freeze": 1 if sheet.get("freeze") else 0,
            "filter": bool(meta and meta.get("filter")),
            "banded": bool(meta and meta.get("banded")),
            "totals": False,
            "cell_styles": styles_map,
            "formulas": formulas,
        })
    return out


def export_workbook(path, book):
    return xlsx.write_workbook(path, workbook_sheets(book), title=book.get("name") or "Tableur")


def export_csv(path, sheet_data, delimiter=";"):
    import csv
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=delimiter)
        writer.writerows(sheet_data)
    return path


def import_csv(path, name=None):
    """Importe un CSV ou un TSV dans un classeur Tableur."""
    raw = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=encoding, newline="") as handle:
                raw = handle.read()
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if raw is None:
        with open(path, "rb") as handle:
            raw = handle.read().decode("utf-8", "replace")
    sample = raw.splitlines()[0] if raw.splitlines() else ""
    delimiter = "\t" if (sample.count("\t") > sample.count(";")
                          and sample.count("\t") > sample.count(",")) else (
        "," if sample.count(",") > sample.count(";") else ";")
    rows = []
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not line.strip():
            continue
        rows.append(line.split(delimiter))
    if not rows:
        return None
    book = new_workbook(name or os.path.splitext(os.path.basename(path))[0])
    sheet = new_sheet("Import", rows=max(DEFAULT_ROWS, len(rows) + 2),
                      cols=max(DEFAULT_COLS, max(len(row) for row in rows) + 2))
    for r, row in enumerate(rows, 1):
        for c, value in enumerate(row, 1):
            value = str(value).strip()
            if value == "":
                continue
            try:
                if re.match(r"^-?\d+([.,]\d+)?$", value.replace(" ", "")):
                    numeric = float(value.replace(" ", "").replace(",", "."))
                    set_cell(sheet, cell_ref(r, c), numeric)
                    continue
            except ValueError:
                pass
            set_cell(sheet, cell_ref(r, c), value)
    add_sheet(book, sheet, "Import")
    order = book.get("sheet_order") or []
    if len(order) > 1 and "Feuille1" in order:
        default = book.get("sheets", {}).get("Feuille1") or {}
        if not (default.get("cells") or {}):
            order.remove("Feuille1")
            book.get("sheets", {}).pop("Feuille1", None)
    book["source"] = {"type": "file", "path": path,
                      "name": os.path.basename(path)}
    return book


def workbook_from_xlsx(path, name=None):
    """Relit un classeur Excel de l'ordinateur dans un classeur Tableur.

    Les valeurs et les formules calculées sont conservées telles quelles ;
    les mises en forme fines (couleurs, polices) et les images de l'original
    ne sont pas reprises, ce qui est annoncé dans l'interface.
    """
    temp = new_workbook(name or os.path.splitext(os.path.basename(path))[0])
    try:
        sheet_names = xlsx.read_sheet_names(path) or ["Feuille1"]
    except Exception:
        sheet_names = ["Feuille1"]
    for index, sheet_name in enumerate(sheet_names, 1):
        try:
            cells = xlsx.read_cells(path, index)
        except Exception:
            continue
        rows = max(DEFAULT_ROWS, max([parse_ref(ref)[0] for ref in cells
                                      if parse_ref(ref)] or [DEFAULT_ROWS]) + 2)
        cols = max(DEFAULT_COLS, max([parse_ref(ref)[1] for ref in cells
                                      if parse_ref(ref)] or [DEFAULT_COLS]) + 2)
        sheet = new_sheet(sheet_name, rows=min(MAX_ROWS, rows),
                          cols=min(MAX_COLS, cols))
        for ref, value in cells.items():
            if value in (None, ""):
                continue
            set_cell(sheet, normalize_ref(ref), value)
        add_sheet(temp, sheet, sheet_name)
    order = temp.get("sheet_order") or []
    if len(order) > 1 and "Feuille1" in order:
        default = temp.get("sheets", {}).get("Feuille1") or {}
        if not (default.get("cells") or {}):
            order.remove("Feuille1")
            temp.get("sheets", {}).pop("Feuille1", None)
    temp["source"] = {"type": "file", "path": path,
                      "name": os.path.basename(path)}
    return temp
