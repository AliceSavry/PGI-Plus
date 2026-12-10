"""Registre de suivi des immobilisations, sans modification du journal."""

import calendar
import datetime as dt
import re
from uuid import uuid4

MODULE = "compta-immobilisations"
_UN_JOUR = dt.timedelta(days=1)
_COMPTE = re.compile(r"[0-9][0-9A-Z]{2,14}")
_IDENTIFIANT = re.compile(r"[A-Za-z0-9_.-]{1,80}")
_NB_FICHES_MAX = 500


def _date(value, label):
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError(f"{label} : renseignez une date valide.")
    try:
        day = dt.date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{label} : renseignez une date valide.") from None
    if not 1900 <= day.year <= 2199:
        raise ValueError(f"{label} : la date doit être comprise entre 1900 et 2199.")
    return day


def _texte(value, label, maximum, *, obligatoire=False):
    if not isinstance(value, str):
        raise ValueError(f"{label} : renseignez du texte.")
    value = value.strip()
    if len(value) > maximum or (obligatoire and not value) or "\x00" in value:
        raise ValueError(f"{label} : renseignez au plus {maximum} caractères"
                         + (" (obligatoire)." if obligatoire else "."))
    return value


def _entier(value, label, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label} : valeur entière hors limites.")
    return value


def _compte(value, label):
    value = _texte(value, label, 15).upper()
    if value and not _COMPTE.fullmatch(value):
        raise ValueError(f"{label} : saisissez un numéro de compte valide.")
    return value


def _ajouter_mois(day, months):
    annee, mois = divmod(day.year * 12 + day.month - 1 + months, 12)
    return dt.date(annee, mois + 1, min(day.day, calendar.monthrange(annee, mois + 1)[1]))


def _borne_annuelle(year, fin_exercice):
    month = fin_exercice.month
    return dt.date(year, month, min(fin_exercice.day, calendar.monthrange(year, month)[1])) + _UN_JOUR


def _cumul(cutoff, start, stop, base):
    """Cumul au jour limite *exclu*, arrondi au centime à mi-chemin supérieur."""
    total_days = (stop - start).days
    days = max(0, min((cutoff - start).days, total_days))
    numerator = base * days
    return (2 * numerator + total_days) // (2 * total_days)


def calculer_plan(fiche, debut_exercice, fin_exercice):
    """Linéaire par jours calendaires de la mise en service à l'anniversaire exclu.

    L'exercice courant garde exactement ses bornes. Hors exercice courant,
    le plan anticipe la même date de clôture annuelle, sans la présenter
    comme une clôture comptabilisée. Les dotations dérivent des cumuls
    arrondis ; la somme est donc égale à la base amortissable, au centime.
    """
    acq = dt.date.fromisoformat(fiche["date_acquisition"])
    if fiche.get("non_amortissable"):
        cout = fiche["cout_centimes"]
        return {"base_centimes":0,"dotation_exercice_centimes":0,"cumul_fin_exercice_centimes":0,
                "vnc_fin_exercice_centimes":cout if acq <= fin_exercice else 0,
                "date_fin_amortissement":"","plan":[]}
    start = dt.date.fromisoformat(fiche["date_service"])
    stop = _ajouter_mois(start, fiche["duree_mois"])
    cout = fiche["cout_centimes"]
    base = cout - fiche["residuel_centimes"]
    after_exercise = fin_exercice + _UN_JOUR
    fiscal = {debut_exercice, after_exercise}
    for year in range(start.year - 1, stop.year + 2):
        boundary = _borne_annuelle(year, fin_exercice)
        if boundary <= debut_exercice or boundary >= after_exercise:
            fiscal.add(boundary)
    cuts = sorted(fiscal | {start, stop})
    plan = []
    for left, right in zip(cuts, cuts[1:]):
        if left < start or right > stop:
            continue
        cumulative = _cumul(right, start, stop, base)
        plan.append({
            "debut": left.isoformat(),
            "fin": (right - _UN_JOUR).isoformat(),
            "dotation_centimes": cumulative - _cumul(left, start, stop, base),
            "cumul_centimes": cumulative,
            "vnc_centimes": cout - cumulative,
        })
    cumul_fin = _cumul(after_exercise, start, stop, base)
    return {
        "base_centimes": base,
        "dotation_exercice_centimes": cumul_fin - _cumul(debut_exercice, start, stop, base),
        "cumul_fin_exercice_centimes": cumul_fin,
        "vnc_fin_exercice_centimes": cout - cumul_fin if acq <= fin_exercice else 0,
        "date_fin_amortissement": (stop - _UN_JOUR).isoformat(),
        "plan": plan,
    }


