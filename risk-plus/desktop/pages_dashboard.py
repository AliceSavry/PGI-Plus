"""Dashboard page."""

from __future__ import annotations

import tkinter as tk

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
    font,
)
from widgets import Card, PageScaffold, auto_wrap, icon_canvas, icon_tile, make_clickable


def build_dashboard(app, parent):
    metrics = model.compute_metrics(app.state)
    duerp = model.compute_duerp(app.state)
    name = app.state["meta"].get("etudiant", "").strip()
    subtitle = (
        f"Bonjour {name} · qualité, risques et DUERP en un coup d’œil"
        if name
        else "Votre qualité, vos risques et votre DUERP en un coup d’œil"
    )
    sc = PageScaffold(app, parent, "Tableau de bord", subtitle)
    actions = sc.actions
    theme.button(actions, "Continuer le diagnostic", lambda: app.navigate("audit"), kind="primary").pack(
        side="right", padx=(6, 0)
    )
    theme.button(actions, "Exporter", app.export_report, kind="secondary").pack(side="right", padx=4)
    theme.button(actions, "Périmètre", app.open_scope_modal, kind="secondary").pack(side="right", padx=4)

    body = sc.content
    body.columnconfigure(0, weight=1)

    # ---------------------------------------------------------------- KPIs
    kpis = tk.Frame(body, bg=PAGE)
    kpis.pack(fill="x")
    for i in range(4):
        kpis.columnconfigure(i, weight=1, uniform="kpi")
    cards = [
        (
            "dashboard",
            "Avancement global",
            model.pct(metrics["progress"]),
            f"{metrics['evaluated']} questions évaluées sur {metrics['planned']}",
            ORANGE,
            ORANGE_SOFT,
            metrics["progress"],
        ),
        (
            "check",
            "Points satisfaits",
            model.pct(metrics["conformity"]),
            f"{metrics['counts']['Conforme']} conformes · {metrics['counts']['Amélioration']} améliorations",
            GREEN,
            GREEN_SOFT,
            None,
        ),
        (
            "warning",
            "Non-conformités",
            str(model.nc_total(metrics)),
            f"{metrics['counts']['NC majeure']} majeures · {metrics['counts']['NC mineure']} mineures",
            RED,
            RED_SOFT,
            None,
        ),
        (
            "star",
            "Risques prioritaires",
            str(len(metrics["priority_indices"])),
            f"{metrics['risks_critique']} critiques · {metrics['risks_majeur']} majeurs",
            "#b91c1c",
            RED_SOFT,
            None,
        ),
    ]
    for i, (icon, title, value, sub, accent, soft, frac) in enumerate(cards):
        card = widgets.stat_card(kpis, icon, title, value, sub, accent, soft, frac)
        card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))

    _duerp_strip(app, body, duerp).pack(fill="x", pady=(14, 0))
    _documents_strip(app, body).pack(fill="x", pady=(10, 0))

    # ---------------------------------------------------------------- row 1
    row1 = tk.Frame(body, bg=PAGE)
    row1.pack(fill="x", pady=(14, 0))
    row1.columnconfigure(0, weight=3, uniform="row1")
    row1.columnconfigure(1, weight=2, uniform="row1")

    _theme_card(app, row1, metrics).grid(row=0, column=0, sticky="nsew", padx=(0, 7))
    _status_card(row1, metrics).grid(row=0, column=1, sticky="nsew", padx=(7, 0))

    # ---------------------------------------------------------------- row 2
    row2 = tk.Frame(body, bg=PAGE)
    row2.pack(fill="x", pady=(14, 0))
    row2.columnconfigure(0, weight=1, uniform="row2")
    row2.columnconfigure(1, weight=1, uniform="row2")
    _framework_card(app, row2, metrics).grid(row=0, column=0, sticky="nsew", padx=(0, 7))
    _priority_card(app, row2, metrics).grid(row=0, column=1, sticky="nsew", padx=(7, 0))

    _insights_card(app, body, metrics).pack(fill="x", pady=(14, 0))
    _detail_tables(body, metrics).pack(fill="x", pady=(14, 0))
    sc.finish()


