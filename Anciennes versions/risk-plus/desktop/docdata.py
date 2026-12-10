"""Data model for the two internal risk and quality documents.

The workbook has no template for these documents (it stops at the quality audit,
the risk analysis and the action plan). The structure below comes from the two
course pages the person linked:

* ``Rapport d'étonnement`` — plan A to D, F.A.I.T method, observation grid,
  evaluation grid (10 criteria), 1 to 2 pages.
* ``Note d'opportunité`` — plan B to H, pyramid of impacts, preconisations
  table, arbitration request, 1 page.

The numeric/textual rules that can be counted (number of criteria, observation
themes, impact levels, arbitration outcomes, page targets) are read from
``mechanics.json`` instead of being typed a second time in the code.
"""

from __future__ import annotations

import datetime as _dt
import re
import unicodedata

import mechanics

EATONNEMENT_SECTIONS = [
    "En-tête",
    "Introduction et environnement",
    "Points positifs",
    "Points d'étonnement",
    "Conclusion et ouverture",
    "Grille d'observation",
]

OPPORTUNITE_SECTIONS = [
    "En-tête",
    "Constat et priorité",
    "Enjeux et conséquences",
    "Causes principales",
    "Coût de l'inaction",
    "Préconisations",
    "Recommandation",
    "Demande d'arbitrage",
]

ARBITRAGES = ["En attente de décision", "GO — validé", "À modifier", "Pas de suite"]

STATUTS = ["Brouillon", "À relire", "Finalisé"]


def _mech(name: str, fallback):
    try:
        return mechanics.value(name)
    except KeyError:
        return fallback


def today_fr() -> str:
    return _dt.date.today().strftime("%d/%m/%Y")


def observation_themes() -> list[str]:
    raw = _mech("rapport d'étonnement observation themes", "")
    themes = [part.strip() for part in str(raw).split(";") if part.strip()]
    return themes or [
        "L'ambiance & Sécurité",
        "L'organisation & Rangement",
        "La Communication",
        "Les outils / Informatique",
        "L'accueil client",
    ]


def fait_dimensions() -> list[str]:
    raw = _mech("rapport d'étonnement FAIT dimensions", "")
    dims = [part.strip() for part in str(raw).split(";") if part.strip()]
    return dims or ["Fait", "Analyse", "Impact", "Tendance"]


def impact_levels() -> list[str]:
    raw = _mech("note d'opportunité impact levels", "")
    levels = [part.strip() for part in str(raw).split(";") if part.strip()]
    return levels or ["Financier", "Commercial", "Organisationnel", "Humain / Social"]


def max_pages(kind: str) -> int:
    try:
        if kind == "eatonnement":
            return int(_mech("rapport d'étonnement max pages", 2))
        return int(_mech("note d'opportunité max pages", 1))
    except (TypeError, ValueError):
        return 2 if kind == "eatonnement" else 1


def evaluation_criteria_count() -> int:
    try:
        return int(_mech("rapport d'étonnement evaluation criteria", 10))
    except (TypeError, ValueError):
        return 10


def slug(text: str, fallback: str = "document") -> str:
    folded = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^A-Za-z0-9]+", "-", folded).strip("-").lower()
    return value or fallback


def _empty_surprise():
    return {
        "titre": "",
        "fait": "",
        "analyse": "",
        "impact": "",
        "tendance": "",
        "facteur": "Risque",
    }


def _empty_positive():
    return {"titre": "", "texte": "", "lien": ""}


def _empty_preconisation():
    return {"action": "", "causes": "", "benefices": "", "contraintes": "", "cout": ""}


