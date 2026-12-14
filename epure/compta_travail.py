
"""Brouillard de préparation et restitutions du dossier comptable."""
import base64
import csv
import datetime as dt
import hashlib
import io
import json
import re
from collections import defaultdict
from pathlib import Path

import gedon_coffre
import gedon_mail
import gedon_reception
import imputation_gedon
import tva_saisie
from import_csv_compta import cle as cle_csv, ref_dans_exercice
from acquisitions_compta import Acquisitions
from comptabilite import propositions
from banque import ImportBancaire
from base_commune import Conflit
from compta_snapshot import journaux_existants
from auxiliaires import auxiliaires
from metier import centimes, texte, uuid
from livre_comptable import (avertissement_facture, controle_sequence, controle_sequence_journal,
                              creer_livre, ouvrir_livre, par_journal)
from plans_comptables import MODELES
from parametres import nom_utilisateur, profils_utilisateurs
from model import education_enabled


DRAFT_JOURNALS = {"OD":"Opérations diverses","VE":"Ventes","AC":"Achats","BQ":"Banque","CA":"Caisse"}
GESTION_FIELDS = ("journal","date","reference","echeance","lignes")


def version_gestion(item):
    content = json.dumps({k:item[k] for k in GESTION_FIELDS},sort_keys=True,ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()


def cles_lignes(lines):
    return [hashlib.sha256(json.dumps([i,line],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            for i,line in enumerate(lines)]

REVISION_CYCLES = {
    "tresorerie":"Trésorerie et rapprochement bancaire",
    "clients":"Clients, ventes et créances",
    "fournisseurs":"Fournisseurs, achats et dettes",
    "immobilisations":"Immobilisations et amortissements",
    "stocks":"Stocks et en-cours",
    "fiscal":"TVA, impôts et taxes",
    "social":"Personnel et organismes sociaux",
    "cloture":"Capitaux, clôture et écritures d’inventaire",
}
REVISION_STATUS = {"a-faire":"À faire","en-cours":"En cours","a-revoir":"À revoir","verifie":"Vérifié","sans-objet":"Sans objet"}


def _manifeste_retraits(store,key,migration=False):
    path = getattr(store, "path", None)
    if path is None:
        return {}
    database = Path(path).resolve()
    marker = database.parent / "sequence-test-locale.json"
    try:
        manifest = json.loads(marker.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise ValueError("Le fichier local des retraits de test est illisible.") from None
    if not isinstance(manifest, dict) or manifest.get("dossier") != key:
        return {}
    source = manifest.get("base_bac_a_sable")
    if migration:
        if not isinstance(source,str) or not Path(source).is_absolute() or source==str(database):
            return {}
    elif source != str(database):
        return {}
    pairs = manifest.get("signatures")
    if not isinstance(pairs, dict) or any(
        not re.fullmatch(r"[0-9]{4,8}-[0-9]{6,}", k) or not isinstance(v, str) or not re.fullmatch(r"[a-f0-9]{64}", v)
        for k, v in pairs.items()
    ):
        raise ValueError("Le fichier local des retraits de test est invalide.")
    return pairs


def retraits_test_autorises(store, key):
    """Autorisation locale à la base de test, jamais depuis une requête."""
    return _manifeste_retraits(store,key)


def retraits_migres_verifies(book, exo, candidats):
    """Un retrait n'est confirmable que si toute la séquence et l'audit concordent."""
    prefix = exo.replace("-", "")+"-"
    candidats = {n:s for n,s in candidats.items() if n.startswith(prefix)}
    if not candidats:
        return {}
    try:
        _, _, numeros = controle_sequence(book,exo,candidats)
    except ValueError:
        return {}
    return {n:candidats[n] for n in numeros}


def details_confirmation_retraits(migres):
    return "Retraits d’essai vérifiés, numéros non réutilisés : "+", ".join(migres)


def retraits_deja_confirmes(book, exo, migres):
    # Appeler seulement après vérification de la séquence et de la chaîne d’audit.
    details = details_confirmation_retraits(migres)
    return any(len(row) == 9 and row[2] and
               row[4:7] == ["confirmation_retraits_migres", exo, details]
               for row in book.rows("audit"))


class ComptaTravail:
    def __init__(self, store, key, service):
        self.store = store
        self.key = key
        self.service = service
        self.revision, self.snapshot = store.lire(key,"compta-brouillard")
        self.snapshot = self.snapshot or {}
        self.drafts = dict(self.snapshot.get("ecritures",{}))
        self._acquisitions = None

    def acquisitions(self):
        if self._acquisitions is None:
            self._acquisitions=Acquisitions(self.store,self.key,self.service)
        return self._acquisitions

    def _liaisons(self):
        liens=self._acquisitions.etats_lies() if self._acquisitions else ()
        return {"etats_lies":liens} if liens else {}

    def propositions_gestion(self):
        d = self.service.dossier
        days = [e["date"] for e in self.drafts.values() if e.get("source")]
        start = min([d.settings["exercise_start"],*days])
        end = max([d.settings["exercise_end"],*days])
        return {p["source"]:p for p in propositions(d,start,end)}

    @staticmethod
    def sources_livre(books):
        statuses = {}
        for book in books:
            for entry in book["ecritures"]:
                if entry["origine"] in ("Gestion Plus","gestion_plus"):
                    source = entry["document_source"] or entry["id"]
                    if statuses.get(source)!="validee":
                        statuses[source] = "validee" if entry["statut"]=="validee" else "copie"
        return statuses

    def marquer_propositions(self, entries):
        _, state = self.store.lire(self.key,"compta")
        status = self.sources_livre(journaux_existants(state or {}))
        existing = {e["source"]:e for e in self.drafts.values() if e.get("source")}
        result = []
        for item in entries:
            source = item["source"]
            draft = existing.get(source)
            row = {**item,"statut_compta":status.get(source) or ("brouillon" if draft else "proposition")}
            if draft:
                row["id_brouillard"] = draft["id"]
                row["lignes_brouillard"] = self.actualiser_brouillon(draft,{source:item})["lignes"]
            result.append(row)
        return result

    @staticmethod
    def brouillon_source(item, anciens_comptes=None):
        source = item["source"]
        draft = {k:item[k] for k in GESTION_FIELDS}
        draft.update(id="gestion:"+source,source=source,libelle=item["reference"])
        if anciens_comptes:
            draft["comptes_personnalises"] = anciens_comptes
        return draft

    def actualiser_brouillon(self, draft, sources):
        if not draft.get("source"):
            return draft
        item = sources.get(draft["source"])
        error = item["blocage"] if item else "La pièce source est indisponible dans Gestion Plus."
        if error:
            return {**draft,"blocage_source":error}
        adjustments = draft.get("comptes_personnalises",{})
        keys = cles_lignes(item["lignes"]) if adjustments else []
        current = {**draft,**self.brouillon_source(item),"version_gestion":version_gestion(item)}
        if adjustments:
            current["lignes"] = [{**line,"compte":adjustments.get(key,line["compte"])}
                                 for line,key in zip(item["lignes"],keys)]
            current["comptes_ajustes"] = len(set(keys)&adjustments.keys())
            current["comptes_a_revoir"] = len(adjustments)-current["comptes_ajustes"]
        return current

    def refs_importees_csv(self, book):
        debut=self.service.dossier.settings["exercise_start"]
        fin=self.service.dossier.settings["exercise_end"]
        refs={cle_csv(e) for e in self.drafts.values() if e.get("import_csv") and ref_dans_exercice(e,debut,fin)}
        if book:
            refs.update(cle_csv(dict(journal=r[2],reference=r[9])) for r in book.rows("ecritures")
                        if len(r)>11 and r[10]=="validee" and r[11]=="import_csv" and debut<=r[6]<=fin)
        return refs

    def _import_gestion(self, sources, deja, journalises, book, version):
        d = self.service.dossier
        start,end = d.settings["exercise_start"],d.settings["exercise_end"]
        comptes = book.table("comptes") if book else {}
        pretes, bloquees = [], []
        csv=self.refs_importees_csv(book)
        for source,item in sources.items():
            if source in deja or source in journalises or not start<=item["date"]<=end:
                continue
            row = {k:item[k] for k in ("source","date","journal","reference","type")}
            cause = item["blocage"]
            if cle_csv(item) in csv:
                cause = "Cette référence a déjà été importée depuis un CSV dans Compta."
            corrigeable = False
            if not cause and book:
                try:
                    book.exercice_ouvert(item["date"],item["journal"])
                except ValueError as exc:
                    cause = str(exc)
                if not cause:
                    manquants = sorted({l["compte"] for l in item["lignes"] if l["compte"] not in comptes
                                       or comptes[l["compte"]][6]!="1"})
                    if manquants:
                        cause = "Comptes absents ou inactifs dans le plan comptable : "+", ".join(manquants)+"."
                        corrigeable = True
            if cause:
                bloquees.append({**row,"raison":cause,"corrigeable":corrigeable})
            else:
                pretes.append({**row,"version":version_gestion(item)})
        return {"pretes":pretes,"a_controler":bloquees,"revision_gestion":getattr(d,"revision",None),
                "revision_livre":version}

    def a_nouveaux(self, choix=None):
        revision,state=self.store.lire(self.key,"compta")
        native=journaux_existants(state or {})
        book=next((x for x in native if x["id"]=="epure-"+self.key),None)
        if not book:
            return {"disponible":False,"exercices":[],"documents":[]}
        current=self.service.dossier.settings["exercise_start"]
        exos=book["exercices"]
        exo=next((e for e in exos if e["nom"]==choix),None) if choix is not None else (
            next((e for e in exos if e["debut"]==current),None)
            or next((e for e in exos if e["nom"]==book["courant"]),None))
        if not exo:
            raise ValueError("Choisissez un exercice comptable existant.")
        if len(exo["nom"])>110:
            raise ValueError("Intitulé d’exercice trop long pour classer les documents de clôture.")
        livre=ouvrir_livre(dict(state["dossiers"]),book["id"])
        journaux={j[0] for j in livre.rows("journaux") if len(j)>3 and (j[0]=="AN" or j[2]=="anotaux")}
        ecritures=[e for e in book["ecritures"] if e["exercice"]==exo["nom"] and e["statut"]=="validee"
                   and (e["journal"] in journaux or e["origine"]=="cloture")]
        ouverture=[e for e in ecritures if e["date"]==exo["debut"]]
        # An eventual correction posted later stays in the source list; it is not the opening balance.
        brouillons=[d for d in self.drafts.values() if d.get("journal")=="AN"
                    and d.get("date")==exo["debut"] and not d.get("extourne")]
        totals=defaultdict(int)
        for e in ouverture:
            for l in e["lignes"]:
                totals[(l["compte"],l["tiers"])]+=l["debit"]-l["credit"]
        comptes={c["compte"]:c["libelle"] for c in book["comptes"]}
        tiers={a["id"]:a for a in book["auxiliaires"]}
        rows=[{"compte":code,"libelle":comptes.get(code,""),"tiers":tiers.get(t,{}).get("compte",t),
               "libelle_tiers":tiers.get(t,{}).get("libelle",""),"debit":max(0,m),"credit":max(0,-m)}
              for (code,t),m in sorted(totals.items()) if m]
        dossier_ged="Clôture "+exo["nom"]
        rejetes=gedon_mail.rejetes(self.store,self.key)
        docs=[{"id":p["id"],"titre":p["classement"].get("titre") or p["nom"]} for p in gedon_coffre.lister(self.store,self.key)
              if p["id"] not in rejetes and p["classement"].get("categorie")=="Document de clôture"
              and p["classement"].get("dossier")==dossier_ged]
        raison=""
        if ecritures:
            raison="Des à-nouveaux validés existent déjà pour cet exercice."
        elif current!=exo["debut"] or exo["statut"]!="ouvert":
            raison="La saisie est réservée à l’exercice courant ouvert."
        else:
            try: livre.exercice_ouvert(exo["debut"],"AN")
            except ValueError as exc: raison=str(exc)
        return {"disponible":True,"dossier":book["id"],"exo":exo,"exercices":exos,"revision_livre":revision,
                "raison":raison,"saisissable":not raison,"balance":rows,"sources":[
                   {k:e[k] for k in ("id","numero","origine","date","journal")} for e in ecritures],
                "automatique":any(e["origine"]=="cloture" for e in ouverture),
                "brouillon":brouillons[0] if brouillons else None,"documents":docs,"dossier_ged":dossier_ged}

    def document_cloture(self,payload):
        selection=texte(payload,"exercice",maximum=110)
        etat=self.a_nouveaux(selection)
        if not etat["disponible"]:
            raise ValueError("Initialisez le plan comptable.")
        titre=texte(payload,"titre",required=False,maximum=140)
        return gedon_coffre.deposer(self.store,self.key,{"nom":payload.get("nom"),"nature":"autre","content":payload.get("content"),
            "classement":{"titre":titre,"categorie":"Document de clôture","dossier":etat["dossier_ged"],"mots_cles":["Clôture"]}})

    def workspace(self):
        d = self.service.dossier
        start,end = d.settings["exercise_start"],d.settings["exercise_end"]
        sources = self.propositions_gestion()
        imported = {d["source"] for d in self.drafts.values() if d.get("source")}
        version, book_state = self.store.lire(self.key,"compta")
        native = journaux_existants(book_state or {})
        managed = next((b for b in native if b["id"]=="epure-"+self.key),None)
        parties = {t["id"]:t.get("name",t["id"]) for t in self.service.dossier.partners if not t.get("archived")}
        sequence = []
        book = None
        if managed:
            book=ouvrir_livre(dict(book_state["dossiers"]),managed["id"])
            parties.update({a["id"]:f"{a['compte']} · {a['libelle']}" for a in book.auxiliaires() if a["actif"]})
            for exo, debut, fin, statut, *_ in (r for r in book.rows("exercices") if len(r) >= 4):
                if statut != "ouvert":
                    continue
                if par_journal(book, exo):
                    for row in book.rows("journaux"):
                        if len(row)<4 or row[3]!="1":
                            continue
                        try:
                            controle_sequence_journal(book, exo, row[0])
                        except ValueError as exc:
                            sequence.append({"exercice":exo,"journal":row[0],"erreur":str(exc)})
                    continue
                try:
                    _, suivant, retires = controle_sequence(book, exo, retraits_test_autorises(self.store, self.key))
                    if retires:
                        sequence.append({"exercice":exo,"suivant":suivant,"retires":retires})
                except ValueError as exc:
                    migres = retraits_migres_verifies(book,exo,_manifeste_retraits(self.store,self.key,migration=True))
                    if migres:
                        sequence.append({"exercice":exo,"debut":debut,"fin":fin,"retraits_migres":list(migres),
                                         "confirmation_requise":not retraits_deja_confirmes(book,exo,migres)})
                    else:
                        sequence.append({"exercice":exo,"erreur":str(exc)})
        native_sources = self.sources_livre(native)
        csv=self.refs_importees_csv(book)
        drafts=[self.acquisitions().afficher(self.actualiser_brouillon(draft,sources))
                if draft.get("immobilisations") else self.actualiser_brouillon(draft,sources)
                for draft in self.drafts.values()]
        if book is not None:
            drafts=[{**entry, "avertissement_reference":avertissement_facture(book,entry,entry.get("reference",""))}
                    for entry in drafts]
        utilisateurs,valideur=profils_utilisateurs(d.settings)
        return {"revision":self.revision,"ecritures":drafts,
                "journaux":list(DRAFT_JOURNALS.items()),"debut":start,"fin":end,
                "valideur":valideur,"valideurs":utilisateurs,
                "revision_livre":version,"livre":managed["nom"] if managed else "","controle_sequence":sequence,
                "comptes":[[c["compte"],c["libelle"]] for c in managed["comptes"] if c["actif"]] if managed else [],
                "tiers":sorted(parties.items()),
                "import_gestion":self._import_gestion(sources,imported,native_sources,book,version),
                "propositions":[{k:p[k] for k in ("source","date","journal","reference")} for p in sources.values()
                                if not p["blocage"] and start<=p["date"]<=end and cle_csv(p) not in csv
                                and p["source"] not in imported and p["source"] not in native_sources]}

    def comptes_source(self, source):
        sources = self.propositions_gestion()
        item = sources.get(source)
        if not item or item["blocage"]:
            raise ValueError(item["blocage"] if item else "La pièce source est indisponible dans Gestion Plus.")
        if self.marquer_propositions([item])[0]["statut_compta"] in ("validee","copie"):
            raise ValueError("Cette pièce est déjà enregistrée dans un journal comptable.")
        draft = next((e for e in self.drafts.values() if e.get("source")==source),None)
        accounts = [[c["compte"],c["libelle"]] for c in self.references_plan()["comptes"] if c["actif"]]
        return {"revision":self.revision,"comptes":accounts,"au_brouillard":draft is not None,
                "ecriture":self.actualiser_brouillon(draft or self.brouillon_source(item),sources)}

    def livre_imputation(self):
        _,state=self.store.lire(self.key,"compta")
        files=dict((state or {}).get("dossiers",[]))
        try:
            return ouvrir_livre(files,"epure-"+self.key)
        except FileNotFoundError:
            return None

    def enrichir_gedon(self, resultat):
        if resultat.get("mode") in ("pièce seule","ticket"):
            return resultat
        livre=self.livre_imputation()
        fournisseur=imputation_gedon.tiers_reconnu(livre,self.service.dossier,resultat)
        if fournisseur:
            tiers=livre.table("tiers").get(fournisseur,[]) if livre else []
            p=self.service.dossier.partner(fournisseur) or {}
            resultat["tiers_propose"]=fournisseur
            resultat["tiers_nom"]=tiers[2] if len(tiers)>=5 else p.get("name","")
            resultat["tiers_general"]=tiers[4] if len(tiers)>=5 else p.get("account","")
        resultat["imputation"]=imputation_gedon.proposer(livre,self.service.dossier,fournisseur,resultat.get("nature_lue",""))
        return resultat

    def proposer_imputation(self, payload):
        if not isinstance(payload,dict):
            raise ValueError("Vérifiez les données de l’achat.")
        piece=gedon_coffre.chercher(self.store,self.key,payload.get("piece"))
        if piece["nature"]!="facture":
            return {}
        return imputation_gedon.proposer(self.livre_imputation(),self.service.dossier,
            texte(payload,"tiers",required=False,maximum=100),texte(payload,"nature",required=False,maximum=110))

    def import_gedon(self, version):
        existing=next((x for x in self.drafts.values() if x.get("gedon_import")==version),None)
        if existing:
            return {"brouillard":existing["id"]}
        _,state=self.store.lire(self.key,"compta")
        for library in journaux_existants(state or {}):
            if library["id"]=="epure-"+self.key:
                existing=next((x for x in library["ecritures"] if x.get("gedon_import")==version and x["statut"]=="validee"),None)
                if existing:
                    return {"validee":[library["id"],existing["id"]],"numero":existing["numero"]}
        return {}

    def _lignes_saisie(self,payload,journal,label,contrepartie_vide=False):
        rows = payload.get("lignes")
        maximum=1000 if journal=="AN" else 100
        if not isinstance(rows,list) or not 2 <= len(rows) <= maximum or any(not isinstance(line,dict) for line in rows):
            raise ValueError(f"Saisissez entre 2 et {maximum} lignes.")
        lines = []
        parties=self.tiers_disponibles()
        for line in rows:
            account = texte(line,"compte")
            if not re.fullmatch(r"[1-9][0-9A-Z]{1,14}",account):
                raise ValueError("Saisissez un numéro de compte commençant par un chiffre.")
            if journal=="AN" and account[0] not in "12345":
                raise ValueError("Les à-nouveaux reprennent uniquement des comptes de bilan (classes 1 à 5).")
            debit, credit = (centimes(line.get(k) or 0) for k in ("debit","credit"))
            if not (debit>0 and credit==0 or credit>0 and debit==0 or contrepartie_vide and
                    debit==credit==0 and account.startswith("401" if journal=="AC" else "411")):
                raise ValueError("Sur chaque ligne, renseignez un montant positif au débit ou au crédit.")
            third_id = texte(line,"tiers",required=False)
            if third_id and third_id not in parties:
                raise ValueError("Sélectionnez un tiers du dossier.")
            movement={"compte":account,"libelle":texte(line,"libelle",required=False) or label,
                      "debit":debit,"credit":credit,"tiers":third_id}
            if "immobilisation_ligne" in line:
                movement["immobilisation_ligne"]=uuid(line["immobilisation_ligne"])
            # Préférence d’édition du brouillard, ignorée par la validation comptable.
            if type(line.get("libelle_auto")) is bool:
                movement["libelle_auto"]=bool(lines) and line["libelle_auto"]
            lines.append(movement)
        return lines

    def proposer_tva_saisie(self,payload):
        journal=texte(payload,"journal")
        label=texte(payload,"libelle")
        day=dt.date.fromisoformat(texte(payload,"date")).isoformat()
        ident=uuid(payload.get("id"))
        current=self.drafts.get(ident,{})
        if any(current.get(k) or payload.get(k) for k in ("source","extourne","import_csv","banque_ligne",
                                                           "gedon_import","reception_gedon")):
            raise ValueError("Aucune TVA supplémentaire n’est calculée sur une écriture importée, bancaire ou issue d’une contrepassation.")
        revision,state=self.store.lire(self.key,"compta")
        book=ouvrir_livre(dict((state or {}).get("dossiers",[])),"epure-"+self.key)
        book.exercice_ouvert(day,journal)
        rows=self._lignes_saisie(payload,journal,label,contrepartie_vide=True)
        proposal=tva_saisie.proposer(book,journal,rows,payload.get("tva_derogations",{}))
        content=json.dumps([proposal["empreinte"],day,texte(payload,"reference",required=False)])
        return {**proposal,"revision_livre":revision,"empreinte":hashlib.sha256(content.encode()).hexdigest()}

    def change(self, name, payload):
        if type(payload.get("revision")) is not int:
            raise ValueError("Révision de brouillard invalide.")
        revision_gestion = revision_livre = None
        if name == "enregistrer":
            key = uuid(payload.get("id"))
            current = self.drafts.get(key,{})
            if current.get("source") or current.get("extourne"):
                raise ValueError("Cette écriture est issue d’un transfert ou d’une extourne.")
            journal = texte(payload,"journal")
            if journal not in DRAFT_JOURNALS and journal!="AN":
                raise ValueError("Sélectionnez un journal.")
            if current.get("journal")=="AN" and journal!="AN":
                raise ValueError("Le journal d’une balance d’ouverture ne peut pas être remplacé.")
            label = texte(payload,"libelle")
            day = dt.date.fromisoformat(texte(payload,"date")).isoformat()
            reference=texte(payload,"reference",required=False)
            if current.get("import_csv") and (journal,day,reference)!=(current["journal"],current["date"],current["reference"]):
                raise ValueError("Le journal, la date et la référence d’une écriture CSV sont conservés. Retirez le brouillon pour reprendre le fichier corrigé.")
            period = self.service.bilan()
            if not period["debut"] <= day <= period["fin"]:
                raise ValueError("La date doit appartenir à l’exercice affiché.")
            if journal=="AN":
                opening=self.a_nouveaux()
                if not opening.get("saisissable"):
                    raise ValueError(opening.get("raison") or "Initialisez le plan comptable.")
                if day!=opening["exo"]["debut"]:
                    raise ValueError("Une balance d’ouverture est datée du premier jour de l’exercice.")
                pending=opening.get("brouillon")
                if pending and pending["id"]!=key:
                    raise ValueError("Une balance d’ouverture est déjà au brouillard. Ouvrez-la dans Clôture et à-nouveaux.")
                revision_livre=opening["revision_livre"]
            details_tva=payload.get("tva_confirmee")
            if details_tva:
                if not isinstance(details_tva,dict) or details_tva.get("confirme") is not True:
                    raise ValueError("Vérifiez la ventilation et confirmez la comparaison avec la pièce.")
                calc=self.proposer_tva_saisie(payload)
                if calc["empreinte"]!=details_tva.get("empreinte") or calc["revision_livre"]!=details_tva.get("revision_livre"):
                    raise ValueError("Les lignes ou le plan ont changé. Recalculez la TVA et contrôlez à nouveau.")
                revision_livre=calc["revision_livre"]
                lines=calc["lignes"]
                trace_tva={"ventilation":calc["ventilation"],"lignes_base":self._lignes_saisie(payload,journal,label,True),
                           "derogations":payload.get("tva_derogations",{})}
            else:
                if current.get("tva_saisie"):
                    raise ValueError("Cette écriture comporte une TVA calculée. Recalculez la ventilation après vos modifications.")
                lines=self._lignes_saisie(payload,journal,label)
                trace_tva=None
            if sum(l["debit"]-l["credit"] for l in lines):
                raise ValueError("Le total du débit doit être égal au total du crédit.")
            self.drafts[key] = {**current,"id":key,"journal":journal,"date":day,"libelle":label,
                                "reference":reference,"lignes":lines}
            if trace_tva:
                self.drafts[key]["tva_saisie"]=trace_tva
            gedon=payload.get("gedon_import")
            if gedon:
                piece=gedon_coffre.chercher(self.store,self.key,gedon)
                known=self.import_gedon(gedon)
                if known.get("validee") or (known.get("brouillard") and known["brouillard"]!=key):
                    raise ValueError("Ce justificatif a déjà servi à préparer cette facture. Ouvrez l’écriture existante depuis GED&ON.")
                if piece["nature"]!="facture" or (current.get("gedon_import") and current["gedon_import"]!=gedon):
                    raise ValueError("La proposition GED&ON ne correspond pas à cette facture.")
                self.drafts[key]["gedon_import"]=gedon
                self.drafts[key]["gedon_pieces"]=list(dict.fromkeys([*current.get("gedon_pieces",[]),gedon]))
            reception=payload.get("reception_gedon")
            if reception:
                if gedon or payload.get("gedon_justificatif") or (current.get("reception_gedon") and current["reception_gedon"]!=reception):
                    raise ValueError("Choisis un seul justificatif reçu pour préparer cette écriture.")
                p=gedon_reception.lire(self.store,self.key,reception)
                if p["etat"]!="attente_ecriture":
                    raise ValueError("Classe d’abord le justificatif reçu.")
                if any(e.get("reception_gedon")==reception for ident,e in self.drafts.items() if ident!=key):
                    raise ValueError("La pièce figure déjà au brouillard.")
                self.drafts[key]["reception_gedon"]=p["id"]
                self.drafts[key]["gedon_pieces"]=list(dict.fromkeys([*current.get("gedon_pieces",[]),p["id"]]))
            justificatif=payload.get("gedon_justificatif")
            if justificatif:
                if gedon:
                    raise ValueError("Choisis un seul parcours de préparation pour ce justificatif.")
                piece=gedon_coffre.chercher(self.store,self.key,justificatif)
                if piece["id"] in gedon_mail.rejetes(self.store,self.key):
                    raise ValueError("Remets cette pièce à traiter avant de la joindre à une écriture.")
                self.drafts[key]["gedon_pieces"]=list(dict.fromkeys([*current.get("gedon_pieces",[]),piece["id"]]))
            if "gedon_nature" in payload:
                draft=self.drafts[key]
                nature=texte(payload,"gedon_nature",required=False,maximum=110)
                consent=payload.get("gedon_memoriser") is True
                if consent and not imputation_gedon.signature(nature):
                    raise ValueError("Précisez la nature de l’achat (par exemple « marqueurs tableau blanc ») ou désactivez la mémorisation.")
                facts=[ref for ref in draft.get("gedon_pieces",[])
                       if gedon_coffre.chercher(self.store,self.key,ref)["nature"]=="facture"]
                if nature and len(facts)==1 and journal=="AC":
                    draft["gedon_memoire_prep"]={"nature":nature,"piece":facts[0],"confirme":consent}
                else:
                    draft.pop("gedon_memoire_prep",None)
                    if consent:
                        raise ValueError("Pour mémoriser, rattachez une seule facture GED&ON à cette écriture d’achat.")
            draft=self.drafts[key]
            if journal=="AN" and payload.get("acquisitions"):
                raise ValueError("Un solde d’ouverture ne crée pas de nouvelle immobilisation.")
            if journal!="AN" and self.acquisitions().synchroniser(draft,current,payload.get("acquisitions")):
                message="Écriture et fiche(s) d’immobilisation enregistrées au brouillard."
            else:
                message="Écriture enregistrée au brouillard."
        elif name=="joindre-gedon":
            key=texte(payload,"id")
            draft=self.drafts.get(key)
            if draft is None:
                raise ValueError("Sélectionnez une écriture encore au brouillard.")
            piece=gedon_coffre.chercher(self.store,self.key,payload.get("gedon_version"))
            linked=draft.setdefault("gedon_pieces",[])
            if piece["id"] not in linked:
                if len(linked)>=100:
                    raise ValueError("Limite de 100 justificatifs par écriture.")
                linked.append(piece["id"])
            if draft.get("immobilisations"):
                self.acquisitions().rattacher_pieces(draft)
            message="Original GED&ON lié au brouillard."
        elif name == "supprimer":
            key=texte(payload,"id")
            if key not in self.drafts:
                raise ValueError("Cette écriture n’est plus dans le brouillard.")
            draft=self.drafts.pop(key)
            if draft.get("immobilisations"):
                self.acquisitions().retirer(draft,"Brouillard retiré.")
            message="Écriture retirée du brouillard."
        elif name=="importer-gestion":
            if payload["revision"]!=self.revision:
                raise Conflit("Le brouillard a changé. Actualisez-le avant de relancer l’import.")
            sources = self.propositions_gestion()
            version, book_state = self.store.lire(self.key,"compta")
            native = journaux_existants(book_state or {})
            ledger = self.sources_livre(native)
            saved = {draft["source"] for draft in self.drafts.values() if draft.get("source")}
            managed = next((b for b in native if b["id"]=="epure-"+self.key),None)
            book = ouvrir_livre(dict(book_state["dossiers"]),managed["id"]) if managed else None
            lot = self._import_gestion(sources,saved,ledger,book,version)
            revision_gestion, revision_livre = lot["revision_gestion"],lot["revision_livre"]
            if (payload.get("revision_gestion")!=revision_gestion or payload.get("revision_livre")!=revision_livre):
                raise Conflit("Gestion ou le plan comptable a changé. Actualisez la liste avant de relancer l’import.")
            rows = lot["pretes"]
            if not rows:
                return {"message":"Aucune nouvelle écriture de Gestion à importer.","nombre":0}
            for row in rows:
                draft = self.brouillon_source(sources[row["source"]])
                draft["version_gestion"] = row["version"]
                self.drafts[draft["id"]] = draft
            message = f"{len(rows)} écriture(s) de Gestion ajoutée(s) au brouillard, à vérifier puis à valider."
        elif name=="reprendre":
            selected=payload.get("sources") or []
            if not isinstance(selected,list) or not selected or len(selected)>500 or any(not isinstance(i,str) for i in selected):
                raise ValueError("Sélectionnez des propositions à reprendre.")
            accepted={r["source"] for r in self.workspace()["propositions"]}
            if not set(selected).issubset(accepted):
                raise ValueError("Une proposition a changé ou figure déjà dans Compta. Actualisez la liste.")
            sources = self.propositions_gestion()
            for source,item in sources.items():
                if source in selected:
                    draft = self.brouillon_source(item)
                    self.drafts[draft["id"]] = draft
            revision_gestion = getattr(self.service.dossier,"revision",None)
            message=f"{len(set(selected))} proposition(s) reprise(s) au brouillard."
        elif name in ("mettre-a-jour","modifier-comptes"):
            source = texte(payload,"source")
            sources = self.propositions_gestion()
            item = sources.get(source)
            if not item or item["blocage"]:
                raise ValueError(item["blocage"] if item else "La pièce source est indisponible dans Gestion Plus.")
            if self.marquer_propositions([item])[0]["statut_compta"] in ("validee","copie"):
                raise ValueError("Cette pièce est déjà enregistrée dans un journal comptable.")
            _, book_state=self.store.lire(self.key,"compta")
            files=dict((book_state or {}).get("dossiers",[]))
            book=ouvrir_livre(files,"epure-"+self.key) if f"/compta/dossiers/epure-{self.key}/dossier.db" in files else None
            if cle_csv(item) in self.refs_importees_csv(book):
                raise ValueError("Cette référence a déjà été importée depuis un CSV dans Compta.")
            accounts = None
            if name=="modifier-comptes":
                if payload.get("version_gestion")!=version_gestion(item):
                    raise ValueError("La proposition a changé. Actualisez les comptes avant de les modifier.")
                codes = payload.get("comptes")
                if (not isinstance(codes,list) or len(codes)!=len(item["lignes"])
                        or any(not isinstance(code,str) or not re.fullmatch(r"[1-9][0-9]{2}[0-9A-Z]{0,12}",code) for code in codes)):
                    raise ValueError("Renseignez un compte valide sur chaque ligne.")
                accounts = {key:code for key,row,code in zip(cles_lignes(item["lignes"]),item["lignes"],codes)
                            if code!=row["compte"]}
            draft = self.brouillon_source(item,accounts)
            if name=="mettre-a-jour" and draft["id"] not in self.drafts:
                raise ValueError("Reprenez la proposition au brouillard pour enregistrer son actualisation.")
            if draft["id"] not in self.drafts and not self.service.dossier.settings["exercise_start"]<=item["date"]<=self.service.dossier.settings["exercise_end"]:
                raise ValueError("La proposition doit appartenir à l’exercice courant.")
            current=self.drafts.get(draft["id"],{})
            if current.get("gedon_pieces"):
                draft["gedon_pieces"]=current["gedon_pieces"]
            self.drafts[draft["id"]] = draft
            revision_gestion = getattr(self.service.dossier,"revision",None)
            message = "Comptes modifiés au brouillard." if accounts else "Comptes de Gestion repris au brouillard."
        elif name=="extourner":
            message=self.preparer_extourne(payload)
        elif name in ("valider","valider-lot"):
            return self.valider(payload)
        else:
            raise FileNotFoundError("Action comptable introuvable.")
        self.store.ecrire(self.key,"compta-brouillard","",payload["revision"],{**self.snapshot,"ecritures":self.drafts},
                          revision_gestion=revision_gestion,revision_livre=revision_livre,**self._liaisons())
        return {"message":message,**({"nombre":len(rows)} if name=="importer-gestion" else {})}

    def modifier_plan(self, operation, payload):
        if type(payload.get("revision")) is not int:
            raise ValueError("Révision de plan comptable invalide.")
        files = dict((self.store.lire(self.key,"compta")[1] or {}).get("dossiers",[]))
        from_gestion=payload.get("gestion") is True
        if operation=="initialiser-plan" or (from_gestion and f"/compta/dossiers/epure-{self.key}/dossier.db" not in files):
            profile=texte(payload,"modele")
            if profile not in MODELES:
                raise ValueError("Choisissez un modèle de plan comptable.")
            book_id=creer_livre(files,self.key,self.service.dossier.company,self.service.bilan(),profile,
                               education_enabled(self.service.dossier))
            message="Plan créé pour le dossier Solution Plus."
        else:
            book_id="epure-"+self.key if from_gestion else texte(payload,"dossier")
        account=None
        if operation!="initialiser-plan":
            book=ouvrir_livre(files,book_id)
            if operation=="appliquer-modele":
                count=book.ajouter_modele(texte(payload,"modele"))
                message=f"{count} compte(s) ajouté(s) au plan."
            elif operation=="enregistrer-compte":
                account=book.enregistrer_compte(payload)
                message=f"Compte {account} enregistré."
            elif operation=="enregistrer-auxiliaire":
                account=book.enregistrer_auxiliaire(payload)
                message=f"Compte auxiliaire {account} enregistré."
            else:
                raise FileNotFoundError("Action de plan comptable inconnue.")
            book.save()
        self.store.ecrire(self.key,"compta","",payload["revision"],{"format":"compta-plus/1","dossiers":list(files.items())})
        return {"message":message,"dossier":book_id,"compte":account}

    def references_plan(self):
        revision,state=self.store.lire(self.key,"compta")
        book_id="epure-"+self.key
        files=dict((state or {}).get("dossiers",[]))
        if f"/compta/dossiers/{book_id}/dossier.db" not in files:
            return {"revision":revision,"dossier":"","comptes":[],"auxiliaires":[],
                    "modeles":[[k,v[0]] for k,v in MODELES.items()]}
        book=ouvrir_livre(files,book_id)
        profils=book.table(tva_saisie.SECTION)
        comptes=[{"compte":row[0],"libelle":row[1],"collectif":row[3]=="1","actif":row[6]=="1",
                  "profil_tva":tva_saisie.profil(book,row[0],profils)}
                 for row in book.rows("comptes") if len(row)>=7]
        return {"revision":revision,"dossier":book_id,"comptes":sorted(comptes,key=lambda c:c["compte"]),
                "auxiliaires":book.auxiliaires(),"modeles":[]}

    def tiers_disponibles(self):
        refs=self.references_plan()
        return {t["id"] for t in self.service.dossier.partners}|{a["id"] for a in refs["auxiliaires"]}

    def preparer_extourne(self, payload):
        files=dict((self.store.lire(self.key,"compta")[1] or {}).get("dossiers",[]))
        book=ouvrir_livre(files,"epure-"+self.key)
        key=texte(payload,"id")
        entry=book.table("ecritures").get(key)
        if not entry or entry[10]!="validee":
            raise ValueError("Sélectionnez une écriture validée du dossier Solution Plus.")
        if entry[17] or entry[18] or any(row[17]==key for row in book.rows("ecritures") if len(row)>17) or \
                any(d.get("extourne")==key for d in self.drafts.values()):
            raise ValueError("Une contrepassation existe déjà pour cette écriture.")
        motif=texte(payload,"motif",maximum=1000)
        day=dt.date.fromisoformat(texte(payload,"date")).isoformat()
        if day<entry[6]:
            raise ValueError("La contrepassation ne peut pas être antérieure à l’écriture d’origine.")
        book.exercice_ouvert(day,entry[2])
        lines=[{"compte":l[3],"tiers":l[4],"libelle":"Extourne · "+l[5],"debit":int(l[7]),"credit":int(l[6]),
                "tva":l[8],"taux":int(l[9]),"base":int(l[10]),"analytique":l[12]}
               for l in book.rows("lignes") if l[1]==key and len(l)>=13]
        if not lines:
            raise ValueError("Cette écriture n’a aucune ligne à contrepasser.")
        id="extourne:"+key
        self.drafts[id]={"id":id,"extourne":key,"original":entry[1],"motif":motif,"date":day,"journal":entry[2],
                         "libelle":"Extourne · "+entry[8],"reference":"EXT-"+entry[1],"lignes":lines}
        return "Contrepassation préparée dans Saisie au brouillard."

    def valider(self, payload):
        version, state=self.store.lire(self.key,"compta")
        if payload.get("confirm") is not True:
            raise ValueError("Confirmez la validation définitive.")
        if type(payload.get("revision_livre")) is not int:
            raise ValueError("Révision du journal comptable invalide.")
        selected = payload.get("ecritures",[payload])
        if not isinstance(selected,list) or not 1<=len(selected)<=200 or any(not isinstance(row,dict) for row in selected):
            raise ValueError("Sélectionnez entre 1 et 200 écritures à valider.")
        ids = [texte(row,"id") for row in selected]
        if len(set(ids))!=len(ids) or any(key not in self.drafts for key in ids):
            raise ValueError("La sélection a changé. Actualisez le brouillard avant de valider.")
        if payload["revision_livre"]!=version or payload["revision"]!=self.revision:
            raise Conflit("Le brouillard ou le journal a changé. Actualisez la sélection.")
        d = self.service.dossier
        available, default = profils_utilisateurs(d.settings)
        author = nom_utilisateur(texte(payload,"auteur",required=not default) or default)
        if available and author not in available:
            raise ValueError("Sélectionnez un utilisateur du dossier. Si la liste a changé, rouvrez la confirmation.")
        files=dict((state or {}).get("dossiers",[]))
        book=ouvrir_livre(files,"epure-"+self.key)
        posted = self.sources_livre(journaux_existants(state or {}))
        sources = self.propositions_gestion() if any(self.drafts[key].get("source") for key in ids) else {}
        refs_csv=self.refs_importees_csv(book) if sources else set()
        reconciliation = ImportBancaire(self.store,self.key,self.service) if any(self.drafts[key].get("banque_ligne") for key in ids) else None
        numbers = []
        avertissements = []
        receptions=set()
        retraits = retraits_test_autorises(self.store, self.key)
        candidats_migres = _manifeste_retraits(self.store,self.key,migration=True)
        confirmations = set()
        for key,row in zip(ids,selected):
            original = self.drafts[key]
            try:
                draft = self.actualiser_brouillon(original,sources)
                source = draft.get("source")
                if source:
                    if source in posted:
                        raise ValueError("La pièce source figure déjà dans Compta Plus.")
                    if draft.get("blocage_source"):
                        raise ValueError(draft["blocage_source"])
                    reviewed = row.get("version_gestion")
                    if (reviewed is not None and reviewed!=draft["version_gestion"]
                            or reviewed is None and original["lignes"]!=draft["lignes"]):
                        raise ValueError("Les comptes de Gestion ont changé. Actualisez et contrôlez l’écriture.")
                if source and cle_csv(draft) in refs_csv:
                    raise ValueError("Cette référence a déjà été importée depuis un CSV dans Compta.")
                reference = draft["reference"] if source or draft.get("import_csv") else texte(row,"reference")
                date_piece = dt.date.fromisoformat(texte(row,"date_piece")).isoformat()
                operation = reconciliation.verifier_validation(draft,book) if draft.get("banque_ligne") else None
                piece_recue=draft.get("reception_gedon")
                if piece_recue:
                    if piece_recue in receptions:
                        raise ValueError("Le justificatif reçu est déjà rattaché à une autre écriture du lot.")
                    info=gedon_reception.lire(self.store,self.key,piece_recue,True)[0]
                    if info["etat"]!="attente_ecriture":
                        raise ValueError("Le justificatif reçu n’est plus en attente de validation.")
                    receptions.add(piece_recue)
                originals=[(info if pin==piece_recue else gedon_coffre.chercher(self.store,self.key,pin,original=True)[0])
                           for pin in draft.get("gedon_pieces",[])]
                prep=draft.get("gedon_memoire_prep")
                if prep and [p["id"] for p in originals if p["nature"]=="facture"] != [prep.get("piece")]:
                    draft={**draft,"gedon_memoire_prep":None}
                if draft.get("journal")=="AN" and not draft.get("extourne"):
                    exo_an=book.exercice_ouvert(draft["date"],"AN")
                    start_an=next(r[1] for r in book.rows("exercices") if r[0]==exo_an)
                    journaux_an={j[0] for j in book.rows("journaux") if len(j)>2 and (j[0]=="AN" or j[2]=="anotaux")}
                    if draft["date"]!=start_an or any(l["compte"][0] not in "12345" for l in draft["lignes"]):
                        raise ValueError("Vérifiez la date d’ouverture et les comptes de bilan.")
                    if any(len(r)>11 and r[3]==exo_an and r[10]=="validee" and
                           (r[2] in journaux_an or r[11]=="cloture") for r in book.rows("ecritures")):
                        raise ValueError("Des à-nouveaux sont déjà validés pour cet exercice.")
                exo = book.exercice_ouvert(draft["date"],draft["journal"])
                if exo not in confirmations and not par_journal(book,exo) and candidats_migres:
                    migres = retraits_migres_verifies(book,exo,candidats_migres)
                    if migres:
                        if not retraits_deja_confirmes(book,exo,migres):
                            if payload.get("confirm_retraits_migres") is not True:
                                raise ValueError("Confirmez l’avertissement lié aux retraits d’essai avant de valider.")
                            book.audit("confirmation_retraits_migres",exo,
                                       details_confirmation_retraits(migres),author)
                        retraits.update(migres)
                        confirmations.add(exo)
                avertissement = avertissement_facture(book,draft,reference)
                if avertissement:
                    avertissements.append(avertissement)
                number = book.valider(draft,self.service,reference,date_piece,author,retraits_autorises=retraits)
                numbers.append(number)
                if draft.get("immobilisations") or draft.get("extourne"):
                    entry=book.rows("ecritures")[-1]
                    if entry[1]!=number:
                        raise ValueError("Impossible d’identifier la nouvelle écriture.")
                    if draft.get("immobilisations"):
                        lines=[line for line in book.rows("lignes") if line[1]==entry[0]]
                        self.acquisitions().valider(draft,entry,lines,"epure-"+self.key)
                    if draft.get("extourne"):
                        self.acquisitions().contrepasser(draft["extourne"],entry,"epure-"+self.key)
                if source:
                    posted[source] = "validee"
                if operation:
                    reconciliation.erb = reconciliation.apres_validation(operation,book,number)
                    reconciliation.matches = reconciliation.erb["pointages"]
            except ValueError as exc:
                ref = original["reference"] or row.get("reference") or original["libelle"]
                raise ValueError(f"{ref} · {exc}") from exc
        book.save()
        removed = set(ids)
        remaining={key:value for key,value in self.drafts.items() if key not in removed}
        next_drafts = {**self.snapshot,"ecritures":remaining}
        if reconciliation:
            next_drafts["rapprochement"] = reconciliation.erb
        # Le coffre est préparé lorsque tous les contrôles du lot sont passés.
        # L’original n’est visible dans la bibliothèque qu’après la validation atomique du journal.
        for ident in receptions:
            gedon_reception.archiver(self.store,self.key,ident)
        self.store.valider_compta(self.key,payload["revision_livre"],
            {"format":"compta-plus/1","dossiers":list(files.items())},payload["revision"],next_drafts,
            revision_gestion=getattr(d,"revision",None),documents_recus=receptions,**self._liaisons())
        message = f"Écriture {numbers[0]} validée définitivement." if len(numbers)==1 else f"{len(numbers)} écritures validées définitivement."
        return {"message":message,"numeros":numbers,"avertissements":avertissements}

    @staticmethod
    def report(books, mode, selection):
        if mode in ("balance-auxiliaire","grand-livre-auxiliaire"):
            return auxiliaires(books,mode,selection)
        if mode not in ("plan-comptable","grand-livre","balance-comptable"):
            raise FileNotFoundError("Restitution comptable inconnue.")
        book=next((x for x in books if x["id"]==selection.get("dossier")),None)
        if book is None:
            return []
        if mode=="plan-comptable":
            return book["comptes"]
        exercise=next((e for e in book["exercices"] if e["nom"]==selection.get("exercice")),None)
        if exercise is None:
            return []
        start=dt.date.fromisoformat(selection.get("du") or exercise["debut"]).isoformat()
        end=dt.date.fromisoformat(selection.get("au") or exercise["fin"]).isoformat()
        if start>end or start<exercise["debut"] or end>exercise["fin"]:
            raise ValueError("Choisissez une période comprise dans l’exercice.")
        accounts={c["compte"]:c["libelle"] for c in book["comptes"]}
        parties={a["id"]:a for a in book.get("auxiliaires",[])}
        rows=[]
        totals=defaultdict(lambda:[0,0])
        opening=defaultdict(int)
        match=selection.get("compte")
        entries=sorted(book["ecritures"],key=lambda e:(e["date"],e["journal"],e["numero"],e["id"]))
        for entry in entries:
            if entry["statut"]!="validee" or entry["exercice"]!=exercise["nom"] or entry["date"]>end:
                continue
            for line in entry["lignes"]:
                compte=line["compte"]
                if match and match!=compte:
                    continue
                net=line["debit"]-line["credit"]
                if entry["date"]<start:
                    opening[compte]+=net
                    continue
                totals[compte][0]+=line["debit"]
                totals[compte][1]+=line["credit"]
                party=parties.get(line.get("tiers"),{})
                rows.append({**line,"date":entry["date"],"journal":entry["journal"],"reference":entry["reference"],
                    "ecriture_id":entry["id"],"dossier":book["id"],"numero":entry["numero"],
                    "compte_auxiliaire":party.get("compte") or line.get("tiers") or "",
                    "libelle_tiers":party.get("libelle",""),
                    "solde":opening[compte]+totals[compte][0]-totals[compte][1]})
        if mode=="grand-livre":
            return sorted(rows,key=lambda l:l["compte"])
        return [{"compte":account,"libelle":accounts.get(account,""),"initial":opening[account],
                 "debit":totals[account][0],"credit":totals[account][1],
                 "solde":opening[account]+totals[account][0]-totals[account][1]}
                for account in sorted(opening.keys()|totals.keys())]

    def lire_etat(self, mode, selection):
        revision,state = self.store.lire(self.key,"compta")
        books = journaux_existants(state or {})
        book=next((x for x in books if x["id"]==selection.get("dossier")),books[0] if books else None)
        if book:
            selection["dossier"]=book["id"]
            exercise=next((e for e in book["exercices"] if e["nom"]==selection.get("exercice")),
                          next((e for e in book["exercices"] if e["nom"]==book["courant"]),
                               book["exercices"][0] if book["exercices"] else None))
            if exercise:
                selection["exercice"]=exercise["nom"]
                selection.setdefault("du",exercise["debut"])
                selection.setdefault("au",exercise["fin"])
        aux_mode=mode in ("balance-auxiliaire","grand-livre-auxiliaire")
        result={"selection":selection,"books":[{k:b[k] for k in ("id","nom","exercices","plan_version")} for b in books],
                "rows":self.report(books,mode,selection)}
        if aux_mode:
            result["tiers_auxiliaires"] = book.get("auxiliaires",[]) if book else []
        if mode=="plan-comptable":
            result.update({"revision":revision,"modeles":[[key,data[0]] for key,data in MODELES.items()],
                           "peut_initialiser":not any(b["id"]=="epure-"+self.key for b in books)})
            result["auxiliaires"]=ouvrir_livre(dict(state["dossiers"]),book["id"]).auxiliaires() if book else []
            result["rows"].sort(key=lambda row:row["compte"])
        return result

    def etats_financiers(self, selection):
        # Lecture seule, sur les mêmes écritures validées que la balance.
        clean={k:v for k,v in selection.items() if k in ("dossier","exercice","au")}
        out=self.lire_etat("balance-comptable",clean)
        rows=out.pop("rows")
        actif,passif,charges,produits,non_classes=[],[],[],[],[]
        for row in rows:
            compte,solde=row["compte"],row["solde"]
            if not solde:
                continue
            line={"compte":compte,"libelle":row["libelle"],"montant":solde}
            classe=compte[:1]
            if classe=="6":
                charges.append(line)
            elif classe=="7":
                produits.append({**line,"montant":-solde})
            elif classe in ("2","3") or compte.startswith(("109","169","49","59")):
                # Dépréciations et amortissements réduisent l’actif, même si
                # leur solde est créditeur. Le détail reste visible.
                actif.append(line)
            elif classe=="1" or (classe in ("4","5") and solde<0):
                passif.append({**line,"montant":-solde})
            elif classe in ("4","5"):
                actif.append(line)
            else:
                non_classes.append(line)
        som=lambda values:sum(row["montant"] for row in values)
        resultat=som(produits)-som(charges)
        if resultat:
            passif.append({"compte":"","libelle":"Résultat non encore soldé","montant":resultat})
        # Les soldes 120/129 déjà comptabilisés sont dans le passif ; seuls
        # les comptes 6/7 encore ouverts contribuent au résultat ci-dessus.
        out.update(actif=actif,passif=passif,charges=charges,produits=produits,non_classes=non_classes,
                   total_actif=som(actif),total_passif=som(passif),total_charges=som(charges),
                   total_produits=som(produits),resultat=resultat,ecart=som(actif)-som(passif),
                   balance=rows)
        return out

    def revision_comptable(self, payload=None):
        d=self.service.dossier
        period=(d.settings["exercise_start"],d.settings["exercise_end"])
        exercise=":".join(period)
        rev,snapshot=self.store.lire(self.key,"compta-revision",exercise)
        current=snapshot or {}
        if payload is not None:
            if type(payload.get("revision")) is not int or payload["revision"]!=rev or payload.get("exercice")!=exercise:
                raise ValueError("Le dossier de révision a changé. Rechargez la page avant d’enregistrer.")
            rows=payload.get("cycles")
            if not isinstance(rows,dict) or set(rows)!=set(REVISION_CYCLES):
                raise ValueError("Liste de cycles de révision invalide.")
            current={}
            for ident,row in rows.items():
                if not isinstance(row,dict) or not isinstance(row.get("etat"),str) or row["etat"] not in REVISION_STATUS:
                    raise ValueError("Choisissez un état de révision valide.")
                note=row.get("note")
                if not isinstance(note,str) or len(note)>1200:
                    raise ValueError("Chaque note de révision est limitée à 1 200 caractères.")
                current[ident]={"etat":row["etat"],"note":note.strip()}
            rev=self.store.ecrire(self.key,"compta-revision",exercise,rev,current,
                                  revision_gestion=getattr(d,"revision",None))
        return {"revision":rev,"exercice":exercise,"debut":period[0],"fin":period[1],
                "etats":REVISION_STATUS,
                "cycles":[{"id":key,"libelle":label,**current.get(key,{"etat":"a-faire","note":""})}
                          for key,label in REVISION_CYCLES.items()]}

    def ajouter_copie(self, incoming):
        proposed = journaux_existants(incoming)
        if not proposed or len({b["id"] for b in proposed})!=len(proposed):
            raise ValueError("La copie doit contenir au moins un dossier comptable distinct.")
        revision, current = self.store.lire(self.key,"compta")
        files=dict((current or {}).get("dossiers",[]))
        present_ids={b["id"] for b in journaux_existants(current or {})}
        if present_ids.intersection(b["id"] for b in proposed):
            raise ValueError("Ce dossier comptable existe déjà. La copie a été refusée pour préserver les journaux.")
        registry="/compta/registry.tsv"
        addition=dict(incoming["dossiers"])
        for path,value in addition.items():
            if path==registry and path in files:
                left=base64.b64decode(files[path]).rstrip(b"\r\n")
                right=base64.b64decode(value).lstrip(b"\r\n")
                value=base64.b64encode(left+b"\n"+right).decode("ascii")
            elif path in files and files[path]!=value:
                raise ValueError("La copie contient un fichier commun différent des réglages déjà présents.")
            files[path]=value
        self.store.ecrire(self.key,"compta","",revision,{"format":"compta-plus/1","dossiers":list(files.items())})
        return {"message":f"{len(proposed)} dossier(s) comptable(s) ajouté(s)."}

    def export_drafts(self):
        buffer=io.StringIO()
        out=csv.writer(buffer,delimiter=";")
        out.writerow(["Date","Journal","Référence","Écriture","Compte","Ligne","Débit","Crédit","État"])
        def neutral(value):
            v=str(value or "")
            return "'"+v if v.lstrip().startswith(("=","+","-","@")) else v
        sources = self.propositions_gestion()
        for draft in self.drafts.values():
            e = self.actualiser_brouillon(draft,sources)
            for l in e["lignes"]:
                out.writerow([e["date"],e["journal"],neutral(e["reference"]),neutral(e["libelle"]),l["compte"],
                    neutral(l["libelle"]),f"{l['debit']/100:.2f}",f"{l['credit']/100:.2f}",
                    "À contrôler" if e.get("blocage_source") else "Brouillon"])
        return buffer.getvalue().encode("utf-8-sig")

