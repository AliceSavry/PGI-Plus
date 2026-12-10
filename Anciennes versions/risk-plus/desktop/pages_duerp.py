"""DUERP — document unique d'évaluation des risques professionnels."""

from __future__ import annotations

import os
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import model
import runtime_paths
import theme
import widgets
from theme import (
    AMBER,
    AMBER_SOFT,
    BORDER,
    CARD,
    FAINT,
    GREEN,
    GREEN_SOFT,
    MUTED,
    ORANGE,
    ORANGE_DARK,
    ORANGE_SOFT,
    PAGE,
    RED,
    RED_SOFT,
    SUBTLE,
    TEXT,
    VIOLET,
    VIOLET_SOFT,
    font,
)
from widgets import Card, PageScaffold, ScrollFrame, icon_canvas, icon_tile, make_clickable

TABS = [
    ("overview", "Vue d'ensemble"),
    ("evaluation", "Évaluation des risques"),
    ("actions", "Prévention"),
    ("compliance", "Conformité & preuves"),
]


def build_duerp(app, parent):
    data = model.compute_duerp(app.state)
    dossier = app.active_dossier()
    effectif = data["effectif"]
    sc = PageScaffold(
        app,
        parent,
        "DUERP",
        f"Document unique · {dossier.get('name','')} · {effectif} salarié(s) · mise à jour {data['last_update'] or 'à renseigner'}",
    )
    theme.button(sc.actions, "+  Nouveau risque", lambda: open_risk_editor(app), kind="primary").pack(side="right")
    theme.button(sc.actions, "Exporter le DUERP", app.export_duerp, kind="secondary").pack(side="right", padx=6)

    body = sc.content
    _tabbar(app, body, data)
    host = tk.Frame(body, bg=PAGE)
    host.pack(fill="both", expand=True)
    tab = app.duerp_tab
    if tab == "evaluation":
        _evaluation(app, host, data)
    elif tab == "actions":
        _actions(app, host, data)
    elif tab == "compliance":
        _compliance(app, host, data)
    else:
        _overview(app, host, data)
    sc.finish()


def _tabbar(app, parent, data):
    bar = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    bar.pack(fill="x", pady=(0, 12))
    for key, label in TABS:
        active = app.duerp_tab == key
        btn = tk.Frame(bar, bg=CARD if not active else ORANGE_SOFT, cursor="hand2")
        btn.pack(side="left", fill="y")
        if active:
            tk.Frame(btn, bg=ORANGE, height=3).pack(fill="x", side="top")
        inner = tk.Frame(btn, bg=CARD if not active else ORANGE_SOFT)
        inner.pack(padx=13, pady=8)
        label_text = label
        if key == "evaluation":
            label_text = f"{label}  {len(data['risks'])}"
        elif key == "actions":
            label_text = f"{label}  {len(data['actions'])}"
        elif key == "compliance":
            label_text = f"{label}  {data['compliance']*100:.0f} %"
        tk.Label(
            inner,
            text=label_text,
            font=font(9, active),
            bg=CARD if not active else ORANGE_SOFT,
            fg=ORANGE_DARK if active else MUTED,
        ).pack()
        for w in (btn, inner):
            w.bind("<Button-1>", lambda e, k=key: _set_tab(app, k), add="+")
        for child in inner.winfo_children():
            child.bind("<Button-1>", lambda e, k=key: _set_tab(app, k), add="+")


def _set_tab(app, key):
    app.duerp_tab = key
    app.reload_current()


def _status_badge(parent, item):
    styles = {
        "done": ("Documenté", "#15803d", "#f0fdf4"),
        "todo": ("À compléter", "#b45309", "#fffbeb"),
        "na": ("Non applicable", "#64748b", "#f1f5f9"),
        "watch": ("En veille", "#2563eb", "#eff6ff"),
    }
    label, fg, bg = styles.get(item.get("status"), styles["todo"])
    theme.badge(parent, label, fg, bg, size=7).pack(side="left")


# ----------------------------------------------------------------- overview
def _overview(app, parent, data):
    if data["todo_items"]:
        alert = tk.Frame(parent, bg=AMBER_SOFT, highlightthickness=1, highlightbackground="#F1D6A4")
        alert.pack(fill="x", pady=(0, 12))
        inner = tk.Frame(alert, bg=AMBER_SOFT)
        inner.pack(fill="x", padx=14, pady=10)
        icon_tile(inner, "warning", 32, AMBER, "#FBE7BD").pack(side="left", padx=(0, 10))
        text = tk.Frame(inner, bg=AMBER_SOFT)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(
            text,
            text=f"{len(data['todo_items'])} point(s) de conformité à compléter",
            font=(theme.SEMI, 9),
            bg=AMBER_SOFT,
            fg="#7A4F0B",
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            text,
            text=" · ".join(item["label"] for item in data["todo_items"][:3]),
            font=font(8),
            bg=AMBER_SOFT,
            fg="#8A5A18",
            anchor="w",
        ).pack(fill="x")
        theme.button(inner, "Voir la conformité", lambda: _set_tab(app, "compliance"), kind="secondary", size=8).pack(side="right")

    kpis = tk.Frame(parent, bg=PAGE)
    kpis.pack(fill="x")
    for i in range(4):
        kpis.columnconfigure(i, weight=1, uniform="dkpi")
    cards = [
        ("shield", "Risques évalués", str(len(data["risks"])), f"{data['units_covered']}/{len(data['units'])} unité(s) couverte(s)", ORANGE, ORANGE_SOFT, None),
        ("warning", "Criticité élevée", str(data["high_count"]), f"{data['counts'].get('Critique', 0)} critique(s) · {data['counts'].get('Élevé', 0)} élevé(s)", RED, RED_SOFT, None),
        ("checklist", "Actions de prévention", str(len(data["actions"])), f"{data['done_actions']} réalisée(s) · {data['late_count']} en retard", GREEN, GREEN_SOFT, (data["done_actions"] / len(data["actions"])) if data["actions"] else None),
        ("file_check", "Conformité suivie", f"{data['compliance']*100:.0f} %", f"{data['compliance_done']}/{data['compliance_count']} points documentés", "#2F6FED", "#EAF1FF", data["compliance"]),
    ]
    for i, (icon, title, value, sub, accent, soft, frac) in enumerate(cards):
        widgets.stat_card(kpis, icon, title, value, sub, accent, soft, frac).grid(
            row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6)
        )

    row = tk.Frame(parent, bg=PAGE)
    row.pack(fill="x", pady=(14, 0))
    row.columnconfigure(0, weight=2, uniform="drow")
    row.columnconfigure(1, weight=3, uniform="drow")
    _severity_card(row, data).grid(row=0, column=0, sticky="nsew", padx=(0, 7))
    _top_risks_card(app, row, data).grid(row=0, column=1, sticky="nsew", padx=(7, 0))

    _legal_strip(app, parent, data).pack(fill="x", pady=(14, 0))
    _method_card(parent, data).pack(fill="x", pady=(14, 0))


def _severity_card(parent, data):
    card = Card(parent)
    body = card.body
    widgets.section_header(body, "Répartition de la criticité", "Fréquence × gravité, de 1 à 25.")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 7))
    total = max(1, len(data["risks"]))
    for band in model.DUERP_BANDS:
        count = data["counts"].get(band["label"], 0)
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=4)
        dot = tk.Canvas(row, width=8, height=8, bg=CARD, highlightthickness=0)
        dot.pack(side="left", padx=(0, 6))
        dot.create_oval(1, 1, 7, 7, fill=band["bar"], outline="")
        tk.Label(row, text=band["label"], font=(theme.SEMI, 8), bg=CARD, fg=TEXT, width=10, anchor="w").pack(side="left")
        tk.Label(row, text=f"{band['min']}–{band['max']}", font=font(7), bg=CARD, fg=FAINT, width=6, anchor="w").pack(side="left")
        tk.Label(row, text=str(count), font=(theme.SEMI, 9), bg=CARD, fg=TEXT, width=3, anchor="e").pack(side="right")
        widgets.progress(row, count / total, band["bar"], width=105, height=5, bg=CARD).pack(side="right", padx=(0, 8))
    if data["unscored"]:
        tk.Label(
            body,
            text=f"{data['unscored']} risque(s) sans cotation.",
            font=font(7),
            bg=AMBER_SOFT,
            fg="#7A4F0B",
            padx=8,
            pady=4,
            anchor="w",
        ).pack(fill="x", pady=(7, 0))
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(7, 6))
    remaining = data["high_count"]
    tk.Label(
        body,
        text=f"{remaining} risque(s) à criticité élevée à traiter en priorité.",
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        padx=9,
        pady=6,
        anchor="w",
    ).pack(fill="x")
    return card


