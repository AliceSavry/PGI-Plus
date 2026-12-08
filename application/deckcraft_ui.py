# -*- coding: utf-8 -*-
"""Interface du studio Deckcraft, greffée sur la classe principale.

Présentations, dispositions, thèmes, transitions, diaporama plein écran,
mode présentateur, export PDF et PowerPoint. L'habillage suit le studio
Deckcraft de l'équipe ArtCraft : ruban, volet de miniatures, zone de notes,
barre d'état et accent orange. Le module reste séparé pour ne pas alourdir
`ui.py` ; `install` attache les méthodes à la classe au moment de l'import.
"""
from __future__ import annotations

import os
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

import craft_brand as cb
import deckcraft as dc
import doc_design as dd

UI = None

DC_ORANGE = "#F26B1D"
DC_ORANGE_DARK = "#C9540E"
DC_ORANGE_SOFT = "#FFF1E8"
DC_INK = "#22252B"
DC_TEXT = "#33373F"
DC_MUTED = "#7A808C"
DC_BORDER = "#DBDEE4"
DC_CHROME = "#F4F5F7"
DC_RIBBON = "#FFFFFF"
DC_CANVAS = "#E7E9EE"
DC_SOFT = "#F3F5F8"

RIBBON_TABS = ("Fichier", "Accueil", "Insertion", "Dessin", "Conception",
               "Transitions", "Animations", "Diaporama", "Révision",
               "Affichage")


def _f(size=9, bold=False, italic=False):
    return UI._font(size, bold, italic) if UI else ("Segoe UI", size,
                                                   "bold" if bold else "normal")


def _elide(value, limit=30):
    value = str(value or "")
    return value if len(value) <= limit else value[:max(1, limit - 1)] + "…"


def install(cls, module):
    global UI
    UI = module
    for name, value in list(globals().items()):
        if name.startswith("_dc_") or name in ("build_deckcraft",
                                                "deckcraft_shortcut_save"):
            setattr(cls, name, value)
    return cls


# ---------------------------------------------------------------------------
# état
# ---------------------------------------------------------------------------
def _dc_init(self):
    state = self.__dict__.setdefault("_dc_state", {})
    state.setdefault("deck_id", "")
    state.setdefault("slide", 0)
    state.setdefault("dirty", False)
    state.setdefault("search", "")
    state.setdefault("_after", None)
    state.setdefault("ribbon", "Accueil")
    state.setdefault("view", "normal")
    state.setdefault("lib", True)
    state.setdefault("props", None)
    state.setdefault("notes", True)
    decks = dc.all_decks(self.dossier)
    current = self.params.get("deck_id") if isinstance(self.params, dict) else ""
    if current and dc.get(self.dossier, current):
        state["deck_id"] = current
    elif not state.get("deck_id") or not dc.get(self.dossier, state["deck_id"]):
        state["deck_id"] = decks[0]["id"] if decks else ""
    return state


def _dc_state_for(self):
    return self.__dict__.setdefault("_dc_state", {"deck_id": "", "slide": 0})


def _dc_deck(self):
    state = _dc_state_for(self)
    if not state.get("deck_id"):
        return None
    return dc.get(self.dossier, state.get("deck_id"))


def _dc_slide(self, deck=None):
    deck = deck if deck is not None else _dc_deck(self)
    if not deck or not deck.get("slides"):
        return None
    state = _dc_state_for(self)
    index = max(0, min(int(state.get("slide") or 0), len(deck["slides"]) - 1))
    state["slide"] = index
    return deck["slides"][index]


def _dc_company(self):
    return ((self.dossier.settings.get("company") or {}).get("name") or "")


# ---------------------------------------------------------------------------
# écran
# ---------------------------------------------------------------------------
def build_deckcraft(self):
    state = _dc_init(self)
    deck = _dc_deck(self)
    _dc_style(self)
    outer = tk.Frame(self.content, bg=DC_CHROME)
    outer.pack(fill="both", expand=True)
    self.dc_outer = outer

    bar, right, accent = cb.brand_strip(
        outer, "deckcraft", "DeckCraft",
        "Présentations et diaporamas — thèmes, dispositions, transitions, "
        "diaporama et export PowerPoint",
        _f, bg=DC_RIBBON, border=DC_BORDER)
    bar.configure(highlightbackground=DC_BORDER, highlightthickness=1)
    bar.pack(fill="x")
    ttk.Button(right, text="Modèles", style="Ghost.TButton",
               command=self._dc_pick_template).pack(side="left", padx=3, pady=6)
    ttk.Button(right, text="Exporter PDF", style="Ghost.TButton",
               command=self._dc_export_pdf).pack(side="left", padx=3, pady=6)
    ttk.Button(right, text="Diaporama", style="DeckAccent.TButton",
               command=lambda: self._dc_present(False)).pack(side="left",
                                                              padx=(3, 4),
                                                              pady=6)

    ribbon = tk.Frame(outer, bg=DC_RIBBON, highlightbackground=DC_BORDER,
                      highlightthickness=1)
    ribbon.pack(fill="x")
    self.dc_ribbon = ribbon
    tabs = tk.Frame(ribbon, bg=DC_RIBBON, height=31)
    tabs.pack(fill="x", padx=(6, 2))
    self.dc_ribbon_tabs = tabs
    holder = tk.Frame(ribbon, bg=DC_RIBBON, height=84)
    holder.pack(fill="x")
    self.dc_ribbon_body = tk.Frame(holder, bg=DC_RIBBON)
    self.dc_ribbon_body.pack(fill="both", expand=True, padx=4, pady=(0, 2))
    _dc_ribbon_tabs(self)
    _dc_ribbon_body(self)

    status = tk.Frame(outer, bg=DC_RIBBON, height=24,
                      highlightbackground=DC_BORDER, highlightthickness=1)
    status.pack(fill="x", side="bottom")
    status.pack_propagate(False)
    self.dc_status = status
    _dc_status_bar(self)

    body = tk.Frame(outer, bg=DC_CHROME)
    body.pack(fill="both", expand=True)
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(1, weight=1)
    library = tk.Frame(body, bg=DC_RIBBON, width=224,
                       highlightbackground=DC_BORDER, highlightthickness=1)
    library.grid(row=0, column=0, sticky="nsw")
    library.grid_propagate(False)
    library.pack_propagate(False)
    editor = tk.Frame(body, bg=DC_CHROME)
    editor.grid(row=0, column=1, sticky="nsew")
    props = tk.Frame(body, bg=DC_RIBBON, width=290,
                     highlightbackground=DC_BORDER, highlightthickness=1)
    props.grid(row=0, column=2, sticky="nse")
    props.grid_propagate(False)
    props.pack_propagate(False)
    self.dc_library = library
    self.dc_editor = editor
    self.dc_props = props
    self.dc_body = body
    _dc_build_library(self, library)
    _dc_build_editor(self, editor, deck)
    _dc_build_props(self, props, deck)
    _dc_load_slide(self, deck)
    body.bind("<Configure>", lambda e: _dc_apply_layout(self, e.width), add="+")
    self.root.after(80, lambda: _dc_apply_layout(self))
    self.root.after(120, lambda: self._dc_draw_preview())


def _dc_style(self):
    """Boutons accent à la couleur de Deckcraft, sans toucher au reste."""
    try:
        st = ttk.Style(self.root)
        st.configure("DeckAccent.TButton", background=DC_ORANGE,
                     foreground="#FFFFFF", font=_f(9, True), padding=(10, 4),
                     borderwidth=0, focusthickness=0)
        st.map("DeckAccent.TButton",
               background=[("active", DC_ORANGE_DARK),
                           ("pressed", DC_ORANGE_DARK),
                           ("disabled", "#EFC3AC")],
               foreground=[("disabled", "#FFFFFF")])
    except Exception:
        pass


def _dc_apply_layout(self, width=None):
    body = getattr(self, "dc_body", None)
    if body is None:
        return
    try:
        if not body.winfo_exists():
            return
        if width is None:
            width = body.winfo_width()
    except tk.TclError:
        return
    state = _dc_state_for(self)
    show_lib = state.get("lib")
    if show_lib is None:
        show_lib = width >= 1040
    if show_lib and not self.dc_library.winfo_ismapped():
        self.dc_library.grid()
    elif not show_lib:
        self.dc_library.grid_remove()
    show_props = state.get("props")
    if show_props is None:
        show_props = width >= 920
    if show_props and not self.dc_props.winfo_ismapped():
        self.dc_props.grid()
    elif not show_props:
        self.dc_props.grid_remove()


# ---------------------------------------------------------------------------
# ruban
# ---------------------------------------------------------------------------
def _dc_ribbon_tabs(self):
    holder = getattr(self, "dc_ribbon_tabs", None)
    if holder is None:
        return
    UI.clear(holder)
    active = _dc_state_for(self).get("ribbon") or "Accueil"
    for label in RIBBON_TABS:
        box = tk.Frame(holder, bg=DC_RIBBON)
        box.pack(side="left")
        if label == "Fichier":
            bg = DC_ORANGE if active == label else DC_SOFT
            fg = "#FFFFFF" if active == label else DC_ORANGE_DARK
            lbl = tk.Label(box, text=label, bg=bg, fg=fg, font=_f(8, True),
                           padx=12, pady=5, cursor="hand2")
            lbl.pack(fill="both", expand=True, pady=(1, 2))
        else:
            lbl = tk.Label(box, text=label, bg=DC_RIBBON,
                           fg=DC_ORANGE_DARK if active == label else DC_TEXT,
                           font=_f(9, active == label), padx=10, pady=5,
                           cursor="hand2")
            lbl.pack()
            if active == label:
                tk.Frame(box, bg=DC_ORANGE, height=2).pack(fill="x", side="bottom")
            else:
                tk.Frame(box, bg=DC_RIBBON, height=2).pack(fill="x", side="bottom")
        lbl.bind("<Button-1>", lambda e, name=label: self._dc_set_ribbon(name))


def _dc_set_ribbon(self, name):
    _dc_state_for(self)["ribbon"] = name
    if name == "Fichier":
        _dc_backstage(self)
        _dc_state_for(self)["ribbon"] = "Accueil"
        return
    _dc_ribbon_tabs(self)
    _dc_ribbon_body(self)


def _dc_group(self, parent, label, builder, width=None):
    outer = tk.Frame(parent, bg=DC_RIBBON)
    outer.pack(side="left", fill="y", padx=(0, 2))
    line = tk.Frame(outer, bg=DC_BORDER, width=1)
    line.pack(side="left", fill="y", padx=(0, 6), pady=4)
    box = tk.Frame(outer, bg=DC_RIBBON)
    box.pack(side="left", fill="y")
    if width:
        box.configure(width=width)
        box.pack_propagate(False)
    row = tk.Frame(box, bg=DC_RIBBON)
    row.pack(fill="x", expand=True)
    builder(row)
    tk.Label(box, text=label, bg=DC_RIBBON, fg="#9AA0AA", font=_f(6)).pack(
        anchor="w", pady=(0, 1))


