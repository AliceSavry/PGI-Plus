"""Lecture des exports de relevés avec détection et format corrigeable."""
import base64
import csv
import datetime as dt
import io
import re
import unicodedata

from metier import centimes

MAX_ROWS = 5000
SEPARATORS = {"semicolon":";", "comma":",", "tab":"\t", "pipe":"|"}
COLUMNS = {
    "date": ("datecomptable","dateoperation","datedoperation","datedeloperation","date",
             "bookingdate","transactiondate","datevaleur","datedevaleur","valuedate","postingdate",
             "dateexecution","datepaiement","dateecriture"),
    "label": ("libelle","libelleoperation","libelledeloperation","libellecomplet","description",
              "descriptionoperation","intitule","operation","detail","label","memo","transactiondescription",
              "details","information","communication","beneficiaire","payee","contrepartie"),
    "amount": ("montant","montanteur","montanteuros","montantsigne","amount","amounteur","amountincurrency",
               "montantoperation","montantdeloperation","montantdansladeviseducompte"),
    "debit": ("debit","debiteur","debiteuros","montantdebit","montantdebite","debitamount","withdrawal",
              "moneyout","debits","retrait","sortie"),
    "credit": ("credit","crediteur","crediteuros","montantcredit","montantcredite","creditamount","deposit",
               "moneyin","credits","versement","entree"),
    "reference": ("identifiant","idtransaction","transactionid","identifianttransaction","referenceunique"),
    "direction": ("sens","debitcredit","creditdebit","indicatemontant","sensoperation","sensdeloperation","direction"),
    "currency": ("devise","currency","currencycode","codedevise","deviseducompte"),
}
TOTALS = {"total","totaux","totaldebit","totalcredit","totaldesmouvements","totaldesoperations",
          "solde","soldedebut","soldefin","soldeinitial","soldefinal","soldeprecedent","nouveausolde"}


def canonical(value):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD",value.casefold()))


def operation_date(raw, order="dmy"):
    value = raw.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}[T ]",value):
        try:
            return dt.datetime.fromisoformat(value.replace("Z","+00:00")).date().isoformat()
        except ValueError:
            pass
    fields = re.fullmatch(r"([0-9]{1,4})([-/.])([0-9]{1,2})\2([0-9]{1,4})",value)
    if fields:
        first,separator,_,last = fields.groups()
        if len(first)==4:
            parts = ("%Y","%m","%d")
        else:
            order_parts = ("%d","%m") if order=="dmy" else ("%m","%d")
            parts = (*order_parts,"%Y" if len(last)==4 else "%y")
        try:
            return dt.datetime.strptime(value,separator.join(parts)).date().isoformat()
        except ValueError:
            pass
    raise ValueError("Date d’opération illisible.")


def operation_amount(raw, decimal="auto"):
    value = raw.strip().upper().replace("EUR","").replace("€","").strip().replace("−","-").replace("’","'")
    if value.startswith("(") and value.endswith(")"):
        value = "-"+value[1:-1]
    if value.endswith(("-","+")):
        value = value[-1]+value[:-1]
    value = value.strip()
    sign = value[0] if value.startswith(("-","+")) else ""
    value = value[len(sign):].strip()
    if decimal=="auto":
        if "," in value and "." in value:
            decimal = "," if value.rfind(",")>value.rfind(".") else "."
        elif "," in value or "." in value:
            decimal = "," if "," in value else "."
            if value.count(decimal)>1:
                decimal = "." if decimal=="," else ","
        else:
            decimal = "."
    integer, sep, fraction = value.partition(decimal)
    if sep and not re.fullmatch(r"[0-9]{1,2}",fraction):
        raise ValueError("Montant en euros illisible. Vérifiez le séparateur décimal.")
    grouping = r"[\s'"+re.escape("." if decimal=="," else ",")+"]"
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:"+grouping+r"[0-9]{3})+",integer):
        raise ValueError("Montant en euros illisible. Vérifiez le séparateur décimal.")
    digits = re.sub(grouping,"",integer)
    if len(digits)>12:
        raise ValueError("Montant en euros trop élevé.")
    return centimes(sign+digits+("."+fraction if sep else ""))


def decode_csv(content):
    try:
        raw = base64.b64decode(content,validate=True)
    except (ValueError,TypeError):
        raise ValueError("Le fichier CSV est illisible.") from None
    if not raw or len(raw)>1_500_000:
        raise ValueError("Sélectionnez un CSV de 1,5 Mo maximum.")
    encodings = ("utf-16",) if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else ("utf-8-sig","cp1252")
    for encoding in encodings:
        try:
            decoded = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in decoded and decoded.strip():
            return decoded
    raise ValueError("Le fichier est vide ou son encodage est illisible. Choisissez un CSV UTF-8, Windows-1252 ou UTF-16 avec BOM.")