def _top_risks_card(app, parent, data):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(body, "Risques à traiter en priorité", "Les scores les plus élevés du DUERP.")
    theme.link_button(actions, "Ouvrir l'évaluation  →", lambda: _set_tab(app, "evaluation")).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 4))
    rows = data["risk_rows"][:6]
    if not rows:
        widgets.empty_state(
            body,
            "shield",
            "Aucun risque dans le DUERP",
            "Créez une unité de travail et ajoutez les dangers identifiés sur le terrain.",
            "Créer un risque",
            lambda: open_risk_editor(app),
        ).pack(fill="x", pady=8)
        return card
    for row in rows:
        risk = row["risk"]
        level = row["level"]
        line = tk.Frame(body, bg=CARD, cursor="hand2")
        line.pack(fill="x", pady=3)
        strip = tk.Frame(line, bg=level["bar"], width=3)
        strip.pack(side="left", fill="y")
        inner = tk.Frame(line, bg=CARD)
        inner.pack(side="left", fill="x", expand=True, padx=(8, 0), pady=3)
        top = tk.Frame(inner, bg=CARD)
        top.pack(fill="x")
        tk.Label(top, text=model.duerp_unit_name(app.state, risk["unit_id"]), font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(side="left")
        theme.badge(top, f"{row['score']} · {level['label']}", level["fg"], level["bg"], size=6).pack(side="right")
        tk.Label(inner, text=risk.get("title", "Sans titre"), font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w", justify="left", wraplength=560).pack(fill="x")
        tk.Label(inner, text=risk.get("family", ""), font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
        make_clickable(line, lambda rid=risk["id"]: _open_existing_risk(app, rid))
    return card


def _legal_strip(app, parent, data):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(
        body,
        "Votre DUERP face au Code du travail",
        "Obligatoire dès le premier salarié · conservation 40 ans · textes vérifiés en 2026.",
    )
    theme.link_button(actions, "Guide & textes  →", lambda: _set_tab(app, "compliance")).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 8))
    grid = tk.Frame(body, bg=CARD)
    grid.pack(fill="x")
    for i in range(3):
        grid.columnconfigure(i, weight=1, uniform="legal")
    items = [
        ("users", "Travailleurs associés", "Le CSE est consulté sur le DUERP et ses mises à jour. Les travailleurs contribuent à l'évaluation.", "L4121-3", ORANGE, ORANGE_SOFT),
        ("calendar", "Mise à jour", f"Au moins chaque année dès 11 salariés, et à chaque changement important. Effectif actuel : {data['effectif']}.", "R4121-2", "#2F6FED", "#EAF1FF"),
        ("file_check", "Programme annuel", "Détaillé à partir de 50 salariés : mesures, conditions, indicateurs, coût, ressources, calendrier.", "L4121-3-1", VIOLET, VIOLET_SOFT),
    ]
    for i, (icon, title, text, article, color, soft) in enumerate(items):
        box = tk.Frame(grid, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
        box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 5, 0 if i == 2 else 5))
        inner = tk.Frame(box, bg=SUBTLE)
        inner.pack(fill="both", expand=True, padx=10, pady=9)
        top = tk.Frame(inner, bg=SUBTLE)
        top.pack(fill="x")
        icon_canvas(top, icon, 15, color, SUBTLE).pack(side="left", padx=(0, 5))
        tk.Label(top, text=title, font=(theme.SEMI, 8), bg=SUBTLE, fg=TEXT).pack(side="left")
        theme.badge(top, article, color, soft, size=6).pack(side="right")
        tk.Label(inner, text=text, font=font(7), bg=SUBTLE, fg=MUTED, anchor="w", justify="left", wraplength=300).pack(fill="x", pady=(4, 0))
    return card


def _method_card(parent, data):
    card = Card(parent)
    body = card.body
    widgets.section_header(body, "Méthode d'évaluation", "Une cotation simple, traçable et compréhensible par tous.")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 7))
    text = (
        "Chaque danger est rattaché à une unité de travail. La fréquence d'exposition et la gravité sont cotées de 1 à 5 ; "
        "leur produit donne une criticité de 1 à 25. Après la mesure de prévention, le risque résiduel est réévalué. "
        "Cette méthode est une aide à la décision : elle ne remplace ni l'observation des situations réelles, ni l'avis du service de prévention et de santé au travail."
    )
    tk.Label(body, text=text, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=1050).pack(fill="x")
    tk.Label(
        body,
        text=f"Méthode enregistrée : {data.get('method','') or 'à compléter'}",
        font=font(7),
        bg=SUBTLE,
        fg=FAINT,
        padx=9,
        pady=5,
        anchor="w",
    ).pack(fill="x", pady=(7, 0))
    return card


def app_method(data):
    return data.get("method", "") if isinstance(data, dict) else ""