def _dc_big(self, parent, glyph, label, command, tip="", width=62):
    box = tk.Frame(parent, bg=DC_RIBBON, cursor="hand2")
    box.pack(side="left", padx=2, pady=2)
    icon = tk.Canvas(box, width=30, height=30, bg=DC_RIBBON,
                     highlightthickness=0, bd=0)
    icon.pack()
    _dc_glyph(icon, glyph, 15, 15, 15, DC_ORANGE)
    tk.Label(box, text=label, bg=DC_RIBBON, fg=DC_TEXT, font=_f(7),
             wraplength=width - 6, justify="center", cursor="hand2").pack()
    for widget in (box, icon) + tuple(box.winfo_children()):
        widget.bind("<Button-1>", lambda e, cmd=command: cmd())
        widget.bind("<Enter>", lambda e, b=box: _dc_hover(b, True), add="+")
        widget.bind("<Leave>", lambda e, b=box: _dc_hover(b, False), add="+")
    if tip:
        UI.tooltip(box, tip)
    return box


def _dc_small(self, parent, text, command, tip="", width=4, active=False,
              bold=False):
    bg = DC_ORANGE_SOFT if active else DC_RIBBON
    label = tk.Label(parent, text=text, bg=bg, fg=DC_ORANGE_DARK if active else DC_TEXT,
                     font=_f(9, bold), padx=5, pady=3, cursor="hand2",
                     width=width, anchor="center")
    label.pack(side="left", padx=1, pady=2)
    label.bind("<Button-1>", lambda e, cmd=command: cmd())
    label.bind("<Enter>", lambda e: _dc_hover_label(label, True), add="+")
    label.bind("<Leave>", lambda e: _dc_hover_label(label, active), add="+")
    if tip:
        UI.tooltip(label, tip)
    return label


def _dc_hover(widget, on):
    try:
        widget.configure(bg=DC_ORANGE_SOFT if on else DC_RIBBON)
        for child in widget.winfo_children():
            child.configure(bg=DC_ORANGE_SOFT if on else DC_RIBBON)
    except tk.TclError:
        pass


def _dc_hover_label(widget, active):
    try:
        widget.configure(bg=DC_ORANGE_SOFT if active else DC_RIBBON)
    except tk.TclError:
        pass


def _dc_glyph(canvas, name, cx, cy, size, color):
    """Petites icônes de ruban dessinées en code (aucune police d'icônes)."""
    s = size / 2.0
    name = str(name or "")
    c = canvas
    if name == "new":
        c.create_rectangle(cx - s * 0.7, cy - s, cx + s * 0.7, cy + s,
                           fill="#FFFFFF", outline=color, width=1.5)
        c.create_line(cx, cy - s * 0.45, cx, cy + s * 0.45, fill=color, width=1.6)
        c.create_line(cx - s * 0.45, cy, cx + s * 0.45, cy, fill=color, width=1.6)
    elif name == "layout":
        c.create_rectangle(cx - s, cy - s * 0.7, cx + s, cy + s * 0.7,
                           outline=color, width=1.4)
        c.create_line(cx - s, cy - s * 0.15, cx + s, cy - s * 0.15,
                      fill=color, width=1.3)
        c.create_rectangle(cx - s * 0.7, cy + s * 0.05, cx - s * 0.05,
                           cy + s * 0.45, fill=color, outline="")
        c.create_rectangle(cx + s * 0.1, cy + s * 0.05, cx + s * 0.7,
                           cy + s * 0.45, fill=color, outline="")
    elif name == "duplicate":
        c.create_rectangle(cx - s * 0.9, cy - s * 0.9, cx + s * 0.2,
                           cy + s * 0.2, outline=color, width=1.4)
        c.create_rectangle(cx - s * 0.2, cy - s * 0.2, cx + s * 0.9,
                           cy + s * 0.9, outline=color, width=1.4)
    elif name == "trash":
        c.create_line(cx - s * 0.6, cy - s * 0.6, cx + s * 0.6, cy - s * 0.6,
                      fill=color, width=1.6)
        c.create_rectangle(cx - s * 0.45, cy - s * 0.5, cx + s * 0.45,
                           cy + s * 0.85, outline=color, width=1.4)
        c.create_line(cx - s * 0.2, cy - s * 0.8, cx + s * 0.2, cy - s * 0.8,
                      fill=color, width=1.5)
    elif name == "theme":
        for index, shade in enumerate((color, "#F3A78F", "#C3A9EC",
                                       "#9CC9E8")):
            c.create_rectangle(cx - s + index * s * 0.5, cy - s * 0.7,
                               cx - s + index * s * 0.5 + s * 0.55,
                               cy + s * 0.7, fill=shade, outline="")
    elif name == "transition":
        c.create_polygon(cx - s, cy - s * 0.55, cx + s * 0.1, cy - s * 0.55,
                         cx + s * 0.1, cy - s * 0.85, cx + s, cy,
                         cx + s * 0.1, cy + s * 0.85, cx + s * 0.1,
                         cy + s * 0.55, cx - s, cy + s * 0.55,
                         fill=color, outline="")
    elif name == "play":
        c.create_polygon(cx - s * 0.55, cy - s * 0.9, cx + s * 0.9, cy,
                         cx - s * 0.55, cy + s * 0.9, fill=color, outline="")
    elif name == "notes":
        c.create_rectangle(cx - s * 0.9, cy - s * 0.8, cx + s * 0.9,
                           cy + s * 0.8, outline=color, width=1.4)
        for step in (-0.35, 0.05, 0.45):
            c.create_line(cx - s * 0.6, cy + s * step, cx + s * 0.55,
                          cy + s * step, fill=color, width=1.1)
    elif name == "sorter":
        for row in range(2):
            for col in range(2):
                c.create_rectangle(cx - s + col * s, cy - s + row * s,
                                   cx - s * 0.15 + col * s,
                                   cy - s * 0.15 + row * s,
                                   outline=color, width=1.2)
    elif name == "zoom":
        c.create_oval(cx - s * 0.9, cy - s * 0.9, cx + s * 0.35, cy + s * 0.35,
                      outline=color, width=1.5)
        c.create_line(cx + s * 0.25, cy + s * 0.25, cx + s, cy + s,
                      fill=color, width=1.8)
    elif name == "image":
        c.create_rectangle(cx - s, cy - s * 0.7, cx + s, cy + s * 0.7,
                           outline=color, width=1.4)
        c.create_oval(cx + s * 0.3, cy - s * 0.45, cx + s * 0.6, cy - s * 0.15,
                      fill=color, outline="")
        c.create_polygon(cx - s * 0.85, cy + s * 0.6, cx - s * 0.2,
                         cy - s * 0.1, cx + s * 0.2, cy + s * 0.3,
                         cx + s * 0.55, cy + s * 0.05, cx + s * 0.85,
                         cy + s * 0.6, fill=color, outline="")
    elif name == "text":
        c.create_text(cx, cy, text="Aa", fill=color, font=_f(11, True))
    elif name == "table":
        c.create_rectangle(cx - s, cy - s * 0.7, cx + s, cy + s * 0.7,
                           outline=color, width=1.3)
        c.create_line(cx - s, cy - s * 0.2, cx + s, cy - s * 0.2, fill=color)
        c.create_line(cx - s, cy + s * 0.25, cx + s, cy + s * 0.25, fill=color)
        c.create_line(cx - s * 0.25, cy - s * 0.7, cx - s * 0.25,
                      cy + s * 0.7, fill=color)
        c.create_line(cx + s * 0.35, cy - s * 0.7, cx + s * 0.35,
                      cy + s * 0.7, fill=color)
    elif name == "chart":
        c.create_rectangle(cx - s, cy - s, cx + s, cy + s, outline=color,
                           width=1.2)
        c.create_rectangle(cx - s * 0.65, cy + s * 0.05, cx - s * 0.3,
                           cy + s * 0.7, fill=color, outline="")
        c.create_rectangle(cx - s * 0.2, cy - s * 0.4, cx + s * 0.15,
                           cy + s * 0.7, fill=color, outline="")
        c.create_rectangle(cx + s * 0.25, cy - s * 0.7, cx + s * 0.6,
                           cy + s * 0.7, fill=color, outline="")


