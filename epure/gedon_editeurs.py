"""Ateliers de création GED&ON. Ni store, ni chemin client, ni dépôt implicite."""
from base64 import b64encode
from datetime import datetime, timezone
from io import BytesIO
from pathlib import PurePath
from types import SimpleNamespace
import math
import re
import zipfile

import deckcraft
import doc_design
import gridcraft
import wordcraft
import xlsx

MAX_BODY = 800_000
MAX_PDF = 10 * 1024 * 1024
MAX_PAGES = 80
MAX_ROWS = 100
MAX_COLS = 24
FORMATS = {
    "docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx":"application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf":"application/pdf",
}
FORMULES = {"SUM","AVERAGE","MIN","MAX","COUNT","ROUND","ABS","IF"}
INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _texte(value, maximum, champ, required=True, single=False):
    if not isinstance(value, str) or len(value)>maximum or INVALID_XML.search(value):
        raise ValueError(f"{champ} : saisissez un texte de {maximum} caractères maximum.")
    value = value.replace("\r\n","\n").replace("\r","\n").strip()
    if (required and not value) or (single and ("\n" in value or "\t" in value)):
        raise ValueError(f"{champ} : renseignez un texte valide.")
    return value


def _nom(titre, extension):
    title = re.sub(r"[<>:\"/\\|?*\x7f]+","-",titre).strip(" .")
    stem = title[:-len(extension)-1] if PurePath(title).suffix.lower()=="."+extension else title
    if not stem or stem.upper() in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}:
        stem = "Document - "+stem
    return (stem.strip(" .") or "Document")+"."+extension


def _docx(titre, data):
    text = _texte(data.get("texte"),60_000,"Texte du document")
    if text.count("\n")>1000:
        raise ValueError("Le document de cet atelier est limité à 1 000 lignes.")
    styles = {"# ":"h1","## ":"h2","### ":"h3","- ":"bullet","> ":"quote"}
    paras = [wordcraft.block(titre,style="title")]
    for line in text.split("\n"):
        prefix = next((p for p in styles if line.startswith(p) and len(line)>len(p)),None)
        style = styles[prefix] if prefix else "body"
        raw = line[len(prefix):] if prefix else line
        paragraph = wordcraft.block("",style=style)
        # Syntaxe de mise en forme locale, jamais de HTML, lien ou contenu actif.
        paragraph["runs"] = [
            wordcraft.run(bit[2:-2],bold=True) if bit.startswith("**") and bit.endswith("**") and len(bit)>4
            else wordcraft.run(bit[1:-1],italic=True) if len(bit)>2 and bit.startswith("*") and bit.endswith("*")
            else wordcraft.run(bit)
            for bit in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", raw) if bit
        ]
        paras.append(paragraph)
    out = BytesIO()
    contexte = SimpleNamespace(settings={},partner=lambda _id:None)
    wordcraft.export_docx({"title":titre,"paragraphs":paras,"paper":{"show_logo":False,"footer":"GED&ON Plus"}},contexte,out)
    return out.getvalue()


def _controle_formule(node, depth=0, plage=False):
    if depth>16:
        raise gridcraft.FormulaError("formule trop profonde")
    kind = node[0]
    visit = lambda child,allow=False:_controle_formule(child,depth+1,allow)
    if kind=="num" and math.isfinite(node[1]) and abs(node[1])<=1e15:
        return
    if kind in ("bool","str"):
        return
    if kind=="ref" or (kind=="range" and plage):
        if not node[1] and all((pos:=gridcraft.parse_ref(ref)) and pos[0]<=MAX_ROWS and pos[1]<=MAX_COLS for ref in node[2:]):
            return
    if kind in ("percent","un"):
        return visit(node[-1])
    if kind=="bin" and node[1] in {"+","-","*","/","=","<>",">",">=","<","<="}:
        visit(node[2]); visit(node[3]); return
    if kind=="func" and node[1] in FORMULES and 1<=len(node[2])<=8:
        for i,arg in enumerate(node[2]):
            visit(arg,node[1] in {"SUM","AVERAGE","MIN","MAX","COUNT"})
        return
    raise gridcraft.FormulaError("fonction ou référence non prise en charge")


