"""Guide, rating scales and reference frameworks."""

from __future__ import annotations

import tkinter as tk
import webbrowser

import model
import theme
import widgets
from theme import (
    AMBER,
    AMBER_SOFT,
    BORDER,
    CARD,
    FAINT,
    GREEN,
    MUTED,
    ORANGE,
    ORANGE_DARK,
    ORANGE_SOFT,
    PAGE,
    SUBTLE,
    TEXT,
    font,
)
from widgets import Card, PageScaffold


def build_guide(app, parent):
    metrics = model.compute_metrics(app.state)
    sc = PageScaffold(app, parent, "Guide & échelles", "Mode d’emploi, échelles de cotation et référentiels")
    tabs = tk.Frame(sc.actions, bg=PAGE)
    tabs.pack(side="right")
    for key, label_text in [("start", "Mode d’emploi"), ("scales", "Échelles de cotation"), ("refs", "Référentiels")]:
        active = app.guide_tab == key
        tk.Button(
            tabs,
            text=label_text,
            command=lambda k=key: _set_tab(app, k),
            font=font(8, active),
            bg=ORANGE_SOFT if active else CARD,
            fg=ORANGE_DARK if active else MUTED,
            activebackground=ORANGE_SOFT,
            bd=0,
            relief="flat",
            padx=10,
            pady=4,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=theme.ORANGE_BORDER if active else BORDER,
        ).pack(side="left", padx=2)

    body = sc.content
    if app.guide_tab == "scales":
        _build_scales(body)
    elif app.guide_tab == "refs":
        _build_refs(app, body, metrics)
    else:
        _build_start(app, body)
    sc.finish()


def _set_tab(app, key):
    app.guide_tab = key
    app.reload_current()


