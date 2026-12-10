"""Suivi des cotisations saisi manuellement. Aucun taux, dépôt ou règlement automatique."""
from datetime import date, datetime, timezone
from uuid import uuid4

from base_commune import Conflit
from metier import texte


MODULE = "compta-cotisations"
AIDE = {
    "micro": {
        "libelle": "Micro-entrepreneur",
        "etapes": [
            "Vérifiez votre périodicité et l’échéance dans votre espace Autoentrepreneur Urssaf.",
            "Rapprochez le chiffre d’affaires HT encaissé de la période avec votre livre des recettes. Ventilez les activités selon les rubriques du portail.",
            "Saisissez et vérifiez la déclaration dans le portail officiel, y compris si le chiffre d’affaires est nul. Conservez le justificatif et reportez le montant appelé.",
        ],
        "lien": "https://entreprendre.service-public.gouv.fr/vosdroits/R19133",
    },
    "ei-reel": {
        "libelle": "Travailleur indépendant au réel",
        "etapes": [
            "Identifiez les revenus professionnels et les éléments du volet social selon la notice correspondant à votre situation.",
            "Rapprochez la préparation avec la déclaration fiscale et sociale, puis vérifiez l’échéancier Urssaf et sa régularisation.",
            "Conservez l’avis ou l’échéancier ; comparez les appels et les règlements sur le même périmètre.",
        ],
        "lien": "https://www.urssaf.fr/accueil/independant/declarer-vos-revenus/declaration-revenus-independants.html",
    },
    "employeur": {
        "libelle": "Employeur — suivi DSN",
        "etapes": [
            "Pour la période, réunissez le récapitulatif de paie, les bases et les cotisations par organisme.",
            "Vérifiez la DSN produite par l’outil de paie ou votre prestataire, puis les retours du dépôt sur le portail.",
            "Rapprochez les cotisations appelées et réglées pour le même organisme et la même période.",
        ],
        "lien": "https://www.net-entreprises.fr/declaration/dsn-info/",
    },
    "autre": {
        "libelle": "Autre régime / à confirmer",
        "etapes": [
            "Vérifiez l’organisme, le régime et la période avant de déterminer les données à déclarer.",
            "Rassemblez les bases, justificatifs et relevés nécessaires. Faites préciser les rubriques et échéances applicables par l’organisme ou votre comptable.",
        ],
        "lien": "https://www.urssaf.fr/",
    },
}
LIMITES = [
    "Suivi manuel : ni taux calculé, ni écriture, ni paiement, ni déclaration envoyée.",
    "Une valeur vide reste inconnue ; un zéro doit être renseigné explicitement.",
    "Les écarts ne comparent que les chiffres saisis. Suivez les crédits, remboursements et régularisations sur une ligne ou un justificatif distinct.",
]


def _date(payload, champ, label, required=False):
    raw = payload.get(champ)
    if raw in (None, "") and not required:
        return ""
    if not isinstance(raw, str):
        raise ValueError(f"{label} : renseignez une date.")
    try:
        valeur = date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"{label} : renseignez une date valide.") from exc
    if valeur.isoformat() != raw:
        raise ValueError(f"{label} : renseignez une date valide.")
    return raw


def _montant(payload, champ, label, signed=False):
    raw = payload.get(champ)
    if raw is None or raw == "":
        return None
    if type(raw) is not int or abs(raw) > 10**14 or (raw < 0 and not signed):
        choix = "signé" if signed else "positif ou nul"
        raise ValueError(f"{label} : renseignez un entier en centimes, {choix}.")
    return raw


def _compare(valeur, reference):
    return None if valeur is None or reference is None else valeur - reference


def _renseigner(row, aujourd_hui):
    result = dict(row)
    result["ecart_base"] = _compare(row["base_declaree"], row["base_attendue"])
    result["solde"] = _compare(row["appele"], row["paye"])
    result["controle"] = (
        "ecart" if result["ecart_base"] or result["solde"]
        else "concordant" if result["ecart_base"] == result["solde"] == 0
        else "a-completer"
    )
    result["retard"] = bool(not row["archive"] and row["echeance"] and
                            row["echeance"] < aujourd_hui and not row["declare_le"])
    if row["archive"]:
        result["statut"] = "Archivée"
    elif result["retard"]:
        result["statut"] = "Dépôt à vérifier"
    elif not row["declare_le"]:
        result["statut"] = "Dépôt non renseigné"
    elif result["controle"] == "ecart":
        result["statut"] = "Déclaration renseignée · écart"
    else:
        result["statut"] = "Déclaration renseignée"
    return result