def _nombre_texte(value):
    # Préserver chaînes avec préfixe 0 (codes) et dates. Ne reconnaître que les
    # nombres simples et les booléens ; une apostrophe force une chaîne.
    if value.startswith("'"):
        return value[1:]
    if value.upper() in {"TRUE","VRAI","FALSE","FAUX"}:
        return value.upper() in {"TRUE","VRAI"}
    if re.fullmatch(r"[+-]?(?:0|[1-9][0-9]{0,14})(?:[,.][0-9]{1,14})?",value):
        n = float(value.replace(",","."))
        if math.isfinite(n) and abs(n)<=1e15:
            return n
    return value


def _xlsx(titre, data):
    rows = data.get("lignes")
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS or any(
            not isinstance(row,list) or not 1<=len(row)<=MAX_COLS for row in rows):
        raise ValueError("Le tableau doit contenir 1 à 100 lignes de 1 à 24 colonnes.")
    name = _texte(data.get("feuille","Feuille1"),31,"Nom d’onglet",single=True)
    if re.search(r"[:\\/?*\[\]]",name) or name.startswith("'") or name.endswith("'") or name.casefold()=="history":
        raise ValueError("Saisissez un nom d’onglet Excel valide.")
    sheet = gridcraft.new_sheet(name,rows=MAX_ROWS,cols=MAX_COLS)
    formulas, values = {}, []
    for r,row in enumerate(rows,1):
        output = []
        for c,raw in enumerate(row,1):
            ref = gridcraft.cell_ref(r,c)
            raw = _texte(raw,400,f"Cellule {ref}",required=False,single=True)
            if raw.startswith("="):
                if len(raw)>220 or len(formulas)>=160:
                    raise ValueError(f"Cellule {ref} : formule trop longue, ou limite de 160 formules atteinte.")
                try:
                    node = gridcraft.Parser(raw,None,"").parse()
                    _controle_formule(node)
                    formulas[ref] = "="+gridcraft.print_ast(node)
                except (gridcraft.FormulaError,RecursionError,ValueError,OverflowError):
                    raise ValueError(f"Cellule {ref} : formule non prise en charge. Utilisez des références de cette feuille et des fonctions simples (SOMME, MOYENNE, MIN, MAX, NB, ARRONDI, ABS, SI).") from None
                gridcraft.set_cell(sheet,ref,raw)
                value = None
            else:
                value = _nombre_texte(raw)
                if value!="":
                    # Empêcher le parseur GridCraft de réinterpréter un identifiant
                    # textuel en nombre pendant le calcul (p. ex. 00042).
                    gridcraft.set_cell(sheet,ref,value)
            output.append(value)
        values.append(output)
    if not formulas and not any(v!="" for row in values for v in row):
        raise ValueError("Saisissez au moins une cellule.")
    class Eval(gridcraft.Evaluator):
        def value(self, sheet_name, ref):
            pos = gridcraft.parse_ref(ref)
            if sheet_name==name and pos and gridcraft.normalize_ref(ref) not in formulas:
                r,c = pos
                return values[r-1][c-1] if r<=len(values) and c<=len(values[r-1]) and values[r-1][c-1]!="" else None
            return super().value(sheet_name,ref)
    evaluator = Eval(gridcraft.new_workbook(titre,sheets=[sheet]),name)
    for ref in formulas:
        r,c = gridcraft.parse_ref(ref)
        try:
            result = evaluator.value(name,ref)
        except (OverflowError,TypeError,ValueError):
            result = None
        if result is None or (
                isinstance(result,str) and (len(result)>1000 or result in gridcraft.ERROR_TEXT)) or (
                isinstance(result,float) and not math.isfinite(result)):
            raise ValueError(f"Cellule {ref} : résultat invalide ou référence circulaire.")
        values[r-1][c-1] = result
    styles = xlsx.StyleRegistry()
    xml = xlsx._sheet_xml(
        {"name":name,"rows":values,"header":False,"columns":[{"width":17,"format":"text"}]*max(map(len,rows)),
         "formulas":formulas}, styles, titre)
    # Même moteur et mêmes constantes XLSX, mais sortie ZIP en mémoire.
    out = BytesIO()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",xlsx.CONTENT_TYPES %
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        z.writestr("_rels/.rels",xlsx.ROOT_RELS)
        z.writestr("docProps/core.xml",xlsx.CORE %(xlsx.escape(titre),stamp,stamp))
        z.writestr("docProps/app.xml",xlsx.APP)
        z.writestr("xl/workbook.xml",xlsx.WORKBOOK_HEAD %('<sheet name="%s" sheetId="1" r:id="rId2"/>' % xlsx._attr(name)))
        z.writestr("xl/_rels/workbook.xml.rels",xlsx.WORKBOOK_RELS_HEAD %
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>')
        z.writestr("xl/styles.xml",styles.xml())
        z.writestr("xl/worksheets/sheet1.xml",xml)
    return out.getvalue()


def _pptx(titre, data):
    raw = data.get("diapositives")
    theme = data.get("theme","aube")
    if not isinstance(theme,str) or theme not in deckcraft.THEMES:
        raise ValueError("Sélectionnez un thème Deckcraft.")
    if not isinstance(raw,list) or not 1<=len(raw)<=30 or any(not isinstance(s,dict) for s in raw):
        raise ValueError("Saisissez entre 1 et 30 diapositives.")
    slides = []
    for i,slide in enumerate(raw,1):
        head = _texte(slide.get("titre"),75,f"Titre de la diapositive {i}",single=True)
        sub = _texte(slide.get("sous_titre",""),100,f"Sous-titre de la diapositive {i}",required=False,single=True)
        items = slide.get("puces",[])
        if not isinstance(items,list) or len(items)>6:
            raise ValueError(f"Diapositive {i} : saisissez jusqu’à six puces.")
        items = [_texte(item,130,f"Puce de la diapositive {i}",single=True) for item in items]
        if doc_design.text_width(head,34,True)>825 or doc_design.text_width(sub,16)>810:
            raise ValueError(f"Diapositive {i} : raccourcissez le titre ou le sous-titre pour éviter tout débordement.")
        rows = [line for item in items for line in doc_design.wrap_text(item,805,20)]
        if len(rows)>10 or any(doc_design.text_width(line,20)>805 for line in rows):
            raise ValueError(f"Diapositive {i} : répartissez les puces sur plusieurs diapositives.")
        slides.append({**deckcraft.new_slide("titre_contenu",head,sub,items),"gedon_atelier":True})
    out = BytesIO()
    deckcraft.export_pptx(deckcraft.new_deck(titre,theme,slides),out)
    return out.getvalue()


def _texte_pdf(titre, data):
    body = _texte(data.get("texte"),35_000,"Texte du PDF")
    try:
        (titre+body).encode("cp1252")
    except UnicodeEncodeError:
        raise ValueError("Ce PDF texte accepte les caractères latins et la ponctuation usuelle. Pour les autres caractères, utilisez WordCraft.") from None
    d = doc_design
    width, pages = d.A4_W-112,[]
    def wrap(value,size,bold=False):
        for text in value.expandtabs(4).split("\n"):
            while d.text_width(text,size,bold)>width:
                cut = 1
                while cut<len(text) and d.text_width(text[:cut+1],size,bold)<=width:
                    cut+=1
                split = text.rfind(" ",0,cut)
                cut = split if split>0 else cut
                yield text[:cut]
                text = text[cut:].lstrip(" ")
            yield text
    title_lines = list(wrap(titre,19,True))
    body_lines = list(wrap(body,11))
    if len(body_lines)>2500:
        raise ValueError("Le PDF texte est trop long.")
    page = d.Page()
    y = 52
    for line in title_lines:
        page.text(56,y,line,19,True,"#283775")
        y += 25
    y += 14
    for line in body_lines:
        if y>760:
            pages.append(page)
            page = d.Page()
            y = 52
        page.text(56,y,line,11)
        y += 16
    pages.append(page)
    for i,page in enumerate(pages,1):
        page.line(56,791,d.A4_W-56,791,"#CBD2EA")
        page.text(56,800,f"GED&ON Plus · {i} / {len(pages)}",9)
    return d.pages_to_pdf(pages)


def _indices(selection, total):
    if not selection:
        return list(range(total))
    selected = []
    for part in selection.split(","):
        match = re.fullmatch(r"\s*([1-9][0-9]{0,2})(?:\s*-\s*([1-9][0-9]{0,2}))?\s*",part)
        if not match:
            raise ValueError("Indiquez les pages, par exemple 1,3-5.")
        first,last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= total or last-first+1>MAX_PAGES:
            raise ValueError("Une plage de pages dépasse le document.")
        selected.extend(range(first-1,last))
        if len(selected)>MAX_PAGES or len(selected)!=len(set(selected)):
            raise ValueError("Sélectionnez au plus 80 pages distinctes par document.")
    return selected


def _pages_pdf(titre, data, charger_pdf):
    if not callable(charger_pdf):
        raise ValueError("La lecture des originaux PDF n’est pas disponible dans cet atelier.")
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        raise ValueError("L’assemblage PDF nécessite le moteur pypdf sur le serveur. La création d’un PDF texte reste disponible.") from None
    sources = data.get("sources")
    if not isinstance(sources,list) or not 1<=len(sources)<=6 or any(not isinstance(s,dict) for s in sources):
        raise ValueError("Sélectionnez de 1 à 6 documents PDF du dossier.")
    writer = PdfWriter()
    consumed = 0
    readers = []
    for source in sources:
        ident = source.get("id")
        if not isinstance(ident,str) or not re.fullmatch(r"[a-f0-9]{64}",ident):
            raise ValueError("Sélectionnez une version PDF du dossier.")
        choose = _texte(source.get("pages",""),220,"Pages",required=False,single=True)
        meta, raw = charger_pdf(ident)
        if meta.get("mime")!=FORMATS["pdf"] or not isinstance(raw,bytes) or not raw.startswith(b"%PDF-"):
            raise ValueError("Cette version n’est pas un PDF.")
        consumed += len(raw)
        if consumed>MAX_PDF:
            raise ValueError("Les PDF sources sont limités à 10 Mo au total.")
        try:
            reader = PdfReader(BytesIO(raw),strict=True)
            readers.append(reader)
            if reader.is_encrypted:
                raise ValueError("Les PDF chiffrés ne sont pas pris en charge.")
            root = reader.root_object
            if any(k in root for k in ("/AcroForm","/Perms","/OpenAction","/AA","/Collection","/Names","/AF")):
                raise ValueError("Les PDF signés, formulaires, fichiers intégrés ou actions interactives ne sont pas repris en atelier.")
            total = len(reader.pages)
            indices = _indices(choose,total)
            if not indices or len(writer.pages)+len(indices)>MAX_PAGES:
                raise ValueError("La copie doit contenir de 1 à 80 pages.")
            for i in indices:
                page = reader.pages[i]
                if "/AA" in page or "/Annots" in page:
                    raise ValueError("Les pages annotées ou interactives ne sont pas reprises en atelier. L’original est conservé.")
                writer.add_page(page,excluded_keys=("/B","/PieceInfo","/Metadata","/AF"))
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Un original PDF est illisible ou utilise un format non pris en charge.") from exc
    writer.add_metadata({"/Title":titre,"/Subject":"Nouvelle copie réalisée dans GED&ON Plus"})
    out = BytesIO()
    try:
        writer.write(out)
    except Exception as exc:
        raise ValueError("Les pages sélectionnées ne peuvent pas être assemblées.") from exc
    return out.getvalue()


def generer(payload, charger_pdf=None):
    """Retourne nom, type et contenu Base64, sans changer l’original ni le coffre.

    Pour PDF / action=pages, charger_pdf(version) doit vérifier la portée dossier
    et lire exclusivement une version importée. Aucun chemin n’est accepté.
    """
    if not isinstance(payload,dict) or not isinstance(payload.get("format"),str) or payload["format"] not in FORMATS:
        raise ValueError("Sélectionnez un format pris en charge par l’atelier.")
    fmt = payload["format"]
    titre = _texte(payload.get("titre"),140,"Titre",single=True)
    if fmt=="pdf":
        mode = payload.get("action","texte")
        if mode not in ("texte","pages"):
            raise ValueError("Sélectionnez une opération PDF.")
        raw = _texte_pdf(titre,payload) if mode=="texte" else _pages_pdf(titre,payload,charger_pdf)
    else:
        raw = {"docx":_docx,"xlsx":_xlsx,"pptx":_pptx}[fmt](titre,payload)
    if not 0<len(raw)<=MAX_PDF:
        raise ValueError("Le fichier généré dépasse 10 Mo.")
    return {"nom":_nom(titre,fmt),"mime":FORMATS[fmt],"contenu":b64encode(raw).decode("ascii")}
