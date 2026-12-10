
"""Préférences déclaratives du dossier ; activer une rubrique ne détermine pas l'assujettissement."""
import datetime as dt

RUBRIQUES = {
    "urssaf": "URSSAF du dirigeant",
    "tva": "TVA",
    "is": "Impôt sur les sociétés",
    "vehicules": "Taxes sur les véhicules (ex-TVS)",
}
DEFAULT = ["urssaf","tva"]
FORMATS_TVA = {"indetermine":"À confirmer", "ca3":"Réel normal – CA3",
               "autre":"Autre régime / CA12", "sans-ca3":"Pas de CA3 habituelle"}


def configuration(dossier):
    raw=dossier.settings.get("compta_declarations") or {}
    active=raw.get("rubriques")
    if not isinstance(active,list):
        active=DEFAULT
    return {"rubriques":[k for k in RUBRIQUES if k in active],
            "tva_format":raw.get("tva_format","indetermine"),
            "debits_confirmes_depuis":raw.get("debits_confirmes_depuis","")}


def utilisateur_configuration(payload):
    active=payload.get("rubriques")
    if not isinstance(active,list) or len(active)>len(RUBRIQUES) or any(
            not isinstance(k,str) or k not in RUBRIQUES for k in active) or len(set(active))!=len(active):
        raise ValueError("Choisissez des rubriques de déclaration valides.")
    period=payload.get("tva_format")
    if not isinstance(period,str) or period not in FORMATS_TVA:
        raise ValueError("Choisissez le format de déclaration applicable.")
    date=payload.get("debits_confirmes_depuis") or ""
    if not isinstance(date,str) or (date and dt.date.fromisoformat(date).isoformat()!=date):
        raise ValueError("Renseignez une date de début d’option valide.")
    if period!="ca3":
        date=""
    return {"rubriques":[k for k in RUBRIQUES if k in active],"tva_format":period,
            "debits_confirmes_depuis":date}


def lire(dossier):
    return {"config":configuration(dossier),"rubriques":RUBRIQUES,
            "formats":FORMATS_TVA,"revision":dossier.revision,
            "exercice":{"debut":dossier.settings["exercise_start"],"fin":dossier.settings["exercise_end"]},
            "echeances":sorted(dossier.settings.get("declarations",{}).values(),key=lambda x:x["date"])}