class Cotisations:
    def __init__(self, store, key, service):
        self.store, self.key, self.service = store, key, service

    def _vue(self, revision, state):
        aujourd_hui = date.today().isoformat()
        rows = sorted(state.get("periodes", {}).values(),
                      key=lambda row: (row["debut"], row["fin"], row["libelle"]), reverse=True)
        return {
            "revision": revision,
            "periodes": [_renseigner(row, aujourd_hui) for row in rows],
            "aide": AIDE,
            "limites": LIMITES,
        }

    def lire(self):
        revision, state = self.store.lire(self.key, MODULE)
        return self._vue(revision, state or {})

    @staticmethod
    def _fiche(payload, ident, ancienne):
        regime = payload.get("regime")
        if not isinstance(regime, str) or regime not in AIDE:
            raise ValueError("Choisissez le régime applicable ou « Autre régime / à confirmer ».")
        debut = _date(payload, "debut", "Début de période", True)
        fin = _date(payload, "fin", "Fin de période", True)
        if fin < debut:
            raise ValueError("La fin de période doit être égale ou postérieure au début.")
        declare_le = _date(payload, "declare_le", "Date de déclaration")
        if declare_le and declare_le > date.today().isoformat():
            raise ValueError("La date de déclaration ne peut pas être future.")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return {
            "id": ident,
            "libelle": texte(payload, "libelle", maximum=160),
            "regime": regime,
            "debut": debut,
            "fin": fin,
            "echeance": _date(payload, "echeance", "Échéance"),
            "declare_le": declare_le,
            "base_attendue": _montant(payload, "base_attendue", "Base attendue", signed=regime == "ei-reel"),
            "base_declaree": _montant(payload, "base_declaree", "Base déclarée", signed=regime == "ei-reel"),
            "appele": _montant(payload, "appele", "Montant appelé"),
            "paye": _montant(payload, "paye", "Montant payé"),
            "reference": texte(payload, "reference", required=False, maximum=180),
            "notes": texte(payload, "notes", required=False, maximum=1200),
            "archive": False,
            "cree_le": ancienne.get("cree_le", now),
            "modifie_le": now,
        }

    @staticmethod
    def _unique(row, periodes):
        key = (row["regime"], row["debut"], row["fin"], row["libelle"].casefold())
        if any(other["id"] != row["id"] and not other["archive"] and
               (other["regime"], other["debut"], other["fin"], other["libelle"].casefold()) == key
               for other in periodes.values()):
            raise ValueError("Cette période est déjà suivie sous ce libellé.")

    def modifier(self, operation, payload):
        if operation not in {"enregistrer-cotisation", "archiver-cotisation", "reactiver-cotisation"}:
            raise FileNotFoundError("Action de cotisations inconnue.")
        if not isinstance(payload, dict) or type(payload.get("revision")) is not int or payload["revision"] < 0:
            raise ValueError("Révision de cotisations invalide.")
        revision, old = self.store.lire(self.key, MODULE)
        if revision != payload["revision"]:
            raise Conflit("Le suivi des cotisations a changé. Rechargez la page.")
        periodes = dict((old or {}).get("periodes", {}))
        ident = texte(payload, "id", required=False, maximum=32)
        ancienne = periodes.get(ident)
        if operation == "enregistrer-cotisation":
            if ident and not ancienne:
                raise ValueError("Période de cotisations introuvable.")
            if ancienne and ancienne["archive"]:
                raise ValueError("Réactivez la période avant de la modifier.")
            ident = ident or uuid4().hex
            row = self._fiche(payload, ident, ancienne or {})
            self._unique(row, periodes)
            message = "Période de cotisations enregistrée."
        else:
            if not ancienne:
                raise ValueError("Période de cotisations introuvable.")
            archive = operation == "archiver-cotisation"
            if ancienne["archive"] == archive:
                raise ValueError("Cette période possède déjà cet état.")
            row = dict(ancienne, archive=archive,
                       modifie_le=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            if not archive:
                self._unique(row, periodes)
            message = "Période archivée." if archive else "Période réactivée."
        periodes[ident] = row
        state = {"periodes": periodes}
        revision = self.store.ecrire(self.key, MODULE, "", revision, state)
        return {"message": message, "id": ident, **self._vue(revision, state)}