# --------------------------------------------------------------- evaluation
def _evaluation(app, parent, data):
    bar = tk.Frame(parent, bg=PAGE)
    bar.pack(fill="x", pady=(0, 8))
    chips = tk.Frame(bar, bg=PAGE)
    chips.pack(side="left", fill="x", expand=True)
    _unit_chip(app, chips, "Toutes", None)
    for unit in data["units"]:
        _unit_chip(app, chips, f"{unit['name']} · {unit.get('effectif',0)}", unit["id"])
    theme.button(bar, "Gérer les unités", lambda: manage_units(app), kind="secondary", size=8).pack(side="right", padx=4)
    theme.button(bar, "+  Risque", lambda: open_risk_editor(app, unit_id=app.duerp_unit), kind="primary", size=8).pack(side="right")

    columns = tk.Frame(parent, bg=PAGE)
    columns.pack(fill="both", expand=True)
    columns.columnconfigure(0, minsize=470)
    columns.columnconfigure(1, weight=1)
    list_card = Card(columns)
    list_card.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
    detail_host = tk.Frame(columns, bg=PAGE)
    detail_host.grid(row=0, column=1, sticky="nsew", padx=(7, 0))

    body = list_card.body
    head = tk.Frame(body, bg=CARD)
    head.pack(fill="x")
    tk.Label(head, text="Registre des risques", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
    tk.Label(head, text=f"{len(data['risks'])}", font=font(8), bg=CARD, fg=FAINT).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(7, 7))
    search = widgets.PlaceholderEntry(
        body,
        "Rechercher un danger, une famille, une situation…",
        font=font(9),
        bg=SUBTLE,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ORANGE,
    )
    search.pack(fill="x", ipady=5)
    search.set_value(app.duerp_query)
    tk.Label(body, text="Filtrer par criticité", font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x", pady=(5, 2))
    sev_var = tk.StringVar(value=app.duerp_severity)
    ttk.Combobox(
        body,
        textvariable=sev_var,
        values=["Toutes", "Critique", "Élevé", "Modéré", "Faible", "Non coté"],
        state="readonly",
        style="App.TCombobox",
        font=font(8),
    ).pack(fill="x", pady=(0, 7))
    list_host = tk.Frame(body, bg=CARD)
    list_host.pack(fill="x")
    selected = {"id": app.selected_duerp_risk}

    def render_detail():
        for child in detail_host.winfo_children():
            child.destroy()
        risk = next((r for r in data["risks"] if r["id"] == selected["id"]), None)
        if risk is None and data["risks"]:
            risk = data["risks"][0]
            selected["id"] = risk["id"]
        if risk is None:
            card = Card(detail_host)
            card.pack(fill="both", expand=True)
            widgets.empty_state(
                card.body,
                "shield",
                "Aucun risque sélectionné",
                "Créez un risque, rattachez-le à une unité de travail et cotez-le.",
                "Créer un risque",
                lambda: open_risk_editor(app),
            ).pack(fill="x", pady=12)
            return
        app.selected_duerp_risk = risk["id"]
        _risk_detail(app, detail_host, risk, data, render_detail)

    def render_list():
        for child in list_host.winfo_children():
            child.destroy()
        query = search.real_value().strip().lower()
        sev = sev_var.get()
        shown = 0
        for row in data["risk_rows"]:
            risk = row["risk"]
            if app.duerp_unit is not None and risk["unit_id"] != app.duerp_unit:
                continue
            if sev != "Toutes" and row["level"]["label"] != sev:
                continue
            hay = f"{risk.get('title','')} {risk.get('family','')} {risk.get('situation','')}".lower()
            if query and query not in hay:
                continue
            _risk_row(app, list_host, risk, row, selected["id"], lambda rid: _select_risk(rid, selected, render_list, render_detail))
            shown += 1
        if shown == 0:
            widgets.empty_state(
                list_host,
                "shield",
                "Aucun risque dans ce filtre",
                "Ajoutez un danger ou modifiez la recherche.",
                "Créer un risque",
                lambda: open_risk_editor(app, unit_id=app.duerp_unit),
            ).pack(fill="x", pady=10)
        else:
            tk.Label(list_host, text=f"{shown} risque(s) affiché(s)", font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x", pady=(6, 0))
        app.duerp_query = search.real_value()
        app.duerp_severity = sev
        app.current_scroll = None

    search.bind("<KeyRelease>", lambda e: render_list())
    sev_var.trace_add("write", lambda *_: render_list())
    render_list()
    render_detail()


def _unit_chip(app, parent, label, unit_id):
    active = app.duerp_unit == unit_id
    btn = tk.Button(
        parent,
        text=label,
        command=lambda: _set_unit(app, unit_id),
        font=font(8, active),
        bg=ORANGE_SOFT if active else CARD,
        fg=ORANGE_DARK if active else MUTED,
        activebackground=ORANGE_SOFT if active else SUBTLE,
        activeforeground=ORANGE_DARK if active else TEXT,
        bd=0,
        relief="flat",
        padx=9,
        pady=4,
        cursor="hand2",
        highlightthickness=1,
        highlightbackground=ORANGE if active else BORDER,
    )
    btn.pack(side="left", padx=(0, 4))


def _set_unit(app, unit_id):
    app.duerp_unit = unit_id
    app.reload_current()


def _select_risk(risk_id, selected, render_list, render_detail):
    selected["id"] = risk_id
    render_list()
    render_detail()


def _risk_row(app, parent, risk, row, selected_id, on_click):
    active = risk["id"] == selected_id
    level = row["level"]
    frame = tk.Frame(
        parent,
        bg=ORANGE_SOFT if active else CARD,
        highlightthickness=1,
        highlightbackground=ORANGE if active else BORDER,
        cursor="hand2",
    )
    frame.pack(fill="x", pady=2)
    strip = tk.Frame(frame, bg=level["bar"], width=3)
    strip.pack(side="left", fill="y")
    inner = tk.Frame(frame, bg=frame.cget("bg"))
    inner.pack(fill="both", expand=True, padx=8, pady=6)
    top = tk.Frame(inner, bg=frame.cget("bg"))
    top.pack(fill="x")
    tk.Label(top, text=model.duerp_risk_ref(app.state, risk["id"]), font=(theme.SEMI, 7), bg=frame.cget("bg"), fg=FAINT).pack(side="left")
    tk.Label(top, text=model.duerp_unit_name(app.state, risk["unit_id"]), font=font(7), bg=frame.cget("bg"), fg=MUTED).pack(side="left", padx=5)
    theme.badge(top, level["label"], level["fg"], level["bg"], size=6).pack(side="right")
    tk.Label(
        inner,
        text=risk.get("title", "(sans titre)"),
        font=(theme.SEMI, 8),
        bg=frame.cget("bg"),
        fg=TEXT,
        anchor="w",
        justify="left",
        wraplength=390,
    ).pack(fill="x", pady=(2, 0))
    meta = tk.Frame(inner, bg=frame.cget("bg"))
    meta.pack(fill="x", pady=(3, 0))
    tk.Label(meta, text=risk.get("family", ""), font=font(7), bg=frame.cget("bg"), fg=MUTED, anchor="w").pack(side="left")
    theme.badge(meta, f"F {risk.get('frequency') or '—'} × G {risk.get('gravity') or '—'} = {row['score'] or '—'}", MUTED, SUBTLE, size=6).pack(side="right")
    make_clickable(frame, lambda rid=risk["id"]: on_click(rid))


def _risk_detail(app, parent, risk, data, refresh):
    row = next((r for r in data["risk_rows"] if r["risk"]["id"] == risk["id"]), {"score": None, "level": model.duerp_level(None), "residual": None})
    level = row["level"]
    residual = row["residual"]
    card = Card(parent)
    card.pack(fill="both", expand=True)
    body = card.body
    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    left = tk.Frame(top, bg=CARD)
    left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text=f"{model.duerp_risk_ref(app.state, risk['id'])} · {model.duerp_unit_name(app.state, risk['unit_id'])}", font=font(8), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
    tk.Label(left, text=risk.get("title", "(sans titre)"), font=(theme.SEMI, 14), bg=CARD, fg=TEXT, anchor="w", justify="left", wraplength=500).pack(fill="x", pady=(2, 1))
    tk.Label(left, text=risk.get("family", ""), font=font(8), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")

    buttons = tk.Frame(top, bg=CARD)
    buttons.pack(side="right", anchor="n")
    theme.button(buttons, "Modifier", lambda: open_risk_editor(app, risk), kind="secondary", size=8).pack(side="right")
    widgets.icon_button(buttons, "trash", lambda: _delete_risk(app, risk), CARD, SUBTLE, RED, 26, "Supprimer").pack(side="right", padx=4)

    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(10, 9))
    scores = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    scores.pack(fill="x")
    for i, (label, value, note) in enumerate(
        [
            ("Fréquence", risk.get("frequency") or "—", "1 · très rare à 5 · très fréquent"),
            ("Gravité", risk.get("gravity") or "—", "1 · négligeable à 5 · catastrophique"),
            ("Criticité", row["score"] or "—", f"{level['label']} · produit F × G"),
            ("Résiduel", residual if residual is not None else "—", "après les mesures"),
        ]
    ):
        box = tk.Frame(scores, bg=SUBTLE)
        box.grid(row=0, column=i, sticky="nsew", padx=10, pady=8)
        scores.columnconfigure(i, weight=1, uniform="score")
        tk.Label(box, text=label.upper(), font=(theme.SEMI, 7), bg=SUBTLE, fg=FAINT, anchor="w").pack(fill="x")
        value_label = tk.Label(box, text=str(value), font=(theme.SEMI, 18), bg=SUBTLE, fg=TEXT, anchor="w")
        value_label.pack(fill="x")
        tk.Label(box, text=note, font=font(6), bg=SUBTLE, fg=MUTED, anchor="w").pack(fill="x")
        if label == "Criticité" and row["score"] is not None:
            theme.badge(box, level["label"], level["fg"], level["bg"], size=6).pack(anchor="w", pady=(2, 0))

    _detail_text(body, "Situation d'exposition", risk.get("situation", ""))
    _detail_text(body, "Maîtrise existante", risk.get("existing", ""))
    _detail_text(body, "Prévention et protection", risk.get("prevention", ""))
    extra = tk.Frame(body, bg=CARD)
    extra.pack(fill="x", pady=(8, 0))
    tk.Label(extra, text=f"Impact différencié : {risk.get('sex_impact','Non différencié')}", font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(side="left")
    if risk.get("c2p"):
        theme.badge(extra, "Exposition C2P", "#2563eb", "#eff6ff", size=6).pack(side="left", padx=6)
    theme.badge(extra, risk.get("status", "À évaluer"), "#475569", "#f1f5f9", size=6).pack(side="right")

    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(10, 8))
    foot = tk.Frame(body, bg=CARD)
    foot.pack(fill="x")
    tk.Label(
        foot,
        text=f"Responsable : {risk.get('owner','').strip() or 'à désigner'}   ·   Échéance : {risk.get('deadline','').strip() or 'à fixer'}",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
    ).pack(side="left")
    linked = [a for a in data["actions"] if a.get("risk_id") == risk["id"]]
    theme.button(foot, f"Action liée ({len(linked)})", lambda: _open_action_for_risk(app, risk["id"]), kind="secondary", size=8).pack(side="right")


def _detail_text(parent, title, text):
    box = tk.Frame(parent, bg=CARD)
    box.pack(fill="x", pady=(8, 0))
    tk.Label(box, text=title.upper(), font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
    tk.Label(
        box,
        text=text.strip() or "À compléter.",
        font=font(8),
        bg=CARD,
        fg=TEXT if text.strip() else FAINT,
        anchor="w",
        justify="left",
        wraplength=520,
    ).pack(fill="x", pady=(1, 0))


def _open_existing_risk(app, risk_id):
    risk = next((r for r in app.state["duerp"]["risks"] if r["id"] == risk_id), None)
    if risk:
        open_risk_editor(app, risk)


def _open_action_for_risk(app, risk_id):
    app.duerp_tab = "actions"
    app.reload_current()
    _open_action_after = lambda: open_action_editor(app, risk_id=risk_id)
    app.root.after(60, _open_action_after)


# ------------------------------------------------------------------ actions
def _actions(app, parent, data):
    head = Card(parent)
    head.pack(fill="x")
    body = head.body
    if data["pap_required"]:
        title = "Programme annuel de prévention"
        subtitle = "Obligatoire à partir de 50 salariés : mesures, conditions d'exécution, indicateurs, coût, ressources et calendrier (L4121-3-1 III 1°)."
    else:
        title = "Actions de prévention et de protection"
        subtitle = "Sous 50 salariés, ces actions sont consignées dans le DUERP (L4121-3-1 III 2°). Elles restent la preuve de la démarche."
    widgets.section_header(body, title, subtitle)
    toolbar = tk.Frame(body, bg=CARD)
    toolbar.pack(fill="x", pady=(8, 0))
    theme.button(toolbar, "+  Nouvelle action", lambda: open_action_editor(app), kind="primary", size=8).pack(side="right")
    theme.button(toolbar, "Générer les actions manquantes", lambda: _generate_actions(app), kind="secondary", size=8).pack(side="right", padx=6)
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 8))

    stats = tk.Frame(body, bg=CARD)
    stats.pack(fill="x", pady=(0, 4))
    for i, (label, value, color) in enumerate(
        [
            ("Actions au registre", len(data["actions"]), TEXT),
            ("Réalisées", data["done_actions"], GREEN),
            ("Ouvertes", data["open_actions"], ORANGE_DARK),
            ("En retard", data["late_count"], RED if data["late_count"] else MUTED),
            ("Budget estimé", f"{data['budget_total']:,.0f} €".replace(",", " "), TEXT),
        ]
    ):
        box = tk.Frame(stats, bg=CARD)
        box.pack(side="left", padx=(0, 24))
        tk.Label(box, text=label.upper(), font=(theme.SEMI, 6), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
        tk.Label(box, text=str(value), font=(theme.SEMI, 13), bg=CARD, fg=color, anchor="w").pack(fill="x")

    if not data["actions"]:
        empty = Card(parent)
        empty.pack(fill="x", pady=(10, 0))
        widgets.empty_state(
            empty.body,
            "checklist",
            "Aucune action de prévention",
            "Ajoutez une mesure, un responsable et une échéance. Vous pouvez aussi générer une action depuis chaque risque qui a déjà une prévention écrite.",
            "Nouvelle action",
            lambda: open_action_editor(app),
        ).pack(fill="x")
        return

    order = {"Échéance dépassée": 0, "En retard": 0, "À compléter": 1, "À faire": 1, "En cours": 2, "Réalisée": 3, "Abandonnée": 4}
    actions_sorted = sorted(data["actions"], key=lambda a: (order.get(model.duerp_action_check(a)[0], 5), a.get("deadline", "")))
    for action in actions_sorted:
        _action_row(app, parent, action)


def _action_row(app, parent, action):
    status = model.duerp_action_check(action)
    risk = next((r for r in app.state["duerp"]["risks"] if r["id"] == action.get("risk_id")), None)
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER, cursor="hand2")
    card.pack(fill="x", pady=(6, 0))
    strip = tk.Frame(card, bg=status[1], width=3)
    strip.pack(side="left", fill="y")
    inner = tk.Frame(card, bg=CARD)
    inner.pack(side="left", fill="x", expand=True, padx=10, pady=8)
    top = tk.Frame(inner, bg=CARD)
    top.pack(fill="x")
    theme.badge(top, status[0], status[1], status[2], size=6).pack(side="left")
    theme.badge(top, action.get("kind", "Prévention"), MUTED, SUBTLE, size=6).pack(side="left", padx=4)
    tk.Label(top, text=model.duerp_risk_ref(app.state, action.get("risk_id")) if risk else "Sans risque lié", font=font(7), bg=CARD, fg=FAINT).pack(side="right")
    tk.Label(inner, text=action.get("measure", ""), font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w", justify="left", wraplength=980).pack(fill="x", pady=(3, 0))
    if risk:
        tk.Label(inner, text=f"Risque lié : {widgets.truncate(risk.get('title',''), 90)}", font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
    meta = tk.Frame(inner, bg=CARD)
    meta.pack(fill="x", pady=(3, 0))
    for text in [
        f"Responsable : {action.get('owner','') or '—'}",
        f"Échéance : {action.get('deadline','') or '—'}",
        f"Coût : {action.get('budget','') or '—'}",
        f"Indicateur : {action.get('indicator','') or '—'}",
    ]:
        tk.Label(meta, text=text, font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(side="left", padx=(0, 14))
    if action.get("resources", "").strip():
        tk.Label(
            inner,
            text=f"Ressources : {action.get('resources','')}",
            font=font(7),
            bg=CARD,
            fg=FAINT,
            anchor="w",
            justify="left",
            wraplength=980,
        ).pack(fill="x")
    make_clickable(card, lambda a=action: open_action_editor(app, a))


def _generate_actions(app):
    created = model.duerp_ensure_actions(app.state)
    if created:
        app.mark_dirty()
        app.toast(f"{created} action(s) générée(s) depuis les risques")
        app.reload_current()
    else:
        app.toast("Tous les risques ont déjà une action de prévention")


# --------------------------------------------------------------- compliance
def _compliance(app, parent, data):
    hero = Card(parent)
    hero.pack(fill="x")
    body = hero.body
    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    left = tk.Frame(top, bg=CARD)
    left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text="Suivi de conformité du DUERP", font=(theme.SEMI, 14), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        left,
        text=f"{data['compliance_done']} point(s) documenté(s) sur {data['compliance_count']} applicables · {data['watch_count']} point(s) en veille.",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
    ).pack(fill="x", pady=(2, 0))
    right = tk.Frame(top, bg=CARD)
    right.pack(side="right", anchor="n")
    theme.button(right, "Mettre à jour le DUERP", lambda: open_update_editor(app), kind="primary", size=8).pack(side="right")
    theme.button(right, "Enregistrer une version", lambda: open_version_editor(app), kind="secondary", size=8).pack(side="right", padx=4)
    theme.button(right, "Dupliquer", lambda: open_duplicate_duerp(app), kind="secondary", size=8).pack(side="right", padx=4)
    theme.button(right, "Modifier le dossier", app.open_dossier_modal, kind="secondary", size=8).pack(side="right", padx=4)
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(9, 8))
    score_row = tk.Frame(body, bg=CARD)
    score_row.pack(fill="x")
    tk.Label(score_row, text=f"{data['compliance']*100:.0f} %", font=(theme.SEMI, 26), bg=CARD, fg=ORANGE_DARK).pack(side="left")
    widgets.progress(score_row, data["compliance"], ORANGE, width=260, height=8, bg=CARD).pack(side="left", padx=10, pady=(8, 0))
    tk.Label(
        score_row,
        text="Un pourcentage de points documentés, pas une certification légale.",
        font=font(7),
        bg=CARD,
        fg=FAINT,
    ).pack(side="left", padx=8)
    _applicability(body, data)

    cols = tk.Frame(parent, bg=PAGE)
    cols.pack(fill="x", pady=(14, 0))
    cols.columnconfigure(0, weight=3, uniform="comp")
    cols.columnconfigure(1, weight=2, uniform="comp")
    checklist = Card(cols)
    checklist.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
    _checklist(app, checklist.body, data)
    right_col = tk.Frame(cols, bg=PAGE)
    right_col.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
    _principles_card(app, right_col, data).pack(fill="x")
    _versions_card(app, right_col, data).pack(fill="x", pady=(12, 0))
    _participation_card(app, right_col, data).pack(fill="x", pady=(12, 0))
    _sources_card(parent).pack(fill="x", pady=(14, 0))


def _applicability(parent, data):
    strip = tk.Frame(parent, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    strip.pack(fill="x", pady=(10, 0))
    inner = tk.Frame(strip, bg=SUBTLE)
    inner.pack(fill="x", padx=10, pady=7)
    effectif = data["effectif"]
    parts = [
        ("Effectif", f"{effectif} salarié(s)", "#2F6FED"),
        ("Mise à jour annuelle", "Oui" if effectif >= model.ANNUAL_UPDATE_THRESHOLD else "Pas d'obligation annuelle", ORANGE_DARK if effectif >= 11 else MUTED),
        ("CSE", "Consultation requise" if data["cse_required"] else "Pas de CSE obligatoire", VIOLET if data["cse_required"] else MUTED),
        ("Programme annuel", "Requis" if data["pap_required"] else "Liste d'actions dans le DUERP", "#B87916" if data["pap_required"] else MUTED),
        ("Conservation", "40 ans", GREEN),
    ]
    for i, (label, value, color) in enumerate(parts):
        box = tk.Frame(inner, bg=SUBTLE)
        box.pack(side="left", padx=(0 if i == 0 else 18, 0))
        tk.Label(box, text=label.upper(), font=(theme.SEMI, 6), bg=SUBTLE, fg=FAINT, anchor="w").pack(fill="x")
        tk.Label(box, text=value, font=(theme.SEMI, 8), bg=SUBTLE, fg=color, anchor="w").pack(fill="x")


def _checklist(app, body, data):
    widgets.section_header(body, "Obligations et preuves", "Chaque point renvoie à un article du Code du travail.")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 5))
    for item in data["compliance_items"]:
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=3)
        icon = {"done": "check", "todo": "warning", "na": "close", "watch": "clock"}.get(item["status"], "warning")
        color = {"done": GREEN, "todo": AMBER, "na": FAINT, "watch": "#2F6FED"}.get(item["status"], AMBER)
        icon_canvas(row, icon, 15, color, CARD).pack(side="left", padx=(0, 7), pady=(4, 0), anchor="n")
        text = tk.Frame(row, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        line = tk.Frame(text, bg=CARD)
        line.pack(fill="x")
        tk.Label(line, text=item["label"], font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
        theme.badge(line, item["source"], MUTED, SUBTLE, size=6).pack(side="left", padx=5)
        _status_badge(line, item)
        tk.Label(text, text=item["detail"], font=font(7), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=560).pack(fill="x")
        if item["status"] != "na":
            theme.link_button(row, "Renseigner", lambda k=item["key"]: open_evidence_editor(app, k)).pack(side="right", padx=(4, 0))
    return body


def _principles_card(app, parent, data):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(body, "Neuf principes de prévention", "L4121-2")
    theme.link_button(actions, "Évaluer  →", lambda: open_principles_editor(app)).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 5))
    for p in model.DUERP_PRINCIPLES:
        item = app.state["duerp"]["principles"].get(p["key"], {})
        status = item.get("status", "Non examiné")
        color, bg = {
            "En place": ("#15803d", "#f0fdf4"),
            "À améliorer": ("#b45309", "#fffbeb"),
            "Non applicable": ("#64748b", "#f1f5f9"),
        }.get(status, ("#64748b", "#f1f5f9"))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=p["number"], font=(theme.SEMI, 7), bg=CARD, fg=FAINT, width=2).pack(side="left")
        tk.Label(row, text=p["label"], font=font(7), bg=CARD, fg=TEXT, anchor="w", justify="left", wraplength=290).pack(side="left", fill="x", expand=True)
        theme.badge(row, status, color, bg, size=6).pack(side="right")
    return card


