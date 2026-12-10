# -*- coding: utf-8 -*-
"""Rapport d'étonnement et note d'opportunité.

Ce module contient le modèle des deux documents de la démarche qualité, les
formulaires (champs et tableaux à compléter) et la mise en page A4.

La mise en page produit des ``doc_design.Page`` : l'aperçu et le PDF partagent
donc exactement la même composition, comme les documents commerciaux. Aucun
contenu n'est inventé : seules les cases remplies sont imprimées.

Références de rédaction :
- rapport d'étonnement : contexte, objectif et démarche d'observation,
  environnement professionnel, points positifs, points d'étonnement,
  conséquences et enjeux, conclusion ouverte sur le diagnostic ;
- note d'opportunité : problème -> enjeux -> causes -> coût de l'inaction ->
  préconisations -> recommandation -> décision du N+1.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

import doc_design as dd
import model

RAPPORT = "rapport"
NOTE = "note"
KINDS = (RAPPORT, NOTE)

LABELS = {
    RAPPORT: "Rapport d'étonnement",
    NOTE: "Note d'opportunité",
}

SHORT_LABELS = {
    RAPPORT: "Rapport",
    NOTE: "Note d'opportunité",
}

MASTERY = ["À évaluer", "Maîtrisé", "Partiellement maîtrisé",
           "Insuffisamment maîtrisé", "Non maîtrisé"]
STAKES = ["Organisationnel", "Humain / social", "Commercial", "Financier",
          "Juridique / réglementaire", "Image"]
CAUSE_METHODS = ["Analyse de données internes", "Observation terrain",
                 "Entretiens", "Questionnaire", "Diagramme d'Ishikawa",
                 "Méthode des 5 Pourquoi", "Pareto", "Retour d'expérience",
                 "Autre"]
FEASIBILITY = ["Forte", "Moyenne", "Faible"]
DECISIONS = ["À décider", "GO", "GO avec modifications", "NO GO", "En attente"]
LEVELS = ["1", "2", "3", "4", "5"]

# ---------------------------------------------------------------------------
# formulaires
# ---------------------------------------------------------------------------
# Chaque champ est décrit une seule fois : l'écran de saisie et le document
# s'appuient sur cette description, ce qui évite qu'un champ disparaisse de
# l'un ou de l'autre.
FORM = {
    RAPPORT: [
        {
            "title": "Identification du document",
            "sub": "L'en-tête demandé au critère « présentation et identification ».",
            "fields": [
                {"key": "author", "label": "Émetteur (nom et prénom)", "type": "entry",
                 "hint": "La personne qui rédige le rapport"},
                {"key": "author_role", "label": "Fonction / formation", "type": "entry",
                 "hint": "Ex. étudiant en MSc, alternant qualité"},
                {"key": "recipient", "label": "Destinataire", "type": "entry",
                 "hint": "Responsable, tuteur ou dirigeant"},
                {"key": "recipient_role", "label": "Fonction du destinataire", "type": "entry"},
                {"key": "date", "label": "Date du rapport", "type": "entry"},
                {"key": "place", "label": "Lieu", "type": "entry"},
                {"key": "company", "label": "Entreprise observée", "type": "entry"},
                {"key": "period", "label": "Période d'observation", "type": "entry",
                 "hint": "Ex. septembre à novembre 2026"},
                {"key": "object", "label": "Objet du rapport", "type": "entry",
                 "hint": "Titre explicite imprimé en couverture"},
            ],
        },
        {
            "title": "Introduction",
            "sub": "Contexte, objectif et démarche : trois paragraphes distincts.",
            "fields": [
                {"key": "intro_context", "label": "Contexte de la mission et de l'observation",
                 "type": "text", "lines": 4,
                 "hint": "Entreprise, service, mission, période, place de l'étudiant."},
                {"key": "intro_objective", "label": "Objectif du rapport d'étonnement",
                 "type": "text", "lines": 3,
                 "hint": "Ce que le rapport apporte à l'organisation."},
                {"key": "intro_method", "label": "Démarche d'observation suivie",
                 "type": "text", "lines": 4,
                 "hint": "Gemba walk, entretiens, documents, durée, nombre d'observations."},
            ],
        },
        {
            "title": "Environnement professionnel",
            "sub": "L'entreprise, son organisation et les interactions observées.",
            "fields": [
                {"key": "env_company", "label": "Présentation de l'entreprise",
                 "type": "text", "lines": 4,
                 "hint": "Activité, taille, clients, implantation."},
                {"key": "env_organisation", "label": "Organisation et activités observées",
                 "type": "text", "lines": 4,
                 "hint": "Pôles, processus, flux, outils de pilotage."},
                {"key": "env_actors", "label": "Acteurs et interactions",
                 "type": "text", "lines": 3,
                 "hint": "Qui fait quoi, qui décide, où se situent les interfaces."},
            ],
        },
        {
            "title": "Points positifs",
            "sub": "Des observations précises, illustrées par un exemple et reliées à leur intérêt.",
            "rows": "positives",
        },
        {
            "title": "Points d'étonnement",
            "sub": "Séparez les faits observés, votre ressenti ou hypothèse, et les conséquences possibles.",
            "rows": "surprises",
        },
        {
            "title": "Conséquences et enjeux",
            "sub": "Reliez chaque observation à ses conséquences : organisation, humain, commerce, finances, droit.",
            "fields": [
                {"key": "consequences_organisation", "label": "Enjeux organisationnels",
                 "type": "text", "lines": 2},
                {"key": "consequences_human", "label": "Enjeux humains / sociaux",
                 "type": "text", "lines": 2},
                {"key": "consequences_commercial", "label": "Enjeux commerciaux",
                 "type": "text", "lines": 2},
                {"key": "consequences_financial", "label": "Enjeux financiers",
                 "type": "text", "lines": 2},
                {"key": "consequences_legal", "label": "Enjeux juridiques / réglementaires",
                 "type": "text", "lines": 2},
            ],
        },
        {
            "title": "Conclusion et pistes pour le diagnostic",
            "sub": "Une synthèse, puis les questions à approfondir : le rapport ouvre le diagnostic.",
            "fields": [
                {"key": "conclusion", "label": "Synthèse de ce que j'ai observé",
                 "type": "text", "lines": 4},
                {"key": "perspectives", "label": "Questions à approfondir et pistes pour la suite",
                 "type": "text", "lines": 3},
            ],
        },
    ],
    NOTE: [
        {
            "title": "Identification du document",
            "sub": "Une note interne d'aide à la décision adressée au responsable.",
            "fields": [
                {"key": "author", "label": "Émetteur (nom et prénom)", "type": "entry"},
                {"key": "author_role", "label": "Fonction / formation", "type": "entry"},
                {"key": "recipient", "label": "Destinataire (N+1)", "type": "entry"},
                {"key": "recipient_role", "label": "Fonction du destinataire", "type": "entry"},
                {"key": "date", "label": "Date", "type": "entry"},
                {"key": "company", "label": "Entreprise", "type": "entry"},
                {"key": "reference", "label": "Référence du diagnostic / cartographie",
                 "type": "entry", "hint": "Ex. cartographie des risques du 12/10/2026"},
                {"key": "object", "label": "Objet de la note", "type": "entry"},
            ],
        },
        {
            "title": "Le problème identifié",
            "sub": "Des faits et des données, pas seulement une impression.",
            "fields": [
                {"key": "risk_name", "label": "Risque ou problématique qualité", "type": "entry",
                 "hint": "Formulation courte, reprise en couverture"},
                {"key": "risk_description", "label": "Description factuelle du problème",
                 "type": "text", "lines": 4,
                 "hint": "Situation constatée, où, quand, sur quel processus."},
                {"key": "risk_facts", "label": "Faits et données qui démontrent son importance",
                 "type": "text", "lines": 3,
                 "hint": "Fréquence, incidents, réclamations, non-conformités, coûts, délais."},
                {"key": "frequency", "label": "Fréquence (1 à 5)", "type": "combo",
                 "values": LEVELS},
                {"key": "gravity", "label": "Gravité (1 à 5)", "type": "combo",
                 "values": LEVELS},
                {"key": "mastery", "label": "Niveau de maîtrise actuel", "type": "combo",
                 "values": MASTERY},
                {"key": "priority", "label": "Pourquoi traiter ce risque en priorité",
                 "type": "text", "lines": 2},
            ],
        },
        {
            "title": "Enjeux pour l'entreprise",
            "sub": "Parlez le langage du dirigeant : chiffrez dès que possible.",
            "fields": [
                {"key": "stakes_financial", "label": "Enjeux financiers",
                 "type": "text", "lines": 2,
                 "hint": "Coûts, pertes, chiffre d'affaires, sanctions."},
                {"key": "stakes_commercial", "label": "Enjeux commerciaux",
                 "type": "text", "lines": 2,
                 "hint": "Satisfaction, réclamations, image, clients perdus."},
                {"key": "stakes_organisation", "label": "Enjeux organisationnels",
                 "type": "text", "lines": 2,
                 "hint": "Temps perdu, erreurs, retards, productivité."},
                {"key": "stakes_human", "label": "Enjeux humains / sociaux",
                 "type": "text", "lines": 2,
                 "hint": "Sécurité, conditions de travail, motivation."},
                {"key": "stakes_legal", "label": "Enjeux juridiques / réglementaires",
                 "type": "text", "lines": 2,
                 "hint": "Non-conformité, responsabilité, sanctions."},
                {"key": "stakes_image", "label": "Enjeux d'image",
                 "type": "text", "lines": 2},
            ],
        },
        {
            "title": "Causes identifiées",
            "sub": "Chaque cause doit pouvoir être reliée à une préconisation.",
            "fields": [
                {"key": "causes_summary", "label": "Synthèse des causes",
                 "type": "text", "lines": 3,
                 "hint": "Conclusions essentielles du diagnostic, sans refaire toute l'analyse."},
            ],
            "rows": "causes",
        },
        {
            "title": "Coût de l'inaction",
            "sub": "Ce qui se produira si l'entreprise ne fait rien.",
            "fields": [
                {"key": "inaction_description", "label": "Conséquences si aucune action n'est engagée",
                 "type": "text", "lines": 3},
                {"key": "inaction_cost", "label": "Estimation annuelle (€)", "type": "entry",
                 "hint": "Un ordre de grandeur suffit, avec sa base de calcul"},
                {"key": "inaction_details", "label": "Base de l'estimation et coûts indirects",
                 "type": "text", "lines": 2},
            ],
        },
        {
            "title": "Préconisations possibles",
            "sub": "Une préconisation répond à une cause identifiée ; elle n'est pas encore une décision.",
            "rows": "preconisations",
        },
        {
            "title": "Recommandation argumentée",
            "sub": "La ou les préconisations que vous conseillez, et pourquoi.",
            "fields": [
                {"key": "recommendation", "label": "Préconisation(s) recommandée(s)",
                 "type": "text", "lines": 4,
                 "hint": "Efficacité attendue, coût, contraintes, ressources, faisabilité."},
                {"key": "reco_reasons", "label": "Justification du choix",
                 "type": "text", "lines": 3},
                {"key": "reco_conditions", "label": "Conditions de réussite et points de vigilance",
                 "type": "text", "lines": 2},
            ],
        },
        {
            "title": "Décision attendue du responsable",
            "sub": "La décision appartient au N+1 : elle servira de point de départ au cahier des charges.",
            "fields": [
                {"key": "decision", "label": "Décision", "type": "combo", "values": DECISIONS},
                {"key": "decision_deadline", "label": "Échéance souhaitée", "type": "entry"},
                {"key": "next_steps", "label": "Suite proposée après décision",
                 "type": "text", "lines": 2},
                {"key": "decision_note", "label": "Observations / décision du responsable",
                 "type": "text", "lines": 2},
            ],
        },
    ],
}

ROW_SPECS = {
    "positives": {
        "title": "Points positifs",
        "add": "Ajouter un point positif",
        "empty": "Aucun point positif décrit pour le moment.",
        "name": "Point positif",
        "columns": [
            {"key": "observation", "label": "Observation positive", "type": "text",
             "lines": 2, "hint": "Une pratique concrète, précise."},
            {"key": "example", "label": "Exemple concret observé", "type": "text",
             "lines": 2, "hint": "Une situation, un chiffre, un nom de poste."},
            {"key": "benefit", "label": "Intérêt pour l'entreprise, les salariés ou les clients",
             "type": "text", "lines": 2},
        ],
    },
    "surprises": {
        "title": "Points d'étonnement",
        "add": "Ajouter un point d'étonnement",
        "empty": "Aucun point d'étonnement décrit pour le moment.",
        "name": "Point d'étonnement",
        "columns": [
            {"key": "observation", "label": "Constat / point d'étonnement", "type": "text",
             "lines": 2, "hint": "Ce qui m'a étonné, en une phrase."},
            {"key": "facts", "label": "Faits observés", "type": "text", "lines": 2,
             "hint": "Ce que j'ai vu, entendu, mesuré — sans interprétation."},
            {"key": "impression", "label": "Ressenti ou hypothèse", "type": "text",
             "lines": 2, "hint": "À distinguer des faits : « je suppose que… »."},
            {"key": "consequence", "label": "Conséquence possible", "type": "text",
             "lines": 2},
            {"key": "stake", "label": "Enjeu principal", "type": "combo",
             "values": STAKES},
        ],
    },
    "causes": {
        "title": "Causes identifiées",
        "add": "Ajouter une cause",
        "empty": "Aucune cause décrite pour le moment.",
        "name": "Cause",
        "columns": [
            {"key": "cause", "label": "Cause identifiée", "type": "text", "lines": 2},
            {"key": "evidence", "label": "Élément de preuve / indicateur", "type": "text",
             "lines": 2, "hint": "Observation, entretien, donnée interne."},
            {"key": "method", "label": "Méthode d'analyse", "type": "combo",
             "values": CAUSE_METHODS},
        ],
    },
    "preconisations": {
        "title": "Préconisations",
        "add": "Ajouter une préconisation",
        "empty": "Aucune préconisation proposée pour le moment.",
        "name": "Préconisation",
        "columns": [
            {"key": "action", "label": "Action proposée", "type": "text", "lines": 2},
            {"key": "cause", "label": "Cause(s) traitée(s)", "type": "text", "lines": 2},
            {"key": "benefits", "label": "Bénéfices attendus", "type": "text", "lines": 2},
            {"key": "constraints", "label": "Contraintes / limites", "type": "text",
             "lines": 2},
            {"key": "cost", "label": "Coût estimatif", "type": "entry",
             "hint": "Faible, moyen, 1 500 €…"},
            {"key": "delay", "label": "Délai", "type": "entry",
             "hint": "Court terme, 3 mois…"},
            {"key": "feasibility", "label": "Faisabilité", "type": "combo",
             "values": FEASIBILITY},
            {"key": "recommended", "label": "Recommandée", "type": "check"},
        ],
    },
}

REQUIRED = {
    RAPPORT: [
        ("author", "l'émetteur du rapport"),
        ("recipient", "le destinataire"),
        ("object", "l'objet du rapport"),
        ("date", "la date"),
        ("intro_context", "le contexte de la mission"),
        ("intro_objective", "l'objectif du rapport"),
        ("intro_method", "la démarche d'observation"),
        ("env_company", "la présentation de l'entreprise"),
        ("conclusion", "la synthèse en conclusion"),
    ],
    NOTE: [
        ("author", "l'émetteur de la note"),
        ("recipient", "le destinataire (N+1)"),
        ("object", "l'objet de la note"),
        ("date", "la date"),
        ("risk_name", "le risque ou la problématique"),
        ("risk_description", "la description factuelle du problème"),
        ("causes_summary", "la synthèse des causes"),
        ("recommendation", "la recommandation argumentée"),
    ],
}

REQUIRED_ROWS = {
    RAPPORT: [("positives", 1, "au moins un point positif"),
              ("surprises", 1, "au moins un point d'étonnement")],
    NOTE: [("causes", 1, "au moins une cause identifiée"),
           ("preconisations", 1, "au moins une préconisation")],
}

QUALITY_SETTING_DEFAULTS = {
    "author": "", "author_role": "", "recipient": "", "recipient_role": "",
    "place": "",
}


# ---------------------------------------------------------------------------
# données
# ---------------------------------------------------------------------------
def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _text(value):
    return str(value if value is not None else "").strip()


def new_document(kind, dossier=None):
    """Un document vierge, prérempli avec les coordonnées déjà connues."""
    if kind not in KINDS:
        raise ValueError("Type de document inconnu : %s" % kind)
    fields, rows = {}, {}
    for card in FORM[kind]:
        for spec in card.get("fields", []):
            fields[spec["key"]] = ""
        if card.get("rows"):
            rows[card["rows"]] = []
    fields["date"] = model.fr_date(model.today())
    if dossier is not None:
        saved = (dossier.settings.get("quality") or {})
        for key in ("author", "author_role", "recipient", "recipient_role", "place"):
            if saved.get(key):
                fields[key] = saved[key]
        fields["company"] = dossier.company.get("name", "")
        if not fields.get("place"):
            fields["place"] = dossier.company.get("city", "")
    if kind == NOTE:
        fields.setdefault("frequency", "1")
        fields.setdefault("gravity", "1")
        fields.setdefault("mastery", MASTERY[0])
        fields.setdefault("decision", DECISIONS[0])
    doc = {
        "id": "", "kind": kind, "created": _now(), "updated": _now(),
        "fields": fields, "rows": rows,
    }
    return normalise_document(doc)


def normalise_document(doc):
    doc = dict(doc or {})
    kind = doc.get("kind") if doc.get("kind") in KINDS else RAPPORT
    doc["kind"] = kind
    doc.setdefault("id", "")
    doc.setdefault("created", _now())
    doc.setdefault("updated", _now())
    fields = dict(doc.get("fields") or {})
    rows = dict(doc.get("rows") or {})
    for card in FORM[kind]:
        for spec in card.get("fields", []):
            fields.setdefault(spec["key"], "")
        if card.get("rows") and not isinstance(rows.get(card["rows"]), list):
            rows[card["rows"]] = []
    for key, spec in ROW_SPECS.items():
        if key not in rows:
            continue
        clean = []
        for row in rows.get(key) or []:
            if not isinstance(row, dict):
                continue
            item = {col["key"]: row.get(col["key"], "") for col in spec["columns"]}
            item["recommended"] = bool(row.get("recommended"))
            clean.append(item)
        rows[key] = clean
    doc["fields"] = fields
    doc["rows"] = rows
    return doc


def row_label(row, spec, index):
    first = next((col["key"] for col in spec["columns"]), "observation")
    text = _text(row.get(first))
    if not text:
        return "%s %d" % (spec["name"], index + 1)
    return dd.fit_text(text, 62, 7.4)


def criticality(doc):
    """Criticité fréquence x gravité, sur 25."""
    fields = doc.get("fields") or {}
    try:
        frequency = max(1, min(5, int(model.parse_number(fields.get("frequency"), 1))))
        gravity = max(1, min(5, int(model.parse_number(fields.get("gravity"), 1))))
    except (TypeError, ValueError):
        return 1, "Faible"
    score = frequency * gravity
    if score >= 15:
        label = "Critique"
    elif score >= 9:
        label = "Élevée"
    elif score >= 5:
        label = "Modérée"
    else:
        label = "Faible"
    return score, label


def priority(doc):
    score, _label = criticality(doc)
    mastery = _text((doc.get("fields") or {}).get("mastery"))
    if mastery in ("", MASTERY[0]):
        return "À qualifier"
    if score >= 15 and mastery != "Maîtrisé":
        return "Haute"
    if score >= 9 and mastery in ("Insuffisamment maîtrisé", "Non maîtrisé"):
        return "Haute"
    if score >= 9:
        return "Moyenne"
    if score >= 5:
        return "Moyenne"
    return "Faible"


def summary(doc):
    """Chiffres affichés dans l'écran et dans les encarts du document."""
    doc = normalise_document(doc)
    kind = doc["kind"]
    fields, rows = doc["fields"], doc["rows"]
    out = {"kind": kind, "label": LABELS[kind], "object": _text(fields.get("object")),
           "missing": missing_required(doc)}
    if kind == RAPPORT:
        out["positives"] = len([r for r in rows.get("positives", [])
                                if _text(r.get("observation"))])
        out["surprises"] = len([r for r in rows.get("surprises", [])
                                if _text(r.get("observation"))])
        out["stakes"] = len([key for key in (
            "consequences_organisation", "consequences_human", "consequences_commercial",
            "consequences_financial", "consequences_legal") if _text(fields.get(key))])
    else:
        score, level = criticality(doc)
        out["score"] = score
        out["level"] = level
        out["priority"] = priority(doc)
        out["mastery"] = _text(fields.get("mastery")) or MASTERY[0]
        out["causes"] = len([r for r in rows.get("causes", []) if _text(r.get("cause"))])
        out["preconisations"] = len([r for r in rows.get("preconisations", [])
                                     if _text(r.get("action"))])
    total = max(1, len(REQUIRED[kind]))
    out["completion"] = int(round(100.0 * (total - len(out["missing"])) / total))
    return out


