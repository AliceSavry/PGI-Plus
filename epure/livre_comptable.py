"""Édition des sections du dossier Compta Plus v1 dans la base commune."""
import base64
import datetime as dt
import hashlib
import re
from urllib.parse import unquote
from uuid import uuid4

from compta_snapshot import field, tsv
from metier import AXE, texte
from plans_comptables import MODELES, comptes_modele, profils_tva_modele
import imputation_gedon
import tva_saisie

REGISTRE = "/compta/registry.tsv"
JOURNAUX = [
    ("VE", "Ventes", "vente", 1, ""),
    ("AC", "Achats", "achat", 1, ""),
    ("BQ", "Banque", "banque", 1, "512000"),
    ("CA", "Caisse", "caisse", 1, "530"),
    ("OD", "Opérations diverses", "od", 1, ""),
    ("AN", "À-nouveaux", "anotaux", 1, ""),
]


def decode(raw):
    return base64.b64decode(raw, validate=True).decode("utf-8")


def encode(text):
    return base64.b64encode(text.encode()).decode("ascii")


def numero_compte(value):
    account = value.strip().upper()
    if not re.fullmatch(r"[1-9][0-9][0-9A-Z]{0,13}", account):
        raise ValueError("Le numéro de compte doit commencer par deux chiffres.")
    return account


def ouvrir_livre(files, key):
    path = f"/compta/dossiers/{key}/dossier.db"
    if path not in files:
        raise FileNotFoundError("Dossier comptable introuvable.")
    return Livre(files, path)


def creer_livre(files, key, company, report, profile, education=False):
    version = MODELES[profile][1]
    ref = "epure-" + key
    path = f"/compta/dossiers/{ref}/dossier.db"
    if path in files:
        raise ValueError("Le dossier comptable Solution Plus existe déjà.")
    start, end = report["debut"], report["fin"]
    exo = start[:4] if start[:4] == end[:4] else f"{start[:4]}-{end[:4]}"
    name = f"{company['name']} · Compta Plus"
    kind = "education" if education else "association" if profile == "association" else "entreprise"
    raw = {"dossier": [
        ("id", ref), ("nom", name), ("exercice_courant", exo), ("type", kind),
        ("devise", "EUR"), ("plan_version", version), ("gp_entity_id", key), ("siren", company.get("siren", "")),
        ("siret", company.get("siret", "")), ("forme", company.get("legal_form", "")),
    ], "exercices": [(exo, start, end, "ouvert")],
        "journaux": [(*row, "exercice") for row in JOURNAUX],
        "numerotation_journaux": [(exo, "1")],
        "axes": [(AXE, "Projets Solution Plus", 0, "")],
        "comptes": [], "tiers": [], "ecritures": [], "lignes": [], "audit": []}
    files[path] = encode("#COMTAPLUS 1\n" + "".join(f"[{s}]\n{tsv(rows)}" for s, rows in raw.items()))
    book = Livre(files, path)
    book.ajouter_modele(profile)
    if profile != "vierge" and "530" not in {row[0] for row in book.rows("comptes")}:
        book.ajouter_compte("530","Caisse",version)
    registry = decode(files[REGISTRE]).rstrip("\r\n") + "\n" if REGISTRE in files else ""
    files[REGISTRE] = encode(registry + tsv([(ref, name, kind, exo, end, "ouvert")]))
    book.save()
    return ref


def par_journal(livre, exo):
    return any(row[:2] == [exo, "1"] for row in livre.rows("numerotation_journaux"))


