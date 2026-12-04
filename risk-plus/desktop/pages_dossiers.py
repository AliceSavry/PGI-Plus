"""Multiple folders: companies, sites, client missions and training cases."""

from __future__ import annotations

import datetime as _dt
import tkinter as tk
from tkinter import messagebox, ttk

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
    VIOLET,
    VIOLET_SOFT,
    font,
)
from widgets import Card, PageScaffold, ScrollFrame, make_clickable


def _kind(kind):
    return model.DOSSIER_KINDS.get(kind, model.DOSSIER_KINDS["entreprise"])


def build_dossiers(app, parent):
    totals = model.workspace_totals(app.workspace)
    groups = model.entity_groups(app.workspace)
    current_year = str(_dt.date.today().year)
    this_year = sum(1 for d in app.workspace["dossiers"] if (d.get("diagnostic_date") or "")[:4] == current_year)
    sc = PageScaffold(
        app,
        parent,
        "Dossiers & entités",
        "Une entité, plusieurs diagnostics datés : l’historique reste intact",
    )
    theme.button(sc.actions, "+  Nouvelle entité", lambda: new_dossier_dialog(app), kind="primary").pack(
        side="right", padx=(6, 0)
    )
    theme.button(sc.actions, "Afficher les archives" if not app.show_archived else "Masquer les archives", lambda: _toggle_archives(app), kind="secondary").pack(
        side="right", padx=4
    )

    body = sc.content
    kpis = tk.Frame(body, bg=PAGE)
    kpis.pack(fill="x")
    for i in range(4):
        kpis.columnconfigure(i, weight=1, uniform="kdos")
    cards = [
        ("building", "Entités suivies", str(totals["entities"]), f"{totals['training']} dossier(s) fictif(s)", ORANGE, ORANGE_SOFT, None),
        ("folder", "Diagnostics", str(totals["diagnostics"]), f"{this_year} créé(s) en {current_year}", "#2F6FED", "#EAF1FF", None),
        ("shield", "Risques DUERP", str(totals["risks"]), f"{totals['high']} à criticité élevée", "#D64545", RED_SOFT, None),
        ("checklist", "Actions de prévention", str(totals["actions"]), "Tous diagnostics confondus", GREEN, GREEN_SOFT, None),
    ]
    for i, (icon, title, value, sub, accent, soft, frac) in enumerate(cards):
        widgets.stat_card(kpis, icon, title, value, sub, accent, soft, frac).grid(
            row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6)
        )

    if any(d.get("sample") for d in app.workspace["dossiers"]):
        note = tk.Frame(body, bg=AMBER_SOFT, highlightthickness=1, highlightbackground="#F1D6A4")
        note.pack(fill="x", pady=(12, 0))
        inner = tk.Frame(note, bg=AMBER_SOFT)
        inner.pack(fill="x", padx=12, pady=8)
        widgets.icon_canvas(inner, "sparkle", 15, AMBER, AMBER_SOFT).pack(side="left", padx=(0, 6))
        tk.Label(
            inner,
            text="Des dossiers d’exemple sont prêts, dont deux diagnostics de la même boulangerie (2025 et 2026). Ouvrez l’historique pour comparer les années.",
            font=font(8),
            bg=AMBER_SOFT,
            fg="#7A4F0B",
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

    bar = tk.Frame(body, bg=PAGE)
    bar.pack(fill="x", pady=(12, 8))
    search = widgets.PlaceholderEntry(
        bar,
        "Rechercher une entité, un client, une ville, un diagnostic…",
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
    search.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
    search.set_value(app.dossier_query)

    filters = tk.Frame(bar, bg=PAGE)
    filters.pack(side="right")
    _filter_chip(filters, "Tous", "Tous", app)
    for kind in model.DOSSIER_KINDS:
        _filter_chip(filters, _kind(kind)["label"], kind, app)

    grid_host = tk.Frame(body, bg=PAGE)
    grid_host.pack(fill="x", pady=(2, 0))

    def on_search(_event=None):
        app.dossier_query = search.real_value().strip()
        render_cards()

    search.bind("<KeyRelease>", on_search)

    def render_cards():
        for child in grid_host.winfo_children():
            child.destroy()
        query = app.dossier_query.lower()
        visible = []
        for group in groups:
            if group.get("archived") and not app.show_archived:
                continue
            if app.dossier_filter != "Tous" and group.get("kind") != app.dossier_filter:
                continue
            hay = " ".join(
                [str(group.get(k, "")) for k in ("name", "client", "site", "sector", "owner")]
                + [str(d.get(k, "")) for d in group["diagnostics"] for k in ("diagnostic_label", "code", "name")]
            ).lower()
            if query and query not in hay:
                continue
            visible.append(group)
        if not visible:
            widgets.empty_state(
                grid_host,
                "folder",
                "Aucune entité dans ce filtre",
                "Créez une entité, puis ajoutez-lui un diagnostic daté chaque année.",
                "Créer une entité",
                lambda: new_dossier_dialog(app),
            ).pack(fill="x", pady=10)
            return
        for i in range(3):
            grid_host.columnconfigure(i, weight=1, uniform="dossier")
        for idx, group in enumerate(visible):
            _entity_card(app, grid_host, group, render_cards).grid(
                row=idx // 3,
                column=idx % 3,
                sticky="nsew",
                padx=(0 if idx % 3 == 0 else 7, 0 if idx % 3 == 2 else 7),
                pady=(0, 12),
            )
        sc.finish()

    render_cards()
    sc.finish()


def _filter_chip(parent, text, value, app):
    active = app.dossier_filter == value
    btn = tk.Button(
        parent,
        text=text,
        command=lambda: _set_filter(app, value),
        font=font(8, active),
        bg=ORANGE_SOFT if active else CARD,
        fg=ORANGE_DARK if active else MUTED,
        activebackground=ORANGE_SOFT if active else SUBTLE,
        activeforeground=ORANGE_DARK if active else TEXT,
        bd=0,
        relief="flat",
        padx=9,
        pady=5,
        cursor="hand2",
        highlightthickness=1,
        highlightbackground=ORANGE if active else BORDER,
    )
    btn.pack(side="left", padx=(0, 4))


def _set_filter(app, value):
    app.dossier_filter = value
    app.reload_current()


def _toggle_archives(app):
    app.show_archived = not app.show_archived
    app.reload_current()


def _entity_card(app, parent, group, refresh):
    kind = _kind(group.get("kind"))
    latest = group["latest"]
    opened = next((d for d in group["diagnostics"] if d["id"] == app.workspace.get("active")), latest)
    summary = group["summary"]
    objectives = model.compute_objectives(latest["state"])
    active_here = any(d["id"] == app.workspace.get("active") for d in group["diagnostics"])
    card = tk.Frame(
        parent,
        bg=CARD,
        highlightthickness=1,
        highlightbackground=ORANGE if active_here else BORDER,
        highlightcolor=ORANGE,
    )
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="both", expand=True, padx=14, pady=12)

    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    widgets.icon_tile(top, kind["icon"], 38, kind["color"], kind["soft"]).pack(side="left", padx=(0, 10))
    names = tk.Frame(top, bg=CARD)
    names.pack(side="left", fill="x", expand=True)
    title = tk.Label(
        names,
        text=group.get("name", "Entité"),
        font=(theme.SEMI, 10),
        bg=CARD,
        fg=TEXT,
        anchor="w",
        justify="left",
        wraplength=250,
    )
    title.pack(fill="x")
    tk.Label(names, text=latest.get("code", ""), font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")

    badge_row = tk.Frame(body, bg=CARD)
    badge_row.pack(fill="x", pady=(8, 0))
    theme.badge(badge_row, kind["label"], kind["color"], kind["soft"], size=7).pack(side="left")
    theme.badge(badge_row, f"{group['count']} diagnostic{'s' if group['count'] > 1 else ''}", ORANGE_DARK, ORANGE_SOFT, size=7).pack(side="left", padx=4)
    if active_here:
        theme.badge(badge_row, "Ouvert", ORANGE_DARK, "#ffedd5", size=7).pack(side="left", padx=4)
    if group.get("archived"):
        theme.badge(badge_row, "Archivé", "#64748b", "#f1f5f9", size=7).pack(side="left", padx=4)
    if group.get("sample"):
        theme.badge(badge_row, "Exemple", "#92400e", "#fef3c7", size=7).pack(side="right")

    context_parts = []
    for value in (group.get("client"), group.get("site"), group.get("sector")):
        if value and value not in context_parts:
            context_parts.append(value)
    context = " · ".join(context_parts)
    if context:
        tk.Label(
            body,
            text=context,
            font=font(8),
            bg=CARD,
            fg=MUTED,
            anchor="w",
            justify="left",
            wraplength=300,
        ).pack(fill="x", pady=(7, 0))

    # One chip per year: clicking a chip opens that exact diagnostic.
    timeline = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    timeline.pack(fill="x", pady=(9, 0))
    tl = tk.Frame(timeline, bg=SUBTLE)
    tl.pack(fill="x", padx=8, pady=7)
    tk.Label(tl, text="HISTORIQUE", font=(theme.SEMI, 6), bg=SUBTLE, fg=FAINT, anchor="w").pack(fill="x")
    chips = tk.Frame(tl, bg=SUBTLE)
    chips.pack(fill="x", pady=(4, 0))
    for item in group["trend"][-4:]:
        opened_chip = item["id"] == opened["id"] and active_here
        chip = tk.Frame(
            chips,
            bg=CARD if not opened_chip else "#ffedd5",
            highlightthickness=1,
            highlightbackground=ORANGE if opened_chip else BORDER,
            cursor="hand2",
        )
        chip.pack(side="left", padx=(0, 4))
        inner = tk.Frame(chip, bg=chip.cget("bg"))
        inner.pack(padx=6, pady=3)
        tk.Label(inner, text=item["date"][-4:], font=font(6), bg=chip.cget("bg"), fg=MUTED).pack()
        tk.Label(inner, text=model.pct(item["quality"]), font=(theme.SEMI, 8), bg=chip.cget("bg"), fg=ORANGE_DARK if opened_chip else TEXT).pack()
        widgets.Tooltip(chip, f"{item['label']} · {item['evaluated']}/{item['planned']} questions évaluées · conformité {model.pct(item.get('conformity'))}")
        widgets.make_clickable(chip, lambda did=item["id"]: app.switch_dossier(did), chip.cget("bg"), "#fff7ed")

    metrics = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    metrics.pack(fill="x", pady=(7, 8))
    inner = tk.Frame(metrics, bg=SUBTLE)
    inner.pack(fill="x", padx=9, pady=7)
    inner.columnconfigure(0, weight=1)
    inner.columnconfigure(1, weight=1)
    _mini_metric(inner, "Avancement", model.pct(summary["quality_progress"]), f"{summary['quality_evaluated']}/{summary['quality_planned']} évaluées", 0)
    _mini_metric(inner, "DUERP", str(summary["duerp_risks"]), f"{summary['duerp_high']} élevé(s) · {summary['objectives']} objectif(s)", 1)

    foot = tk.Frame(body, bg=CARD)
    foot.pack(fill="x")
    theme.button(
        foot,
        "Ouvrir",
        lambda d=opened: app.switch_dossier(d["id"]),
        kind="primary",
        size=8,
    ).pack(side="right", padx=(4, 0))
    theme.button(
        foot,
        "Historique",
        lambda g=group: open_history(app, g["id"]),
        kind="secondary",
        size=8,
    ).pack(side="right", padx=4)
    widgets.icon_button(foot, "plus", lambda d=opened: new_diagnostic_dialog(app, d), CARD, SUBTLE, MUTED, 24, "Nouveau diagnostic daté").pack(side="right", padx=2)
    widgets.icon_button(foot, "settings", lambda d=opened: edit_dossier_dialog(app, d), CARD, SUBTLE, MUTED, 24, "Modifier").pack(side="right", padx=2)
    widgets.icon_button(
        foot,
        "archive",
        lambda g=group: _archive_entity(app, g, not g.get("archived")),
        CARD,
        SUBTLE,
        MUTED,
        24,
        "Restaurer l’entité" if group.get("archived") else "Archiver l’entité",
    ).pack(side="right", padx=2)

    make_clickable(top, lambda d=opened: app.switch_dossier(d["id"]))
    return card


def _archive_entity(app, group, archived):
    for dossier in group["diagnostics"]:
        dossier["archived"] = archived
    if archived and any(d["id"] == app.workspace.get("active") for d in group["diagnostics"]):
        remaining = [d for d in app.workspace["dossiers"] if not d.get("archived")]
        if remaining:
            app.switch_dossier(remaining[0]["id"])
    if not app.shot_mode:
        model.save_workspace(app.workspace)
    app.toast("Entité archivée" if archived else "Entité restaurée")
    app.reload_current()


def open_history(app, entity_id):
    group = next((g for g in model.entity_groups(app.workspace) if g["id"] == entity_id), None)
    if group is None:
        return
    win = app._modal(f"Historique — {group['name']}", 940, 730)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=22, pady=16)
    head = tk.Frame(body, bg=PAGE)
    head.pack(fill="x")
    tk.Label(head, text="Historique des diagnostics", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(side="left")
    theme.button(head, "+  Nouveau diagnostic", lambda: (win.destroy(), new_diagnostic_dialog(app, group["latest"])), kind="primary", size=8).pack(side="right")
    tk.Label(
        body,
        text=f"{group['name']} · {group['count']} diagnostic(s) conservé(s). Un nouveau diagnostic ne remplace jamais les précédents.",
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
    ).pack(fill="x", pady=(2, 8))

    diagnostics = group["diagnostics"]
    if len(diagnostics) >= 2:
        delta = model.diagnostic_delta(app.workspace, diagnostics[0])
        if delta:
            compare = tk.Frame(body, bg=VIOLET_SOFT, highlightthickness=1, highlightbackground="#DDD6FE")
            compare.pack(fill="x", pady=(0, 8))
            ci = tk.Frame(compare, bg=compare.cget("bg"))
            ci.pack(fill="x", padx=12, pady=8)
            tk.Label(ci, text="ÉVOLUTION DEPUIS LE DIAGNOSTIC PRÉCÉDENT", font=(theme.SEMI, 7), bg=compare.cget("bg"), fg="#5B21B6", anchor="w").pack(fill="x")
            line = tk.Frame(ci, bg=compare.cget("bg"))
            line.pack(fill="x", pady=(4, 0))
            previous = delta["previous"]
            tk.Label(line, text=f"{previous.get('diagnostic_label','')} → {diagnostics[0].get('diagnostic_label','')}", font=font(8), bg=compare.cget("bg"), fg="#5B21B6").pack(side="left", padx=(0, 14))
            for label, value, unit in (
                ("Qualité", delta["quality"] * 100, " pts"),
                ("Questions", delta["evaluated"], ""),
                ("Risques", delta["risks"], ""),
                ("Objectifs", delta["objectives"], ""),
            ):
                color = GREEN if value > 0 else (RED if value < 0 else MUTED)
                valor = f"{value:+.0f}{unit}" if unit else f"{value:+d}"
                box = tk.Frame(line, bg=compare.cget("bg"))
                box.pack(side="left", padx=(0, 14))
                tk.Label(box, text=label, font=font(6), bg=compare.cget("bg"), fg=MUTED).pack(anchor="w")
                tk.Label(box, text=valor, font=(theme.SEMI, 9), bg=compare.cget("bg"), fg=color).pack(anchor="w")

    scroll = ScrollFrame(body, bg=PAGE)
    scroll.pack(fill="both", expand=True)
    for dossier in diagnostics:
        summary = model.dossier_summary(dossier)
        active = dossier["id"] == app.workspace.get("active")
        row = tk.Frame(
            scroll.inner,
            bg=ORANGE_SOFT if active else CARD,
            highlightthickness=1,
            highlightbackground=ORANGE if active else BORDER,
        )
        row.pack(fill="x", pady=3)
        inner = tk.Frame(row, bg=row.cget("bg"))
        inner.pack(fill="x", padx=12, pady=9)
        line = tk.Frame(inner, bg=row.cget("bg"))
        line.pack(fill="x")
        tk.Label(line, text=dossier.get("diagnostic_label", "Diagnostic"), font=(theme.SEMI, 10), bg=row.cget("bg"), fg=TEXT).pack(side="left")
        theme.badge(line, model.fr_date(dossier.get("diagnostic_date", "")), MUTED, "#eef2f7", size=7).pack(side="left", padx=6)
        if active:
            theme.badge(line, "Ouvert", ORANGE_DARK, "#ffedd5", size=7).pack(side="left")
        if dossier.get("archived"):
            theme.badge(line, "Archivé", "#64748b", "#f1f5f9", size=7).pack(side="left", padx=4)
        if dossier.get("previous_id"):
            theme.badge(line, "Suite du précédent", "#5B21B6", "#F0EDFF", size=7).pack(side="left", padx=4)

        stats = tk.Frame(inner, bg=row.cget("bg"))
        stats.pack(fill="x", pady=(4, 0))
        tk.Label(
            stats,
            text=f"Qualité {model.pct(summary['quality_progress'])} · {summary['quality_evaluated']}/{summary['quality_planned']} évaluées · "
            f"{summary['duerp_risks']} risque(s) DUERP · {summary['objectives']} objectif(s) · maj {dossier.get('updated','')}",
            font=font(7),
            bg=row.cget("bg"),
            fg=MUTED,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        actions = tk.Frame(inner, bg=row.cget("bg"))
        actions.pack(fill="x", pady=(6, 0))
        theme.button(actions, "Ouvrir", lambda d=dossier: (win.destroy(), app.switch_dossier(d["id"])), kind="primary", size=8).pack(side="left")
        theme.button(actions, "Modifier", lambda d=dossier: (win.destroy(), edit_dossier_dialog(app, d)), kind="secondary", size=8).pack(side="left", padx=5)
        theme.button(actions, "Dupliquer", lambda d=dossier: (win.destroy(), _duplicate(app, d)), kind="secondary", size=8).pack(side="left", padx=5)
        theme.button(
            actions,
            "Restaurer" if dossier.get("archived") else "Archiver",
            lambda d=dossier: (win.destroy(), _archive(app, d, not d.get("archived"))),
            kind="secondary",
            size=8,
        ).pack(side="right", padx=4)
        theme.button(actions, "Supprimer", lambda d=dossier: (win.destroy(), delete_dossier(app, d)), kind="danger", size=8).pack(side="right", padx=4)

    scroll.bind_all_wheels()
    foot = tk.Frame(body, bg=PAGE)
    foot.pack(fill="x", pady=(9, 0))
    theme.button(foot, "Fermer", win.destroy).pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def new_diagnostic_dialog(app, source=None):
    source = source or app.active_dossier()
    if source is None:
        return None
    group = next((g for g in model.entity_groups(app.workspace) if g["id"] == source.get("entity_id")), None)
    count = group["count"] if group else 1
    default_label = f"Diagnostic {_dt.date.today().year}"
    if group:
        existing_labels = {d.get("diagnostic_label") for d in group["diagnostics"]}
        if default_label in existing_labels:
            suffix = 2
            while f"{default_label} · {suffix}" in existing_labels:
                suffix += 1
            default_label = f"{default_label} · {suffix}"
    win = app._modal("Nouveau diagnostic", 760, 640)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=24, pady=18)
    tk.Label(body, text="Nouveau diagnostic daté", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        body,
        text=f"{source.get('entity_name') or source.get('name')} conserve ses {count} diagnostic(s). "
        "Le nouveau reprend les informations de l’entité et, si vous le souhaitez, ses objectifs en cours ; "
        "le diagnostic lui-même démarre vierge. Rien n’est écrasé.",
        font=font(9),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=700,
    ).pack(fill="x", pady=(3, 12))

    reference = source
    vars = {
        "date": tk.StringVar(value=model.today_fr()),
        "label": tk.StringVar(value=default_label),
    }
    grid = tk.Frame(body, bg=PAGE)
    grid.pack(fill="x")
    _form_field(grid, "Date du nouveau diagnostic *", vars["date"], 0, 0, "JJ/MM/AAAA", 26)
    _form_field(grid, "Libellé du diagnostic *", vars["label"], 0, 1, "Ex. Diagnostic 2027", 32)

    if reference:
        card = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
        card.pack(fill="x", pady=(12, 0))
        ci = tk.Frame(card, bg=SUBTLE)
        ci.pack(fill="x", padx=12, pady=9)
        tk.Label(ci, text="DIAGNOSTIC DE DÉPART (CONSERVÉ)", font=(theme.SEMI, 7), bg=SUBTLE, fg=FAINT, anchor="w").pack(fill="x")
        tk.Label(
            ci,
            text=f"{reference.get('diagnostic_label','')} · {model.fr_date(reference.get('diagnostic_date',''))} · "
            f"qualité {model.pct(model.dossier_summary(reference)['quality_progress'])}",
            font=font(9),
            bg=SUBTLE,
            fg=TEXT,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

    copy_var = tk.BooleanVar(value=False)
    widgets.check_row(
        body,
        "Reprendre les risques et le plan d’actions du diagnostic précédent",
        copy_var,
        bg=PAGE,
        size=9,
    ).pack(fill="x", pady=(12, 0))
    copy_obj_var = tk.BooleanVar(value=True)
    widgets.check_row(
        body,
        "Reprendre les objectifs SMART encore en cours (le suivi continue)",
        copy_obj_var,
        bg=PAGE,
        size=9,
    ).pack(fill="x", pady=(4, 0))
    tk.Label(
        body,
        text="Laissez les risques décochés pour repartir d’un diagnostic réellement vierge. Les objectifs en cours sont repris par défaut pour ne pas casser le suivi annuel ; le DUERP et les documents joints restent propres à chaque diagnostic.",
        font=font(7),
        bg=PAGE,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=700,
    ).pack(fill="x", pady=(3, 0))

    error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(8, 0))
    buttons = tk.Frame(body, bg=PAGE)
    buttons.pack(fill="x", pady=(8, 0))
    theme.button(buttons, "Annuler", win.destroy).pack(side="left")

    def create():
        date_text = vars["date"].get().strip()
        if model.parse_date(date_text) is None:
            error.configure(text="Saisissez une date valide au format JJ/MM/AAAA.")
            return
        label = vars["label"].get().strip()
        if not label:
            error.configure(text="Donnez un libellé à ce diagnostic.")
            return
        dossier = model.add_diagnostic(
            app.workspace,
            source["id"],
            date_text=date_text,
            label=label,
            copy_risks=copy_var.get(),
            copy_actions=copy_var.get(),
            copy_objectives=copy_obj_var.get(),
        )
        if dossier is None:
            error.configure(text="Le diagnostic n’a pas pu être créé.")
            return
        if not app.shot_mode:
            model.save_workspace(app.workspace)
        win.destroy()
        app.switch_dossier(dossier["id"])
        app.toast(f"Nouveau diagnostic créé : {label} (l’ancien est conservé)")
        app.navigate("dashboard")

    theme.button(buttons, "Créer le diagnostic", create, kind="primary").pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def _mini_metric(parent, title, value, sub, col):
    box = tk.Frame(parent, bg=SUBTLE)
    box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
    tk.Label(box, text=title.upper(), font=(theme.SEMI, 6), bg=SUBTLE, fg=FAINT, anchor="w").pack(fill="x")
    tk.Label(box, text=value, font=(theme.SEMI, 12), bg=SUBTLE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(box, text=sub, font=font(6), bg=SUBTLE, fg=MUTED, anchor="w").pack(fill="x")


def _duplicate(app, dossier):
    copy_d = model.duplicate_dossier(app.workspace, dossier["id"])
    if copy_d is None:
        return
    error = model.save_workspace(app.workspace) if not app.shot_mode else None
    if error:
        app.toast(f"Sauvegarde impossible : {error}")
        return
    app.toast(f"Dossier dupliqué : {copy_d['name']}")
    app.reload_current()


def _archive(app, dossier, archived):
    dossier["archived"] = archived
    if archived and app.workspace.get("active") == dossier["id"]:
        remaining = [d for d in app.workspace["dossiers"] if not d.get("archived")]
        if remaining:
            app.switch_dossier(remaining[0]["id"])
    if not app.shot_mode:
        model.save_workspace(app.workspace)
    app.toast("Dossier archivé" if archived else "Dossier restauré")
    app.reload_current()


def delete_dossier(app, dossier):
    if len(app.workspace["dossiers"]) <= 1:
        messagebox.showinfo("Supprimer le dossier", "Gardez au moins un dossier dans l'application.", parent=app.root)
        return
    if not messagebox.askyesno(
        "Supprimer le dossier ?",
        f"Le dossier « {dossier['name']} » et toutes ses données seront supprimés.\nCette action est définitive.\n\nContinuer ?",
        parent=app.root,
    ):
        return
    model.remove_dossier(app.workspace, dossier["id"])
    if not app.shot_mode:
        model.save_workspace(app.workspace)
    app.state = model.active_dossier(app.workspace)["state"]
    app.toast("Dossier supprimé")
    app.reload_current()


def _parse_effectif(text):
    try:
        return max(0, int(str(text).strip() or 0))
    except ValueError:
        return 0


def new_dossier_dialog(app):
    win = app._modal("Nouveau dossier", 820, 720)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=24, pady=18)
    tk.Label(body, text="Nouveau dossier", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        body,
        text="Choisissez le type de dossier, puis renseignez son identité. Chaque dossier garde son diagnostic qualité et son DUERP séparés.",
        font=font(9),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=760,
    ).pack(fill="x", pady=(3, 10))

    kind_var = tk.StringVar(value="entreprise")
    kinds = tk.Frame(body, bg=PAGE)
    kinds.pack(fill="x")
    selectors = {}
    for i, (key, info) in enumerate(model.DOSSIER_KINDS.items()):
        kinds.columnconfigure(i, weight=1, uniform="kind")
        box = tk.Frame(kinds, bg=CARD, highlightthickness=1, highlightbackground=BORDER, cursor="hand2")
        box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 4, 0 if i == 3 else 4))
        inner = tk.Frame(box, bg=CARD)
        inner.pack(fill="both", expand=True, padx=9, pady=8)
        widgets.icon_canvas(inner, info["icon"], 22, info["color"], CARD).pack(anchor="w")
        tk.Label(inner, text=info["label"], font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w").pack(fill="x", pady=(4, 0))
        tk.Label(inner, text=info["hint"], font=font(7), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=160).pack(fill="x", pady=(1, 0))

        def select(_e=None, k=key, b=box):
            kind_var.set(k)
            for child in kinds.winfo_children():
                child.configure(highlightbackground=BORDER, bg=CARD)
                widgets.set_bg_tree(child, CARD)
            b.configure(highlightbackground=ORANGE)
            widgets.set_bg_tree(b, ORANGE_SOFT)

        for w in (box, inner):
            w.bind("<Button-1>", select, add="+")
        for child in inner.winfo_children():
            child.bind("<Button-1>", select, add="+")
        selectors[key] = select

    if selectors:
        selectors["entreprise"]()

    fields = tk.Frame(body, bg=PAGE)
    fields.pack(fill="x", pady=(12, 0))
    vars = {
        "name": tk.StringVar(),
        "client": tk.StringVar(),
        "entity": tk.StringVar(),
        "site": tk.StringVar(),
        "code": tk.StringVar(),
        "sector": tk.StringVar(),
        "effectif": tk.StringVar(value="0"),
        "owner": tk.StringVar(),
    }
    _form_field(fields, "Nom du dossier *", vars["name"], 0, 0, "Ex. Boulangerie Martin", 34)
    _form_field(fields, "Client / organisation", vars["client"], 0, 1, "Ex. Groupe Nova", 30)
    _form_field(fields, "Entité / site", vars["entity"], 1, 0, "Ex. Site Lyon", 34)
    _form_field(fields, "Ville / lieu", vars["site"], 1, 1, "Ex. Lyon", 30)
    _form_field(fields, "Code dossier", vars["code"], 2, 0, "Laisser vide pour DOS-004", 34)
    _form_field(fields, "Secteur / activité", vars["sector"], 2, 1, "Ex. logistique", 30)
    _form_field(fields, "Effectif (salariés)", vars["effectif"], 3, 0, "0", 34)
    _form_field(fields, "Responsable / apprenant", vars["owner"], 3, 1, "Ex. Camille Martin", 30)

    seed_row = tk.Frame(body, bg=PAGE)
    seed_row.pack(fill="x", pady=(8, 0))
    tk.Label(seed_row, text="Contenu de départ", font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w", width=24).pack(side="left")
    seed_var = tk.StringVar(value="Vierge")
    ttk.Combobox(
        seed_row,
        textvariable=seed_var,
        values=["Vierge", "Exemple DUERP (2 unités, actions à compléter)", "Copier le dossier actif"],
        state="readonly",
        width=42,
        style="App.TCombobox",
        font=font(9),
    ).pack(side="left", ipady=2)
    tk.Label(
        body,
        text="Le DUERP est obligatoire dès le premier salarié. Le type « Dossier fictif » est prévu pour les apprenants : il crée un cas vierge avec deux unités de travail.",
        font=font(7),
        bg=PAGE,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=760,
    ).pack(fill="x", pady=(7, 0))
    error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(6, 0))

    buttons = tk.Frame(body, bg=PAGE)
    buttons.pack(fill="x", pady=(10, 0))
    theme.button(buttons, "Annuler", win.destroy).pack(side="left")

    def create():
        name = vars["name"].get().strip()
        if not name:
            error.configure(text="Donnez un nom au dossier.")
            return
        seed = {"Vierge": "empty", "Exemple DUERP (2 unités, actions à compléter)": "training", "Copier le dossier actif": "copy"}[seed_var.get()]
        dossier = model.add_dossier(
            app.workspace,
            name,
            kind_var.get(),
            client=vars["client"].get().strip(),
            entity=vars["entity"].get().strip(),
            code=vars["code"].get().strip(),
            sector=vars["sector"].get().strip(),
            effectif=_parse_effectif(vars["effectif"].get()),
            site=vars["site"].get().strip(),
            owner=vars["owner"].get().strip(),
            seed=seed,
        )
        if not app.shot_mode:
            model.save_workspace(app.workspace)
        win.destroy()
        app.state = dossier["state"]
        app.switch_dossier(dossier["id"])
        app.toast(f"Dossier créé : {name}")
        app.navigate("dashboard")

    theme.button(buttons, "Créer le dossier", create, kind="primary").pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def edit_dossier_dialog(app, dossier):
    win = app._modal("Modifier le diagnostic", 760, 720)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=24, pady=18)
    tk.Label(body, text="Modifier le diagnostic", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        body,
        text="Le nom de l’entité est commun à tous ses diagnostics ; le libellé et la date ne concernent que celui-ci.",
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        wraplength=700,
    ).pack(fill="x", pady=(2, 10))
    vars = {
        "name": tk.StringVar(value=dossier.get("entity_name") or dossier.get("name", "")),
        "client": tk.StringVar(value=dossier.get("client", "")),
        "entity": tk.StringVar(value=dossier.get("entity", "")),
        "site": tk.StringVar(value=dossier.get("site", "")),
        "code": tk.StringVar(value=dossier.get("code", "")),
        "sector": tk.StringVar(value=dossier.get("sector", "")),
        "effectif": tk.StringVar(value=str(dossier.get("effectif", 0))),
        "owner": tk.StringVar(value=dossier.get("owner", "")),
        "diagnostic_label": tk.StringVar(value=dossier.get("diagnostic_label", "")),
        "diagnostic_date": tk.StringVar(value=model.fr_date(dossier.get("diagnostic_date", ""))),
    }
    fields = tk.Frame(body, bg=PAGE)
    fields.pack(fill="x")
    _form_field(fields, "Nom de l’entité *", vars["name"], 0, 0, "", 34)
    _form_field(fields, "Client / organisation", vars["client"], 0, 1, "", 30)
    _form_field(fields, "Entité / site", vars["entity"], 1, 0, "", 34)
    _form_field(fields, "Ville / lieu", vars["site"], 1, 1, "", 30)
    _form_field(fields, "Code dossier", vars["code"], 2, 0, "", 34)
    _form_field(fields, "Secteur / activité", vars["sector"], 2, 1, "", 30)
    _form_field(fields, "Effectif (salariés)", vars["effectif"], 3, 0, "", 34)
    _form_field(fields, "Responsable / apprenant", vars["owner"], 3, 1, "", 30)
    _form_field(fields, "Libellé du diagnostic *", vars["diagnostic_label"], 4, 0, "Ex. Diagnostic 2027", 34)
    _form_field(fields, "Date du diagnostic *", vars["diagnostic_date"], 4, 1, "JJ/MM/AAAA", 30)

    kind_var = tk.StringVar(value=dossier.get("kind", "entreprise"))
    row = tk.Frame(body, bg=PAGE)
    row.pack(fill="x", pady=(9, 0))
    tk.Label(row, text="Type de dossier", font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w", width=24).pack(side="left")
    ttk.Combobox(
        row,
        textvariable=kind_var,
        values=[info["label"] for info in model.DOSSIER_KINDS.values()],
        state="readonly",
        width=28,
        style="App.TCombobox",
        font=font(9),
    ).pack(side="left", ipady=2)
    labels = {info["label"]: key for key, info in model.DOSSIER_KINDS.items()}

    error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(8, 0))
    buttons = tk.Frame(body, bg=PAGE)
    buttons.pack(fill="x", pady=(10, 0))
    theme.button(buttons, "Annuler", win.destroy).pack(side="left")
    theme.button(buttons, "Supprimer ce diagnostic", lambda: (win.destroy(), delete_dossier(app, dossier)), kind="danger").pack(side="left", padx=8)

    def apply():
        name = vars["name"].get().strip()
        if not name:
            error.configure(text="Le nom de l’entité est obligatoire.")
            return
        label = vars["diagnostic_label"].get().strip()
        if not label:
            error.configure(text="Le libellé du diagnostic est obligatoire.")
            return
        parsed = model.parse_date(vars["diagnostic_date"].get().strip())
        if parsed is None:
            error.configure(text="La date du diagnostic doit être au format JJ/MM/AAAA.")
            return
        old_name = dossier.get("entity_name") or dossier.get("name")
        dossier.update(
            {
                "name": name,
                "kind": labels.get(kind_var.get(), "entreprise"),
                "client": vars["client"].get().strip() or name,
                "entity": vars["entity"].get().strip(),
                "site": vars["site"].get().strip(),
                "code": vars["code"].get().strip(),
                "sector": vars["sector"].get().strip(),
                "effectif": _parse_effectif(vars["effectif"].get()),
                "owner": vars["owner"].get().strip(),
                "entity_name": name,
                "diagnostic_label": label,
                "diagnostic_date": parsed.isoformat(),
            }
        )
        meta = dossier["state"]["meta"]
        meta.update(
            {
                "entreprise": name,
                "client": dossier["client"],
                "site": dossier["site"],
                "activite": dossier["sector"],
                "effectif": dossier["effectif"],
                "etudiant": dossier["owner"],
                "date": parsed.strftime("%d/%m/%Y"),
            }
        )
        if name != old_name:
            for other in model.diagnostics_for_entity(app.workspace, dossier.get("entity_id")):
                if other["id"] == dossier["id"]:
                    continue
                other["name"] = name
                other["entity_name"] = name
                other["state"]["meta"]["entreprise"] = name
        if not app.shot_mode:
            model.save_workspace(app.workspace)
        win.destroy()
        app.update_dossier_label()
        app.reload_current()
        app.toast("Diagnostic mis à jour")

    theme.button(buttons, "Enregistrer", apply, kind="primary").pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def _form_field(parent, label, variable, row, col, hint, width):
    box = tk.Frame(parent, bg=PAGE)
    box.grid(row=row, column=col, sticky="ew", padx=(0 if col == 0 else 10, 0), pady=4)
    parent.columnconfigure(col, weight=1, uniform="field")
    tk.Label(box, text=label, font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x")
    entry = tk.Entry(
        box,
        textvariable=variable,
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
