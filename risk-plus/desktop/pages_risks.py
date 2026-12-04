"""Risk register with a master list and a full scoring sheet."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

import model
import theme
import widgets
from theme import (
    AMBER,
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
from widgets import Card, PageScaffold, auto_wrap, make_clickable
from pages_attachments import build_attachments_card

FREQ_VALUES = ["—"] + [f"{v} · {label}" for v, label, _ in model.FREQUENCIES]
GRAV_VALUES = ["—"] + [f"{v} · {label}" for v, label, _ in model.GRAVITIES]
CONTROL_VALUES = ["—"] + [f"{v} · {label}" for v, label, _ in model.CONTROL]


def build_risks(app, parent):
    metrics = model.compute_metrics(app.state)
    sc = PageScaffold(app, parent, "Analyse des risques", "Identifier, coter et maîtriser les risques de la PME")
    theme.button(sc.actions, "+  Nouveau risque", lambda: _new_risk(app), kind="primary").pack(side="right", padx=(6, 0))
    theme.button(sc.actions, "Exporter", app.export_report, kind="secondary").pack(side="right", padx=4)

    body = sc.content
    tk.Label(
        body,
        text=f"{metrics['risks_total']} risque(s) · {metrics['admissible_count']} admissible(s) · "
        f"{metrics['risks_critique']} critique(s) · {metrics['risks_insufficient']} à maîtrise insuffisante",
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
    ).pack(fill="x", pady=(0, 8))

    build_attachments_card(app, body).pack(fill="x", pady=(0, 10))

    columns = tk.Frame(body, bg=PAGE)
    columns.pack(fill="both", expand=True)
    columns.columnconfigure(0, minsize=390)
    columns.columnconfigure(1, weight=1)

    _master_list(app, columns, metrics).grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    _editor(app, columns, metrics).grid(row=0, column=1, sticky="nsew", padx=(8, 0))
    sc.finish()


def _master_list(app, parent, metrics):
    card = Card(parent)
    body = card.body
    head = tk.Frame(body, bg=CARD)
    head.pack(fill="x")
    tk.Label(head, text="Registre des risques", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
    tk.Label(head, text=f"{len(app.state['risks'])}", font=font(8), bg=CARD, fg=FAINT).pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(7, 7))

    search_var = tk.StringVar(value=app.risk_query)
    search = tk.Entry(
        body,
        textvariable=search_var,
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

    cat_var = tk.StringVar(value=app.risk_category)
    cat = ttk.Combobox(
        body,
        textvariable=cat_var,
        values=["Toutes"] + model.CATEGORIES,
        state="readonly",
        width=32,
        style="App.TCombobox",
        font=font(8),
    )
    cat.pack(fill="x", pady=(5, 7))

    list_host = tk.Frame(body, bg=CARD)
    list_host.pack(fill="x")
    state = {"after": None}

    def render_list():
        if not list_host.winfo_exists():
            return
        for child in list_host.winfo_children():
            child.destroy()
        query = search_var.get().strip().lower()
        count = 0
        for idx, risk in enumerate(app.state["risks"]):
            if cat_var.get() != "Toutes" and risk["category"] != cat_var.get():
                continue
            if query and query not in (risk["title"] + " " + risk["category"]).lower():
                continue
            count += 1
            _risk_row(app, list_host, idx, risk)
        if count == 0:
            widgets.empty_state(
                list_host,
                "warning",
                "Aucun risque",
                "Créez un risque ou ajustez le filtre.",
            ).pack(fill="x", pady=8)
        else:
            tk.Label(
                list_host,
                text=f"{count} risque(s) affiché(s)",
                font=font(7),
                bg=CARD,
                fg=FAINT,
                anchor="w",
            ).pack(fill="x", pady=(6, 0))
        app.risk_query = search_var.get()
        app.risk_category = cat_var.get()
        if getattr(app, "current_scroll", None) is not None:
            app.current_scroll.bind_all_wheels()

    def on_search(_event=None):
        if state["after"]:
            try:
                app.root.after_cancel(state["after"])
            except tk.TclError:
                pass
        state["after"] = app.root.after(250, render_list)

    search.bind("<KeyRelease>", on_search)
    cat.bind("<<ComboboxSelected>>", lambda e: render_list())
    render_list()
    return card


def _risk_row(app, parent, index, risk):
    selected = app.selected_risk == risk["id"]
    level = model.risk_level(model.risk_criticality(risk))
    row = tk.Frame(
        parent,
        bg=ORANGE_SOFT if selected else CARD,
        highlightthickness=1,
        highlightbackground=ORANGE if selected else BORDER,
    )
    row.pack(fill="x", pady=2)
    strip = tk.Frame(row, bg=level["bar"], width=3)
    strip.pack(side="left", fill="y")
    inner = tk.Frame(row, bg=row.cget("bg"))
    inner.pack(fill="both", expand=True, padx=8, pady=6)
    top = tk.Frame(inner, bg=row.cget("bg"))
    top.pack(fill="x")
    rank = model.risk_rank(app.state, risk["id"])
    if rank:
        tk.Label(top, text=model.risk_ref(rank), font=(theme.SEMI, 7), bg=row.cget("bg"), fg=FAINT).pack(side="left")
    if risk.get("title", "").startswith("EX"):
        theme.badge(top, "Exemple", "#92400e", "#fef3c7", size=7).pack(side="left", padx=(5, 0))
    theme.badge(top, level["label"], level["fg"], level["bg"], size=7).pack(side="right")
    title = widgets.truncate(risk.get("title", "(sans titre)"), 42)
    tk.Label(
        inner,
        text=title,
        font=(theme.SEMI, 9),
        bg=row.cget("bg"),
        fg=TEXT,
        anchor="w",
        justify="left",
        wraplength=330,
    ).pack(fill="x", pady=(2, 0))
    tk.Label(
        inner,
        text=risk.get("category", ""),
        font=font(8),
        bg=row.cget("bg"),
        fg=MUTED,
        anchor="w",
    ).pack(fill="x")
    meta = tk.Frame(inner, bg=row.cget("bg"))
    meta.pack(fill="x", pady=(3, 0))
    theme.badge(meta, f"F {risk.get('frequency') if risk.get('frequency') is not None else '—'}", MUTED, SUBTLE, size=7).pack(side="left")
    theme.badge(meta, f"G {model.risk_gravity(risk) if model.risk_gravity(risk) is not None else '—'}", MUTED, SUBTLE, size=7).pack(side="left", padx=3)
    theme.badge(meta, f"C {model.risk_criticality(risk) if model.risk_criticality(risk) is not None else '—'}", MUTED, SUBTLE, size=7).pack(side="left")
    theme.badge(meta, f"M {risk.get('control') if risk.get('control') is not None else '—'}", MUTED, SUBTLE, size=7).pack(side="right")
    make_clickable(row, lambda rid=risk["id"]: _select_risk(app, rid))


def _bind_wheel(host, widget):
    for child in widget.winfo_children():
        if isinstance(child, (tk.Text, ttk.Combobox)):
            continue
        child.bind("<MouseWheel>", lambda e: host.event_generate("<MouseWheel>"), add="+")
        _bind_wheel(host, child)


def _select_risk(app, risk_id):
    app.selected_risk = risk_id
    app.reload_current()


def _new_risk(app):
    rid = app.state["next_risk_id"]
    app.state["next_risk_id"] = rid + 1
    app.state["risks"].append(
        {
            "id": rid,
            "category": "Risques opérationnels",
            "title": "",
            "situation": "",
            "frequency": None,
            "scenario": "",
            "social": None,
            "economic": None,
            "environmental": None,
            "control": None,
            "controls_text": "",
            "plan": "",
            "owner": "",
            "deadline": "",
        }
    )
    app.selected_risk = rid
    app.mark_dirty()
    app.reload_current()


def _editor(app, parent, metrics):
    card = Card(parent)
    body = card.body
    risk = next((r for r in app.state["risks"] if r["id"] == app.selected_risk), None)
    if risk is None:
        widgets.empty_state(
            body,
            "warning",
            "Aucun risque sélectionné",
            "Créez votre premier risque ou chargez les deux exemples du classeur pour voir la cotation complète.",
            "Créer un risque",
            _new_risk,
        ).pack(fill="x")
        theme.button(body, "Charger les exemples", _load_examples, kind="secondary").pack(pady=(8, 0))
        return card
    index = app.state["risks"].index(risk)
    level = model.risk_level(model.risk_criticality(risk))

    head = tk.Frame(body, bg=CARD)
    head.pack(fill="x")
    left = tk.Frame(head, bg=CARD)
    left.pack(side="left", fill="x", expand=True)
    row = tk.Frame(left, bg=CARD)
    row.pack(fill="x")
    rank = model.risk_rank(app.state, risk["id"])
    theme.badge(
        row,
        model.risk_ref(rank) if rank else "Hors classement",
        MUTED,
        SUBTLE,
        size=7,
    ).pack(side="left")
    if risk.get("title", "").startswith("EX"):
        theme.badge(row, "Exemple", "#92400e", "#fef3c7", size=7).pack(side="left", padx=(5, 0))
    title_label = tk.Label(
        row,
        text=risk.get("title", "").strip() or "(Sans titre)",
        font=(theme.SEMI, 12),
        bg=CARD,
        fg=TEXT,
        anchor="w",
    )
    title_label.pack(side="left", padx=(8, 0))
    tk.Label(
        left,
        text="Complétez la description, la cotation puis les moyens de maîtrise.",
        font=font(8),
        bg=CARD,
        fg=FAINT,
        anchor="w",
    ).pack(fill="x", pady=(2, 0))
    theme.button(head, "Supprimer", lambda: _delete_risk(app, risk["id"]), kind="danger", size=8).pack(side="right")

    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(9, 9))

    fields = tk.Frame(body, bg=CARD)
    fields.pack(fill="x")

    # category + title
    line = tk.Frame(fields, bg=CARD)
    line.pack(fill="x")
    line.columnconfigure(0, minsize=250)
    line.columnconfigure(1, weight=1)
    cat_box = tk.Frame(line, bg=CARD)
    cat_box.grid(row=0, column=0, sticky="nw", padx=(0, 10))
    widgets.field_label(cat_box, "Catégorie de risque").pack(fill="x")
    cat_var = tk.StringVar(value=risk.get("category", model.CATEGORIES[2]))
    cat = ttk.Combobox(cat_box, textvariable=cat_var, values=model.CATEGORIES, state="readonly", width=30, style="App.TCombobox", font=font(9))
    cat.pack(fill="x", pady=(2, 0))
    title_box = tk.Frame(line, bg=CARD)
    title_box.grid(row=0, column=1, sticky="nsew")
    widgets.field_label(title_box, "Description succincte du risque").pack(fill="x")
    title_var = tk.StringVar(value=risk.get("title", ""))
    widgets.entry(title_box, title_var, width=10).pack(fill="x", ipady=5, pady=(2, 0))

    def label_text(parent, text):
        widgets.field_label(parent, text).pack(fill="x", pady=(8, 2))

    label_text(fields, "Description de la situation")
    situation = widgets.textbox(fields, height=3, bg=SUBTLE)
    situation.pack(fill="x")
    situation.insert("1.0", risk.get("situation", ""))

    label_text(fields, "Scénario critique")
    scenario = widgets.textbox(fields, height=2, bg=SUBTLE)
    scenario.pack(fill="x")
    scenario.insert("1.0", risk.get("scenario", ""))

    # scoring block
    score = tk.Frame(fields, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    score.pack(fill="x", pady=(10, 0))
    inner = tk.Frame(score, bg=SUBTLE)
    inner.pack(fill="x", padx=12, pady=10)
    tk.Label(inner, text="Cotation du risque", font=(theme.SEMI, 9), bg=SUBTLE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(inner, text="Fréquence, gravité sociale / économique / environnementale, puis maîtrise.", font=font(7), bg=SUBTLE, fg=FAINT, anchor="w").pack(fill="x", pady=(1, 7))

    freq_box = tk.Frame(inner, bg=SUBTLE)
    freq_box.pack(fill="x")
    widgets.field_label(freq_box, "Fréquence (F)", bg=SUBTLE).pack(fill="x")
    freq_var = tk.StringVar(value=_scale_value(risk.get("frequency"), FREQ_VALUES))
    freq = ttk.Combobox(freq_box, textvariable=freq_var, values=FREQ_VALUES, state="readonly", width=30, style="App.TCombobox", font=font(8))
    freq.pack(anchor="w", pady=(2, 0))
    score_row = tk.Frame(inner, bg=SUBTLE)
    score_row.pack(fill="x", pady=(6, 0))
    gravity_vars = {}
    for key, label, options in [
        ("social", "Social", GRAV_VALUES),
        ("economic", "Économique", GRAV_VALUES),
        ("environmental", "Environnemental", GRAV_VALUES),
    ]:
        box = tk.Frame(score_row, bg=SUBTLE)
        box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        widgets.field_label(box, label, bg=SUBTLE).pack(fill="x")
        var = tk.StringVar(value=_scale_value(risk.get(key), options))
        combo = ttk.Combobox(box, textvariable=var, values=options, state="readonly", width=18, style="App.TCombobox", font=font(8))
        combo.pack(fill="x", pady=(2, 0))
        gravity_vars[key] = var
        combo.bind("<<ComboboxSelected>>", lambda e: _commit(app, risk, vars_map, refresh))

    computed = tk.Frame(inner, bg=SUBTLE)
    computed.pack(fill="x", pady=(9, 0))
    for i in range(4):
        computed.columnconfigure(i, weight=1, uniform="computed")
    gravity_card, gravity_value, gravity_note = _mini_metric(computed, 0, "Gravité globale (G)", ORANGE, ORANGE_SOFT)
    crit_card, crit_value, crit_level = _mini_metric(computed, 1, "Criticité (F × G)", RED, "#fef2f2")
    prio_card, prio_value, prio_note = _mini_metric(computed, 2, "Priorité pondérée", ORANGE_DARK, ORANGE_SOFT)
    ctrl_card, ctrl_value, ctrl_note = _mini_metric(computed, 3, "Niveau de maîtrise (M)", GREEN, "#f0fdf4")

    control_box = tk.Frame(inner, bg=SUBTLE)
    control_box.pack(fill="x", pady=(8, 0))
    widgets.field_label(control_box, "Niveau de maîtrise (M)", bg=SUBTLE).pack(fill="x")
    control_var = tk.StringVar(value=_scale_value(risk.get("control"), CONTROL_VALUES))
    control = ttk.Combobox(control_box, textvariable=control_var, values=CONTROL_VALUES, state="readonly", width=34, style="App.TCombobox", font=font(8))
    control.pack(anchor="w", pady=(2, 0))

    # 'Matrice des risques'!E4, K4 and N4 show "label - definition" for the
    # chosen level, not just the label. Keep the same text here.
    scale_box = tk.Frame(inner, bg=SUBTLE)
    scale_box.pack(fill="x", pady=(8, 0))
    tk.Label(
        scale_box,
        text="Définition des échelles (colonnes E, K et N du classeur)",
        font=font(7),
        bg=SUBTLE,
        fg=FAINT,
        anchor="w",
    ).pack(fill="x")
    freq_text = tk.Label(scale_box, text="", font=font(7), bg=SUBTLE, fg=MUTED, anchor="w", justify="left", wraplength=640)
    freq_text.pack(fill="x", pady=(2, 0))
    grav_text = tk.Label(scale_box, text="", font=font(7), bg=SUBTLE, fg=MUTED, anchor="w", justify="left", wraplength=640)
    grav_text.pack(fill="x", pady=(2, 0))
    ctrl_text = tk.Label(scale_box, text="", font=font(7), bg=SUBTLE, fg=MUTED, anchor="w", justify="left", wraplength=640)
    ctrl_text.pack(fill="x", pady=(2, 0))

    label_text(fields, "Moyens de maîtrise actuels")
    controls_text = widgets.textbox(fields, height=2, bg=SUBTLE)
    controls_text.pack(fill="x")
    controls_text.insert("1.0", risk.get("controls_text", ""))

    label_text(fields, "Plan d’action (prévention / protection)")
    plan = widgets.textbox(fields, height=3, bg=SUBTLE)
    plan.pack(fill="x")
    plan.insert("1.0", risk.get("plan", ""))

    line2 = tk.Frame(fields, bg=CARD)
    line2.pack(fill="x", pady=(8, 0))
    line2.columnconfigure(0, weight=1)
    line2.columnconfigure(1, minsize=220)
    owner_box = tk.Frame(line2, bg=CARD)
    owner_box.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    widgets.field_label(owner_box, "Responsable de la gestion").pack(fill="x")
    owner_var = tk.StringVar(value=risk.get("owner", ""))
    widgets.entry(owner_box, owner_var, width=10).pack(fill="x", ipady=5, pady=(2, 0))
    deadline_box = tk.Frame(line2, bg=CARD)
    deadline_box.grid(row=0, column=1, sticky="nsew")
    widgets.field_label(deadline_box, "Délai de mise en œuvre").pack(fill="x")
    deadline_var = tk.StringVar(value=risk.get("deadline", ""))
    widgets.entry(deadline_box, deadline_var, width=10).pack(fill="x", ipady=5, pady=(2, 0))
    tk.Label(
        fields,
        text="La priorité pondérée vaut (F × G / 25) × ((5 − M) / 5). Elle est exprimée en pourcentage.",
        font=font(7),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=620,
    ).pack(fill="x", pady=(7, 0))

    vars_map = {
        "category": cat_var,
        "title": title_var,
        "freq": freq_var,
        "social": gravity_vars["social"],
        "economic": gravity_vars["economic"],
        "environmental": gravity_vars["environmental"],
        "control": control_var,
        "owner": owner_var,
        "deadline": deadline_var,
    }

    def refresh():
        title_label.configure(text=risk.get("title", "").strip() or "(Sans titre)")
        g = model.risk_gravity(risk)
        c = model.risk_criticality(risk)
        lvl = model.risk_level(c)
        gravity_value.configure(text=f"{g if g is not None else '—'}", fg=ORANGE if g is not None else FAINT)
        gravity_note.configure(text=f"{g if g is not None else '—'} / 5")
        crit_value.configure(text=f"{c if c is not None else '—'}", fg=RED if c is not None else FAINT)
        crit_level.configure(text=lvl["label"], fg=lvl["fg"], bg=lvl["bg"])
        p = model.risk_priority(risk)
        prio_value.configure(text=f"{p*100:.0f} %" if p is not None else "—", fg=ORANGE_DARK if p is not None else FAINT)
        prio_note.configure(text="pondérée par la maîtrise")
        ctrl_value.configure(text=str(risk.get("control")) if risk.get("control") is not None else "—", fg=GREEN if risk.get("control") is not None else FAINT)
        ctrl_note.configure(text=model.control_label(risk.get("control")) if risk.get("control") is not None else "Non évaluée")
        freq = risk.get("frequency")
        freq_text.configure(text=f"F {freq} — {model.frequency_text(freq)}" if freq is not None else "F — non évaluée")
        grav_text.configure(text=f"G {g} — {model.gravity_text(g)}" if g is not None else "G — non évaluée")
        m = risk.get("control")
        ctrl_text.configure(text=f"M {m} — {model.control_text(m)}" if m is not None else "M — non évaluée")

    def commit_text(_event=None):
        risk["situation"] = situation.get("1.0", "end-1c")
        risk["scenario"] = scenario.get("1.0", "end-1c")
        risk["controls_text"] = controls_text.get("1.0", "end-1c")
        risk["plan"] = plan.get("1.0", "end-1c")
        app.mark_dirty()

    cat.bind("<<ComboboxSelected>>", lambda e: _commit(app, risk, vars_map, refresh))
    freq.bind("<<ComboboxSelected>>", lambda e: _commit(app, risk, vars_map, refresh))
    for key in ("social", "economic", "environmental"):
        gravity_vars[key].trace_add("write", lambda *a: _commit(app, risk, vars_map, refresh))
    control_var.trace_add("write", lambda *a: _commit(app, risk, vars_map, refresh))
    for key in ("title", "owner", "deadline"):
        vars_map[key].trace_add("write", lambda *a: _commit(app, risk, vars_map, refresh))
    situation.bind("<KeyRelease>", commit_text)
    scenario.bind("<KeyRelease>", commit_text)
    controls_text.bind("<KeyRelease>", commit_text)
    plan.bind("<KeyRelease>", commit_text)
    for widget in (situation, scenario, controls_text, plan):
        widget.bind("<FocusOut>", commit_text)
    refresh()
    return card


def _mini_metric(parent, column, title, accent, soft):
    card = tk.Frame(parent, bg=soft, highlightthickness=1, highlightbackground=BORDER)
    card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 4, 0 if column == 3 else 4))
    inner = tk.Frame(card, bg=soft)
    inner.pack(fill="x", padx=9, pady=7)
    tk.Label(inner, text=title, font=(theme.SEMI, 7), bg=soft, fg=MUTED, anchor="w").pack(fill="x")
    value = tk.Label(inner, text="—", font=(theme.SEMI, 15), bg=soft, fg=accent, anchor="w")
    value.pack(fill="x")
    note = tk.Label(inner, text="", font=font(7), bg=soft, fg=MUTED, anchor="w")
    note.pack(fill="x")
    return card, value, note


def _scale_value(value, options):
    if value is None:
        return options[0]
    for option in options[1:]:
        if option.startswith(f"{value} "):
            return option
    return options[0]


def _parse_scale(value):
    if not value or value.startswith("—"):
        return None
    try:
        return int(value.split(" ", 1)[0])
    except ValueError:
        return None


def _commit(app, risk, vars_map, refresh):
    risk["category"] = vars_map["category"].get()
    risk["title"] = vars_map["title"].get()
    risk["frequency"] = _parse_scale(vars_map["freq"].get())
    risk["social"] = _parse_scale(vars_map["social"].get())
    risk["economic"] = _parse_scale(vars_map["economic"].get())
    risk["environmental"] = _parse_scale(vars_map["environmental"].get())
    risk["control"] = _parse_scale(vars_map["control"].get())
    risk["owner"] = vars_map["owner"].get()
    risk["deadline"] = vars_map["deadline"].get()
    app.mark_dirty()
    refresh()


def _delete_risk(app, risk_id):
    if not messagebox.askyesno("Supprimer le risque", "Supprimer définitivement ce risque ?", parent=app.root):
        return
    app.state["risks"] = [r for r in app.state["risks"] if r["id"] != risk_id]
    app.selected_risk = next((r["id"] for r in app.state["risks"]), None)
    app.mark_dirty()
    app.reload_current()


def _load_examples(app):
    existing = {r["title"] for r in app.state["risks"]}
    for r in model.demo_state()["risks"]:
        if r["title"] in existing:
            continue
        r = dict(r)
        r["id"] = app.state["next_risk_id"]
        app.state["next_risk_id"] += 1
        app.state["risks"].append(r)
    app.selected_risk = app.state["risks"][-1]["id"] if app.state["risks"] else None
    app.mark_dirty()
    app.reload_current()