def _dc_ribbon_body(self):
    holder = getattr(self, "dc_ribbon_body", None)
    if holder is None:
        return
    UI.clear(holder)
    name = _dc_state_for(self).get("ribbon") or "Accueil"
    deck = _dc_deck(self)
    slide = _dc_slide(self, deck)
    if name == "Fichier":
        _dc_group(self, holder, "Présentation", lambda row: (
            _dc_big(self, row, "new", "Nouvelle", self._dc_new_deck,
                    "Créer une présentation depuis un modèle"),
            _dc_big(self, row, "layout", "Modèles", self._dc_pick_template,
                    "Choisir un modèle"),
            _dc_big(self, row, "duplicate", "Enregistrer",
                    lambda: self._dc_save(force=True), "Enregistrer la présentation")))
        _dc_group(self, holder, "Export", lambda row: (
            _dc_big(self, row, "play", "PDF", self._dc_export_pdf,
                    "Exporter en PDF"),
            _dc_big(self, row, "play", "PowerPoint", self._dc_export_pptx,
                    "Exporter en .pptx")))
        _dc_group(self, holder, "Diapositive", lambda row: (
            _dc_big(self, row, "notes", "Notes", lambda: _dc_toggle_notes(self),
                    "Afficher ou masquer les notes du présentateur")))
        return
    if name == "Accueil":
        def slides(row):
            _dc_big(self, row, "new", "Nouvelle diapositive",
                    lambda: self._dc_add_slide(), "Ajouter une diapositive")
            _dc_big(self, row, "layout", "Disposition", _dc_layout_menu,
                    "Choisir la disposition de la diapositive")
            col = tk.Frame(row, bg=DC_RIBBON)
            col.pack(side="left", fill="y")
            _dc_small(self, col, "Dupliquer", self._dc_duplicate_slide,
                      "Copier la diapositive", width=9)
            _dc_small(self, col, "Supprimer", self._dc_delete_slide,
                      "Supprimer la diapositive", width=9)
        _dc_group(self, holder, "Diapositives", slides)
        _dc_group(self, holder, "Thème", lambda row: (
            _dc_big(self, row, "theme", "Thèmes",
                    lambda: _dc_theme_dialog(self), "Parcourir les thèmes"),
            _dc_big(self, row, "layout", "Dispositions",
                    lambda: _dc_layout_dialog(self),
                    "Parcourir les dispositions")))
        _dc_group(self, holder, "Texte", lambda row: (
            _dc_big(self, row, "text", "Volet", lambda: _dc_toggle_props(self),
                    "Afficher ou masquer le volet de saisie")))
        _dc_group(self, holder, "Diaporama", lambda row: (
            _dc_big(self, row, "play", "Diaporama",
                    lambda: self._dc_present(False), "Lancer le diaporama (F5)"),
            _dc_big(self, row, "notes", "Présentateur",
                    lambda: _dc_presenter(self), "Ouvrir le mode présentateur")))
        return
    if name == "Insertion":
        _dc_group(self, holder, "Diapositive", lambda row: (
            _dc_big(self, row, "new", "Nouvelle", lambda: self._dc_add_slide(),
                    "Ajouter une diapositive"),
            _dc_big(self, row, "layout", "Disposition", _dc_layout_menu,
                    "Changer la disposition")))
        _dc_group(self, holder, "Contenu", lambda row: (
            _dc_big(self, row, "image", "Image", lambda: _dc_insert_image(self),
                    "Disposition image et texte"),
            _dc_big(self, row, "table", "Tableau", lambda: _dc_insert_table(self),
                    "Créer une diapositive de tableau"),
            _dc_big(self, row, "chart", "Chiffres", lambda: _dc_insert_metrics(self),
                    "Mettre en avant des chiffres clés")))
        _dc_group(self, holder, "Texte", lambda row: (
            _dc_big(self, row, "text", "Zone de texte", lambda: _dc_insert_text(self),
                    "Ajouter une diapositive de texte"),
            _dc_big(self, row, "notes", "Commentaire",
                    lambda: _dc_insert_comment(self),
                    "Ajouter un commentaire dans les notes")))
        _dc_group(self, holder, "Diapositive", lambda row: (
            _dc_big(self, row, "notes", "Numéro",
                    lambda: _dc_toggle_numbers(self),
                    "Afficher ou masquer le numéro de diapositive")))
        return
    if name == "Dessin":
        _dc_group(self, holder, "Formes", lambda row: (
            _dc_big(self, row, "text", "Titre", lambda: _dc_insert_text(self),
                    "Nouvelle diapositive de titre"),
            _dc_big(self, row, "chart", "Chiffres", lambda: _dc_insert_metrics(self),
                    "Nouvelle diapositive de chiffres")))
        _dc_group(self, holder, "Ordre", lambda row: (
            _dc_big(self, row, "duplicate", "Dupliquer",
                    self._dc_duplicate_slide, "Dupliquer la diapositive"),
            _dc_big(self, row, "trash", "Supprimer", self._dc_delete_slide,
                    "Supprimer la diapositive")))
        _dc_group(self, holder, "Arrière-plan", lambda row: (
            _dc_big(self, row, "theme", "Thème",
                    lambda: _dc_theme_dialog(self), "Changer le thème du deck")))
        return
    if name == "Conception":
        _dc_group(self, holder, "Thèmes", lambda row: _dc_theme_swatches(self, row))
        _dc_group(self, holder, "Mise en page", lambda row: (
            _dc_big(self, row, "layout", "Disposition", _dc_layout_menu,
                    "Changer la disposition"),
            _dc_big(self, row, "layout", "Galerie",
                    lambda: _dc_layout_dialog(self), "Voir toutes les dispositions")))
        _dc_group(self, holder, "Arrière-plan", lambda row: (
            _dc_big(self, row, "theme", "Format", lambda: _dc_theme_dialog(self),
                    "Choisir un thème et un arrière-plan")))
        return
    if name == "Transitions":
        current = (slide or {}).get("transition", dc.DEFAULT_TRANSITION)
        def transitions(row):
            for key, label in dc.TRANSITIONS:
                active = key == current
                btn = _dc_small(self, row, label,
                                lambda k=key: _dc_apply_transition(self, k),
                                "Transition « %s »" % label, width=9,
                                active=active)
                if active:
                    btn.configure(font=_f(8, True))
        _dc_group(self, holder, "Transition", transitions)
        _dc_group(self, holder, "Appliquer", lambda row: (
            _dc_big(self, row, "transition", "À toutes",
                    lambda: _dc_apply_transition(self, current, every=True),
                    "Appliquer la transition à toutes les diapositives"),
            _dc_big(self, row, "play", "Lancer",
                    lambda: self._dc_present(False), "Lancer le diaporama")))
        _dc_group(self, holder, "Durée", lambda row: (
            _dc_big(self, row, "transition", "0,75 s",
                    lambda: self.toast("Durée de transition : 0,75 s.", "info"),
                    "Durée d'apparition")))
        return
    if name == "Animations":
        current = (slide or {}).get("animation", dc.DEFAULT_ANIMATION)
        def animations(row):
            for key, label in dc.ANIMATIONS:
                _dc_small(self, row, label,
                          lambda k=key: _dc_apply_animation(self, k),
                          "Animation « %s »" % label, width=11,
                          active=key == current)
        _dc_group(self, holder, "Effet d'entrée", animations)
        _dc_group(self, holder, "Diaporama", lambda row: (
            _dc_big(self, row, "play", "Lancer",
                    lambda: self._dc_present(False), "Lancer le diaporama")))
        return
    if name == "Diaporama":
        _dc_group(self, holder, "Lancer", lambda row: (
            _dc_big(self, row, "play", "Depuis le début",
                    lambda: self._dc_present(False), "Commencer au début (F5)",
                    width=72),
            _dc_big(self, row, "play", "De la diapositive",
                    lambda: self._dc_present(True),
                    "Commencer à la diapositive courante", width=72)))
        _dc_group(self, holder, "Présentateur", lambda row: (
            _dc_big(self, row, "notes", "Mode présentateur",
                    lambda: _dc_presenter(self),
                    "Notes, diapositive suivante et minuteur", width=76),
            _dc_big(self, row, "notes", "Notes", lambda: _dc_toggle_notes(self),
                    "Afficher ou masquer les notes")))
        _dc_group(self, holder, "Configuration", lambda row: (
            _dc_big(self, row, "transition", "Transitions",
                    lambda: self._dc_set_ribbon("Transitions"),
                    "Choisir les transitions"),
            _dc_big(self, row, "zoom", "Minutage",
                    lambda: self.toast("Minutage : avance automatique désactivée.",
                                       "info"), "Régler le minutage")))
        return
    if name == "Révision":
        _dc_group(self, holder, "Notes", lambda row: (
            _dc_big(self, row, "notes", "Volet de notes",
                    lambda: _dc_toggle_notes(self), "Afficher les notes"),
            _dc_big(self, row, "notes", "Commentaire",
                    lambda: _dc_insert_comment(self), "Ajouter un commentaire")))
        _dc_group(self, holder, "Contrôle", lambda row: (
            _dc_big(self, row, "layout", "Statistiques",
                    lambda: _dc_statistics(self),
                    "Nombre de diapositives, de mots et de notes"),
            _dc_big(self, row, "theme", "Thème", lambda: _dc_theme_dialog(self),
                    "Changer le thème")))
        _dc_group(self, holder, "Enregistrer", lambda row: (
            _dc_big(self, row, "duplicate", "Enregistrer",
                    lambda: self._dc_save(force=True), "Enregistrer la présentation")))
        return
    if name == "Affichage":
        view = _dc_state_for(self).get("view")
        _dc_group(self, holder, "Vues", lambda row: (
            _dc_big(self, row, "layout", "Normal",
                    lambda: _dc_set_view(self, "normal"),
                    "Vue d'édition", width=54),
            _dc_big(self, row, "sorter", "Trieuse",
                    lambda: _dc_set_view(self, "sorter"),
                    "Toutes les diapositives en grille", width=54),
            _dc_big(self, row, "notes", "Notes",
                    lambda: _dc_toggle_notes(self), "Afficher les notes")))
        _dc_group(self, holder, "Volets", lambda row: (
            _dc_big(self, row, "layout", "Présentations",
                    lambda: _dc_toggle_library(self),
                    "Afficher la bibliothèque", width=64),
            _dc_big(self, row, "text", "Volet",
                    lambda: _dc_toggle_props(self),
                    "Afficher le volet de saisie", width=54)))
        _dc_group(self, holder, "Diaporama", lambda row: (
            _dc_big(self, row, "play", "Plein écran",
                    lambda: self._dc_present(False), "Lancer le diaporama"),
            _dc_big(self, row, "notes", "Présentateur",
                    lambda: _dc_presenter(self), "Mode présentateur")))
        return


# ---------------------------------------------------------------------------
# actions de ruban
# ---------------------------------------------------------------------------
def _dc_layout_menu(self, event=None):
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    current = (_dc_slide(self) or {}).get("layout")
    for key, label in dc.LAYOUTS:
        menu.add_command(label=("● " if key == current else "   ") + label,
                         command=lambda k=key: _dc_apply_layout_key(self, k))
    try:
        widget = event.widget if event is not None else None
        x = widget.winfo_rootx() if widget else self.root.winfo_pointerx()
        y = (widget.winfo_rooty() + widget.winfo_height()) if widget else \
            self.root.winfo_pointery()
        menu.tk_popup(x, y)
    finally:
        menu.grab_release()


def _dc_apply_layout_key(self, key):
    slide = _dc_slide(self)
    if slide is None:
        self.toast("Créez d'abord une présentation.", "info")
        return
    slide["layout"] = key
    _dc_state_for(self)["dirty"] = True
    _dc_load_slide(self)
    _dc_refresh_rail(self)
    self._dc_mark_dirty()


def _dc_theme_swatches(self, row):
    deck = _dc_deck(self)
    current = (deck or {}).get("theme")
    for key, theme in dc.THEMES.items():
        holder = tk.Frame(row, bg=DC_RIBBON, cursor="hand2")
        holder.pack(side="left", padx=2, pady=2)
        swatch = tk.Canvas(holder, width=34, height=24, bg=theme["bg"],
                           highlightthickness=2 if key == current else 1,
                           highlightbackground=DC_ORANGE if key == current
                           else DC_BORDER, bd=0)
        swatch.pack()
        swatch.create_rectangle(0, 20, 34, 24, fill=theme["accent"], outline="")
        tk.Label(holder, text=_elide(theme["label"], 9), bg=DC_RIBBON,
                 fg=DC_TEXT, font=_f(6)).pack()
        for widget in (holder, swatch):
            widget.bind("<Button-1>", lambda e, k=key: _dc_apply_theme(self, k))
        UI.tooltip(holder, theme["label"])


def _dc_apply_theme(self, key):
    deck = _dc_deck(self)
    if not deck:
        return
    deck["theme"] = key
    if getattr(self, "dc_theme_var", None) is not None:
        self.dc_theme_var.set(dc.THEMES[key]["label"])
    _dc_ribbon_body(self)
    _dc_refresh_rail(self)
    self._dc_draw_preview()
    self._dc_mark_dirty()


def _dc_apply_transition(self, key, every=False):
    deck = _dc_deck(self)
    if not deck:
        return
    if every:
        for item in deck.get("slides") or []:
            item["transition"] = key
    else:
        slide = _dc_slide(self, deck)
        if slide is None:
            return
        slide["transition"] = key
    _dc_ribbon_body(self)
    self._dc_mark_dirty()
    self.toast("Transition « %s » %s." % (
        dc.TRANSITION_LABELS.get(key, key),
        "appliquée à toutes les diapositives" if every else "appliquée"), "ok")


def _dc_apply_animation(self, key):
    slide = _dc_slide(self)
    if slide is None:
        return
    slide["animation"] = key
    _dc_ribbon_body(self)
    self._dc_mark_dirty()


def _dc_toggle_library(self):
    state = _dc_state_for(self)
    state["lib"] = not (state.get("lib") if state.get("lib") is not None else True)
    _dc_apply_layout(self)


