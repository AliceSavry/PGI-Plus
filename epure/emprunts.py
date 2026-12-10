"""Suivi des emprunts à taux fixe, sans écritures automatiques."""
from calendar import monthrange
from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
import re
from uuid import UUID, uuid4

MODULE = "compta-emprunts"
LIMITES = (
    "Échéancier indicatif à mensualités constantes, taux nominal annuel fixe "
    "divisé par douze, intérêts arrondis au centime et dernière échéance ajustée. "
    "Aucun différé, frais, assurance, taux variable ou remboursement anticipé "
    "n’est intégré. Vérifiez le tableau de la banque. Le marquage d’une échéance "
    "est un suivi manuel, distinct du rapprochement bancaire et sans écriture comptable."
)
TERMES = ("capital", "taux", "duree", "premiere_echeance")
MAX_CAPITAL = 10**12
MAX_DUREE = 600


def _texte(payload, field, label, n, required=False):
    v = payload.get(field, "")
    if not isinstance(v, str) or len(v) > n or (required and not v.strip()):
        raise ValueError(f"Vérifiez le champ « {label} » ({n} caractères au maximum).")
    return v.strip()


def _entier(payload, field, lo, hi, message):
    n = payload.get(field)
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError(message)
    return n


def _id(payload):
    value = payload.get("id")
    if not isinstance(value, str) or len(value) not in (32, 36):
        raise ValueError("Identifiant d’emprunt invalide.")
    try:
        return UUID(value).hex
    except ValueError:
        raise ValueError("Identifiant d’emprunt invalide.") from None


def _date(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"Indiquez une date valide pour {label}.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Indiquez une date valide pour {label}.") from None


def _taux(value):
    if not isinstance(value, str) or len(value) > 20 or not re.fullmatch(
            r"[0-9]{1,3}(?:[.,][0-9]{1,6})?", value.strip()):
        raise ValueError("Indiquez un taux annuel nominal entre 0 et 100 % (six décimales au plus).")
    number = Decimal(value.strip().replace(",", "."))
    if number > 100:
        raise ValueError("Indiquez un taux annuel nominal entre 0 et 100 %.")
    return format(number.normalize(), "f")


def _mois(origin, index):
    y, m = divmod(origin.year * 12 + origin.month - 1 + index, 12)
    if not 1 <= y <= 9999:
        raise ValueError("La dernière échéance dépasse la plage de dates disponible.")
    first_end = origin.day == monthrange(origin.year, origin.month)[1]
    end = monthrange(y, m + 1)[1]
    return date(y, m + 1, end if first_end else min(origin.day, end)).isoformat()