def records(decoded,separator):
    source = csv.reader(io.StringIO(decoded,newline=""),delimiter=SEPARATORS[separator],strict=True)
    line = 1
    for row in source:
        if any(cell.strip() for cell in row):
            yield line,row
        line = source.line_num+1


def named_columns(header):
    keys = [canonical(label) for label in header]
    return {name:next((keys.index(alias) for alias in aliases if alias in keys),"")
            for name,aliases in COLUMNS.items()}


def date_orders(value):
    orders = set()
    for order in ("dmy","mdy"):
        try:
            operation_date(value,order)
            orders.add(order)
        except ValueError:
            pass
    return orders


def numeric(value):
    try:
        operation_amount(value)
        return True
    except ValueError:
        return False


def layout(rows):
    """Cherche un en-tête associé à des dates, puis une grille sans en-tête."""
    header_candidates = []
    for index,(line,row) in enumerate(rows[:300]):
        if not 2 <= len(row) <= 100:
            continue
        named = named_columns(row)
        date_col = named["date"]
        if date_col=="" or not any(named[key]!="" for key in ("label","amount","debit","credit")):
            continue
        following = rows[index+1:index+16]
        dates = sum(date_col<len(fields) and bool(re.match(r"^\d{1,4}[-/.]\d",fields[date_col].strip()))
                    for _,fields in following)
        if dates:
            score = 100+min(15,dates)+sum(value!="" for value in named.values())*3
            header_candidates.append((score,line,line+1))
    if header_candidates:
        return max(header_candidates,key=lambda item:(item[0],-item[1]))
    for index,(line,row) in enumerate(rows[:300]):
        if not 2 <= len(row) <= 100 or not any(date_orders(value) for value in row):
            continue
        if not any(numeric(value) for value in row):
            continue
        comparable = sum(len(fields)==len(row) for _,fields in rows[index:index+15])
        previous_line,previous = rows[index-1] if index else (0,[])
        header_line = previous_line if len(previous)==len(row) and not any(date_orders(value) for value in previous) else 0
        return 10+comparable,header_line,line
    fallback = next(((line,row) for line,row in rows if 2 <= len(row) <= 100),None)
    if fallback:
        return 1,fallback[0],fallback[0]+1
    return 0,0,1


def format_line(value,name,default,minimum=1):
    if value in ("",None):
        return default
    text = str(value)
    if not text.isascii() or not text.isdecimal() or len(text)>7 or int(text)<minimum:
        raise ValueError(f"Vérifiez le numéro de ligne pour {name}.")
    return int(text)


def read_csv(content, settings=None):
    decoded = decode_csv(content)
    settings = settings or {}
    if not isinstance(settings,dict):
        raise ValueError("Le format du relevé est invalide.")
    separator = settings.get("separator","")
    if separator and separator not in SEPARATORS:
        raise ValueError("Choisissez le séparateur de colonnes du fichier.")
    directive = re.match(r"^sep=([;,|\t])\s*$",next((line for line in decoded.splitlines() if line.strip()),""),re.I)
    preferred = next((name for name,char in SEPARATORS.items() if directive and directive[1]==char),"")
    candidates = []
    for dialect in (separator,) if separator else SEPARATORS:
        try:
            rows = list(records(decoded,dialect))
        except csv.Error:
            if separator:
                raise ValueError("Le fichier contient des cellules CSV mal formées pour ce séparateur.") from None
            continue
        score,header_line,data_line = layout(rows)
        if score:
            candidates.append((score+(25 if dialect==preferred else 0),dialect,header_line,data_line,rows))
    if not candidates:
        raise ValueError("Colonnes introuvables. Essayez un autre séparateur ou un export CSV avec des champs entre guillemets.")
    _,separator,header_line,data_line,rows = max(candidates,key=lambda candidate:candidate[0])
    detected_header = header_line
    header_line = format_line(settings.get("header_line"),"l’en-tête",header_line,0)
    if header_line!=detected_header and header_line:
        data_line = header_line+1
    data_line = format_line(settings.get("data_line"),"les opérations",data_line)
    if data_line<=header_line:
        raise ValueError("La première opération doit commencer après la ligne d’en-tête.")
    data = [(line,row) for line,row in rows if line>=data_line]
    if not data:
        raise ValueError("Aucune opération trouvée à partir de la ligne choisie.")
    if header_line:
        header = next((row for line,row in rows if line==header_line),[])
    else:
        header = ["" for _ in data[0][1]]
    while header and not header[-1].strip() and all(not any(cell.strip() for cell in row[len(header)-1:])
                                                    for _,row in data):
        header = header[:-1]
    if not 2 <= len(header) <= 100:
        raise ValueError("L’en-tête doit contenir entre 2 et 100 colonnes. Vérifiez la ligne et le séparateur.")
    header = [label.strip()[:100] for label in header]
    fields = [canonical(cell) for cell in header]
    data = [(line,row) for line,row in data if [canonical(cell) for cell in row[:len(header)]]!=fields
            and not (canonical(next((cell for cell in row if cell.strip()),"")) in TOTALS
                     and not any(re.match(r"^\d{1,4}[-/.]\d",cell.strip()) for cell in row))]
    if not 1 <= len(data) <= MAX_ROWS:
        raise ValueError("Le CSV doit contenir entre 1 et 5 000 opérations.")
    return header,data,{"separator":separator,"header_line":header_line,"data_line":data_line}