def _dc_toggle_props(self):
    state = _dc_state_for(self)
    state["props"] = not (state.get("props") if state.get("props") is not None
                          else True)
    _dc_apply_layout(self)


def _dc_toggle_notes(self):
    state = _dc_state_for(self)
    state["notes"] = not state.get("notes", True)
    try:
        self._dc_pull()
    except Exception:
        pass
    self.root.after(10, lambda: _dc_build_editor(self, self.dc_editor,
                                                 _dc_deck(self)))


def _dc_toggle_numbers(self):
    deck = _dc_deck(self)
    if not deck:
        return
    deck["show_numbers"] = not deck.get("show_numbers", True)
    _dc_refresh_rail(self)
    self._dc_draw_preview()
    self._dc_mark_dirty()


def _dc_set_view(self, view):
    _dc_state_for(self)["view"] = view
    _dc_ribbon_tabs(self)
    _dc_ribbon_body(self)
    self.root.after(10, lambda: _dc_build_editor(self, self.dc_editor,
                                                 _dc_deck(self)))


def _dc_backstage(self):
    win = tk.Toplevel(self.root)
    win.title("Deckcraft — Fichier")
    win.configure(bg=DC_RIBBON)
    win.geometry("760x540")
    try:
        win.transient(self.root)
    except tk.TclError:
        pass
    head, right, accent = cb.brand_strip(
        win, "deckcraft", "DeckCraft", "Fichier — présentation et export",
        _f, bg=DC_ORANGE_SOFT, border=DC_BORDER)
    head.pack(fill="x")
    body = tk.Frame(win, bg=DC_RIBBON)
    body.pack(fill="both", expand=True, padx=28, pady=20)
    tk.Label(body, text="Nouvelle présentation", bg=DC_RIBBON, fg=DC_ORANGE_DARK,
             font=_f(11, True)).pack(anchor="w")
    for label, description, command in (
        ("Depuis un modèle", "Choisir un modèle de diaporama", self._dc_pick_template),
        ("Présentation vierge", "Une seule diapositive de titre", self._dc_new_deck),
    ):
        row = tk.Frame(body, bg=DC_SOFT, cursor="hand2")
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label, bg=DC_SOFT, fg=DC_TEXT,
                 font=_f(9, True)).pack(anchor="w", padx=12, pady=(7, 0))
        tk.Label(row, text=description, bg=DC_SOFT, fg=DC_MUTED,
                 font=_f(7)).pack(anchor="w", padx=12, pady=(0, 7))
        row.bind("<Button-1>", lambda e, cmd=command: (win.destroy(), cmd()))
    tk.Label(body, text="Export", bg=DC_RIBBON, fg=DC_ORANGE_DARK,
             font=_f(11, True)).pack(anchor="w", pady=(16, 4))
    for label, command in (("Exporter en PDF…", self._dc_export_pdf),
                           ("Exporter en PowerPoint (.pptx)…", self._dc_export_pptx)):
        link = tk.Label(body, text=label, bg=DC_RIBBON, fg=DC_TEXT,
                        font=_f(9), cursor="hand2", padx=12, pady=4,
                        anchor="w")
        link.pack(fill="x")
        link.bind("<Button-1>", lambda e, cmd=command: (win.destroy(), cmd()))
    ttk.Button(body, text="Fermer", style="Ghost.TButton",
               command=win.destroy).pack(anchor="e", pady=(18, 0))
    win.transient(self.root)
    win.focus_set()


# ---------------------------------------------------------------------------
# bibliothèque
# ---------------------------------------------------------------------------
def _dc_build_library(self, card):
    UI.clear(card)
    top = tk.Frame(card, bg=DC_RIBBON)
    top.pack(fill="x", padx=10, pady=(8, 3))
    tk.Label(top, text="Présentations", bg=DC_RIBBON, fg=DC_INK,
             font=_f(10, True)).pack(side="left")
    UI.badge(top, str(len(dc.all_decks(self.dossier))), DC_ORANGE, size=7).pack(
        side="right")
    search = tk.Frame(card, bg=DC_RIBBON)
    search.pack(fill="x", padx=9, pady=(2, 5))
    self.dc_search_var = tk.StringVar(value=_dc_state_for(self).get("search", ""))
    entry = ttk.Entry(search, textvariable=self.dc_search_var, font=_f(8))
    entry.pack(fill="x")
    self.dc_search_var.trace_add("write", lambda *_: self._dc_refresh_library())
    self.dc_list_holder = UI.ScrollFrame(card, bg=DC_RIBBON, pad=0)
    self.dc_list_holder.pack(fill="both", expand=True, padx=3, pady=(0, 3))
    bottom = tk.Frame(card, bg=DC_RIBBON)
    bottom.pack(fill="x", padx=9, pady=(3, 8))
    ttk.Button(bottom, text="Nouvelle", style="DeckAccent.TButton", width=12,
               command=self._dc_new_deck).pack(side="left", padx=(0, 3))
    ttk.Button(bottom, text="Modèles", style="Ghost.TButton", width=9,
               command=self._dc_pick_template).pack(side="left")
    self._dc_refresh_library()


def _dc_refresh_library(self):
    holder = getattr(self, "dc_list_holder", None)
    if holder is None:
        return
    UI.clear(holder.body)
    state = _dc_state_for(self)
    state["search"] = (getattr(self, "dc_search_var", None).get()
                       if getattr(self, "dc_search_var", None) else "")
    query = (state.get("search") or "").strip().lower()
    decks = dc.all_decks(self.dossier)
    if query:
        decks = [deck for deck in decks
                 if query in str(deck.get("title", "")).lower()]
    if not decks:
        box = tk.Frame(holder.body, bg=DC_RIBBON)
        box.pack(fill="both", expand=True, padx=12, pady=18)
        tk.Label(box, text="Aucune présentation", bg=DC_RIBBON, fg=DC_TEXT,
                 font=_f(9, True)).pack(anchor="w")
        tk.Label(box, text=("Créez une présentation depuis un modèle ou "
                            "partez d'une page blanche."),
                 bg=DC_RIBBON, fg=DC_MUTED, font=_f(8), wraplength=180,
                 justify="left").pack(anchor="w", pady=(3, 8))
        ttk.Button(box, text="Créer", style="Ghost.TButton",
                   command=self._dc_new_deck).pack(anchor="w")
        return
    for deck in decks:
        active = deck.get("id") == state.get("deck_id")
        bg = DC_ORANGE_SOFT if active else DC_RIBBON
        row = tk.Frame(holder.body, bg=bg, cursor="hand2",
                       highlightbackground=DC_BORDER, highlightthickness=1)
        row.pack(fill="x", padx=2, pady=1)
        box = tk.Frame(row, bg=bg)
        box.pack(fill="x", padx=7, pady=4)
        tk.Label(box, text=_elide(deck.get("title", "Présentation"), 26),
                 bg=bg, fg=DC_ORANGE_DARK if active else DC_TEXT,
                 font=_f(8, True), anchor="w").pack(anchor="w")
        meta = "%d diapositive(s) · %s" % (
            len(deck.get("slides") or []),
            dc.THEMES.get(deck.get("theme"), {}).get("label", "Nuit"))
        tk.Label(box, text=meta, bg=bg, fg=DC_MUTED, font=_f(7)).pack(anchor="w")
        for widget in (row, box, *box.winfo_children()):
            widget.bind("<Button-1>", lambda e, did=deck.get("id"):
                        self._dc_open_deck(did))
            widget.bind("<Button-3>", lambda e, did=deck.get("id"):
                        self._dc_deck_menu(e, did))


def _dc_open_deck(self, deck_id):
    if not dc.get(self.dossier, deck_id):
        return
    state = _dc_state_for(self)
    self._dc_pull()
    state["deck_id"] = deck_id
    state["slide"] = 0
    self.params = {"deck_id": deck_id}
    self._render_content()


def _dc_deck_menu(self, event, deck_id):
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    menu.add_command(label="Ouvrir", command=lambda: self._dc_open_deck(deck_id))
    menu.add_command(label="Dupliquer", command=lambda: self._dc_duplicate(deck_id))
    menu.add_separator()
    menu.add_command(label="Supprimer…", command=lambda: self._dc_delete(deck_id))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


def _dc_duplicate(self, deck_id):
    copy_deck = dc.duplicate(self.dossier, deck_id)
    if copy_deck:
        _dc_state_for(self)["deck_id"] = copy_deck["id"]
        _dc_state_for(self)["slide"] = 0
        self._render_content()
        self.toast("Présentation dupliquée.", "ok")


def _dc_delete(self, deck_id):
    deck = dc.get(self.dossier, deck_id)
    if not deck:
        return
    if not messagebox.askyesno("Supprimer la présentation",
                               "Supprimer « %s » ?" % deck.get("title", ""),
                               parent=self.root):
        return
    dc.delete(self.dossier, deck_id)
    _dc_state_for(self)["deck_id"] = ""
    _dc_state_for(self)["slide"] = 0
    self._render_content()
    self.toast("Présentation supprimée.", "ok")


def _dc_new_deck(self):
    deck = dc.create(self.dossier, "Présentation commerciale")
    _dc_state_for(self)["deck_id"] = deck["id"]
    _dc_state_for(self)["slide"] = 0
    self._render_content()
    self.toast("Présentation créée. Choisissez un thème dans Conception.", "ok")


def _dc_new_slide(self, layout="titre_contenu"):
    deck = _dc_deck(self)
    if not deck:
        self._dc_new_deck()
        deck = _dc_deck(self)
    rest = [item for item in dc.LAYOUTS if item[0] == layout]
    label = rest[0][1] if rest else "Diapositive"
    deck.setdefault("slides", []).append(
        dc.new_slide(layout, "Nouvelle diapositive", bullets=["Point 1", "Point 2"]))
    _dc_state_for(self)["slide"] = len(deck["slides"]) - 1
    _dc_refresh_rail(self)
    _dc_load_slide(self)
    self._dc_mark_dirty()
    self._dc_save(force=True)
    return label