def _cents(amount):
    return int(amount.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def calendrier_emprunt(capital, taux, duree, premiere_echeance):
    """Mensualités par mois civil. Toutes les valeurs monétaires sont en centimes."""
    if type(capital) is not int or not 1 <= capital <= MAX_CAPITAL:
        raise ValueError("Le capital doit être un montant positif en centimes.")
    if type(duree) is not int or not 1 <= duree <= MAX_DUREE:
        raise ValueError("Renseignez une durée comprise entre 1 et 600 mois.")
    origin = _date(premiere_echeance, "la première échéance")
    _mois(origin, duree - 1)
    taux = _taux(taux)

    with localcontext() as ctx:
        ctx.prec = 48
        rate = Decimal(taux) / Decimal(1200)
        if rate:
            nominal = _cents(Decimal(capital) * rate /
                             (1 - (1 + rate) ** -duree))
        else:
            nominal = _cents(Decimal(capital) / duree)
        remaining = capital
        rows = []
        for i in range(duree):
            interest = _cents(Decimal(remaining) * rate)
            # Avec des montants minuscules ou une durée très longue, le
            # centime peut changer l'échéance effective. Ne sur-amortissez
            # jamais ; la dernière ligne absorbe le reliquat de capital.
            principal = (remaining if i == duree - 1 else
                         min(remaining, max(0, nominal - interest)))
            remaining -= principal
            rows.append({"numero":i + 1, "date":_mois(origin, i),
                         "echeance":principal + interest, "capital":principal,
                         "interets":interest, "reste":remaining})
    return nominal, rows


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _present(fiche):
    nominal, rows = calendrier_emprunt(*(fiche[k] for k in TERMES))
    marks = fiche.get("reglements", {})
    for row in rows:
        row["regle_le"] = marks.get(str(row["numero"]), "")
    pris = [r for r in rows if r["regle_le"]]
    return {**{k:v for k,v in fiche.items() if k != "reglements"},
            "mensualite_indicative":nominal,
            "echeancier":rows,
            "capital_suivi_regle":sum(r["capital"] for r in pris),
            "capital_restant_suivi":fiche["capital"] - sum(r["capital"] for r in pris),
            "total_interets":sum(r["interets"] for r in rows),
            "total_echeances":sum(r["echeance"] for r in rows)}


class Emprunts:
    def __init__(self, store, key, service):
        self.store, self.key, self.service = store, key, service

    def _lire(self):
        rev, data = self.store.lire(self.key, MODULE)
        return rev, data or {"fiches":{}}

    def _rapport(self, revision, data):
        values = sorted(data["fiches"].values(),
                        key=lambda r:(r["archive"], r["libelle"].casefold(), r["id"]))
        return {"revision":revision, "emprunts":[_present(f) for f in values],
                "limites":LIMITES}

    def lire(self):
        return self._rapport(*self._lire())

    @staticmethod
    def _trace(fiche, action, **data):
        fiche.setdefault("historique", []).append({"date":_stamp(), "action":action, **data})

    def modifier(self, operation, payload):
        if not isinstance(payload, dict):
            raise ValueError("Action d’emprunt invalide.")
        revision, data = self._lire()
        if type(payload.get("revision")) is not int or payload["revision"] != revision:
            raise ValueError("Le suivi des emprunts a changé. Rechargez la page.")
        data = deepcopy(data)
        fiches = data["fiches"]

        if operation == "enregistrer-emprunt":
            ident = _id(payload) if payload.get("id") not in (None, "") else uuid4().hex
            existing = fiches.get(ident)
            if (payload.get("id") not in (None, "") and existing is None):
                raise ValueError("Emprunt introuvable.")
            if existing and existing["archive"]:
                raise ValueError("Réactivez cet emprunt avant de modifier sa fiche.")
            if not existing and len(fiches) >= 150:
                raise ValueError("Ce dossier a atteint la limite de 150 fiches d’emprunt.")
            fields = {
                "libelle":_texte(payload, "libelle", "Intitulé", 180, True),
                "preteur":_texte(payload, "preteur", "Prêteur", 180),
                "reference":_texte(payload, "reference", "Référence", 180),
                "capital":_entier(payload, "capital", 1, MAX_CAPITAL, "Renseignez un capital positif en centimes."),
                "taux":_taux(payload.get("taux")),
                "duree":_entier(payload, "duree", 1, MAX_DUREE, "Renseignez une durée comprise entre 1 et 600 mois."),
                "premiere_echeance":_date(payload.get("premiere_echeance"), "la première échéance").isoformat(),
                "notes":_texte(payload, "notes", "Notes", 2000),
            }
            _mois(date.fromisoformat(fields["premiere_echeance"]), fields["duree"] - 1)
            changed = existing and any(existing[k] != fields[k] for k in TERMES)
            if changed and existing.get("reglements"):
                raise ValueError("Annulez d’abord les marques de règlement avant de modifier les conditions de l’échéancier.")
            record = {**(existing or {"id":ident, "archive":False, "reglements":{}, "historique":[]}), **fields}
            if not existing:
                self._trace(record, "creation")
            elif changed:
                self._trace(record, "conditions-modifiees", avant={k:existing[k] for k in TERMES})
            fiches[ident] = record
            message = "Emprunt enregistré. Aucune écriture n’a été créée."
        elif operation in ("archiver-emprunt","reactiver-emprunt",
                           "pointer-echeance-emprunt","depointer-echeance-emprunt"):
            fiche = fiches.get(_id(payload))
            if fiche is None:
                raise ValueError("Emprunt introuvable.")
            if operation in ("archiver-emprunt","reactiver-emprunt"):
                next_archive = operation == "archiver-emprunt"
                if fiche["archive"] == next_archive:
                    raise ValueError("Cette fiche possède déjà cet état. Rechargez la page.")
                fiche["archive"] = next_archive
                self._trace(fiche, "archive" if next_archive else "reactivation")
                message = "Emprunt archivé." if next_archive else "Emprunt réactivé."
            else:
                if fiche["archive"]:
                    raise ValueError("Réactivez cet emprunt avant de modifier ses échéances.")
                index = _entier(payload, "numero", 1, fiche["duree"], "Échéance introuvable.")
                row = calendrier_emprunt(*(fiche[k] for k in TERMES))[1][index - 1]
                if not row["echeance"]:
                    raise ValueError("Cette échéance ne comporte aucun montant à régler.")
                marks = fiche["reglements"]
                if operation == "pointer-echeance-emprunt":
                    if str(index) in marks:
                        raise ValueError("Cette échéance est déjà marquée comme réglée.")
                    when = _date(payload.get("regle_le"), "le règlement").isoformat()
                    marks[str(index)] = when
                    self._trace(fiche, "reglement-note", numero=index, regle_le=when,
                                echeance=row["echeance"], capital=row["capital"], interets=row["interets"])
                    message = "Échéance marquée comme réglée. Aucun mouvement bancaire créé."
                else:
                    if str(index) not in marks:
                        raise ValueError("Cette échéance n’est pas marquée comme réglée.")
                    when = marks.pop(str(index))
                    self._trace(fiche, "reglement-annule", numero=index, regle_le=when,
                                echeance=row["echeance"], capital=row["capital"], interets=row["interets"])
                    message = "Marque de règlement retirée."
        else:
            raise ValueError("Action d’emprunt inconnue.")

        # BaseCommune compare la révision atomiquement et limite cette écriture
        # au seul module, sans toucher à la comptabilité ni à la Gestion.
        rev = self.store.ecrire(self.key, MODULE, "", revision, data)
        return {"message":message, **self._rapport(rev, data)}
