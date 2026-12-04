"""Quality action plan."""

from __future__ import annotations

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
    font,
)
from widgets import Card, PageScaffold, make_clickable


def build_actions(app, parent):
    metrics = model.compute_metrics(app.state)
    sc = PageScaffold(
        app,
        parent,
        "Plan d’actions",
        "Proposez deux ou trois améliorations réalistes, avec un responsable et une échéance.",
    )
    theme.button(sc.actions, "+  Ajouter une action", lambda: _add_action(app), kind="primary").pack(
        side="right", padx=(6, 0)
    )
    theme.button(sc.actions, "Exporter", app.export_report, kind="secondary").pack(side="right", padx=4)

    body = sc.content
    computed = _action_stats(app)
    stats = tk.Frame(body, bg=PAGE)
    stats.pack(fill="x")
    for i in range(5):
        stats.columnconfigure(i, weight=1, uniform="act")
    items = [
        ("Actions proposées", computed["proposed"], ORANGE, ORANGE_SOFT),
        ("À faire", computed["todo"], MUTED, SUBTLE),
        ("En cours", computed["doing"], "#2563eb", "#eff6ff"),
        ("Réalisées", computed["done"], GREEN, GREEN_SOFT),
        ("En retard", computed["late"], RED, RED_SOFT),
    ]
    for i, (title, value, color, soft) in enumerate(items):
        card = tk.Frame(stats, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 5, 0 if i == 4 else 5))
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="x", padx=11, pady=9)
        tk.Label(inner, text=title, font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
        tk.Label(inner, text=str(value), font=(theme.SEMI, 17), bg=CARD, fg=color, anchor="w").pack(fill="x")

    info = Card(body)
    info.pack(fill="x", pady=(11, 0))
    ib = info.body
    top = tk.Frame(ib, bg=CARD)
    top.pack(fill="x")
    widgets.icon_tile(top, "sparkle", 26, ORANGE, ORANGE_SOFT).pack(side="left", padx=(0, 7))
    tk.Label(top, text="Une action peut améliorer une pratique déjà en place.", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
    tk.Label(
        ib,
        text="Le constat est repris automatiquement depuis le diagnostic. « À vérifier » signale une action incomplète ou une échéance dépassée.",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=980,
    ).pack(fill="x", pady=(4, 0))

    if not app.state["actions"]:
        widgets.empty_state(
            body,
            "checklist",
            "Aucune action",
            "Ajoutez une première action, liez-la à une question et précisez un responsable.",
            "Ajouter une action",
            lambda: _add_action(app),
        ).pack(fill="x", pady=(12, 0))
    for idx, action in enumerate(app.state["actions"]):
        _action_card(app, body, idx, action).pack(fill="x", pady=4)

    footer = tk.Frame(body, bg=PAGE)
    footer.pack(fill="x", pady=(8, 0))
    if len(app.state["actions"]) < model.ACTION_SLOT_LIMIT:
        theme.button(footer, "+  Ajouter une autre action", lambda: _add_action(app), kind="secondary").pack(side="left")
    tk.Label(
        footer,
        text=f"{computed['proposed']} action(s) proposée(s)  ·  {len(app.state['actions'])} / {model.ACTION_SLOT_LIMIT} emplacement(s)",
        font=font(8),
        bg=PAGE,
        fg=FAINT,
    ).pack(side="right")
    sc.finish()


def _action_stats(app):
    active = [a for a in app.state["actions"] if a.get("text", "").strip() or a.get("question")]
    proposed = sum(1 for a in active if a.get("text", "").strip())
    todo = sum(1 for a in active if a.get("progress") == "À faire")
    doing = sum(1 for a in active if a.get("progress") == "En cours")
    done = sum(1 for a in active if a.get("progress") == "Réalisée")
    late = 0
    for a in active:
        if model.action_check(app.state, a)[0] == "Échéance dépassée":
            late += 1
    return {"proposed": proposed, "todo": todo, "doing": doing, "done": done, "late": late}


def _add_action(app):
    if len(app.state["actions"]) >= model.ACTION_SLOT_LIMIT:
        app.toast(f"Le plan accepte {model.ACTION_SLOT_LIMIT} actions au maximum")
        return
    app.state["actions"].append({"question": None, "text": "", "owner": "", "deadline": "", "progress": "À faire"})
    app.mark_dirty()
    app.reload_current()


def _action_card(app, parent, index, action):
    outer = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    strip = tk.Frame(outer, bg=ORANGE, width=3)
    strip.pack(side="left", fill="y")
    body = tk.Frame(outer, bg=CARD)
    body.pack(fill="both", expand=True, padx=13, pady=10)

    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    number = tk.Canvas(top, width=28, height=28, bg=CARD, highlightthickness=0)
    number.pack(side="left", padx=(0, 8))
    number.create_oval(1, 1, 27, 27, fill=ORANGE_SOFT, outline="")
    number.create_text(14, 14, text=str(index + 1), font=(theme.SEMI, 9), fill=ORANGE_DARK)

    question = action.get("question")
    if question:
        question_label = next((q["question"] for q in model.QUESTIONS if q["code"] == question), question)
        label_text = f"{question} — {widgets.truncate(model.question_body(question_label), 72)}"
    else:
        label_text = "Lier une question du diagnostic"
    link = tk.Button(
        top,
        text=label_text,
        command=lambda: app.open_question_picker(index),
        font=font(8),
        bg=ORANGE_SOFT,
        fg=ORANGE_DARK,
        activebackground="#ffedd5",
        bd=0,
        relief="flat",
        padx=9,
        pady=4,
        cursor="hand2",
        anchor="w",
    )
    link.pack(side="left", fill="x", expand=True, padx=(0, 8))

    check = model.action_check(app.state, action)
    check_label = theme.badge(top, check[0], check[1], check[2], size=7)
    check_label.pack(side="right")
    theme.button(top, "Supprimer", lambda: _delete_action(app, index), kind="danger", size=7).pack(side="right", padx=(0, 6))

    # linked finding
    if question:
        finding = model.finding_for(app.state, question)
        constat_box = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
        constat_box.pack(fill="x", pady=(7, 0))
        cb = tk.Frame(constat_box, bg=SUBTLE)
        cb.pack(fill="x", padx=9, pady=6)
        tk.Label(cb, text="Constat du diagnostic", font=(theme.SEMI, 7), bg=SUBTLE, fg=MUTED, anchor="w").pack(fill="x")
        if finding.strip():
            tk.Label(
                cb,
                text=finding,
                font=font(8),
                bg=SUBTLE,
                fg=TEXT,
                anchor="w",
                justify="left",
                wraplength=920,
            ).pack(fill="x")
        else:
            row = tk.Frame(cb, bg=SUBTLE)
            row.pack(fill="x")
            tk.Label(row, text="Aucun constat saisi pour cette question.", font=font(8), bg=SUBTLE, fg=MUTED).pack(side="left")
            theme.link_button(row, "Compléter la question  →", lambda q=question: app.open_audit(q), size=8).pack(
                side="left", padx=(8, 0)
            )

    fields = tk.Frame(body, bg=CARD)
    fields.pack(fill="x", pady=(7, 0))
    fields.columnconfigure(0, weight=3)
    fields.columnconfigure(1, weight=1)
    fields.columnconfigure(2, weight=1)
    fields.columnconfigure(3, weight=1)
    widgets.field_label(fields, "Action proposée").grid(row=0, column=0, sticky="w")
    widgets.field_label(fields, "Responsable proposé").grid(row=0, column=1, sticky="w", padx=(10, 0))
    widgets.field_label(fields, "Échéance proposée").grid(row=0, column=2, sticky="w", padx=(10, 0))
    widgets.field_label(fields, "Avancement").grid(row=0, column=3, sticky="w", padx=(10, 0))

    text = widgets.textbox(fields, height=2, bg=SUBTLE)
    text.grid(row=1, column=0, sticky="nsew", pady=(2, 0))
    text.insert("1.0", action.get("text", ""))

    owner_var = tk.StringVar(value=action.get("owner", ""))
    owner = widgets.entry(fields, owner_var, width=14)
    owner.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(2, 0), ipady=5)
    deadline_var = tk.StringVar(value=action.get("deadline", ""))
    deadline = widgets.entry(fields, deadline_var, width=12)
    deadline.grid(row=1, column=2, sticky="ew", padx=(10, 0), pady=(2, 0), ipady=5)
    progress_var = tk.StringVar(value=action.get("progress", "À faire"))
    prog = ttk.Combobox(fields, textvariable=progress_var, values=model.ACTION_STATUSES, state="readonly", width=12, style="App.TCombobox", font=font(8))
    prog.grid(row=1, column=3, sticky="ew", padx=(10, 0), pady=(2, 0))
    widgets.field_label(fields, "JJ/MM/AAAA ou délai libre").grid(row=2, column=2, sticky="w", padx=(10, 0), pady=(2, 0))

    def commit(_event=None):
        action["text"] = text.get("1.0", "end-1c")
        action["owner"] = owner_var.get()
        action["deadline"] = deadline_var.get()
        action["progress"] = progress_var.get()
        chk = model.action_check(app.state, action)
        check_label.configure(text=chk[0], fg=chk[1], bg=chk[2])
        app.mark_dirty()

    def commit_and_reload(_event=None):
        commit()
        app.reload_current()

    text.bind("<KeyRelease>", commit)
    text.bind("<FocusOut>", commit)
    owner_var.trace_add("write", lambda *a: commit())
    deadline_var.trace_add("write", lambda *a: commit())
    prog.bind("<<ComboboxSelected>>", commit)
    return outer


def _delete_action(app, index):
    if not messagebox.askyesno("Supprimer l’action", "Supprimer cette action du plan ?", parent=app.root):
        return
    if 0 <= index < len(app.state["actions"]):
        del app.state["actions"][index]
    app.mark_dirty()
    app.reload_current()