def _dc_pick_template(self):
    win, body, footer = self._form_window(
        "Nouvelle présentation",
        "Choisissez un modèle, puis donnez-lui un titre", 820, 640,
        "grid", DC_ORANGE)
    left = tk.Frame(body, bg=DC_RIBBON, highlightbackground=DC_BORDER,
                    highlightthickness=1)
    left.pack(side="left", fill="y", padx=(0, 8))
    left.configure(width=250)
    left.grid_propagate(False)
    titles = [template["name"] for template in dc.TEMPLATES]
    selected = {"index": 0}
    listbox = tk.Listbox(left, font=_f(9), activestyle="none",
                         selectbackground=DC_ORANGE_SOFT,
                         selectforeground=DC_ORANGE_DARK, relief="flat",
                         highlightthickness=0, bg=DC_RIBBON, fg=DC_TEXT)
    for title in titles:
        listbox.insert("end", title)
    listbox.pack(fill="both", expand=True, padx=8, pady=8)
    listbox.selection_set(0)
    right = tk.Frame(body, bg=DC_RIBBON)
    right.pack(side="left", fill="both", expand=True)
    tk.Label(right, text="Titre de la présentation", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(8, True)).pack(anchor="w", pady=(2, 2))
    title_var = tk.StringVar(value=titles[0])
    ttk.Entry(right, textvariable=title_var, font=_f(10)).pack(fill="x")
    preview = tk.Text(right, height=10, bg=DC_SOFT, fg=DC_TEXT,
                      relief="flat", font=_f(8), wrap="word", padx=8, pady=6)
    preview.pack(fill="both", expand=True, pady=(8, 0))
    preview.configure(state="disabled")

    def refresh(_event=None):
        selection = listbox.curselection()
        if not selection:
            return
        selected["index"] = int(selection[0])
        template = dc.TEMPLATES[selected["index"]]
        title_var.set(template["name"])
        text = ["%s" % template["name"], ""]
        for index, slide in enumerate(template["slides"], 1):
            text.append("%d. [%s] %s" % (index, dc.LAYOUT_LABELS.get(
                slide.get("layout"), "Titre et contenu"), slide.get("title", "")))
            for bullet in slide.get("bullets") or []:
                text.append("     • " + str(bullet))
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        preview.insert("1.0", "\n".join(text))
        preview.configure(state="disabled")

    listbox.bind("<<ListboxSelect>>", refresh)
    refresh()

    def create():
        template = dc.TEMPLATES[selected["index"]]
        deck = dc.create(self.dossier, template["name"], title_var.get().strip())
        win.destroy()
        _dc_state_for(self)["deck_id"] = deck["id"]
        _dc_state_for(self)["slide"] = 0
        self._render_content()
        self.toast("Présentation créée : %s." % deck["title"], "ok")

    ttk.Button(footer, text="Créer la présentation", style="DeckAccent.TButton",
               command=create).pack(side="right", padx=14, pady=10)
    ttk.Button(footer, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", pady=10)
    return win


# ---------------------------------------------------------------------------
# éditeur
# ---------------------------------------------------------------------------
def _dc_build_editor(self, card, deck):
    UI.clear(card)
    state = _dc_state_for(self)
    head = tk.Frame(card, bg=DC_RIBBON, highlightbackground=DC_BORDER,
                    highlightthickness=1)
    head.pack(fill="x")
    left = tk.Frame(head, bg=DC_RIBBON)
    left.pack(side="left", padx=10, pady=4)
    title = (deck or {}).get("title") or "Aucune présentation"
    tk.Label(left, text=_elide(title, 28), bg=DC_RIBBON, fg=DC_INK,
             font=_f(10, True)).pack(side="left")
    if deck:
        UI.badge(left, "Enregistré" if not state.get("dirty") else "Modifié",
                 DC_ORANGE if state.get("dirty") else UI.GREEN, size=7).pack(
            side="left", padx=7)
    right = tk.Frame(head, bg=DC_RIBBON)
    right.pack(side="right", padx=6, pady=3)
    view = state.get("view") or "normal"
    ttk.Button(right, text="Enregistrer", style="Ghost.TButton",
               command=lambda: self._dc_save(force=True)).pack(side="left", padx=2)

    main = tk.Frame(card, bg=DC_CANVAS)
    main.pack(fill="both", expand=True)
    self.dc_editor_main = main
    if not deck:
        box = tk.Frame(main, bg=DC_CANVAS)
        box.pack(fill="both", expand=True, padx=30, pady=32)
        tk.Label(box, text="Aucune présentation ouverte", bg=DC_CANVAS,
                 fg=DC_INK, font=_f(13, True)).pack(anchor="w")
        tk.Label(box, text=("Créez une présentation depuis un modèle, ou "
                            "partez d'une diapositive de titre."),
                 bg=DC_CANVAS, fg=DC_MUTED, font=_f(9), justify="left").pack(
            anchor="w", pady=(4, 12))
        ttk.Button(box, text="Nouvelle présentation", style="DeckAccent.TButton",
                   command=self._dc_pick_template).pack(anchor="w")
        return
    if view == "sorter":
        _dc_build_sorter(self, main, deck)
        return
    body = tk.Frame(main, bg=DC_CANVAS)
    body.pack(fill="both", expand=True)
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(1, weight=1)
    rail = tk.Frame(body, bg=DC_RIBBON, width=166,
                    highlightbackground=DC_BORDER, highlightthickness=1)
    rail.grid(row=0, column=0, sticky="nsw")
    rail.grid_propagate(False)
    rail.pack_propagate(False)
    self.dc_rail = rail
    wrap = tk.Frame(body, bg=DC_CANVAS)
    wrap.grid(row=0, column=1, sticky="nsew")
    wrap.grid_rowconfigure(0, weight=1)
    wrap.grid_columnconfigure(0, weight=1)
    self.dc_canvas = tk.Canvas(wrap, bg=DC_CANVAS, highlightthickness=0, bd=0)
    self.dc_canvas.grid(row=0, column=0, sticky="nsew")
    self.dc_canvas.bind("<Configure>", lambda e: self._dc_draw_preview())
    self.dc_canvas.bind("<Button-1>", lambda e: self.dc_canvas.focus_set())
    self.dc_slide_caption = tk.Label(wrap, text="", bg=DC_CANVAS, fg=DC_MUTED,
                                     font=_f(8))
    self.dc_slide_caption.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 4))
    _dc_build_rail(self, rail, deck)
    self.dc_notes_holder = tk.Frame(body, bg=DC_RIBBON, height=104,
                                    highlightbackground=DC_BORDER,
                                    highlightthickness=1)
    self.dc_notes_holder.grid(row=1, column=0, columnspan=2, sticky="ew")
    _dc_build_notes(self, self.dc_notes_holder, deck)
    self.root.after(30, self._dc_draw_preview)


def _dc_build_rail(self, card, deck):
    UI.clear(card)
    top = tk.Frame(card, bg=DC_RIBBON)
    top.pack(fill="x", padx=7, pady=(5, 3))
    tk.Label(top, text="Diapositives", bg=DC_RIBBON, fg=DC_INK,
             font=_f(8, True)).pack(side="left")
    tk.Label(top, text=str(len(deck.get("slides") or [])), bg=DC_RIBBON,
             fg=DC_MUTED, font=_f(7)).pack(side="right")
    holder = UI.ScrollFrame(card, bg=DC_RIBBON, pad=2)
    holder.pack(fill="both", expand=True, padx=2, pady=(0, 4))
    self.dc_rail_holder = holder
    state = _dc_state_for(self)
    total = len(deck.get("slides") or [])
    footer = _dc_company(self)
    for index, slide in enumerate(deck.get("slides") or []):
        active = index == state.get("slide")
        row = tk.Frame(holder.body, bg=DC_ORANGE_SOFT if active else DC_RIBBON,
                       cursor="hand2")
        row.pack(fill="x", padx=1, pady=1)
        num = tk.Label(row, text=str(index + 1), bg=row.cget("bg"),
                       fg=DC_ORANGE_DARK if active else DC_MUTED, width=2,
                       font=_f(7, active))
        num.pack(side="left", padx=(1, 2))
        thumb = tk.Canvas(row, width=132, height=74, bg=DC_CANVAS,
                          highlightthickness=2 if active else 1,
                          highlightbackground=DC_ORANGE if active else DC_BORDER,
                          bd=0)
        thumb.pack(side="left", pady=2)
        _dc_paint_slide(thumb, deck, slide, index, total, footer, 128, 70)
        for widget in (row, thumb, num):
            widget.bind("<Button-1>", lambda e, i=index: _dc_click_slide(self, i))
            widget.bind("<Double-1>", lambda e, i=index:
                        _dc_click_slide(self, i, present=True))
        self.dc_slide_rows = getattr(self, "dc_slide_rows", {})
        self.dc_slide_rows[index] = row


def _dc_refresh_rail(self):
    deck = _dc_deck(self)
    rail = getattr(self, "dc_rail", None)
    try:
        if rail is None or not rail.winfo_exists():
            return
    except tk.TclError:
        return
    if deck is not None:
        _dc_build_rail(self, rail, deck)


def _dc_build_notes(self, card, deck):
    UI.clear(card)
    head = tk.Frame(card, bg=DC_RIBBON)
    head.pack(fill="x", padx=10, pady=(3, 0))
    tk.Label(head, text="Notes du présentateur", bg=DC_RIBBON, fg=DC_INK,
             font=_f(8, True)).pack(side="left")
    tk.Label(head, text="Ce que vous direz, sans l'afficher à l'écran",
             bg=DC_RIBBON, fg=DC_MUTED, font=_f(7)).pack(side="left", padx=8)
    self.dc_notes_text = tk.Text(card, height=3, bg="#FFFDF7", fg=DC_TEXT,
                                 relief="flat", font=_f(8), wrap="word",
                                 padx=6, pady=3, insertbackground=DC_ORANGE,
                                 highlightbackground=DC_BORDER,
                                 highlightthickness=1)
    self.dc_notes_text.pack(fill="both", expand=True, padx=10, pady=(2, 5))
    slide = _dc_slide(self, deck)
    if slide is not None:
        self.dc_notes_text.insert("1.0", slide.get("note", ""))
    self.dc_notes_text.bind("<KeyRelease>", lambda e: _dc_notes_changed(self))


def _dc_notes_changed(self):
    slide = _dc_slide(self)
    if slide is None or getattr(self, "dc_notes_text", None) is None:
        return
    slide["note"] = self.dc_notes_text.get("1.0", "end-1c")
    self._dc_mark_dirty()


def _dc_click_slide(self, index, present=False):
    state = _dc_state_for(self)
    self._dc_pull()
    state["slide"] = max(0, int(index))
    _dc_load_slide(self)
    if present:
        self._dc_present(True)