def _build_start(app, body):
    intro = Card(body)
    intro.pack(fill="x")
    ib = intro.body
    top = tk.Frame(ib, bg=CARD)
    top.pack(fill="x")
    widgets.icon_tile(top, "book", 34, ORANGE, ORANGE_SOFT).pack(side="left", padx=(0, 10))
    text = tk.Frame(top, bg=CARD)
    text.pack(side="left", fill="x", expand=True)
    tk.Label(text, text="Mon diagnostic qualité : comment commencer ?", font=(theme.SEMI, 13), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        text,
        text="Un premier diagnostic pour observer les pratiques de la PME, sans conclure à une certification.",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
    ).pack(fill="x")
    tk.Label(
        ib,
        text=f"Périmètre actuel : {model.scope_summary(app.state)} · {model.compute_metrics(app.state)['planned']} questions prévues.",
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        padx=9,
        pady=7,
        anchor="w",
    ).pack(fill="x", pady=(10, 0))
    theme.button(ib, "Choisir les périmètres", app.open_scope_modal, kind="secondary", size=8).pack(anchor="w", pady=(7, 0))

    steps = Card(body)
    steps.pack(fill="x", pady=(12, 0))
    sb = steps.body
    widgets.section_header(sb, "Les cinq étapes", "Une séance se conduit périmètre par périmètre.")
    for i, step in enumerate(model.CONSIGNES_STEPS, 1):
        row = tk.Frame(sb, bg=SUBTLE)
        row.pack(fill="x", pady=2)
        num = tk.Canvas(row, width=24, height=24, bg=SUBTLE, highlightthickness=0)
        num.pack(side="left", padx=(8, 8), pady=7)
        num.create_oval(1, 1, 23, 23, fill=ORANGE_SOFT, outline="")
        num.create_text(12, 12, text=str(i), font=(theme.SEMI, 8), fill=ORANGE_DARK)
        tk.Label(row, text=step, font=font(8), bg=SUBTLE, fg=TEXT, anchor="w", justify="left", wraplength=920).pack(
            side="left", fill="x", expand=True, padx=(0, 10), pady=6
        )
    tk.Label(
        sb,
        text="Étudiez un scope à la fois. Les 25 questions communes se remplissent une seule fois et servent aussi lors de l’étude des autres scopes.",
        font=font(7),
        bg=SUBTLE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=920,
        padx=10,
        pady=7,
    ).pack(fill="x", pady=(4, 0))

    statuses = Card(body)
    statuses.pack(fill="x", pady=(12, 0))
    stb = statuses.body
    widgets.section_header(stb, "Quel statut choisir ?", "Le statut alimente la synthèse ; le constat documente la réponse.")
    for status, description in [
        ("Conforme", "Le point vérifié est satisfait sur les situations observées. Donnez un exemple précis."),
        ("NC mineure", "Un écart ponctuel ou limité est observé. Décrivez ce qui manque et vérifiez la qualification avec votre enseignant."),
        ("NC majeure", "Un écart important ou une défaillance du fonctionnement est observé. Cette qualification doit être discutée avec votre enseignant."),
        ("Amélioration", "Le point est satisfait, mais vous repérez une possibilité d’amélioration."),
        ("Non évalué", "Vous n’avez pas encore vérifié, ou les informations sont insuffisantes."),
        ("Non applicable", "La question ne concerne pas l’activité étudiée. Expliquez pourquoi dans votre constat."),
    ]:
        info = model.STATUS_INFO[status]
        row = tk.Frame(stb, bg=CARD)
        row.pack(fill="x", pady=2)
        theme.badge(row, status, info["fg"], info["bg"], size=7).pack(side="left", anchor="n", pady=2)
        tk.Label(row, text=description, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=850).pack(
            side="left", fill="x", expand=True, padx=(8, 0)
        )

    tips = Card(body)
    tips.pack(fill="x", pady=(12, 0))
    tb = tips.body
    widgets.section_header(tb, "Chercher une preuve", "Observation, entretien précis ou document accessible.")
    for tip in model.EVIDENCE_TIPS:
        row = tk.Frame(tb, bg=CARD)
        row.pack(fill="x", pady=2)
        widgets.icon_canvas(row, "check", 13, GREEN, CARD).pack(side="left", padx=(0, 6), anchor="n", pady=2)
        tk.Label(row, text=tip, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=900).pack(
            side="left", fill="x", expand=True
        )

    shortcuts = Card(body)
    shortcuts.pack(fill="x", pady=(12, 0))
    shb = shortcuts.body
    widgets.section_header(shb, "Raccourcis et navigation", "Tout se fait aussi à la souris ; ces raccourcis font gagner du temps.")
    for keys, description in [
        ("Tab", "Passer au champ de saisie suivant (Maj+Tab revient au précédent)."),
        ("Ctrl+S", "Enregistrer le diagnostic en cours."),
        ("F1", "Ouvrir ce guide depuis n’importe quel écran."),
        ("Damier", "Ouvrir les actions rapides du bandeau : nouveau diagnostic, risque, objectif, export."),
        ("Ctrl+F", "Placer le curseur dans la recherche globale du bandeau."),
        ("Entrée", "Afficher les résultats de la recherche, groupés par dossier, risque, DUERP et question."),
        ("Échap", "Fermer une fenêtre, un aperçu ou les actions rapides."),
    ]:
        row = tk.Frame(shb, bg=CARD)
        row.pack(fill="x", pady=2)
        theme.badge(row, keys, TEXT, SUBTLE, size=8).pack(side="left", anchor="n", pady=1)
        tk.Label(
            row,
            text=description,
            font=font(8),
            bg=CARD,
            fg=MUTED,
            anchor="w",
            justify="left",
            wraplength=800,
        ).pack(side="left", fill="x", expand=True, padx=(8, 0))

    brief = Card(body)
    brief.pack(fill="x", pady=(12, 0))
    bb = brief.body
    widgets.section_header(
        bb,
        "Objectifs de l’activité 2.3",
        "La fiche de cadrage du classeur (feuille masquée Feuil8), conservée pour ne rien perdre du document.",
    )
    tk.Label(
        bb,
        text="Mise en œuvre d’une démarche de gestion des risques de la PME",
        font=(theme.SEMI, 9),
        bg=SUBTLE,
        fg=TEXT,
        anchor="w",
        padx=10,
        pady=7,
    ).pack(fill="x", pady=(0, 4))
    for item in [
        "T.2.3.1. Identification des risques",
        "T.2.3.2. Conduite d’une veille relative à la réglementation et à la certification",
        "T.2.3.3. Identification des obligations légales",
        "T.2.3.4. Analyse, évaluation des risques et alertes éventuelles des dirigeants de la PME",
        "T.2.3.5. Proposition d’actions correctrices",
        "T.2.3.6. Mise en œuvre, diffusion et suivi des actions validées",
    ]:
        row = tk.Frame(bb, bg=CARD)
        row.pack(fill="x", pady=1)
        widgets.icon_canvas(row, "check", 12, GREEN, CARD).pack(side="left", padx=(2, 7), anchor="n", pady=2)
        tk.Label(row, text=item, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=900).pack(
            side="left", fill="x", expand=True
        )

    disclaimer = tk.Frame(body, bg=AMBER_SOFT, highlightthickness=1, highlightbackground="#fde68a")
    disclaimer.pack(fill="x", pady=(12, 0))
    tk.Label(
        disclaimer,
        text=model.DISCLAIMER,
        font=font(8),
        bg=AMBER_SOFT,
        fg="#92400e",
        anchor="w",
        justify="left",
        wraplength=980,
        padx=12,
        pady=8,
    ).pack(fill="x")


