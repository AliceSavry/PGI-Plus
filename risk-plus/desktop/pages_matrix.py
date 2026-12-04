"""Criticality matrix (frequency × global gravity)."""

from __future__ import annotations

import tkinter as tk

import model
import theme
import widgets
from theme import (
    BORDER,
    CARD,
    FAINT,
    MUTED,
    ORANGE,
    PAGE,
    SUBTLE,
    TEXT,
    font,
)
from widgets import Card, PageScaffold


def build_matrix(app, parent):
    metrics = model.compute_metrics(app.state)
    sc = PageScaffold(
        app,
        parent,
        "Matrice de criticité",
        "Chaque risque est situé selon sa fréquence (F) et sa gravité globale (G). Criticité = F × G.",
    )
    theme.button(sc.actions, "Exporter", app.export_report, kind="secondary").pack(side="right", padx=4)

    body = sc.content
    columns = tk.Frame(body, bg=PAGE)
    columns.pack(fill="x")
    columns.columnconfigure(0, weight=2)
    columns.columnconfigure(1, weight=1, minsize=350)

    left = Card(columns)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    lb = left.body
    header = tk.Frame(lb, bg=CARD)
    header.pack(fill="x")
    tk.Label(header, text="Matrice 5 × 5", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
    tk.Label(header, text="Survolez une case pour lire les risques qu’elle contient.", font=font(8), bg=CARD, fg=FAINT).pack(
        side="left", padx=(10, 0)
    )
    all_var = tk.BooleanVar(value=app.matrix_all)
    widgets.check_row(
        header,
        "Tous les risques cotés",
        all_var,
        command=lambda: _toggle_all(app, all_var),
        bg=CARD,
        fg=MUTED,
        size=8,
    ).pack(side="right")

    canvas = tk.Canvas(lb, width=660, height=470, bg=CARD, highlightthickness=0, cursor="hand2")
    canvas.pack(fill="x", pady=(8, 0))

    detail = tk.Label(
        lb,
        text="Survolez une case pour lire sa cotation.",
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        anchor="w",
        padx=10,
        pady=7,
        justify="left",
        wraplength=660,
    )
    detail.pack(fill="x", pady=(8, 0))

    state = {"chips": [], "cells": [], "geo": None}
    app._matrix_detail = detail
    app._matrix_canvas = canvas

    def redraw(width=None, height=None):
        width = max(520, int(width or canvas.winfo_width() or 660))
        height = int(height or canvas.winfo_height() or 470)
        chips, cells, geo = _draw_matrix(app, canvas, width, height)
        state["chips"] = chips
        state["cells"] = cells
        state["geo"] = geo
        detail.configure(wraplength=max(360, width - 20))

    def clamp_detail():
        detail.configure(text="Survolez une case pour lire sa cotation.", fg=MUTED)

    def on_motion(event):
        geo = state["geo"]
        if not geo:
            return
        for x1, y1, x2, y2, rid in state["chips"]:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                risk = next((r for r in app.state["risks"] if r["id"] == rid), None)
                if risk is not None:
                    detail.configure(text=_risk_line(app, risk), fg=TEXT)
                return
        for x1, y1, x2, y2, key in state["cells"]:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                freq, grav, items = key
                level = model.risk_level(freq * grav)
                if not items:
                    detail.configure(
                        text=f"Fréquence {freq} × Gravité {grav} = criticité {freq * grav} / 25  ·  {level['label']}  ·  aucun risque placé ici.",
                        fg=MUTED,
                    )
                else:
                    names = " ; ".join(widgets.truncate(r.get("title", ""), 46) for _idx, r in items[:4])
                    extra = f" (+{len(items) - 4} autre(s))" if len(items) > 4 else ""
                    detail.configure(
                        text=f"Fréquence {freq} × Gravité {grav} = criticité {freq * grav} / 25  ·  {level['label']}  —  {names}{extra}",
                        fg=TEXT,
                    )
                return
        clamp_detail()

    def on_click(event):
        for x1, y1, x2, y2, rid in state["chips"]:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                app.open_risk(rid)
                return
        for x1, y1, x2, y2, key in state["cells"]:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                items = key[2]
                if items:
                    app.open_risk(items[0][1]["id"])
                return

    canvas.bind("<Configure>", lambda e: redraw(e.width, e.height))
    canvas.bind("<Motion>", on_motion)
    canvas.bind("<Leave>", lambda e: clamp_detail())
    canvas.bind("<Button-1>", on_click)
    redraw(660, 470)

    right = Card(columns)
    right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
    rb = right.body
    tk.Label(rb, text="Échelle de criticité", font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(
        rb,
        text="Barème du classeur d’origine, criticité F × G sur 25",
        font=font(8),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=340,
    ).pack(fill="x", pady=(1, 8))

    headings = tk.Frame(rb, bg=CARD)
    headings.pack(fill="x", pady=(0, 3))
    tk.Label(headings, text="Niveau", font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="w").pack(side="left", padx=(34, 0))
    tk.Label(headings, text="F × G", font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="e").pack(side="right", padx=(0, 2))

    for label, low, high in [
        ("Critique", 25, 25),
        ("Majeur", 15, 20),
        ("Important", 8, 12),
        ("Faible", 3, 6),
        ("Mineur", 1, 2),
    ]:
        level = model.risk_level(low)
        row = tk.Frame(rb, bg=CARD)
        row.pack(fill="x", pady=2)
        swatch = tk.Frame(row, bg=level["bar"], width=26, height=20, highlightthickness=0)
        swatch.pack(side="left", padx=(0, 8))
        swatch.pack_propagate(False)
        tk.Label(row, text=label, font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(side="left")
        tk.Label(
            row,
            text=f"{low}" if low == high else f"{low} – {high}",
            font=font(9),
            bg=CARD,
            fg=MUTED,
            anchor="e",
        ).pack(side="right", padx=(0, 2))

    tk.Frame(rb, bg=BORDER, height=1).pack(fill="x", pady=(12, 10))
    tk.Label(rb, text="Position des risques", font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    scope_text = "Les 12 risques prioritaires" if not app.matrix_all else "Tous les risques cotés"
    tk.Label(
        rb,
        text=f"{scope_text} apparaissent dans les cases. Cliquez sur une pastille pour ouvrir la fiche du risque.",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=330,
    ).pack(fill="x", pady=(2, 8))
    tk.Label(
        rb,
        text=f"{len(metrics['priority_indices'])} risque(s) prioritaire(s) · {metrics['risks_total']} au registre",
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        padx=9,
        pady=6,
        anchor="w",
    ).pack(fill="x")
    tk.Label(
        rb,
        text="Un risque change de rang R01…R12 quand le classement évolue : le rang n’est pas un identifiant du registre.",
        font=font(7),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=330,
    ).pack(fill="x", pady=(8, 0))
    sc.finish()


def _toggle_all(app, var):
    app.matrix_all = var.get()
    app.reload_current()


def _risk_line(app, risk):
    rank = model.risk_rank(app.state, risk["id"])
    ref = f"{model.risk_ref(rank)} · " if rank else ""
    gravity = model.risk_gravity(risk)
    crit = model.risk_criticality(risk)
    return (
        f"{ref}{risk.get('title', '(sans titre)')}  ·  {risk.get('category', '')}  ·  "
        f"F {risk.get('frequency')} × G {gravity if gravity is not None else '—'} = C {crit if crit is not None else '—'}"
    )


def _draw_matrix(app, canvas, width, height):
    canvas.delete("all")
    left, top, right, bottom = 78, 34, 18, 62
    cw = max(70, (width - left - right) / 5)
    ch = max(58, (height - top - bottom) / 5)
    canvas.create_text(left + (width - left - right) / 2, 14, text="Gravité globale (G) →", font=(theme.SEMI, 8), fill=MUTED)
    canvas.create_text(left + 2, 14, text="Fréquence (F) ↓", font=(theme.SEMI, 8), fill=MUTED, anchor="w")

    for row in range(5):
        freq = 5 - row
        for col in range(5):
            grav = col + 1
            c = freq * grav
            level = model.risk_level(c)
            x1 = left + col * cw
            y1 = top + row * ch
            x2 = x1 + cw
            y2 = y1 + ch
            canvas.create_rectangle(x1, y1, x2, y2, fill=level["bg"], outline="#ffffff", width=2)
            canvas.create_text(x1 + 7, y1 + 7, text=str(c), font=(theme.SEMI, 8), fill=level["fg"], anchor="nw")
            canvas.create_text(x1 + cw / 2, y2 - 12, text=level["label"], font=font(7), fill=level["fg"])

    for col in range(5):
        x = left + col * cw + cw / 2
        canvas.create_text(x, top + 5 * ch + 16, text=str(col + 1), font=(theme.SEMI, 9), fill=TEXT)
    for row in range(5):
        y = top + row * ch + ch / 2
        canvas.create_text(left - 20, y, text=str(5 - row), font=(theme.SEMI, 9), fill=TEXT)
    canvas.create_text(left + (width - left - right) / 2, height - 18, text="Gravité globale", font=font(7), fill=FAINT)

    if app.matrix_all:
        indices = [i for i, r in enumerate(app.state["risks"]) if model.risk_criticality(r) is not None]
    else:
        indices = model.priority_indices(app.state)
    # 'Matrice de criticité'!A4:A15: R01..R12 are the rank slots of
    # 'Risques Prioritaires'!A8:A19, not registry ids.
    rank_of = {idx: rank for rank, idx in enumerate(model.priority_indices(app.state), 1)}
    buckets = {}
    for idx in indices:
        r = app.state["risks"][idx]
        f = r.get("frequency")
        g = model.risk_gravity(r)
        if f is None or g is None:
            continue
        buckets.setdefault((int(f), int(g)), []).append((idx, r))

    chip_boxes = []
    cell_boxes = []
    for row in range(5):
        freq = 5 - row
        for col in range(5):
            grav = col + 1
            items = buckets.get((freq, grav), [])
            x1 = left + col * cw
            y1 = top + row * ch
            x2 = x1 + cw
            y2 = y1 + ch
            cell_boxes.append((x1, y1, x2, y2, (freq, grav, items)))
            if not items:
                continue
            # One compact pill fits in a 74 px cell; the hover line carries the
            # full titles, the way the sheet's TEXTJOIN cell lists the ranks.
            chip_w = min(cw - 18, 108)
            chip_h = max(18, min(22, ch - 38))
            cx1 = x1 + 8
            cy1 = y1 + 22
            cy2 = cy1 + chip_h
            idx, risk = items[0]
            rank = rank_of.get(idx)
            label = model.risk_ref(rank) if rank else widgets.truncate(risk.get("title", ""), 9)
            level = model.risk_level(model.risk_criticality(risk))
            canvas.create_rectangle(cx1, cy1, cx1 + chip_w, cy2, fill=level["bar"], outline="", width=0)
            canvas.create_text(cx1 + chip_w / 2, (cy1 + cy2) / 2, text=label, font=(theme.SEMI, 8), fill="#ffffff")
            chip_boxes.append((cx1, cy1, cx1 + chip_w, cy2, risk["id"]))
            if len(items) > 1:
                canvas.create_text(
                    cx1 + chip_w + 8,
                    (cy1 + cy2) / 2,
                    text=f"+{len(items) - 1}",
                    font=(theme.SEMI, 7),
                    fill=level["fg"],
                    anchor="w",
                )
    return chip_boxes, cell_boxes, (left, top, cw, ch)