def _dc_build_sorter(self, card, deck):
    UI.clear(card)
    head = tk.Frame(card, bg=DC_RIBBON)
    head.pack(fill="x", padx=12, pady=6)
    tk.Label(head, text="Trieuse de diapositives", bg=DC_RIBBON, fg=DC_INK,
             font=_f(10, True)).pack(side="left")
    tk.Label(head, text="Cliquez pour sélectionner, double-cliquez pour "
                        "présenter.", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7)).pack(side="left", padx=10)
    ttk.Button(head, text="Vue normale", style="Ghost.TButton",
               command=lambda: _dc_set_view(self, "normal")).pack(side="right")
    holder = UI.ScrollFrame(card, bg=DC_CANVAS, pad=10)
    holder.pack(fill="both", expand=True)
    grid = tk.Frame(holder.body, bg=DC_CANVAS)
    grid.pack(fill="both", expand=True)
    total = len(deck.get("slides") or [])
    footer = _dc_company(self)
    state = _dc_state_for(self)
    for index, slide in enumerate(deck.get("slides") or []):
        active = index == state.get("slide")
        box = tk.Frame(grid, bg=DC_RIBBON if not active else DC_ORANGE_SOFT,
                       highlightbackground=DC_ORANGE if active else DC_BORDER,
                       highlightthickness=2 if active else 1, cursor="hand2")
        box.grid(row=index // 3, column=index % 3, padx=8, pady=8, sticky="n")
        canvas = tk.Canvas(box, width=252, height=142, bg=DC_CANVAS,
                           highlightthickness=0, bd=0)
        canvas.pack(padx=4, pady=(4, 0))
        _dc_paint_slide(canvas, deck, slide, index, total, footer, 252, 142)
        cap = tk.Frame(box, bg=box.cget("bg"))
        cap.pack(fill="x", padx=4, pady=(2, 4))
        tk.Label(cap, text="%d" % (index + 1), bg=box.cget("bg"),
                 fg=DC_ORANGE_DARK if active else DC_MUTED,
                 font=_f(8, True)).pack(side="left")
        tk.Label(cap, text=_elide(slide.get("title") or "Diapositive", 32),
                 bg=box.cget("bg"), fg=DC_TEXT, font=_f(7)).pack(side="left",
                                                                  padx=6)
        for widget in (box, canvas, cap) + tuple(cap.winfo_children()):
            widget.bind("<Button-1>", lambda e, i=index: _dc_click_slide(self, i))
            widget.bind("<Double-1>", lambda e, i=index:
                        _dc_click_slide(self, i, present=True))


# ---------------------------------------------------------------------------
# volet de droite
# ---------------------------------------------------------------------------
def _dc_build_props(self, card, deck):
    UI.clear(card)
    scroll = UI.ScrollFrame(card, bg=DC_RIBBON, pad=0)
    scroll.pack(fill="both", expand=True)
    body = scroll.body
    head = tk.Frame(body, bg=DC_RIBBON)
    head.pack(fill="x", padx=10, pady=(8, 2))
    tk.Label(head, text="Diapositive", bg=DC_RIBBON, fg=DC_INK,
             font=_f(10, True)).pack(side="left")
    slide = _dc_slide(self, deck)
    if slide:
        UI.badge(head, dc.LAYOUT_LABELS.get(slide.get("layout"), "Contenu"),
                 DC_ORANGE, size=6).pack(side="right")
    tk.Label(body, text=("Les puces s'écrivent une ligne par puce. Les chiffres "
                         "clés utilisent « valeur | libellé »."),
             bg=DC_RIBBON, fg=DC_MUTED, font=_f(7), wraplength=262,
             justify="left").pack(anchor="w", padx=10, pady=(0, 5))

    tk.Label(body, text="Disposition", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7, True)).pack(anchor="w", padx=10, pady=(4, 1))
    layout_labels = [label for _key, label in dc.LAYOUTS]
    current_layout = dc.LAYOUT_LABELS.get((slide or {}).get("layout"),
                                           layout_labels[0])
    self.dc_layout_var = tk.StringVar(value=current_layout)
    combo = ttk.Combobox(body, textvariable=self.dc_layout_var,
                         values=layout_labels, state="readonly", font=_f(8))
    combo.pack(fill="x", padx=10)
    combo.bind("<<ComboboxSelected>>", lambda e: self._dc_set_layout())

    tk.Label(body, text="Thème", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7, True)).pack(anchor="w", padx=10, pady=(6, 1))
    theme_labels = [theme["label"] for theme in dc.THEMES.values()]
    current_theme = (dc.THEMES.get((deck or {}).get("theme"), dc.THEMES["nuit"])["label"]
                     if deck else theme_labels[0])
    self.dc_theme_var = tk.StringVar(value=current_theme)
    theme_combo = ttk.Combobox(body, textvariable=self.dc_theme_var,
                               values=theme_labels, state="readonly", font=_f(8))
    theme_combo.pack(fill="x", padx=10)
    theme_combo.bind("<<ComboboxSelected>>", lambda e: self._dc_set_theme())

    slide = _dc_slide(self, deck)
    self.dc_title_var = tk.StringVar(value=(slide or {}).get("title", ""))
    self.dc_subtitle_var = tk.StringVar(value=(slide or {}).get("subtitle", ""))
    for label, var in (("Titre", self.dc_title_var),
                       ("Sous-titre / citation", self.dc_subtitle_var)):
        tk.Label(body, text=label, bg=DC_RIBBON, fg=DC_MUTED,
                 font=_f(7, True)).pack(anchor="w", padx=10, pady=(6, 1))
        entry = ttk.Entry(body, textvariable=var, font=_f(9))
        entry.pack(fill="x", padx=10)
        entry.bind("<KeyRelease>", lambda e: self._dc_pull())
    for label, key, height in (("Puces", "bullets", 5),
                               ("Seconde colonne", "bullets2", 4)):
        tk.Label(body, text=label, bg=DC_RIBBON, fg=DC_MUTED,
                 font=_f(7, True)).pack(anchor="w", padx=10, pady=(6, 1))
        text = tk.Text(body, height=height, bg="#FFFFFF", fg=DC_TEXT,
                       relief="flat", highlightbackground=DC_BORDER,
                       highlightthickness=1, font=_f(8), wrap="word",
                       padx=5, pady=3)
        text.pack(fill="x", padx=10)
        text.insert("1.0", "\n".join((slide or {}).get(key) or []))
        text.bind("<KeyRelease>", lambda e: self._dc_pull())
        setattr(self, "dc_%s_text" % key, text)
    tk.Label(body, text="Transition", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7, True)).pack(anchor="w", padx=10, pady=(6, 1))
    self.dc_transition_var = tk.StringVar(
        value=dc.TRANSITION_LABELS.get((slide or {}).get("transition"), "Aucune"))
    combo = ttk.Combobox(body, textvariable=self.dc_transition_var,
                         values=[label for _key, label in dc.TRANSITIONS],
                         state="readonly", font=_f(8))
    combo.pack(fill="x", padx=10)
    combo.bind("<<ComboboxSelected>>", lambda e: _dc_prop_transition(self))
    ttk.Button(body, text="Enregistrer", style="DeckAccent.TButton",
               command=lambda: self._dc_save(force=True)).pack(
                   fill="x", padx=10, pady=(9, 3))
    self.dc_saved_label = tk.Label(body, text="", bg=DC_RIBBON, fg=DC_MUTED,
                                   font=_f(7))
    self.dc_saved_label.pack(anchor="w", padx=10, pady=(0, 6))


def _dc_prop_transition(self):
    label = getattr(self, "dc_transition_var", None)
    if label is None:
        return
    for key, value in dc.TRANSITIONS:
        if value == label.get():
            _dc_apply_transition(self, key)
            return


def _dc_load_slide(self, deck=None):
    deck = deck if deck is not None else _dc_deck(self)
    slide = _dc_slide(self, deck)
    if slide is None:
        return
    if getattr(self, "dc_title_var", None) is not None:
        self.dc_title_var.set(slide.get("title", ""))
        self.dc_subtitle_var.set(slide.get("subtitle", ""))
    for attr, key in (("dc_bullets_text", "bullets"),
                      ("dc_bullets2_text", "bullets2")):
        widget = getattr(self, attr, None)
        if widget is not None:
            widget.delete("1.0", "end")
            widget.insert("1.0", "\n".join(slide.get(key) or []))
    if getattr(self, "dc_notes_text", None) is not None:
        self.dc_notes_text.delete("1.0", "end")
        self.dc_notes_text.insert("1.0", slide.get("note", ""))
    if getattr(self, "dc_layout_var", None) is not None:
        self.dc_layout_var.set(dc.LAYOUT_LABELS.get(slide.get("layout"),
                                                     "Titre et contenu"))
    if getattr(self, "dc_transition_var", None) is not None:
        self.dc_transition_var.set(dc.TRANSITION_LABELS.get(
            slide.get("transition"), "Aucune"))
    _dc_status_bar(self)
    self._dc_draw_preview()


def _dc_pull(self):
    """Recopie les champs dans la diapositive affichée et rafraîchit l'aperçu."""
    deck = _dc_deck(self)
    slide = _dc_slide(self, deck)
    if not deck or slide is None:
        return
    if getattr(self, "dc_title_var", None) is None:
        return
    slide["title"] = self.dc_title_var.get()
    slide["subtitle"] = self.dc_subtitle_var.get()
    for attr, key in (("dc_bullets_text", "bullets"),
                      ("dc_bullets2_text", "bullets2")):
        widget = getattr(self, attr, None)
        if widget is not None:
            slide[key] = [line for line in
                          widget.get("1.0", "end-1c").splitlines()]
    _dc_refresh_rail(self)
    self._dc_draw_preview()
    self._dc_mark_dirty()


def _dc_mark_dirty(self):
    state = _dc_state_for(self)
    state["dirty"] = True
    if getattr(self, "dc_saved_label", None) is not None:
        self.dc_saved_label.configure(text="Modifications non enregistrées…")
    after = state.get("_after")
    if after:
        try:
            self.root.after_cancel(after)
        except tk.TclError:
            pass
    state["_after"] = self.root.after(1000, lambda: self._dc_save())


def _dc_save(self, force=False):
    deck = _dc_deck(self)
    if not deck:
        return
    if force:
        self._dc_pull()
    deck["theme"] = _dc_theme_key(self)
    dc.save(self.dossier, deck)
    state = _dc_state_for(self)
    state["dirty"] = False
    after = state.get("_after")
    if after:
        try:
            self.root.after_cancel(after)
        except tk.TclError:
            pass
    state["_after"] = None
    if getattr(self, "dc_saved_label", None) is not None:
        self.dc_saved_label.configure(
            text="Enregistré · %s" % deck.get("updated", "")[-8:])
    _dc_status_bar(self)


def _dc_theme_key(self):
    label = (getattr(self, "dc_theme_var", None).get()
             if getattr(self, "dc_theme_var", None) else "")
    for key, theme in dc.THEMES.items():
        if theme["label"] == label:
            return key
    deck = _dc_deck(self)
    return deck.get("theme", "nuit") if deck else "nuit"


def _dc_set_layout(self):
    slide = _dc_slide(self)
    if slide is None:
        return
    label = self.dc_layout_var.get()
    for key, value in dc.LAYOUTS:
        if value == label:
            slide["layout"] = key
            break
    self._dc_pull()


def _dc_set_theme(self):
    deck = _dc_deck(self)
    if not deck:
        return
    deck["theme"] = _dc_theme_key(self)
    _dc_refresh_rail(self)
    self._dc_draw_preview()
    self._dc_mark_dirty()


def _dc_select_slide(self):
    state = _dc_state_for(self)
    index = state.get("slide")
    if index is None:
        return
    _dc_load_slide(self)


def _dc_add_slide(self):
    _dc_new_slide(self, "titre_contenu")


def _dc_duplicate_slide(self):
    deck = _dc_deck(self)
    slide = _dc_slide(self, deck)
    if not deck or slide is None:
        return
    copy_slide = dict(slide,
                      id="S-" + dc.uuid.uuid4().hex[:8].upper(),
                      bullets=list(slide.get("bullets") or []),
                      bullets2=list(slide.get("bullets2") or []))
    deck["slides"].insert(_dc_state_for(self)["slide"] + 1, copy_slide)
    _dc_state_for(self)["slide"] += 1
    _dc_refresh_rail(self)
    _dc_load_slide(self)
    self._dc_mark_dirty()
    self._dc_save(force=True)


