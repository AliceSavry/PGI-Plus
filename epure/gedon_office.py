"""Lecture locale bornée des fichiers Office Open XML, sans exécuter le document."""
from __future__ import annotations

import datetime as dt
import io
import posixpath
import re
import stat
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

MAX_ARCHIVE = 10 * 1024 * 1024
MAX_ENTRY = 16 * 1024 * 1024
MAX_TOTAL = 96 * 1024 * 1024
MAX_TEXT = 160_000
MAX_ROWS = 1500
MAX_SHEETS = 12
MAX_SLIDES = 25
OFFICE_PARTS = {
    ".docx": ("word/document.xml", "wordprocessingml.document"),
    ".xlsx": ("xl/workbook.xml", "spreadsheetml.sheet"),
    ".pptx": ("ppt/presentation.xml", "presentationml.presentation"),
}
RELATIONSHIP_ID = {
    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id",
    "{http://purl.oclc.org/ooxml/officeDocument/relationships}id",
}
DRAWING_TEXT = {
    "{http://schemas.openxmlformats.org/drawingml/2006/main}t",
    "{http://purl.oclc.org/ooxml/drawingml/main}t",
}

def _name(tag):
    return tag.rsplit("}", 1)[-1]

def _attr(node, name):
    return next((v for k, v in node.attrib.items() if _name(k)==name), "")

def _children(node, name):
    return (n for n in node if _name(n.tag)==name)

def _open(raw, extension):
    if extension not in OFFICE_PARTS or not 0 < len(raw) <= MAX_ARCHIVE:
        raise ValueError("Formats pris en charge : Word .docx, Excel .xlsx et PowerPoint .pptx, jusqu’à 10 Mo.")
    z = zipfile.ZipFile(io.BytesIO(raw))
    try:
        infos = z.infolist()
        if not infos or len(infos)>1024 or sum(i.file_size for i in infos)>MAX_TOTAL:
            raise ValueError("Le fichier Office contient trop de données décompressées.")
        names = set()
        for i in infos:
            p = PurePosixPath(i.filename)
            key = i.filename.casefold()
            if (not i.filename or i.filename.startswith("/") or "\\" in i.filename or ":" in i.filename
                    or any(ord(char)<32 for char in i.filename)
                    or ".." in p.parts or key in names or stat.S_ISLNK(i.external_attr>>16)
                    or i.flag_bits & 1 or i.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)
                    or i.file_size>MAX_ENTRY
                    or (i.file_size>2_000_000 and i.file_size>max(i.compress_size,1)*200)):
                raise ValueError("L’archive Office n’est pas exploitable en toute sécurité.")
            if "vbaproject" in key or "macrosheet" in key:
                raise ValueError("Les fichiers Office avec macros ne sont pas pris en charge.")
            names.add(key)
        expected, prefix = OFFICE_PARTS[extension]
        media = _xml(z, "[Content_Types].xml")
        types = {_attr(n,"PartName"): _attr(n,"ContentType") for n in media if _name(n.tag)=="Override"}
        wanted = f"application/vnd.openxmlformats-officedocument.{prefix}.main+xml"
        if expected not in z.namelist() or types.get("/"+expected)!=wanted:
            raise ValueError("Le contenu ne correspond pas au format Office apparent.")
        return z
    except BaseException:
        z.close()
        raise