def controle_sequence_journal(livre, exo, journal):
    # La référence de facture n'est pas le numéro de l'écriture (PieceRef / EcritureNum).
    periode = exo.replace("-", "")
    prefix = f"{journal}{periode}-"
    entries = [r for r in livre.rows("ecritures") if len(r) >= 11 and r[3] == exo
               and r[2] == journal and r[10] == "validee"]
    for numero, row in enumerate(entries, 1):
        attendu = f"{prefix}{numero:06d}"
        if len(row) < 24 or row[1] != attendu:
            raise ValueError(f"Séquence {journal} {exo} : numéro attendu {attendu}. Vérifiez le journal avant de valider.")
    audits = {r[5] for r in livre.rows("audit") if len(r) >= 6 and r[4] == "validation"
              and (r[5].startswith(prefix) or r[5].startswith(periode + "-"))}
    if audits - {r[1] for r in entries}:
        raise ValueError(f"Séquence {journal} {exo} : historique incohérent. Vérifiez le journal avant de valider.")
    return entries, f"{prefix}{len(entries)+1:06d}"


def numero_piece_achat(livre, day):
    mois = day[:7]
    prefix = f"{mois[2:4]}-{mois[5:7]}-"
    indices = []
    for row in livre.rows("pieces_achat"):
        if len(row) == 3 and row[1] == mois:
            if not re.fullmatch(re.escape(prefix)+r"[0-9]{3,}", row[2]):
                raise ValueError(f"Numérotation des pièces d’achat incohérente pour {mois}.")
            indices.append(int(row[2].rsplit("-", 1)[1]))
    if sorted(indices) != list(range(1, len(indices)+1)):
        raise ValueError(f"Numérotation des pièces d’achat incohérente pour {mois}.")
    return prefix + f"{len(indices)+1:03d}"


def avertissement_facture(livre, draft, reference):
    if draft.get("journal") != "VE" or draft.get("extourne") or not reference:
        return ""
    exos = [r[0] for r in livre.rows("exercices") if len(r)>=3 and r[1]<=draft["date"]<=r[2]]
    if len(exos)!=1:
        return ""
    refs = [r[9] for r in livre.rows("ecritures") if len(r)>11 and r[2]=="VE" and r[3]==exos[0]
            and r[10]=="validee" and r[11]!="extourne"]
    if reference in refs:
        return f"Référence de vente déjà présente : {reference}. Vérifiez la pièce."
    numero = re.fullmatch(r"(.*?)([0-9]+)", reference)
    if not numero:
        return ""
    prefix, suffix = numero.groups()
    for prev in reversed(refs):
        avant = re.fullmatch(r"(.*?)([0-9]+)", prev)
        if avant and prefix == avant[1] and max(len(suffix), len(avant[2])) <= 18:
            if int(suffix) != int(avant[2])+1:
                return f"Écart dans les références de vente : {prev} → {reference}. Vérifiez la pièce."
            break
    return ""


