"""Quality self-assessment page with all 125 questions."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import model
import theme
import widgets
from theme import (
    BORDER,
    CARD,
    FAINT,
    MUTED,
    ORANGE,
    ORANGE_BORDER,
    ORANGE_DARK,
    ORANGE_SOFT,
    PAGE,
    SUBTLE,
    TEXT,
    font,
)
from widgets import Card, PageScaffold, auto_wrap, make_clickable
from pages_attachments import build_attachments_card

PAGE_SIZE = 8
DOC_OPTIONS = ["Tous", "Documentées", "À documenter", "Non évaluées"]


def build_audit(app, parent):
    metrics = model.compute_metrics(app.state)
    sc = PageScaffold(app, parent, "Diagnostic qualité", "Observer les pratiques, coter chaque point et documenter les constats")
    theme.button(sc.actions, "Enregistrer", lambda: app.save_now(False), kind="primary").pack(side="right", padx=(6, 0))
    theme.button(sc.actions, "Périmètre", app.open_scope_modal, kind="secondary").pack(side="right", padx=4)

    body = sc.content
    stats = tk.Frame(body, bg=PAGE)
    stats.pack(fill="x")
    app.audit_stats_label = tk.Label(
        stats,
        text=_stats_text(metrics),
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
    )
    app.audit_stats_label.pack(side="left")
    tk.Label(
        stats,
        text=f"Périmètre : {model.scope_summary(app.state)}",
        font=font(8),
        bg=PAGE,
        fg=FAINT,
        anchor="e",
    ).pack(side="right")

    build_attachments_card(app, body).pack(fill="x", pady=(10, 0))

    filter_box = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    filter_box.pack(fill="x", pady=(10, 8))
    fbody = tk.Frame(filter_box, bg=SUBTLE)
    fbody.pack(fill="x", padx=12, pady=9)

    # theme chips -----------------------------------------------------
    chip_row = tk.Frame(fbody, bg=SUBTLE)
    chip_row.pack(fill="x")
    count_by_theme = {t: 0 for t in model.THEMES}
    for q in model.QUESTIONS:
        if model.is_active(app.state, q):
            count_by_theme[q["theme"]] += 1
    chips = {}
    chip_defs = [("Tous", None)] + [(t, t) for t in model.THEMES]
    for label_text, theme_name in chip_defs:
        count = metrics["planned"] if theme_name is None else count_by_theme[theme_name]
        text = f"{label_text}  {count}"
        active = app.audit["theme"] == theme_name
        btn = tk.Button(
            chip_row,
            text=text,
            font=font(8, active),
            bg=ORANGE_SOFT if active else CARD,
            fg=ORANGE_DARK if active else MUTED,
            activebackground=ORANGE_SOFT,
            activeforeground=ORANGE_DARK,
            bd=0,
            relief="flat",
            padx=9,
            pady=4,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=ORANGE_BORDER if active else BORDER,
        )
        btn.pack(side="left", padx=(0, 5))
        btn.configure(command=lambda t=theme_name: _set_theme(app, chips, t))
        chips[theme_name] = btn

    # filters ----------------------------------------------------------
    row = tk.Frame(fbody, bg=SUBTLE)
    row.pack(fill="x", pady=(8, 0))
    status_var = tk.StringVar(value=app.audit["status"] or "Tous les statuts")
    status_combo = ttk.Combobox(
        row,
        textvariable=status_var,
        values=["Tous les statuts"] + model.STATUSES,
        state="readonly",
        width=18,
        style="App.TCombobox",
        font=font(9),
    )
    status_combo.pack(side="left")
    doc_var = tk.StringVar(value=_doc_label(app.audit["doc"]))
    doc_combo = ttk.Combobox(
        row,
        textvariable=doc_var,
        values=DOC_OPTIONS,
        state="readonly",
        width=15,
        style="App.TCombobox",
        font=font(9),
    )
    doc_combo.pack(side="left", padx=(6, 0))
    scope_var = tk.BooleanVar(value=not app.audit["only_active"])
    widgets.check_row(
        row,
        "Afficher hors périmètre",
        scope_var,
        command=lambda: _set_scope_filter(app, scope_var),
        bg=SUBTLE,
        fg=MUTED,
        size=8,
    ).pack(side="left", padx=(10, 0))
    search_var = tk.StringVar(value=app.audit["query"])
    search_entry = tk.Entry(
        row,
        textvariable=search_var,
        width=30,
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
    widgets.icon_canvas(row, "search", 13, MUTED, SUBTLE).pack(side="left", padx=(10, 3))
    search_entry.pack(side="left", ipady=4)
    theme.link_button(row, "Réinitialiser les filtres", lambda: _reset_filters(app), color=MUTED, size=8).pack(
        side="right"
    )

    list_host = tk.Frame(body, bg=PAGE)
    list_host.pack(fill="x")
    state = {"after": None}

    def render_list(reset_scroll=False):
        if not list_host.winfo_exists():
            return
        for child in list_host.winfo_children():
            child.destroy()
        filtered = _filtered(app, search_var.get())
        total_pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
        page = max(0, min(app.audit["page"], total_pages - 1))
        app.audit["page"] = page
        if not filtered:
            widgets.empty_state(
                list_host,
                "clipboard",
                "Aucune question ne correspond",
                "Modifiez les filtres ou affichez les questions hors périmètre.",
            ).pack(fill="x", pady=12)
        else:
            for idx in filtered[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]:
                _question_card(app, list_host, idx)
        controls = tk.Frame(list_host, bg=PAGE)
        controls.pack(fill="x", pady=(8, 4))
        theme.button(
            controls,
            "‹ Précédent",
            lambda: _turn_page(app, -1, render_list),
            kind="secondary",
            size=8,
        ).pack(side="left")
        tk.Label(
            controls,
            text=f"Page {page + 1} / {total_pages}  ·  {len(filtered)} question(s)",
            font=font(8),
            bg=PAGE,
            fg=MUTED,
        ).pack(side="left", padx=10)
        theme.button(
            controls,
            "Suivant ›",
            lambda: _turn_page(app, 1, render_list),
            kind="secondary",
            size=8,
        ).pack(side="left")
        tk.Label(
            controls,
            text="Chaque réponse est enregistrée localement.",
            font=font(7),
            bg=PAGE,
            fg=FAINT,
        ).pack(side="right")
        sc.scroll.bind_all_wheels()
        if reset_scroll:
            sc.scroll.scroll_top()

    def apply_status(_event=None):
        value = status_var.get()
        app.audit["status"] = None if value == "Tous les statuts" else value
        app.audit["page"] = 0
        render_list(reset_scroll=True)

    def apply_doc(_event=None):
        app.audit["doc"] = _parse_doc(doc_var.get())
        app.audit["page"] = 0
        render_list(reset_scroll=True)

    def apply_search(_event=None):
        if state["after"]:
            try:
                app.root.after_cancel(state["after"])
            except tk.TclError:
                pass
        state["after"] = app.root.after(250, lambda: _apply_search_now())

    def _apply_search_now():
        state["after"] = None
        app.audit["query"] = search_var.get()
        app.audit["page"] = 0
        render_list(reset_scroll=True)

    status_combo.bind("<<ComboboxSelected>>", apply_status)
    doc_combo.bind("<<ComboboxSelected>>", apply_doc)
    search_entry.bind("<KeyRelease>", apply_search)

    app._audit_refresh = lambda: _refresh_stats(app, metrics, render_list, status_var, doc_var, scope_var, search_var)
    render_list()
    sc.finish()


def _stats_text(metrics):
    return (
        f"{metrics['planned']} questions prévues  ·  {metrics['evaluated']} évaluées  ·  "
        f"{metrics['documented']} documentées  ·  {metrics['na_justified']} exclusions justifiées  ·  "
        f"{metrics['not_evaluated']} non évaluées"
    )


def _refresh_stats(app, metrics, render_list, status_var, doc_var, scope_var, search_var):
    new_metrics = model.compute_metrics(app.state)
    if app.audit_stats_label is not None:
        app.audit_stats_label.configure(text=_stats_text(new_metrics))
    render_list()


def _set_theme(app, chips, theme_name):
    app.audit["theme"] = theme_name
    app.audit["page"] = 0
    for key, btn in chips.items():
        active = key == theme_name
        btn.configure(
            bg=ORANGE_SOFT if active else CARD,
            fg=ORANGE_DARK if active else MUTED,
            font=font(8, active),
            highlightbackground=theme.ORANGE_BORDER if active else BORDER,
        )
    app.reload_current()


def _set_scope_filter(app, scope_var):
    app.audit["only_active"] = not scope_var.get()
    app.audit["page"] = 0
    app.reload_current()


def _reset_filters(app):
    app.audit.update({"theme": None, "status": None, "doc": None, "query": "", "page": 0, "only_active": True})
    app.reload_current()


def _turn_page(app, delta, render_list):
    app.audit["page"] = max(0, app.audit["page"] + delta)
    render_list(reset_scroll=True)


def _doc_label(value):
    if value == "documented":
        return "Documentées"
    if value == "todo":
        return "À documenter"
    if value == "none":
        return "Non évaluées"
    return "Tous"


def _parse_doc(value):
    return {"Documentées": "documented", "À documenter": "todo", "Non évaluées": "none"}.get(value)


def _filtered(app, query):
    query = (query or "").strip().lower()
    out = []
    for i, q in enumerate(model.QUESTIONS):
        active = model.is_active(app.state, q)
        if app.audit["only_active"] and not active:
            continue
        if app.audit["theme"] and q["theme"] != app.audit["theme"]:
            continue
        entry = app.state["audit"][i]
        if app.audit["status"] and entry["status"] != app.audit["status"]:
            continue
        doc = app.audit["doc"]
        if doc == "documented" and not model.documented(entry):
            continue
        if doc == "todo" and (entry["status"] == "Non évalué" or model.documented(entry)):
            continue
        if doc == "none" and entry["status"] != "Non évalué":
            continue
        if query:
            hay = f"{q['code']} {q['theme']} {q['question']} {q['tip']}".lower()
            if query not in hay:
                continue
        out.append(i)
    return out


def _question_card(app, parent, index):
    q = model.QUESTIONS[index]
    entry = app.state["audit"][index]
    active = model.is_active(app.state, q)
    status_info = model.status_info(entry["status"])

    outer = tk.Frame(
        parent,
        bg=CARD if active else "#fcfdff",
        highlightthickness=1,
        highlightbackground=BORDER,
    )
    outer.pack(fill="x", pady=4)
    strip = tk.Frame(outer, bg=status_info["dot"], width=3)
    strip.pack(side="left", fill="y")
    card = tk.Frame(outer, bg=outer.cget("bg"))
    card.pack(fill="both", expand=True, padx=14, pady=10)

    top = tk.Frame(card, bg=card.cget("bg"))
    top.pack(fill="x")
    theme.badge(top, q["code"], MUTED, SUBTLE, size=7).pack(side="left")
    theme.badge(top, q["theme"], model.THEME_INFO[q["theme"]]["color"], model.THEME_INFO[q["theme"]]["soft"], size=7).pack(
        side="left", padx=(5, 0)
    )
    if not active:
        theme.badge(top, "Hors périmètre", "#92400e", "#fef3c7", size=7).pack(side="left", padx=(5, 0))
    if model.question_has_action(app.state, q["code"]):
        theme.badge(top, "Action liée", "#15803d", "#f0fdf4", size=7).pack(side="left", padx=(5, 0))
    tk.Label(top, text=q["frameworks"], font=font(7), bg=card.cget("bg"), fg=FAINT, anchor="w").pack(
        side="left", padx=(8, 0)
    )
    doc_badge = tk.Label(top, text="", font=(theme.SEMI, 7), padx=8, pady=2)
    doc_badge.pack(side="right")

    def paint_doc():
        txt, fg, bg = model.doc_state(entry)
        doc_badge.configure(text=txt, fg=fg, bg=bg)

    paint_doc()

    question = tk.Label(
        card,
        text=model.question_body(q["question"]),
        font=(theme.SEMI, 10),
        bg=card.cget("bg"),
        fg=TEXT if active else "#64748b",
        anchor="w",
        justify="left",
        wraplength=860,
    )
    question.pack(fill="x", pady=(5, 4))
    auto_wrap(question, card, margin=8)

    tip_frame = tk.Frame(card, bg=SUBTLE)
    tip_frame.pack(fill="x", pady=(0, 5))
    tip_inner = tk.Frame(tip_frame, bg=SUBTLE)
    tip_inner.pack(fill="x", padx=9, pady=6)
    tk.Label(tip_inner, text="Où chercher ?", font=(theme.SEMI, 7), bg=SUBTLE, fg=MUTED, anchor="w").pack(fill="x")
    tip = tk.Label(
        tip_inner,
        text=q["tip"],
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=820,
    )
    tip.pack(fill="x")
    auto_wrap(tip, tip_inner, margin=8)

    bottom = tk.Frame(card, bg=card.cget("bg"))
    bottom.pack(fill="x", pady=(2, 0))
    bottom.columnconfigure(1, weight=1)
    left = tk.Frame(bottom, bg=card.cget("bg"))
    left.grid(row=0, column=0, sticky="nw", padx=(0, 14))
    tk.Label(left, text="Statut", font=(theme.SEMI, 7), bg=card.cget("bg"), fg=MUTED, anchor="w").pack(fill="x")
    status_var = tk.StringVar(value=entry["status"])
    combo = ttk.Combobox(
        left,
        textvariable=status_var,
        values=model.STATUSES,
        state="readonly",
        width=17,
        style="App.TCombobox",
        font=font(8),
    )
    combo.pack(anchor="w", pady=(2, 3))
    hint = tk.Label(left, text="", font=font(7), bg=card.cget("bg"), fg=FAINT, anchor="w", wraplength=180, justify="left")
    hint.pack(fill="x")

    def update_hint():
        txt, fg, _ = model.doc_state(entry)
        # The badge already carries the sheet's short state. The line under the
        # status explains what to do next instead of repeating the same words.
        explanation = {
            "À évaluer": "Choisissez un statut pour démarrer.",
            "Statut invalide": model.VALIDATION_ERROR_MESSAGE,
            "Ajouter un constat": "Décrivez un exemple concret dans le champ à droite.",
            "Justifier l’exclusion": "Expliquez pourquoi la question ne s’applique pas.",
            "Documenté": "Constat enregistré.",
        }.get(txt, txt)
        hint.configure(text=explanation, fg=fg)

    update_hint()

    def status_changed(_event=None):
        entry["status"] = status_var.get()
        info = model.status_info(entry["status"])
        strip.configure(bg=info["dot"])
        paint_doc()
        update_hint()
        app.mark_dirty()
        _refresh_stats_after_change(app, rebuild_sidebar=True)

    combo.bind("<<ComboboxSelected>>", status_changed)

    right = tk.Frame(bottom, bg=card.cget("bg"))
    right.grid(row=0, column=1, sticky="nsew")
    tk.Label(right, text="Mon constat / ma preuve / ma justification", font=(theme.SEMI, 7), bg=card.cget("bg"), fg=MUTED, anchor="w").pack(
        fill="x"
    )
    finding = tk.Text(
        right,
        height=2,
        font=font(9),
        bg=SUBTLE,
        fg=TEXT if active else MUTED,
        insertbackground=TEXT,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ORANGE,
        padx=8,
        pady=5,
        wrap="word",
        width=1,
    )
    finding.pack(fill="x", pady=(2, 0))
    finding.insert("1.0", entry["finding"])
    if not active:
        finding.configure(bg="#fbfcfe")

    def finding_changed(_event=None):
        entry["finding"] = finding.get("1.0", "end-1c")
        paint_doc()
        update_hint()
        app.mark_dirty()
        _refresh_stats_after_change(app, rebuild_sidebar=False)

    finding.bind("<KeyRelease>", finding_changed)
    finding.bind("<FocusOut>", finding_changed)

    return outer


def _refresh_stats_after_change(app, rebuild_sidebar=False):
    metrics = model.compute_metrics(app.state)
    if app.audit_stats_label is not None:
        app.audit_stats_label.configure(text=_stats_text(metrics))
    if rebuild_sidebar:
        try:
            app._build_sidebar()
        except Exception:
            pass