def default_eatonnement(entreprise: str = "", etudiant: str = "", site: str = "") -> dict:
    return {
        "emetteur": etudiant,
        "destinataire": "",
        "date": today_fr(),
        "objet": "Rapport d'étonnement — Premières observations",
        "lieu": site or entreprise,
        "periode": "",
        "entourage": "",
        "finalite": (
            "Ce rapport rend compte de mes premières observations sur le terrain. "
            "Il prépare le diagnostic qualité et l'analyse des risques du dossier, "
            "sans se substituer à l'évaluation qui sera menée ensuite."
        ),
        "environnement": "",
        "positifs": [_empty_positive() for _ in range(2)],
        "surprises": [_empty_surprise() for _ in range(2)],
        "observations": [
            {"theme": theme, "fait": "", "etonnement": "", "hypothese": ""}
            for theme in observation_themes()
        ],
        "conclusion": "",
        "annexe": "",
        "include_grid": False,
        "statut": "Brouillon",
    }


def default_opportunite(entreprise: str = "", etudiant: str = "") -> dict:
    return {
        "destinataire": "",
        "emetteur": etudiant,
        "date": today_fr(),
        "objet": "Note d'opportunité — ",
        "risk_id": None,
        "constat": "",
        "priorite": "",
        "enjeux": {level: "" for level in impact_levels()},
        "causes": [{ "cause": "" } for _ in range(2)],
        "inaction": "",
        "inaction_cost": "",
        "preconisations": [_empty_preconisation() for _ in range(3)],
        "recommandation": "",
        "arbitrage": ARBITRAGES[0],
        "arbitrage_note": "",
        "statut": "Brouillon",
    }


def _clean_list(value, builder, limit: int) -> list:
    rows = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                rows.append(builder(item))
    return (rows or [builder({})])[:limit]


def normalize_eatonnement(raw, entreprise: str = "", etudiant: str = "", site: str = "") -> dict:
    base = default_eatonnement(entreprise, etudiant, site)
    if not isinstance(raw, dict):
        return base
    for key in ("emetteur", "destinataire", "date", "objet", "lieu", "periode", "entourage", "finalite", "environnement", "conclusion", "annexe"):
        if key in raw:
            base[key] = str(raw.get(key) or "")
    base["statut"] = raw.get("statut") if raw.get("statut") in STATUTS else base["statut"]
    base["include_grid"] = bool(raw.get("include_grid", False))

    def positive(item):
        return {
            "titre": str(item.get("titre") or ""),
            "texte": str(item.get("texte") or ""),
            "lien": str(item.get("lien") or ""),
        }

    def surprise(item):
        return {
            "titre": str(item.get("titre") or ""),
            "fait": str(item.get("fait") or ""),
            "analyse": str(item.get("analyse") or ""),
            "impact": str(item.get("impact") or ""),
            "tendance": str(item.get("tendance") or ""),
            "facteur": item.get("facteur") if item.get("facteur") in ("Risque", "Qualité") else "Risque",
        }

    def observation(item):
        return {
            "theme": str(item.get("theme") or ""),
            "fait": str(item.get("fait") or ""),
            "etonnement": str(item.get("etonnement") or ""),
            "hypothese": str(item.get("hypothese") or ""),
        }

    base["positifs"] = _clean_list(raw.get("positifs"), positive, 8)
    base["surprises"] = _clean_list(raw.get("surprises"), surprise, 10)
    base["observations"] = _clean_list(raw.get("observations"), observation, 12)
    return base


def normalize_opportunite(raw, entreprise: str = "", etudiant: str = "") -> dict:
    base = default_opportunite(entreprise, etudiant)
    if not isinstance(raw, dict):
        return base
    for key in ("destinataire", "emetteur", "date", "objet", "constat", "priorite", "inaction", "inaction_cost", "recommandation", "arbitrage_note"):
        if key in raw:
            base[key] = str(raw.get(key) or "")
    base["arbitrage"] = raw.get("arbitrage") if raw.get("arbitrage") in ARBITRAGES else ARBITRAGES[0]
    base["statut"] = raw.get("statut") if raw.get("statut") in STATUTS else base["statut"]
    try:
        base["risk_id"] = int(raw.get("risk_id")) if raw.get("risk_id") is not None else None
    except (TypeError, ValueError):
        base["risk_id"] = None
    levels = impact_levels()
    enjeux = raw.get("enjeux") if isinstance(raw.get("enjeux"), dict) else {}
    base["enjeux"] = {level: str(enjeux.get(level) or "") for level in levels}
    for level, value in enjeux.items():
        if level not in base["enjeux"]:
            base["enjeux"][str(level)] = str(value or "")
    base["causes"] = _clean_list(raw.get("causes"), lambda item: {"cause": str(item.get("cause") or "")}, 10)

    def preconisation(item):
        return {
            "action": str(item.get("action") or ""),
            "causes": str(item.get("causes") or ""),
            "benefices": str(item.get("benefices") or ""),
            "contraintes": str(item.get("contraintes") or ""),
            "cout": str(item.get("cout") or ""),
        }

    base["preconisations"] = _clean_list(raw.get("preconisations"), preconisation, 8)
    return base