def _dc_delete_slide(self):
    deck = _dc_deck(self)
    if not deck or len(deck.get("slides") or []) <= 1:
        self.toast("Une présentation garde au moins une diapositive.", "info")
        return
    index = _dc_state_for(self)["slide"]
    if not messagebox.askyesno("Supprimer la diapositive",
                               "Supprimer la diapositive %d ?" % (index + 1),
                               parent=self.root):
        return
    deck["slides"].pop(index)
    _dc_state_for(self)["slide"] = max(0, index - 1)
    _dc_refresh_rail(self)
    _dc_load_slide(self)
    self._dc_mark_dirty()
    self._dc_save(force=True)


def _dc_insert_image(self):
    _dc_new_slide(self, "image_texte")
    self.toast("Disposition « Image et texte » ajoutée : le cadre d'image est "
               "prêt à recevoir votre visuel.", "info")


def _dc_insert_table(self):
    _dc_new_slide(self, "comparaison")
    self.toast("Disposition « Comparaison » ajoutée : deux colonnes à compléter.",
               "info")


def _dc_insert_metrics(self):
    _dc_new_slide(self, "chiffres")
    self.toast("Disposition « Chiffres clés » ajoutée.", "info")


def _dc_insert_text(self):
    _dc_new_slide(self, "titre")
    self.toast("Diapositive de titre ajoutée.", "info")


def _dc_insert_comment(self):
    slide = _dc_slide(self)
    if slide is None:
        return
    text = simpledialog.askstring("Commentaire", "Votre commentaire :",
                                  parent=self.root)
    if not text:
        return
    note = (slide.get("note") or "").strip()
    slide["note"] = (note + ("\n" if note else "") + "Commentaire : " + text)
    if getattr(self, "dc_notes_text", None) is not None:
        self.dc_notes_text.delete("1.0", "end")
        self.dc_notes_text.insert("1.0", slide["note"])
    self._dc_mark_dirty()


def _dc_statistics(self):
    deck = _dc_deck(self)
    if not deck:
        return
    slides = deck.get("slides") or []
    words = sum(len(str(slide.get("title") or "").split()) +
                sum(len(str(value).split()) for value in
                    (slide.get("bullets") or []) + (slide.get("bullets2") or []))
                for slide in slides)
    notes = sum(len(str(slide.get("note") or "").split()) for slide in slides)
    messagebox.showinfo(
        "Statistiques de la présentation",
        "Diapositives : %d\nMots sur les diapositives : %d\n"
        "Mots dans les notes : %d\nThème : %s\nDispositions utilisées : %d"
        % (len(slides), words, notes,
           dc.THEMES.get(deck.get("theme"), {}).get("label", "Nuit"),
           len({slide.get("layout") for slide in slides})), parent=self.root)


