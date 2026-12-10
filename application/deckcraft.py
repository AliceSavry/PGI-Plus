# -*- coding: utf-8 -*-
"""Présentation — présentations et diaporamas de Gestion Plus.

Réimplémentation indépendante, en Python, d'un studio de présentations :
modèles, dispositions, thèmes, aperçu, diaporama plein écran, export PDF et
PowerPoint (.pptx). Elle s'inspire de l'ergonomie de DeckCraft
(https://github.com/storytold/deckcraft, ArtCraft, MIT OR Apache-2.0) sans
recopier son code ni ses ressources.

Une présentation est une suite de diapositives ; chaque diapositive porte une
disposition, un titre, un sous-titre, des puces, une seconde colonne et des
notes. Les opérations de dessin (`slide_ops`) servent à la fois à l'aperçu Tk
et au PDF, pour un rendu identique.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import uuid
import zipfile
from xml.sax.saxutils import escape as xml_escape

import doc_design as dd
import model

DATA_KEY = "deckcraft_decks"
SLIDE_W = 960.0
SLIDE_H = 540.0

# Huit themes, comme les huit themes libres de Deckcraft : chacun porte un
# fond, une couleur de titre, un accent et un panneau pour les cartes.
THEMES = {
    "nuit": {"label": "Nuit", "bg": "#14263D", "title": "#FFFFFF",
             "text": "#E4ECF5", "muted": "#9DB3C9", "accent": "#F5821F",
             "panel": "#1D3552"},
    "aube": {"label": "Aube", "bg": "#FFFFFF", "title": "#14263D",
             "text": "#33475B", "muted": "#6F7F91", "accent": "#F5821F",
             "panel": "#F4F7FB"},
    "ardoise": {"label": "Ardoise", "bg": "#243447", "title": "#FFFFFF",
                "text": "#DFE8F2", "muted": "#A9BACB", "accent": "#5AC8A8",
                "panel": "#2E4259"},
    "sable": {"label": "Sable", "bg": "#FBF6EE", "title": "#3B2F22",
              "text": "#4E4133", "muted": "#8A7A66", "accent": "#C4703D",
              "panel": "#F3E9DA"},
    "olive": {"label": "Olive", "bg": "#F4F6EF", "title": "#263326",
              "text": "#3D4A3B", "muted": "#75816F", "accent": "#5F7F45",
              "panel": "#E8EDDF"},
    "prune": {"label": "Prune", "bg": "#2B1B2E", "title": "#FFFFFF",
              "text": "#EFE3F0", "muted": "#BEA5C1", "accent": "#E8A54B",
              "panel": "#3A2740"},
    "ocean": {"label": "Océan", "bg": "#061E2E", "title": "#F2FBFF",
              "text": "#D7EDF7", "muted": "#8FB9CC", "accent": "#2CC5D9",
              "panel": "#0D3047"},
    "aurore": {"label": "Aurores boréales", "bg": "#0B1026",
               "title": "#FFFFFF", "text": "#DCE6FF", "muted": "#9BA8D6",
               "accent": "#6BE3B0", "panel": "#141B3C"},
}

# Douze dispositions : les onze du studio Deckcraft et un sommaire, en plus
# des dispositions historiques conservées pour les présentations existantes.
LAYOUTS = [
    ("titre", "Titre"),
    ("titre_contenu", "Titre et contenu"),
    ("titre_seulement", "Titre seulement"),
    ("section", "Section"),
    ("deux_colonnes", "Deux contenus"),
    ("comparaison", "Comparaison"),
    ("image_texte", "Image et texte"),
    ("chiffres", "Chiffres clés"),
    ("citation", "Citation"),
    ("sommaire", "Sommaire"),
    ("fin", "Fin"),
    ("vierge", "Vierge"),
]
LAYOUT_LABELS = dict(LAYOUTS)
LAYOUT_KEYS = [key for key, _label in LAYOUTS]

# Transitions et animations : enregistrees dans la presentation et rejouees
# par le diaporama. « Morphose » n'anime que le fondu entre deux diapositives.
TRANSITIONS = [
    ("none", "Aucune"), ("fade", "Fondu"), ("push", "Poussée"),
    ("wipe", "Balayage"), ("split", "Volet"), ("zoom", "Zoom"),
    ("morph", "Morphose"),
]
TRANSITION_LABELS = dict(TRANSITIONS)
ANIMATIONS = [
    ("none", "Aucune"), ("appear", "Apparition"), ("fade", "Fondu"),
    ("fly", "Entrée depuis la gauche"), ("zoom", "Zoom"),
    ("emphasis", "Pulsation"),
]
ANIMATION_LABELS = dict(ANIMATIONS)
DEFAULT_TRANSITION = "none"
DEFAULT_ANIMATION = "none"


def new_id():
    return "DC-" + uuid.uuid4().hex[:10].upper()


def new_slide(layout="titre_contenu", title="", subtitle="", bullets=None,
              bullets2=None, note="", transition=DEFAULT_TRANSITION,
              animation=DEFAULT_ANIMATION):
    return {
        "id": "S-" + uuid.uuid4().hex[:8].upper(),
        "layout": layout if layout in LAYOUT_LABELS else "titre_contenu",
        "title": str(title or ""),
        "subtitle": str(subtitle or ""),
        "bullets": [str(value) for value in (bullets or [])],
        "bullets2": [str(value) for value in (bullets2 or [])],
        "note": str(note or ""),
        "transition": transition if transition in TRANSITION_LABELS
        else DEFAULT_TRANSITION,
        "animation": animation if animation in ANIMATION_LABELS
        else DEFAULT_ANIMATION,
    }


def new_deck(title="Nouvelle présentation", theme="nuit", slides=None):
    now = dt.datetime.now().isoformat(timespec="seconds")
    return {
        "id": new_id(), "title": str(title or "Nouvelle présentation"),
        "theme": theme if theme in THEMES else "nuit",
        "slides": list(slides or [new_slide("titre", "Titre de la présentation",
                                          "Sous-titre · Gestion Plus")]),
        "created": now, "updated": now,
    }


def _template(name, theme, slides):
    return {"name": name, "theme": theme, "slides": slides}


TEMPLATES = [
    _template("Présentation commerciale", "nuit", [
        new_slide("titre", "{{societe}} — votre partenaire",
                  "Proposition commerciale · {{date}}"),
        new_slide("titre_contenu", "Vos enjeux",
                  bullets=["Gagner du temps sur les tâches répétitives",
                           "Sécuriser les données et les obligations légales",
                           "Donner à chaque collaborateur une vision claire"]),
        new_slide("titre_contenu", "Notre réponse",
                  bullets=["Un interlocuteur unique et une équipe dédiée",
                           "Des livrables concrets, validés à chaque étape",
                           "Un accompagnement de la mise en place au suivi"]),
        new_slide("chiffres", "Les bénéfices attendus",
                  bullets=["30 % | de temps administratif en moins",
                           "2× | plus vite sur les devis et factures",
                           "100 % | des documents conformes"]),
        new_slide("citation", "Ils nous font confiance",
                  subtitle="« Une mise en place simple et un vrai gain au quotidien. »",
                  bullets=["— Directeur administratif, PME de 40 personnes"]),
        new_slide("titre_contenu", "Prochaines étapes",
                  bullets=["Atelier de cadrage de 2 heures",
                           "Remise de la proposition détaillée",
                           "Démarrage sous 15 jours"]),
    ]),
    _template("Pitch investisseurs", "prune", [
        new_slide("titre", "Le problème", "Ce qui coûte cher aujourd'hui"),
        new_slide("titre_contenu", "Le constat",
                  bullets=["Des outils dispersés et des ressaisies",
                           "Des documents produits à la main",
                           "Une visibilité insuffisante sur les marges"]),
        new_slide("titre", "Notre solution", "Simple, locale, complète"),
        new_slide("titre_contenu", "Comment ça marche",
                  bullets=["Un dossier unique pour les clients et les achats",
                           "Des documents générés automatiquement",
                           "Des tableaux de bord prêts à décider"]),
        new_slide("chiffres", "Le marché",
                  bullets=["5 M | d'entreprises concernées",
                           "12 Md€ | de logiciels de gestion",
                           "18 % | de croissance par an"]),
        new_slide("titre_contenu", "Notre traction",
                  bullets=["Premiers clients et revenus récurrents",
                           "Un produit éprouvé sur le terrain",
                           "Une équipe resserrée et expérimentée"]),
        new_slide("titre_contenu", "L'équipe",
                  bullets=["Direction : vision et relation client",
                           "Produit : expertise métier",
                           "Technique : plateforme locale et sécurisée"]),
        new_slide("citation", "Notre ambition",
                  subtitle="Rendre la gestion accessible à toutes les entreprises.",
                  bullets=["Nous levons des fonds pour accélérer."]),
    ]),
    _template("Réunion d'équipe", "aube", [
        new_slide("titre", "Réunion d'équipe", "Ordre du jour · {{date}}"),
        new_slide("titre_contenu", "Points d'avancement",
                  bullets=["Ce qui a été livré depuis la dernière réunion",
                           "Ce qui est en cours et les points de blocage",
                           "Ce qui change cette semaine"]),
        new_slide("chiffres", "Indicateurs",
                  bullets=["— | Chiffre d'affaires du mois",
                           "— | Marge",
                           "— | Encours client"]),
        new_slide("titre_contenu", "Décisions et actions",
                  bullets=["Décision 1 — responsable — échéance",
                           "Décision 2 — responsable — échéance",
                           "Prochaine réunion : {{date}}"]),
    ]),
    _template("Formation", "olive", [
        new_slide("titre", "Formation", "Objectifs et programme"),
        new_slide("titre_contenu", "Objectifs pédagogiques",
                  bullets=["Comprendre les notions clés",
                           "Savoir faire sur un cas concret",
                           "Repartir avec une fiche méthode"]),
        new_slide("titre_contenu", "Programme",
                  bullets=["Séquence 1 — les bases",
                           "Séquence 2 — mise en pratique",
                           "Séquence 3 — cas métier et évaluation"]),
        new_slide("citation", "À retenir",
                  subtitle="Une compétence se construit par la pratique.",
                  bullets=["Exercices et cas réels"]),
        new_slide("titre_contenu", "Pour aller plus loin",
                  bullets=["Fiche méthode remise en fin de session",
                           "Accompagnement possible sur demande",
                           "Contact : {{email}}"]),
    ]),
    _template("Réponse à appel d'offres", "aube", [
        new_slide("titre", "Réponse au marché", "{{reference}} · {{date}}"),
        new_slide("titre_contenu", "Notre compréhension du besoin",
                  bullets=["Les enjeux du pouvoir adjudicateur",
                           "Les contraintes et les risques identifiés",
                           "Les facteurs clés de succès"]),
        new_slide("titre_contenu", "Notre méthode",
                  bullets=["Cadrage et gouvernance",
                           "Réalisation par étapes validées",
                           "Recette, mise en service et garantie"]),
        new_slide("titre_contenu", "Moyens et équipe",
                  bullets=["Un chef de projet dédié",
                           "Des experts métier et techniques",
                           "Des moyens de suivi et de reporting"]),
        new_slide("chiffres", "Références",
                  bullets=["3 | marchés comparables",
                           "98 % | de satisfaction client",
                           "15 ans | d'expérience"]),
        new_slide("titre_contenu", "Planning",
                  bullets=["Phase 1 — cadrage",
                           "Phase 2 — réalisation",
                           "Phase 3 — recette et mise en service"]),
        new_slide("citation", "Notre engagement",
                  subtitle="Un partenaire fiable, du premier échange à la livraison.",
                  bullets=["Merci de votre confiance."]),
    ]),
    _template("Bilan annuel", "ardoise", [
        new_slide("titre", "Bilan de l'exercice", "{{societe}} · {{date}}"),
        new_slide("chiffres", "Les chiffres de l'année",
                  bullets=["— | Chiffre d'affaires",
                           "— | Marge brute",
                           "— | Résultat"]),
        new_slide("titre_contenu", "Ce qui a réussi",
                  bullets=["Les projets aboutis",
                           "Les clients gagnés",
                           "Les améliorations d'organisation"]),
        new_slide("titre_contenu", "Ce que nous améliorons",
                  bullets=["Les retards de production",
                           "La qualité de certaines données",
                           "La formation des équipes"]),
        new_slide("titre_contenu", "Objectifs de l'année prochaine",
                  bullets=["Objectif 1 — chiffré",
                           "Objectif 2 — chiffré",
                           "Objectif 3 — chiffré"]),
    ]),
    # Le modèle d'exemple de Deckcraft : un jeu de diapositives qui montre les
    # dispositions et le thème « Aurores boréales ».
    _template("Aurores boréales", "aurore", [
        new_slide("titre", "Sous les aurores",
                  "Un exemple de présentation · {{date}}"),
        new_slide("sommaire", "Sommaire",
                  bullets=["Le ciel du Nord", "Comment se forme l'aurore",
                           "Où l'observer", "Notre expédition", "Prochaines étapes"]),
        new_slide("comparaison", "Deux façons de voyager",
                  bullets=["En autonomie : liberté et budget maîtrisé",
                           "Un itinéraire à votre rythme",
                           "Un véhicule adapté à l'hiver"],
                  bullets2=["Accompagné : tout est organisé",
                            "Guide photographe et veillées",
                            "Transferts et hébergement inclus"]),
        new_slide("image_texte", "La Laponie en hiver",
                  bullets=["Des paysages ouverts à perte de vue",
                           "Une nuit polaire propice à l'observation",
                           "Des villages à taille humaine"],
                  subtitle=""),
        new_slide("chiffres", "L'expédition en chiffres",
                  bullets=["7 nuits | sur place",
                           "4 sites | d'observation",
                           "100 % | de nuits guidées"]),
        new_slide("citation", "Ce que disent les voyageurs",
                  subtitle="« On croit regarder un ciel, et c'est la terre qui bouge. »",
                  bullets=["— Carnet de bord, 2026"]),
        new_slide("titre_contenu", "Prochaines étapes",
                  bullets=["Réserver la période de février",
                           "Préparer les vêtements grand froid",
                           "Recevoir le carnet de voyage"]),
        new_slide("fin", "Bon voyage", "Merci de votre attention."),
    ]),
]
TEMPLATE_BY_NAME = {template["name"]: template for template in TEMPLATES}


def ensure(dossier):
    dossier.data.setdefault(DATA_KEY, [])
    for deck in dossier.data[DATA_KEY]:
        deck.setdefault("id", new_id())
        deck.setdefault("theme", "nuit")
        deck.setdefault("slides", [])
        for slide in deck["slides"]:
            slide.setdefault("layout", "titre_contenu")
            slide.setdefault("bullets", [])
            slide.setdefault("bullets2", [])
            slide.setdefault("note", "")
            slide.setdefault("transition", DEFAULT_TRANSITION)
            slide.setdefault("animation", DEFAULT_ANIMATION)
            if slide.get("layout") not in LAYOUT_LABELS:
                slide["layout"] = "titre_contenu"
            if slide.get("transition") not in TRANSITION_LABELS:
                slide["transition"] = DEFAULT_TRANSITION
            if slide.get("animation") not in ANIMATION_LABELS:
                slide["animation"] = DEFAULT_ANIMATION
    return dossier.data[DATA_KEY]


def all_decks(dossier):
    decks = list(ensure(dossier))
    decks.sort(key=lambda deck: str(deck.get("updated") or ""), reverse=True)
    return decks


def get(dossier, deck_id):
    for deck in ensure(dossier):
        if deck.get("id") == deck_id:
            return deck
    return None


def _touch(deck):
    deck["updated"] = dt.datetime.now().isoformat(timespec="seconds")


def resolve_deck(deck, dossier):
    """Remplace les champs {{societe}}, {{date}}, {{reference}}, {{email}}."""
    company = (dossier.settings.get("company") if dossier else {}) or {}
    values = {
        "societe": str(company.get("name") or ""),
        "date": model.fr_date(model.today()),
        "reference": "",
        "email": str(company.get("email") or ""),
        "ville": str(company.get("city") or ""),
    }

    def replace(value):
        text = str(value or "")
        for key, replacement in values.items():
            text = text.replace("{{%s}}" % key, replacement)
        return text

    for slide in deck.get("slides") or []:
        for key in ("title", "subtitle", "note"):
            slide[key] = replace(slide.get(key))
        for key in ("bullets", "bullets2"):
            slide[key] = [replace(value) for value in (slide.get(key) or [])]
    return deck


def create(dossier, template_id="commercial", title=""):
    """Crée une présentation depuis un modèle (nom ou index)."""
    template = None
    if isinstance(template_id, int):
        template = TEMPLATES[template_id] if 0 <= template_id < len(TEMPLATES) else None
    else:
        template = TEMPLATE_BY_NAME.get(template_id)
    if template:
        deck = new_deck(title or template["name"], template["theme"],
                        [dict(slide, bullets=list(slide.get("bullets") or []),
                              bullets2=list(slide.get("bullets2") or []))
                         for slide in template["slides"]])
    else:
        deck = new_deck(title or "Nouvelle présentation")
    resolve_deck(deck, dossier)
    ensure(dossier).insert(0, deck)
    try:
        dossier.save()
    except Exception:
        pass
    return deck


def save(dossier, deck):
    _touch(deck)
    try:
        dossier.save()
    except Exception:
        pass
    return deck


def duplicate(dossier, deck_id):
    source = get(dossier, deck_id)
    if not source:
        return None
    copy_deck = {
        "id": new_id(), "title": source.get("title", "Présentation") + " (copie)",
        "theme": source.get("theme", "nuit"),
        "slides": [dict(slide, bullets=list(slide.get("bullets") or []),
                        bullets2=list(slide.get("bullets2") or []))
                   for slide in source.get("slides") or []],
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
    }
    ensure(dossier).insert(0, copy_deck)
    try:
        dossier.save()
    except Exception:
        pass
    return copy_deck


def delete(dossier, deck_id):
    deck = get(dossier, deck_id)
    if not deck:
        return False
    ensure(dossier).remove(deck)
    try:
        dossier.save()
    except Exception:
        pass
    return True


# ---------------------------------------------------------------------------
# Dessin : opérations communes à l'aperçu et au PDF
# ---------------------------------------------------------------------------
def _wrap(value, max_width, size, bold=False):
    return dd.wrap_text(str(value or ""), max_width, size, bold) or [""]


def _text_ops(ops, x, y, text, size, bold, color, max_width, line_h,
              anchor="nw", max_lines=8):
    lines = _wrap(text, max_width, size, bold)[:max_lines]
    for index, line in enumerate(lines):
        ops.append(("text", x, y + index * line_h, line, size, bold, color,
                    anchor))
    return y + len(lines) * line_h


def _bullets_ops(ops, x, y, bullets, size, color, max_width, line_h,
                 max_lines=12, prefix="• "):
    count = 0
    for bullet in bullets:
        if not str(bullet).strip():
            continue
        lines = _wrap(str(bullet), max_width - dd.text_width(prefix, size, False),
                      size, False)
        for index, line in enumerate(lines):
            if count >= max_lines:
                return y
            text = (prefix + line) if index == 0 else (" " * len(prefix) + line)
            ops.append(("text", x, y, text, size, False, color, "nw"))
            y += line_h
            count += 1
    return y


def slide_ops(deck, slide, index=0, total=0, footer=""):
    theme = THEMES.get(deck.get("theme"), THEMES["nuit"])
    bg, title_c = theme["bg"], theme["title"]
    text_c, muted, accent = theme["text"], theme["muted"], theme["accent"]
    layout = slide.get("layout", "titre_contenu")
    title = slide.get("title", "")
    subtitle = slide.get("subtitle", "")
    bullets = [value for value in (slide.get("bullets") or []) if str(value).strip()]
    bullets2 = [value for value in (slide.get("bullets2") or []) if str(value).strip()]
    ops = [("rect", 0, 0, SLIDE_W, SLIDE_H, bg)]
    if layout == "titre":
        ops.append(("rect", 0, 0, 14, SLIDE_H, accent))
        y = _text_ops(ops, 70, 160, title, 46, True, title_c, 820, 58)
        if subtitle:
            _text_ops(ops, 70, y + 18, subtitle, 22, False, muted, 800, 30)
        ops.append(("rect", 70, y + 8, 110, 6, accent))
    elif layout == "titre_seulement":
        _text_ops(ops, 480, 205, title or "Titre", 48, True, title_c, 760, 60,
                  anchor="n")
        if subtitle:
            _text_ops(ops, 480, 330, subtitle, 20, False, muted, 760, 28,
                      anchor="n")
        ops.append(("rect", 420, 380, 120, 5, accent))
    elif layout == "section":
        ops = [("rect", 0, 0, SLIDE_W, SLIDE_H, accent)]
        ops.append(("rect", 0, SLIDE_H - 12, SLIDE_W, 12, theme["panel"]))
        _text_ops(ops, 80, 190, title, 42, True, "#FFFFFF", 800, 54, max_lines=3)
        if subtitle:
            _text_ops(ops, 80, 340, subtitle, 20, False, "#FFF3E8", 780, 28)
    elif layout == "fin":
        ops = [("rect", 0, 0, SLIDE_W, SLIDE_H, theme["panel"])]
        ops.append(("rect", 0, 0, SLIDE_W, 10, accent))
        _text_ops(ops, 480, 180, title or "Merci", 54, True, title_c, 760, 66,
                  anchor="n")
        if subtitle:
            _text_ops(ops, 480, 310, subtitle, 22, False, muted, 760, 30,
                      anchor="n")
        ops.append(("rect", 420, 382, 120, 6, accent))
    elif layout == "citation":
        ops.append(("rect", 80, 170, 6, 200, accent))
        _text_ops(ops, 120, 165, "“", 90, True, accent, 80, 80)
        _text_ops(ops, 185, 200, subtitle or title, 26, False, title_c, 680, 36,
                  max_lines=5)
        if subtitle and title:
            _text_ops(ops, 185, 380, title, 18, False, muted, 660, 26)
        elif bullets:
            _text_ops(ops, 185, 380, bullets[0], 18, False, muted, 660, 26)
    elif layout == "chiffres":
        _text_ops(ops, 60, 52, title, 32, True, title_c, 840, 42)
        ops.append(("rect", 60, 104, 90, 6, accent))
        cards = (bullets + ["", "", ""])[:3]
        width = 260.0
        for pos, value in enumerate(cards):
            x = 60 + pos * (width + 25)
            ops.append(("rect", x, 170, width, 220, theme["panel"]))
            ops.append(("rect", x, 170, width, 6, accent))
            if "|" in value:
                number, label = [part.strip() for part in value.split("|", 1)]
            else:
                number, label = value.strip(), ""
            _text_ops(ops, x + 20, 205, number, 40, True, accent, width - 40, 50,
                      max_lines=2)
            _text_ops(ops, x + 20, 300, label, 17, False, text_c, width - 40, 24,
                      max_lines=4)
    elif layout == "comparaison":
        _text_ops(ops, 60, 46, title, 32, True, title_c, 840, 42)
        ops.append(("rect", 60, 98, 90, 6, accent))
        for pos, (heading, values) in enumerate((("Option A", bullets),
                                                  ("Option B", bullets2))):
            x = 60 + pos * 425
            ops.append(("rect", x, 135, 400, 330, theme["panel"]))
            ops.append(("rect", x, 135, 400, 5, accent))
            _text_ops(ops, x + 22, 160, heading, 19, True, title_c, 356, 26)
            _bullets_ops(ops, x + 22, 200, values or [""], 15, text_c, 356, 25,
                         max_lines=8)
    elif layout == "image_texte":
        ops.append(("rect", 55, 95, 400, 350, theme["panel"]))
        ops.append(("rect", 55, 95, 400, 5, accent))
        # Repere d'image : cadre, soleil et relief, dessines avec des rectangles
        # pour rester identiques a l'ecran et dans le PDF.
        ops.append(("rect", 85, 135, 340, 270, theme["bg"]))
        ops.append(("rect", 330, 165, 42, 42, accent))
        ops.append(("rect", 85, 330, 340, 75, theme["panel"]))
        _text_ops(ops, 110, 300, "Image", 15, False, muted, 300, 22)
        _text_ops(ops, 490, 95, title, 30, True, title_c, 405, 40, max_lines=3)
        ops.append(("rect", 490, 215, 80, 5, accent))
        _bullets_ops(ops, 492, 245, bullets, 16, text_c, 410, 27, max_lines=6)
    elif layout == "sommaire":
        _text_ops(ops, 60, 48, title or "Sommaire", 32, True, title_c, 840, 42)
        ops.append(("rect", 60, 100, 90, 6, accent))
        y = 145
        for number, value in enumerate(bullets[:7], 1):
            ops.append(("rect", 62, y - 4, 30, 30, accent))
            ops.append(("text", 77, y + 1, "%02d" % number, 13, True, theme["bg"],
                        "n"))
            _text_ops(ops, 110, y, value, 18, False, text_c, 770, 26,
                      max_lines=2)
            y += 38
    elif layout == "deux_colonnes":
        _text_ops(ops, 60, 50, title, 32, True, title_c, 840, 42)
        ops.append(("rect", 60, 104, 90, 6, accent))
        ops.append(("rect", 477, 150, 1.5, 300, theme["panel"]))
        _bullets_ops(ops, 60, 155, bullets, 18, text_c, 385, 27, max_lines=9)
        _bullets_ops(ops, 505, 155, bullets2 or bullets, 18, text_c, 385, 27,
                     max_lines=9)
    elif layout == "vierge":
        pass
    else:  # titre_contenu
        _text_ops(ops, 60, 50, title, 34, True, title_c, 840, 44, max_lines=2)
        ops.append(("rect", 60, 104, 90, 6, accent))
        if slide.get("gedon_atelier") and subtitle:
            _text_ops(ops, 62, 123, subtitle, 16, False, muted, 820, 22, max_lines=1)
            _bullets_ops(ops, 62, 162, bullets, 20, text_c, 830, 32, max_lines=10)
        else:
            _bullets_ops(ops, 62, 145, bullets, 20, text_c, 830, 32, max_lines=10)
    if footer:
        ops.append(("text", 60, SLIDE_H - 30, footer, 11, False, muted, "nw"))
    if total:
        ops.append(("text", SLIDE_W - 60, SLIDE_H - 30,
                    "%d / %d" % (index + 1, total), 11, False, muted, "ne"))
    return ops


# ---------------------------------------------------------------------------
# Export PDF (16:9, même dessin que l'aperçu)
# ---------------------------------------------------------------------------
def _pdf_color(value):
    return dd._pdf_rgb(value)


def _pdf_escape(value):
    raw = str(value or "").encode("cp1252", "replace")
    return (raw.decode("latin-1").replace("\\", "\\\\")
            .replace("(", "\\(").replace(")", "\\)"))


def slides_to_pdf(deck, company_name=""):
    slides = deck.get("slides") or []
    total = len(slides)
    contents = []
    for index, slide in enumerate(slides):
        ops = slide_ops(deck, slide, index, total, company_name)
        lines = ["q", "1 0 0 1 0 0 cm"]
        for op in ops:
            if op[0] == "rect":
                _kind, x, y, w, h, fill = op
                r, g, b = _pdf_color(fill)
                lines.append("%.3f %.3f %.3f rg" % (r, g, b))
                lines.append("%.2f %.2f %.2f %.2f re f" % (x, SLIDE_H - y - h, w, h))
            elif op[0] == "text":
                _kind, x, y, text, size, bold, color, anchor = op
                if not str(text or "").strip():
                    continue
                width = dd.text_width(text, size, bold)
                if anchor == "ne":
                    x -= width
                elif anchor == "n":
                    x -= width / 2.0
                r, g, b = _pdf_color(color)
                font = "F2" if bold else "F1"
                baseline = SLIDE_H - (float(y) + float(size) * 0.80)
                lines.append("%.3f %.3f %.3f rg" % (r, g, b))
                lines.append("BT /%s %.2f Tf 1 0 0 1 %.2f %.2f Tm (%s) Tj ET"
                             % (font, size, x, baseline, _pdf_escape(text)))
        lines.append("Q")
        contents.append("\n".join(lines))
    return _assemble_pdf(contents, company_name)


def _assemble_pdf(contents, title=""):
    objects = []
    page_count = len(contents)
    font_regular = 3 + page_count * 2
    font_bold = font_regular + 1
    font_italic = font_bold + 1
    kids = " ".join("%d 0 R" % (3 + index * 2) for index in range(page_count))
    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    objects.append("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, page_count))
    for index, content in enumerate(contents):
        page_obj = 3 + index * 2
        content_obj = page_obj + 1
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] "
            "/Resources << /Font << /F1 %d 0 R /F2 %d 0 R /F3 %d 0 R >> >> "
            "/Contents %d 0 R >>"
            % (SLIDE_W, SLIDE_H, font_regular, font_bold, font_italic, content_obj))
        data = content.encode("latin-1", "replace")
        objects.append("<< /Length %d >>\nstream\n%s\nendstream"
                       % (len(data), content))
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                   "/Encoding /WinAnsiEncoding >>")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
                   "/Encoding /WinAnsiEncoding >>")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique "
                   "/Encoding /WinAnsiEncoding >>")
    widths = {1: 0}
    for index, obj in enumerate(objects, 1):
        widths[index] = len(obj.encode("latin-1", "replace"))
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n%s\nendobj\n" % (index, obj)).encode("latin-1", "replace")
    xref = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += ("trailer\n<< /Size %d /Root 1 0 R /Info << /Title (%s) "
            "/Producer (Gestion Plus Présentation) >> >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objects) + 1, _pdf_escape(title or "Présentation"),
               xref)).encode("latin-1", "replace")
    return bytes(out)


def export_pdf(deck, path, company_name=""):
    data = slides_to_pdf(deck, company_name)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


# ---------------------------------------------------------------------------
# Export PowerPoint (.pptx) — OOXML minimal, sans dépendance
# ---------------------------------------------------------------------------
EMU = 12700  # 1 point = 12 700 EMU


def _emu(value):
    return int(round(float(value) * EMU))


def _p(text, size, bold, color, align="l", bullet=False):
    sz = max(600, int(round(float(size) * 100)))
    color = str(color or "#FFFFFF").lstrip("#").upper()[:6]
    align_attr = ' algn="%s"' % align if align in ("l", "r", "c") else ""
    bullet_xml = '<a:buChar char="•"/>' if bullet else "<a:buNone/>"
    return (
        '<a:p><a:pPr%s>%s</a:pPr>'
        '<a:r><a:rPr lang="fr-FR" sz="%d" b="%d" dirty="0">'
        '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>'
        '<a:latin typeface="Segoe UI"/></a:rPr>'
        '<a:t>%s</a:t></a:r></a:p>'
        % (align_attr, bullet_xml, sz, 1 if bold else 0, color,
           xml_escape(str(text or "")))
    )


def _shape_text(shape_id, x, y, w, h, paragraphs, fill=None, line=None):
    fill_xml = ("<a:solidFill><a:srgbClr val=\"%s\"/></a:solidFill>"
                % fill.lstrip("#").upper()) if fill else "<a:noFill/>"
    line_xml = ("<a:ln w=\"%d\"><a:solidFill><a:srgbClr val=\"%s\"/></a:solidFill></a:ln>"
                % (int(line[1] * EMU), line[0].lstrip("#").upper())
                if line else "<a:ln><a:noFill/></a:ln>")
    if not paragraphs:
        paragraphs = [_p("", 12, False, "#FFFFFF")]
    return (
        '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Forme %d"/>'
        '<p:cNvSpPr%s/><p:nvPr/></p:nvSpPr>'
        '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>%s%s</p:spPr>'
        '<p:txBody><a:bodyPr wrap="square" lIns="45720" tIns="27432" '
        'rIns="45720" bIns="27432"><a:noAutofit/></a:bodyPr><a:lstStyle/>%s'
        '</p:txBody></p:sp>'
        % (shape_id, shape_id, ' txBox="1"', _emu(x), _emu(y), _emu(w), _emu(h),
           fill_xml, line_xml, "".join(paragraphs)))


def _slide_xml(deck, slide, index, total, footer=""):
    shapes = []
    shape_id = 2
    for op in slide_ops(deck, slide, index, total, footer):
        if op[0] == "rect":
            _kind, x, y, w, h, fill = op
            shapes.append(_shape_text(shape_id, x, y, w, h, [],
                                      fill=fill))
            shape_id += 1
        elif op[0] == "text":
            _kind, x, y, text, size, bold, color, anchor = op
            if not str(text or "").strip():
                continue
            width = max(80.0, SLIDE_W - x - 40)
            if anchor == "ne":
                width = max(80.0, x)
                x = x - width
            paragraphs = [_p(text, size, bold, color,
                             "r" if anchor == "ne" else
                             ("c" if anchor == "n" else "l"))]
            shapes.append(_shape_text(shape_id, x, y - 4, width,
                                      size * 1.7, paragraphs))
            shape_id += 1
    theme = THEMES.get(deck.get("theme"), THEMES["nuit"])
    bg = theme["bg"].lstrip("#").upper()
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="%s"/></a:solidFill>'
        '<a:effectLst/></p:bgPr></p:bg><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
        % (bg, "".join(shapes)))


def _theme_xml(deck):
    theme = THEMES.get(deck.get("theme"), THEMES["nuit"])
    dk = theme["title"].lstrip("#").upper()
    lt = theme["bg"].lstrip("#").upper()
    accent = theme["accent"].lstrip("#").upper()
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'name="Présentation"><a:themeElements>'
        '<a:clrScheme name="Présentation"><a:dk1><a:srgbClr val="%s"/></a:dk1>'
        '<a:lt1><a:srgbClr val="%s"/></a:lt1><a:dk2><a:srgbClr val="243447"/></a:dk2>'
        '<a:lt2><a:srgbClr val="F4F7FB"/></a:lt2>'
        '<a:accent1><a:srgbClr val="%s"/></a:accent1>'
        '<a:accent2><a:srgbClr val="1F5C4A"/></a:accent2>'
        '<a:accent3><a:srgbClr val="6E2239"/></a:accent3>'
        '<a:accent4><a:srgbClr val="244A6B"/></a:accent4>'
        '<a:accent5><a:srgbClr val="B87916"/></a:accent5>'
        '<a:accent6><a:srgbClr val="46346E"/></a:accent6>'
        '<a:hlink><a:srgbClr val="2F6FED"/></a:hlink>'
        '<a:folHlink><a:srgbClr val="6E2239"/></a:folHlink></a:clrScheme>'
        '<a:fontScheme name="Présentation"><a:majorFont><a:latin typeface="Georgia"/>'
        '<a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/>'
        '<a:cs typeface=""/></a:minorFont></a:fontScheme>'
        '<a:fmtScheme name="Présentation">'
        '<a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/>'
        '</a:solidFill></a:ln><a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/>'
        '</a:solidFill></a:ln><a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/>'
        '</a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle>'
        '<a:effectStyle><a:effectLst/></a:effectStyle>'
        '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
        '</a:fmtScheme></a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/>'
        '</a:theme>' % (dk, lt, accent))


def _master_xml():
    sp_tree = ('<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
               '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
               '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
               '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm>'
               '</p:grpSpPr></p:spTree>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
        '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm>'
        '</p:grpSpPr></p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" '
        'accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" '
        'accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/>'
        '</p:sldLayoutIdLst></p:sldMaster>')


def _layout_xml():
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'type="blank" preserve="1"><p:cSld name="Vierge">'
        '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
        '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm>'
        '</p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        '</p:sldLayout>')


def export_pptx(deck, path, footer=""):
    slides = deck.get("slides") or []
    count = len(slides)
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    for index in range(count):
        content_types.append(
            '<Override PartName="/ppt/slides/slide%d.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'presentationml.slide+xml"/>' % (index + 1))
    content_types.append("</Types>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
            '</Relationships>')
    slide_ids = "".join('<p:sldId id="%d" r:id="rId%d"/>' % (256 + index, index + 2)
                        for index in range(count))
    presentation = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
        '</p:sldMasterIdLst><p:sldIdLst>%s</p:sldIdLst>'
        '<p:sldSz cx="12192000" cy="6858000" type="screen16x9"/>'
        '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>' % slide_ids)
    pres_rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    for index in range(count):
        pres_rels.append(
            '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/slide" Target="slides/slide%d.xml"/>'
            % (index + 2, index + 1))
    pres_rels.append("</Relationships>")
    master_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
                   '</Relationships>')
    layout_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
                   '</Relationships>')
    now = dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><dc:creator>Gestion Plus — Présentation</dc:creator>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created>'
            '<dcterms:modified xsi:type="dcterms:W3CDTF">%s</dcterms:modified>'
            '</cp:coreProperties>' % (xml_escape(deck.get("title", "Présentation")),
                                      now, now))
    app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           '<Application>Gestion Plus Présentation</Application><Company>Gestion Plus</Company>'
           '</Properties>')
    if isinstance(path,(str,bytes,os.PathLike)):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "\n".join(content_types))
        archive.writestr("_rels/.rels", rels)
        archive.writestr("ppt/presentation.xml", presentation)
        archive.writestr("ppt/_rels/presentation.xml.rels", "\n".join(pres_rels))
        archive.writestr("ppt/slideMasters/slideMaster1.xml", _master_xml())
        archive.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels)
        archive.writestr("ppt/slideLayouts/slideLayout1.xml", _layout_xml())
        archive.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", layout_rels)
        archive.writestr("ppt/theme/theme1.xml", _theme_xml(deck))
        for index, slide in enumerate(slides):
            archive.writestr("ppt/slides/slide%d.xml" % (index + 1),
                             _slide_xml(deck, slide, index, count, footer))
            archive.writestr(
                "ppt/slides/_rels/slide%d.xml.rels" % (index + 1),
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/slideLayout" '
                'Target="../slideLayouts/slideLayout1.xml"/></Relationships>')
        archive.writestr("docProps/core.xml", core)
        archive.writestr("docProps/app.xml", app)
    return path