def _build_scales(body):
    _scale_card(
        body,
        "Échelle de fréquence (F)",
        "Fréquence historique d’apparition du dommage, en entreprise et dans des conditions similaires. Sources : historique interne, retour d’expérience externe et veille.",
        [(str(v), label, desc) for v, label, desc in model.FREQUENCIES],
        "orange",
    )
    _scale_card(
        body,
        "Échelle de gravité globale (G)",
        "La gravité globale est le maximum des trois dimensions. Si au moins deux dimensions atteignent 3 et que le maximum reste inférieur à 5, un point de co-gravité est ajouté (plafond : 5).",
        [(str(v), label, desc) for v, label, desc in model.GRAVITIES],
        "red",
    )
    _scale_card(
        body,
        "Gravité sociale et humaine",
        "Conséquences sur les salariés, mais aussi sur les clients, les usagers ou les tiers.",
        [(str(v), label, desc) for v, label, desc in model.SOCIAL],
        "blue",
    )
    _scale_card(
        body,
        "Gravité économique",
        "Au-delà des pertes financières : interruption d’activité, perte de clientèle, rupture d’approvisionnement, trésorerie.",
        [(str(v), label, desc) for v, label, desc in model.ECONOMIC],
        "orange",
    )
    thresholds = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    thresholds.pack(fill="x", pady=(10, 0))
    inner = tk.Frame(thresholds, bg=SUBTLE)
    inner.pack(fill="x", padx=12, pady=8)
    tk.Label(inner, text="Repères chiffrés — perte financière annuelle", font=(theme.SEMI, 9), bg=SUBTLE, fg=TEXT, anchor="w").pack(fill="x")
    for v, text in model.FINANCIAL_THRESHOLDS:
        tk.Label(inner, text=f"Niveau {v}  ·  {text}", font=font(8), bg=SUBTLE, fg=MUTED, anchor="w").pack(fill="x", pady=1)
    tk.Label(inner, text="Ces seuils sont à adapter à la PME et à son chiffre d’affaires.", font=font(7), bg=SUBTLE, fg=FAINT, anchor="w").pack(fill="x", pady=(3, 0))

    _scale_card(
        body,
        "Gravité environnementale",
        "Étendue des dommages, durée, réversibilité et moyens nécessaires à la remise en état.",
        [(str(v), label, desc) for v, label, desc in model.ENVIRONMENTAL],
        "green",
    )
    _scale_card(
        body,
        "Échelle de maîtrise du risque (M)",
        "Mesures de prévention, de protection ou de contrôle identifiées, appliquées et vérifiées.",
        [(str(v), label, desc) for v, label, desc in model.CONTROL],
        "green",
    )
    _scale_card(
        body,
        "Échelle de criticité",
        "Criticité = fréquence × gravité globale. Le classeur utilise des seuils de 1 à 25.",
        [
            ("25", "Critique", "Criticité 25 / 25 : le risque est à traiter en priorité."),
            ("15 – 20", "Majeur", "Criticité majeure : action rapide et maîtrise à renforcer."),
            ("8 – 12", "Important", "Criticité importante : à suivre et à documenter."),
            ("3 – 6", "Faible", "Criticité faible : surveillance normale."),
            ("1 – 2", "Mineur", "Criticité mineure : risque résiduel."),
        ],
        "red",
    )