def _dc_layout_dialog(self):
    deck = _dc_deck(self)
    if not deck:
        return
    win = tk.Toplevel(self.root)
    win.title("Dispositions")
    win.configure(bg=DC_RIBBON)
    win.geometry("840x600")
    head, right, accent = cb.brand_strip(
        win, "deckcraft", "Dispositions",
        "Choisissez la structure de la diapositive", _f, bg=DC_RIBBON,
        border=DC_BORDER)
    head.pack(fill="x")
    holder = UI.ScrollFrame(win, bg=DC_SOFT, pad=10)
    holder.pack(fill="both", expand=True)
    grid = tk.Frame(holder.body, bg=DC_SOFT)
    grid.pack(fill="both", expand=True)
    slide = _dc_slide(self, deck) or dc.new_slide()
    current = slide.get("layout")
    total = len(deck.get("slides") or [])
    footer = _dc_company(self)
    for index, (key, label) in enumerate(dc.LAYOUTS):
        box = tk.Frame(grid, bg=DC_RIBBON,
                       highlightbackground=DC_ORANGE if key == current
                       else DC_BORDER, highlightthickness=2 if key == current
                       else 1, cursor="hand2")
        box.grid(row=index // 3, column=index % 3, padx=7, pady=7, sticky="n")
        canvas = tk.Canvas(box, width=236, height=133, bg=DC_CANVAS,
                           highlightthickness=0, bd=0)
        canvas.pack(padx=4, pady=4)
        demo = dict(slide, layout=key)
        _dc_paint_slide(canvas, deck, demo, 0, total, footer, 236, 133)
        tk.Label(box, text=label, bg=DC_RIBBON, fg=DC_TEXT,
                 font=_f(8, True)).pack(anchor="w", padx=6, pady=(0, 4))
        for widget in (box, canvas):
            widget.bind("<Button-1>", lambda e, k=key:
                        (_dc_apply_layout_key(self, k), win.destroy()))
    ttk.Button(head, text="Fermer", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=8, pady=6)
    win.transient(self.root)
    win.focus_set()


def _dc_theme_dialog(self):
    deck = _dc_deck(self)
    if not deck:
        return
    win = tk.Toplevel(self.root)
    win.title("Thèmes")
    win.configure(bg=DC_RIBBON)
    win.geometry("840x640")
    head, right, accent = cb.brand_strip(
        win, "deckcraft", "Thèmes",
        "Huit thèmes originaux, comme dans Deckcraft", _f, bg=DC_RIBBON,
        border=DC_BORDER)
    head.pack(fill="x")
    holder = UI.ScrollFrame(win, bg=DC_SOFT, pad=10)
    holder.pack(fill="both", expand=True)
    grid = tk.Frame(holder.body, bg=DC_SOFT)
    grid.pack(fill="both", expand=True)
    slide = _dc_slide(self, deck) or dc.new_slide()
    total = len(deck.get("slides") or [])
    footer = _dc_company(self)
    current = deck.get("theme")
    for index, (key, theme) in enumerate(dc.THEMES.items()):
        box = tk.Frame(grid, bg=DC_RIBBON,
                       highlightbackground=DC_ORANGE if key == current
                       else DC_BORDER, highlightthickness=2 if key == current
                       else 1, cursor="hand2")
        box.grid(row=index // 3, column=index % 3, padx=7, pady=7, sticky="n")
        canvas = tk.Canvas(box, width=236, height=118, bg=DC_CANVAS,
                           highlightthickness=0, bd=0)
        canvas.pack(padx=4, pady=4)
        demo_deck = dict(deck, theme=key)
        _dc_paint_slide(canvas, demo_deck, slide, 0, total, footer, 236, 118)
        tk.Label(box, text=theme["label"], bg=DC_RIBBON, fg=DC_TEXT,
                 font=_f(8, True)).pack(anchor="w", padx=6, pady=(0, 4))
        for widget in (box, canvas):
            widget.bind("<Button-1>", lambda e, k=key:
                        (_dc_apply_theme(self, k), win.destroy()))
    ttk.Button(head, text="Fermer", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=8, pady=6)
    win.transient(self.root)
    win.focus_set()


# ---------------------------------------------------------------------------
# dessin
# ---------------------------------------------------------------------------
def _dc_paint_slide(canvas, deck, slide, index, total, footer, width, height,
                    pad=6):
    try:
        canvas.delete("all")
        canvas.configure(bg=DC_CANVAS)
        scale = min((width - 2 * pad) / dc.SLIDE_W,
                    (height - 2 * pad) / dc.SLIDE_H)
        ox = (width - dc.SLIDE_W * scale) / 2.0
        oy = (height - dc.SLIDE_H * scale) / 2.0
        canvas.create_rectangle(ox + 2, oy + 2, ox + dc.SLIDE_W * scale + 2,
                                oy + dc.SLIDE_H * scale + 2,
                                fill="#C3C8D0", outline="")
        _dc_draw_slide(canvas, deck, slide, index, total, footer, scale, ox, oy)
    except tk.TclError:
        pass


def _dc_draw_preview(self):
    canvas = getattr(self, "dc_canvas", None)
    if canvas is None:
        return
    try:
        if not canvas.winfo_exists():
            return
    except tk.TclError:
        return
    deck = _dc_deck(self)
    slide = _dc_slide(self, deck)
    canvas.delete("all")
    if not deck or slide is None:
        canvas.create_text(20, 20, anchor="nw",
                           text="Aucune présentation. Créez-en une dans "
                                "la bibliothèque.", fill=DC_MUTED,
                           font=_f(9))
        return
    width = max(120, canvas.winfo_width())
    height = max(80, canvas.winfo_height())
    margin = 26
    scale = min((width - 2 * margin) / dc.SLIDE_W,
                (height - 2 * margin) / dc.SLIDE_H)
    ox = (width - dc.SLIDE_W * scale) / 2.0
    oy = (height - dc.SLIDE_H * scale) / 2.0
    canvas.create_rectangle(ox + 4, oy + 4, ox + dc.SLIDE_W * scale + 4,
                            oy + dc.SLIDE_H * scale + 4,
                            fill="#C3C8D0", outline="")
    canvas.create_rectangle(ox, oy, ox + dc.SLIDE_W * scale,
                            oy + dc.SLIDE_H * scale,
                            fill="#FFFFFF", outline=DC_BORDER)
    total = len(deck.get("slides") or [])
    index = _dc_state_for(self)["slide"]
    _dc_draw_slide(canvas, deck, slide, index, total,
                        _dc_company(self), scale, ox, oy)
    state = _dc_state_for(self)
    if state.get("view") == "sorter":
        return
    caption = getattr(self, "dc_slide_caption", None)
    if caption is not None:
        transition = dc.TRANSITION_LABELS.get(slide.get("transition"), "Aucune")
        caption.configure(text="Diapositive %d sur %d · %s · Transition : %s"
                              % (index + 1, total,
                                 dc.LAYOUT_LABELS.get(slide.get("layout"),
                                                      "Contenu"), transition))


_FONT_CACHE = {}


def _dc_font(family, size, bold):
    key = (family, int(size), bool(bold))
    font = _FONT_CACHE.get(key)
    if font is None:
        font = tkfont.Font(family=family, size=max(3, int(size)),
                           weight="bold" if bold else "normal")
        _FONT_CACHE[key] = font
    return font


def _dc_fit_font(family, text, size, bold, max_width):
    """Réduit la police jusqu'à ce que la ligne tienne dans la diapositive."""
    size = max(3, int(round(size)))
    max_width = max(12, float(max_width))
    while size > 3:
        font = _dc_font(family, size, bold)
        if font.measure(str(text)) <= max_width:
            return size
        size -= 1
    return 3


def _dc_draw_slide(canvas, deck, slide, index, total, footer,
                   scale, ox, oy):
    family = UI.FONT
    show_numbers = deck.get("show_numbers", True)
    for op in dc.slide_ops(deck, slide, index, total, footer):
        if op[0] == "rect":
            _kind, x, y, w, h, fill = op
            canvas.create_rectangle(ox + x * scale, oy + y * scale,
                                    ox + (x + w) * scale, oy + (y + h) * scale,
                                    fill=fill, outline="")
        elif op[0] == "text":
            _kind, x, y, text, size, bold, color, anchor = op
            if not str(text or "").strip():
                continue
            if not show_numbers and anchor == "ne" and total and \
                    str(text).strip() == "%d / %d" % (index + 1, total):
                continue
            if anchor == "ne":
                available = max(12, (x - 16) * scale)
            elif anchor == "n":
                available = max(12, (dc.SLIDE_W - 24) * scale)
            else:
                available = max(12, (dc.SLIDE_W - x - 24) * scale)
            font_size = _dc_fit_font(family, text, size * scale, bold, available)
            canvas.create_text(ox + x * scale, oy + y * scale,
                               anchor=anchor, text=text, fill=color,
                               font=(family, font_size,
                                     "bold" if bold else "normal"))


# ---------------------------------------------------------------------------
# diaporama et présentateur
# ---------------------------------------------------------------------------
def _dc_present(self, from_current=True):
    deck = _dc_deck(self)
    if not deck or not deck.get("slides"):
        self.toast("Aucune diapositive à présenter.", "info")
        return
    self._dc_pull()
    win = tk.Toplevel(self.root)
    win.configure(bg="#05070C")
    win.title("Diaporama — %s" % deck.get("title", "Présentation"))
    try:
        win.attributes("-fullscreen", True)
    except tk.TclError:
        win.geometry("1200x700")
    canvas = tk.Canvas(win, bg="#05070C", highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)
    state = {"index": (_dc_state_for(self)["slide"] if from_current else 0)}
    total = len(deck.get("slides") or [])

    def draw(fade=False):
        canvas.delete("all")
        width = max(200, canvas.winfo_width())
        height = max(120, canvas.winfo_height())
        scale = min(width / dc.SLIDE_W, height / dc.SLIDE_H)
        ox = (width - dc.SLIDE_W * scale) / 2.0
        oy = (height - dc.SLIDE_H * scale) / 2.0
        slide = deck["slides"][state["index"]]
        _dc_draw_slide(canvas, deck, slide, state["index"], total,
                            _dc_company(self), scale, ox, oy)
        canvas.create_text(width - 20, height - 14, anchor="se",
                           text="%d / %d · Échap pour quitter"
                                % (state["index"] + 1, total),
                           fill="#8A94A3", font=_f(8))
        effect = slide.get("transition", "none")
        if fade and effect in ("fade", "morph", "zoom"):
            try:
                win.attributes("-alpha", 0.25)
                steps = [0.4, 0.55, 0.7, 0.85, 1.0]
                for step, alpha in enumerate(steps):
                    win.after(20 * (step + 1),
                              lambda a=alpha: _dc_set_alpha(win, a))
            except tk.TclError:
                pass

    def move(delta):
        new_index = max(0, min(total - 1, state["index"] + delta))
        if new_index != state["index"]:
            state["index"] = new_index
            draw(fade=True)

    def quit_show(_event=None):
        try:
            win.destroy()
        except tk.TclError:
            pass

    for sequence in ("<Right>", "<Down>", "<space>", "<Next>", "<Return>"):
        win.bind(sequence, lambda e: move(1))
    for sequence in ("<Left>", "<Up>", "<Prior>", "<BackSpace>"):
        win.bind(sequence, lambda e: move(-1))
    win.bind("<Escape>", quit_show)
    win.bind("<F5>", quit_show)
    canvas.bind("<Button-1>", lambda e: move(1))
    win.bind("<Configure>", lambda e: draw())
    win.focus_set()
    self.root.after(60, draw)
    return win


def _dc_set_alpha(win, alpha):
    try:
        win.attributes("-alpha", alpha)
    except tk.TclError:
        pass


def _dc_presenter(self):
    deck = _dc_deck(self)
    if not deck or not deck.get("slides"):
        self.toast("Aucune diapositive à présenter.", "info")
        return
    self._dc_pull()
    win = tk.Toplevel(self.root)
    win.title("Mode présentateur")
    win.configure(bg=DC_CHROME)
    win.geometry("1120x680")
    try:
        win.transient(self.root)
    except tk.TclError:
        pass
    head, right, accent = cb.brand_strip(
        win, "deckcraft", "Mode présentateur",
        "Notes, diapositive suivante et minuteur", _f, bg=DC_RIBBON,
        border=DC_BORDER)
    head.pack(fill="x")
    body = tk.Frame(win, bg=DC_CHROME)
    body.pack(fill="both", expand=True, padx=12, pady=8)
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(0, weight=1)
    main = tk.Frame(body, bg=DC_CHROME)
    main.grid(row=0, column=0, sticky="nsew")
    main.grid_columnconfigure(0, weight=1)
    canvas = tk.Canvas(main, bg=DC_CHROME, highlightthickness=0, bd=0,
                       height=380)
    canvas.grid(row=0, column=0, sticky="nsew")
    side = tk.Frame(body, bg=DC_RIBBON, width=280,
                    highlightbackground=DC_BORDER, highlightthickness=1)
    side.grid(row=0, column=1, sticky="nse", padx=(8, 0))
    side.grid_propagate(False)
    tk.Label(side, text="Diapositive suivante", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7, True)).pack(anchor="w", padx=8, pady=(8, 2))
    next_canvas = tk.Canvas(side, width=244, height=137, bg=DC_CANVAS,
                            highlightthickness=0, bd=0)
    next_canvas.pack(padx=8)
    tk.Label(side, text="Notes", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7, True)).pack(anchor="w", padx=8, pady=(10, 2))
    notes = tk.Text(side, height=10, bg="#FFFDF7", fg=DC_TEXT, relief="flat",
                    font=_f(8), wrap="word", padx=6, pady=4)
    notes.pack(fill="both", expand=True, padx=8)
    timer = tk.Label(side, text="00:00", bg=DC_RIBBON, fg=DC_ORANGE_DARK,
                     font=_f(18, True))
    timer.pack(anchor="w", padx=8, pady=(6, 2))
    tk.Label(side, text="⏱ Temps écoulé", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(6)).pack(anchor="w", padx=8, pady=(0, 8))
    nav = tk.Frame(main, bg=DC_CHROME)
    nav.grid(row=1, column=0, sticky="ew", pady=(6, 0))
    state = {"index": _dc_state_for(self)["slide"], "start": time.time()}
    total = len(deck.get("slides") or [])

    def draw():
        canvas.delete("all")
        width = max(200, canvas.winfo_width())
        height = max(120, canvas.winfo_height())
        scale = min((width - 16) / dc.SLIDE_W, (height - 16) / dc.SLIDE_H)
        ox = (width - dc.SLIDE_W * scale) / 2.0
        oy = (height - dc.SLIDE_H * scale) / 2.0
        slide = deck["slides"][state["index"]]
        canvas.create_rectangle(ox + 3, oy + 3, ox + dc.SLIDE_W * scale + 3,
                                oy + dc.SLIDE_H * scale + 3,
                                fill="#C3C8D0", outline="")
        _dc_draw_slide(canvas, deck, slide, state["index"], total,
                            _dc_company(self), scale, ox, oy)
        next_canvas.delete("all")
        if state["index"] + 1 < total:
            _dc_paint_slide(next_canvas, deck, deck["slides"][state["index"] + 1],
                            state["index"] + 1, total, _dc_company(self),
                            244, 137)
        else:
            next_canvas.create_text(122, 68, text="Fin de la présentation",
                                    fill=DC_MUTED, font=_f(8))
        notes.delete("1.0", "end")
        notes.insert("1.0", slide.get("note") or "Aucune note pour cette diapositive.")
        counter.configure(text="Diapositive %d sur %d"
                               % (state["index"] + 1, total))

    def move(delta):
        state["index"] = max(0, min(total - 1, state["index"] + delta))
        draw()

    def tick():
        elapsed = int(time.time() - state["start"])
        timer.configure(text="%02d:%02d" % (elapsed // 60, elapsed % 60))
        win.after(1000, tick)

    def close():
        try:
            win.destroy()
        except tk.TclError:
            pass

    counter = tk.Label(nav, text="", bg=DC_CHROME, fg=DC_TEXT, font=_f(9, True))
    counter.pack(side="left", padx=4)
    ttk.Button(nav, text="Diapositive précédente", style="Ghost.TButton",
               command=lambda: move(-1)).pack(side="left", padx=4)
    ttk.Button(nav, text="Diapositive suivante", style="DeckAccent.TButton",
               command=lambda: move(1)).pack(side="left", padx=4)
    ttk.Button(nav, text="Lancer le diaporama", style="Ghost.TButton",
               command=lambda: (close(), self._dc_present(True))).pack(
                   side="right", padx=4)
    win.bind("<Right>", lambda e: move(1))
    win.bind("<Left>", lambda e: move(-1))
    win.bind("<Escape>", lambda e: close())
    win.after(60, draw)
    win.after(1000, tick)
    win.focus_set()
    return win


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------
def _dc_export_pdf(self):
    deck = _dc_deck(self)
    if not deck:
        return
    self._dc_pull()
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter la présentation en PDF",
        defaultextension=".pdf",
        initialfile=(deck.get("title") or "presentation") + ".pdf",
        filetypes=[("PDF", "*.pdf")])
    if not path:
        return
    try:
        dc.export_pdf(deck, path, _dc_company(self))
        self.toast("Présentation exportée en PDF.", "ok")
    except Exception as exc:
        messagebox.showerror("Export PDF", str(exc), parent=self.root)


def _dc_export_pptx(self):
    deck = _dc_deck(self)
    if not deck:
        return
    self._dc_pull()
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter la présentation en PowerPoint",
        defaultextension=".pptx",
        initialfile=(deck.get("title") or "presentation") + ".pptx",
        filetypes=[("PowerPoint", "*.pptx")])
    if not path:
        return
    try:
        dc.export_pptx(deck, path, _dc_company(self))
        self.toast("Présentation exportée en .pptx.", "ok")
    except Exception as exc:
        messagebox.showerror("Export PowerPoint", str(exc), parent=self.root)


# ---------------------------------------------------------------------------
# barre d'état
# ---------------------------------------------------------------------------
def _dc_status_bar(self):
    status = getattr(self, "dc_status", None)
    if status is None:
        return
    UI.clear(status)
    deck = _dc_deck(self)
    total = len((deck or {}).get("slides") or [])
    index = _dc_state_for(self).get("slide", 0)
    left = tk.Frame(status, bg=DC_RIBBON)
    left.pack(side="left", padx=8)
    tk.Label(left, text="Diapositive %d sur %d" % (min(index + 1, max(1, total)),
                                                    max(1, total)),
             bg=DC_RIBBON, fg=DC_TEXT, font=_f(7)).pack(side="left", padx=(0, 14))
    tk.Label(left, text="Thème : %s" % dc.THEMES.get(
        (deck or {}).get("theme"), {}).get("label", "Nuit"),
        bg=DC_RIBBON, fg=DC_MUTED, font=_f(7)).pack(side="left", padx=(0, 14))
    tk.Label(left, text="Français (France)", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7)).pack(side="left", padx=(0, 14))
    tk.Label(left, text="16:9", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7)).pack(side="left")
    right = tk.Frame(status, bg=DC_RIBBON)
    right.pack(side="right", padx=6)
    tk.Label(right, text="100 %", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7)).pack(side="right", padx=4)
    tk.Label(right, text="Ajuster à la fenêtre", bg=DC_RIBBON, fg=DC_MUTED,
             font=_f(7)).pack(side="right", padx=4)


def deckcraft_shortcut_save(self):
    if self.screen == "deckcraft":
        self._dc_save(force=True)
        return "break"
    return None