class Immobilisations:
    def __init__(self, store, key, service):
        self.store, self.key, self.service = store, key, service

    def _exercice(self):
        settings = self.service.dossier.settings
        debut = _date(settings.get("exercise_start"), "Début de l’exercice")
        fin = _date(settings.get("exercise_end"), "Fin de l’exercice")
        if fin < debut:
            raise ValueError("Vérifiez les dates de l’exercice courant.")
        return debut, fin

    def _affichage(self, revision, fiches, exercice):
        debut, fin = exercice
        rows = []
        for record in fiches.values():
            row = {**record, **calculer_plan(record, debut, fin)}
            source_id = record.get("source_piece_id")
            if source_id:
                doc = self.service.dossier.doc(source_id)
                row["source_piece"] = ({
                    "id": source_id,
                    "numero": doc.get("number", ""),
                } if doc else {"id": source_id, "introuvable": True})
            rows.append(row)
        rows.sort(key=lambda r: (r["archivee"], r["libelle"].casefold(), r["id"]))
        return {
            "revision": revision,
            "exercice": {"debut": debut.isoformat(), "fin": fin.isoformat()},
            "fiches": rows,
            "limites": [
                "Plan linéaire prévisionnel, sans écriture comptable automatique.",
                "Le prorata est calculé en jours calendaires, depuis la mise en service. Les périodes hors exercice courant utilisent sa date de clôture comme repère.",
                "Archiver une fiche ne constate pas une sortie comptable et ne change pas son plan.",
            ],
        }

    def lire(self, params=None):
        revision, data = self.store.lire(self.key, MODULE)
        return self._affichage(revision, (data or {}).get("fiches", {}), self._exercice())

    def preparer_fiche(self,ident,payload,existing,now):
        content = {**(existing or {}), **payload}
        libelle = _texte(content.get("libelle"), "Désignation", 180, obligatoire=True)
        acq = _date(content.get("date_acquisition"), "Date d’acquisition")
        non_amortissable = content.get("non_amortissable",False)
        if type(non_amortissable) is not bool:
            raise ValueError("Choisissez un mode d’amortissement.")
        raw_service=content.get("date_service","")
        service = _date(raw_service,"Date de mise en service") if raw_service or not non_amortissable else None
        if service and service < acq:
            raise ValueError("La mise en service ne peut pas précéder l’acquisition.")
        cout = _entier(content.get("cout_centimes"), "Coût d’entrée, en centimes", 1, 10**14)
        residuel = 0 if non_amortissable else _entier(content.get("residuel_centimes", 0), "Valeur résiduelle, en centimes", 0, cout)
        duree = 0 if non_amortissable else _entier(content.get("duree_mois"), "Durée, en mois", 1, 600)
        source_id = _texte(content.get("source_piece_id", ""), "Pièce d’achat liée", 80)
        if source_id:
            doc = self.service.dossier.doc(source_id)
            if (not doc or doc.get("flow") != "purchase") and source_id != (existing or {}).get("source_piece_id"):
                raise ValueError("Sélectionnez une pièce d’achat de ce dossier.")
        result = {
            "id": ident,
            "libelle": libelle,
            "reference": _texte(content.get("reference", ""), "Référence", 120),
            "date_acquisition": acq.isoformat(),
            "date_service": service.isoformat() if service else "",
            "cout_centimes": cout,
            "residuel_centimes": residuel,
            "duree_mois": duree,
            "non_amortissable":non_amortissable,
            "compte_immobilisation": _compte(content.get("compte_immobilisation", ""), "Compte d’immobilisation"),
            "compte_amortissement": "" if non_amortissable else _compte(content.get("compte_amortissement", ""), "Compte d’amortissement"),
            "compte_dotation": "" if non_amortissable else _compte(content.get("compte_dotation", ""), "Compte de dotation"),
            "source_piece_id": source_id,
            "notes": _texte(content.get("notes", ""), "Notes", 1200),
            "archivee": False,
            "cree_le": (existing or {}).get("cree_le", now),
            "modifie_le": now,
        }
        if existing and existing.get("ecriture_liee"):
            link=existing["ecriture_liee"]
            if link.get("statut") in ("brouillard","validee") and not payload.get("_depuis_ecriture"):
                if any(result.get(field)!=existing.get(field) for field in ("cout_centimes","compte_immobilisation","source_piece_id")):
                    raise ValueError("Le coût, le compte et la pièce liés sont déterminés par l’écriture d’acquisition.")
            result["ecriture_liee"]=link
        return result

    def modifier(self, operation, payload):
        if not isinstance(payload, dict) or type(payload.get("revision")) is not int:
            raise ValueError("Rechargez le registre avant d’enregistrer.")
        revision, data = self.store.lire(self.key, MODULE)
        if revision != payload["revision"]:
            raise ValueError("Le registre a changé. Rechargez-le avant d’enregistrer.")
        fiches = dict((data or {}).get("fiches", {}))
        ident = payload.get("id", "")
        if not isinstance(ident, str) or (ident and not _IDENTIFIANT.fullmatch(ident)):
            raise ValueError("Identifiant de la fiche invalide.")
        existing = fiches.get(ident) if ident else None
        if ident and existing is None:
            raise ValueError("Cette immobilisation est introuvable dans ce dossier.")
        exercice = self._exercice()
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        if operation in ("archiver", "restaurer"):
            if existing is None:
                raise ValueError("Sélectionnez une immobilisation.")
            archivee = operation == "archiver"
            if existing.get("ecriture_liee",{}).get("statut")=="brouillard":
                raise ValueError("Retirez la ligne ou modifiez le choix dans le brouillard pour détacher une fiche en préparation.")
            if existing["archivee"] == archivee:
                raise ValueError("L’état de cette fiche a déjà changé. Rechargez le registre.")
            fiche = {**existing, "archivee": archivee, "modifie_le": now}
            message = "Immobilisation archivée." if archivee else "Immobilisation restaurée."
        elif operation == "enregistrer":
            if existing and existing["archivee"]:
                raise ValueError("Restaurez la fiche avant de la modifier.")
            if not existing and len(fiches) >= _NB_FICHES_MAX:
                raise ValueError("Le registre a atteint sa limite de 500 fiches.")
            ident = ident or uuid4().hex
            fiche = self.preparer_fiche(ident,{k:v for k,v in payload.items() if not k.startswith("_")},existing,now)
            message = "Immobilisation enregistrée."
        else:
            raise ValueError("Action d’immobilisation inconnue.")
        fiches[ident] = fiche
        # Calculer avant d’enregistrer pour ne jamais persister de fiche illisible.
        affiche = self._affichage(revision, fiches, exercice)
        affiche["revision"] = self.store.ecrire(
            self.key, MODULE, "", revision, {"fiches": fiches},
            revision_gestion=getattr(self.service.dossier, "revision", None),
        )
        return {**affiche, "message": message, "id": ident}