# ------------------------------------------------------------------ demo text
def demo_documents(meta: dict) -> tuple[dict, dict]:
    """A coherent, fully written example for the demonstration dossiers."""
    entreprise = meta.get("entreprise", "").strip() or "l'entreprise"
    site = meta.get("site", "").strip() or entreprise
    etudiant = meta.get("etudiant", "").strip() or "Camille Martin"
    effectif = int(meta.get("effectif") or 14)

    eat = default_eatonnement(entreprise, etudiant, site)
    eat.update(
        {
            "destinataire": "Mme Sophie Bernard, gérante",
            "date": "18/09/2026",
            "objet": "Rapport d'étonnement — Premières observations en boutique et en atelier",
            "lieu": f"{entreprise} — {site}",
            "periode": "du 2 au 12 septembre 2026",
            "entourage": "Mme Bernard (gérante), M. Lefèvre (chef boulanger) et l'équipe de vente",
            "environnement": (
                f"{entreprise} est une boulangerie-pâtisserie de {effectif} salariés : "
                "boutique, atelier de production et réserve dans un même local. La production "
                "démarre à 4 h 30, avec un pic entre 7 h et 9 h. Le personnel est réparti entre "
                "le fournil, la vente et la pâtisserie, en horaires décalés. Les commandes sont "
                "prises au comptoir, par téléphone et en ligne."
            ),
            "positifs": [
                {
                    "titre": "Une solidarité réelle au moment du coup de feu",
                    "texte": (
                        "À 7 h 15, alors que la file s'allongeait, la vendeuse du comptoir a "
                        "spontanément été renforcée par le pâtissier et la personne de la "
                        "plonge. Personne n'a eu besoin de le demander."
                    ),
                    "lien": (
                        "Cette entraide est un atout pour la qualité de service et un facteur "
                        "de protection contre les risques psychosociaux : elle montre une "
                        "équipe soudée et habituée à ajuster son organisation."
                    ),
                },
                {
                    "titre": "Une traçabilité des farines tenue avec sérieux",
                    "texte": (
                        "Chaque sac de farine est enregistré (numéro de lot, date de "
                        "réception, fournisseur) dans un classeur à la réserve. La dernière "
                        "entrée datait de la veille et était signée."
                    ),
                    "lien": (
                        "Cette pratique constitue une base saine pour la démarche qualité et "
                        "pour le plan de maîtrise sanitaire : elle facilitera la traçabilité "
                        "exigée par la réglementation."
                    ),
                },
            ],
            "surprises": [
                {
                    "titre": "Le planning de production n'est plus à jour",
                    "fait": (
                        "Le planning affiché dans le fournil indique encore la semaine du 25 "
                        "août. Les quantités produites sont décidées oralement chaque matin "
                        "par le chef boulanger."
                    ),
                    "analyse": (
                        "Je m'étonne que ce document, visible de tous, soit resté affiché "
                        "alors qu'il n'est plus utilisé. Cela suggère un écart entre "
                        "l'organisation prévue et l'organisation réelle."
                    ),
                    "impact": (
                        "Risque de surproduction et de pertes, de rupture sur les produits "
                        "les plus demandés, et de dépendance à une seule personne pour "
                        "décider des quantités. Cela peut aussi générer des tensions en "
                        "cas d'absence."
                    ),
                    "tendance": "Généralisé et quotidien : constaté les quatre matins observés.",
                    "facteur": "Risque",
                },
                {
                    "titre": "Les allergènes ne sont pas indiqués sur la vente au détail",
                    "fait": (
                        "Les étiquettes des produits vendus au détail portent le nom et le "
                        "prix, mais pas la liste des allergènes. Le classeur des recettes "
                        "existe en cuisine, sans affichage en boutique."
                    ),
                    "analyse": (
                        "Je m'étonne de cet écart, car le personnel sait répondre oralement "
                        "lorsqu'on l'interroge. L'information existe donc, mais elle n'est "
                        "pas formalisée pour le client."
                    ),
                    "impact": (
                        "Risque juridique et sanitaire : un client allergique peut être "
                        "exposé sans avertissement. Le risque porte aussi sur l'image de "
                        "l'entreprise en cas d'incident et sur la responsabilité de la "
                        "gérante."
                    ),
                    "tendance": "Systématique : constaté sur tous les produits vus en boutique.",
                    "facteur": "Risque",
                },
            ],
            "conclusion": (
                "Ces premières observations montrent une équipe solide et des pratiques de "
                "traçabilité déjà bien tenues. Elles mettent aussi en évidence deux points à "
                "approfondir : la formalisation du planning de production et l'information du "
                "client sur les allergènes. Ces constats orienteront le diagnostic qualité et "
                "l'analyse des risques, notamment sur la maîtrise sanitaire et l'organisation "
                "du travail."
            ),
            "annexe": (
                "Prévoir un croquis des déplacements en boutique aux heures de pointe "
                "(diagramme spaghetti) et une photo anonymisée du distributeur de "
                "bouchons d'oreille, sous réserve de l'accord de la gérante."
            ),
            "statut": "À relire",
        }
    )
    eat["observations"] = [
        {
            "theme": "L'ambiance & Sécurité",
            "fait": "Un carton de farine est posé au sol dans le passage entre le fournil et la réserve.",
            "etonnement": "Je m'étonne qu'un obstacle reste dans une zone de circulation très fréquentée, alors que l'équipe se déplace vite.",
            "hypothese": "Risque SST : chute et manutention. Risque qualité : farine renversée près des produits finis.",
        },
        {
            "theme": "L'organisation & Rangement",
            "fait": "La réserve contient des produits d'entretien à côté des emballages alimentaires.",
            "etonnement": "Cette proximité me surprend : la séparation des produits chimiques et alimentaires n'est pas visible.",
            "hypothese": "Risque sanitaire et réglementaire : contamination, non-conformité lors d'un contrôle.",
        },
        {
            "theme": "La Communication",
            "fait": "Les consignes du matin sont données oralement, sans support écrit.",
            "etonnement": "Je m'étonne qu'aucune trace ne soit conservée, alors que l'équipe travaille tôt et en horaires décalés.",
            "hypothese": "Risque organisationnel : perte d'information, erreurs, dépendance à une personne clé.",
        },
        {
            "theme": "Les outils / Informatique",
            "fait": "La caisse affiche encore un message d'erreur au démarrage, ignoré par l'équipe.",
            "etonnement": "Le message est présent chaque matin et personne ne semble s'en préoccuper.",
            "hypothese": "Risque matériel : panne, perte de données de vente, retard au comptoir.",
        },
        {
            "theme": "L'accueil client",
            "fait": "Le téléphone sonne plusieurs fois sans réponse pendant le pic de 8 h.",
            "etonnement": "Je m'étonne que les commandes téléphoniques ne soient pas organisées pendant l'affluence.",
            "hypothese": "Risque commercial : commandes perdues, insatisfaction, image dégradée.",
        },
    ]

    opp = default_opportunite(entreprise, etudiant)
    opp.update(
        {
            "destinataire": "Mme Sophie Bernard, gérante",
            "date": "22/09/2026",
            "objet": "Note d'opportunité — Dépendance à un client majeur",
            "risk_id": 2,
            "constat": (
                "L'analyse des risques place la dépendance à un client majeur au premier rang "
                "des risques prioritaires : fréquence 5/5, gravité 5/5, soit une criticité de "
                "25/25 pour une maîtrise de 0/5. Ce client représente environ 60 % du chiffre "
                "d'affaires. L'audit relève aussi deux non-conformités mineures : les causes "
                "d'un problème ne sont pas systématiquement recherchées (Q24) et les priorités "
                "ne sont pas réexaminées régulièrement (Q25)."
            ),
            "priorite": (
                "Ce risque engage la continuité de l'activité : sa réalisation ne se limiterait "
                "pas à une baisse de chiffre d'affaires, mais remettrait en cause "
                "l'organisation de la production et les emplois associés."
            ),
            "enjeux": {
                "Financier": "Perte d'environ 180 000 € de chiffre d'affaires annuel, avec des charges fixes qui resteraient dues.",
                "Commercial": "Dépendance à un donneur d'ordre unique, perte de pouvoir de négociation et image de simple sous-traitant.",
                "Organisationnel": "Des volumes et des cadences imposés par ce client ; leur arrêt laisserait une capacité inutilisée.",
                "Humain / Social": "Menace directe sur trois emplois et pression sur les conditions de travail.",
                "Juridique / Réglementaire": "Contrat cadre sans préavis suffisant ni clause de continuité en cas de rupture.",
            },
            "causes": [
                {"cause": "Absence de suivi du portefeuille clients et de la part de chaque donneur d'ordre dans le chiffre d'affaires."},
                {"cause": "Absence de démarche systématique d'analyse des causes et de revue régulière des priorités (Q24, Q25)."},
                {"cause": "Pas de plan de diversification commerciale depuis la signature du contrat cadre."},
            ],
            "inaction": (
                "Sans action, la dépendance restera identique. À la première baisse de commandes, "
                "la trésorerie sera tendue et il faudra réagir dans l'urgence, sans alternative "
                "commerciale préparée."
            ),
            "inaction_cost": (
                "Estimation : environ 180 000 € de chiffre d'affaires annuel, des coûts de "
                "réorganisation et un risque sur trois emplois. Ce chiffrage reste à confirmer "
                "avec la comptabilité."
            ),
            "preconisations": [
                {
                    "action": "Mettre en place un tableau de suivi du portefeuille clients (part de chaque donneur d'ordre, marge, échéances).",
                    "causes": "Absence de suivi du portefeuille.",
                    "benefices": "Rendre visible la dépendance et objectiver les décisions commerciales.",
                    "contraintes": "Mise à jour mensuelle.",
                    "cout": "Faible / court terme (1 à 2 jours).",
                },
                {
                    "action": "Formaliser une revue trimestrielle des risques et des priorités, avec ordre du jour et compte rendu.",
                    "causes": "Q24 et Q25 : causes non recherchées, priorités non réexaminées.",
                    "benefices": "Ancrer l'analyse des causes dans le fonctionnement habituel.",
                    "contraintes": "Discipline de réunion, animation par la gérante.",
                    "cout": "Faible / 2 h par trimestre.",
                },
                {
                    "action": "Lancer un plan de diversification : deux nouveaux clients représentant 10 à 15 % du chiffre d'affaires chacun.",
                    "causes": "Absence de plan de diversification.",
                    "benefices": "Réduire la part du client majoritaire et sécuriser l'activité.",
                    "contraintes": "Temps commercial, capacité de production à ajuster.",
                    "cout": "Moyen / 6 à 12 mois, à estimer.",
                },
            ],
            "recommandation": (
                "Je recommande de retenir conjointement le tableau de suivi et la revue "
                "trimestrielle : ces mesures sont peu coûteuses, rapides et agissent sur les "
                "causes organisationnelles. Le plan de diversification, complémentaire, devra "
                "être cadré dans un second temps."
            ),
            "arbitrage_note": (
                "Je vous sollicite afin de valider, modifier ou écarter ces préconisations. Les "
                "actions retenues pourront ensuite faire l'objet d'un cadrage précis dans le "
                "cahier des charges du projet (objectifs, ressources, budget et délais)."
            ),
            "statut": "À relire",
        }
    )
    return eat, opp