def _xml(z, key):
    raw = z.read(key)
    if not raw or len(raw)>MAX_ENTRY or b"\x00" in raw or re.search(br"<!\s*(?:DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("Contenu XML Office non pris en charge.")
    return ET.fromstring(raw)

def verifier(raw: bytes, extension: str) -> None:
    try:
        extension = extension.lower()
        with _open(raw, extension) as z:
            key = OFFICE_PARTS[extension][0]
            document = _xml(z, key)
            if extension == ".pptx":
                for _, part in _slides(z, document):
                    if _name(_xml(z, part).tag) != "sld":
                        raise ValueError("Contenu d’une diapositive PowerPoint incohérent.")
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValueError("Le document Office est endommagé ou illisible.") from exc

def _rich(node):
    # Le texte phonétique rPh n’est pas une valeur de cellule.
    out=[]
    for child in node:
        tag = _name(child.tag)
        if tag=="t":out.append(child.text or "")
        elif tag=="r":out.extend(n.text or "" for n in _children(child, "t"))
    return "".join(out)

def _word(z):
    doc = _xml(z,"word/document.xml")
    body = next(_children(doc,"body"),None)
    if body is None:
        return
    def para(p):
        return "".join((n.text or "") if _name(n.tag)=="t" else " "
                       for n in p.iter() if _name(n.tag) in {"t","tab","br"})
    def blocks(node):
        for item in node:
            tag=_name(item.tag)
            if tag=="p":yield para(item)
            elif tag=="tbl":
                for row in _children(item,"tr"):
                    yield " ".join(" ".join(para(p) for p in cell.iter() if _name(p.tag)=="p") for cell in _children(row,"tc"))
            elif tag in {"sdt","sdtContent","customXml"}:
                yield from blocks(item)
    yield from blocks(body)

def _date_styles(z):
    if "xl/styles.xml" not in z.namelist():return set()
    styles = _xml(z,"xl/styles.xml")
    formats={}
    for n in styles.iter():
        if _name(n.tag)!="numFmt":continue
        fmt=re.sub(r'"[^"]*"|\[[^]]*\]|\\.', "", _attr(n,"formatCode").lower())
        formats[_attr(n,"numFmtId")] = bool(re.search(r"[dy]",fmt) and re.search(r"[my]",fmt))
    out=set()
    for par in _children(styles,"cellXfs"):
        for i,n in enumerate(_children(par,"xf")):
            fmt=_attr(n,"numFmtId")
            if fmt in {"14","15","16","17","22"} or formats.get(fmt):out.add(str(i))
    return out

def _xlsx(z):
    work=_xml(z,"xl/workbook.xml")
    rels=_xml(z,"xl/_rels/workbook.xml.rels")
    ids={}
    values=[]
    if "xl/sharedStrings.xml" in z.namelist():
        values=[_rich(n) for n in _children(_xml(z,"xl/sharedStrings.xml"),"si")]
    dates = _date_styles(z)
    d1904 = any(_attr(x,"date1904") in ("true","1") for x in _children(work,"workbookPr"))
    for rel in rels:
        if _attr(rel,"TargetMode").lower()=="external" or not _attr(rel,"Type").endswith("/worksheet"):continue
        target=_attr(rel,"Target")
        target=posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/"+target)
        if re.fullmatch(r"xl/worksheets/[^\\/:]+\.xml",target) and target in z.namelist():
            ids[_attr(rel,"Id")]=target
    counter=0
    sheets=next(_children(work,"sheets"),[])
    for sheet in [n for n in sheets if _attr(n,"state") not in {"hidden","veryHidden"}][:MAX_SHEETS]:
        target=ids.get(_attr(sheet,"id"))
        if not target:continue
        part=_xml(z,target)
        for row in (r for r in part.iter() if _name(r.tag)=="row"):
            data=[]
            for c in _children(row,"c"):
                kind=_attr(c,"t")
                if kind in {"e","b"}:continue
                if kind=="inlineStr":
                    v="".join(_rich(x) for x in _children(c,"is"))
                else:
                    v=next((x.text or "" for x in _children(c,"v")),"")
                    if kind=="s" and v.isdigit() and int(v)<len(values):v=values[int(v)]
                    elif not v or kind=="s":continue
                    elif kind=="d":v=v[:10]
                    elif kind in {"", "n"}:
                        try:
                            number=Decimal(v)
                            if not number.is_finite() or not (Decimal("-1e12")<=number<=Decimal("1e12")):continue
                            if _attr(c,"s") in dates:
                                start=dt.date(1904,1,1) if d1904 else dt.date(1899,12,30)+(dt.timedelta(days=1) if 0<number<60 else dt.timedelta())
                                v=(start+dt.timedelta(days=int(number))).isoformat()
                            else:v=format(number,".2f").replace(".",",")
                        except (InvalidOperation, OverflowError):continue
                if v.strip():data.append(v[:4000])
            if data:
                counter+=1
                if counter>MAX_ROWS:return
                yield " ".join(data)
def _slides(z, presentation):
    if _name(presentation.tag) != "presentation":
        raise ValueError("Contenu de la présentation PowerPoint incohérent.")
    slide_list = next(_children(presentation, "sldIdLst"), None)
    if slide_list is None:
        return
    selected = list(_children(slide_list,"sldId"))[:MAX_SLIDES]
    if not selected:
        return
    relationships = _xml(z, "ppt/_rels/presentation.xml.rels")
    targets = {}
    files = set(z.namelist())
    for rel in _children(relationships,"Relationship"):
        if _attr(rel,"TargetMode").lower()=="external" or not _attr(rel,"Type").endswith("/slide"):
            continue
        target = _attr(rel,"Target")
        # Lire seulement les diapositives déclarées ; ne suivre aucun fichier externe.
        if target.startswith("/ppt/slides/"):
            target = target[1:]
        else:
            target = "ppt/" + target
        if not re.fullmatch(r"ppt/slides/[^/\\:]+\.xml", target) or target not in files:
            continue
        ref = _attr(rel,"Id")
        if ref in targets:
            raise ValueError("Relations de diapositives PowerPoint en double.")
        targets[ref] = target
    for number, slide in enumerate(selected,1):
        ref = next((value for name,value in slide.attrib.items() if name in RELATIONSHIP_ID), "")
        if ref not in targets:
            raise ValueError(f"Diapositive {number} introuvable dans la présentation PowerPoint.")
        yield number, targets[ref]


def _pptx(z):
    document = _xml(z, "ppt/presentation.xml")
    for number, target in _slides(z, document):
        slide = _xml(z,target)
        if _name(slide.tag) != "sld":
            raise ValueError("Contenu d’une diapositive PowerPoint incohérent.")
        if slide.get("show","1").lower() in {"0","false"}:
            continue
        paragraphs = ("".join(node.text or "" for node in element.iter() if node.tag in DRAWING_TEXT)
                      for element in slide.iter() if _name(element.tag)=="p")
        paragraphs = (line.strip() for line in paragraphs if line.strip())
        first = next(paragraphs,"")
        if first:
            yield f"Diapositive {number}"
            yield first
            yield from paragraphs


def lire_octets(raw: bytes, extension: str) -> str:
    """Lire le texte sans rendu graphique ni chargement de contenu distant."""
    extension = extension.lower()
    try:
        with _open(raw,extension) as z:
            lines = {".docx":_word, ".xlsx":_xlsx, ".pptx":_pptx}[extension](z)
            out=[];size=0
            for line in lines:
                line=re.sub(r"[\r\n\t ]+", " ",line).strip()
                if not line: continue
                out.append(line[:MAX_TEXT-size])
                size+=len(out[-1])+1
                if size>=MAX_TEXT:break
            return "\n".join(out)
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValueError("Le document Office est endommagé ou illisible.") from exc


def lire(path: Path) -> str:
    try:
        if not 0<path.stat().st_size<=MAX_ARCHIVE:
            raise ValueError("Le document Office dépasse la limite de lecture.")
        return lire_octets(path.read_bytes(),path.suffix)
    except OSError as exc:
        raise ValueError("Le document Office est endommagé ou illisible.") from exc