def missing_required(doc):
    """Libellés des informations indispensables encore vides."""
    doc = normalise_document(doc)
    fields, rows = doc["fields"], doc["rows"]
    missing = [label for key, label in REQUIRED[doc["kind"]] if not _text(fields.get(key))]
    for key, minimum, label in REQUIRED_ROWS[doc["kind"]]:
        count = len([r for r in rows.get(key, [])
                     if any(_text(v) for k, v in r.items() if k != "recommended")])
        if count < minimum:
            missing.append(label)
    return missing


def demo_documents(dossier=None):
    """Deux exemples complets, pour montrer la mise en forme dans la démo."""
    today = model.fr_date(model.today())
    company = (dossier.company.get("name") if dossier else "") or "Atelier Horizon"

    rapport = new_document(RAPPORT, dossier)
    rapport["id"] = "QRAP-DEMO"
    rapport["fields"].update({
        "author": "Léa Fontaine",
        "author_role": "Étudiante en MSc Management — alternance qualité",
        "recipient": "Camille Morel",
        "recipient_role": "Dirigeante",
        "date": today,
        "place": "Lyon",
        "company": company,
        "period": "Septembre à novembre 2026",
        "object": "Rapport d'étonnement — organisation de l'atelier de fabrication",
        "intro_context":
            "Dans le cadre de ma mission qualité au sein d'Atelier Horizon, PME de "
            "quatorze salariés spécialisée dans le mobilier sur mesure, j'ai observé "
            "pendant huit semaines l'atelier de fabrication, le bureau d'études et "
            "l'expédition. Je n'avais pas de mission opérationnelle : j'étais là pour "
            "regarder travailler l'entreprise et comprendre son fonctionnement réel.",
        "intro_objective":
            "Ce rapport restitue ce que j'ai vu, ce qui m'a étonnée et ce que ces "
            "situations pourraient produire pour l'entreprise. Il ne juge personne : "
            "il sert à choisir, avec la direction, les sujets qui méritent un "
            "diagnostic approfondi.",
        "intro_method":
            "- Observations directes en atelier, deux à trois heures par semaine, "
            "dont trois journées complètes de suivi de commande.\n"
            "- Entretiens informels avec six salariés de l'atelier, du bureau d'études "
            "et de l'expédition.\n"
            "- Lecture des plannings, des fiches de fabrication et des bons de livraison "
            "des trois derniers mois.",
        "env_company":
            "Atelier Horizon conçoit et fabrique du mobilier sur mesure pour des "
            "particuliers, des architectes et quelques collectivités. L'entreprise "
            "réalise environ 1,4 M€ de chiffre d'affaires avec quatorze salariés, "
            "répartis entre l'atelier, le bureau d'études et les fonctions support.",
        "env_organisation":
            "L'activité suit trois étapes : conception et chiffrage au bureau d'études, "
            "fabrication en atelier, puis finition et expédition. La planification est "
            "assurée par le chef d'atelier, tandis que les commandes fournisseurs et "
            "les promesses clients sont suivies par l'assistante de direction.",
        "env_actors":
            "Le chef d'atelier arbitre les priorités au quotidien. Les compagnons "
            "signalent les manques de matière au fil de l'eau. Le bureau d'études "
            "échange directement avec les clients sur les choix techniques, sans "
            "toujours transmettre les arbitrages à l'atelier.",
        "consequences_organisation":
            "Les priorités changent en cours de semaine sans trace écrite : chacun "
            "reconstruit le planning de mémoire, ce qui crée des temps morts et des "
            "déplacements inutiles.",
        "consequences_human":
            "Les compagnons expriment une charge mentale liée aux changements de "
            "dernière minute. L'entraide compense en partie, mais le sujet revient "
            "dans chaque entretien.",
        "consequences_commercial":
            "Deux promesses de délai ont été tenues de justesse en octobre. Un nouveau "
            "glissement pourrait fragiliser la relation avec les architectes, qui "
            "représentent une part importante du carnet de commandes.",
        "consequences_financial":
            "Les chutes de bois non triées sont revendues en vrac. Une valorisation "
            "par essence pourrait représenter quelques milliers d'euros par an, sans "
            "investissement lourd.",
        "consequences_legal":
            "Les fiches de données de sécurité ne sont pas accessibles en cas "
            "d'urgence dans l'atelier : la responsabilité de l'employeur pourrait être "
            "engagée lors d'un contrôle ou d'un incident.",
        "conclusion":
            "Ces observations ne constituent pas un jugement sur les personnes, dont "
            "l'engagement est réel. Elles montrent surtout que l'entreprise compense "
            "par l'expérience et l'entraide des outils de pilotage très légers. Trois "
            "situations méritent d'être approfondies : la planification de l'atelier, "
            "la valorisation des chutes et l'accessibilité des consignes de sécurité.",
        "perspectives":
            "Le diagnostic pourra mesurer les pertes matières, cartographier le "
            "processus de planification et vérifier la conformité du stockage des "
            "produits. Ces constats seront présentés au comité de direction avant "
            "d'être transformés en pistes d'action.",
    })
    rapport["rows"]["positives"] = [
        {"observation": "Une vraie culture du travail bien fait",
         "example": "Chaque pièce est contrôlée visuellement par le compagnon qui l'a "
                    "fabriquée avant le passage en finition.",
         "benefit": "La qualité perçue par les clients est élevée : aucune réclamation "
                    "sur la finition n'a été enregistrée cette année.",
         "recommended": False},
        {"observation": "Une entraide spontanée entre les postes",
         "example": "Lors d'un arrêt de la dégauchisseuse, deux compagnons ont "
                    "réorganisé leur journée en une heure pour ne pas bloquer la livraison.",
         "benefit": "La flexibilité permet d'absorber les aléas sans recours à "
                    "l'intérim, contrairement à ce que j'avais observé ailleurs.",
         "recommended": False},
        {"observation": "Un suivi client personnalisé",
         "example": "L'assistante de direction appelle chaque client une semaine avant "
                    "la livraison pour confirmer le créneau.",
         "benefit": "Les rendez-vous sont mieux préparés et les clients expriment une "
                    "relation de confiance avec l'entreprise.",
         "recommended": False},
    ]
    rapport["rows"]["surprises"] = [
        {"observation": "Le planning de l'atelier est tenu sur un tableau blanc, sans "
                        "lien avec les commandes",
         "facts": "Le tableau est effacé chaque vendredi. Sur quatre semaines, j'ai "
                  "constaté trois désaccords entre la date du tableau et celle du bon "
                  "de commande, et deux tâches non planifiées.",
         "impression": "Je suppose que le tableau sert surtout à visualiser la semaine, "
                       "pas à engager l'entreprise sur une date.",
         "consequence": "Des priorités contradictoires peuvent être données à l'atelier, "
                        "avec des heures supplémentaires de dernière minute.",
         "stake": "Organisationnel", "recommended": False},
        {"observation": "Les chutes de bois ne sont ni triées ni valorisées",
         "facts": "Deux bennes de chutes partent en déchetterie chaque mois. Aucune "
                  "pesée n'est réalisée et le prestataire facture au forfait.",
         "impression": "Il me semble qu'une partie du chêne et du hêtre pourrait être "
                       "revendue à des artisans ou valorisée en petits objets.",
         "consequence": "Une perte de valeur matière et un coût de traitement qui "
                        "pourraient être réduits.",
         "stake": "Financier", "recommended": False},
        {"observation": "Les fiches de sécurité des produits ne sont pas accessibles "
                        "dans l'atelier",
         "facts": "Les classeurs sont rangés dans le bureau de la direction, fermé à "
                  "clé en dehors des heures d'ouverture. Un salarié n'a pas su me dire "
                  "où trouver la fiche de la colle utilisée au poste d'assemblage.",
         "impression": "Je pense que le classement a été fait pour le contrôle, sans "
                       "réflexion sur l'usage réel en cas d'urgence.",
         "consequence": "En cas de projection ou d'inhalation, les secours perdraient "
                        "un temps précieux et l'employeur s'exposerait à un reproche.",
         "stake": "Juridique / réglementaire", "recommended": False},
    ]
    rapport["created"] = rapport["updated"] = "2026-11-12T09:30:00"

    note = new_document(NOTE, dossier)
    note["id"] = "QNOTE-DEMO"
    note["fields"].update({
        "author": "Léa Fontaine",
        "author_role": "Étudiante en MSc Management — alternance qualité",
        "recipient": "Camille Morel",
        "recipient_role": "Dirigeante",
        "date": today,
        "company": company,
        "reference": "Cartographie des risques du 12/11/2026 — risque R-04",
        "object": "Note d'opportunité — ruptures de stock sur les quincailleries critiques",
        "risk_name": "Ruptures de stock sur les quincailleries critiques",
        "risk_description":
            "Les quincailleries utilisées en fin d'assemblage (charnières, coulisses, "
            "poignées) ne sont pas suivies en stock. Lorsqu'une référence manque, "
            "l'atelier immobilise le meuble et attend la livraison, parfois plusieurs "
            "jours, alors que la promesse client est déjà engagée.",
        "risk_facts":
            "Sur les six derniers mois : onze arrêts de production, quatre livraisons "
            "retardées, deux réclamations clients. Le coût des achats en urgence est "
            "estimé à 4 200 € et le temps de relance représente environ deux heures "
            "par semaine pour l'assistante de direction.",
        "frequency": "4",
        "gravity": "4",
        "mastery": "Insuffisamment maîtrisé",
        "priority":
            "La criticité de 16/25 et le niveau de maîtrise insuffisant placent ce "
            "risque parmi les trois prioritaires de la cartographie. Il touche "
            "directement la promesse client et la marge.",
        "stakes_financial":
            "Achats en urgence, heures de relance et remises commerciales accordées "
            "pour compenser les retards représentent environ 6 000 € par an.",
        "stakes_commercial":
            "Les architectes et les clients particuliers attendent une date fiable. "
            "Deux retards ont déjà conduit un prescripteur à demander une remise.",
        "stakes_organisation":
            "L'atelier réorganise ses postes à chaque rupture : les compagnons perdent "
            "du temps et le chef d'atelier arbitre en urgence.",
        "stakes_human":
            "Les équipes subissent les relances et les changements de planning, ce qui "
            "nourrit un sentiment de précipitation en fin de chantier.",
        "stakes_legal":
            "Aucune obligation spécifique sur ce point, mais les conditions générales "
            "de vente prévoient des pénalités de retard.",
        "stakes_image":
            "Un retard répété sur des commandes sur mesure dégrade l'image de "
            "fiabilité de l'atelier auprès des prescripteurs.",
        "causes_summary":
            "L'analyse des causes montre que les ruptures proviennent principalement "
            "de l'absence de seuil sur les références critiques, de l'absence de "
            "contrôle du stock virtuel avant promesse de délai et d'un suivi "
            "fournisseur informel.",
        "inaction_description":
            "Sans action, les arrêts de production vont se poursuivre au même rythme, "
            "car le carnet de commandes reste soutenu et le nombre de références "
            "augmente avec les nouvelles gammes.",
        "inaction_cost": "6 000 €",
        "inaction_details":
            "Estimation fondée sur les achats urgents, les relances et les remises des "
            "six derniers mois, annualisées. Les coûts indirects (image, temps du chef "
            "d'atelier) ne sont pas chiffrés.",
        "recommendation":
            "Je recommande de retenir conjointement la définition de seuils sur les "
            "références critiques et le blocage de la confirmation de commande lorsque "
            "le stock virtuel est insuffisant. Ces deux actions agissent sur les "
            "causes principales pour un investissement limité.",
        "reco_reasons":
            "Les deux premières préconisations sont peu coûteuses, rapides à mettre en "
            "œuvre et directement liées aux causes identifiées. La troisième, plus "
            "longue, pourra être engagée dans un second temps, une fois les seuils "
            "fiabilisés.",
        "reco_conditions":
            "La réussite suppose un inventaire initial fiable, une validation des "
            "seuils par l'atelier et un point mensuel sur les références en rupture.",
        "decision": "À décider",
        "decision_deadline": "Sous quinze jours",
        "next_steps":
            "Après votre décision, je préparerai le cahier des charges du projet : "
            "objectifs, périmètre, ressources, budget et délais.",
        "decision_note": "",
    })
    note["rows"]["causes"] = [
        {"cause": "Aucun seuil de réapprovisionnement sur les références critiques",
         "evidence": "62 % des références de quincaillerie ont un stock minimum à zéro.",
         "method": "Analyse de données internes", "recommended": False},
        {"cause": "Le stock virtuel n'est pas contrôlé avant la promesse de délai",
         "evidence": "Aucune alerte n'apparaît à la saisie du devis, alors que la "
                     "fonction de contrôle existe dans le logiciel.",
         "method": "Observation terrain", "recommended": False},
        {"cause": "Les délais fournisseurs ne sont pas suivis",
         "evidence": "Les commandes sont relancées à l'oral, sans historique ni "
                     "indicateur de ponctualité.",
         "method": "Entretiens", "recommended": False},
    ]
    note["rows"]["preconisations"] = [
        {"action": "Définir un seuil et une quantité de réapprovisionnement par "
                   "référence critique",
         "cause": "Absence de seuil",
         "benefits": "Déclencher les commandes avant la rupture et sécuriser les "
                     "délais de fabrication",
         "constraints": "Nécessite un inventaire initial et une validation par l'atelier",
         "cost": "Faible", "delay": "2 semaines", "feasibility": "Forte",
         "recommended": True},
        {"action": "Bloquer la confirmation de commande si le stock virtuel est "
                   "insuffisant",
         "cause": "Absence de contrôle avant promesse",
         "benefits": "Éviter les engagements impossibles à tenir",
         "constraints": "Prévoir une dérogation écrite pour les commandes urgentes",
         "cost": "Faible", "delay": "1 semaine", "feasibility": "Forte",
         "recommended": True},
        {"action": "Mettre en place un tableau de bord mensuel des délais fournisseurs",
         "cause": "Délais fournisseurs non suivis",
         "benefits": "Comparer les fournisseurs et négocier sur des faits",
         "constraints": "Demande une saisie régulière des dates de réception",
         "cost": "Moyen", "delay": "3 mois", "feasibility": "Moyenne",
         "recommended": False},
    ]
    note["created"] = note["updated"] = "2026-11-14T15:10:00"
    return [rapport, note]