def _theme_card(app, parent, metrics):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(
        body,
        "Avancement par thème",
        "Les 25 questions communes sont comptées une seule fois.",
    )
    theme.link_button(actions, "Ouvrir le diagnostic  →", lambda: app.navigate("audit")).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 4))
    for stat in metrics["themes"]:
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        dot = tk.Canvas(row, width=8, height=8, bg=CARD, highlightthickness=0)
        dot.pack(side="left", padx=(0, 6), pady=8)
        dot.create_oval(1, 1, 7, 7, fill=model.THEME_INFO[stat["theme"]]["color"], outline="")
        tk.Label(row, text=stat["theme"], font=(theme.SEMI, 8), bg=CARD, fg=TEXT, width=18, anchor="w").pack(side="left")
        lecture = stat["lecture"]
        theme.badge(row, lecture[0], lecture[1], lecture[2], size=7).pack(side="left", padx=(0, 8))
        pct_label = tk.Label(row, text=model.pct(stat["progress"]), font=font(8), bg=CARD, fg=MUTED, width=5, anchor="e")
        pct_label.pack(side="right")
        widgets.progress(row, stat["progress"] or 0, model.THEME_INFO[stat["theme"]]["color"], width=130, height=5, bg=CARD).pack(
            side="right", padx=(8, 0)
        )
        tk.Label(row, text=f"{stat['evaluated']}/{stat['planned']}", font=font(7), bg=CARD, fg=FAINT).pack(
            side="right", padx=(6, 0)
        )
        make_clickable(row, lambda t=stat["theme"]: _open_theme(app, t))
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(7, 6))
    remaining = metrics["planned"] - metrics["documented"]
    tk.Label(
        body,
        text=f"{metrics['documented']} constats documentés · {remaining} questions restent à documenter ou à justifier.",
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        padx=9,
        pady=6,
        anchor="w",
    ).pack(fill="x")
    return card


def _open_theme(app, theme_name):
    app.audit.update({"theme": theme_name, "page": 0, "status": None, "doc": None, "query": "", "only_active": True})
    app.navigate("audit")


def _status_card(parent, metrics):
    card = Card(parent)
    body = card.body
    widgets.section_header(body, "Répartition des statuts", "sur les questions du périmètre choisi")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 8))
    row = tk.Frame(body, bg=CARD)
    row.pack(fill="x")
    canvas = tk.Canvas(row, width=152, height=152, bg=CARD, highlightthickness=0)
    canvas.pack(side="left")
    widgets.donut(canvas, metrics["counts"], sum(metrics["counts"].values()), metrics["progress"] or 0)
    legend = tk.Frame(row, bg=CARD)
    legend.pack(side="left", fill="x", expand=True, padx=(8, 0))
    for status in model.STATUSES:
        info = model.STATUS_INFO[status]
        line = tk.Frame(legend, bg=CARD)
        line.pack(fill="x", pady=1)
        dot = tk.Canvas(line, width=8, height=8, bg=CARD, highlightthickness=0)
        dot.pack(side="left", padx=(0, 5))
        dot.create_oval(1, 1, 7, 7, fill=info["dot"], outline="")
        tk.Label(line, text=status, font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(side="left")
        tk.Label(line, text=str(metrics["counts"].get(status, 0)), font=(theme.SEMI, 8), bg=CARD, fg=TEXT).pack(
            side="right"
        )
    tk.Label(
        body,
        text="Un statut alimente la synthèse dès sa saisie ; un constat est requis pour documenter la réponse.",
        font=font(7),
        bg=CARD,
        fg=FAINT,
        wraplength=340,
        justify="left",
        anchor="w",
    ).pack(fill="x", pady=(6, 0))
    return card


def _framework_card(app, parent, metrics):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(
        body,
        "Points satisfaits par référentiel",
        "Conformes et améliorations parmi les questions évaluées.",
    )
    theme.link_button(actions, "Voir le guide  →", lambda: app.navigate("guide")).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 5))
    for fs in metrics["frameworks"]:
        info = model.SCOPE_BY_KEY[fs["scope"]]
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=fs["scope"], font=(theme.SEMI, 8), bg=CARD, fg=TEXT, width=10, anchor="w").pack(side="left")
        widgets.progress(row, fs["score"] or 0, info["color"], width=180, height=6, bg=CARD).pack(side="left", padx=(4, 8))
        tk.Label(row, text=model.pct(fs["score"]), font=font(8), bg=CARD, fg=MUTED, width=5, anchor="e").pack(side="left")
        tk.Label(row, text=f"{fs['planned']} liées · {fs['evaluated']} évaluées", font=font(7), bg=CARD, fg=FAINT, anchor="e").pack(
            side="right"
        )
    tk.Label(
        body,
        text="Un point peut être associé à plusieurs référentiels : les totaux ne s’additionnent pas.",
        font=font(7),
        bg=CARD,
        fg=FAINT,
        wraplength=430,
        justify="left",
        anchor="w",
    ).pack(fill="x", pady=(6, 0))
    return card


