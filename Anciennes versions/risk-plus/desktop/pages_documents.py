"""Rapport d'étonnement and Note d'opportunité: fill-in forms and preview.

The layout follows the rest of Risk Plus (white cards, numbered sections,
orange accent). Every field is saved in the active dossier, so the person can
stop, switch dossier and come back. The right column shows how complete the
document is against the course evaluation grid, then turns it into a formatted
Word document.
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

import docdata
import documents
import model
import runtime_paths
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
from widgets import Card, PageScaffold

DOCX_LABEL = "Word (.docx)"


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------


def _hint(parent, text: str, bg: str = CARD):
    return tk.Label(parent, text=text, font=font(7), bg=bg, fg=FAINT, anchor="w", justify="left", wraplength=620)


def _field(parent, label: str, value, on_change, hint: str = "", height: int = 3, bg: str = SUBTLE):
    widgets.field_label(parent, label).pack(fill="x", pady=(7, 1))
    if hint:
        _hint(parent, hint).pack(fill="x")
    box = widgets.textbox(parent, height=height, bg=bg)
    box.insert("1.0", value or "")
    box.pack(fill="x", pady=(2, 0))
    box.bind("<KeyRelease>", lambda _e: on_change(box.get("1.0", "end-1c")))
    box.bind("<FocusOut>", lambda _e: on_change(box.get("1.0", "end-1c")))
    return box


def _line(parent, label: str, value, on_change, hint: str = "", width: int = 30):
    widgets.field_label(parent, label).pack(fill="x", pady=(7, 1))
    if hint:
        _hint(parent, hint).pack(fill="x")
    var = tk.StringVar(value=value or "")
    box = widgets.entry(parent, textvariable=var, width=width)
    box.pack(fill="x", pady=(2, 0), ipady=5)
    var.trace_add("write", lambda *_a: on_change(var.get()))
    return box


def _section(parent, number: str, title: str, hint: str, action=None):
    card = Card(parent)
    card.pack(fill="x", pady=(0, 12))
    body = card.body
    head = tk.Frame(body, bg=CARD)
    head.pack(fill="x")
    badge = tk.Label(
        head,
        text=number,
        font=(theme.SEMI, 8),
        bg=ORANGE_SOFT,
        fg=ORANGE_DARK,
        padx=7,
        pady=2,
    )
    badge.pack(side="left", anchor="n", pady=(1, 0), padx=(0, 8))
    titles = tk.Frame(head, bg=CARD)
    titles.pack(side="left", fill="x", expand=True)
    tk.Label(titles, text=title, font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    if hint:
        tk.Label(titles, text=hint, font=font(8), bg=CARD, fg=FAINT, anchor="w", justify="left", wraplength=520).pack(fill="x", pady=(1, 0))
    if action is not None:
        action(head)
    return body


def _two_cols(parent):
    cols = tk.Frame(parent, bg=PAGE)
    cols.pack(fill="x")
    cols.columnconfigure(0, weight=3, minsize=600)
    cols.columnconfigure(1, weight=2, minsize=330)
    left = tk.Frame(cols, bg=PAGE)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
    right = tk.Frame(cols, bg=PAGE)
    right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
    return left, right


def _score_card(parent, title: str, subtitle: str):
    card = Card(parent)
    card.pack(fill="x")
    body = card.body
    tk.Label(body, text=title, font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text=subtitle, font=font(8), bg=CARD, fg=FAINT, anchor="w", justify="left", wraplength=260).pack(fill="x", pady=(1, 8))
    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    score = tk.Label(top, text="0 %", font=(theme.SEMI, 26), bg=CARD, fg=ORANGE, anchor="w")
    score.pack(side="left")
    verdict = tk.Label(top, text="", font=font(8), bg=CARD, fg=MUTED, anchor="e", justify="right")
    verdict.pack(side="right", anchor="s", pady=(0, 6))
    bar = tk.Canvas(body, height=7, bg=CARD, highlightthickness=0)
    bar.pack(fill="x", pady=(4, 9))
    state = {"pct": 0.0}

    def draw(_event=None):
        width = max(40, bar.winfo_width())
        bar.delete("all")
        bar.create_rectangle(0, 0, width, 7, fill="#EEF2F7", outline="")
        filled = int(width * max(0.0, min(1.0, state["pct"])))
        if filled:
            bar.create_rectangle(0, 0, filled, 7, fill=GREEN if state["pct"] >= 0.9 else ORANGE, outline="")

    bar.bind("<Configure>", draw)
    rows_frame = tk.Frame(body, bg=CARD)
    rows_frame.pack(fill="x")
    refs = {}
    return body, rows_frame, score, verdict, state, draw, refs


def _render_criteria(rows_frame, refs, rows):
    """Build the checklist once, then update it in place."""
    for child in rows_frame.winfo_children():
        child.destroy()
    refs.clear()
    for item in rows:
        wrapper = tk.Frame(rows_frame, bg=CARD)
        wrapper.pack(fill="x", pady=2)
        head = tk.Frame(wrapper, bg=CARD)
        head.pack(fill="x")
        dot = tk.Canvas(head, width=9, height=9, bg=CARD, highlightthickness=0)
        dot.pack(side="left", padx=(1, 6), pady=(3, 0))
        dot.create_oval(1, 1, 8, 8, fill=BORDER, outline="")
        label = tk.Label(head, text=item["label"], font=font(8), bg=CARD, fg=TEXT, anchor="w", justify="left", wraplength=262)
        label.pack(side="left", fill="x", expand=True)
        hint = tk.Label(wrapper, text=item["hint"], font=font(7), bg=CARD, fg=FAINT, anchor="w", justify="left", wraplength=266)
        hint.pack(fill="x", padx=(16, 0))
        refs[item["id"]] = (dot, label, hint)


def _update_criteria(refs, rows):
    for item in rows:
        ref = refs.get(item["id"])
        if not ref:
            continue
        dot, label, hint = ref
        color = GREEN if item["done"] else BORDER
        dot.delete("all")
        dot.create_oval(1, 1, 8, 8, fill=color, outline="")
        label.configure(fg=TEXT if not item["done"] else MUTED)
        hint.configure(text=item["hint"])


def _tips(parent, items, title="À éviter"):
    card = Card(parent)
    card.pack(fill="x", pady=(12, 0))
    body = card.body
    tk.Label(body, text=title, font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x", pady=(0, 5))
    for line in items:
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        widgets.icon_canvas(row, "check", 11, AMBER, CARD).pack(side="left", padx=(0, 5), pady=2)
        tk.Label(row, text=line, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left", wraplength=266).pack(
            side="left", fill="x", expand=True
        )
    return body


# --------------------------------------------------------------------------
# document library: several reports / notes kept in the same diagnostic
# --------------------------------------------------------------------------


def _document_bar(app, parent, kind):
    """Create, duplicate, select and delete the documents of this diagnostic."""
    entries = model.document_entries(app.state, kind)
    active = model.active_document_entry(app.state, kind)
    active_id = active["id"]
    label = "Rapports conservés" if kind == "eatonnement" else "Notes conservées"
    singular = "rapport" if kind == "eatonnement" else "note"
    card = Card(parent)
    card.pack(fill="x", pady=(0, 12))
    body = card.body

    head = tk.Frame(body, bg=CARD)
    head.pack(fill="x")
    titles = tk.Frame(head, bg=CARD)
    titles.pack(side="left", fill="x", expand=True)
    tk.Label(titles, text=label, font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        titles,
        text=(
            f"{len(entries)} {singular}(s) dans ce diagnostic. Chacun est enregistré séparément : "
            "en créer un nouveau ne remplace jamais les précédents."
        ),
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=820,
    ).pack(fill="x", pady=(1, 0))
    actions = tk.Frame(head, bg=CARD)
    actions.pack(side="right", anchor="n", padx=(10, 0))
    theme.button(actions, f"+ Nouveau", lambda: _add_document(app, kind), kind="primary", size=8).pack(side="right")
    theme.button(actions, "Dupliquer", lambda: _add_document(app, kind, duplicate=True), kind="secondary", size=8).pack(
        side="right", padx=4
    )
    theme.button(actions, "Supprimer", lambda: _delete_document(app, kind, active_id), kind="danger", size=8).pack(
        side="right"
    )

    tabs = tk.Frame(body, bg=CARD)
    tabs.pack(fill="x", pady=(8, 0))
    for column in range(3):
        tabs.columnconfigure(column, weight=1, uniform="docs")
    for index, entry in enumerate(entries):
        data = entry["data"]
        is_active = entry["id"] == active_id
        bg = ORANGE_SOFT if is_active else SUBTLE
        border = ORANGE if is_active else BORDER
        tab = tk.Frame(tabs, bg=bg, highlightthickness=1, highlightbackground=border, cursor="hand2")
        tab.grid(row=index // 3, column=index % 3, sticky="nsew", padx=3, pady=3)
        inner = tk.Frame(tab, bg=bg)
        inner.pack(fill="x", padx=9, pady=6)
        top = tk.Frame(inner, bg=bg)
        top.pack(fill="x")
        tk.Label(
            top,
            text=f"{index + 1:02d}",
            font=(theme.SEMI, 7),
            bg=bg,
            fg=ORANGE_DARK if is_active else FAINT,
            anchor="w",
        ).pack(side="left")
        title_text = model.document_title(kind, data)
        title = tk.Label(
            top,
            text=widgets.truncate(title_text, 46),
            font=(theme.SEMI, 8),
            bg=bg,
            fg=TEXT,
            anchor="w",
        )
        title.pack(side="left", fill="x", expand=True, padx=(5, 0))
        detail = f"{data.get('date') or '—'} · {data.get('statut') or 'Brouillon'}"
        if entry.get("generated"):
            detail += " · généré"
        meta = tk.Label(inner, text=detail, font=font(7), bg=bg, fg=MUTED, anchor="w")
        meta.pack(fill="x", padx=(20, 0), pady=(1, 0))
        for widget in (tab, inner, top, title, meta):
            widget.bind("<Button-1>", lambda _e, doc_id=entry["id"]: _select_document(app, kind, doc_id))


def _select_document(app, kind, doc_id):
    if app.state[model.DOCUMENT_SPECS[kind]["id_key"]] == doc_id:
        return
    if model.select_document(app.state, kind, doc_id):
        app.mark_dirty()
        app.reload_current()


def _add_document(app, kind, duplicate=False):
    entry = model.new_document(app.state, kind, duplicate=duplicate)
    app.mark_dirty()
    app.reload_current()
    noun = "Rapport" if kind == "eatonnement" else "Note"
    verb = "dupliqué" if duplicate else "créé"
    app.toast(f"{noun} {verb} : {widgets.truncate(model.document_title(kind, entry['data']), 60)}")


def _delete_document(app, kind, doc_id):
    entries = model.document_entries(app.state, kind)
    if len(entries) <= 1:
        messagebox.showinfo(
            "Conserver un document",
            "Gardez au moins un document. Vous pouvez le vider ou le dupliquer pour repartir d'une base.",
            parent=app.root,
        )
        return
    entry = next((e for e in entries if e["id"] == doc_id), None)
    if entry is None:
        return
    title = model.document_title(kind, entry["data"])
    if not messagebox.askyesno(
        "Supprimer le document",
        f"Supprimer « {title} » de ce diagnostic ?\n\n"
        "Le document sera retiré de l'application. Les fichiers Word ou imprimables déjà générés "
        "restent dans le dossier documents.",
        parent=app.root,
    ):
        return
    model.delete_document(app.state, kind, doc_id)
    app.mark_dirty()
    app.reload_current()
    app.toast("Document supprimé")


# --------------------------------------------------------------------------
# shared document side panel
# --------------------------------------------------------------------------


def _side_panel(app, right, kind, get_rows, get_spec, tips):
    """Score, live structure, preview/generate buttons, tips."""
    holder = tk.Frame(right, bg=PAGE)
    holder.pack(fill="x")

    body, rows_frame, score, verdict, state, draw, refs = _score_card(
        holder,
        "Complétude du document",
        "Les points de contrôle qualité du document. Tout n'est pas obligatoire pour générer : "
        "les manques apparaissent en clair dans le document.",
    )
    rows = get_rows()
    _render_criteria(rows_frame, refs, rows)
    state["pct"] = documents.progress(rows)
    score.configure(text=f"{state['pct'] * 100:.0f} %")
    verdict.configure(text="Prêt à relire" if state["pct"] >= 0.9 else "À compléter")
    draw()

    document_card = Card(holder)
    document_card.pack(fill="x", pady=(12, 0))
    db = document_card.body
    tk.Label(db, text="Le document", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    stats = tk.Label(db, text="", font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left")
    stats.pack(fill="x", pady=(2, 6))

    sections = docdata.EATONNEMENT_SECTIONS if kind == "eatonnement" else docdata.OPPORTUNITE_SECTIONS
    for index, section in enumerate(sections, 1):
        row = tk.Frame(db, bg=CARD)
        row.pack(fill="x", pady=1)
        tk.Label(row, text=f"{index:02d}", font=(theme.SEMI, 7), bg=CARD, fg=ORANGE_DARK, width=3, anchor="w").pack(side="left")
        tk.Label(row, text=section, font=font(8), bg=CARD, fg=MUTED, anchor="w").pack(side="left", fill="x", expand=True)

    theme.button(db, "Aperçu du document", lambda: app.preview_document(kind), kind="secondary", size=8).pack(fill="x", pady=(9, 4))
    theme.button(db, "Générer le document", lambda: app.generate_document(kind), kind="primary", size=8).pack(fill="x")
    tk.Label(
        db,
        text="Word modifiable + version imprimable (PDF via Imprimer).",
        font=font(7),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=266,
    ).pack(fill="x", pady=(5, 0))

    tips_card = _tips(holder, tips)

    def refresh():
        rows_now = get_rows()
        _update_criteria(refs, rows_now)
        state["pct"] = documents.progress(rows_now)
        score.configure(text=f"{state['pct'] * 100:.0f} %")
        verdict.configure(text="Prêt à relire" if state["pct"] >= 0.9 else "À compléter")
        verdict.configure(fg=GREEN if state["pct"] >= 0.9 else MUTED)
        draw()
        spec = get_spec()
        stats.configure(
            text=f"≈ {spec.get('pages', 1)} page(s) · {spec['words']} mots · cible {spec['target_pages']} page(s) maximum"
        )

    refresh()
    return refresh


# --------------------------------------------------------------------------
# Rapport d'étonnement
# --------------------------------------------------------------------------


def build_eatonnement(app, parent):
    doc = app.state["eatonnement"]
    meta = app.state["meta"]
    sc = PageScaffold(
        app,
        parent,
        "Rapport d'étonnement",
        "Votre regard neuf sur le terrain : ce que vous avez vu, ce qui vous a étonné, ce que cela annonce.",
    )
    theme.button(sc.actions, "Générer le document", lambda: app.generate_document("eatonnement"), kind="primary").pack(side="right", padx=(6, 0))
    theme.button(sc.actions, "Aperçu", lambda: app.preview_document("eatonnement"), kind="secondary").pack(side="right", padx=4)

    _document_bar(app, sc.content, "eatonnement")
    left, right = _two_cols(sc.content)
    hooks = {"refresh": lambda: None}
    job = {"id": None}

    def schedule():
        if job["id"]:
            try:
                app.root.after_cancel(job["id"])
            except tk.TclError:
                pass
        job["id"] = app.root.after(300, lambda: (hooks["refresh"](), job.update(id=None)))

    def change(key, value):
        doc[key] = value
        app.mark_dirty()
        schedule()

    # ------------------------------------------------------------ en-tête
    body = _section(
        left,
        "A",
        "En-tête du document",
        "Les informations attendues en haut d'un document professionnel : titre, émetteur, destinataire, date, objet.",
    )
    _line(body, "Objet du rapport", doc["objet"], lambda v: change("objet", v), "Un titre explicite, par exemple « Premières observations en atelier ».")
    row = tk.Frame(body, bg=CARD)
    row.pack(fill="x")
    row.columnconfigure(0, weight=1)
    row.columnconfigure(1, weight=1)
    cell = tk.Frame(row, bg=CARD)
    cell.grid(row=0, column=0, sticky="ew", padx=(0, 8))
    _line(cell, "Émetteur (vous)", doc["emetteur"], lambda v: change("emetteur", v), "Votre nom et votre fonction.")
    cell2 = tk.Frame(row, bg=CARD)
    cell2.grid(row=0, column=1, sticky="ew", padx=(8, 0))
    _line(cell2, "Destinataire", doc["destinataire"], lambda v: change("destinataire", v), "Le tuteur ou le responsable à qui le rapport s'adresse.")
    row2 = tk.Frame(body, bg=CARD)
    row2.pack(fill="x")
    row2.columnconfigure(0, weight=1)
    row2.columnconfigure(1, weight=2)
    cell = tk.Frame(row2, bg=CARD)
    cell.grid(row=0, column=0, sticky="ew", padx=(0, 8))
    _line(cell, "Date", doc["date"], lambda v: change("date", v), "jj/mm/aaaa")
    cell2 = tk.Frame(row2, bg=CARD)
    cell2.grid(row=0, column=1, sticky="ew", padx=(8, 0))
    _line(cell2, "Lieu / site observé", doc["lieu"], lambda v: change("lieu", v), "L'endroit exact de l'observation.")
    row3 = tk.Frame(body, bg=CARD)
    row3.pack(fill="x")
    row3.columnconfigure(0, weight=1)
    row3.columnconfigure(1, weight=1)
    cell = tk.Frame(row3, bg=CARD)
    cell.grid(row=0, column=0, sticky="ew", padx=(0, 8))
    _line(cell, "Période d'observation", doc["periode"], lambda v: change("periode", v), "Par exemple « du 2 au 12 septembre 2026 ».")
    cell2 = tk.Frame(row3, bg=CARD)
    cell2.grid(row=0, column=1, sticky="ew", padx=(8, 0))
    _field(cell2, "Avec qui", doc["entourage"], lambda v: change("entourage", v), "Les personnes qui vous ont accompagné.", height=2)

    # ------------------------------------------------------------ contexte
    body = _section(
        left,
        "1",
        "Introduction et environnement",
        "Pourquoi ce rapport, et dans quel environnement professionnel avez-vous observé ?",
    )
    _field(
        body,
        "Finalité du rapport",
        doc["finalite"],
        lambda v: change("finalite", v),
        "En deux ou trois phrases : la démarche, son objectif, ce qu'elle prépare.",
        height=3,
    )
    _field(
        body,
        "L'environnement observé",
        doc["environnement"],
        lambda v: change("environnement", v),
        "Activité, effectif, organisation, horaires, lieux, interactions entre les services.",
        height=5,
    )

    # ------------------------------------------------------------ positifs
    def add_positive():
        doc["positifs"].append(docdata._empty_positive())
        app.mark_dirty()
        app.render_page()

    body = _section(
        left,
        "2",
        "Points positifs",
        "Ce qui vous a agréablement surpris : les forces de l'entreprise et ce qu'elles apportent.",
        action=lambda head: theme.button(head, "+ Ajouter", add_positive, kind="ghost", size=8).pack(side="right"),
    )
    for index, item in enumerate(doc["positifs"]):
        if index:
            tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=10)
        top = tk.Frame(body, bg=CARD)
        top.pack(fill="x")
        tk.Label(top, text=f"Point positif {index + 1}", font=(theme.SEMI, 8), bg=CARD, fg=ORANGE_DARK).pack(side="left")
        if len(doc["positifs"]) > 1:
            theme.link_button(top, "Retirer", lambda i=index: _remove(app, doc["positifs"], i), color=MUTED).pack(side="right")
        _line(body, "Titre", item["titre"], lambda v, it=item: _set(app, it, "titre", v), "Un titre court et parlant.")
        _field(body, "Ce que j'ai observé", item["texte"], lambda v, it=item: _set(app, it, "texte", v), height=3)
        _line(
            body,
            "Ce que cela apporte (qualité, sécurité, ambiance…)",
            item["lien"],
            lambda v, it=item: _set(app, it, "lien", v),
        )

    # ------------------------------------------------------------ surprises
    def add_surprise():
        doc["surprises"].append(docdata._empty_surprise())
        app.mark_dirty()
        app.render_page()

    body = _section(
        left,
        "3",
        "Points d'étonnement",
        "Le cœur du rapport. Pour chaque point, la méthode F.A.I.T : Fait, Analyse, Impact, Tendance.",
        action=lambda head: theme.button(head, "+ Ajouter un point", add_surprise, kind="ghost", size=8).pack(side="right"),
    )
    for index, item in enumerate(doc["surprises"]):
        block = tk.Frame(body, bg=CARD)
        block.pack(fill="x", pady=(0, 8))
        if index:
            tk.Frame(block, bg=BORDER, height=1).pack(fill="x", pady=(4, 8))
        top = tk.Frame(block, bg=CARD)
        top.pack(fill="x")
        tk.Label(top, text=f"Point d'étonnement {index + 1}", font=(theme.SEMI, 8), bg=CARD, fg=ORANGE_DARK).pack(side="left")
        if len(doc["surprises"]) > 1:
            theme.link_button(top, "Retirer", lambda i=index: _remove(app, doc["surprises"], i), color=MUTED).pack(side="right")
        _line(block, "Titre du point", item["titre"], lambda v, it=item: _set(app, it, "titre", v), "Par exemple « La réserve n'est pas séparée des produits d'entretien ».")
        grid = tk.Frame(block, bg=CARD)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        fait = tk.Frame(grid, bg=CARD)
        fait.grid(row=0, column=0, columnspan=2, sticky="ew")
        _field(
            fait,
            "F — Fait observé",
            item["fait"],
            lambda v, it=item: _set(app, it, "fait", v),
            "Ce que vous avez vu, sans jugement : où, quand, combien.",
            height=3,
        )
        analyse = tk.Frame(grid, bg=CARD)
        analyse.grid(row=1, column=0, columnspan=2, sticky="ew")
        _field(
            analyse,
            "A — Analyse",
            item["analyse"],
            lambda v, it=item: _set(app, it, "analyse", v),
            "Pourquoi cela vous étonne, en quoi c'est un écart avec ce qui devrait être.",
            height=3,
        )
        impact = tk.Frame(grid, bg=CARD)
        impact.grid(row=2, column=0, sticky="ew", padx=(0, 8))
        _field(
            impact,
            "I — Impact",
            item["impact"],
            lambda v, it=item: _set(app, it, "impact", v),
            "Le risque ou le coût pour l'entreprise.",
            height=4,
        )
        tendance = tk.Frame(grid, bg=CARD)
        tendance.grid(row=2, column=1, sticky="ew", padx=(8, 0))
        _field(
            tendance,
            "T — Tendance",
            item["tendance"],
            lambda v, it=item: _set(app, it, "tendance", v),
            "Ponctuel ou généralisé ?",
            height=4,
        )
        factor = tk.Frame(block, bg=CARD)
        factor.pack(fill="x", pady=(6, 0))
        tk.Label(factor, text="Facteur identifié", font=(theme.SEMI, 8), bg=CARD, fg=MUTED).pack(side="left")
        var = tk.StringVar(value=item.get("facteur", "Risque"))
        combo = widgets.combobox(factor, var, ["Risque", "Qualité"], width=12)
        combo.pack(side="left", padx=8)

        def set_factor(_e=None, it=item, v=var):
            it["facteur"] = v.get()
            app.mark_dirty()
            schedule()

        combo.bind("<<ComboboxSelected>>", set_factor)

    # ------------------------------------------------------------ conclusion
    body = _section(
        left,
        "4",
        "Conclusion et ouverture",
        "Terminez par une transition vers le diagnostic qualité et l'analyse des risques.",
    )
    _field(
        body,
        "Conclusion",
        doc["conclusion"],
        lambda v: change("conclusion", v),
        "Ce que ces observations montrent, et ce qu'elles annoncent pour la suite (Parties 2 et 3).",
        height=4,
    )
    _field(
        body,
        "Annexe visuelle (facultatif)",
        doc["annexe"],
        lambda v: change("annexe", v),
        "Photo anonymisée ou croquis à joindre : ce que vous prévoyez de joindre au document.",
        height=2,
    )

    # ------------------------------------------------------------ grid
    def add_observation():
        doc["observations"].append({"theme": "", "fait": "", "etonnement": "", "hypothese": ""})
        app.mark_dirty()
        app.render_page()

    body = _section(
        left,
        "5",
        "Grille d'observation terrain",
        "Votre prise de notes : pour chaque thème, le fait brut, votre étonnement et l'hypothèse de risque ou de qualité.",
        action=lambda head: theme.button(head, "+ Ajouter un thème", add_observation, kind="ghost", size=8).pack(side="right"),
    )
    attached = tk.BooleanVar(value=bool(doc.get("include_grid")))
    attach_row = tk.Frame(body, bg=CARD)
    attach_row.pack(fill="x", pady=(0, 7))
    widgets.check_row(
        attach_row,
        "Joindre la grille au document généré (annexe, en plus des 2 pages)",
        attached,
        bg=CARD,
        size=8,
    ).pack(side="left")

    def toggle_grid():
        doc["include_grid"] = bool(attached.get())
        app.mark_dirty()
        hooks["refresh"]()

    attached.trace_add("write", lambda *_a: toggle_grid())

    header = tk.Frame(body, bg=SUBTLE)
    header.pack(fill="x")
    header.columnconfigure(0, minsize=150)
    header.columnconfigure(1, weight=1)
    header.columnconfigure(2, weight=1)
    header.columnconfigure(3, weight=1)
    for col, text in enumerate(("Thème", "Ce que je vois", "Mon étonnement", "Hypothèse de risque / qualité")):
        tk.Label(header, text=text, font=(theme.SEMI, 7), bg=SUBTLE, fg=MUTED, anchor="w").grid(
            row=0, column=col, sticky="ew", padx=4, pady=4
        )
    for index, item in enumerate(doc["observations"]):
        row = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        row.pack(fill="x", pady=(0, 6))
        row.columnconfigure(0, minsize=150)
        row.columnconfigure(1, weight=1)
        row.columnconfigure(2, weight=1)
        row.columnconfigure(3, weight=1)
        theme_box = widgets.textbox(row, height=4, bg=CARD)
        theme_box.configure(width=20)
        theme_box.insert("1.0", item.get("theme", ""))
        theme_box.grid(row=0, column=0, sticky="nsew", padx=(4, 4), pady=4)
        theme_box.bind("<KeyRelease>", lambda _e, b=theme_box, it=item: _set(app, it, "theme", b.get("1.0", "end-1c")))
        theme_box.bind("<FocusOut>", lambda _e, b=theme_box, it=item: _set(app, it, "theme", b.get("1.0", "end-1c")))
        for col, key in ((1, "fait"), (2, "etonnement"), (3, "hypothese")):
            box = widgets.textbox(row, height=4, bg=CARD)
            box.insert("1.0", item.get(key, ""))
            box.grid(row=0, column=col, sticky="nsew", padx=4, pady=4)
            box.bind("<KeyRelease>", lambda _e, b=box, it=item, k=key: _set(app, it, k, b.get("1.0", "end-1c")))
            box.bind("<FocusOut>", lambda _e, b=box, it=item, k=key: _set(app, it, k, b.get("1.0", "end-1c")))
        if len(doc["observations"]) > 1:
            theme.link_button(row, "Retirer ce thème", lambda i=index: _remove(app, doc["observations"], i), color=FAINT, size=7).grid(
                row=1, column=0, sticky="w", padx=4, pady=(0, 4)
            )

    # ------------------------------------------------------------ right panel
    def get_rows():
        return documents.eatonnement_progress(doc)

    def get_spec():
        return documents.build_eatonnement(app.state)

    hooks["refresh"] = _side_panel(
        app,
        right,
        "eatonnement",
        get_rows,
        get_spec,
        [
            "Pas d'historique de l'entreprise : le lecteur veut votre analyse.",
            "Pas de jugement : « cela semble inefficace car… » plutôt que « c'est nul ».",
            "Chaque point d'étonnement doit faire émerger un risque ou un axe qualité.",
            "Le rapport peut être lu par votre tuteur : restez factuel et diplomate.",
        ],
    )

    statut = Card(right)
    statut.pack(fill="x", pady=(12, 0))
    sb = statut.body
    tk.Label(sb, text="Statut du document", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    var = tk.StringVar(value=doc["statut"])
    combo = widgets.combobox(sb, var, docdata.STATUTS, width=22)
    combo.pack(fill="x", pady=(5, 0))

    def set_statut(_e=None):
        doc["statut"] = var.get()
        app.mark_dirty()
        hooks["refresh"]()

    combo.bind("<<ComboboxSelected>>", set_statut)
    sc.finish()


def _set(app, target: dict, key: str, value):
    if target.get(key) == value:
        return
    target[key] = value
    app.mark_dirty()


def _remove(app, collection: list, index: int):
    if 0 <= index < len(collection) and len(collection) > 1:
        collection.pop(index)
        app.mark_dirty()
        app.render_page()


# --------------------------------------------------------------------------
# Note d'opportunité
# --------------------------------------------------------------------------


def build_opportunite(app, parent):
    doc = app.state["opportunite"]
    meta = app.state["meta"]
    sc = PageScaffold(
        app,
        parent,
        "Note d'opportunité",
        "Aider votre responsable à décider : le problème, ses enjeux, ses causes, les préconisations et votre recommandation.",
    )
    theme.button(sc.actions, "Générer le document", lambda: app.generate_document("opportunite"), kind="primary").pack(side="right", padx=(6, 0))
    theme.button(sc.actions, "Aperçu", lambda: app.preview_document("opportunite"), kind="secondary").pack(side="right", padx=4)

    _document_bar(app, sc.content, "opportunite")
    left, right = _two_cols(sc.content)
    hooks = {"refresh": lambda: None, "context": lambda: None}
    job = {"id": None}

    def schedule():
        if job["id"]:
            try:
                app.root.after_cancel(job["id"])
            except tk.TclError:
                pass
        job["id"] = app.root.after(300, lambda: (hooks["refresh"](), job.update(id=None)))

    def change(key, value):
        if doc.get(key) == value:
            return
        doc[key] = value
        app.mark_dirty()
        schedule()

    # ------------------------------------------------------------ en-tête
    body = _section(
        left,
        "A",
        "En-tête",
        "Une note interne s'adresse nommément à un responsable.",
    )
    _line(body, "Objet de la note", doc["objet"], lambda v: change("objet", v), "Note d'opportunité — le risque ou la problématique identifiée.")
    row = tk.Frame(body, bg=CARD)
    row.pack(fill="x")
    row.columnconfigure(0, weight=1)
    row.columnconfigure(1, weight=1)
    cell = tk.Frame(row, bg=CARD)
    cell.grid(row=0, column=0, sticky="ew", padx=(0, 8))
    _line(cell, "Destinataire", doc["destinataire"], lambda v: change("destinataire", v), "Nom et fonction du responsable (le N+1).")
    cell2 = tk.Frame(row, bg=CARD)
    cell2.grid(row=0, column=1, sticky="ew", padx=(8, 0))
    _line(cell2, "Émetteur (vous)", doc["emetteur"], lambda v: change("emetteur", v), "Votre nom et votre fonction.")
    _line(body, "Date", doc["date"], lambda v: change("date", v), "jj/mm/aaaa")

    # ------------------------------------------------------------ constat
    def add_cause():
        doc["causes"].append({"cause": ""})
        app.mark_dirty()
        app.render_page()

    risk_card = Card(left)
    risk_card.pack(fill="x", pady=(0, 12))
    rb = risk_card.body
    tk.Label(rb, text="Risque du diagnostic", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        rb,
        text="Reliez la note à un risque coté dans l'analyse : la criticité et la maîtrise seront reprises automatiquement.",
        font=font(8),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=600,
    ).pack(fill="x", pady=(1, 7))
    choices = {}
    values = ["Aucun risque lié"]
    priorities = model.priority_indices(app.state)
    ordered = [app.state["risks"][i] for i in priorities] + [
        r for r in app.state["risks"] if r["id"] not in {x["id"] for x in [app.state["risks"][i] for i in priorities]}
    ]
    for rank, risk in enumerate(ordered, 1):
        label = f"{risk.get('title', 'Risque')}  ·  criticité {model.risk_criticality(risk) or '—'}/25"
        values.append(f"n°{risk['id']} · {label}")
        choices[f"n°{risk['id']} · {label}"] = risk["id"]
    current = "Aucun risque lié"
    for label, rid in choices.items():
        if doc.get("risk_id") == rid:
            current = label
            break
    risk_var = tk.StringVar(value=current)
    combo = widgets.combobox(rb, risk_var, values, width=60)
    combo.pack(fill="x")

    def choose(_e=None):
        doc["risk_id"] = choices.get(risk_var.get())
        app.mark_dirty()
        hooks["context"]()
        hooks["refresh"]()

    combo.bind("<<ComboboxSelected>>", choose)

    actions = tk.Frame(rb, bg=CARD)
    actions.pack(fill="x", pady=(7, 0))

    def prefill():
        selected = doc.get("risk_id")
        context = model.document_context(app.state, "auto" if selected is None else selected)
        risk = context.get("risk") or {}
        if risk:
            doc["risk_id"] = risk.get("id")
            if not doc["objet"].strip().endswith("—") and "—" not in doc["objet"]:
                doc["objet"] = f"Note d'opportunité — {risk.get('title','Risque')}"
            doc["constat"] = (
                f"L'analyse des risques menée dans le cadre de mon diagnostic place "
                f"« {risk.get('title','ce risque')} » parmi les risques prioritaires : "
                f"fréquence {risk.get('frequency')}/5, gravité {risk.get('gravity')}/5, "
                f"soit une criticité de {risk.get('criticality')}/25 pour un niveau de maîtrise de "
                f"{risk.get('control')}/5. {context.get('nc_sentence','')}"
            ).strip()
            doc["priorite"] = (
                f"Ce risque doit être traité en priorité car il figure au rang n°{risk.get('rank')} "
                "des risques à traiter en premier. La priorité retenue combine une fréquence élevée, "
                "une gravité forte et une maîtrise insuffisante : laisser la situation en l'état "
                "reviendrait à accepter une perte potentielle majeure pour l'entreprise."
            )
            app.mark_dirty()
            app.render_page()
            app.toast("Champs pré-remplis à partir du diagnostic")

    theme.button(actions, "Pré-remplir depuis le diagnostic", prefill, kind="secondary", size=8).pack(side="left")

    body = _section(
        left,
        "1",
        "Constat et priorité",
        "Pourquoi agir ? Appuyez-vous sur des faits et des données du diagnostic, pas sur une impression.",
    )
    _field(
        body,
        "Le constat",
        doc["constat"],
        lambda v: change("constat", v),
        "Le problème, les faits, les chiffres : criticité, fréquence, non-qualité, incidents, réclamations…",
        height=5,
    )
    _field(
        body,
        "Pourquoi ce sujet est prioritaire",
        doc["priorite"],
        lambda v: change("priorite", v),
        "Ce qui le place devant les autres risques ou problématiques.",
        height=3,
    )

    # ------------------------------------------------------------ enjeux
    body = _section(
        left,
        "2",
        "Enjeux et conséquences",
        "La pyramide des impacts : parlez le langage du chef d'entreprise (business).",
    )
    for level in docdata.impact_levels():
        key = level if level in doc["enjeux"] else None
        if key is None:
            doc["enjeux"][level] = ""
            key = level
        _field(
            body,
            level,
            doc["enjeux"].get(level, ""),
            lambda v, lv=level: change_enjeu(app, doc, lv, v, schedule),
            "",
            height=2,
        )

    # ------------------------------------------------------------ causes
    body = _section(
        left,
        "3",
        "Causes principales",
        "Une préconisation pertinente répond à une cause identifiée. Appuyez-vous sur Ishikawa, les 5 pourquoi, un Pareto, des entretiens.",
        action=lambda head: theme.button(head, "+ Ajouter une cause", add_cause, kind="ghost", size=8).pack(side="right"),
    )
    for index, item in enumerate(doc["causes"]):
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=f"{index + 1}.", font=(theme.SEMI, 8), bg=CARD, fg=ORANGE_DARK, width=3, anchor="w").pack(side="left")
        var = tk.StringVar(value=item.get("cause", ""))
        entry = widgets.entry(row, textvariable=var, width=60, bg=SUBTLE)
        entry.pack(side="left", fill="x", expand=True, ipady=4)
        var.trace_add("write", lambda *_a, it=item, v=var: _set(app, it, "cause", v.get()))
        if len(doc["causes"]) > 1:
            theme.link_button(row, "×", lambda i=index: _remove(app, doc["causes"], i), color=FAINT).pack(side="right", padx=(6, 0))

    # ------------------------------------------------------------ inaction
    body = _section(
        left,
        "4",
        "Coût et conséquences de l'inaction",
        "Que se passe-t-il si l'entreprise ne fait rien ? Chiffrez ou estimez dès que possible.",
    )
    _field(
        body,
        "Conséquences de l'inaction",
        doc["inaction"],
        lambda v: change("inaction", v),
        "Humaines, commerciales, organisationnelles, juridiques, matérielles, d'image…",
        height=3,
    )
    _field(
        body,
        "Ordre de grandeur du coût",
        doc["inaction_cost"],
        lambda v: change("inaction_cost", v),
        "Par exemple « environ 3 000 € par an » ou « 3 emplois menacés ». Une estimation vaut mieux qu'un adjectif.",
        height=2,
    )

    # ------------------------------------------------------------ préconisations
    def add_preco():
        doc["preconisations"].append(docdata._empty_preconisation())
        app.mark_dirty()
        app.render_page()

    body = _section(
        left,
        "5",
        "Préconisations",
        "Plusieurs actions possibles, chacune reliée à une cause. À ce stade : des préconisations, pas encore un plan d'action.",
        action=lambda head: theme.button(head, "+ Ajouter une préconisation", add_preco, kind="ghost", size=8).pack(side="right"),
    )
    for index, item in enumerate(doc["preconisations"]):
        top = tk.Frame(body, bg=CARD)
        top.pack(fill="x", pady=(2, 0))
        tk.Label(top, text=f"Préconisation {index + 1}", font=(theme.SEMI, 8), bg=CARD, fg=ORANGE_DARK).pack(side="left")
        if len(doc["preconisations"]) > 1:
            theme.link_button(top, "Retirer", lambda i=index: _remove(app, doc["preconisations"], i), color=MUTED).pack(side="right")
        _field(
            body,
            "Action proposée",
            item["action"],
            lambda v, it=item: _set(app, it, "action", v),
            "Ce que l'entreprise pourrait faire, concrètement.",
            height=2,
        )
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x")
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)
        cell = tk.Frame(row, bg=CARD)
        cell.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        _field(cell, "Cause(s) traitée(s)", item["causes"], lambda v, it=item: _set(app, it, "causes", v), height=2)
        cell2 = tk.Frame(row, bg=CARD)
        cell2.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        _field(cell2, "Bénéfices attendus", item["benefices"], lambda v, it=item: _set(app, it, "benefices", v), height=2)
        row2 = tk.Frame(body, bg=CARD)
        row2.pack(fill="x")
        row2.columnconfigure(0, weight=1)
        row2.columnconfigure(1, weight=1)
        cell = tk.Frame(row2, bg=CARD)
        cell.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        _field(cell, "Contraintes / limites", item["contraintes"], lambda v, it=item: _set(app, it, "contraintes", v), height=2)
        cell2 = tk.Frame(row2, bg=CARD)
        cell2.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        _line(cell2, "Coût / délai estimatif", item["cout"], lambda v, it=item: _set(app, it, "cout", v), "Faible / court terme, à estimer…")
        if index < len(doc["preconisations"]) - 1:
            tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=9)

    # ------------------------------------------------------------ recommandation
    body = _section(
        left,
        "6",
        "Recommandation",
        "Votre conseil argumenté, au regard des causes, de l'efficacité, du coût et de la faisabilité.",
    )
    _field(
        body,
        "Ce que vous recommandez",
        doc["recommandation"],
        lambda v: change("recommandation", v),
        "Quelle(s) préconisation(s) retenir, et pourquoi. Préconiser ne signifie pas décider.",
        height=4,
    )

    # ------------------------------------------------------------ arbitrage
    body = _section(
        left,
        "7",
        "Demande d'arbitrage",
        "Ce que vous attendez de votre responsable : GO, à modifier ou pas de suite.",
    )
    _field(
        body,
        "Votre demande",
        doc["arbitrage_note"],
        lambda v: change("arbitrage_note", v),
        "Terminez par une demande claire, qui ouvre sur le futur cahier des charges.",
        height=3,
    )
    row = tk.Frame(body, bg=CARD)
    row.pack(fill="x", pady=(6, 0))
    tk.Label(row, text="Décision du responsable", font=(theme.SEMI, 8), bg=CARD, fg=MUTED).pack(side="left")
    arv = tk.StringVar(value=doc.get("arbitrage", docdata.ARBITRAGES[0]))
    acombo = widgets.combobox(row, arv, docdata.ARBITRAGES, width=26)
    acombo.pack(side="left", padx=8)

    def set_arbitrage(_e=None):
        doc["arbitrage"] = arv.get()
        app.mark_dirty()
        hooks["refresh"]()

    acombo.bind("<<ComboboxSelected>>", set_arbitrage)

    # ------------------------------------------------------------ right panel
    context_holder = tk.Frame(right, bg=PAGE)
    context_holder.pack(fill="x", pady=(0, 12))

    def render_context():
        for child in context_holder.winfo_children():
            child.destroy()
        selected = doc.get("risk_id")
        context = model.document_context(app.state, "auto" if selected is None else selected)
        risk = context.get("risk")
        card = Card(context_holder)
        card.pack(fill="x")
        cb = card.body
        tk.Label(cb, text="Repères du diagnostic", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
        if not risk:
            tk.Label(
                cb,
                text="Choisissez un risque dans la liste pour reprendre automatiquement sa criticité et sa maîtrise.",
                font=font(8),
                bg=CARD,
                fg=MUTED,
                anchor="w",
                justify="left",
                wraplength=266,
            ).pack(fill="x", pady=(4, 0))
            return
        for label, value, color in [
            ("Risque", risk.get("title", ""), TEXT),
            ("Criticité", f"{risk.get('criticality')} / 25", RED if (risk.get("criticality") or 0) >= 15 else AMBER),
            ("Maîtrise", f"{risk.get('control')} / 5", TEXT),
            ("Fréquence × gravité", f"{risk.get('frequency')} × {risk.get('gravity')}", TEXT),
            ("Non-conformités", context.get("nc_summary") or "—", TEXT),
        ]:
            row = tk.Frame(cb, bg=CARD)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=label, font=font(8), bg=CARD, fg=MUTED, anchor="w").pack(side="left")
            tk.Label(row, text=str(value), font=(theme.SEMI, 8), bg=CARD, fg=color, anchor="e", justify="right", wraplength=210).pack(side="right")
        theme.link_button(cb, "Ouvrir l'analyse des risques →", lambda: app.open_risk(risk.get("id")), color=ORANGE_DARK).pack(anchor="w", pady=(7, 0))

    hooks["context"] = render_context
    render_context()

    def get_rows():
        return documents.opportunite_progress(doc)

    def get_spec():
        return documents.build_opportunite(app.state, model.document_context(app.state, doc.get("risk_id")))

    hooks["refresh"] = _side_panel(
        app,
        right,
        "opportunite",
        get_rows,
        get_spec,
        [
            "Ne justifiez pas le projet par un intérêt personnel : parlez de l'intérêt de l'entreprise.",
            "Écrivez pour votre direction ou votre responsable qualité : utilisez « vous » et « nous ».",
            "Une note sans chiffre, même estimé, manque de force.",
            "Une préconisation répond à une cause ; le plan d'action viendra après validation.",
        ],
    )

    statut = Card(right)
    statut.pack(fill="x", pady=(12, 0))
    sb = statut.body
    tk.Label(sb, text="Statut du document", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    svar = tk.StringVar(value=doc["statut"])
    scombo = widgets.combobox(sb, svar, docdata.STATUTS, width=22)
    scombo.pack(fill="x", pady=(5, 0))

    def set_statut(_e=None):
        doc["statut"] = svar.get()
        app.mark_dirty()
        hooks["refresh"]()

    scombo.bind("<<ComboboxSelected>>", set_statut)
    sc.finish()


def change_enjeu(app, doc, level, value, schedule):
    if doc["enjeux"].get(level) == value:
        return
    doc["enjeux"][level] = value
    app.mark_dirty()
    schedule()


# --------------------------------------------------------------------------
# preview + result windows
# --------------------------------------------------------------------------


def open_preview(app, spec: dict):
    win = tk.Toplevel(app.root)
    win.title(f"Aperçu — {spec['title']}")
    win.configure(bg=PAGE)
    win.transient(app.root)
    app._center(win, 900, 840)

    header = tk.Frame(win, bg=PAGE)
    header.pack(fill="x", padx=20, pady=(14, 8))
    left = tk.Frame(header, bg=PAGE)
    left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text=f"Aperçu — {spec['title']}", font=(theme.SEMI, 14), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        left,
        text="La mise en forme finale s'ouvre dans Word. Cette page montre le contenu tel qu'il sera enregistré.",
        font=font(8),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=560,
    ).pack(fill="x", pady=(2, 0))
    theme.button(header, "Générer le document", lambda: app.generate_document(spec["kind"]), kind="primary", size=9).pack(side="right", padx=(8, 0))
    theme.button(header, "Fermer", win.destroy, kind="secondary", size=9).pack(side="right")

    frame = tk.Frame(win, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    frame.pack(fill="both", expand=True, padx=20, pady=(0, 16))
    text = tk.Text(
        frame,
        wrap="word",
        bg=CARD,
        fg=TEXT,
        bd=0,
        relief="flat",
        padx=34,
        pady=24,
        font=font(10),
        spacing1=1,
        spacing3=4,
        cursor="arrow",
    )
    scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview, style="App.Vertical.TScrollbar")
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(side="left", fill="both", expand=True)
    text.tag_configure("kicker", font=(theme.SEMI, 8), foreground=ORANGE_DARK, spacing3=2)
    text.tag_configure("title", font=(theme.SEMI, 20), foreground="#14263D", spacing3=2)
    text.tag_configure("subtitle", font=font(10), foreground=MUTED, spacing3=10)
    text.tag_configure("meta", font=font(9), foreground=MUTED, spacing3=2)
    text.tag_configure("h1", font=(theme.SEMI, 12), foreground="#14263D", spacing1=14, spacing3=4)
    text.tag_configure("h2", font=(theme.SEMI, 10), foreground=TEXT, spacing1=9, spacing3=2)
    text.tag_configure("p", font=font(10), spacing3=5, lmargin1=0, lmargin2=0)
    text.tag_configure("p_muted", font=font(10), foreground=FAINT, spacing3=5)
    text.tag_configure("bullet", font=font(10), lmargin1=18, lmargin2=18, spacing3=3)
    text.tag_configure("thead", font=(theme.SEMI, 8), foreground="#ffffff", background="#14263D", spacing1=4, spacing3=4, lmargin1=6)
    text.tag_configure("row", font=font(8), foreground=TEXT, background="#F8FAFC", spacing3=2, lmargin1=6)

    text.insert("end", spec["kicker"].upper() + "\n", "kicker")
    text.insert("end", spec["title"] + "\n", "title")
    text.insert("end", spec["subtitle"] + "\n", "subtitle")
    for label, value in spec["meta"]:
        text.insert("end", f"{label} : {value}\n", "meta")
    text.insert("end", "\n")
    for block in spec["blocks"]:
        kind = block.get("type")
        if kind == "h":
            text.insert("end", block.get("text", "") + "\n", "h2" if block.get("level") == 2 else "h1")
        elif kind == "p":
            text.insert("end", block.get("text", "") + "\n", "p_muted" if block.get("muted") else "p")
        elif kind == "bullets":
            for item in block.get("items", []):
                text.insert("end", "•  " + item + "\n", "bullet")
            text.insert("end", "\n")
        elif kind == "table":
            text.insert("end", "  |  ".join(block.get("columns", [])) + "\n", "thead")
            for row in block.get("rows", []):
                text.insert("end", "  |  ".join(str(c or "—") for c in row) + "\n", "row")
            text.insert("end", "\n")
    text.insert("end", "\n" + spec["footer"] + "\n", "meta")
    text.configure(state="disabled")
    win.bind("<Escape>", lambda _e: win.destroy())
    return win


def show_generated(app, spec: dict, paths: dict):
    win = app._modal("Document généré", 600, 400)
    body = tk.Frame(win, bg=PAGE)
    body.pack(fill="both", expand=True, padx=24, pady=20)
    top = tk.Frame(body, bg=PAGE)
    top.pack(fill="x")
    widgets.icon_tile(top, "check", 38, GREEN, "#E7F7F0").pack(side="left", padx=(0, 10))
    titles = tk.Frame(top, bg=PAGE)
    titles.pack(side="left", fill="x", expand=True)
    tk.Label(titles, text="Votre document est prêt", font=(theme.SEMI, 15), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        titles,
        text=f"{spec['title']} · {spec['entreprise']}",
        font=font(9),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=430,
    ).pack(fill="x", pady=(2, 0))
    tk.Label(
        body,
        text="Le fichier Word est modifiable et la version imprimable permet de faire un PDF (Imprimer → Enregistrer au format PDF).",
        font=font(9),
        bg=PAGE,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=500,
    ).pack(fill="x", pady=(10, 10))

    files = Card(body)
    files.pack(fill="x")
    fb = files.body
    for label, path, icon in [
        ("Document Word", paths["docx"], "document"),
        ("Version imprimable", paths["html"], "external"),
    ]:
        row = tk.Frame(fb, bg=CARD)
        row.pack(fill="x", pady=3)
        widgets.icon_canvas(row, icon, 14, ORANGE_DARK, CARD).pack(side="left", padx=(0, 7))
        info = tk.Frame(row, bg=CARD)
        info.pack(side="left", fill="x", expand=True)
        tk.Label(info, text=label, font=(theme.SEMI, 8), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(info, text=os.path.basename(path), font=font(7), bg=CARD, fg=FAINT, anchor="w").pack(fill="x")

    buttons = tk.Frame(body, bg=PAGE)
    buttons.pack(fill="x", pady=(14, 0))

    def open_docx():
        try:
            runtime_paths.open_path(paths["docx"])
        except Exception:
            app.toast("Word n'a pas pu être ouvert")

    def open_html():
        try:
            runtime_paths.open_path(paths["html"])
        except Exception:
            app.toast("Le navigateur n'a pas pu être ouvert")

    def open_folder():
        try:
            runtime_paths.open_path(os.path.dirname(paths["docx"]))
        except Exception:
            pass

    theme.button(buttons, "Fermer", win.destroy, kind="ghost").pack(side="right")
    theme.button(buttons, "Ouvrir le dossier", open_folder, kind="secondary").pack(side="right", padx=6)
    theme.button(buttons, "Version imprimable", open_html, kind="secondary").pack(side="right", padx=6)
    theme.button(buttons, "Ouvrir dans Word", open_docx, kind="primary").pack(side="right")
    win.bind("<Escape>", lambda _e: win.destroy())
    return win