def controle_sequence(livre, exo, retraits_autorises=None):
    """Le dernier numéro consommé comprend les retraits dûment autorisés en test."""
    prefix = exo.replace("-", "") + "-"
    def suffix(value):
        if value.startswith(prefix) and re.fullmatch(r"[0-9]{6,}", value[len(prefix):]):
            n = int(value[len(prefix):])
            if n > 0 and value == prefix + f"{n:06d}":
                return n
        raise ValueError(f"Séquence {exo} : numéro incompatible ({value}). Vérifiez le journal avant de valider.")

    entries = [r for r in livre.rows("ecritures") if len(r) >= 11 and r[3] == exo and r[10] == "validee"]
    if any(len(r) < 24 for r in entries):
        raise ValueError(f"Séquence {exo} : écriture incomplète. Vérifiez le journal avant de valider.")
    actifs = [suffix(r[1]) for r in entries]
    if actifs != sorted(set(actifs)):
        raise ValueError(f"Séquence {exo} : numéros en double ou désordonnés. Vérifiez le journal avant de valider.")

    audit = livre.rows("audit")
    validations = {r[5] for r in audit if len(r) >= 6 and r[4] == "validation" and r[5].startswith(prefix)}
    retires = set()
    signatures = {k:v for k,v in (retraits_autorises or {}).items() if k.startswith(prefix)}
    if signatures:
        previous = ""
        found = set()
        deja_valides = set()
        for i, row in enumerate(audit, 1):
            if (len(row) != 9 or row[0] != f"A{i}" or row[7] != previous
                    or hashlib.sha256("|".join((previous, *row[1:7])).encode()).hexdigest() != row[8]):
                raise ValueError(f"Séquence {exo} : historique des retraits de test non vérifiable.")
            previous = row[8]
            if row[4] == "validation":
                if row[5] in found:
                    raise ValueError(f"Séquence {exo} : numéro retiré puis réutilisé ({row[5]}).")
                deja_valides.add(row[5])
            if row[4] == "retrait_facture_test" and row[5] in signatures:
                if (row[8] != signatures[row[5]] or row[5] not in deja_valides or row[5] in found
                        or not re.fullmatch(r"[^·]+ · [^·]+ · bac à sable uniquement · empreinte [a-f0-9]{64}", row[6])):
                    raise ValueError(f"Séquence {exo} : retrait de test non vérifiable ({row[5]}).")
                found.add(row[5])
                retires.add(suffix(row[5]))
        if found != signatures.keys() or retires.intersection(actifs):
            raise ValueError(f"Séquence {exo} : incohérence entre retraits de test et écritures présentes.")

    consommes = set(actifs) | retires
    audits_absents = {suffix(n) for n in validations} - consommes
    if audits_absents:
        n = min(audits_absents)
        raise ValueError(f"Séquence {exo} : le numéro {prefix}{n:06d} a été validé mais manque au journal sans retrait autorisé. Vérifiez l’historique avant de valider.")
    prev = 0
    for n in sorted(consommes):
        if n != prev + 1:
            raise ValueError(f"Séquence {exo} : numéro {prefix}{prev+1:06d} manquant. Vérifiez l’historique avant de valider.")
        prev = n
    return entries, prefix + f"{prev+1:06d}", [prefix + f"{n:06d}" for n in sorted(retires)]


