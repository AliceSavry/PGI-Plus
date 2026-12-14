"""Identité, exercice courant et calendrier du dossier commun."""
import base64
import copy
import datetime as dt
import unicodedata
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

import declarations_compta
import doc_design
import model
import webapp
from livre_comptable import REGISTRE, decode, encode, ouvrir_livre, tsv
from metier import texte


def date_iso(payload, field, error):
    try:
        return dt.date.fromisoformat(payload.get(field, "")).isoformat()
    except (ValueError, TypeError):
        raise ValueError(error) from None


def nom_utilisateur(value):
    if not isinstance(value,str):
        raise ValueError("Saisissez un nom d’utilisateur.")
    value=unicodedata.normalize("NFC",value.strip())
    if not value or len(value)>180 or any(unicodedata.category(c) in ("Cc","Cs") for c in value):
        raise ValueError("Saisissez un nom sans caractère de contrôle, de 180 caractères maximum.")
    return value


def profils_utilisateurs(settings):
    default=settings.get("utilisateur_dossier","")
    roster=settings.get("utilisateurs_dossier")
    # L’ancien utilisateur unique reste le défaut sans migration destructive.
    if not isinstance(roster,list):
        return ([default] if default else []),default
    return roster,default if default in roster else ""


IDENTIFIANTS_REELS = ("siren", "siret", "vat_number", "rcs", "iban", "bic", "nda", "nova")
DONNEES_GESTION = ("partners", "items", "documents", "commitments", "settlements",
                   "remittances", "stock_movements", "inventories", "planning_slots",
                   "equipments", "analytical_sections", "quality_docs")


