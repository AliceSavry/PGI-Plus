"""Personal assessment summary."""

from __future__ import annotations

import tkinter as tk

import model
import theme
import widgets
from theme import (
    BORDER,
    CARD,
    FAINT,
    GREEN,
    MUTED,
    ORANGE,
    ORANGE_DARK,
    ORANGE_SOFT,
    PAGE,
    RED,
    SUBTLE,
    TEXT,
    font,
)
from widgets import Card, PageScaffold

PROMPTS = [
    ("works", "Ce qui fonctionne bien", "Points satisfaits, pratiques solides, exemples observés…"),
    ("improve", "Ce qui peut être amélioré", "Non-conformités, fragilités, améliorations repérées…"),
    ("verify", "Ce qu’il me reste à vérifier", "Informations manquantes, personnes à interroger, documents à consulter…"),
    ("proposals", "Mes deux ou trois propositions prioritaires", "Actions concrètes, responsables et échéances…"),
]


def build_bilan(app, parent):
    metrics = model.compute_metrics(app.state)
    sc = PageScaffold(
        app,
        parent,
        "Mon bilan",
        "Ce qui fonctionne, ce qui doit progresser et les priorités à retenir après le diagnostic.",
    )
    theme.button(sc.actions, "Exporter le rapport", app.export_report, kind="primary").pack(side="right", padx=(6, 0))
    theme.button(sc.actions, "Enregistrer", lambda: app.save_now(False), kind="secondary").pack(side="right", padx=4)

    body = sc.content
    columns = tk.Frame(body, bg=PAGE)
    columns.pack(fill="x")
    columns.columnconfigure(0, weight=3)
    columns.columnconfigure(1, weight=2)

    left = Card(columns)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    lb = left.body
    tk.Label(lb, text="Mon bilan", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        lb,
        text="Quelques phrases suffisent. Le bilan est repris dans le rapport exporté.",
        font=font(8),
        bg=CARD,
        fg=FAINT,
        anchor="w",
    ).pack(fill="x", pady=(1, 9))
    texts = {}
    for key, title, hint in PROMPTS:
        widgets.field_label(lb, title).pack(fill="x", pady=(7, 1))
        tk.Label(lb, text=hint, font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
        text = widgets.textbox(lb, height=5, bg=SUBTLE)
        text.pack(fill="x", pady=(2, 0))
        text.insert("1.0", app.state["bilan"].get(key, ""))
        texts[key] = text

        def commit(_event=None, k=key, widget=text):
            app.state["bilan"][k] = widget.get("1.0", "end-1c")
            app.mark_dirty()

        text.bind("<KeyRelease>", commit)
        text.bind("<FocusOut>", commit)

    right = tk.Frame(columns, bg=PAGE)
    right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

    summary = Card(right)
    summary.pack(fill="x")
    sb = summary.body
    tk.Label(sb, text="Synthèse express", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(sb, text="Quelques chiffres à garder en tête.", font=font(8), bg=CARD, fg=FAINT, anchor="w").pack(fill="x", pady=(1, 8))
    rows = [
        ("Avancement", model.pct(metrics["progress"]), ORANGE),
        ("Questions évaluées", f"{metrics['evaluated']} / {metrics['planned']}", TEXT),
        ("Points satisfaits", model.pct(metrics["conformity"]), GREEN),
        ("Non-conformités", str(model.nc_total(metrics)), RED),
        ("Risques prioritaires", str(len(metrics["priority_indices"])), ORANGE_DARK),
        ("Actions proposées", str(metrics["actions_proposed"]), TEXT),
    ]
    for label_text, value, color in rows:
        row = tk.Frame(sb, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label_text, font=font(8), bg=CARD, fg=MUTED, anchor="w").pack(side="left")
        tk.Label(row, text=value, font=(theme.SEMI, 9), bg=CARD, fg=color, anchor="e").pack(side="right")
    tk.Frame(sb, bg=BORDER, height=1).pack(fill="x", pady=(8, 7))
    if metrics["priority_indices"]:
        risk = app.state["risks"][metrics["priority_indices"][0]]
        tk.Label(sb, text="Priorité n°1", font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
        tk.Label(
            sb,
            text=risk.get("title", ""),
            font=(theme.SEMI, 9),
            bg=CARD,
            fg=TEXT,
            anchor="w",
            justify="left",
            wraplength=350,
        ).pack(fill="x")
        tk.Label(
            sb,
            text=f"Maîtrise {risk.get('control')}/5 · gravité {model.risk_gravity(risk)}/5 · criticité {model.risk_criticality(risk)}/25",
            font=font(7),
            bg=CARD,
            fg=MUTED,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))
    else:
        tk.Label(sb, text="Aucun risque prioritaire coté pour l’instant.", font=font(8), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")

    tips = Card(right)
    tips.pack(fill="x", pady=(12, 0))
    tb = tips.body
    tk.Label(tb, text="Pour un bilan utile", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    for line in [
        "Appuyez chaque constat sur un exemple précis.",
        "Distinguez ce qui est observé de ce qui reste à vérifier.",
        "Reliez vos propositions aux non-conformités et aux risques.",
        "Gardez deux ou trois priorités, pas une liste trop longue.",
    ]:
        row = tk.Frame(tb, bg=CARD)
        row.pack(fill="x", pady=2)
        widgets.icon_canvas(row, "check", 11, GREEN, CARD).pack(side="left", padx=(0, 5), pady=2)
        tk.Label(row, text=line, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=350).pack(
            side="left", fill="x", expand=True
        )

    export = Card(right)
    export.pack(fill="x", pady=(12, 0))
    eb = export.body
    tk.Label(eb, text="Partager le diagnostic", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        eb,
        text="Le rapport HTML reprend les indicateurs, les risques prioritaires, le plan d’actions et votre bilan.",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=350,
    ).pack(fill="x", pady=(2, 7))
    theme.button(eb, "Exporter le rapport", app.export_report, kind="secondary", size=8).pack(anchor="w")
    sc.finish()
