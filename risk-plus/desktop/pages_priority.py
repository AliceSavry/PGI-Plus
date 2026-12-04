"""Priority risk ranking."""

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
from widgets import Card, PageScaffold, make_clickable


def build_priority(app, parent):
    metrics = model.compute_metrics(app.state)
    sc = PageScaffold(
        app,
        parent,
        "Risques prioritaires",
        "Classés par maîtrise croissante puis gravité décroissante. Les douze premiers admissibles sont retenus.",
    )
    theme.button(sc.actions, "Exporter", app.export_report, kind="secondary").pack(side="right", padx=4)

    include = tk.BooleanVar(value=app.state["meta"].get("include_examples", True))

    def toggle_include():
        app.state["meta"]["include_examples"] = include.get()
        app.mark_dirty()
        app.reload_current()

    widgets.check_row(
        sc.actions,
        "Inclure les exemples",
        include,
        command=toggle_include,
        bg=PAGE,
        fg=MUTED,
        size=8,
    ).pack(side="right", padx=(0, 10))

    body = sc.content
    cards = tk.Frame(body, bg=PAGE)
    cards.pack(fill="x")
    for i in range(3):
        cards.columnconfigure(i, weight=1, uniform="prio")
    _small_metric(cards, 0, "Risques admissibles", str(metrics["admissible_count"]), "titres, F, G et M renseignés", ORANGE, ORANGE_SOFT).grid(
        row=0, column=0, sticky="nsew", padx=(0, 6)
    )
    _small_metric(cards, 1, "Risques retenus", str(len(metrics["priority_indices"])), "sur 12 places maximum", RED, "#fef2f2").grid(
        row=0, column=1, sticky="nsew", padx=6
    )
    _small_metric(cards, 2, "Exclus du classement", str(max(0, metrics["risks_total"] - metrics["admissible_count"])), "incomplets ou exemples exclus", MUTED, SUBTLE).grid(
        row=0, column=2, sticky="nsew", padx=(6, 0)
    )

    method = Card(body)
    method.pack(fill="x", pady=(12, 0))
    mb = method.body
    tk.Label(mb, text="Comment le classement est calculé", font=(theme.SEMI, 10), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        mb,
        text=model.PRIORITY_RULE + " La priorité pondérée vaut (F × G / 25) × ((5 − M) / 5).",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=980,
    ).pack(fill="x", pady=(2, 0))

    if not metrics["priority_indices"]:
        widgets.empty_state(
            body,
            "star",
            "Aucun risque prioritaire",
            "Cotez un risque avec sa fréquence, ses trois gravités et son niveau de maîtrise pour le faire entrer dans le classement.",
            "Aller à l’analyse des risques",
            lambda: app.navigate("risks"),
        ).pack(fill="x", pady=(12, 0))
    else:
        header = tk.Frame(body, bg=PAGE)
        header.pack(fill="x", pady=(14, 4))
        tk.Label(header, text="Classement des risques prioritaires", font=(theme.SEMI, 11), bg=PAGE, fg=TEXT, anchor="w").pack(side="left")
        tk.Label(header, text=f"{len(metrics['priority_indices'])} retenu(s)", font=font(8), bg=PAGE, fg=FAINT).pack(side="right")
        for rank, idx in enumerate(metrics["priority_indices"], 1):
            r = app.state["risks"][idx]
            level = model.risk_level(model.risk_criticality(r))
            row = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            row.pack(fill="x", pady=3)
            strip = tk.Frame(row, bg=level["bar"], width=4)
            strip.pack(side="left", fill="y")
            inner = tk.Frame(row, bg=CARD)
            inner.pack(fill="x", padx=12, pady=9)
            rank_canvas = tk.Canvas(inner, width=36, height=36, bg=CARD, highlightthickness=0)
            rank_canvas.pack(side="left", padx=(0, 10))
            rank_canvas.create_oval(2, 2, 34, 34, fill=level["bg"], outline="")
            rank_canvas.create_text(18, 18, text=str(rank), font=(theme.SEMI, 12), fill=level["fg"])
            text = tk.Frame(inner, bg=CARD)
            text.pack(side="left", fill="x", expand=True)
            top = tk.Frame(text, bg=CARD)
            top.pack(fill="x")
            tk.Label(top, text=r.get("title", "(sans titre)"), font=(theme.SEMI, 10), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
            if r.get("title", "").startswith("EX"):
                theme.badge(top, "Exemple", "#92400e", "#fef3c7", size=6).pack(side="left", padx=(6, 0))
            tk.Label(text, text=r.get("category", ""), font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
            meta = tk.Frame(text, bg=CARD)
            meta.pack(fill="x", pady=(4, 0))
            p = model.risk_priority(r)
            widgets.progress(meta, p or 0, ORANGE, width=150, height=5, bg=CARD).pack(side="left")
            tk.Label(meta, text=f"priorité {model.pct(p)}", font=font(7), bg=CARD, fg=MUTED).pack(side="left", padx=(6, 0))
            theme.badge(meta, f"Maîtrise {r.get('control')}/5", MUTED, SUBTLE, size=6).pack(side="left", padx=(10, 0))
            theme.badge(meta, f"Gravité {model.risk_gravity(r)}/5", MUTED, SUBTLE, size=6).pack(side="left", padx=4)
            theme.badge(meta, f"Fréquence {r.get('frequency')}/5", MUTED, SUBTLE, size=6).pack(side="left")
            right = tk.Frame(inner, bg=CARD)
            right.pack(side="right")
            theme.badge(right, level["label"], level["fg"], level["bg"], size=7).pack(side="right")
            theme.badge(right, f"C {model.risk_criticality(r)} / 25", MUTED, SUBTLE, size=7).pack(side="right", padx=(0, 4))
            make_clickable(row, lambda rid=r["id"]: app.open_risk(rid))
    sc.finish()


def _small_metric(parent, column, title, value, sub, accent, soft):
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    inner = tk.Frame(card, bg=CARD)
    inner.pack(fill="both", expand=True, padx=14, pady=12)
    top = tk.Frame(inner, bg=CARD)
    top.pack(fill="x")
    widgets.icon_tile(top, "star" if column == 1 else ("warning" if column == 2 else "check"), 28, accent, soft).pack(side="left", padx=(0, 8))
    tk.Label(top, text=title, font=font(8), bg=CARD, fg=MUTED, anchor="w").pack(side="left")
    tk.Label(inner, text=value, font=(theme.SEMI, 22), bg=CARD, fg=TEXT, anchor="w").pack(fill="x", pady=(3, 0))
    tk.Label(inner, text=sub, font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
    return card
