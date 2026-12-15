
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
               "ca12":"Régime simplifié – CA12 / CA12E",
               "autre":"Autre régime / à préciser", "sans-ca3":"Pas de déclaration habituelle"}
EXIGIBILITE_TVA = {"indetermine":"À confirmer", "debits":"Sur les débits",
                   "encaissements":"Sur les encaissements"}


def configuration(dossier):
    raw=dossier.settings.get("compta_declarations") or {}
    active=raw.get("rubriques")
    if not isinstance(active,list):
        active=DEFAULT
    debits=raw.get("debits_confirmes_depuis","")
    mode=raw.get("tva_exigibilite") or ("debits" if debits else "indetermine")
    return {"rubriques":[k for k in RUBRIQUES if k in active],
            "tva_format":raw.get("tva_format","indetermine"),
            "tva_exigibilite":mode if isinstance(mode,str) and mode in EXIGIBILITE_TVA else "indetermine",
            "debits_confirmes_depuis":debits,
            "encaissements_depuis":raw.get("encaissements_depuis","")}


def utilisateur_configuration(payload):
    active=payload.get("rubriques")
    if not isinstance(active,list) or len(active)>len(RUBRIQUES) or any(
            not isinstance(k,str) or k not in RUBRIQUES for k in active) or len(set(active))!=len(active):
        raise ValueError("Choisissez des rubriques de déclaration valides.")
    period=payload.get("tva_format")
    if not isinstance(period,str) or period not in FORMATS_TVA:
        raise ValueError("Choisissez le format de déclaration applicable.")
    debits=payload.get("debits_confirmes_depuis") or ""
    encaissements=payload.get("encaissements_depuis") or ""
    try:
        for day in (debits, encaissements):
            if not isinstance(day,str) or (day and dt.date.fromisoformat(day).isoformat()!=day):
                raise ValueError()
    except ValueError:
        raise ValueError("Renseignez des dates d’effet valides.") from None
    mode=payload.get("tva_exigibilite", "debits" if debits else "indetermine")
    if not isinstance(mode,str) or mode not in EXIGIBILITE_TVA:
        raise ValueError("Choisissez une règle d’exigibilité pour les prestations.")
    if mode=="debits" and not debits:
        raise ValueError("Indiquez la date réelle d’effet de l’option pour les débits.")
    if mode!="encaissements":
        encaissements=""
    if encaissements and (not debits or encaissements <= debits):
        raise ValueError("Renseignez le début de l’option précédente puis sa date de fin.")
    if mode!="debits" and not encaissements:
        debits=""
    return {"rubriques":[k for k in RUBRIQUES if k in active],"tva_format":period,
            "debits_confirmes_depuis":debits,"encaissements_depuis":encaissements,"tva_exigibilite":mode}


def parametres_tva(dossier, periode):
    config = configuration(dossier)
    if "tva" not in config["rubriques"]:
        raise ValueError("Activez la TVA dans les paramètres des déclarations.")
    if config["tva_format"] in ("autre", "sans-ca3"):
        raise ValueError("Le dossier n’est pas paramétré pour une préparation CA3 ou CA12.")
    debits = (config["debits_confirmes_depuis"] if config["tva_format"] in ("ca3", "ca12")
              and (config["tva_exigibilite"] == "debits" or config["encaissements_depuis"]) else "")
    return {"debut":periode.get("debut"), "fin":periode.get("fin"), "format":config["tva_format"],
            "exigibilite":config["tva_exigibilite"], "debits_confirmes_depuis":debits,
            "encaissements_depuis":config["encaissements_depuis"] if debits else ""}


def lire(dossier):
    return {"config":configuration(dossier),"rubriques":RUBRIQUES,
            "formats":FORMATS_TVA,"exigibilites_tva":EXIGIBILITE_TVA,"revision":dossier.revision,
            "exercice":{"debut":dossier.settings["exercise_start"],"fin":dossier.settings["exercise_end"]},
            "echeances":sorted(dossier.settings.get("declarations",{}).values(),key=lambda x:x["date"])}