class Livre:
    def __init__(self, files, path):
        self.files = files
        self.path = path
        self.lines = decode(files[path]).splitlines(keepends=True)
        if not self.lines or self.lines[0].strip() != "#COMTAPLUS 1":
            raise ValueError("Format du dossier comptable inconnu.")

    def section(self, name):
        start = next((i + 1 for i, line in enumerate(self.lines) if line.rstrip("\r\n") == f"[{name}]"), None)
        if start is None:
            return len(self.lines), len(self.lines)
        end = next((i for i in range(start,len(self.lines)) if self.lines[i].startswith("[")), len(self.lines))
        return start, end

    def indexed(self, name):
        start, end = self.section(name)
        return [(i,[unquote(c) for c in self.lines[i].rstrip("\r\n").split("\t")])
                for i in range(start,end) if self.lines[i].strip()]

    def rows(self, name):
        return [row for _,row in self.indexed(name)]

    def table(self, name):
        return {row[0]:row for row in self.rows(name)}

    def insert(self, section, records):
        records = list(records)
        if not records:
            return
        start, end = self.section(section)
        if start == len(self.lines) and (not self.lines or self.lines[-1].strip() != f"[{section}]"):
            if self.lines and not self.lines[-1].endswith("\n"):
                self.lines[-1] += "\n"
            self.lines.append(f"[{section}]\n")
            end += 1
        if end and not self.lines[end-1].endswith("\n"):
            self.lines[end-1] += "\n"
        self.lines[end:end] = tsv(records).splitlines(keepends=True)

    def set_meta(self, name, value):
        index = next((i for i,row in self.indexed("dossier") if row[0]==name),None)
        if index is None:
            self.insert("dossier",[(name,value)])
        else:
            self.lines[index] = tsv([(name,value)])

    def save(self):
        self.files[self.path] = encode("".join(self.lines))

    def ajouter_compte(self, account, label, version):
        tier = int(account.startswith(("401","411")))
        self.insert("comptes",[(account,label,account[0],tier,tier,int(account.startswith(("6","7"))),1,version)])

    def ajouter_modele(self, profile):
        seed = comptes_modele(profile)
        version = MODELES[profile][1]
        existing = self.table("comptes")
        profils = profils_tva_modele(profile, seed)
        # L'application du modèle est explicite. Compléter uniquement un compte
        # nouveau ou un compte identique au modèle ; conserver tout profil déjà choisi.
        deja_parametres = self.table(tva_saisie.SECTION) if profils else {}
        nouveaux_profils = []
        for account, label in sorted(seed.items()):
            if account not in existing:
                self.ajouter_compte(account,label,version)
            if (account in profils and account not in deja_parametres
                    and (account not in existing or existing[account][1] == label)):
                nouveaux_profils.append(profils[account])
        self.insert(tva_saisie.SECTION, nouveaux_profils)
        self.set_meta("plan_version",version)
        return len(set(seed) - existing.keys())

    def enregistrer_compte(self, payload):
        current = texte(payload,"actuel",required=False)
        account = current or numero_compte(texte(payload,"compte"))
        label = texte(payload,"libelle")
        tva = tva_saisie.preparer_profil(self,account,payload)
        meta = self.table("dossier")
        version = meta.get("plan_version",["",""])[1]
        flags = tuple(1 if payload.get(key) is True else 0
                      for key in ("collectif","lettrable","analytique","actif"))
        match = next(((i,r) for i,r in self.indexed("comptes") if r[0]==account),None)
        row = (account,label,account[0],*flags,version)
        if current:
            if not match:
                raise ValueError("Ce compte n’existe plus.")
            index, previous = match
            raw = self.lines[index].rstrip("\r\n").split("\t")
            updated = (account,label,previous[2],*flags)
            self.lines[index] = "\t".join([*(field(v) for v in updated),
                                           *raw[7:]])+"\n" if len(previous)>=8 else tsv([row])
        elif match:
            raise ValueError("Ce numéro de compte existe déjà.")
        else:
            self.insert("comptes",[row])
        if tva is not None:
            previous=next((i for i,r in self.indexed(tva_saisie.SECTION) if r[0]==account),None)
            if previous is None:
                self.insert(tva_saisie.SECTION,[tva])
            else:
                self.lines[previous]=tsv([tva])
        return account

    def auxiliaires(self):
        return [{"id":row[0],"compte":row[1],"libelle":row[2],"type":row[3],
                 "general":row[4],"actif":row[6]=="1"}
                for row in self.rows("tiers") if len(row)>=7]

    def enregistrer_auxiliaire(self, payload):
        current=texte(payload,"actuel",required=False)
        code=texte(payload,"compte",maximum=32).upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9_.-]{0,31}",code):
            raise ValueError("Saisissez un code auxiliaire alphanumérique.")
        name=texte(payload,"libelle")
        kind=texte(payload,"type")
        if kind not in ("client","fournisseur"):
            raise ValueError("Sélectionnez le type du tiers.")
        general=numero_compte(texte(payload,"general"))
        row=self.table("comptes").get(general)
        if not row or not general.startswith("4") or row[3]!="1" or row[6]!="1":
            raise ValueError("Sélectionnez un compte collectif de tiers actif.")
        rows=self.indexed("tiers")
        existing=next(((i,r) for i,r in rows if r[0]==current),None)
        if any(r[1]==code and r[0]!=current for _,r in rows):
            raise ValueError("Ce compte auxiliaire existe déjà.")
        active=int(payload.get("actif") is True)
        if not current:
            if any(r[0]==code for _,r in rows):
                raise ValueError("Ce code est déjà utilisé par un tiers.")
            self.insert("tiers",[(code,code,name,kind,general,"",active,"","",0)])
            return code
        if not existing:
            raise ValueError("Ce compte auxiliaire n’existe plus.")
        index, old=existing
        if code!=old[1]:
            raise ValueError("Le numéro d’un compte auxiliaire est conservé.")
        if (general!=old[4] or kind!=old[3]) and any(
                len(r)>4 and r[4]==current for r in self.rows("lignes")):
            raise ValueError("Le compte auxiliaire figure dans les journaux. Créez un nouvel auxiliaire pour l’affecter à un autre compte.")
        old[2:5]=[name,kind,general]
        old[6]=active
        self.lines[index]=tsv([old])
        return old[0]

    def exercice_ouvert(self, date, journal):
        meta = self.table("dossier")
        locks = [meta.get("verrou",["",""])[1], *(row[1] for row in self.rows("locks") if len(row)>1)]
        if any(day and date<=day for day in locks):
            raise ValueError("La période de comptabilisation est verrouillée.")
        periods = [row for row in self.rows("exercices") if len(row)>=4
                   and row[3]=="ouvert" and row[1]<=date<=row[2]]
        if len(periods)!=1:
            raise ValueError("Choisissez une date appartenant à un exercice ouvert.")
        config = self.table("journaux").get(journal)
        if not config or config[3]!="1":
            raise ValueError("Le journal doit être créé et actif dans le dossier comptable.")
        return periods[0][0]

    def audit(self, action, cible, details, auteur, instant=None):
        rows = self.rows("audit")
        previous = rows[-1][8] if rows and len(rows[-1])>8 else ""
        stamp = instant or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        role = "validation" if action=="validation" else "admin"
        payload = "|".join((previous,stamp,auteur,role,action,cible,details))
        signature = hashlib.sha256(payload.encode()).hexdigest()
        self.insert("audit",[(f"A{len(rows)+1}",stamp,auteur,role,action,cible,details,previous,signature)])

    def immuables(self):
        entries = {row[0]:tuple(row[:18]+row[19:]) for row in self.rows("ecritures")
                   if len(row)>=11 and row[10]=="validee"}
        lines = {row[0]:tuple(row) for row in self.rows("lignes") if len(row)>1 and row[1] in entries}
        return entries, lines

    def valider(self, draft, service, reference, date_piece, auteur, *, retraits_autorises=None):
        day = draft["date"]
        journal = draft["journal"]
        exo = self.exercice_ouvert(day,journal)
        if par_journal(self, exo):
            entries, number = controle_sequence_journal(self, exo, journal)
        else:
            entries, number, _ = controle_sequence(self, exo, retraits_autorises)
        accounts = self.table("comptes")
        lines = draft["lignes"]
        if len(lines)<2 or sum(row["debit"]-row["credit"] for row in lines):
            raise ValueError("L’écriture doit comporter au moins deux lignes et être équilibrée.")
        projects = {p["section"]:p for p in service.bilan()["projets"]}
        all_axes = self.rows("axes")
        mandatory = {axis[0] for axis in all_axes if len(axis)>2 and axis[2]=="1"}
        doc_id = uuid4().hex
        rows = []
        tiers = self.table("tiers")
        sections = {(r[0],r[1]) for r in self.rows("sections") if len(r)>1}
        for index, row in enumerate(lines,1):
            code = row["compte"]
            reversal = draft.get("extourne") is not None
            if len(code)<3 or not code[:3].isascii() or not code[:3].isdigit():
                raise ValueError(f"Le compte {code} doit commencer par trois chiffres avant la validation.")
            if code not in accounts or (accounts[code][6]!="1" and not reversal):
                raise ValueError(f"Le compte {code} doit exister et être actif dans le plan comptable.")
            debit, credit = row["debit"],row["credit"]
            if not (debit>0 and credit==0 or credit>0 and debit==0):
                raise ValueError("Chaque ligne doit avoir un seul montant positif.")
            third_id = row.get("auxiliaire") or row.get("tiers","")
            if (accounts[code][3]=="1" or code.startswith(("401","411"))) and not third_id:
                raise ValueError(f"Le compte {code} exige un tiers auxiliaire.")
            if third_id and third_id not in tiers:
                partner = service.dossier.partner(row.get("tiers",""))
                if not partner:
                    raise ValueError(f"Le tiers {third_id} est introuvable.")
                third = (third_id,third_id,partner["name"],
                         "client" if partner.get("kind")=="customer" else "fournisseur",
                         code,"",1,partner.get("siret",""),"",0)
                self.insert("tiers",[third])
                tiers[third_id] = third
            if third_id and tiers[third_id][4]!=code:
                raise ValueError(f"L’auxiliaire {third_id} est rattaché au compte {tiers[third_id][4]}.")
            if third_id and str(tiers[third_id][6])!="1" and not reversal:
                raise ValueError(f"Le compte auxiliaire {third_id} est inactif.")
            analytic = row.get("analytique","")
            if row.get("section"):
                project = projects.get(row["section"])
                if project is None:
                    raise ValueError("La section analytique du projet est introuvable.")
                section = project["code"]
                if (AXE,section) not in sections:
                    self.insert("sections",[(AXE,section,project["nom"],section,1)])
                    self.insert("projets",[(section,project["nom"],"actif")])
                    sections.add((AXE,section))
                analytic = f"{AXE}={section}={max(debit,credit)}"
            if accounts[code][5]=="1" and mandatory and not reversal:
                if mandatory != {AXE} or not analytic:
                    raise ValueError(f"Ventilation analytique obligatoire à compléter pour le compte {code}.")
            kind = row.get("tva") or "aucune"
            rate, base = row.get("taux",0), row.get("base",0)
            if kind in ("collectee","deductible","autoliquidee") and (rate<=0 or base<=0):
                raise ValueError("Renseignez le taux et la base de TVA avant la validation.")
            rows.append((uuid4().hex,doc_id,index,code,third_id,row["libelle"],debit,credit,
                         kind,rate,base,draft.get("echeance","") if third_id else "",analytic))
        stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        today = dt.date.today().isoformat()
        if entries and entries[-1][7]>today:
            raise ValueError("La date de validation est antérieure à la dernière validation.")
        source = draft.get("source","")
        reverse = draft.get("extourne","")
        origin = "extourne" if reverse else "gestion_plus" if source else "import_csv" if draft.get("import_csv") else "saisie"
        doc_type = {"VE":"facture","AC":"achat","BQ":"reglement"}.get(journal,"autre") if source else "autre"
        label = draft["libelle"]
        content = f"{doc_id}|{number}|{journal}|{day}|{day}|{label}|{reference}"
        content += "".join("|"+":".join(str(line[i]) for i in (3,4,6,7,8,9)) for line in rows)
        digest = hashlib.sha256(content.encode()).hexdigest()
        numero_piece = numero_piece_achat(self, day) if journal=="AC" and not reverse else ""
        self.insert("ecritures",[(doc_id,number,journal,exo,day,date_piece,day,today,label,reference,"validee",
            origin,doc_type,source,reverse,source,int(bool(source)),reverse,"","",stamp,auteur,draft.get("motif",""),digest)])
        if numero_piece:
            self.insert("pieces_achat",[(doc_id,day[:7],numero_piece)])
        self.insert("lignes",rows)
        self.insert("gedon_liens",[(doc_id,pin,"facture" if pin==draft.get("gedon_import") else "justificatif")
                                   for pin in draft.get("gedon_pieces",[])])
        imputation_gedon.inscrire(self,draft,doc_id,reference,day,service.dossier)
        details = f"Pièce {reference}" + (f" · Extourne de {draft['original']} · {draft['motif']}" if reverse else "")
        if draft.get("tva_saisie"):
            for row in draft["tva_saisie"]["ventilation"]:
                self.insert("tva_saisie_controles",[(doc_id,row["ligne"],row["compte"],row["mode"],
                  row["taux"],row["compte_tva"],row["base"],row["montant"],row["origine"])])
            details += " · TVA proposée puis rapprochée par le saisissant."
        self.audit("validation",number,details,auteur,stamp)
        return number
