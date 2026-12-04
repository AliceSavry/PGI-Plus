"""Objectifs SMART: definition, required fields and guided S/A validation."""

from __future__ import annotations

import copy
import tkinter as tk
from tkinter import messagebox, ttk

import model
import theme
import widgets
from theme import (
    AMBER,
    AMBER_SOFT,
    BLUE,
    BLUE_SOFT,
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
from widgets import PageScaffold

TONES = {
    "green": (GREEN, GREEN_SOFT),
    "red": (RED, RED_SOFT),
    "amber": (AMBER, AMBER_SOFT),
    "blue": (BLUE, BLUE_SOFT),
    "violet": (VIOLET, VIOLET_SOFT),
    "muted": (MUTED, SUBTLE),
}
STATUS_TONES = {
    "Brouillon": (MUTED, SUBTLE),
    "En cours": (BLUE, BLUE_SOFT),
    "Atteint": (GREEN, GREEN_SOFT),
    "Partiel": (AMBER, AMBER_SOFT),
    "Abandonné": (MUTED, SUBTLE),
}


def build_objectives(app, parent):
    stats = model.compute_objectives(app.state)
    sc = PageScaffold(
        app,
        parent,
        "Objectifs SMART",
        "Un résultat précis, une mesure, des moyens et une échéance — le S et le A sont testés",
    )
    theme.button(sc.actions, "+  Nouvel objectif", lambda: objective_dialog(app), kind="primary").pack(
        side="right", padx=(6, 0)
    )
    theme.button(sc.actions, "Voir le suivi", lambda: app.navigate("quality"), kind="secondary").pack(side="right", padx=4)

    body = sc.content
    kpis = tk.Frame(body, bg=PAGE)
    kpis.pack(fill="x")
    for i in range(4):
        kpis.columnconfigure(i, weight=1, uniform="kobj")
    late_or_risk = stats["late"] + stats["at_risk"]
    cards = [
        ("target", "Objectifs actifs", str(stats["active"]), f"{stats['drafts']} brouillon(s) à compléter", ORANGE, ORANGE_SOFT, None),
        ("check", "Validés SMART", str(stats["valid"]), f"sur {stats['active']} objectif(s) actif(s)", GREEN, GREEN_SOFT, (stats["valid"] / stats["active"]) if stats["active"] else None),
        ("chart", "Avancement moyen", model.pct(stats["avg_progress"]), "Mesure ou avancement déclaré", BLUE, BLUE_SOFT, stats["avg_progress"]),
        ("clock", "À risque / en retard", str(late_or_risk), f"{stats['achieved']} objectif(s) atteint(s)", RED if late_or_risk else MUTED, RED_SOFT if late_or_risk else SUBTLE, None),
    ]
    for i, (icon, title, value, sub, accent, soft, frac) in enumerate(cards):
        widgets.stat_card(kpis, icon, title, value, sub, accent, soft, frac).grid(
            row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6)
        )

    columns = tk.Frame(body, bg=PAGE)
    columns.pack(fill="x", pady=(14, 0))
    left = tk.Frame(columns, bg=PAGE)
    left.pack(side="left", fill="both", expand=True)
    right = tk.Frame(columns, bg=PAGE, width=392)
    right.pack(side="right", fill="y", padx=(12, 0))
    right.pack_propagate(False)

    # ------------------------------------------------------------- list
    list_card = tk.Frame(left, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    list_card.pack(fill="x")
    head = tk.Frame(list_card, bg=CARD)
    head.pack(fill="x", padx=16, pady=(14, 0))
    tk.Label(head, text="Mes objectifs", font=(theme.SEMI, 12), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
    tk.Label(head, text="Cliquez sur un objectif pour le modifier.", font=font(8), bg=CARD, fg=MUTED).pack(side="right")
    filters = tk.Frame(list_card, bg=CARD)
    filters.pack(fill="x", padx=16, pady=(8, 6))
    current_filter = getattr(app, "objective_filter", "Tous")
    for label in ["Tous", "À suivre", "Brouillons", "À risque", "Atteints"]:
        _filter_chip(filters, label, label, current_filter, app)

    rows_host = tk.Frame(list_card, bg=CARD)
    rows_host.pack(fill="x", padx=12, pady=(0, 12))

    visible = []
    for row in stats["rows"]:
        obj = row["objective"]
        if current_filter == "À suivre" and obj.get("status") not in ("En cours", "Partiel"):
            continue
        if current_filter == "Brouillons" and (row["valid"] and obj.get("status") != "Brouillon"):
            continue
        if current_filter == "À risque" and row["health"]["key"] not in ("risk", "late"):
            continue
        if current_filter == "Atteints" and row["health"]["key"] != "done":
            continue
        visible.append(row)

    if not stats["rows"]:
        widgets.empty_state(
            rows_host,
            "target",
            "Aucun objectif SMART pour l’instant",
            "Définissez un résultat, sa mesure, les moyens et une échéance. Le S et le A sont vérifiés pas à pas.",
            "Définir un objectif",
            lambda: objective_dialog(app),
        ).pack(fill="x", pady=12)
    elif not visible:
        widgets.empty_state(
            rows_host,
            "filter",
            "Aucun objectif dans ce filtre",
            "Choisissez « Tous » pour retrouver vos objectifs.",
            "Tout afficher",
            lambda: _set_filter(app, "Tous"),
        ).pack(fill="x", pady=12)
    else:
        for row in visible:
            _objective_card(app, rows_host, row).pack(fill="x", pady=(0, 8))

    _validation_guide(right, stats)
    _upcoming_card(app, right, stats)
    sc.finish()


def _filter_chip(parent, text, value, active_value, app):
    active = active_value == value
    btn = tk.Button(
        parent,
        text=text,
        command=lambda v=value: _set_filter(app, v),
        font=font(8, active),
        bg=ORANGE_SOFT if active else SUBTLE,
        fg=ORANGE_DARK if active else MUTED,
        activebackground=ORANGE_SOFT if active else "#eef2f7",
        activeforeground=ORANGE_DARK,
        bd=0,
        relief="flat",
        padx=9,
        pady=4,
        cursor="hand2",
        highlightthickness=1,
        highlightbackground=ORANGE if active else BORDER,
    )
    btn.pack(side="left", padx=(0, 4))


def _set_filter(app, value):
    app.objective_filter = value
    app.reload_current()


def _letter_pill(parent, letter, ok):
    fg, bg = (GREEN, GREEN_SOFT) if ok else (AMBER, AMBER_SOFT)
    return tk.Label(parent, text=letter, font=(theme.SEMI, 8), bg=bg, fg=fg, width=2, pady=1)


def _objective_card(app, parent, row):
    obj = row["objective"]
    checks = row["checks"]
    health = row["health"]
    progress = row["progress"]
    status = obj.get("status", "Brouillon")
    status_fg, status_bg = STATUS_TONES.get(status, (MUTED, SUBTLE))
    health_fg, health_bg = TONES.get(health.get("tone", "muted"), (MUTED, SUBTLE))

    card = tk.Frame(parent, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    body = tk.Frame(card, bg=SUBTLE)
    body.pack(fill="x", padx=12, pady=10)

    head = tk.Frame(body, bg=SUBTLE)
    head.pack(fill="x")
    title = tk.Label(
        head,
        text=obj.get("title") or "Objectif sans nom",
        font=(theme.SEMI, 10),
        bg=SUBTLE,
        fg=TEXT,
        anchor="w",
        justify="left",
        wraplength=560,
        cursor="hand2",
    )
    title.pack(side="left", fill="x", expand=True)
    theme.badge(head, status, status_fg, status_bg, size=7).pack(side="right", padx=(4, 0))
    theme.badge(head, health["label"], health_fg, health_bg, size=7).pack(side="right")

    result = obj["s"].get("result", "").strip()
    if result and result != obj.get("title"):
        tk.Label(
            body,
            text=result,
            font=font(8),
            bg=SUBTLE,
            fg=MUTED,
            anchor="w",
            justify="left",
            wraplength=640,
        ).pack(fill="x", pady=(3, 0))

    letters = tk.Frame(body, bg=SUBTLE)
    letters.pack(fill="x", pady=(6, 0))
    for key, letter, name in model.SMART_LETTERS:
        pill = _letter_pill(letters, letter, checks[key]["valid"])
        pill.pack(side="left", padx=(0, 2))
        pill.bind("<Button-1>", lambda e, o=obj: objective_dialog(app, o), add="+")
    tk.Label(
        letters,
        text=f"{model.objective_valid_count(obj)}/5 lettres validées",
        font=font(7),
        bg=SUBTLE,
        fg=FAINT,
    ).pack(side="left", padx=(6, 0))
    theme.badge(letters, obj.get("priority", "Moyenne"), MUTED, "#eef2f7", size=6).pack(side="right")

    measure = tk.Frame(body, bg=SUBTLE)
    measure.pack(fill="x", pady=(7, 2))
    m = obj["m"]
    baseline = m.get("baseline") or "—"
    target = m.get("target") or "—"
    current = m.get("current") or "—"
    indicator = m.get("indicator") or "Indicateur à définir"
    unit = m.get("unit") or ""
    tk.Label(
        measure,
        text=f"{indicator} · {baseline} → {target} {unit} · aujourd’hui {current}",
        font=font(8),
        bg=SUBTLE,
        fg=TEXT if m.get("indicator") else AMBER,
        anchor="w",
    ).pack(side="left", fill="x", expand=True)
    tk.Label(measure, text=model.pct(progress), font=(theme.SEMI, 9), bg=SUBTLE, fg=ORANGE_DARK).pack(side="right")
    widgets.progress_bar(body, progress, ORANGE, bg=SUBTLE, height=6).pack(fill="x", pady=(2, 7))

    foot = tk.Frame(body, bg=SUBTLE)
    foot.pack(fill="x")
    deadline = obj["t"].get("deadline") or "échéance à définir"
    milestone = model.objective_next_milestone(obj)
    left_text = f"Échéance {deadline}"
    if milestone:
        left_text += f" · prochain jalon : {milestone.get('label','')} ({milestone.get('date','')})"
    tk.Label(foot, text=left_text, font=font(7), bg=SUBTLE, fg=MUTED, anchor="w").pack(side="left", fill="x", expand=True)
    if obj.get("owner"):
        tk.Label(foot, text=obj["owner"], font=font(7), bg=SUBTLE, fg=FAINT).pack(side="left", padx=6)
    theme.button(foot, "Mettre à jour", lambda o=obj: update_objective_dialog(app, o), kind="secondary", size=7).pack(side="right", padx=(4, 0))
    theme.button(foot, "Modifier", lambda o=obj: objective_dialog(app, o), kind="secondary", size=7).pack(side="right", padx=4)
    widgets.icon_button(foot, "trash", lambda o=obj: _delete_objective(app, o), SUBTLE, RED_SOFT, RED, 22, "Supprimer").pack(side="right", padx=2)

    widgets.make_clickable(head, lambda o=obj: objective_dialog(app, o))
    return card


def _validation_guide(parent, stats):
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    card.pack(fill="x")
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="x", padx=14, pady=12)
    widgets.icon_canvas(body, "scale", 18, ORANGE_DARK, CARD).pack(side="left", padx=(0, 7))
    tk.Label(body, text="Comment valider le S et le A", font=(theme.SEMI, 11), bg=CARD, fg=TEXT).pack(side="left")
    tk.Label(
        card,
        text="Le S se prouve par la précision du résultat ; le A se prouve par des preuves de faisabilité, pas par une opinion.",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=340,
    ).pack(fill="x", padx=14, pady=(5, 8))

    s_text = (
        "S — quatre tests : un verbe d’action, un périmètre nommé, un public identifié, un seul résultat. "
        "La case « un seul résultat » est obligatoire : elle vous force à relire."
    )
    a_text = (
        "A — quatre preuves : la mesure de départ, les moyens du R, les obstacles et leurs parades, "
        "au moins un jalon daté. Il faut au moins 3 preuves sur 4 et une confiance de 3/5."
    )
    for letter, text, color, soft in (("S", s_text, ORANGE_DARK, ORANGE_SOFT), ("A", a_text, VIOLET, VIOLET_SOFT)):
        row = tk.Frame(card, bg=soft)
        row.pack(fill="x", padx=12, pady=(0, 6))
        tk.Label(row, text=letter, font=(theme.SEMI, 11), bg=soft, fg=color, width=2).pack(side="left", padx=(6, 4), pady=5)
        tk.Label(row, text=text, font=font(7), bg=soft, fg=TEXT, anchor="w", justify="left", wraplength=310).pack(side="left", fill="x", expand=True, padx=(0, 6), pady=5)

    counts = tk.Frame(card, bg=CARD)
    counts.pack(fill="x", padx=14, pady=(2, 10))
    for key, letter, name in model.SMART_LETTERS:
        active = stats["active"]
        ok = stats["letters"].get(key, 0)
        fg, bg = (GREEN, GREEN_SOFT) if active and ok == active else (AMBER, AMBER_SOFT)
        chip = tk.Frame(counts, bg=bg, highlightthickness=1, highlightbackground=fg)
        chip.pack(side="left", padx=(0, 3))
        tk.Label(chip, text=f"{letter} {ok}/{active}", font=(theme.SEMI, 7), bg=bg, fg=fg, padx=4, pady=2).pack()


def _upcoming_card(app, parent, stats):
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    card.pack(fill="x", pady=(12, 0))
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="x", padx=14, pady=12)
    widgets.icon_canvas(body, "calendar", 17, ORANGE_DARK, CARD).pack(side="left", padx=(0, 7))
    tk.Label(body, text="Prochains jalons", font=(theme.SEMI, 11), bg=CARD, fg=TEXT).pack(side="left")

    upcoming = []
    for row in stats["rows"]:
        obj = row["objective"]
        if obj.get("status") in ("Atteint", "Abandonné"):
            continue
        for ms in obj["a"].get("milestones") or []:
            when = model.parse_date(ms.get("date", ""))
            if when is not None and str(ms.get("label") or "").strip():
                upcoming.append((when, obj, ms))
    upcoming.sort(key=lambda item: item[0])
    if not upcoming:
        tk.Label(
            card,
            text="Aucun jalon daté. Ajoutez une étape intermédiaire dans le A d’un objectif.",
            font=font(8),
            bg=CARD,
            fg=MUTED,
            anchor="w",
            justify="left",
            wraplength=340,
        ).pack(fill="x", padx=14, pady=(6, 12))
        return
    for when, obj, ms in upcoming[:5]:
        row = tk.Frame(card, bg=CARD, cursor="hand2")
        row.pack(fill="x", padx=12, pady=2)
        tk.Label(row, text=when.strftime("%d/%m"), font=(theme.SEMI, 8), bg=CARD, fg=ORANGE_DARK, width=6, anchor="w").pack(side="left")
        tk.Label(
            row,
            text=f"{ms.get('label')} · {theme.truncate(obj.get('title',''), 34)}",
            font=font(8),
            bg=CARD,
            fg=TEXT,
            anchor="w",
            justify="left",
            wraplength=280,
        ).pack(side="left", fill="x", expand=True)
        widgets.make_clickable(row, lambda o=obj: objective_dialog(app, o))
    tk.Frame(card, bg=CARD, height=8).pack()


# ------------------------------------------------------------------ editor
def _section(parent, letter, title, subtitle):
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    card.pack(fill="x", pady=(0, 10))
    head = tk.Frame(card, bg=CARD)
    head.pack(fill="x", padx=14, pady=(11, 4))
    tk.Label(head, text=letter, font=(theme.SEMI, 12), bg=ORANGE_SOFT, fg=ORANGE_DARK, width=2).pack(side="left", padx=(0, 8), pady=2)
    text = tk.Frame(head, bg=CARD)
    text.pack(side="left", fill="x", expand=True)
    tk.Label(text, text=title, font=(theme.SEMI, 10), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    if subtitle:
        tk.Label(text, text=subtitle, font=font(7), bg=CARD, fg=MUTED, anchor="w", justify="left").pack(fill="x")
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="x", padx=14, pady=(4, 12))
    return body


def _label(parent, text, required=False):
    row = tk.Frame(parent, bg=CARD)
    row.pack(fill="x", pady=(5, 0))
    shown = text
    if required and not text.rstrip().endswith("*"):
        shown = text.rstrip() + " *"
    tk.Label(row, text=shown, font=(theme.SEMI, 8), bg=CARD, fg=MUTED if not required else TEXT, anchor="w").pack(side="left")
    return row


def _line(parent, label, var, required=False, hint=""):
    _label(parent, label, required)
    entry = widgets.entry(parent, textvariable=var)
    entry.pack(fill="x", ipady=4, pady=(2, 0))
    if hint:
        tk.Label(parent, text=hint, font=font(7), bg=CARD, fg=FAINT, anchor="w", justify="left").pack(fill="x", pady=(1, 0))
    return entry


def _grid_line(parent, label, var, row, col, required=False, hint=""):
    box = tk.Frame(parent, bg=CARD)
    box.grid(row=row, column=col, sticky="ew", padx=(0 if col == 0 else 8, 0), pady=(5, 0))
    parent.columnconfigure(col, weight=1, uniform="smartfield")
    _label(box, label, required)
    entry = widgets.entry(box, textvariable=var)
    entry.pack(fill="x", ipady=4, pady=(2, 0))
    if hint:
        tk.Label(box, text=hint, font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x", pady=(1, 0))
    return entry


def _area(parent, label, value, required=False, height=3, hint=""):
    _label(parent, label, required)
    text = widgets.textbox(parent, height=height, bg=SUBTLE)
    text.pack(fill="x", pady=(2, 0))
    if value:
        text.insert("1.0", value)
    if hint:
        tk.Label(parent, text=hint, font=font(7), bg=CARD, fg=FAINT, anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(1, 0))
    return text


def _confidence(parent, var):
    row = tk.Frame(parent, bg=CARD)
    row.pack(fill="x", pady=(4, 0))
    buttons = []

    def draw():
        try:
            selected = int(var.get())
        except (TypeError, ValueError):
            selected = 0
        for index, button in enumerate(buttons, 1):
            active = index == selected
            button.configure(
                bg=ORANGE if active else SUBTLE,
                fg="#ffffff" if active else TEXT,
                activebackground=ORANGE_DARK if active else "#eef2f7",
                activeforeground="#ffffff" if active else TEXT,
                highlightbackground=ORANGE if active else BORDER,
            )

    def choose(value):
        var.set(value)
        draw()

    for value in range(1, 6):
        button = tk.Button(
            row,
            text=str(value),
            command=lambda v=value: choose(v),
            font=font(9, True),
            bg=SUBTLE,
            fg=TEXT,
            bd=0,
            relief="flat",
            width=3,
            pady=4,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        button.pack(side="left", padx=(0, 5))
        buttons.append(button)
    tk.Label(row, text="1 = très incertain · 5 = très confiant", font=font(7), bg=CARD, fg=FAINT).pack(side="left", padx=6)
    var.trace_add("write", lambda *_: draw())
    draw()


def objective_dialog(app, obj=None):
    is_new = obj is None
    if is_new:
        next_id = max([o.get("id", 0) for o in app.state.get("objectives", [])] + [0]) + 1
        base = model.empty_objective(next_id)
        base["owner"] = app.state["meta"].get("etudiant", "")
    else:
        base = copy.deepcopy(model.normalize_objective(obj, obj.get("id", 1)))

    win = app._modal("Objectif SMART", 1080, 800)
    outer = tk.Frame(win, bg=PAGE)
    outer.pack(fill="both", expand=True, padx=16, pady=12)
    head = tk.Frame(outer, bg=PAGE)
    head.pack(fill="x")
    title_box = tk.Frame(head, bg=PAGE)
    title_box.pack(side="left", fill="x", expand=True)
    tk.Label(title_box, text="Nouvel objectif SMART" if is_new else "Modifier l’objectif SMART", font=(theme.SEMI, 17), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        title_box,
        text="Les zones marquées * sont obligatoires. Enregistrez un brouillon à tout moment, validez quand les cinq lettres passent au vert.",
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
    ).pack(fill="x")
    columns = tk.Frame(outer, bg=PAGE)
    columns.pack(fill="both", expand=True, pady=(10, 0))
    left = tk.Frame(columns, bg=PAGE)
    left.pack(side="left", fill="both", expand=True)
    right = tk.Frame(columns, bg=PAGE, width=318)
    right.pack(side="right", fill="y", padx=(12, 0))
    right.pack_propagate(False)

    form_scroll = widgets.ScrollFrame(left, bg=PAGE)
    form_scroll.pack(fill="both", expand=True)
    form = tk.Frame(form_scroll.inner, bg=PAGE)
    form.pack(fill="x", padx=(0, 8))

    vars = {
        "title": tk.StringVar(value=base.get("title", "")),
        "owner": tk.StringVar(value=base.get("owner", "")),
        "priority": tk.StringVar(value=base.get("priority", "Moyenne")),
        "status": tk.StringVar(value=base.get("status", "Brouillon")),
        "manual_progress": tk.StringVar(value=str(base.get("manual_progress", 0))),
        "result": tk.StringVar(value=base["s"].get("result", "")),
        "scope": tk.StringVar(value=base["s"].get("scope", "")),
        "audience": tk.StringVar(value=base["s"].get("audience", "")),
        "single": tk.BooleanVar(value=bool(base["s"].get("single"))),
        "indicator": tk.StringVar(value=base["m"].get("indicator", "")),
        "unit": tk.StringVar(value=base["m"].get("unit", "")),
        "baseline": tk.StringVar(value=str(base["m"].get("baseline", ""))),
        "target": tk.StringVar(value=str(base["m"].get("target", ""))),
        "current": tk.StringVar(value=str(base["m"].get("current", ""))),
        "source": tk.StringVar(value=base["m"].get("source", "")),
        "frequency": tk.StringVar(value=base["m"].get("frequency", "Mensuelle")),
        "obstacles": tk.StringVar(value=base["a"].get("obstacles", "")),
        "confidence": tk.IntVar(value=int(base["a"].get("confidence", 3))),
        "done_before": tk.BooleanVar(value=bool(base["a"].get("done_before"))),
        "means_ready": tk.BooleanVar(value=bool(base["a"].get("means_ready"))),
        "resources": tk.StringVar(value=base["r"].get("resources", "")),
        "people": tk.StringVar(value=base["r"].get("people", "")),
        "budget": tk.StringVar(value=str(base["r"].get("budget", ""))),
        "time": tk.StringVar(value=base["r"].get("time", "")),
        "confirmed": tk.BooleanVar(value=bool(base["r"].get("confirmed"))),
        "start": tk.StringVar(value=base["t"].get("start", "")),
        "deadline": tk.StringVar(value=base["t"].get("deadline", "")),
    }
    milestone_vars = []
    source_milestones = list(base["a"].get("milestones") or [])
    while len(source_milestones) < 3:
        source_milestones.append({"label": "", "date": "", "target": ""})
    for ms in source_milestones[:3]:
        milestone_vars.append(
            {
                "label": tk.StringVar(value=ms.get("label", "")),
                "date": tk.StringVar(value=ms.get("date", "")),
                "target": tk.StringVar(value=ms.get("target", "")),
            }
        )

    # ------------------------------------------------------- identification
    ident = _section(form, "i", "L’essentiel", "Le nom court apparaît dans les listes et le tableau de bord.")
    _line(ident, "Nom court de l’objectif *", vars["title"], required=True, hint="Ex. Réduire les non-conformités d’hygiène")
    grid0 = tk.Frame(ident, bg=CARD)
    grid0.pack(fill="x", pady=(4, 0))
    _grid_line(grid0, "Responsable", vars["owner"], 0, 0)
    pbox = tk.Frame(grid0, bg=CARD)
    pbox.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=(5, 0))
    grid0.columnconfigure(1, weight=1, uniform="smartfield")
    _label(pbox, "Priorité")
    ttk.Combobox(pbox, textvariable=vars["priority"], values=model.SMART_PRIORITIES, state="readonly", style="App.TCombobox", font=font(9)).pack(fill="x", pady=(2, 0), ipady=3)
    sbox = tk.Frame(grid0, bg=CARD)
    sbox.grid(row=0, column=2, sticky="ew", padx=(8, 0), pady=(5, 0))
    grid0.columnconfigure(2, weight=1, uniform="smartfield")
    _label(sbox, "Statut")
    ttk.Combobox(sbox, textvariable=vars["status"], values=model.SMART_STATUSES, state="readonly", style="App.TCombobox", font=font(9)).pack(fill="x", pady=(2, 0), ipady=3)

    # ------------------------------------------------------------------ S
    s = _section(form, "S", "Spécifique — un seul résultat, un périmètre, un public", "Le test automatique cherche un verbe d’action et signale les formules vagues.")
    res = _area(s, "Résultat attendu *", base["s"].get("result", ""), required=True, height=3,
                hint="Un verbe + un résultat observable. Ex. « Réduire de 6 à 2 les non-conformités d’hygiène ».")
    sq = tk.Frame(s, bg=CARD)
    sq.pack(fill="x", pady=(4, 0))
    _grid_line(sq, "Périmètre concerné *", vars["scope"], 0, 0, required=True, hint="Site, atelier, service, processus.")
    _grid_line(sq, "Personnes ou clients concernés *", vars["audience"], 0, 1, required=True, hint="Équipe, clients, fournisseurs.")
    widgets.check_row(
        s,
        "Après relecture, il s’agit d’un seul résultat (pas une liste de souhaits)",
        vars["single"],
        bg=CARD,
        size=8,
    ).pack(fill="x", pady=(8, 0))

    # ------------------------------------------------------------------ M
    m = _section(form, "M", "Mesurable — un indicateur, un départ et une cible chiffrés", "Sans source de mesure, la cible ne pourra pas être prouvée.")
    gm = tk.Frame(m, bg=CARD)
    gm.pack(fill="x")
    _grid_line(gm, "Indicateur *", vars["indicator"], 0, 0, required=True, hint="Ex. non-conformités par audit")
    _grid_line(gm, "Unité *", vars["unit"], 0, 1, required=True, hint="%, jours, €, nombre…")
    _grid_line(gm, "Valeur de départ *", vars["baseline"], 1, 0, required=True, hint="Situation mesurée aujourd’hui.")
    _grid_line(gm, "Cible *", vars["target"], 1, 1, required=True, hint="Résultat à atteindre.")
    _grid_line(gm, "Valeur actuelle", vars["current"], 2, 0, hint="Sert à calculer l’avancement.")
    _grid_line(gm, "Source de la mesure *", vars["source"], 2, 1, required=True, hint="Audit, registre, logiciel…")
    fbox = tk.Frame(m, bg=CARD)
    fbox.pack(fill="x", pady=(5, 0))
    _label(fbox, "Fréquence de mesure")
    ttk.Combobox(fbox, textvariable=vars["frequency"], values=model.SMART_FREQUENCIES, state="readonly", style="App.TCombobox", font=font(9)).pack(fill="x", pady=(2, 0), ipady=3)

    # ------------------------------------------------------------------ A
    a = _section(form, "A", "Atteignable — les preuves de faisabilité", "Quatre preuves : départ mesuré, moyens, obstacles, jalon daté. Au moins trois, et une confiance de 3/5.")
    obs = _area(a, "Obstacles possibles et parades *", base["a"].get("obstacles", ""), required=True, height=3,
                hint="Ce qui peut empêcher d’y arriver, et ce que vous ferez. Ex. « Pic d’activité le samedi : deux sessions courtes avant l’ouverture ».")
    conf_row = tk.Frame(a, bg=CARD)
    conf_row.pack(fill="x", pady=(7, 0))
    tk.Label(conf_row, text="Confiance dans l’atteinte de la cible *", font=(theme.SEMI, 8), bg=CARD, fg=MUTED).pack(side="left")
    _confidence(a, vars["confidence"])
    checks = tk.Frame(a, bg=CARD)
    checks.pack(fill="x", pady=(6, 0))
    widgets.check_row(checks, "J’ai déjà réussi une action similaire", vars["done_before"], bg=CARD, size=8).pack(fill="x")
    widgets.check_row(checks, "Les moyens sont déjà disponibles", vars["means_ready"], bg=CARD, size=8).pack(fill="x")

    tk.Label(a, text="Jalons intermédiaires (au moins un jalon daté)", font=(theme.SEMI, 8), bg=CARD, fg=MUTED, anchor="w").pack(fill="x", pady=(10, 3))
    ms_grid = tk.Frame(a, bg=CARD)
    ms_grid.pack(fill="x")
    tk.Label(ms_grid, text="Jalon", font=font(7), bg=CARD, fg=FAINT).grid(row=0, column=0, sticky="w")
    tk.Label(ms_grid, text="Date", font=font(7), bg=CARD, fg=FAINT).grid(row=0, column=1, sticky="w", padx=6)
    tk.Label(ms_grid, text="Cible", font=font(7), bg=CARD, fg=FAINT).grid(row=0, column=2, sticky="w")
    ms_grid.columnconfigure(0, weight=3)
    ms_grid.columnconfigure(1, weight=1)
    ms_grid.columnconfigure(2, weight=1)
    for index, ms_vars in enumerate(milestone_vars, 1):
        entry = widgets.entry(ms_grid, textvariable=ms_vars["label"])
        entry.grid(row=index, column=0, sticky="ew", pady=2, ipady=3)
        entry = widgets.entry(ms_grid, textvariable=ms_vars["date"], width=12)
        entry.grid(row=index, column=1, sticky="ew", padx=6, pady=2, ipady=3)
        entry = widgets.entry(ms_grid, textvariable=ms_vars["target"], width=10)
        entry.grid(row=index, column=2, sticky="ew", pady=2, ipady=3)

    # ------------------------------------------------------------------ R
    r = _section(form, "R", "Réaliste — les moyens que l’on va réellement mobiliser", "Temps, personnes, budget, outils. Les moyens doivent être validés par un responsable.")
    res_text = _area(r, "Moyens concrets *", base["r"].get("resources", ""), required=True, height=3,
                     hint="Ex. « 2 h/semaine de la responsable qualité, check-lists imprimées, accompagnement du fournisseur ».")
    gr = tk.Frame(r, bg=CARD)
    gr.pack(fill="x", pady=(4, 0))
    _grid_line(gr, "Personnes mobilisées", vars["people"], 0, 0, hint="Qui fait quoi.")
    _grid_line(gr, "Budget (€) *", vars["budget"], 0, 1, required=True, hint="0 € est une réponse valable.")
    _grid_line(gr, "Temps / charge", vars["time"], 1, 0, hint="Heures, jours, réunions.")
    widgets.check_row(
        r,
        "Les moyens sont validés par le responsable ou le client *",
        vars["confirmed"],
        bg=CARD,
        size=8,
    ).pack(fill="x", pady=(8, 0))

    # ------------------------------------------------------------------ T
    t = _section(form, "T", "Temporel — une date de début et une échéance", "Les jalons du A doivent tenir dans cette fenêtre.")
    gt = tk.Frame(t, bg=CARD)
    gt.pack(fill="x")
    _grid_line(gt, "Date de début *", vars["start"], 0, 0, required=True, hint="JJ/MM/AAAA")
    _grid_line(gt, "Date d’échéance *", vars["deadline"], 0, 1, required=True, hint="JJ/MM/AAAA")
    notes = _area(t, "Notes de suivi (facultatif)", base.get("notes", ""), height=2)
    _line(t, "Avancement déclaré (%) si la mesure n’est pas encore chiffrée", vars["manual_progress"], hint="0 à 100. La valeur actuelle du M est prioritaire lorsqu’elle est renseignée.")

    form_scroll.bind_all_wheels()

    # ------------------------------------------------------- live panel
    panel_scroll = widgets.ScrollFrame(right, bg=PAGE)
    panel_scroll.pack(fill="both", expand=True)
    panel = tk.Frame(panel_scroll.inner, bg=PAGE)
    panel.pack(fill="x")
    footer = tk.Frame(outer, bg=PAGE)
    footer.pack(fill="x", pady=(8, 0))
    error = tk.Label(footer, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x")
    buttons = tk.Frame(footer, bg=PAGE)
    buttons.pack(fill="x", pady=(4, 0))
    if not is_new:
        theme.button(buttons, "Supprimer", lambda: _delete_objective(app, base, win), kind="danger", size=8).pack(side="left")
    draft_btn = theme.button(buttons, "Enregistrer le brouillon", lambda: save(False), kind="secondary", size=9)
    draft_btn.pack(side="right")
    validate_btn = theme.button(buttons, "Valider l’objectif", lambda: save(True), kind="primary", size=9)
    validate_btn.pack(side="right", padx=6)

    def collect():
        obj = copy.deepcopy(base)
        obj["title"] = vars["title"].get().strip()
        obj["owner"] = vars["owner"].get().strip()
        obj["priority"] = vars["priority"].get()
        obj["status"] = vars["status"].get()
        try:
            obj["manual_progress"] = max(0, min(100, int(float(vars["manual_progress"].get().replace(",", ".") or 0))))
        except ValueError:
            obj["manual_progress"] = 0
        obj["notes"] = notes.get("1.0", "end-1c").strip()
        obj["s"] = {
            "result": res.get("1.0", "end-1c").strip(),
            "scope": vars["scope"].get().strip(),
            "audience": vars["audience"].get().strip(),
            "single": bool(vars["single"].get()),
        }
        obj["m"] = {
            "indicator": vars["indicator"].get().strip(),
            "unit": vars["unit"].get().strip(),
            "baseline": vars["baseline"].get().strip(),
            "target": vars["target"].get().strip(),
            "current": vars["current"].get().strip(),
            "source": vars["source"].get().strip(),
            "frequency": vars["frequency"].get(),
        }
        milestones = []
        for ms_vars in milestone_vars:
            label = ms_vars["label"].get().strip()
            date = ms_vars["date"].get().strip()
            target = ms_vars["target"].get().strip()
            if label or date or target:
                milestones.append({"label": label, "date": date, "target": target})
        obj["a"] = {
            "obstacles": obs.get("1.0", "end-1c").strip(),
            "confidence": int(vars["confidence"].get()),
            "done_before": bool(vars["done_before"].get()),
            "means_ready": bool(vars["means_ready"].get()),
            "milestones": milestones or [{"label": "", "date": "", "target": ""}],
        }
        obj["r"] = {
            "resources": res_text.get("1.0", "end-1c").strip(),
            "people": vars["people"].get().strip(),
            "budget": vars["budget"].get().strip(),
            "time": vars["time"].get().strip(),
            "confirmed": bool(vars["confirmed"].get()),
        }
        obj["t"] = {"start": vars["start"].get().strip(), "deadline": vars["deadline"].get().strip()}
        if not obj["title"]:
            obj["title"] = obj["s"]["result"][:90]
        return obj

    def render_checks():
        if not win.winfo_exists():
            return
        for child in panel.winfo_children():
            child.destroy()
        obj = collect()
        checks_data = model.objective_checks(obj)
        valid_count = sum(1 for key in ("s", "m", "a", "r", "t") if checks_data[key]["valid"])
        ready = model.objective_is_valid(obj)
        validate_btn.configure(state="normal" if ready else "disabled")

        head_card = tk.Frame(panel, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        head_card.pack(fill="x")
        hb = tk.Frame(head_card, bg=CARD)
        hb.pack(fill="x", padx=14, pady=10)
        tk.Label(hb, text="QUALITÉ SMART", font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
        line = tk.Frame(hb, bg=CARD)
        line.pack(fill="x", pady=(2, 0))
        tk.Label(line, text=f"{valid_count}/5", font=(theme.SEMI, 22), bg=CARD, fg=GREEN if ready else ORANGE_DARK).pack(side="left")
        state_box = tk.Frame(line, bg=CARD)
        state_box.pack(side="left", padx=10)
        tk.Label(state_box, text="Prêt à valider" if ready else "Brouillon", font=(theme.SEMI, 9), bg=CARD, fg=GREEN if ready else AMBER).pack(anchor="w")
        tk.Label(state_box, text="Toutes les zones * sont complètes" if ready else "Complétez les lettres en ambre", font=font(7), bg=CARD, fg=MUTED).pack(anchor="w")
        letters = tk.Frame(hb, bg=CARD)
        letters.pack(fill="x", pady=(6, 0))
        for key, letter, name in model.SMART_LETTERS:
            ok = checks_data[key]["valid"]
            fg, bg = (GREEN, GREEN_SOFT) if ok else (AMBER, AMBER_SOFT)
            box = tk.Frame(letters, bg=bg, highlightthickness=1, highlightbackground=fg)
            box.pack(side="left", padx=(0, 3))
            tk.Label(box, text=letter, font=(theme.SEMI, 10), bg=bg, fg=fg, width=2, pady=2).pack()
            tk.Label(box, text="validé" if ok else "à voir", font=font(6), bg=bg, fg=fg).pack()

        if ready:
            tk.Frame(panel, bg=GREEN_SOFT, height=1).pack(fill="x", pady=6)
        else:
            missing = model.objective_missing(obj)
            card = tk.Frame(panel, bg=AMBER_SOFT, highlightthickness=1, highlightbackground="#F1D6A4")
            card.pack(fill="x", pady=(8, 0))
            tk.Label(card, text="À COMPLÉTER", font=(theme.SEMI, 7), bg=AMBER_SOFT, fg="#7A4F0B", anchor="w").pack(fill="x", padx=10, pady=(7, 2))
            for item in missing[:6]:
                tk.Label(card, text="• " + item, font=font(7), bg=AMBER_SOFT, fg="#7A4F0B", anchor="w", justify="left", wraplength=280).pack(fill="x", padx=10)
            tk.Frame(card, bg=AMBER_SOFT, height=6).pack()

        for key, letter, name in model.SMART_LETTERS:
            info = checks_data[key]
            card = tk.Frame(panel, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            card.pack(fill="x", pady=(8, 0))
            head_row = tk.Frame(card, bg=CARD)
            head_row.pack(fill="x", padx=10, pady=(8, 2))
            fg, bg = (GREEN, GREEN_SOFT) if info["valid"] else (AMBER, AMBER_SOFT)
            tk.Label(head_row, text=letter, font=(theme.SEMI, 10), bg=bg, fg=fg, width=2).pack(side="left", padx=(0, 6))
            tk.Label(head_row, text=name, font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w").pack(side="left", fill="x", expand=True)
            tk.Label(head_row, text="validé" if info["valid"] else f"{info['score']}/{info['total']}", font=font(7, True), bg=CARD, fg=fg).pack(side="right")
            for test in info["tests"][:5]:
                row = tk.Frame(card, bg=CARD)
                row.pack(fill="x", padx=10, pady=1)
                mark = "✓" if test["ok"] else "✗"
                color = GREEN if test["ok"] else AMBER
                tk.Label(row, text=mark, font=font(8, True), bg=CARD, fg=color, width=2).pack(side="left")
                body_text = tk.Frame(row, bg=CARD)
                body_text.pack(side="left", fill="x", expand=True)
                tk.Label(body_text, text=test["label"], font=font(7, True), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
                tk.Label(body_text, text=test["hint"], font=font(6), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=250).pack(fill="x")
            if info.get("notes"):
                for note in info["notes"]:
                    tk.Label(card, text="⚠ " + note, font=font(6), bg=CARD, fg=AMBER, anchor="w", justify="left", wraplength=280).pack(fill="x", padx=10, pady=(2, 0))
            tk.Frame(card, bg=CARD, height=6).pack()

        panel_scroll.bind_all_wheels()

    pending = {"job": None}

    def schedule(*_args):
        if pending["job"] is not None:
            try:
                win.after_cancel(pending["job"])
            except tk.TclError:
                pass
        pending["job"] = win.after(220, render_checks)

    for var in vars.values():
        try:
            var.trace_add("write", schedule)
        except tk.TclError:
            pass
    for ms_vars in milestone_vars:
        for var in ms_vars.values():
            var.trace_add("write", schedule)
    for text_widget in (res, obs, res_text, notes):
        text_widget.bind("<KeyRelease>", schedule, add="+")
        text_widget.bind("<<Paste>>", lambda e: win.after(30, schedule), add="+")

    def persist(obj):
        existing = next((item for item in app.state.get("objectives", []) if item.get("id") == obj.get("id")), None)
        if existing is None:
            app.state.setdefault("objectives", []).append(obj)
        else:
            app.state["objectives"][app.state["objectives"].index(existing)] = obj
        app.mark_dirty()
        if not app.shot_mode:
            app.save_now(silent=True)

    def save(validate):
        obj = collect()
        if validate:
            if not model.objective_is_valid(obj):
                error.configure(text="Complétez les zones manquantes : " + " ; ".join(model.objective_missing(obj)[:3]))
                render_checks()
                return
            if obj.get("status") in ("Brouillon", ""):
                obj["status"] = "En cours"
        else:
            if not obj.get("title"):
                error.configure(text="Donnez un nom court à l’objectif (ou complétez le résultat attendu).")
                return
        persist(obj)
        win.destroy()
        app.reload_current()
        app.toast("Objectif validé" if validate else "Objectif enregistré")

    win.bind("<Escape>", lambda e: win.destroy())
    win.after(60, render_checks)
    return win


def update_objective_dialog(app, obj):
    win = app._modal("Mettre à jour l’objectif", 640, 590)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=24, pady=18)
    tk.Label(body, text="Mettre à jour l’objectif", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text=obj.get("title", ""), font=font(9), bg=PAGE, fg=MUTED, anchor="w", justify="left", wraplength=580).pack(fill="x", pady=(2, 10))

    progress = model.objective_progress(obj)
    top = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    top.pack(fill="x")
    ti = tk.Frame(top, bg=CARD)
    ti.pack(fill="x", padx=14, pady=10)
    tk.Label(ti, text="AVANCEMENT ACTUEL", font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")
    line = tk.Frame(ti, bg=CARD)
    line.pack(fill="x")
    tk.Label(line, text=model.pct(progress), font=(theme.SEMI, 20), bg=CARD, fg=ORANGE_DARK).pack(side="left")
    tk.Label(line, text=f"{obj['m'].get('baseline','—')} → {obj['m'].get('target','—')} {obj['m'].get('unit','')}", font=font(8), bg=CARD, fg=MUTED).pack(side="left", padx=10)
    widgets.progress_bar(ti, progress, ORANGE, bg=CARD, height=7).pack(fill="x", pady=(6, 0))

    vars = {
        "current": tk.StringVar(value=str(obj["m"].get("current", ""))),
        "manual": tk.StringVar(value=str(obj.get("manual_progress", 0))),
        "status": tk.StringVar(value=obj.get("status", "En cours")),
    }
    grid = tk.Frame(body, bg=PAGE)
    grid.pack(fill="x", pady=(12, 0))
    _grid_line(grid, "Valeur actuelle de l’indicateur", vars["current"], 0, 0, hint="Si l’indicateur est chiffré.")
    _grid_line(grid, "Avancement déclaré (%)", vars["manual"], 0, 1, hint="Utilisé si la valeur actuelle est vide.")
    srow = tk.Frame(body, bg=PAGE)
    srow.pack(fill="x", pady=(8, 0))
    tk.Label(srow, text="Statut", font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x")
    ttk.Combobox(srow, textvariable=vars["status"], values=model.SMART_STATUSES, state="readonly", style="App.TCombobox", font=font(9)).pack(fill="x", ipady=3)
    tk.Label(body, text="Note de suivi (facultatif)", font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x", pady=(8, 2))
    note = widgets.textbox(body, height=3, bg=CARD)
    note.pack(fill="x")
    error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED, anchor="w")
    error.pack(fill="x", pady=(4, 0))
    buttons = tk.Frame(body, bg=PAGE)
    buttons.pack(fill="x", pady=(8, 0))
    theme.button(buttons, "Annuler", win.destroy).pack(side="left")

    def save():
        try:
            manual = max(0, min(100, int(float(vars["manual"].get().replace(",", ".") or 0))))
        except ValueError:
            error.configure(text="L’avancement doit être un nombre entre 0 et 100.")
            return
        obj["m"]["current"] = vars["current"].get().strip()
        obj["manual_progress"] = manual
        obj["status"] = vars["status"].get()
        obj["reviews"].append(
            {
                "date": model.today_fr(),
                "progress": round(model.objective_progress(obj) * 100),
                "note": note.get("1.0", "end-1c").strip(),
            }
        )
        obj["reviews"] = obj["reviews"][-24:]
        app.mark_dirty()
        if not app.shot_mode:
            app.save_now(silent=True)
        win.destroy()
        app.reload_current()
        app.toast("Suivi mis à jour")

    theme.button(buttons, "Enregistrer le suivi", save, kind="primary").pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    return win


def _delete_objective(app, obj, win=None):
    if not messagebox.askyesno(
        "Supprimer l’objectif ?",
        f"« {obj.get('title') or 'Objectif'} » sera supprimé de ce diagnostic.\nCette action est définitive.\n\nContinuer ?",
        parent=win or app.root,
    ):
        return
    app.state["objectives"] = [item for item in app.state.get("objectives", []) if item.get("id") != obj.get("id")]
    app.mark_dirty()
    if not app.shot_mode:
        app.save_now(silent=True)
    if win is not None:
        win.destroy()
    app.reload_current()
    app.toast("Objectif supprimé")