def inspect_csv(content, settings=None):
    header, rows, info = read_csv(content,settings)
    suggested = named_columns(header)
    sample = [row for _,row in rows[:15]]
    if suggested["date"]=="":
        suggested["date"] = next((i for i in range(len(header))
            if sum(i<len(row) and bool(date_orders(row[i])) for row in sample)>=len(sample)*0.7),"")
    if suggested["label"]=="":
        suggested["label"] = next((i for i in range(len(header)) if i not in suggested.values()
            and sum(i<len(row) and len(row[i].strip())>1 and not numeric(row[i]) for row in sample)>=len(sample)*0.7),"")
    if all(suggested[key]=="" for key in ("amount","debit","credit")):
        possible = [i for i in range(len(header)) if i not in suggested.values()
            and sum(i<len(row) and numeric(row[i]) for row in sample)>=len(sample)*0.7]
        if len(possible)==1:
            suggested["amount"] = possible[0]
    date_col = suggested["date"]
    votes = set()
    if date_col!="":
        for _,row in rows:
            if date_col<len(row):
                orders = date_orders(row[date_col])
                if len(orders)==1:
                    votes.update(orders)
    return {"columns":header,"suggested":suggested,"count":len(rows),"format":info,
            "date_order":"mdy" if votes=={"mdy"} else "dmy",
            "examples":[[cell.strip()[:100] for cell in row[:len(header)]] for row in sample[:3]]}


def csv_operations(content, mapping, settings=None):
    header, rows, _ = read_csv(content,settings)
    if not isinstance(mapping,dict):
        raise ValueError("Associez les colonnes du relevé.")
    columns = {}
    for name in COLUMNS:
        raw = str(mapping.get(name,""))
        if raw:
            if not raw.isascii() or not raw.isdecimal() or len(raw)>2 or int(raw)>=len(header):
                raise ValueError("Une colonne sélectionnée est absente du relevé.")
            columns[name] = int(raw)
    if (not {"date","label"} <= columns.keys()
            or ("amount" not in columns and not {"debit","credit"} & columns.keys())
            or len(columns.values()) != len(set(columns.values()))):
        raise ValueError("Associez des colonnes distinctes pour la date, le libellé et le montant ou le débit/crédit.")
    settings = settings or {}
    order, decimal = settings.get("date_order","dmy"), settings.get("decimal","auto")
    if order not in ("dmy","mdy") or decimal not in ("auto",".",","):
        raise ValueError("Vérifiez le format des dates et des montants.")
    output, errors = [], []
    for index,row in rows:
        def cell(key):
            return row[columns[key]].strip() if key in columns and columns[key]<len(row) else ""
        try:
            day, label = operation_date(cell("date"),order), cell("label")
            if not label:
                raise ValueError("Libellé manquant.")
            if cell("currency").upper() not in ("","EUR","€","EURO","EUROS"):
                raise ValueError("L’opération est libellée dans une devise autre que l’euro.")
            if "amount" in columns:
                amount = operation_amount(cell("amount"),decimal)
                direction = canonical(cell("direction"))
                if "direction" in columns and direction:
                    if direction in ("d","db","dr","debit","sortie","debitamount","withdrawal") or cell("direction")=="-":
                        amount = -abs(amount)
                    elif direction in ("c","cr","credit","entree","creditamount","deposit") or cell("direction")=="+":
                        if amount<0:
                            raise ValueError("Le montant débiteur contredit le sens crédit de l’opération.")
                    else:
                        raise ValueError("Sens du mouvement non reconnu.")
            else:
                debit, credit = (abs(operation_amount(cell(key) or "0",decimal)) for key in ("debit","credit"))
                if debit and credit:
                    raise ValueError("Débit et crédit renseignés sur la même ligne.")
                amount = credit-debit
            if not amount:
                raise ValueError("Montant nul.")
            output.append({"date":day,"label":" ".join(label.split())[:180],"amount":amount,
                           "reference":cell("reference")[:120]})
        except ValueError as exc:
            errors.append({"ligne":index,"motif":str(exc)})
    return output,errors