def _versions_card(app, parent, data):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(body, "Versions conservées", "40 ans · L4121-3-1 V ; R4121-4")
    theme.link_button(actions, "Ajouter  →", lambda: open_version_editor(app)).pack(side="right")
    theme.link_button(actions, "Dupliquer  →", lambda: open_duplicate_duerp(app)).pack(side="right", padx=(0, 12))
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 5))
    for v in data["versions"][-5:][::-1]:
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=v.get("label", ""), font=(theme.SEMI, 8), bg=CARD, fg=TEXT, width=12, anchor="w").pack(side="left")
        tk.Label(row, text=v.get("date", ""), font=font(7), bg=CARD, fg=MUTED, width=10, anchor="w").pack(side="left")
        tk.Label(row, text=widgets.truncate(v.get("reason", ""), 32), font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(side="left", fill="x", expand=True)
        if v.get("file"):
            widgets.icon_button(row, "download", lambda f=v.get("file"): _open_file(app, f), CARD, SUBTLE, MUTED, 20, "Ouvrir la copie").pack(side="right")
    return card


def _participation_card(app, parent, data):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(body, "Participation & consultation", "Travailleurs, CSE, service de prévention.")
    theme.link_button(actions, "Renseigner  →", lambda: open_participation_editor(app)).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 5))
    p = app.state["duerp"]["participation"]
    c = app.state["duerp"]["cse"]
    s = app.state["duerp"]["spst"]
    for label, value, done in [
        ("Travailleurs associés", f"{p.get('workers_date','')} · {p.get('workers_method','') or 'à compléter'}", p.get("workers_done")),
        ("CSE consulté", f"{c.get('date','')} · {c.get('notes','') or 'à compléter'}", c.get("consulted")),
        ("Service de prévention", f"{s.get('date','')} · {s.get('name','') or 'à compléter'}", s.get("transmitted")),
    ]:
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=3)
        icon_canvas(row, "check" if done else "warning", 13, GREEN if done else AMBER, CARD).pack(side="left", padx=(0, 6), pady=(2, 0), anchor="n")
        text = tk.Frame(row, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=label, font=(theme.SEMI, 7), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(text, text=value or "À compléter", font=font(7), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=310).pack(fill="x")
    return card


def _sources_card(parent):
    card = Card(parent)
    body = card.body
    widgets.section_header(body, "Textes de référence", "Vérifiés le 27/11/2026. Consultez toujours la version en vigueur.")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 6))
    grid = tk.Frame(body, bg=CARD)
    grid.pack(fill="x")
    for i in range(2):
        grid.columnconfigure(i, weight=1, uniform="src")
    for idx, source in enumerate(model.DUERP_LEGAL["sources"]):
        box = tk.Frame(grid, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
        box.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=(0 if idx % 2 == 0 else 6, 0), pady=3)
        inner = tk.Frame(box, bg=SUBTLE)
        inner.pack(fill="x", padx=9, pady=6)
        top = tk.Frame(inner, bg=SUBTLE)
        top.pack(fill="x")
        tk.Label(top, text=source["article"], font=(theme.SEMI, 8), bg=SUBTLE, fg=TEXT, anchor="w").pack(side="left")
        link = tk.Button(
            top,
            text="Legifrance ↗",
            command=lambda u=source["url"]: webbrowser.open_new_tab(u),
            font=font(6),
            bg=SUBTLE,
            fg=ORANGE_DARK,
            activebackground=SUBTLE,
            activeforeground=ORANGE,
            bd=0,
            relief="flat",
            cursor="hand2",
            padx=0,
            pady=0,
        )
        link.pack(side="right")
        tk.Label(inner, text=source["label"], font=font(7), bg=SUBTLE, fg=MUTED, anchor="w").pack(fill="x", pady=(1, 0))
        tk.Label(inner, text=source["summary"], font=font(6), bg=SUBTLE, fg=FAINT, anchor="w", justify="left", wraplength=480).pack(fill="x", pady=(1, 0))
    tk.Label(
        body,
        text=model.DUERP_DISCLAIMER,
        font=font(7),
        bg=AMBER_SOFT,
        fg="#7A4F0B",
        padx=9,
        pady=6,
        anchor="w",
        justify="left",
        wraplength=1050,
    ).pack(fill="x", pady=(8, 0))
    return card


def _open_file(app, path):
    if not path or not os.path.exists(path):
        app.toast("La copie de cette version n'est plus disponible")
        return
    try:
        runtime_paths.open_path(path)
    except Exception as exc:
        app.toast(f"Ouverture impossible : {exc}")


# ------------------------------------------------------------------- modals
def _scroll_form(app, win, width=820, height=760):
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    scroll = ScrollFrame(body, bg=PAGE)
    scroll.pack(fill="both", expand=True)
    form = tk.Frame(scroll.inner, bg=PAGE)
    form.pack(fill="x")
    return body, form, scroll