def _priority_card(app, parent, metrics):
    card = Card(parent)
    body = card.body
    header, actions = widgets.section_header(
        body,
        "Risques prioritaires",
        "Maîtrise croissante, puis gravité décroissante.",
    )
    theme.link_button(actions, "Tout voir  →", lambda: app.navigate("priority")).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 5))
    if not metrics["priority_indices"]:
        widgets.empty_state(
            body,
            "warning",
            "Aucun risque prioritaire",
            "Cotez au moins un risque avec sa fréquence, sa gravité et sa maîtrise.",
        ).pack(fill="x")
    else:
        for rank, idx in enumerate(metrics["priority_indices"][:4], 1):
            r = app.state["risks"][idx]
            level = model.risk_level(model.risk_criticality(r))
            row = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            row.pack(fill="x", pady=2)
            inner = tk.Frame(row, bg=CARD)
            inner.pack(fill="x", padx=9, pady=6)
            rank_canvas = tk.Canvas(inner, width=24, height=24, bg=CARD, highlightthickness=0)
            rank_canvas.pack(side="left", padx=(0, 6))
            rank_canvas.create_oval(1, 1, 23, 23, fill=level["bg"], outline="")
            rank_canvas.create_text(12, 12, text=str(rank), font=(theme.SEMI, 8), fill=level["fg"])
            text = tk.Frame(inner, bg=CARD)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(text, text=widgets.truncate(r["title"], 38), font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w").pack(
                fill="x"
            )
            tk.Label(text, text=r["category"], font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
            theme.badge(inner, level["label"], level["fg"], level["bg"], size=7).pack(side="right", padx=(3, 0))
            theme.badge(inner, f"G {model.risk_gravity(r)}", MUTED, SUBTLE, size=7).pack(side="right", padx=(3, 0))
            theme.badge(inner, f"M {r['control']}", MUTED, SUBTLE, size=7).pack(side="right", padx=(3, 0))
            make_clickable(row, lambda rid=r["id"]: app.open_risk(rid))
    return card


def _detail_tables(parent, metrics):
    card = Card(parent)
    body = card.body
    widgets.section_header(
        body,
        "Tableaux détaillés de la synthèse",
        "Taux calculés sur les questions prévues ; l’avancement exclut les exclusions justifiées.",
    )
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(8, 6))
    theme_headers = [
        "Thème",
        "Prévues",
        "Doc. %",
        "NA just. %",
        "À compl. %",
        "NC maj. %",
        "NC min. %",
        "Amélio. %",
        "Conf. %",
        "Avanc. %",
        "Lecture",
    ]
    theme_rows = []
    for stat in metrics["themes"]:
        theme_rows.append(
            [
                (stat["theme"], TEXT),
                (str(stat["planned"]), TEXT),
                (model.pct(stat["doc_rate"]), TEXT),
                (model.pct(stat["na_rate"]), TEXT),
                (model.pct(stat["to_complete_rate"]), TEXT),
                (model.pct(stat["nc_major_rate"]), RED if stat["nc_major"] else MUTED),
                (model.pct(stat["nc_minor_rate"]), AMBER if stat["nc_minor"] else MUTED),
                (model.pct(stat["improvement_rate"]), "#0369a1" if stat["improvement"] else MUTED),
                (model.pct(stat["conform_rate"]), GREEN if stat["conform"] else MUTED),
                (model.pct(stat["progress"]), TEXT),
                (stat["lecture"][0], stat["lecture"][1]),
            ]
        )
    _mini_table(body, theme_headers, theme_rows, [3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2])

    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(10, 6))
    fw_headers = [
        "Référentiel",
        "Prévues",
        "Doc. %",
        "NA just. %",
        "À compl. %",
        "NC maj. %",
        "NC min. %",
        "Amélio. %",
        "Conf. %",
        "Avanc. %",
        "Points %",
    ]
    fw_rows = []
    for stat in metrics["frameworks"]:
        fw_rows.append(
            [
                (stat["scope"], TEXT),
                (str(stat["planned"]), TEXT),
                (model.pct(stat["doc_rate"]), TEXT),
                (model.pct(stat["na_rate"]), TEXT),
                (model.pct(stat["to_complete_rate"]), TEXT),
                (model.pct(stat["nc_major_rate"]), RED if stat["nc_major"] else MUTED),
                (model.pct(stat["nc_minor_rate"]), AMBER if stat["nc_minor"] else MUTED),
                (model.pct(stat["improvement_rate"]), "#0369a1" if stat["improvement"] else MUTED),
                (model.pct(stat["conform_rate"]), GREEN if stat["conform"] else MUTED),
                (model.pct(stat["progress"]), TEXT),
                (model.pct(stat["points"]), TEXT),
            ]
        )
    _mini_table(body, fw_headers, fw_rows, [3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1])
    tk.Label(
        body,
        text="« Conf. % » est la part des questions conformes parmi les questions prévues ; « Points % » est la part des points satisfaits parmi les questions évaluées (formule N63:N66 du classeur).",
        font=font(7),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=1050,
    ).pack(fill="x", pady=(5, 0))
    tk.Label(
        body,
        text="Un point peut être associé à plusieurs référentiels : les totaux entre référentiels ne s’additionnent pas. Ces regroupements montrent les pratiques observées, pas une certification.",
        font=font(7),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=1050,
    ).pack(fill="x", pady=(6, 0))
    return card