def _scale_card(body, title, subtitle, rows, tone):
    colors = {
        "orange": (ORANGE_DARK, ORANGE_SOFT),
        "red": ("#b91c1c", "#fef2f2"),
        "blue": ("#1d4ed8", "#eff6ff"),
        "green": ("#15803d", "#f0fdf4"),
    }
    fg, soft = colors.get(tone, (MUTED, SUBTLE))
    card = Card(body)
    card.pack(fill="x", pady=(0, 10))
    b = card.body
    widgets.section_header(b, title, subtitle)
    tk.Frame(b, bg=BORDER, height=1).pack(fill="x", pady=(7, 4))
    for number, label_text, desc in rows:
        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=number, font=(theme.SEMI, 9), bg=soft, fg=fg, width=6, padx=5, pady=3).pack(side="left", anchor="n")
        tk.Label(row, text=label_text, font=(theme.SEMI, 8), bg=CARD, fg=TEXT, width=20, anchor="w", wraplength=190, justify="left").pack(
            side="left", padx=(8, 8), anchor="n"
        )
        tk.Label(row, text=desc, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=700).pack(
            side="left", fill="x", expand=True, anchor="n"
        )


def _build_refs(app, body, metrics):
    intro = Card(body)
    intro.pack(fill="x")
    ib = intro.body
    widgets.section_header(
        ib,
        "Référentiels associés",
        "Les questions rapprochent les pratiques observées des référentiels. Un point peut être associé à plusieurs référentiels.",
    )
    tk.Label(
        ib,
        text=model.DISCLAIMER,
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        padx=10,
        pady=7,
        anchor="w",
        justify="left",
        wraplength=960,
    ).pack(fill="x", pady=(8, 0))

    for scope in model.SCOPES:
        fs = next(f for f in metrics["frameworks"] if f["scope"] == scope["key"])
        card = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        card.pack(fill="x", pady=(10, 0))
        strip = tk.Frame(card, bg=scope["color"], width=4)
        strip.pack(side="left", fill="y")
        b = tk.Frame(card, bg=CARD)
        b.pack(fill="both", expand=True, padx=14, pady=11)
        top = tk.Frame(b, bg=CARD)
        top.pack(fill="x")
        widgets.icon_tile(top, "book", 30, scope["color"], scope["soft"]).pack(side="left", padx=(0, 9))
        title = tk.Frame(top, bg=CARD)
        title.pack(side="left", fill="x", expand=True)
        tk.Label(title, text=scope["key"], font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(title, text=scope["desc"], font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=620).pack(fill="x")
        link = tk.Button(
            top,
            text="Ouvrir la page officielle  ↗",
            command=lambda u=scope["url"]: webbrowser.open_new_tab(u),
            font=font(8),
            bg=CARD,
            fg=scope["color"],
            activebackground=CARD,
            activeforeground=scope["color"],
            bd=0,
            relief="flat",
            cursor="hand2",
            padx=0,
        )
        link.pack(side="right", anchor="n")
        meta = tk.Frame(b, bg=SUBTLE)
        meta.pack(fill="x", pady=(9, 0))
        for col, (label_text, value) in enumerate(
            [
                ("Questions liées", str(fs["planned"])),
                ("Évaluées", str(fs["evaluated"])),
                ("Documentées", str(fs["documented"])),
                ("Points satisfaits", model.pct(fs["score"])),
            ]
        ):
            box = tk.Frame(meta, bg=SUBTLE)
            box.pack(side="left", fill="x", expand=True, padx=8, pady=6)
            tk.Label(box, text=value, font=(theme.SEMI, 12), bg=SUBTLE, fg=scope["color"], anchor="w").pack(fill="x")
            tk.Label(box, text=label_text, font=font(7), bg=SUBTLE, fg=MUTED, anchor="w").pack(fill="x")