def _field(parent, label, var, hint=None, width=32, row=None, col=0, span=1):
    box = tk.Frame(parent, bg=PAGE)
    if row is None:
        box.pack(fill="x", pady=4)
    else:
        box.grid(row=row, column=col, columnspan=span, sticky="ew", padx=(0, 8), pady=4)
    tk.Label(box, text=label, font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x")
    entry = tk.Entry(
        box,
        textvariable=var,
        width=width,
        font=font(9),
        bg=CARD,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ORANGE,
    )
    entry.pack(fill="x", ipady=5)
    if hint:
        tk.Label(box, text=hint, font=font(6), bg=PAGE, fg=FAINT, anchor="w").pack(fill="x")
    return entry


def _text_field(parent, label, text, height=3, hint=None):
    box = tk.Frame(parent, bg=PAGE)
    box.pack(fill="x", pady=4)
    tk.Label(box, text=label, font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x")
    widget = widgets.textbox(box, height=height, bg=CARD)
    widget.pack(fill="x")
    widget.insert("1.0", text or "")
    if hint:
        tk.Label(box, text=hint, font=font(6), bg=PAGE, fg=FAINT, anchor="w").pack(fill="x")
    return widget


def _combo_field(parent, label, var, values, width=28, row=None, col=0, span=1, inline=False):
    box = tk.Frame(parent, bg=PAGE)
    if row is not None:
        box.grid(row=row, column=col, columnspan=span, sticky="ew", padx=(0, 8), pady=4)
    elif inline:
        box.pack(side="left", padx=(0, 10), pady=4)
    else:
        box.pack(fill="x", pady=4)
    tk.Label(box, text=label, font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x")
    combo = ttk.Combobox(box, textvariable=var, values=values, state="readonly", width=width, style="App.TCombobox", font=font(9))
    combo.pack(fill="x", ipady=2)
    return combo


def _modal_buttons(form, on_save, on_cancel, save_text="Enregistrer"):
    buttons = tk.Frame(form, bg=PAGE)
    buttons.pack(fill="x", pady=(12, 0))
    theme.button(buttons, "Annuler", on_cancel).pack(side="left")
    theme.button(buttons, save_text, on_save, kind="primary").pack(side="right")
    return buttons


def _unit_label(units):
    return {f"{u['name']} · {u.get('effectif',0)}": u["id"] for u in units}


def open_risk_editor(app, risk=None, unit_id=None):
    editing = risk is not None
    risk = risk or {
        "id": app.state["duerp"]["next_risk_id"],
        "unit_id": unit_id or (app.state["duerp"]["units"][0]["id"] if app.state["duerp"]["units"] else 1),
        "family": model.DUERP_FAMILIES[0],
        "title": "",
        "situation": "",
        "frequency": None,
        "gravity": None,
        "sex_impact": "Non différencié",
        "existing": "",
        "prevention": "",
        "residual_frequency": None,
        "residual_gravity": None,
        "owner": "",
        "deadline": "",
        "status": "À évaluer",
        "c2p": False,
    }
    win = app._modal("Modifier le risque" if editing else "Nouveau risque DUERP", 900, 840)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Fiche de risque" if editing else "Nouveau risque", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        body,
        text="Rattachez le danger à une unité de travail, décrivez la situation réelle puis cotez fréquence et gravité.",
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=830,
    ).pack(fill="x", pady=(2, 6))
    scroll = ScrollFrame(body, bg=PAGE)
    scroll.pack(fill="both", expand=True)
    form = tk.Frame(scroll.inner, bg=PAGE)
    form.pack(fill="x")

    units = {f"{u['name']} · {u.get('effectif',0)}": u["id"] for u in app.state["duerp"]["units"]}
    current_unit = next((label for label, uid in units.items() if uid == risk["unit_id"]), next(iter(units), "Unité principale · 0"))
    unit_var = tk.StringVar(value=current_unit)
    family_var = tk.StringVar(value=risk.get("family", model.DUERP_FAMILIES[0]))
    title_var = tk.StringVar(value=risk.get("title", ""))
    freq_var = tk.StringVar(value="—" if risk.get("frequency") is None else str(risk["frequency"]))
    grav_var = tk.StringVar(value="—" if risk.get("gravity") is None else str(risk["gravity"]))
    sex_var = tk.StringVar(value=risk.get("sex_impact", "Non différencié"))
    rfreq_var = tk.StringVar(value="—" if risk.get("residual_frequency") is None else str(risk["residual_frequency"]))
    rgrav_var = tk.StringVar(value="—" if risk.get("residual_gravity") is None else str(risk["residual_gravity"]))
    owner_var = tk.StringVar(value=risk.get("owner", ""))
    deadline_var = tk.StringVar(value=risk.get("deadline", ""))
    status_var = tk.StringVar(value=risk.get("status", "À évaluer"))
    c2p_var = tk.BooleanVar(value=bool(risk.get("c2p")))

    pair = tk.Frame(form, bg=PAGE)
    pair.pack(fill="x")
    left = tk.Frame(pair, bg=PAGE)
    right = tk.Frame(pair, bg=PAGE)
    left.pack(side="left", fill="x", expand=True, padx=(0, 8))
    right.pack(side="left", fill="x", expand=True, padx=(8, 0))
    _combo_field(left, "Unité de travail", unit_var, list(units), width=34)
    _combo_field(right, "Famille de risque", family_var, model.DUERP_FAMILIES, width=34)
    _field(form, "Intitulé du danger / risque *", title_var, "Ex. Chute depuis l'escalier de la réserve", width=70)
    situation = _text_field(form, "Situation d'exposition", risk.get("situation", ""), 3, "Décrivez le poste, la fréquence, les personnes et le lieu. Restez factuel.")
    existing = _text_field(form, "Maîtrise existante", risk.get("existing", ""), 2, "Protections collectives, consignes, formation, maintenance déjà en place.")

    score_box = tk.Frame(form, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    score_box.pack(fill="x", pady=(8, 4))
    inner = tk.Frame(score_box, bg=SUBTLE)
    inner.pack(fill="x", padx=10, pady=8)
    tk.Label(inner, text="Cotation", font=(theme.SEMI, 9), bg=SUBTLE, fg=TEXT).pack(anchor="w")
    score_line = tk.Frame(inner, bg=SUBTLE)
    score_line.pack(fill="x", pady=(4, 0))
    _combo_field(score_line, "Fréquence d'exposition (1–5)", freq_var, ["—"] + [str(i) for i in range(1, 6)], width=10, inline=True)
    _combo_field(score_line, "Gravité (1–5)", grav_var, ["—"] + [str(i) for i in range(1, 6)], width=10, inline=True)
    score_label = tk.Label(score_line, text="", font=(theme.SEMI, 14), bg=SUBTLE, fg=TEXT)
    score_label.pack(side="left", padx=(24, 0), pady=(18, 0))

    def update_score(*_):
        score = model.duerp_score(None if freq_var.get() == "—" else freq_var.get(), None if grav_var.get() == "—" else grav_var.get())
        if score is None:
            score_label.configure(text="—", fg=FAINT)
            return
        level = model.duerp_level(score)
        score_label.configure(text=f"{score} / 25  ·  {level['label']}", fg=level["fg"])

    freq_var.trace_add("write", update_score)
    grav_var.trace_add("write", update_score)
    update_score()

    _combo_field(form, "Impact différencié selon le sexe", sex_var, model.DUERP_SEX_VALUES, width=34)
    prevention = _text_field(form, "Prévention et protection à mettre en œuvre", risk.get("prevention", ""), 3, "Décrivez la mesure, le responsable et le résultat attendu.")
    residual = tk.Frame(form, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    residual.pack(fill="x", pady=(6, 4))
    rinner = tk.Frame(residual, bg=SUBTLE)
    rinner.pack(fill="x", padx=10, pady=8)
    tk.Label(rinner, text="Risque résiduel après les mesures (facultatif)", font=(theme.SEMI, 8), bg=SUBTLE, fg=TEXT).pack(anchor="w")
    rline = tk.Frame(rinner, bg=SUBTLE)
    rline.pack(fill="x", pady=(3, 0))
    _combo_field(rline, "Fréquence résiduelle", rfreq_var, ["—"] + [str(i) for i in range(1, 6)], width=10, inline=True)
    _combo_field(rline, "Gravité résiduelle", rgrav_var, ["—"] + [str(i) for i in range(1, 6)], width=10, inline=True)

    pair2 = tk.Frame(form, bg=PAGE)
    pair2.pack(fill="x")
    left2 = tk.Frame(pair2, bg=PAGE)
    right2 = tk.Frame(pair2, bg=PAGE)
    left2.pack(side="left", fill="x", expand=True, padx=(0, 8))
    right2.pack(side="left", fill="x", expand=True, padx=(8, 0))
    _field(left2, "Responsable de l'action", owner_var, width=28)
    _field(right2, "Échéance (JJ/MM/AAAA)", deadline_var, "JJ/MM/AAAA", width=28)
    _combo_field(form, "État du risque", status_var, model.DUERP_RISK_STATUSES, width=26)
    widgets.check_row(form, "Ce risque relève d'une exposition aux facteurs de risques professionnels (C2P)", c2p_var, bg=PAGE, size=8).pack(fill="x", pady=(4, 0))
    error = tk.Label(form, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(4, 0))

    buttons = tk.Frame(form, bg=PAGE)
    buttons.pack(fill="x", pady=(10, 0))
    theme.button(buttons, "Annuler", win.destroy).pack(side="left")
    if editing:
        theme.button(buttons, "Supprimer", lambda: _delete_risk(app, risk, win), kind="danger").pack(side="left", padx=6)

    def save():
        title = title_var.get().strip()
        if not title:
            error.configure(text="Donnez un intitulé au danger ou au risque.")
            return
        freq = None if freq_var.get() == "—" else int(freq_var.get())
        grav = None if grav_var.get() == "—" else int(grav_var.get())
        if freq is None or grav is None:
            error.configure(text="Cotez la fréquence et la gravité de 1 à 5.")
            return
        risk.update(
            {
                "unit_id": units.get(unit_var.get(), units.get(current_unit, 1)),
                "family": family_var.get(),
                "title": title,
                "situation": situation.get("1.0", "end").strip(),
                "frequency": freq,
                "gravity": grav,
                "sex_impact": sex_var.get(),
                "existing": existing.get("1.0", "end").strip(),
                "prevention": prevention.get("1.0", "end").strip(),
                "residual_frequency": None if rfreq_var.get() == "—" else int(rfreq_var.get()),
                "residual_gravity": None if rgrav_var.get() == "—" else int(rgrav_var.get()),
                "owner": owner_var.get().strip(),
                "deadline": deadline_var.get().strip(),
                "status": status_var.get(),
                "c2p": bool(c2p_var.get()),
            }
        )
        if not editing:
            app.state["duerp"]["risks"].append(risk)
            app.state["duerp"]["next_risk_id"] = max(app.state["duerp"]["next_risk_id"] + 1, risk["id"] + 1)
        app.selected_duerp_risk = risk["id"]
        app.mark_dirty()
        win.destroy()
        app.reload_current()
        app.toast("Risque enregistré")

    theme.button(buttons, "Enregistrer", save, kind="primary").pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def open_unit_editor(app, unit=None):
    editing = unit is not None
    unit = unit or {"id": app.state["duerp"]["next_unit_id"], "name": "", "effectif": 0, "activities": "", "locations": ""}
    win = app._modal("Modifier l'unité de travail" if editing else "Nouvelle unité de travail", 700, 620)
    body, form, scroll = _scroll_form(app, win)
    tk.Label(body, text="Unité de travail", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="Une unité de travail regroupe des postes exposés à des risques proches. L'inventaire doit couvrir chaque unité (R4121-1).", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=630).pack(fill="x", pady=(2, 8))
    name_var = tk.StringVar(value=unit.get("name", ""))
    effectif_var = tk.StringVar(value=str(unit.get("effectif", 0)))
    _field(form, "Nom de l'unité *", name_var, "Ex. Atelier, boutique, livraison, administratif", width=52)
    _field(form, "Effectif de l'unité", effectif_var, "Nombre de salariés concernés", width=20)
    activ = _text_field(form, "Activités et postes", unit.get("activities", ""), 3)
    loc = _text_field(form, "Lieux et particularités", unit.get("locations", ""), 3)
    error = tk.Label(form, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(4, 0))

    def save():
        name = name_var.get().strip()
        if not name:
            error.configure(text="Donnez un nom à l'unité de travail.")
            return
        unit.update(
            {
                "name": name,
                "effectif": _int_or_zero(effectif_var.get()),
                "activities": activ.get("1.0", "end").strip(),
                "locations": loc.get("1.0", "end").strip(),
            }
        )
        if not editing:
            app.state["duerp"]["units"].append(unit)
            app.state["duerp"]["next_unit_id"] = max(app.state["duerp"]["next_unit_id"] + 1, unit["id"] + 1)
        app.mark_dirty()
        win.destroy()
        app.reload_current()

    buttons = tk.Frame(form, bg=PAGE)
    buttons.pack(fill="x", pady=(10, 0))
    theme.button(buttons, "Annuler", win.destroy).pack(side="left")
    if editing:
        theme.button(buttons, "Supprimer", lambda: _delete_unit(app, unit, win), kind="danger").pack(side="left", padx=6)
    theme.button(buttons, "Enregistrer", save, kind="primary").pack(side="right")
    return win


def manage_units(app):
    win = app._modal("Unités de travail", 760, 640)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Unités de travail", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="Chaque unité doit avoir son inventaire de risques. L'effectif total est la somme des unités.", font=font(8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x", pady=(2, 8))
    scroll = ScrollFrame(body, bg=PAGE)
    scroll.pack(fill="both", expand=True)
    total_label = tk.Label(body, text="", font=font(8), bg=PAGE, fg=MUTED, anchor="w")
    total_label.pack(fill="x", pady=(4, 0))

    def render():
        for child in scroll.inner.winfo_children():
            child.destroy()
        total = 0
        for unit in app.state["duerp"]["units"]:
            total += unit.get("effectif", 0)
            row = tk.Frame(scroll.inner, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            row.pack(fill="x", pady=3)
            inner = tk.Frame(row, bg=CARD)
            inner.pack(fill="x", padx=10, pady=7)
            top = tk.Frame(inner, bg=CARD)
            top.pack(fill="x")
            tk.Label(top, text=unit["name"], font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
            tk.Label(top, text=f"{unit.get('effectif',0)} salarié(s)", font=font(7), bg=CARD, fg=MUTED).pack(side="left", padx=8)
            tk.Label(inner, text=unit.get("activities", "") or "Activités à compléter", font=font(7), bg=CARD, fg=FAINT, anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(2, 0))
            theme.link_button(top, "Modifier", lambda u=unit: (win.destroy(), open_unit_editor(app, u))).pack(side="right")
        total_label.configure(text=f"Total des unités : {total} salarié(s). Effectif du dossier : {app.state['meta'].get('effectif',0)}.")
        scroll.bind_all_wheels()

    render()
    foot = tk.Frame(body, bg=PAGE)
    foot.pack(fill="x", pady=(8, 0))
    theme.button(foot, "Nouvelle unité", lambda: (win.destroy(), open_unit_editor(app)), kind="primary").pack(side="right")
    theme.button(foot, "Fermer", win.destroy).pack(side="left")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def _delete_risk(app, risk, win=None):
    if not messagebox.askyesno("Supprimer le risque", f"Supprimer « {risk.get('title','')} » et ses actions liées ?", parent=win or app.root):
        return
    app.state["duerp"]["risks"] = [r for r in app.state["duerp"]["risks"] if r["id"] != risk["id"]]
    app.state["duerp"]["actions"] = [a for a in app.state["duerp"]["actions"] if a.get("risk_id") != risk["id"]]
    app.mark_dirty()
    if win is not None:
        win.destroy()
    app.reload_current()
    app.toast("Risque supprimé")


def _delete_unit(app, unit, win=None):
    if any(r.get("unit_id") == unit["id"] for r in app.state["duerp"]["risks"]):
        messagebox.showinfo("Supprimer l'unité", "Déplacez ou supprimez d'abord les risques rattachés à cette unité.", parent=win or app.root)
        return
    if len(app.state["duerp"]["units"]) <= 1:
        messagebox.showinfo("Supprimer l'unité", "Gardez au moins une unité de travail.", parent=win or app.root)
        return
    if not messagebox.askyesno("Supprimer l'unité", f"Supprimer « {unit['name']} » ?", parent=win or app.root):
        return
    app.state["duerp"]["units"] = [u for u in app.state["duerp"]["units"] if u["id"] != unit["id"]]
    if app.duerp_unit == unit["id"]:
        app.duerp_unit = None
    app.mark_dirty()
    if win is not None:
        win.destroy()
    app.reload_current()


def open_action_editor(app, action=None, risk_id=None):
    editing = action is not None
    action = action or {
        "id": app.state["duerp"]["next_action_id"],
        "risk_id": risk_id or (app.state["duerp"]["risks"][0]["id"] if app.state["duerp"]["risks"] else None),
        "measure": "",
        "kind": "Prévention",
        "owner": "",
        "deadline": "",
        "budget": "",
        "indicator": "",
        "status": "À faire",
        "conditions": "",
    }
    win = app._modal("Modifier l'action" if editing else "Nouvelle action de prévention", 820, 720)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Action de prévention" if editing else "Nouvelle action", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="Une action utile dit quoi faire, qui la fait, pour quand, avec quel indicateur et quel coût.", font=font(8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x", pady=(2, 8))
    scroll = ScrollFrame(body, bg=PAGE)
    scroll.pack(fill="both", expand=True)
    form = tk.Frame(scroll.inner, bg=PAGE)
    form.pack(fill="x")

    risk_labels = {f"{model.duerp_risk_ref(app.state, r['id'])} · {r.get('title','')}": r["id"] for r in app.state["duerp"]["risks"]}
    current = next((label for label, rid in risk_labels.items() if rid == action.get("risk_id")), next(iter(risk_labels), "Sans risque lié"))
    risk_var = tk.StringVar(value=current)
    measure = _text_field(form, "Mesure de prévention / protection *", action.get("measure", ""), 3)
    kind_var = tk.StringVar(value=action.get("kind", "Prévention"))
    status_var = tk.StringVar(value=action.get("status", "À faire"))
    owner_var = tk.StringVar(value=action.get("owner", ""))
    deadline_var = tk.StringVar(value=action.get("deadline", ""))
    budget_var = tk.StringVar(value=action.get("budget", ""))
    indicator_var = tk.StringVar(value=action.get("indicator", ""))
    resources_var = tk.StringVar(value=action.get("resources", ""))
    _combo_field(form, "Risque lié", risk_var, list(risk_labels) or ["Sans risque lié"], width=40)
    pair = tk.Frame(form, bg=PAGE)
    pair.pack(fill="x")
    left = tk.Frame(pair, bg=PAGE)
    right = tk.Frame(pair, bg=PAGE)
    left.pack(side="left", fill="x", expand=True, padx=(0, 8))
    right.pack(side="left", fill="x", expand=True, padx=(8, 0))
    _combo_field(left, "Type d'action", kind_var, model.DUERP_ACTION_TYPES, width=20)
    _combo_field(right, "État d'avancement", status_var, model.DUERP_ACTION_STATUSES, width=20)
    pair2 = tk.Frame(form, bg=PAGE)
    pair2.pack(fill="x")
    left2 = tk.Frame(pair2, bg=PAGE)
    right2 = tk.Frame(pair2, bg=PAGE)
    left2.pack(side="left", fill="x", expand=True, padx=(0, 8))
    right2.pack(side="left", fill="x", expand=True, padx=(8, 0))
    _field(left2, "Responsable *", owner_var, width=28)
    _field(right2, "Échéance * (JJ/MM/AAAA)", deadline_var, "JJ/MM/AAAA", width=28)
    pair3 = tk.Frame(form, bg=PAGE)
    pair3.pack(fill="x")
    left3 = tk.Frame(pair3, bg=PAGE)
    right3 = tk.Frame(pair3, bg=PAGE)
    left3.pack(side="left", fill="x", expand=True, padx=(0, 8))
    right3.pack(side="left", fill="x", expand=True, padx=(8, 0))
    _field(left3, "Coût estimé", budget_var, "Ex. 1 200 €", width=28)
    _field(right3, "Indicateur de résultat", indicator_var, "Ex. nombre de chutes", width=28)
    _field(form, "Ressources mobilisées", resources_var, "Ex. responsable maintenance, budget atelier, prestataire externe", width=70)
    conditions = _text_field(form, "Conditions d'exécution et calendrier", action.get("conditions", ""), 2, "Pour le programme annuel : prérequis, période, calendrier de mise en œuvre.")
    error = tk.Label(form, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(4, 0))

    def save():
        text = measure.get("1.0", "end").strip()
        if not text:
            error.configure(text="Décrivez la mesure de prévention.")
            return
        action.update(
            {
                "risk_id": risk_labels.get(risk_var.get()),
                "measure": text,
                "kind": kind_var.get(),
                "owner": owner_var.get().strip(),
                "deadline": deadline_var.get().strip(),
                "budget": budget_var.get().strip(),
                "indicator": indicator_var.get().strip(),
                "status": status_var.get(),
                "conditions": conditions.get("1.0", "end").strip(),
                "resources": resources_var.get().strip(),
            }
        )
        if not editing:
            app.state["duerp"]["actions"].append(action)
            app.state["duerp"]["next_action_id"] = max(app.state["duerp"]["next_action_id"] + 1, action["id"] + 1)
        app.mark_dirty()
        win.destroy()
        app.reload_current()
        app.toast("Action enregistrée")

    foot = tk.Frame(form, bg=PAGE)
    foot.pack(fill="x", pady=(10, 0))
    theme.button(foot, "Annuler", win.destroy).pack(side="left")
    if editing:
        theme.button(foot, "Supprimer", lambda: _delete_action(app, action, win), kind="danger").pack(side="left", padx=6)
    theme.button(foot, "Enregistrer", save, kind="primary").pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def _delete_action(app, action, win=None):
    if not messagebox.askyesno("Supprimer l'action", "Supprimer cette action de prévention ?", parent=win or app.root):
        return
    app.state["duerp"]["actions"] = [a for a in app.state["duerp"]["actions"] if a["id"] != action["id"]]
    app.mark_dirty()
    if win is not None:
        win.destroy()
    app.reload_current()


def open_participation_editor(app):
    duerp = app.state["duerp"]
    win = app._modal("Participation, consultation et accès", 780, 760)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Participation et preuves", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="Consignez qui a participé, la consultation du CSE, la transmission au service de prévention et l'affichage de l'avis d'accès.", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=730).pack(fill="x", pady=(2, 8))
    scroll = ScrollFrame(body, bg=PAGE)
    scroll.pack(fill="both", expand=True)
    form = tk.Frame(scroll.inner, bg=PAGE)
    form.pack(fill="x")

    workers_done = tk.BooleanVar(value=bool(duerp["participation"].get("workers_done")))
    workers_date = tk.StringVar(value=duerp["participation"].get("workers_date", ""))
    workers_method = tk.StringVar(value=duerp["participation"].get("workers_method", ""))
    workers_people = tk.StringVar(value=duerp["participation"].get("workers_people", ""))
    cse_exists = tk.BooleanVar(value=bool(duerp["cse"].get("exists")))
    cse_consulted = tk.BooleanVar(value=bool(duerp["cse"].get("consulted")))
    cse_date = tk.StringVar(value=duerp["cse"].get("date", ""))
    cse_notes = tk.StringVar(value=duerp["cse"].get("notes", ""))
    spst_name = tk.StringVar(value=duerp["spst"].get("name", ""))
    spst_done = tk.BooleanVar(value=bool(duerp["spst"].get("transmitted")))
    spst_date = tk.StringVar(value=duerp["spst"].get("date", ""))
    spst_notes = tk.StringVar(value=duerp["spst"].get("notes", ""))
    poster = tk.BooleanVar(value=bool(duerp["access"].get("poster")))
    access_loc = tk.StringVar(value=duerp["access"].get("location", ""))
    digital = tk.BooleanVar(value=bool(duerp["access"].get("digital")))

    _section(form, "Travailleurs")
    widgets.check_row(form, "Les travailleurs ont été associés à l'élaboration", workers_done, bg=PAGE, size=8).pack(fill="x", pady=2)
    _field(form, "Date de la participation", workers_date, "JJ/MM/AAAA", width=18)
    _field(form, "Méthode (réunion, visite, questionnaire…)", workers_method, width=54)
    _field(form, "Personnes / unités associées", workers_people, width=54)
    _section(form, "CSE")
    widgets.check_row(form, "Un CSE existe dans l'établissement", cse_exists, bg=PAGE, size=8).pack(fill="x", pady=2)
    widgets.check_row(form, "Le CSE a été consulté sur le DUERP", cse_consulted, bg=PAGE, size=8).pack(fill="x", pady=2)
    _field(form, "Date de la consultation", cse_date, "JJ/MM/AAAA", width=18)
    _field(form, "Observations du CSE", cse_notes, width=54)
    _section(form, "Service de prévention et de santé au travail")
    _field(form, "Nom du service", spst_name, width=54)
    widgets.check_row(form, "DUERP transmis à chaque mise à jour", spst_done, bg=PAGE, size=8).pack(fill="x", pady=2)
    _field(form, "Date de transmission", spst_date, "JJ/MM/AAAA", width=18)
    _field(form, "Référence / observations", spst_notes, width=54)
    _section(form, "Accès des travailleurs")
    widgets.check_row(form, "L'avis d'accès est affiché dans les lieux de travail", poster, bg=PAGE, size=8).pack(fill="x", pady=2)
    _field(form, "Lieu d'affichage", access_loc, width=54)
    widgets.check_row(form, "Une copie est consultable sur un support numérique interne", digital, bg=PAGE, size=8).pack(fill="x", pady=2)

    def save():
        duerp["participation"].update(
            {
                "workers_done": bool(workers_done.get()),
                "workers_date": workers_date.get().strip(),
                "workers_method": workers_method.get().strip(),
                "workers_people": workers_people.get().strip(),
            }
        )
        duerp["cse"].update(
            {
                "exists": bool(cse_exists.get()),
                "consulted": bool(cse_consulted.get()),
                "date": cse_date.get().strip(),
                "notes": cse_notes.get().strip(),
            }
        )
        duerp["spst"].update(
            {
                "name": spst_name.get().strip(),
                "transmitted": bool(spst_done.get()),
                "date": spst_date.get().strip(),
                "notes": spst_notes.get().strip(),
            }
        )
        duerp["access"].update(
            {
                "poster": bool(poster.get()),
                "location": access_loc.get().strip(),
                "digital": bool(digital.get()),
            }
        )
        app.mark_dirty()
        win.destroy()
        app.reload_current()
        app.toast("Participation et preuves enregistrées")

    _modal_buttons(form, save, win.destroy).pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def _section(parent, title):
    tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", pady=(12, 6))
    tk.Label(parent, text=title.upper(), font=(theme.SEMI, 8), bg=PAGE, fg=ORANGE_DARK, anchor="w").pack(fill="x", pady=(0, 2))


def open_principles_editor(app):
    win = app._modal("Évaluer les neuf principes de prévention", 760, 760)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Neuf principes généraux de prévention", font=(theme.SEMI, 15), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="Article L4121-2. Dites où en est l'entreprise, sans viser la perfection : l'objectif est d'identifier la prochaine amélioration.", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=710).pack(fill="x", pady=(2, 8))
    scroll = ScrollFrame(body, bg=PAGE)
    scroll.pack(fill="both", expand=True)
    form = tk.Frame(scroll.inner, bg=PAGE)
    form.pack(fill="x")
    values = {}
    notes = {}
    for p in model.DUERP_PRINCIPLES:
        item = app.state["duerp"]["principles"].get(p["key"], {})
        row = tk.Frame(form, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        row.pack(fill="x", pady=3)
        inner = tk.Frame(row, bg=CARD)
        inner.pack(fill="x", padx=9, pady=6)
        top = tk.Frame(inner, bg=CARD)
        top.pack(fill="x")
        tk.Label(top, text=f"{p['number']}. {p['label']}", font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
        status_var = tk.StringVar(value=item.get("status", "Non examiné"))
        combo = ttk.Combobox(top, textvariable=status_var, values=model.DUERP_PRINCIPLE_STATUSES, state="readonly", width=16, style="App.TCombobox", font=font(8))
        combo.pack(side="right")
        values[p["key"]] = status_var
        tk.Label(inner, text=p["hint"], font=font(7), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=680).pack(fill="x", pady=(2, 2))
        note_var = tk.StringVar(value=item.get("note", ""))
        notes[p["key"]] = note_var
        tk.Entry(inner, textvariable=note_var, font=font(8), bg=SUBTLE, fg=TEXT, relief="flat", bd=0, highlightthickness=1, highlightbackground=BORDER, highlightcolor=ORANGE).pack(fill="x", ipady=4)

    def save():
        for p in model.DUERP_PRINCIPLES:
            app.state["duerp"]["principles"][p["key"]] = {"status": values[p["key"]].get(), "note": notes[p["key"]].get().strip()}
        app.mark_dirty()
        win.destroy()
        app.reload_current()
        app.toast("Principes de prévention enregistrés")

    _modal_buttons(form, save, win.destroy).pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def open_version_editor(app):
    win = app._modal("Enregistrer une version du DUERP", 640, 560)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Nouvelle version", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="Une copie datée du dossier est conservée dans l'application pour la traçabilité de 40 ans.", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=580).pack(fill="x", pady=(2, 10))
    label_var = tk.StringVar(value=model.duerp_next_version_label(app.state))
    date_var = tk.StringVar(value=model.today_fr())
    reason_var = tk.StringVar(value="Mise à jour annuelle")
    author_var = tk.StringVar(value=app.state["duerp"].get("pilot", "") or app.state["meta"].get("etudiant", ""))
    _field(body, "Libellé", label_var, width=30)
    _field(body, "Date", date_var, "JJ/MM/AAAA", width=18)
    _combo_field(body, "Motif", reason_var, model.DUERP_UPDATE_REASONS, width=34)
    _field(body, "Auteur", author_var, width=34)
    error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(4, 0))

    def save():
        label = label_var.get().strip() or model.duerp_next_version_label(app.state)
        date = date_var.get().strip() or model.today_fr()
        if model.parse_date(date) is None:
            error.configure(text="Utilisez une date au format JJ/MM/AAAA.")
            return
        entry = {"label": label, "date": date, "reason": reason_var.get(), "author": author_var.get().strip(), "file": ""}
        if not app.shot_mode:
            try:
                path = model.save_version_snapshot(app.active_dossier())
                entry["file"] = path
            except OSError as exc:
                error.configure(text=f"Copie impossible : {exc}")
                return
        app.state["duerp"]["versions"].append(entry)
        app.mark_dirty()
        win.destroy()
        app.reload_current()
        app.toast("Version enregistrée")

    _modal_buttons(body, save, win.destroy).pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def open_update_editor(app):
    win = app._modal("Mettre à jour le DUERP", 680, 600)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Mettre à jour le DUERP", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="La mise à jour enregistre une nouvelle version, la date et le motif. À faire chaque année dès 11 salariés et à chaque changement important.", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(2, 10))
    date_var = tk.StringVar(value=model.today_fr())
    reason_var = tk.StringVar(value=model.DUERP_UPDATE_REASONS[0])
    author_var = tk.StringVar(value=app.state["duerp"].get("pilot", "") or app.state["meta"].get("etudiant", ""))
    notes = _text_field(body, "Ce qui a changé", "", 4, "Nouveau risque, nouvelle unité, mesure réalisée, information nouvelle…")
    _field(body, "Date", date_var, "JJ/MM/AAAA", width=18)
    _combo_field(body, "Motif", reason_var, model.DUERP_UPDATE_REASONS, width=36)
    _field(body, "Auteur", author_var, width=36)
    error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(4, 0))

    def save():
        date = date_var.get().strip()
        if model.parse_date(date) is None:
            error.configure(text="Utilisez une date au format JJ/MM/AAAA.")
            return
        duerp = app.state["duerp"]
        reason = reason_var.get()
        author = author_var.get().strip()
        note = notes.get("1.0", "end").strip()
        duerp["last_update"] = date
        duerp["update_reason"] = reason
        duerp["updates"].append({"date": date, "reason": reason, "author": author, "notes": note})
        entry = {
            "label": model.duerp_next_version_label(app.state),
            "date": date,
            "reason": reason,
            "author": author,
            "file": "",
        }
        duerp["versions"].append(entry)
        if not app.shot_mode:
            try:
                entry["file"] = model.save_version_snapshot(app.active_dossier())
            except OSError as exc:
                duerp["versions"].pop()
                error.configure(text=f"Copie impossible : {exc}")
                return
        app.mark_dirty()
        win.destroy()
        app.reload_current()
        app.toast("DUERP mis à jour")

    _modal_buttons(body, save, win.destroy, "Enregistrer la mise à jour").pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def open_duplicate_duerp(app):
    """Copy the DUERP into a new dated diagnostic so the original stays intact."""
    source = app.active_dossier()
    today = model.parse_date(model.today_fr())
    source_date = model.parse_date(source.get("diagnostic_date")) or today
    win = app._modal("Dupliquer le DUERP pour le mettre à jour", 720, 640)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Dupliquer le DUERP", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        body,
        text=(
            "La copie devient un nouveau diagnostic daté de la même entité, avec son propre DUERP. "
            "L'original et ses versions restent intacts : vous pouvez ensuite mettre la copie à jour."
        ),
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=660,
    ).pack(fill="x", pady=(2, 8))

    summary = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    summary.pack(fill="x", pady=(0, 8))
    stats = tk.Frame(summary, bg=SUBTLE)
    stats.pack(fill="x", padx=10, pady=7)
    tk.Label(stats, text="DUERP repris", font=(theme.SEMI, 7), bg=SUBTLE, fg=FAINT, anchor="w").grid(row=0, column=0, sticky="w")
    tk.Label(
        stats,
        text=(
            f"{len(app.state['duerp']['units'])} unité(s) · {len(app.state['duerp']['risks'])} risque(s) · "
            f"{len(app.state['duerp'].get('versions') or [])} version(s) conservée(s)"
        ),
        font=(theme.SEMI, 9),
        bg=SUBTLE,
        fg=TEXT,
        anchor="w",
    ).grid(row=1, column=0, sticky="w")
    tk.Label(
        stats,
        text=f"Diagnostic d'origine : {source.get('diagnostic_label','')} ({source.get('diagnostic_date','')})",
        font=font(7),
        bg=SUBTLE,
        fg=MUTED,
        anchor="w",
    ).grid(row=2, column=0, sticky="w", pady=(2, 0))

    date_var = tk.StringVar(value=model.today_fr())
    label_var = tk.StringVar(value=f"Diagnostic {source_date.year + 1}")
    _field(body, "Date du nouveau diagnostic", date_var, "JJ/MM/AAAA", width=18)
    _field(body, "Nom du diagnostic", label_var, "Par exemple « Diagnostic 2027 »", width=40)
    copy_risks = tk.BooleanVar(value=False)
    copy_actions = tk.BooleanVar(value=False)
    widgets.check_row(
        body,
        "Reprendre aussi les risques qualité du diagnostic d'origine",
        copy_risks,
        bg=PAGE,
        size=8,
    ).pack(anchor="w", pady=(8, 1))
    widgets.check_row(
        body,
        "Reprendre aussi le plan d'actions qualité",
        copy_actions,
        bg=PAGE,
        size=8,
    ).pack(anchor="w", pady=1)
    tk.Label(
        body,
        text=(
            "Les unités de travail, risques, actions de prévention, preuves et versions du DUERP sont toujours repris. "
            "Le nouveau diagnostic démarre avec un audit qualité vierge, sauf si vous cochez les options ci-dessus."
        ),
        font=font(7),
        bg=PAGE,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=660,
    ).pack(fill="x", pady=(4, 0))
    error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(4, 0))

    def save():
        date = date_var.get().strip()
        parsed = model.parse_date(date)
        if parsed is None:
            error.configure(text="Utilisez une date au format JJ/MM/AAAA.")
            return
        label = label_var.get().strip() or f"Diagnostic {parsed.year}"
        created = model.add_diagnostic(
            app.workspace,
            source["id"],
            date_text=date,
            label=label,
            copy_risks=bool(copy_risks.get()),
            copy_actions=bool(copy_actions.get()),
            copy_duerp=True,
        )
        if created is None:
            error.configure(text="La duplication a échoué : le diagnostic d'origine est introuvable.")
            return
        win.destroy()
        app.duerp_tab = "compliance"
        app.switch_dossier(created["id"])
        app.toast(f"DUERP dupliqué dans « {created.get('diagnostic_label','')} »")

    _modal_buttons(body, save, win.destroy, "Dupliquer et ouvrir").pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def open_evidence_editor(app, key):
    if key == "participation":
        return open_participation_editor(app)
    if key == "cse":
        return open_participation_editor(app)
    if key == "spst":
        return open_participation_editor(app)
    if key == "access":
        return open_participation_editor(app)
    if key == "principles":
        return open_principles_editor(app)
    if key == "retention":
        return open_version_editor(app)
    if key == "update":
        return open_update_editor(app)
    if key == "deposit":
        return open_deposit_editor(app)
    if key == "c2p":
        return open_c2p_editor(app)
    if key == "sex":
        return open_method_editor(app)
    app.duerp_tab = "evaluation" if key in ("units", "scoring", "duerp") else "actions"
    app.reload_current()


def open_deposit_editor(app):
    win = app._modal("Dépôt dématérialisé", 620, 500)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Dépôt dématérialisé", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="La loi prévoit un portail numérique (L4121-3-1 V B). Tant qu'il n'est pas ouvert, conservez les versions dans l'entreprise (R4121-4).", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=560).pack(fill="x", pady=(2, 10))
    status_var = tk.StringVar(value=app.state["duerp"]["deposit"].get("status", "En attente du portail"))
    date_var = tk.StringVar(value=app.state["duerp"]["deposit"].get("date", ""))
    ref_var = tk.StringVar(value=app.state["duerp"]["deposit"].get("reference", ""))
    _combo_field(body, "État", status_var, model.DUERP_DEPOSIT_STATUSES, width=28)
    _field(body, "Date du dépôt", date_var, "JJ/MM/AAAA", width=18)
    _field(body, "Référence du dépôt", ref_var, width=34)

    def save():
        app.state["duerp"]["deposit"].update({"status": status_var.get(), "date": date_var.get().strip(), "reference": ref_var.get().strip()})
        app.mark_dirty()
        win.destroy()
        app.reload_current()

    _modal_buttons(body, save, win.destroy).pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def open_c2p_editor(app):
    win = app._modal("Expositions professionnelles (C2P)", 660, 560)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Annexe expositions professionnelles", font=(theme.SEMI, 15), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="R4121-1-1 : consignez les données collectives utiles et la proportion de salariés exposés au-delà des seuils des facteurs de risques professionnels.", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=600).pack(fill="x", pady=(2, 10))
    exposed_var = tk.StringVar(value=str(app.state["duerp"]["c2p"].get("exposed", 0)))
    prop_var = tk.StringVar(value=app.state["duerp"]["c2p"].get("proportion", ""))
    notes = _text_field(body, "Facteurs d'exposition et postes concernés", app.state["duerp"]["c2p"].get("notes", ""), 4)
    _field(body, "Nombre de salariés exposés", exposed_var, width=16)
    _field(body, "Proportion (ex. 3 sur 14, 21 %)", prop_var, width=30)

    def save():
        app.state["duerp"]["c2p"].update(
            {"exposed": _int_or_zero(exposed_var.get()), "proportion": prop_var.get().strip(), "notes": notes.get("1.0", "end").strip()}
        )
        app.mark_dirty()
        win.destroy()
        app.reload_current()

    _modal_buttons(body, save, win.destroy).pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def open_method_editor(app):
    win = app._modal("Impact différencié selon le sexe", 680, 520)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    tk.Label(body, text="Impact différencié selon le sexe", font=(theme.SEMI, 15), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text="L4121-3 : l'évaluation tient compte de l'impact différencié de l'exposition au risque en fonction du sexe. Décrivez comment vous l'avez vérifié.", font=font(8), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(2, 10))
    method = _text_field(body, "Méthode et constats", app.state["duerp"].get("sex_method", ""), 5)

    def save():
        app.state["duerp"]["sex_method"] = method.get("1.0", "end").strip()
        app.mark_dirty()
        win.destroy()
        app.reload_current()

    _modal_buttons(body, save, win.destroy).pack(fill="x", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def _int_or_zero(text):
    try:
        return max(0, int(str(text).strip() or 0))
    except ValueError:
        return 0