def _mini_table(parent, headers, rows, weights):
    table = tk.Frame(parent, bg=CARD)
    table.pack(fill="x")
    for i, weight in enumerate(weights):
        table.columnconfigure(i, weight=weight, uniform="detail" if i > 0 else "")
    for i, header in enumerate(headers):
        tk.Label(
            table,
            text=header.upper(),
            font=(theme.SEMI, 7),
            bg=SUBTLE,
            fg=FAINT,
            anchor="w" if i == 0 else "center",
            padx=4,
            pady=4,
        ).grid(row=0, column=i, sticky="nsew", padx=(0, 1), pady=(0, 1))
    for r, row in enumerate(rows, 1):
        for c, (value, color) in enumerate(row):
            tk.Label(
                table,
                text=value,
                font=(theme.SEMI, 7) if c == 0 else font(7),
                bg=CARD,
                fg=color,
                anchor="w" if c == 0 else "center",
                padx=4,
                pady=3,
            ).grid(row=r, column=c, sticky="nsew", padx=(0, 1), pady=(0, 1))


def _insights_card(app, parent, metrics):
    card = Card(parent)
    body = card.body
    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    icon_tile(top, "sparkle", 32, ORANGE, ORANGE_SOFT).pack(side="left", padx=(0, 9))
    text = tk.Frame(top, bg=CARD)
    text.pack(side="left", fill="x", expand=True)
    tk.Label(text, text="Ce que montrent mes observations", font=(theme.SEMI, 10), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(text, text="Une lecture rapide pour préparer votre bilan.", font=font(8), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
    theme.button(top, "Compléter mon bilan", lambda: app.navigate("bilan"), kind="secondary", size=8).pack(side="right")

    lines = []
    if metrics["planned"] == 0:
        lines.append("Aucun périmètre actif : choisissez un référentiel pour démarrer.")
    else:
        lines.append(
            f"{metrics['planned']} questions sont prévues sur le périmètre ; "
            f"{metrics['evaluated']} sont évaluées ({model.pct(metrics['progress'])})."
        )
    lines.append(
        f"{metrics['documented']} constats sont documentés et "
        f"{metrics['planned'] - metrics['documented']} questions restent à documenter ou à justifier."
    )
    if metrics["priority_indices"]:
        r = app.state["risks"][metrics["priority_indices"][0]]
        lines.append(
            f"{metrics['admissible_count']} risque(s) admissible(s). Le plus prioritaire : « {widgets.truncate(r['title'], 58)} » "
            f"(maîtrise {r.get('control')}/5, gravité {model.risk_gravity(r)}/5)."
        )
    else:
        lines.append("Aucun risque admissible pour l’instant : complétez la cotation dans l’analyse des risques.")
    box = tk.Frame(body, bg=SUBTLE)
    box.pack(fill="x", pady=(9, 0))
    for line in lines:
        row = tk.Frame(box, bg=SUBTLE)
        row.pack(fill="x", padx=10, pady=2)
        dot = tk.Canvas(row, width=7, height=7, bg=SUBTLE, highlightthickness=0)
        dot.pack(side="left", padx=(0, 7), pady=6)
        dot.create_oval(1, 1, 6, 6, fill=ORANGE, outline="")
        lbl = tk.Label(row, text=line, font=font(8), bg=SUBTLE, fg=MUTED, anchor="w", justify="left", wraplength=780)
        lbl.pack(side="left", fill="x", expand=True)
    return card


def _documents_strip(app, parent):
    """Two internal risk and quality documents, one click away."""
    import documents

    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="x", padx=16, pady=10)
    left = tk.Frame(body, bg=CARD)
    left.pack(side="left", fill="x", expand=True)
    widgets.icon_tile(left, "sparkle", 38, ORANGE, ORANGE_SOFT).pack(side="left", padx=(0, 11))
    text = tk.Frame(left, bg=CARD)
    text.pack(side="left", fill="x", expand=True)
    tk.Label(text, text="Documents internes — Risques / Qualité", font=(theme.SEMI, 10), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    rapport_count = len(model.document_entries(app.state, "eatonnement"))
    note_count = len(model.document_entries(app.state, "opportunite"))
    tk.Label(
        text,
        text=(
            f"{rapport_count} rapport(s) et {note_count} note(s) conservés dans ce diagnostic. "
            "Chaque document est enregistré séparément et mis en forme pour vos destinataires."
        ),
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
    ).pack(fill="x", pady=(1, 0))
    links = tk.Frame(text, bg=CARD)
    links.pack(fill="x", pady=(2, 0))
    theme.link_button(links, "Objectifs SMART  →", lambda: app.navigate("objectives"), color=ORANGE_DARK, size=7).pack(side="left")
    theme.link_button(links, "Suivi objectifs & qualité  →", lambda: app.navigate("quality"), color="#5B21B6", size=7).pack(side="left", padx=(10, 0))

    right = tk.Frame(body, bg=CARD)
    right.pack(side="right")
    for kind, label, short in (
        ("eatonnement", "Rapport d'étonnement", "Rapport"),
        ("opportunite", "Note d'opportunité", "Note"),
    ):
        try:
            rows = documents.eatonnement_progress(app.state[kind]) if kind == "eatonnement" else documents.opportunite_progress(app.state[kind])
            pct = round(documents.progress(rows) * 100)
        except Exception:
            pct = 0
        box = tk.Frame(right, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
        box.pack(side="left", padx=(6, 0))
        inner = tk.Frame(box, bg=SUBTLE)
        inner.pack(padx=11, pady=6)
        head = tk.Frame(inner, bg=SUBTLE)
        head.pack(fill="x")
        count = len(model.document_entries(app.state, kind))
        tk.Label(head, text=f"{short} · {count}", font=(theme.SEMI, 8), bg=SUBTLE, fg=TEXT, anchor="w").pack(side="left")
        tk.Label(
            head,
            text=f"{pct} %",
            font=(theme.SEMI, 8),
            bg=SUBTLE,
            fg=GREEN if pct >= 90 else ORANGE,
            anchor="e",
        ).pack(side="right", padx=(12, 0))
        widgets.progress(inner, pct / 100, GREEN if pct >= 90 else ORANGE, width=132, height=4, bg=SUBTLE).pack(
            fill="x", pady=(3, 2)
        )
        theme.link_button(inner, f"Ouvrir {label}  →", lambda k=kind: app.navigate(k), color=ORANGE_DARK, size=7).pack(
            anchor="w"
        )
    return card


def _duerp_strip(app, parent, data):
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground="#F6D5B4")
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="x", padx=16, pady=12)
    left = tk.Frame(body, bg=CARD)
    left.pack(side="left", fill="x", expand=True)
    widgets.icon_tile(left, "shield", 40, "#D96A0B", "#FFF1E2").pack(side="left", padx=(0, 11))
    text = tk.Frame(left, bg=CARD)
    text.pack(side="left", fill="x", expand=True)
    head = tk.Frame(text, bg=CARD)
    head.pack(fill="x")
    tk.Label(head, text="DUERP — Document unique", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
    theme.badge(
        head,
        "Programme annuel requis" if data["pap_required"] else ("Mise à jour annuelle" if data["cse_required"] else "Dès le 1er salarié"),
        "#D96A0B",
        "#FFF1E2",
        size=6,
    ).pack(side="left", padx=6)
    tk.Label(
        text,
        text=f"{len(data['units'])} unité(s) de travail · {len(data['risks'])} risque(s) · dernière mise à jour {data['last_update'] or 'à renseigner'}",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
    ).pack(fill="x", pady=(1, 0))

    theme.button(body, "Ouvrir le DUERP", lambda: app.navigate("duerp"), kind="primary").pack(side="right")
    metrics = tk.Frame(body, bg=CARD)
    metrics.pack(side="right", padx=(12, 16))
    for label, value, color in [
        ("Criticité élevée", str(data["high_count"]), "#D64545"),
        ("Conformité", f"{data['compliance']*100:.0f} %", "#1B9A68"),
        ("Actions", f"{data['done_actions']}/{len(data['actions'])}", "#2F6FED"),
    ]:
        box = tk.Frame(metrics, bg=CARD)
        box.pack(side="left", padx=(0, 16))
        tk.Label(box, text=label.upper(), font=(theme.SEMI, 6), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
        tk.Label(box, text=value, font=(theme.SEMI, 13), bg=CARD, fg=color, anchor="w").pack(fill="x")
    return card
