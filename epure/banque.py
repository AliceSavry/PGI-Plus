"""Relevés CSV et pointage bancaire dans le dossier comptable commun."""
import hashlib
import json
from collections import Counter

from livre_comptable import ouvrir_livre
from metier import texte
from releve_csv import canonical, operation_amount, operation_date


def digest(*values):
    return hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


class ImportBancaire:
    def __init__(self, store, key, service):
        self.store, self.key, self.service = store,key,service
        self.revision,self.state = store.lire(key,"compta-brouillard")
        self.state = self.state or {}
        self.erb = self.state.get("rapprochement",{})
        self.lines = self.erb.get("operations",{})
        self.matches = self.erb.get("pointages",{})
        self.drafts = self.state.get("ecritures",{})
        settings = self.service.dossier.settings
        self.start,self.end = settings["exercise_start"],settings["exercise_end"]

    def livre(self):
        _, state = self.store.lire(self.key,"compta")
        files = dict((state or {}).get("dossiers",[]))
        try:
            return ouvrir_livre(files,"epure-"+self.key)
        except FileNotFoundError:
            return None

    def comptes(self, book):
        if not book:
            return []
        comptes = [[row[0],row[1]] for row in book.rows("comptes")
                   if len(row)>=7 and row[3]!="1" and row[6]=="1"]
        # Même ordre de compte que le plan comptable, indépendamment de la date de création.
        return sorted(comptes,key=lambda compte:compte[0])

    @staticmethod
    def contreparties(book):
        if not book:
            return []
        rows = (r for r in book.rows("comptes") if len(r)>=7 and r[6]=="1")
        return [{"compte":r[0],"libelle":r[1],"auxiliaire_requis":r[3]=="1" or r[0].startswith(("401","411"))}
                for r in sorted(rows,key=lambda row:row[0])]

    @staticmethod
    def auxiliaires_eligibles(book, contreparties):
        parents = {a["compte"] for a in contreparties if a["auxiliaire_requis"]}
        if not book or not parents:
            return []
        return sorted((a for a in book.auxiliaires() if a["actif"] and a["general"] in parents
                       and (not a["general"].startswith("411") or a["type"]=="client")
                       and (not a["general"].startswith("401") or a["type"]=="fournisseur")),
                      key=lambda a:(a["general"],a["compte"],a["id"]))

    @staticmethod
    def verifier_auxiliaire(account, ident, eligible):
        if not account["auxiliaire_requis"]:
            if ident:
                raise ValueError(f"Le compte {account['compte']} n’attend pas de compte auxiliaire.")
            return
        if not any(a["id"]==ident and a["general"]==account["compte"] for a in eligible):
            raise ValueError(f"Choisissez un compte auxiliaire actif rattaché à {account['compte']} dans ce dossier.")

    def enregistrer(self, **changes):
        state = {**self.state,"rapprochement":{**self.erb,**changes}}
        self.store.ecrire(self.key,"compta-brouillard","",self.revision,state)

    def traiter(self, payload, rows, errors, confirmation=False):
        account = texte(payload,"compte_banque")
        accounts = dict(self.comptes(self.livre()))
        if not account.startswith(("50","51")) or account not in accounts:
            raise ValueError("Choisissez le compte financier du relevé.")
        history = dict(self.erb.get("signatures",{}))
        seen, operations, outside, duplicates = Counter(), [], 0, 0
        pending = set()
        for row in rows:
            if not self.start<=row["date"]<=self.end:
                outside += 1
                continue
            # Un identifiant fournisseur est prioritaire. À défaut, l’occurrence
            # distingue deux opérations identiques présentes sur un même relevé.
            signature = digest(account,row["date"],row["amount"],row["label"].casefold())
            seen[signature] += 1
            fingerprint = digest("operation",signature,seen[signature])
            reference = digest("csv",account,row["reference"]) if row["reference"] else fingerprint
            if reference in history or fingerprint in history or reference in pending:
                duplicates += 1
                continue
            pending.add(reference)
            operations.append({**row,"key":reference,"fingerprint":fingerprint})
        token = digest(account,operations,errors,outside,duplicates)
        if not confirmation:
            return {"token":token,"revision":self.revision,"count":len(operations),"rows":operations[:80],
                    "invalid":len(errors),"errors":errors[:20],"outside":outside,"duplicates":duplicates}
        if payload.get("confirm") is not True or payload.get("revision") != self.revision or payload.get("token") != token:
            raise ValueError("Le relevé ou le brouillard a changé. Affichez un nouvel aperçu.")
        if not operations:
            raise ValueError("Aucune nouvelle opération à importer.")
        lines = dict(self.lines)
        for row in operations:
            ident = row["key"]
            lines[ident] = {"id":ident,"account":account,**{k:row[k] for k in ("date","label","amount","reference")}}
            history[ident] = history[row["fingerprint"]] = ident
        self.enregistrer(operations=lines,signatures=history)
        return {"message":f"{len(operations)} opération(s) ajoutée(s) au relevé de rapprochement."}

    @staticmethod
    def journal(book,account):
        if not book:
            return {}
        entries = book.table("ecritures")
        result = {}
        for line in book.rows("lignes"):
            record = entries.get(line[1])
            if line[3]!=account or not record or record[10]!="validee":
                continue
            result[line[0]] = {"id":line[0],"date":record[6],"number":record[1],"journal":record[2],
                              "reference":record[9],"label":line[5] or record[8],
                              "amount":int(line[6])-int(line[7])}
        return result

    def attente(self,operation):
        return next((draft["id"] for draft in self.drafts.values() if draft.get("banque_ligne")==operation["id"]),"")

    def brouillon_similaire(self, operation, ignore=""):
        for draft in self.drafts.values():
            if draft["id"]==ignore or draft["date"]!=operation["date"]:
                continue
            if any(row["compte"]==operation["account"] and row["debit"]-row["credit"]==operation["amount"]
                   for row in draft["lignes"]):
                return draft
        return None

    def journal_similaire(self, operation, ledger):
        used = set(self.matches.values())
        return {r["id"] for r in ledger.values() if r["amount"]==operation["amount"] and r["id"] not in used
                and r["journal"]!="AN" and (r["date"]==operation["date"] or
                (operation["reference"] and canonical(r["reference"])==canonical(operation["reference"])))}

    def lire(self, selection):
        book = self.livre()
        accounts = self.comptes(book)
        banks = [code for code,_ in accounts if code.startswith(("50","51"))]
        contreparties = self.contreparties(book)
        auxiliaires = self.auxiliaires_eligibles(book,contreparties)
        account = selection.get("compte") or ("512000" if "512000" in banks else next(iter(banks),""))
        if account and account not in banks:
            raise ValueError("Compte de rapprochement introuvable.")
        lines = [row for row in self.lines.values() if row["account"]==account and self.start<=row["date"]<=self.end]
        balances = self.erb.get("soldes",{}).get(account,{})
        latest = max([row["date"] for row in lines]+[day for day in balances if self.start<=day<=self.end],default=self.end)
        cutoff = selection.get("date") or latest
        if not self.start<=cutoff<=self.end:
            raise ValueError("Sélectionnez une date de rapprochement dans l’exercice courant.")
        lines = [row for row in lines if row["date"]<=cutoff]
        ledger = {key:row for key,row in self.journal(book,account).items() if self.start<=row["date"]<=cutoff}
        matched_here = {self.matches[r["id"]] for r in lines if self.matches.get(r["id"]) in ledger}
        matched = set(self.matches.values())
        pending = [{**row,"available":key not in matched} for key,row in ledger.items()
                   if key not in matched_here and row["journal"]!="AN"]
        counts = Counter(row["amount"] for row in pending if row["available"])
        drafts = {r["banque_ligne"]:r["id"] for r in self.drafts.values() if r.get("banque_ligne")}
        missing_book = 0
        for index,row in enumerate(lines):
            written = ledger.get(self.matches.get(row["id"]))
            if not written:
                missing_book += row["amount"]
            lines[index] = {**row,"journal":written,"pointee":row["id"] in self.matches,
                            "draft":drafts.get(row["id"]),"suggestions":counts[row["amount"]]}
        missing_bank = sum(row["amount"] for row in pending)
        book_balance = sum(row["amount"] for row in ledger.values())
        bank_balance = balances.get(cutoff)
        return {"accounts":accounts,"contreparties":contreparties,"auxiliaires":auxiliaires,
                "account":account,"date":cutoff,"start":self.start,"end":self.end,"revision":self.revision,
                "operations":sorted(lines,key=lambda row:row["date"]),"attente_banque":sorted(pending,key=lambda row:row["date"]),
                "solde_banque":bank_balance,"solde_compta":book_balance,
                "solde_banque_ajuste":bank_balance+missing_bank if bank_balance is not None else None,
                "solde_compta_ajuste":book_balance+missing_book}

    def rapprocher(self, operation, payload):
        if type(payload.get("revision")) is not int or payload["revision"]!=self.revision:
            raise ValueError("Le rapprochement a changé. Actualisez la page.")
        book = self.livre()
        accounts = dict(self.comptes(book))
        if operation=="solde":
            account, cutoff = texte(payload,"account"), operation_date(texte(payload,"date"))
            if account not in accounts or not account.startswith(("50","51")) or not self.start<=cutoff<=self.end:
                raise ValueError("Choisissez une date et un compte financier de l’exercice courant.")
            amounts = dict(self.erb.get("soldes",{}))
            amounts[account] = {**amounts.get(account,{}),cutoff:operation_amount(texte(payload,"amount"))}
            self.enregistrer(soldes=amounts)
            return {"message":"Solde du relevé enregistré."}
        line = self.lines.get(texte(payload,"id"))
        if not line:
            raise FileNotFoundError("Cette opération ne figure plus dans le rapprochement.")
        ledger = self.journal(book,line["account"])
        if operation=="depointer":
            self.enregistrer(pointages={key:value for key,value in self.matches.items() if key!=line["id"]})
            return {"message":"Pointage retiré."}
        if self.matches.get(line["id"]) or self.attente(line):
            raise ValueError("Cette opération a déjà été pointée ou préparée au brouillard.")
        if operation=="pointer":
            target = ledger.get(texte(payload,"line_id"))
            cutoff = operation_date(texte(payload,"date"))
            if (not target or target["journal"]=="AN" or target["id"] in self.matches.values()
                    or not self.start<=target["date"]<=cutoff<=self.end or not self.start<=line["date"]<=cutoff
                    or target["amount"]!=line["amount"]):
                raise ValueError("Choisissez une ligne comptable libre du même montant et de même sens.")
            self.enregistrer(pointages={**self.matches,line["id"]:target["id"]})
            return {"message":"Opération pointée avec l’écriture comptable."}
        if operation!="manquante":
            raise FileNotFoundError("Action de rapprochement inconnue.")
        counter = texte(payload,"contrepartie")
        contreparties = self.contreparties(book)
        selected = next((a for a in contreparties if a["compte"]==counter),None)
        if not selected or counter==line["account"] or not self.start<=line["date"]<=self.end:
            raise ValueError("Choisissez une contrepartie distincte pour cette opération de l’exercice.")
        auxiliary = texte(payload,"auxiliaire",required=False)
        self.verifier_auxiliaire(selected,auxiliary,self.auxiliaires_eligibles(book,contreparties))
        if self.brouillon_similaire(line):
            raise ValueError("Un brouillon comporte déjà ce montant bancaire à cette date. Vérifiez-le dans le brouillard.")
        similar = self.journal_similaire(line,ledger)
        if similar and payload.get("confirm_similar") is not True:
            raise ValueError("Une écriture a déjà le même montant à cette date. Vérifiez le pointage avant de préparer un brouillon.")
        draft_id = line["id"][:32]
        movement = line["amount"]
        lines = [{"compte":code,"libelle":line["label"],"debit":max(0,signed),"credit":max(0,-signed),"tiers":third}
                 for code,signed,third in ((line["account"],movement,""),(counter,-movement,auxiliary))]
        draft = {"id":draft_id,"journal":"BQ","date":line["date"],"libelle":line["label"],
                 "reference":line["reference"] or "BQ-"+draft_id[:12].upper(),
                 "banque":"csv","banque_ligne":line["id"],"banque_verifiee":sorted(similar),"lignes":lines}
        self.store.ecrire(self.key,"compta-brouillard","",self.revision,
                          {**self.state,"ecritures":{**self.drafts,draft_id:draft}})
        return {"message":"Écriture manquante préparée au brouillard."}

    def verifier_validation(self, draft, book):
        line = self.lines.get(draft["banque_ligne"])
        if not line or line["id"] in self.matches:
            raise ValueError("Cette opération bancaire a déjà été pointée ou a changé.")
        posted = [r for r in draft["lignes"] if r["compte"]==line["account"]]
        if len(posted)!=1 or posted[0]["debit"]-posted[0]["credit"]!=line["amount"]:
            raise ValueError("Le montant sur le compte financier doit correspondre à la ligne du relevé.")
        if posted[0].get("tiers") or posted[0].get("auxiliaire"):
            raise ValueError("La ligne du compte du relevé ne peut pas porter de compte auxiliaire.")
        # Une écriture préparée depuis la banque reste contrôlée après une éventuelle
        # modification au brouillard. Ne jamais laisser le moteur créer un tiers
        # à partir d’une fiche Gestion pour cette provenance.
        contreparties = self.contreparties(book)
        compte = {a["compte"]:a for a in contreparties}
        eligible = self.auxiliaires_eligibles(book,contreparties)
        for movement in draft["lignes"]:
            code = movement["compte"]
            if code!=line["account"]:
                if code not in compte:
                    raise ValueError(f"Le compte {code} n’est plus actif dans le plan du dossier.")
                self.verifier_auxiliaire(compte[code],movement.get("auxiliaire") or movement.get("tiers",""),eligible)
        similar = self.journal_similaire(line,self.journal(book,line["account"]))
        if similar.difference(draft.get("banque_verifiee",[])) or self.brouillon_similaire(line,ignore=draft["id"]):
            raise ValueError("Une écriture correspondante existe désormais. Vérifiez le rapprochement.")
        return line

    def apres_validation(self, line, book, number):
        posted = next(row for row in self.journal(book,line["account"]).values() if row["number"]==number)
        return {**self.erb,"pointages":{**self.matches,line["id"]:posted["id"]}}