# ---------------------------------------------------------------------------
# mise en page A4
# ---------------------------------------------------------------------------
LEFT = 54.0
CW = dd.A4_W - 2 * LEFT
BOTTOM = 788.0

NAVY = "#14263D"
ORANGE = "#F5821F"
ORANGE_DARK = "#C2620D"
ORANGE_SOFT = "#FFF1E2"
TEXT = "#1D2B3A"
MUTED = "#6F7F91"
SOFT = "#8A99A8"
BORDER = "#DCE3EB"
CARD = "#F7F9FC"
WHITE = "#FFFFFF"
RED = "#B23B3B"
GREEN = "#1B7A55"


def _join(*parts):
    return " · ".join([_text(p) for p in parts if _text(p)])


class Writer:
    """Compose le document sur une ou plusieurs pages A4."""

    def __init__(self, doc):
        self.doc = normalise_document(doc)
        self.kind = self.doc["kind"]
        self.fields = self.doc["fields"]
        self.rows = self.doc["rows"]
        self.pages = []
        self.page = None
        self.y = 0.0
        self.number = 0

    # -- outils ---------------------------------------------------------
    def v(self, key):
        return _text(self.fields.get(key))

    def _new_page(self, first=False):
        page = dd.Page()
        self.pages.append(page)
        self.page = page
        if first:
            self._cover()
        else:
            self._running_header()
            self.y = 62.0

    def _cover(self):
        page = self.page
        page.rect(0, 0, dd.A4_W, 150, NAVY)
        page.rect(0, 150, dd.A4_W, 3, ORANGE)
        page.text(LEFT, 26, "GESTION PLUS   ·   DÉMARCHE QUALITÉ", 6.4, True, "#8FA6BE")
        page.text(LEFT, 44, LABELS[self.kind].upper(), 7.6, True, ORANGE)
        title = self.v("object") or LABELS[self.kind]
        lines = dd.wrap_text(title, CW - 150, 16.5, True)[:2]
        for index, line in enumerate(lines):
            page.text(LEFT, 62 + index * 21, line, 16.5, True, WHITE)
        company = self.v("company") or "Entreprise"
        page.text(LEFT + CW, 30, company, 8.4, True, WHITE, "ne", max_width=210)
        page.text(LEFT + CW, 46, self.v("date"), 7.4, False, "#C9D6E5", "ne")
        self.y = 172.0
        self._meta_card()

    def _meta_card(self):
        if self.kind == RAPPORT:
            pairs = [
                ("Émetteur", _join(self.v("author"), self.v("author_role"))),
                ("Destinataire", _join(self.v("recipient"), self.v("recipient_role"))),
                ("Date", self.v("date")),
                ("Lieu", self.v("place")),
                ("Entreprise", self.v("company")),
                ("Période d'observation", self.v("period")),
            ]
        else:
            pairs = [
                ("Émetteur", _join(self.v("author"), self.v("author_role"))),
                ("Destinataire (N+1)", _join(self.v("recipient"), self.v("recipient_role"))),
                ("Date", self.v("date")),
                ("Entreprise", self.v("company")),
                ("Référence", self.v("reference")),
            ]
        # Lignes de deux colonnes, puis l'objet en pleine largeur pour la note.
        rows = max(1, (len(pairs) + 1) // 2)
        height = 12 + rows * 30
        page = self.page
        page.round(LEFT, self.y, CW, height, 6, CARD, BORDER)
        col_w = (CW - 28) / 2.0
        for index, (label, value) in enumerate(pairs[:6]):
            col = index % 2
            row = index // 2
            x = LEFT + 14 + col * col_w
            y = self.y + 9 + row * 30
            page.text(x, y, label.upper(), 6.2, True, SOFT)
            page.text(x, y + 10, dd.fit_text(value, col_w - 8, 8.3, True), 8.3, True, NAVY)
        self.y += height + 8
        if self.kind == NOTE:
            page.text(LEFT + 14, self.y, "OBJET", 6.2, True, SOFT)
            obj_lines = dd.wrap_text(self.v("object"), CW - 28, 9.0, True)[:2]
            for index, line in enumerate(obj_lines):
                page.text(LEFT + 14, self.y + 10 + index * 12, line, 9.0, True, NAVY)
            self.y += 14 + len(obj_lines) * 12
        self._kpis()
        self.y += 10

    def _kpis(self):
        if self.kind == RAPPORT:
            items = [
                ("POINTS POSITIFS", str(len([r for r in self.rows.get("positives", [])
                                            if _text(r.get("observation"))])),
                 "pratiques relevées"),
                ("POINTS D'ÉTONNEMENT", str(len([r for r in self.rows.get("surprises", [])
                                                if _text(r.get("observation"))])),
                 "situations à approfondir"),
                ("ENJEUX DOCUMENTÉS", str(len([key for key in (
                    "consequences_organisation", "consequences_human",
                    "consequences_commercial", "consequences_financial",
                    "consequences_legal") if self.v(key)])), "familles de conséquences"),
            ]
        else:
            score, level = criticality(self.doc)
            items = [
                ("CRITICITÉ", "%d/25" % score, level),
                ("MAÎTRISE", self.v("mastery") or MASTERY[0], "situation actuelle"),
                ("PRIORITÉ", priority(self.doc), "au regard du diagnostic"),
            ]
        self.y += 14
        gap = 8.0
        width = (CW - gap * 2) / 3.0
        height = 52.0
        if self.y + height > BOTTOM:
            self._new_page()
        for index, (label, value, sub) in enumerate(items):
            x = LEFT + index * (width + gap)
            color = NAVY
            if self.kind == NOTE and index == 0:
                score, _level = criticality(self.doc)
                color = RED if score >= 15 else ("#A8741A" if score >= 9 else GREEN)
            self.page.round(x, self.y, width, height, 5, CARD, BORDER)
            self.page.rect(x, self.y, 3, height, color)
            self.page.text(x + 12, self.y + 9, label, 6.0, True, SOFT)
            self.page.text(x + 12, self.y + 20, dd.fit_text(value, width - 22, 11.5, True),
                           11.5, True, color)
            self.page.text(x + 12, self.y + 37, dd.fit_text(sub, width - 22, 6.4),
                           6.4, False, MUTED)
        self.y += height

    def _running_header(self):
        page = self.page
        page.line(LEFT, 44, LEFT + CW, 44, BORDER, 0.7)
        page.text(LEFT, 27, LABELS[self.kind].upper(), 6.4, True, ORANGE)
        page.text(LEFT + 150, 27, dd.fit_text(self.v("object") or "", CW - 300, 6.4),
                  6.4, False, SOFT)
        page.text(LEFT + CW, 27, dd.fit_text(self.v("company") or "", 140, 6.4),
                  6.4, False, SOFT, "ne")

    def ensure(self, height):
        if self.y + height > BOTTOM:
            self._new_page()

    def space(self, height):
        self.y += max(0.0, float(height))

    # -- blocs ----------------------------------------------------------
    def h1(self, title):
        if not _text(title):
            return
        self.ensure(44)
        self.number += 1
        self.page.text(LEFT, self.y, "%02d" % self.number, 10.5, True, ORANGE)
        self.page.text(LEFT + 26, self.y - 1.5,
                       dd.fit_text(title, CW - 26, 12.8, True), 12.8, True, NAVY)
        self.page.line(LEFT, self.y + 19, LEFT + CW, self.y + 19, BORDER, 0.8)
        self.y += 30

    def h2(self, title):
        if not _text(title):
            return
        self.ensure(26)
        self.page.text(LEFT, self.y + 2, title.upper(), 7.2, True, ORANGE_DARK)
        self.y += 14

    def label(self, text):
        if not _text(text):
            return
        self.ensure(18)
        self.page.text(LEFT, self.y, text.upper(), 6.2, True, SOFT)
        self.y += 9

    def para_text(self, text, x=None, width=None, size=9.0, leading=12.4,
                  color=TEXT, italic=False, bold=False, space_after=6.0):
        """Paragraphes, puces et lignes vides d'un champ libre."""
        text = str(text or "")
        if not text.strip():
            return
        x = LEFT if x is None else x
        width = CW if width is None else width
        self.ensure(leading * 3)
        for raw in text.split("\n"):
            line = raw.rstrip()
            if not line.strip():
                self.y += 4
                continue
            bullet = bool(re.match(r"^\s*[-•*]\s+", line))
            numbered = bool(re.match(r"^\s*\d+[.)]\s+", line))
            if bullet:
                line = re.sub(r"^\s*[-•*]\s+", "", line)
            indent = 13.0 if (bullet or numbered) else 0.0
            lines = dd.wrap_text(line, width - indent, size, bold)
            for index, piece in enumerate(lines):
                self.ensure(leading)
                if index == 0 and (bullet or numbered):
                    marker = "•" if bullet else re.match(r"^\s*(\d+[.)])", raw).group(1)
                    self.page.text(x, self.y, marker, size, True, ORANGE_DARK)
                self.page.text(x + indent, self.y, piece, size, bold, color, italic=italic)
                self.y += leading
            self.y += 1.5
        self.y += space_after

    def label_block(self, label, text, italic=False):
        if not _text(text):
            return
        self.label(label)
        self.para_text(text, italic=italic)

    def callout(self, title, text, tone="orange"):
        if not _text(text) and not _text(title):
            return
        lines = []
        for paragraph in str(text or "").split("\n"):
            lines.extend(dd.wrap_text(paragraph, CW - 34, 9.0))
        height = 20 + max(1, len(lines)) * 12.2 + 10
        if height > 300:
            # Un texte long reste lisible : il est imprimé en paragraphes
            # normaux plutôt que dans un encadré qui déborderait de la page.
            if title:
                self.h2(title)
            self.para_text(text)
            return
        self.ensure(height + 6)
        fill = ORANGE_SOFT if tone == "orange" else CARD
        bar = ORANGE if tone == "orange" else NAVY
        self.page.round(LEFT, self.y, CW, height, 5, fill, "#F2D3AE")
        self.page.rect(LEFT, self.y, 3.4, height, bar)
        self.page.text(LEFT + 16, self.y + 9, title.upper(), 6.4, True, ORANGE_DARK)
        cursor = self.y + 22
        for line in lines:
            self.page.text(LEFT + 16, cursor, line, 9.0, False, TEXT)
            cursor += 12.2
        self.y += height + 10

    def table(self, headers, rows, widths, size=7.3, first_bold=False):
        if not rows:
            return
        self.ensure(54)

        def draw_header():
            height = 21.0
            self.page.rect(LEFT, self.y, CW, height, NAVY)
            x = LEFT
            for header, width in zip(headers, widths):
                self.page.text(x + 5, self.y + 6.4,
                               dd.fit_text(header.upper(), width - 10, 6.2, True),
                               6.2, True, WHITE)
                x += width
            self.y += height

        draw_header()
        for index, row in enumerate(rows):
            cells = []
            for width, value in zip(widths, row):
                cells.append(dd.wrap_text(_text(value) or "—", width - 10, size))
            height = max(len(cell) for cell in cells) * 10.6 + 9
            if self.y + height > BOTTOM:
                self._new_page()
                draw_header()
            if index % 2:
                self.page.rect(LEFT, self.y, CW, height, CARD)
            x = LEFT
            for col, (cell, width) in enumerate(zip(cells, widths)):
                for line_index, line in enumerate(cell):
                    bold = bool(first_bold and col == 0 and line_index == 0)
                    self.page.text(x + 5, self.y + 4.6 + line_index * 10.6, line,
                                   size, bold, TEXT if not bold else NAVY)
                x += width
            self.page.line(LEFT, self.y + height, LEFT + CW, self.y + height,
                           "#E8EDF3", 0.5)
            self.y += height
        self.y += 9

    def numbered_items(self, rows, title_key, details, badge="orange"):
        number = 0
        for row in rows:
            values = [ _text(row.get(key)) for key in [title_key] + [d[0] for d in details] ]
            if not any(values):
                continue
            number += 1
            title = _text(row.get(title_key)) or "À préciser"
            self.ensure(58)
            top = self.y
            self.page.round(LEFT, top + 1, 17, 17, 4,
                            ORANGE_SOFT if badge == "orange" else CARD)
            self.page.text(LEFT + 8.5, top + 4.6, str(number), 7.2, True, ORANGE_DARK, "n")
            lines = dd.wrap_text(title, CW - 28, 9.4, True)
            self.y = top + 2
            for line in lines:
                self.ensure(13)
                self.page.text(LEFT + 26, self.y, line, 9.4, True, NAVY)
                self.y += 12.4
            for key, label, italic in details:
                value = _text(row.get(key))
                if not value:
                    continue
                self.page.text(LEFT + 26, self.y + 1, label.upper(), 6.0, True, SOFT)
                self.y += 9.5
                self.para_text(value, x=LEFT + 26, width=CW - 26, size=8.7,
                               leading=11.6, italic=italic, space_after=3.0)
            self.y += 7.0

    # -- composition ----------------------------------------------------
    def compose(self):
        self._new_page(first=True)
        if self.kind == RAPPORT:
            self._compose_rapport()
        else:
            self._compose_note()
        self._finish()
        return self.pages

    def _compose_rapport(self):
        self.h1("Introduction")
        self.label_block("Contexte de la mission et de l'observation", self.v("intro_context"))
        self.label_block("Objectif du rapport d'étonnement", self.v("intro_objective"))
        self.h2("Démarche d'observation suivie")
        self.para_text(self.v("intro_method"))

        self.h1("Environnement professionnel")
        self.label_block("L'entreprise", self.v("env_company"))
        self.label_block("Organisation et activités observées", self.v("env_organisation"))
        self.label_block("Acteurs et interactions", self.v("env_actors"))

        positives = self.rows.get("positives", [])
        if positives:
            self.h1("Points positifs")
            self.para_text("Ce qui fonctionne déjà bien et mérite d'être préservé ou "
                           "valorisé.", space_after=8)
            self.numbered_items(
                positives, "observation",
                [("example", "Exemple concret observé", False),
                 ("benefit", "Intérêt pour l'entreprise, les salariés ou les clients", False)])

        surprises = self.rows.get("surprises", [])
        if surprises:
            self.h1("Points d'étonnement")
            self.para_text("Des situations qui m'ont interrogée. Les faits observés sont "
                           "distingués de mes hypothèses et des conséquences possibles.",
                           space_after=8)
            self.numbered_items(
                surprises, "observation",
                [("facts", "Faits observés", False),
                 ("impression", "Ressenti ou hypothèse (non vérifié)", True),
                 ("consequence", "Conséquence possible", False),
                 ("stake", "Enjeu principal", False)])

        consequence_fields = [
            ("consequences_organisation", "Enjeux organisationnels"),
            ("consequences_human", "Enjeux humains et sociaux"),
            ("consequences_commercial", "Enjeux commerciaux"),
            ("consequences_financial", "Enjeux financiers"),
            ("consequences_legal", "Enjeux juridiques et réglementaires"),
        ]
        if any(self.v(key) for key, _label in consequence_fields):
            self.h1("Conséquences et enjeux")
            for key, label in consequence_fields:
                if self.v(key):
                    self.h2(label)
                    self.para_text(self.v(key))

        if self.v("conclusion") or self.v("perspectives"):
            self.h1("Conclusion et pistes pour le diagnostic")
            self.label_block("Synthèse de ce que j'ai observé", self.v("conclusion"))
            self.label_block("Questions à approfondir et pistes pour la suite",
                             self.v("perspectives"))
            self.callout(
                "Ce que ce rapport permet de décider",
                "Les points d'étonnement ci-dessus ne sont pas des conclusions "
                "définitives. Ils identifient les situations qui méritent d'être "
                "analysées dans le diagnostic, avec des faits, des mesures et des "
                "entretiens complémentaires.")

        self._signature(
            "Signature de l'émetteur",
            "Visa et observations du destinataire")

    def _compose_note(self):
        self.h1("Le problème identifié")
        if self.v("risk_name"):
            self.para_text(self.v("risk_name"), size=10.4, bold=True, color=NAVY,
                           space_after=5)
        self.label_block("Description factuelle", self.v("risk_description"))
        self.label_block("Faits et données qui démontrent son importance", self.v("risk_facts"))
        self.label_block("Pourquoi agir en priorité", self.v("priority"))

        stake_fields = [
            ("stakes_financial", "Enjeux financiers"),
            ("stakes_commercial", "Enjeux commerciaux"),
            ("stakes_organisation", "Enjeux organisationnels"),
            ("stakes_human", "Enjeux humains et sociaux"),
            ("stakes_legal", "Enjeux juridiques et réglementaires"),
            ("stakes_image", "Enjeux d'image"),
        ]
        if any(self.v(key) for key, _label in stake_fields):
            self.h1("Enjeux pour l'entreprise")
            for key, label in stake_fields:
                if self.v(key):
                    self.h2(label)
                    self.para_text(self.v(key))

        causes = self.rows.get("causes", [])
        if self.v("causes_summary") or causes:
            self.h1("Causes identifiées")
            self.para_text(self.v("causes_summary"))
            if causes:
                rows = [[_text(c.get("cause")), _text(c.get("evidence")) or "—",
                         _text(c.get("method")) or "—"] for c in causes]
                self.table(["Cause identifiée", "Élément de preuve / indicateur", "Méthode"],
                           rows, [168, 190, 129])

        if (self.v("inaction_description") or self.v("inaction_cost")
                or self.v("inaction_details")):
            self.h1("Coût de l'inaction")
            self.para_text(self.v("inaction_description"))
            if self.v("inaction_cost"):
                self.callout(
                    "Estimation du coût de l'inaction",
                    "%s par an. %s" % (self.v("inaction_cost"), self.v("inaction_details")),
                    tone="plain")
            elif self.v("inaction_details"):
                self.para_text(self.v("inaction_details"))

        precons = self.rows.get("preconisations", [])
        if precons:
            self.h1("Préconisations possibles")
            self.para_text("Chaque préconisation répond à une cause identifiée. Elle reste "
                           "une proposition : la décision appartient au responsable.",
                           space_after=6)
            rows = []
            for index, item in enumerate(precons, 1):
                cost_delay = " · ".join([p for p in (
                    _text(item.get("cost")), _text(item.get("delay")),
                    ("Faisabilité " + _text(item.get("feasibility")).lower()
                     if _text(item.get("feasibility")) else "")) if p])
                action = _text(item.get("action"))
                if item.get("recommended"):
                    action = "[Recommandée] " + action
                rows.append([str(index), action, _text(item.get("cause")) or "—",
                             _text(item.get("benefits")) or "—",
                             _text(item.get("constraints")) or "—",
                             cost_delay or "—"])
            self.table(["#", "Préconisation", "Cause(s) traitée(s)",
                        "Bénéfices attendus", "Contraintes / limites", "Coût · délai"],
                       rows, [16, 120, 92, 112, 87, 60], size=7.0)

        if self.v("recommendation") or self.v("reco_reasons") or self.v("reco_conditions"):
            self.h1("Recommandation argumentée")
            self.callout("Préconisation recommandée", self.v("recommendation"))
            self.label_block("Justification du choix", self.v("reco_reasons"))
            self.label_block("Conditions de réussite et points de vigilance",
                             self.v("reco_conditions"))

        self.h1("Décision demandée")
        deadline = self.v("decision_deadline")
        ask = ("Je vous sollicite afin de valider, modifier ou écarter ces préconisations."
               + (" Une réponse est souhaitée %s." % deadline.lower() if deadline else ""))
        self.para_text(ask)
        self.label_block("Suite proposée après décision", self.v("next_steps"))
        self._decision_block()

    def _decision_block(self):
        options = ["GO", "GO avec modifications", "NO GO"]
        chosen = self.v("decision")
        self.ensure(112)
        height = 104
        self.page.round(LEFT, self.y, CW, height, 6, CARD, BORDER)
        self.page.text(LEFT + 16, self.y + 10, "DÉCISION DU RESPONSABLE", 6.6, True,
                       ORANGE_DARK)
        x = LEFT + 16
        for option in options:
            mark = "X" if chosen == option else " "
            label = f"({mark})  {option}"
            self.page.text(x, self.y + 27, label, 8.6, True, NAVY)
            x += 11 + dd.text_width(label, 8.6, True)
        self.page.line(LEFT + 16, self.y + 48, LEFT + CW - 16, self.y + 48, BORDER, 0.6)
        self.page.text(LEFT + 16, self.y + 55, "OBSERVATIONS DU RESPONSABLE", 5.8, True, SOFT)
        note = self.v("decision_note")
        if note:
            lines = dd.wrap_text(note, CW - 40, 8.4)[:3]
            for index, line in enumerate(lines):
                self.page.text(LEFT + 16, self.y + 65 + index * 10.5, line, 8.4, False, TEXT)
        else:
            for index in range(3):
                self.page.line(LEFT + 16, self.y + 74 + index * 11,
                               LEFT + CW - 16, self.y + 74 + index * 11, "#E8EDF3", 0.5)
        self.y += height + 10

    def _signature(self, left_label, right_label):
        self.ensure(96)
        self.para_text("Fait à %s, le %s." % (self.v("place") or "…", self.v("date") or "…"),
                       space_after=14)
        top = self.y + 22
        self.page.line(LEFT, top, LEFT + 205, top, BORDER, 0.7)
        self.page.text(LEFT, top + 5, left_label.upper(), 5.8, True, SOFT)
        self.page.text(LEFT, top + 15, _join(self.v("author"), self.v("author_role")),
                       7.6, False, MUTED, max_width=205)
        x = LEFT + CW - 205
        self.page.round(x, self.y, 205, 62, 5, CARD, BORDER)
        self.page.text(x + 12, self.y + 9, right_label.upper(), 5.8, True, SOFT,
                       max_width=180)
        self.page.line(x + 12, self.y + 48, x + 193, self.y + 48, BORDER, 0.5)
        self.y += 82

    def _finish(self):
        count = len(self.pages)
        for index, page in enumerate(self.pages, 1):
            page.line(LEFT, 800, LEFT + CW, 800, BORDER, 0.7)
            left = "%s · %s" % (LABELS[self.kind], self.v("company") or "")
            page.text(LEFT, 807, dd.fit_text(left, 360, 6.2), 6.2, False, SOFT)
            page.text(LEFT + CW, 807, "Page %d / %d" % (index, count), 6.2, False,
                      SOFT, "ne")
            page.text(LEFT + CW, 818, "Généré avec Gestion Plus", 5.6, False,
                      "#A9B5C2", "ne")


# ---------------------------------------------------------------------------
# sorties
# ---------------------------------------------------------------------------
def build_pages(doc):
    return Writer(doc).compose()


def build_pdf(doc):
    return dd.pages_to_pdf(build_pages(doc))


def page_count(doc):
    return len(build_pages(doc))


def slug(value, limit=48):
    text = unicodedata.normalize("NFKD", _text(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")
    return text[:limit].strip("-") or "document"


def default_filename(doc):
    doc = normalise_document(doc)
    title = _text(doc["fields"].get("object")) or LABELS[doc["kind"]]
    date = _text(doc["fields"].get("date")).replace("/", "-").replace(" ", "")
    prefix = "Rapport-etonnement" if doc["kind"] == RAPPORT else "Note-opportunite"
    return "%s-%s-%s.pdf" % (prefix, slug(title), date or model.today().isoformat())