class Parametres:
    def __init__(self, dossier, store, key):
        self.dossier, self.store, self.key = dossier, store, key
        self.book_id = "epure-" + key

    def livre(self, files):
        if f"/compta/dossiers/{self.book_id}/dossier.db" in files:
            return ouvrir_livre(files,self.book_id)
        return None

    def enseignement(self, book):
        """Une vraie comptabilité ne devient pas un exercice par erreur de clic."""
        d = self.dossier
        actif = model.education_enabled(d)
        # Compta Plus peut déjà avoir identifié cet exercice comme pédagogique
        # lors d’une reprise d’un dossier de l’ancienne version.
        livre_education = bool(book and book.table("dossier").get("type", ["", ""])[1] == "education")
        # Ne jamais défiligraner les documents d’un dossier de formation : le
        # filigrane de l’export est calculé à partir du mode actuel du dossier.
        rempli = (any(d.data.get(c) for c in DONNEES_GESTION)
                  or any(d.company.get(c) for c in IDENTIFIANTS_REELS)
                  or bool(book)
                  or bool(self.store.lire(self.key,"compta-brouillard")[0]))
        modifiable = not rempli or (not actif and livre_education)
        if modifiable:
            raison = ""
        elif actif:
            raison = "Ce dossier contient déjà des données. Le mode reste actif pour conserver le filigrane des pièces de formation. Créez un dossier séparé pour le travail réel."
        else:
            raison = "Ce dossier est déjà utilisé. Pour ne pas relâcher ses contrôles, créez un dossier de formation séparé depuis l’accueil."
        return {"actif":actif,"modifiable":modifiable,"raison":raison}

    def lire(self):
        d = self.dossier
        _, state = self.store.lire(self.key,"compta")
        book = self.livre(dict((state or {}).get("dossiers", [])))
        users,default=profils_utilisateurs(d.settings)
        return {
            "company":webapp.api_bootstrap(d)["company"],
            "enseignement":self.enseignement(book),
            "tva_ventes":model.sale_vat_default(d),
            "regimes_tva_ventes":model.VAT_SALES_DEFAULTS,
            "logo":bool(d.company.get("logo_data") or d.company.get("logo_path")),
            "exercise":{"start":d.settings["exercise_start"],"end":d.settings["exercise_end"]},
            "exercises":book.rows("exercices") if book else [],
            "declarations":sorted(d.settings.get("declarations", {}).values(),key=lambda row:row["date"]),
            "utilisateur":default,"utilisateurs":users,"revision":d.revision,
            "noms_projet":self.store.noms_equipe(self.key),
        }

    def logo(self):
        company = self.dossier.company
        stored = company.get("logo_data")
        if stored:
            return base64.b64decode(stored["content"]), stored["type"]
        path = company.get("logo_path")
        if path and Path(path).suffix.lower() in (".png",".jpg",".jpeg") and Path(path).is_file():
            return Path(path).read_bytes(), "image/png" if Path(path).suffix.lower() == ".png" else "image/jpeg"
        raise FileNotFoundError("Logo indisponible.")

    def enregistrer(self, operation, payload):
        d = self.dossier
        before, autosave = d.data, d.autosave
        d.data, d.autosave = copy.deepcopy(before), False
        try:
            version, state = self.store.lire(self.key,"compta")
            files = dict((state or {}).get("dossiers",[]))
            book = self.livre(files) if operation in ("identite","exercice") else None
            if operation == "identite":
                texte(payload,"name")
                _, error = webapp.api_save_company(d,payload)
                if error:
                    raise ValueError(error)
                if book:
                    for field,value in (("nom",d.company["name"]+" · Compta Plus"),
                                        ("siren",d.company["siren"]),("siret",d.company["siret"]),
                                        ("forme",d.company.get("legal_form",""))):
                        book.set_meta(field,value)
                message = "Identité du dossier enregistrée."
            elif operation == "logo":
                self.enregistrer_logo(payload)
                message = "Logo du dossier mis à jour."
            elif operation == "enseignement":
                if type(payload.get("revision")) is not int or payload["revision"] != d.revision:
                    raise ValueError("Les paramètres ont changé. Rouvrez l’écran avant d’enregistrer.")
                actif = payload.get("actif")
                if type(actif) is not bool:
                    raise ValueError("Choisissez explicitement l’état du mode Enseignement.")
                mode = self.enseignement(self.livre(files))
                if actif == mode["actif"]:
                    return {"message":"Le mode Enseignement est inchangé."}
                if not mode["modifiable"]:
                    raise ValueError(mode["raison"])
                if actif and texte(payload,"confirmation",required=False).strip().upper() != "ENSEIGNEMENT":
                    raise ValueError("Tapez ENSEIGNEMENT pour confirmer l’usage de données fictives.")
                d.settings.setdefault("education", {})["enabled"] = actif
                d.log("Mode Enseignement", "Activé · dossier de formation" if actif else "Désactivé · contrôles standard")
                message = ("Mode Enseignement activé pour ce dossier." if actif else
                           "Mode Enseignement désactivé : contrôles standard rétablis.")
            elif operation == "exercice":
                self.enregistrer_exercice(payload,book)
                message = "Dates de l’exercice enregistrées."
            elif operation == "declarations-compta":
                if type(payload.get("revision")) is not int or payload["revision"]!=d.revision:
                    raise ValueError("Les paramètres ont changé. Actualisez avant d’enregistrer.")
                d.settings["compta_declarations"]=declarations_compta.utilisateur_configuration(payload)
                d.log("Rubriques déclaratives mises à jour")
                message = "Paramètres déclaratifs enregistrés."
            elif operation == "declaration":
                if "revision" in payload and (type(payload["revision"]) is not int or payload["revision"]!=d.revision):
                    raise ValueError("Le calendrier déclaratif a changé. Actualisez avant d’enregistrer.")
                self.enregistrer_declaration(payload)
                message = "Calendrier déclaratif mis à jour."
            elif operation == "tva-ventes":
                if type(payload.get("revision")) is not int or payload["revision"] != d.revision:
                    raise ValueError("Les paramètres ont changé. Rouvrez l’écran avant d’enregistrer.")
                regime = texte(payload,"regime")
                if regime not in model.VAT_SALES_DEFAULTS:
                    raise ValueError("Choisissez un régime de TVA applicable aux ventes.")
                d.settings.setdefault("vat", {})["sale_regime_default"] = regime
                d.log("Régime TVA par défaut des ventes",regime)
                message = "Régime des nouvelles ventes enregistré. Les pièces existantes sont inchangées."
            elif operation == "utilisateurs":
                if type(payload.get("revision")) is not int or payload["revision"]!=d.revision:
                    raise ValueError("Les paramètres du dossier ont changé. Rouvrez l’écran avant d’enregistrer la liste.")
                raw=payload.get("noms")
                if not isinstance(raw,list) or len(raw)>40:
                    raise ValueError("Renseignez au maximum 40 noms.")
                names=[nom_utilisateur(n) for n in raw]
                if len({n.casefold() for n in names})!=len(names):
                    raise ValueError("Chaque utilisateur ne doit figurer qu’une seule fois dans la liste.")
                default=texte(payload,"defaut",required=False)
                if default:
                    default=nom_utilisateur(default)
                    if default not in names:
                        raise ValueError("Le nom par défaut doit figurer dans cette liste.")
                d.settings.update(utilisateur_dossier=default,utilisateurs_dossier=names)
                d.log("Liste des utilisateurs du dossier modifiée",f"{len(names)} utilisateur(s)")
                message = "Utilisateurs du dossier enregistrés."
            elif operation == "utilisateur":
                name=nom_utilisateur(texte(payload,"name"))
                if isinstance(d.settings.get("utilisateurs_dossier"),list):
                    roster=profils_utilisateurs(d.settings)[0]
                    name=next((v for v in roster if v.casefold()==name.casefold()),name)
                    if name not in roster:
                        if len(roster)>=40:
                            raise ValueError("Renseignez au maximum 40 noms.")
                        roster.append(name)
                d.settings["utilisateur_dossier"] = name
                d.log("Utilisateur du dossier modifié")
                message = "Utilisateur du dossier enregistré."
            else:
                raise FileNotFoundError("Paramètre du dossier inconnu.")
            if book:
                book.save()
                self.synchroniser_registre(book,files)
                self.store.ecrire(self.key,"compta","",version,{**state,"dossiers":list(files.items())},
                                  gestion=(d.revision,d.data))
                d.revision += 1
            else:
                d.revision = self.store.ecrire(self.key,"gestion","",d.revision,d.data)
            return {"message":message}
        except BaseException:
            d.data = before
            raise
        finally:
            d.autosave = autosave

    def enregistrer_logo(self, payload):
        company = self.dossier.company
        if payload.get("remove") is True:
            company.pop("logo_data",None)
            company["logo_path"] = ""
        else:
            content = payload.get("content", "")
            try:
                data = base64.b64decode(content,validate=True)
            except (ValueError,TypeError):
                raise ValueError("Le fichier du logo est illisible.") from None
            if not 0 < len(data) <= 1_500_000 or not doc_design.logo_from_bytes(data):
                raise ValueError("Choisissez un logo PNG ou JPEG de 1,5 Mo maximum.")
            company["logo_data"] = {"content":content,"type":"image/png" if data.startswith(b"\x89PNG") else "image/jpeg"}
        self.dossier.log("Logo du dossier modifié")

    def enregistrer_exercice(self, payload, book):
        start = date_iso(payload,"start","Renseignez le début de l’exercice.")
        end = date_iso(payload,"end","Renseignez la fin de l’exercice.")
        if start > end:
            raise ValueError("La fin de l’exercice doit suivre son début.")
        if book:
            meta, rows = book.table("dossier"), book.indexed("exercices")
            current = meta.get("exercice_courant",["",""])[1]
            exact = next((row for _,row in rows if row[1:3]==[start,end]),None)
            overlaps = [(i,row) for i,row in rows if row[1]<=end and start<=row[2]]
            if exact:
                if exact[3] != "ouvert":
                    raise ValueError("Cet exercice est clôturé.")
                exercise = exact[0]
            elif len(overlaps) == 1 and overlaps[0][1][0] == current and overlaps[0][1][3] == "ouvert":
                index,row = overlaps[0]
                exercise = row[0]
                if any(entry[3]==exercise and not start<=entry[6]<=end for entry in book.rows("ecritures")):
                    raise ValueError("La nouvelle période exclut des écritures de cet exercice.")
                book.lines[index] = tsv([(exercise,start,end,row[3],*row[4:])])
            elif overlaps:
                raise ValueError("Ces dates chevauchent un autre exercice comptable.")
            else:
                exercise = start[:4] if start[:4]==end[:4] else f"{start[:4]}-{end[:4]}"
                if exercise in {row[0] for _,row in rows}:
                    exercise = f"{start}/{end}"
                book.insert("exercices",[(exercise,start,end,"ouvert")])
            book.set_meta("exercice_courant",exercise)
            book.audit("parametrage_exercice",exercise,f"{start} → {end}","Paramètres du dossier")
        self.dossier.settings.update(exercise_start=start,exercise_end=end)
        self.dossier.log("Exercice courant modifié",f"{start} → {end}")

    def synchroniser_registre(self, book, files):
        meta = book.table("dossier")
        exercise = meta["exercice_courant"][1]
        period = book.table("exercices")[exercise]
        updated = tsv([(self.book_id,meta["nom"][1],meta["type"][1],exercise,period[2],period[3])])
        raw = decode(files[REGISTRE]).splitlines(keepends=True) if REGISTRE in files else []
        index = next((i for i,row in enumerate(raw) if unquote(row.split("\t",1)[0])==self.book_id),None)
        if index is None:
            if raw and not raw[-1].endswith("\n"):
                raw[-1] += "\n"
            raw.append(updated)
        else:
            raw[index] = updated
        files[REGISTRE] = encode("".join(raw))

    def enregistrer_declaration(self, payload):
        items = self.dossier.settings.setdefault("declarations",{})
        key = payload.get("id")
        if key and key not in items:
            raise FileNotFoundError("Date déclarative introuvable.")
        if payload.get("remove") is True:
            if not key:
                raise ValueError("Choisissez une date déclarative.")
            self.dossier.log("Date déclarative retirée",items.pop(key)["label"],key)
            return
        former=items.get(key,{})
        nature=payload.get("nature",former.get("nature","")) or ""
        if not isinstance(nature,str) or nature and nature not in declarations_compta.RUBRIQUES:
            raise ValueError("Choisissez une rubrique de déclaration valide.")
        preuve=texte({"preuve":payload.get("preuve",former.get("preuve",""))},"preuve",required=False)
        key = key or uuid4().hex
        items[key] = {"id":key,"nature":nature,"preuve":preuve,"label":texte(payload,"label"),"period":texte(payload,"period",required=False),
                      "date":date_iso(payload,"date","Renseignez une date de déclaration."),
                      "done":payload.get("done") is True}
        self.dossier.log("Date déclarative enregistrée",items[key]["label"],key)
