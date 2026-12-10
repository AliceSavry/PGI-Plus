# -*- coding: utf-8 -*-
"""Écran Tableur : classeurs, tableaux et bases de données.

Le module est greffé sur GestionPlusApp par `install`, comme wordcraft_ui.
La grille est dessinée sur un Canvas (une seule surface, pas des centaines
de widgets) : sélection, saisie au clavier, formules, formats, tri, totaux,
figeage et export .xlsx.
"""
from __future__ import annotations

import copy
import datetime as dt
import os
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import craft_brand as cb
import gridcraft as gc
import model

UI = None
GC_GREEN = "#147A40"
GC_GREEN_DARK = "#0E5A2E"
GC_GREEN_SOFT = "#E6F4EC"
ROW_H = 24
HEADER_H = 26
GUTTER = 48
DEFAULT_W = 104
RIBBONS = ("Fichier", "Accueil", "Insertion", "Dessin", "Mise en page",
           "Formules", "Données", "Révision", "Affichage", "Automatiser")


def _f(size=9, bold=False, italic=False):
    return UI._font(size, bold, italic)


def _elide(value, limit=34):
    value = str(value or "")
    return value if len(value) <= limit else value[:limit - 1] + "…"


def install(cls, module):
    global UI
    UI = module
    for name, value in list(globals().items()):
        if name.startswith("_gc_") or name in ("build_gridcraft", "open_gridcraft",
                                                "gridcraft_shortcut_save",
                                                "gridcraft_open_from_reminder"):
            setattr(cls, name, value)
    return cls


# ---------------------------------------------------------------------------
# état
# ---------------------------------------------------------------------------
def open_gridcraft(self, book_id=None):
    self.open_screen("gridcraft", {"book_id": book_id} if book_id else {})


def _gc_init(self):
    state = getattr(self, "_gc_state", None)
    if not isinstance(state, dict):
        state = {
            "book_id": None, "sheet": None, "sel": (1, 1), "anchor": (1, 1),
            "ribbon": "Accueil", "libtab": "classeurs", "show_formulas": False,
            "undo": [], "redo": [], "dirty": False, "search": "",
            "saved": "Enregistré",
        }
        self._gc_state = state
    state.setdefault("undo", [])
    state.setdefault("redo", [])
    state.setdefault("saved", "Enregistré")
    state.setdefault("library", None)
    books = gc.all_workbooks(self.dossier)
    if self.demo and not books:
        # Deux exemples seulement la première fois : le dossier de
        # démonstration montre un classeur de calcul et un suivi.
        for template in ("dashboard", "suivi", "budget"):
            book = gc.from_template(template)
            gc.add(self.dossier, book, save_now=False)
        books = gc.all_workbooks(self.dossier)
    wanted = (self.params or {}).get("book_id") if self.screen == "gridcraft" else None
    book = gc.get(self.dossier, wanted) if wanted else None
    if book is None:
        current = gc.get(self.dossier, state.get("book_id")) if state.get("book_id") else None
        book = current or (books[0] if books else None)
    if book is None:
        state["book_id"] = None
        state["sheet"] = None
        return state
    state["book_id"] = book.get("id")
    if state.get("sheet") not in (book.get("sheet_order") or []):
        state["sheet"] = (book.get("sheet_order") or [None])[0]
    return state


def _gc_book(self):
    state = getattr(self, "_gc_state", {}) or {}
    return gc.get(self.dossier, state.get("book_id")) if state.get("book_id") else None


def _gc_sheet(self):
    book = _gc_book(self)
    if not book:
        return None
    name = (self._gc_state or {}).get("sheet")
    return gc.sheet(book, name)


def _gc_ref(self):
    row, col = (self._gc_state or {}).get("sel") or (1, 1)
    return gc.cell_ref(row, col)


def _gc_range_ref(self):
    state = self._gc_state or {}
    r1, c1 = state.get("anchor") or (1, 1)
    r2, c2 = state.get("sel") or (1, 1)
    start = gc.cell_ref(min(r1, r2), min(c1, c2))
    end = gc.cell_ref(max(r1, r2), max(c1, c2))
    return start if start == end else "%s:%s" % (start, end)


def _gc_selected_cells(self):
    state = self._gc_state or {}
    r1, c1 = state.get("anchor") or (1, 1)
    r2, c2 = state.get("sel") or (1, 1)
    out = []
    for row in range(min(r1, r2), max(r1, r2) + 1):
        for col in range(min(c1, c2), max(c1, c2) + 1):
            out.append((row, col))
    return out


# ---------------------------------------------------------------------------
# écran
# ---------------------------------------------------------------------------
def build_gridcraft(self):
    state = _gc_init(self)
    if state.get("book_id") and not self._gc_state.get("sheet"):
        state["sheet"] = None
    outer = tk.Frame(self.content, bg=UI.BG)
    outer.pack(fill="both", expand=True)
    tk.Frame(outer, bg=GC_GREEN, height=3).pack(fill="x")
    head = tk.Frame(outer, bg=UI.BG)
    head.pack(fill="x", padx=14, pady=(6, 3))
    left = tk.Frame(head, bg=UI.BG)
    left.pack(side="left")
    icon = tk.Canvas(left, width=38, height=38, bg=UI.BG,
                     highlightthickness=0, bd=0)
    icon.pack(side="left", padx=(0, 7))
    cb.draw_tile(icon, "gridcraft", 2, 2, 34, bg=UI.BG)
    names = tk.Frame(left, bg=UI.BG)
    names.pack(side="left")
    name_row = tk.Frame(names, bg=UI.BG)
    name_row.pack(anchor="w")
    tk.Label(name_row, text="GridCraft", bg=UI.BG, fg=UI.TEXT,
             font=_f(17, True)).pack(side="left")
    tk.Label(name_row, text="  par ArtCraft", bg=UI.BG, fg=GC_GREEN,
             font=_f(7, True)).pack(side="left", pady=(5, 0))
    tk.Label(names, text=("Tableurs et bases de données — formules, tableaux, "
                          "tri, totaux et export Excel .xlsx"),
             bg=UI.BG, fg=UI.MUTED, font=_f(8)).pack(anchor="w")
    right = tk.Frame(head, bg=UI.BG)
    right.pack(side="right", pady=3)
    UI.badge(right, "XLSX", UI.GREEN, size=8).pack(side="left", padx=4)
    ttk.Button(right, text="Ouvrir…", style="Ghost.TButton",
               command=self._gc_open_from_computer).pack(side="left", padx=3)
    ttk.Button(right, text="Panneaux", style="Ghost.TButton",
               command=self._gc_panels_menu).pack(side="left", padx=3)
    ttk.Button(right, text="Exporter", style="Ghost.TButton",
               command=self._gc_export_book).pack(side="left", padx=3)
    ttk.Button(right, text="Nouveau", style="Accent.TButton",
               command=self._gc_new_dialog).pack(side="left", padx=(5, 0))

    body = tk.Frame(outer, bg=UI.BG)
    body.pack(fill="both", expand=True, padx=14, pady=(0, 6))
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(1, weight=1, minsize=520)
    library = UI.card(body)
    library.grid(row=0, column=0, sticky="nsw", padx=(0, 7))
    library.configure(width=232)
    library.grid_propagate(False)
    editor = UI.card(body)
    editor.grid(row=0, column=1, sticky="nsew")
    self.gc_library = library
    self.gc_editor_card = editor
    self.gc_body = body
    _gc_build_library(self, library)
    _gc_build_editor(self, editor)
    body.bind("<Configure>", lambda e: _gc_apply_layout(self, e.width), add="+")
    self.root.after(60, lambda: _gc_apply_layout(self))


def _gc_panels_menu(self):
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    state = self._gc_state
    menu.add_checkbutton(label="Bibliothèque des classeurs",
                         command=lambda: _gc_toggle_library(self),
                         variable=tk.BooleanVar(value=state.get("library") is not False))
    try:
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
    finally:
        menu.grab_release()


def _gc_toggle_library(self):
    state = self._gc_state
    current = state.get("library")
    if current is None:
        current = True
    state["library"] = not current
    _gc_apply_layout(self)


def _gc_apply_layout(self, width=None):
    body = getattr(self, "gc_body", None)
    library = getattr(self, "gc_library", None)
    if body is None or library is None:
        return
    try:
        if not body.winfo_exists() or not library.winfo_exists():
            return
        if width is None:
            width = body.winfo_width()
        show = self._gc_state.get("library")
        if show is None:
            show = width >= 1020
        if show and not library.winfo_ismapped():
            library.grid()
        elif not show:
            library.grid_remove()
    except tk.TclError:
        return


# ---------------------------------------------------------------------------
# bibliothèque
# ---------------------------------------------------------------------------
def _gc_build_library(self, card):
    UI.clear(card)
    state = self._gc_state
    top = tk.Frame(card, bg=UI.CARD)
    top.pack(fill="x", padx=11, pady=(10, 4))
    tk.Label(top, text="Bibliothèque", bg=UI.CARD, fg=UI.TEXT,
             font=_f(11, True)).pack(side="left")
    count = len(gc.all_workbooks(self.dossier))
    UI.badge(top, str(count), UI.BLUE, size=7).pack(side="right")
    search = tk.Frame(card, bg=UI.CARD)
    search.pack(fill="x", padx=10, pady=(2, 5))
    self.gc_search_var = tk.StringVar(value=state.get("search", ""))
    entry = ttk.Entry(search, textvariable=self.gc_search_var, font=_f(8))
    entry.pack(fill="x")
    entry.insert(0, "")
    self.gc_search_var.trace_add("write", lambda *_: self._gc_refresh_library())
    tabs = tk.Frame(card, bg=UI.CARD)
    tabs.pack(fill="x", padx=9, pady=(0, 4))
    self.gc_lib_tabs = {}
    for key, label in (("classeurs", "Classeurs"), ("bases", "Bases"),
                       ("modeles", "Modèles")):
        active = state.get("libtab") == key
        b = tk.Label(tabs, text=label, bg=GC_GREEN_SOFT if active else UI.CARD,
                     fg=GC_GREEN_DARK if active else UI.MUTED,
                     font=_f(8, active), padx=8, pady=3, cursor="hand2")
        b.pack(side="left", padx=(0, 2))
        b.bind("<Button-1>", lambda e, k=key: self._gc_set_libtab(k))
        self.gc_lib_tabs[key] = b
    self.gc_list_holder = UI.ScrollFrame(card, bg=UI.CARD, pad=0)
    self.gc_list_holder.pack(fill="both", expand=True, padx=3, pady=(0, 3))
    self.gc_book_rows = []
    _gc_refresh_library(self)
    bottom = tk.Frame(card, bg=UI.CARD)
    bottom.pack(fill="x", padx=9, pady=(2, 9))
    ttk.Button(bottom, text="Nouveau", style="Accent.TButton",
               command=self._gc_new_dialog).pack(side="left", fill="x",
                                                expand=True, padx=(0, 3))
    ttk.Button(bottom, text="Ouvrir", style="Ghost.TButton",
               command=self._gc_open_from_computer).pack(side="left")


def _gc_set_libtab(self, key):
    self._gc_state["libtab"] = key
    for name, widget in (getattr(self, "gc_lib_tabs", {}) or {}).items():
        active = name == key
        widget.configure(bg=GC_GREEN_SOFT if active else UI.CARD,
                         fg=GC_GREEN_DARK if active else UI.MUTED,
                         font=_f(8, active))
    _gc_refresh_library(self)


def _gc_refresh_library(self):
    holder = getattr(self, "gc_list_holder", None)
    if holder is None:
        return
    UI.clear(holder.body)
    self.gc_book_rows = []
    state = self._gc_state
    query = (state.get("search") or "").strip().lower()
    tab = state.get("libtab") or "classeurs"
    if tab == "modeles":
        for template in gc.TEMPLATES:
            row = tk.Frame(holder.body, bg=UI.CARD, cursor="hand2")
            row.pack(fill="x", padx=3, pady=1)
            icon = tk.Canvas(row, width=25, height=34, bg=UI.CARD,
                             highlightthickness=0)
            icon.pack(side="left", padx=(2, 3))
            UI.draw_icon(icon, "grid", 12, 17, 14, UI.ORANGE_DARK)
            box = tk.Frame(row, bg=UI.CARD)
            box.pack(side="left", fill="x", expand=True, pady=3)
            tk.Label(box, text=template["name"], bg=UI.CARD, fg=UI.TEXT,
                     font=_f(8, True), anchor="w").pack(anchor="w")
            tk.Label(box, text=template["description"], bg=UI.CARD, fg=UI.MUTED,
                     font=_f(7), anchor="w", wraplength=170,
                     justify="left").pack(anchor="w")
            for widget in (row, box, *box.winfo_children(), icon):
                widget.bind("<Button-1>",
                            lambda e, tid=template["id"]: self._gc_new_from_template(tid))
            self.gc_book_rows.append(row)
        return
    books = gc.all_workbooks(self.dossier)
    books = [b for b in books if (b.get("kind") == "base") == (tab == "bases")]
    if query:
        books = [b for b in books
                 if query in str(b.get("name") or "").lower()
                 or query in str(b.get("partner_name") or "").lower()
                 or any(query in str(n).lower() for n in (b.get("sheet_order") or []))]
    if not books:
        box = tk.Frame(holder.body, bg=UI.CARD)
        box.pack(fill="both", expand=True, padx=14, pady=24)
        tk.Label(box, text="Aucun classeur", bg=UI.CARD, fg=UI.TEXT,
                 font=_f(9, True)).pack(anchor="w")
        tk.Label(box, text=("Créez un classeur vierge, partez d'un modèle ou "
                            "générez une base depuis le dossier."),
                 bg=UI.CARD, fg=UI.MUTED, font=_f(8), wraplength=185,
                 justify="left").pack(anchor="w", pady=(3, 8))
        ttk.Button(box, text="Nouveau classeur", style="Ghost.TButton",
                   command=self._gc_new_dialog).pack(anchor="w")
        return
    current = state.get("book_id")
    for book in books:
        active = book.get("id") == current
        bg = GC_GREEN_SOFT if active else UI.CARD
        row = tk.Frame(holder.body, bg=bg, cursor="hand2",
                       highlightbackground=UI.BORDER, highlightthickness=1)
        row.pack(fill="x", padx=2, pady=1)
        icon = tk.Canvas(row, width=25, height=44, bg=bg, highlightthickness=0)
        icon.pack(side="left", padx=(2, 2))
        UI.draw_icon(icon, "grid", 12, 22, 14,
                     GC_GREEN_DARK if active else "#5C7187")
        box = tk.Frame(row, bg=bg)
        box.pack(side="left", fill="x", expand=True, pady=3)
        tk.Label(box, text=_elide(book.get("name") or "Classeur", 28), bg=bg,
                 fg=GC_GREEN_DARK if active else UI.TEXT,
                 font=_f(8, True), anchor="w").pack(anchor="w")
        sheets = len(book.get("sheet_order") or [])
        kind = "Base de données" if book.get("kind") == "base" else "Classeur"
        meta = "%s · %d feuille%s" % (kind, sheets, "s" if sheets > 1 else "")
        if book.get("source", {}).get("type") == "database":
            meta = "Base · %d tables" % sheets
        tk.Label(box, text=meta, bg=bg, fg=UI.MUTED, font=_f(7),
                 anchor="w").pack(anchor="w")
        if book.get("partner_name"):
            tk.Label(box, text="Tiers : " + _elide(book.get("partner_name"), 24),
                     bg=bg, fg=UI.BLUE, font=_f(7, True),
                     anchor="w").pack(anchor="w")
        tk.Label(box, text=_elide(book.get("updated", "").replace("T", " ")[:16], 20),
                 bg=bg, fg="#8A9AAB", font=_f(6), anchor="w").pack(anchor="w")
        for widget in (row, box, *box.winfo_children(), icon):
            widget.bind("<Button-1>", lambda e, bid=book.get("id"): self._gc_open_book(bid))
            widget.bind("<Button-3>", lambda e, bid=book.get("id"): self._gc_context_menu(e, bid))
        self.gc_book_rows.append(row)


def _gc_open_book(self, book_id):
    if not gc.get(self.dossier, book_id):
        return
    self._gc_state["book_id"] = book_id
    book = gc.get(self.dossier, book_id)
    self._gc_state["sheet"] = (book.get("sheet_order") or [None])[0]
    self._gc_state["sel"] = (1, 1)
    self._gc_state["anchor"] = (1, 1)
    self._gc_state["undo"] = []
    self._gc_state["redo"] = []
    if self.screen != "gridcraft":
        self.open_screen("gridcraft", {"book_id": book_id})
        return
    self.params = {"book_id": book_id}
    _gc_refresh_library(self)
    self._render_content()


def _gc_context_menu(self, event, book_id):
    book = gc.get(self.dossier, book_id)
    if not book:
        return
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    menu.add_command(label="Ouvrir", command=lambda: self._gc_open_book(book_id))
    menu.add_command(label="Renommer…", command=lambda: self._gc_rename_book(book_id))
    menu.add_command(label="Lier à un client ou fournisseur…",
                     command=lambda: self._gc_link_partner(book_id))
    if book.get("partner_name"):
        menu.add_command(label="Retirer le lien",
                         command=lambda: self._gc_clear_partner(book_id))
    menu.add_command(label="Dupliquer", command=lambda: self._gc_duplicate_book(book_id))
    menu.add_separator()
    menu.add_command(label="Exporter en .xlsx…",
                     command=lambda: self._gc_export_book(book_id))
    if _gc_can_update_clients(self, book):
        menu.add_command(label="Mettre à jour la base clients…",
                         command=lambda: self._gc_update_clients_dialog(book_id))
    if (book.get("source") or {}).get("type") == "database":
        menu.add_command(label="Actualiser depuis le dossier",
                         command=lambda: self._gc_refresh_database(book_id))
    menu.add_separator()
    menu.add_command(label="Supprimer…", command=lambda: self._gc_delete_book(book_id))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


# ---------------------------------------------------------------------------
# éditeur
# ---------------------------------------------------------------------------
def _gc_build_editor(self, card):
    UI.clear(card)
    book = _gc_book(self)
    if not book:
        box = tk.Frame(card, bg=UI.CARD)
        box.pack(fill="both", expand=True, padx=28, pady=34)
        tk.Label(box, text="Aucun classeur ouvert", bg=UI.CARD, fg=UI.TEXT,
                 font=_f(12, True)).pack(anchor="w")
        tk.Label(box, text=("Créez un classeur, partez d'un modèle ou générez "
                            "des tables depuis les données du dossier."),
                 bg=UI.CARD, fg=UI.MUTED, font=_f(9), wraplength=460,
                 justify="left").pack(anchor="w", pady=(4, 12))
        ttk.Button(box, text="Nouveau classeur", style="Accent.TButton",
                   command=self._gc_new_dialog).pack(anchor="w")
        ttk.Button(box, text="Base de données…", style="Ghost.TButton",
                   command=self._gc_database_dialog).pack(anchor="w", pady=4)
        return
    self.gc_editor_card = card
    # -- en-tête du classeur -------------------------------------------------
    top = tk.Frame(card, bg=UI.CARD)
    top.pack(fill="x", padx=10, pady=(7, 2))
    left = tk.Frame(top, bg=UI.CARD)
    left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text=book.get("name") or "Classeur", bg=UI.CARD, fg=UI.TEXT,
             font=_f(11, True), anchor="w").pack(side="left")
    kind = "Base de données" if book.get("kind") == "base" else "Classeur"
    UI.badge(left, kind, UI.BLUE, size=7).pack(side="left", padx=7)
    if book.get("partner_name"):
        UI.badge(left, "Tiers : " + _elide(book.get("partner_name"), 26),
                 UI.ORANGE_DARK, size=7).pack(side="left", padx=2)
    self.gc_saved_label = tk.Label(left, text=self._gc_state.get("saved", "Enregistré"),
                                   bg=UI.CARD, fg=UI.MUTED, font=_f(7))
    self.gc_saved_label.pack(side="left", padx=4)
    right = tk.Frame(top, bg=UI.CARD)
    right.pack(side="right")
    # Le bouton qui manquait : écrire dans le dossier les fiches clients
    # modifiées dans la feuille, au lieu de seulement enregistrer le classeur.
    if _gc_can_update_clients(self, book):
        ttk.Button(right, text="Mettre à jour la base",
                   style="Accent.TButton",
                   command=lambda: self._gc_update_clients_dialog(book.get("id"))).pack(
            side="left", padx=(2, 5))
    if (book.get("source") or {}).get("type") == "database":
        ttk.Button(right, text="Actualiser", style="Ghost.TButton",
                   command=lambda: self._gc_refresh_database(book.get("id"))).pack(
            side="left", padx=2)
    ttk.Button(right, text="Renommer", style="Ghost.TButton",
               command=lambda: self._gc_rename_book(book.get("id"))).pack(
        side="left", padx=2)
    ttk.Button(right, text="Enregistrer", style="Ghost.TButton",
               command=lambda: self._gc_save_book(force=True)).pack(side="left", padx=2)
    # Le pied est réservé avant la grille pour rester visible en petite fenêtre.
    footer_host = tk.Frame(card, bg=UI.CARD)
    footer_host.pack(fill="x", side="bottom")
    self.gc_footer_host = footer_host
    # -- onglets de feuilles ------------------------------------------------
    tabs = tk.Frame(card, bg=UI.CARD)
    tabs.pack(fill="x", padx=9, pady=(2, 0))
    self.gc_sheet_tabs = tabs
    _gc_sheet_tabs(self)
    # -- ruban --------------------------------------------------------------
    ribbon = tk.Frame(card, bg=UI.CARD)
    ribbon.pack(fill="x", padx=9, pady=(2, 0))
    self.gc_ribbon = ribbon
    tabs_row = UI.ScrollRow(ribbon, bg=UI.CARD, height=32)
    tabs_row.pack(fill="x")
    self.gc_ribbon_tabs_holder = tabs_row.body
    _gc_ribbon_tabs(self)
    body = UI.ScrollRow(ribbon, bg=UI.CARD, height=86)
    body.pack(fill="x")
    self.gc_ribbon_holder = body
    self.gc_ribbon_body = body.body
    _gc_ribbon_body(self)
    # -- barre de formule ---------------------------------------------------
    bar = tk.Frame(card, bg=UI.CARD_ALT, highlightbackground=UI.BORDER,
                   highlightthickness=1)
    bar.pack(fill="x", padx=9, pady=(3, 0))
    tk.Label(bar, text="Nom", bg=UI.CARD_ALT, fg=UI.MUTED, font=_f(7)).pack(
        side="left", padx=(6, 2))
    self.gc_name_var = tk.StringVar(value=_gc_ref(self))
    self.gc_name_entry = ttk.Entry(bar, textvariable=self.gc_name_var, width=10,
                                   font=_f(8, True))
    self.gc_name_entry.pack(side="left", padx=(0, 6), pady=3)
    self.gc_name_entry.bind("<Return>", self._gc_name_commit)
    # Saisie directe : le bouton ouvre le même éditeur que la frappe et le
    # double-clic, pour que la cellule ne semble jamais en lecture seule.
    ttk.Button(bar, text="Saisir…", width=8, style="Ghost.TButton",
               command=lambda: self._gc_start_edit()).pack(side="left", padx=(0, 6))
    tk.Label(bar, text="fx", bg=UI.CARD_ALT, fg=UI.ORANGE_DARK,
             font=_f(10, True)).pack(side="left", padx=(2, 3))
    self.gc_formula_var = tk.StringVar()
    self.gc_formula_entry = ttk.Entry(bar, textvariable=self.gc_formula_var,
                                      font=("Consolas", 9))
    self.gc_formula_entry.pack(side="left", fill="x", expand=True, padx=(0, 6), pady=3)
    self.gc_formula_entry.bind("<Return>", self._gc_formula_commit)
    self.gc_formula_entry.bind("<Escape>", lambda e: self._gc_sync_formula())
    ttk.Button(bar, text="✓", width=2, style="Ghost.TButton",
               command=self._gc_formula_commit).pack(side="right", padx=(0, 5))
    # -- grille -------------------------------------------------------------
    grid_wrap = tk.Frame(card, bg=UI.CARD)
    grid_wrap.pack(fill="both", expand=True, padx=9, pady=(3, 4))
    grid_wrap.grid_rowconfigure(0, weight=1)
    grid_wrap.grid_columnconfigure(0, weight=1)
    self.gc_canvas = tk.Canvas(grid_wrap, bg=UI.WHITE, highlightthickness=0,
                               bd=0, takefocus=True)
    self.gc_canvas.grid(row=0, column=0, sticky="nsew")
    self.gc_vsb = ttk.Scrollbar(grid_wrap, orient="vertical",
                                command=self._gc_yview)
    self.gc_vsb.grid(row=0, column=1, sticky="ns")
    self.gc_hsb = ttk.Scrollbar(grid_wrap, orient="horizontal",
                                command=self._gc_xview)
    self.gc_hsb.grid(row=1, column=0, sticky="ew")
    self._gc_scroll_y = 0
    self._gc_scroll_x = 0
    self._gc_fonts = {}
    self._gc_edit = None
    self._gc_config_canvas(self.gc_canvas)
    # -- pied ---------------------------------------------------------------
    foot = tk.Frame(footer_host, bg=UI.CARD)
    foot.pack(fill="x", padx=10, pady=(0, 3))
    self.gc_foot = tk.Label(foot, text="", bg=UI.CARD, fg=UI.MUTED,
                            font=_f(7), anchor="w")
    self.gc_foot.pack(side="left", fill="x", expand=True)
    tk.Label(foot, text=("Tapez directement dans une cellule · double-clic ou "
                         "F2 pour modifier · Ctrl+S enregistrer"),
             bg=UI.CARD, fg="#93A3B4", font=_f(7)).pack(side="right")
    actions = tk.Frame(footer_host, bg=UI.CARD)
    actions.pack(fill="x", padx=8, pady=(0, 6))
    row1 = tk.Frame(actions, bg=UI.CARD)
    row1.pack(fill="x")
    row2 = tk.Frame(actions, bg=UI.CARD)
    row2.pack(fill="x")
    ttk.Button(row1, text="Enregistrer", style="Accent.TButton",
               command=lambda: self._gc_save_book(force=True)).pack(side="right", padx=3, pady=1)
    ttk.Button(row1, text="Enregistrer et nouveau", style="Ghost.TButton",
               command=self._gc_save_and_new).pack(side="right", padx=3, pady=1)
    ttk.Button(row2, text="Enregistrer et fermer", style="Ghost.TButton",
               command=self._gc_save_and_close).pack(side="right", padx=3, pady=1)
    ttk.Button(row2, text="Annuler les modifications", style="Ghost.TButton",
               command=self._gc_cancel_edits).pack(side="right", padx=3, pady=1)
    self._gc_after_build()


def _gc_after_build(self):
    _gc_sync_formula(self)
    self.gc_canvas.after(20, lambda: _gc_draw(self))
    if hasattr(self, "gc_canvas"):
        self.gc_canvas.focus_set()


def _gc_sheet_tabs(self):
    holder = getattr(self, "gc_sheet_tabs", None)
    book = _gc_book(self)
    if holder is None or not book:
        return
    UI.clear(holder)
    state = self._gc_state
    for name in book.get("sheet_order") or []:
        active = name == state.get("sheet")
        bg = GC_GREEN_SOFT if active else UI.CARD_ALT
        fg = GC_GREEN_DARK if active else UI.TEXT
        tab = tk.Frame(holder, bg=bg, cursor="hand2",
                       highlightbackground=UI.BORDER, highlightthickness=1)
        tab.pack(side="left", padx=(0, 2), pady=(0, 1))
        lbl = tk.Label(tab, text=_elide(name, 18), bg=bg, fg=fg,
                       font=_f(8, active), padx=9, pady=3)
        lbl.pack()
        for widget in (tab, lbl):
            widget.bind("<Button-1>", lambda e, n=name: self._gc_select_sheet(n))
            widget.bind("<Button-3>", lambda e, n=name: self._gc_sheet_menu(e, n))
    plus = tk.Label(holder, text="+", bg=UI.CARD, fg=UI.MUTED,
                    font=_f(11, True), padx=7, cursor="hand2")
    plus.pack(side="left", padx=2)
    plus.bind("<Button-1>", lambda e: self._gc_add_sheet())


def _gc_ribbon_tabs(self):
    holder = getattr(self, "gc_ribbon_tabs_holder", None)
    if holder is None:
        return
    UI.clear(holder)
    tabs = tk.Frame(holder, bg=UI.CARD)
    tabs.pack(fill="x")
    state = self._gc_state
    for name in RIBBONS:
        active = state.get("ribbon") == name
        box = tk.Frame(tabs, bg=UI.CARD)
        box.pack(side="left")
        lbl = tk.Label(box, text=name, bg=UI.CARD, fg=GC_GREEN_DARK if active else UI.MUTED,
                       font=_f(8, active), padx=9, pady=4, cursor="hand2")
        lbl.pack()
        line = tk.Frame(box, bg=GC_GREEN if active else UI.CARD, height=2)
        line.pack(fill="x")
        lbl.bind("<Button-1>", lambda e, n=name: self._gc_set_ribbon(n))


def _gc_set_ribbon(self, name):
    self._gc_state["ribbon"] = name
    _gc_ribbon_tabs(self)
    _gc_ribbon_body(self)


def _gc_button(self, parent, text, command, tip="", bold=False, width=None,
               style="Ghost.TButton"):
    button = ttk.Button(parent, text=text, style=style, command=command,
                        width=width or 0)
    button.pack(side="left", padx=1, pady=2)
    if tip:
        UI.tooltip(button, tip)
    return button


def _gc_group(self, parent, label, builder):
    outer = tk.Frame(parent, bg=UI.CARD)
    outer.pack(side="left", fill="y", padx=(5, 6))
    line = tk.Frame(outer, bg=UI.BORDER)
    line.pack(side="left", fill="y", padx=(0, 5))
    box = tk.Frame(outer, bg=UI.CARD)
    box.pack(side="left", fill="y")
    row = tk.Frame(box, bg=UI.CARD)
    row.pack(fill="x")
    builder(row)
    tk.Label(box, text=label, bg=UI.CARD, fg="#9AA9B8", font=_f(6)).pack(
        anchor="w", pady=(0, 1))


def _gc_ribbon_body(self):
    holder = getattr(self, "gc_ribbon_body", None)
    if holder is None:
        return
    UI.clear(holder)
    name = self._gc_state.get("ribbon") or "Accueil"
    if name == "Fichier":
        _gc_group(self, holder, "Classeur", lambda row: (
            _gc_button(self, row, "Ouvrir un fichier…", self._gc_open_from_computer,
                       "Ouvrir un .xlsx, .csv ou .tsv de l'ordinateur", bold=True),
            _gc_button(self, row, "Nouveau classeur…", self._gc_new_dialog,
                       "Nouveau classeur vide ou depuis un modèle"),
            _gc_button(self, row, "Enregistrer", lambda: self._gc_save_book(force=True),
                       "Enregistrer dans la base")))
        _gc_group(self, holder, "Base", lambda row: (
            _gc_button(self, row, "Base de données…", self._gc_database_dialog,
                       "Créer une base depuis le dossier"),
            _gc_button(self, row, "Lier à un tiers…", self._gc_link_partner_any,
                       "Rattacher ce classeur à un client ou à un fournisseur"),
            _gc_button(self, row, "Retirer le lien", self._gc_clear_partner_current,
                       "Retirer le client ou le fournisseur lié")))
        _gc_group(self, holder, "Export", lambda row: (
            _gc_button(self, row, "Excel .xlsx", self._gc_export_book,
                       "Exporter ce classeur"),
            _gc_button(self, row, "Toutes les bases", self._gc_export_all,
                       "Exporter toutes les tables du dossier")))
        return
    if name == "Accueil":
        _gc_group(self, holder, "Presse-papiers", lambda row: (
            _gc_button(self, row, "Coller", self._gc_paste, "Coller (Ctrl+V)"),
            _gc_button(self, row, "Couper", self._gc_cut, "Couper (Ctrl+X)"),
            _gc_button(self, row, "Copier", self._gc_copy, "Copier (Ctrl+C)")))
        _gc_group(self, holder, "Police", lambda row: (
            self._gc_font_combo(row),
            _gc_button(self, row, "G", lambda: self._gc_toggle("bold"), "Gras (Ctrl+B)"),
            _gc_button(self, row, "I", lambda: self._gc_toggle("italic"), "Italique"),
            _gc_button(self, row, "S", lambda: self._gc_toggle("underline"),
                       "Souligné"),
            _gc_button(self, row, "A", self._gc_text_color, "Couleur du texte"),
            _gc_button(self, row, "▨", self._gc_fill_color, "Couleur de fond")))
        _gc_group(self, holder, "Alignement", lambda row: (
            _gc_button(self, row, "◧", lambda: self._gc_align("left"), "Aligner à gauche"),
            _gc_button(self, row, "▣", lambda: self._gc_align("center"), "Centrer"),
            _gc_button(self, row, "◨", lambda: self._gc_align("right"), "Aligner à droite"),
            _gc_button(self, row, "↵", self._gc_toggle_wrap, "Renvoyer à la ligne"),
            _gc_button(self, row, "☰", lambda: self._gc_align(""), "Alignement par défaut")))
        _gc_group(self, holder, "Nombre", lambda row: (
            _gc_button(self, row, "€", lambda: self._gc_format("money"), "Format monétaire"),
            _gc_button(self, row, "%", lambda: self._gc_format("percent"), "Pourcentage"),
            _gc_button(self, row, "0,00", lambda: self._gc_format("number"), "Nombre à 2 décimales"),
            _gc_button(self, row, "0", lambda: self._gc_format("integer"), "Nombre entier"),
            _gc_button(self, row, "Date", lambda: self._gc_format("date"), "Date JJ/MM/AAAA"),
            _gc_button(self, row, "Texte", lambda: self._gc_format("text"), "Texte")))
        _gc_group(self, holder, "Styles", lambda row: (
            _gc_button(self, row, "Tableau", self._gc_make_table, "Créer un tableau nommé"),
            _gc_button(self, row, "Totaux", self._gc_table_totals, "Ligne de totaux"),
            _gc_button(self, row, "Retirer", self._gc_clear_table, "Retirer le style de tableau")))
        _gc_group(self, holder, "Cellules", lambda row: (
            _gc_button(self, row, "+ Ligne", lambda: self._gc_insert_row(1), "Insérer une ligne"),
            _gc_button(self, row, "+ Colonne", lambda: self._gc_insert_col(1), "Insérer une colonne"),
            _gc_button(self, row, "- Ligne", self._gc_delete_row, "Supprimer la ligne"),
            _gc_button(self, row, "- Col.", self._gc_delete_col, "Supprimer la colonne"),
            _gc_button(self, row, "Effacer", self._gc_clear_contents, "Effacer le contenu")))
        _gc_group(self, holder, "Édition", lambda row: (
            _gc_button(self, row, "Trier A→Z", lambda: self._gc_sort(False), "Trier la colonne"),
            _gc_button(self, row, "Trier Z→A", lambda: self._gc_sort(True), "Trier à l'envers"),
            _gc_button(self, row, "Rechercher…", lambda: self._gc_find_replace(False),
                       "Rechercher une valeur"),
            _gc_button(self, row, "Remplacer…", lambda: self._gc_find_replace(True),
                       "Rechercher et remplacer")))
    elif name == "Insertion":
        _gc_group(self, holder, "Tableau", lambda row: (
            _gc_button(self, row, "Créer un tableau", self._gc_make_table, "Styler et nommer le tableau"),
            _gc_button(self, row, "Totaux", self._gc_table_totals, "Ajouter la ligne de totaux"),
            _gc_button(self, row, "Retirer", self._gc_clear_table, "Retirer le style de tableau")))
        _gc_group(self, holder, "Lignes et colonnes", lambda row: (
            _gc_button(self, row, "+ Ligne", lambda: self._gc_insert_row(1), "Insérer une ligne"),
            _gc_button(self, row, "+ Colonne", lambda: self._gc_insert_col(1), "Insérer une colonne"),
            _gc_button(self, row, "- Ligne", lambda: self._gc_delete_row(), "Supprimer la ligne"),
            _gc_button(self, row, "- Colonne", lambda: self._gc_delete_col(), "Supprimer la colonne")))
        _gc_group(self, holder, "Feuille", lambda row: (
            _gc_button(self, row, "+ Feuille", self._gc_add_sheet, "Nouvelle feuille"),
            _gc_button(self, row, "Renommer", lambda: self._gc_rename_sheet(self._gc_state.get("sheet")),
                       "Renommer la feuille"),
            _gc_button(self, row, "Dupliquer", lambda: self._gc_duplicate_sheet(self._gc_state.get("sheet")),
                       "Dupliquer la feuille")))
        _gc_group(self, holder, "Fichier", lambda row: (
            _gc_button(self, row, "Ouvrir un fichier…", self._gc_open_from_computer,
                       "Importer un .xlsx, .csv ou .tsv"),
            _gc_button(self, row, "Importer CSV", self._gc_import_csv,
                       "Importer un fichier CSV")))
    elif name == "Dessin":
        _gc_group(self, holder, "Couleurs", lambda row: (
            _gc_button(self, row, "Remplissage", self._gc_fill_color, "Couleur de fond"),
            _gc_button(self, row, "Texte", self._gc_text_color, "Couleur du texte"),
            _gc_button(self, row, "Bordure", self._gc_border_color, "Couleur de bordure"),
            _gc_button(self, row, "Effacer les couleurs", self._gc_clear_colors,
                       "Retirer les couleurs et bordures")))
        _gc_group(self, holder, "Mise en valeur", lambda row: (
            _gc_button(self, row, "Souligner", lambda: self._gc_toggle("underline"), "Souligné"),
            _gc_button(self, row, "Gras", lambda: self._gc_toggle("bold"), "Gras"),
            _gc_button(self, row, "Italique", lambda: self._gc_toggle("italic"), "Italique")))
        _gc_group(self, holder, "Effacer", lambda row: (
            _gc_button(self, row, "Format", self._gc_clear_format, "Effacer les formats"),
            _gc_button(self, row, "Contenu", self._gc_clear_contents, "Effacer le contenu")))
    elif name == "Mise en page":
        _gc_group(self, holder, "Colonnes et lignes", lambda row: (
            _gc_button(self, row, "Ajuster les colonnes", self._gc_autofit,
                       "Ajuster à la largeur du contenu"),
            _gc_button(self, row, "Figer (Excel)", self._gc_freeze,
                       "Fige la première ligne à l'ouverture dans Excel"),
            _gc_button(self, row, "Grille", self._gc_redraw, "Redessiner la grille")))
        _gc_group(self, holder, "Feuilles", lambda row: (
            _gc_button(self, row, "Renommer", lambda: self._gc_rename_sheet(self._gc_state.get("sheet")),
                       "Renommer la feuille"),
            _gc_button(self, row, "Dupliquer", lambda: self._gc_duplicate_sheet(self._gc_state.get("sheet")),
                       "Dupliquer la feuille"),
            _gc_button(self, row, "Supprimer", lambda: self._gc_delete_sheet(self._gc_state.get("sheet")),
                       "Supprimer la feuille")))
        _gc_group(self, holder, "Impression et export", lambda row: (
            _gc_button(self, row, "Exporter .xlsx", self._gc_export_book, "Exporter ce classeur"),
            _gc_button(self, row, "Toutes les bases", self._gc_export_all,
                       "Exporter toutes les tables")))
    elif name == "Données":
        _gc_group(self, holder, "Trier", lambda row: (
            _gc_button(self, row, "A → Z", lambda: self._gc_sort(False), "Trier la colonne"),
            _gc_button(self, row, "Z → A", lambda: self._gc_sort(True), "Trier à l'envers")))
        _gc_group(self, holder, "Base de données", lambda row: (
            _gc_button(self, row, "Bases du dossier", self._gc_database_dialog,
                       "Créer ou exporter les tables du dossier"),
            _gc_button(self, row, "Actualiser", self._gc_refresh_current,
                       "Recharger une base depuis le dossier"),
            _gc_button(self, row, "Ouvrir un fichier…", self._gc_open_from_computer,
                       "Importer un .xlsx, .csv ou .tsv"),
            _gc_button(self, row, "Importer CSV", self._gc_import_csv, "Importer un fichier CSV")))
        _gc_group(self, holder, "Outils", lambda row: (
            _gc_button(self, row, "Rechercher…", lambda: self._gc_find_replace(False),
                       "Rechercher une valeur"),
            _gc_button(self, row, "Remplacer…", lambda: self._gc_find_replace(True),
                       "Rechercher et remplacer"),
            _gc_button(self, row, "Vérifier", self._gc_check_errors,
                       "Lister les cellules en erreur")))
        _gc_group(self, holder, "Export", lambda row: (
            _gc_button(self, row, "Exporter .xlsx", self._gc_export_book,
                       "Exporter ce classeur en Excel"),
            _gc_button(self, row, "Toutes les bases", self._gc_export_all,
                       "Exporter toutes les tables du dossier")))
    elif name == "Formules":
        _gc_group(self, holder, "Fonctions", lambda row: (
            _gc_button(self, row, "SOMME", lambda: self._gc_insert_function("SOMME("), "Somme d'une plage"),
            _gc_button(self, row, "MOYENNE", lambda: self._gc_insert_function("MOYENNE("), "Moyenne"),
            _gc_button(self, row, "SI", lambda: self._gc_insert_function("SI("), "Condition"),
            _gc_button(self, row, "NB", lambda: self._gc_insert_function("NB("), "Nombre de valeurs"),
            _gc_button(self, row, "MIN", lambda: self._gc_insert_function("MIN("), "Minimum"),
            _gc_button(self, row, "MAX", lambda: self._gc_insert_function("MAX("), "Maximum")))
        _gc_group(self, holder, "Recherche", lambda row: (
            _gc_button(self, row, "RECHERCHEV", lambda: self._gc_insert_function("RECHERCHEV("),
                       "Recherche verticale"),
            _gc_button(self, row, "INDEX", lambda: self._gc_insert_function("INDEX("), "Valeur par position"),
            _gc_button(self, row, "EQUIV", lambda: self._gc_insert_function("EQUIV("), "Position d'une valeur")))
        _gc_group(self, holder, "Calcul", lambda row: (
            _gc_button(self, row, "Recalculer", self._gc_recalculate, "Recalculer la feuille"),
            _gc_button(self, row, "Afficher les formules", self._gc_toggle_formulas,
                       "Voir les formules au lieu des résultats"),
            _gc_button(self, row, "Aide", self._gc_formula_help, "Liste des fonctions")))
    elif name == "Révision":
        _gc_group(self, holder, "Historique", lambda row: (
            _gc_button(self, row, "Annuler", self._gc_undo, "Annuler (Ctrl+Z)"),
            _gc_button(self, row, "Rétablir", self._gc_redo, "Rétablir (Ctrl+Y)")))
        _gc_group(self, holder, "Contrôle", lambda row: (
            _gc_button(self, row, "Vérifier les erreurs", self._gc_check_errors,
                       "Lister les cellules en erreur"),
            _gc_button(self, row, "Recalculer", self._gc_recalculate, "Recalculer la feuille"),
            _gc_button(self, row, "Statistiques", self._gc_statistics,
                       "Nombre de cellules, de formules et de feuilles")))
        _gc_group(self, holder, "Sécurité", lambda row: (
            _gc_button(self, row, "Enregistrer", lambda: self._gc_save_book(force=True),
                       "Enregistrer une version du classeur"),
            _gc_button(self, row, "Dupliquer le classeur", lambda: self._gc_duplicate_book(),
                       "Créer une copie de sauvegarde")))
    elif name == "Affichage":
        _gc_group(self, holder, "Feuille", lambda row: (
            _gc_button(self, row, "Figer (Excel)", self._gc_freeze,
                       "Fige la première ligne à l'ouverture dans Excel"),
            _gc_button(self, row, "Ajuster les colonnes", self._gc_autofit, "Ajuster à la largeur du contenu"),
            _gc_button(self, row, "Grille", self._gc_redraw, "Redessiner la grille")))
        _gc_group(self, holder, "Formules", lambda row: (
            _gc_button(self, row, "Formules affichées" if self._gc_state.get("show_formulas")
                       else "Afficher les formules", self._gc_toggle_formulas,
                       "Basculer entre résultats et formules"),
            _gc_button(self, row, "Recalculer", self._gc_recalculate, "Recalculer la feuille")))
        _gc_group(self, holder, "Aide", lambda row: (
            _gc_button(self, row, "Formules", self._gc_formula_help, "Liste des fonctions disponibles"),
            _gc_button(self, row, "À propos", self._gc_about, "Tableur et formats")))
    elif name == "Automatiser":
        _gc_group(self, holder, "Actions rapides", lambda row: (
            _gc_button(self, row, "Créer un tableau", self._gc_make_table, "Créer un tableau nommé"),
            _gc_button(self, row, "Ajouter les totaux", self._gc_table_totals, "Ligne de totaux"),
            _gc_button(self, row, "Trier", lambda: self._gc_sort(False), "Trier la colonne"),
            _gc_button(self, row, "Recalculer", self._gc_recalculate, "Recalculer la feuille")))
        _gc_group(self, holder, "Base de données", lambda row: (
            _gc_button(self, row, "Créer une base…", self._gc_database_dialog,
                       "Générer les tables du dossier"),
            _gc_button(self, row, "Actualiser", self._gc_refresh_current,
                       "Recharger une base depuis le dossier"),
            _gc_button(self, row, "Exporter toutes les bases", self._gc_export_all,
                       "Exporter en Excel")))
        _gc_group(self, holder, "Fichier", lambda row: (
            _gc_button(self, row, "Ouvrir un fichier…", self._gc_open_from_computer,
                       "Importer un .xlsx, .csv ou .tsv"),
            _gc_button(self, row, "Enregistrer", lambda: self._gc_save_book(force=True),
                       "Enregistrer dans la base")))


# ---------------------------------------------------------------------------
# grille : dessin, sélection, saisie
# ---------------------------------------------------------------------------
def _gc_font(self, bold=False, italic=False, size=9, underline=False):
    key = (bold, italic, size, underline)
    fonts = getattr(self, "_gc_fonts", None)
    if fonts is None:
        fonts = self._gc_fonts = {}
    if key not in fonts:
        fonts[key] = tkfont.Font(family=UI.FONT, size=size,
                                 weight="bold" if bold else "normal",
                                 slant="italic" if italic else "roman",
                                 underline=bool(underline))
    return fonts[key]


def _gc_col_width(self, sheet, col):
    letter = gc.col_letters(col)
    try:
        return max(40, int((sheet.get("col_widths") or {}).get(letter, DEFAULT_W)))
    except (TypeError, ValueError):
        return DEFAULT_W


def _gc_row_height(self, sheet, row):
    try:
        return max(18, int((sheet.get("row_heights") or {}).get(str(row), ROW_H)))
    except (TypeError, ValueError):
        return ROW_H


def _gc_config_canvas(self, canvas):
    canvas.bind("<Configure>", lambda e: _gc_draw(self))
    canvas.bind("<Button-1>", self._gc_click)
    canvas.bind("<Double-Button-1>", self._gc_double_click)
    canvas.bind("<B1-Motion>", self._gc_drag_select)
    canvas.bind("<ButtonRelease-1>", self._gc_release)
    canvas.bind("<MouseWheel>", self._gc_wheel)
    canvas.bind("<Shift-MouseWheel>", self._gc_wheel_x)
    for key in ("<Left>", "<Right>", "<Up>", "<Down>", "<Tab>", "<Shift-Tab>",
                "<Return>", "<Delete>", "<BackSpace>", "<F2>", "<Escape>",
                "<Home>", "<End>", "<Prior>", "<Next>",
                "<Control-c>", "<Control-C>", "<Control-v>", "<Control-V>",
                "<Control-z>", "<Control-Z>", "<Control-y>", "<Control-Y>",
                "<Control-b>", "<Control-B>", "<Control-i>", "<Control-I>",
                "<Control-s>", "<Control-S>"):
        canvas.bind(key, self._gc_key)
    canvas.bind("<Key>", self._gc_typed)


def _gc_metrics(self):
    sheet = _gc_sheet(self)
    canvas = getattr(self, "gc_canvas", None)
    if sheet is None or canvas is None:
        return None, 0, 0
    try:
        width = canvas.winfo_width()
        height = canvas.winfo_height()
    except tk.TclError:
        return None, 0, 0
    if width <= 1:
        width = 900
    if height <= 1:
        height = 500
    return sheet, width, height


def _gc_draw(self):
    sheet, width, height = _gc_metrics(self)
    canvas = getattr(self, "gc_canvas", None)
    if sheet is None or canvas is None:
        return
    try:
        canvas.delete("all")
    except tk.TclError:
        return
    state = self._gc_state
    book = _gc_book(self)
    name = state.get("sheet")
    values = gc.compute_sheet(book, name) if book else {}
    rows = max(1, int(sheet.get("rows") or 40))
    cols = max(1, int(sheet.get("cols") or 12))
    content_w = GUTTER + sum(self._gc_col_width(sheet, c) for c in range(1, cols + 1))
    content_h = HEADER_H + rows * ROW_H
    if content_w <= width:
        self._gc_scroll_x = 0
    if content_h <= height:
        self._gc_scroll_y = 0
    scroll_y = max(0, getattr(self, "_gc_scroll_y", 0))
    scroll_x = max(0, getattr(self, "_gc_scroll_x", 0))
    # Colonnes visibles et positions.
    x = GUTTER - scroll_x
    starts = {}
    widths = {}
    col = 1
    while col <= cols and x < width:
        w = self._gc_col_width(sheet, col)
        if x + w > GUTTER:
            starts[col] = x
            widths[col] = w
        x += w
        col += 1
    # Lignes visibles.
    row_h = ROW_H
    first_row = max(1, int(scroll_y // row_h) + 1)
    y = HEADER_H + (first_row - 1) * row_h - scroll_y
    visible_rows = []
    while y < height and first_row + len(visible_rows) <= rows:
        visible_rows.append((first_row + len(visible_rows), y))
        y += row_h
    # Fond.
    canvas.create_rectangle(0, 0, width, HEADER_H, fill="#F4F7FA", outline="")
    canvas.create_rectangle(0, 0, GUTTER, height, fill="#F4F7FA", outline="")
    # En-têtes de colonnes.
    for col, x in starts.items():
        w = widths[col]
        canvas.create_rectangle(x, 0, x + w, HEADER_H, fill="#EAF1FF",
                                outline=UI.BORDER)
        canvas.create_text(x + w / 2, HEADER_H / 2, text=gc.col_letters(col),
                           font=self._gc_font(True, False, 8), fill=UI.NAVY)
    # En-têtes de lignes + cellules.
    meta = sheet.get("table")
    bounds = gc.table_bounds(sheet) if meta else None
    show_formulas = bool(state.get("show_formulas"))
    for row, y in visible_rows:
        height_row = self._gc_row_height(sheet, row)
        if row == 1 or (meta and row == (bounds[0] if bounds else 0)):
            row_fill = "#EAF1FF"
        else:
            row_fill = "#FFFFFF"
        canvas.create_rectangle(0, y, GUTTER, y + height_row, fill=row_fill,
                                outline=UI.BORDER)
        canvas.create_text(GUTTER / 2, y + height_row / 2, text=str(row),
                           font=self._gc_font(False, False, 8), fill=UI.MUTED)
        banded = bool(meta and meta.get("banded") and bounds and row > bounds[0]
                      and (row - bounds[0]) % 2 == 0)
        for col, x in starts.items():
            w = widths[col]
            ref = gc.cell_ref(row, col)
            cell = (sheet.get("cells") or {}).get(ref) or {}
            style = gc.style_of(sheet, ref)
            fill = style.get("fill") or ("#F8FAFC" if banded else "#FFFFFF")
            canvas.create_rectangle(x, y, x + w, y + height_row,
                                    fill=fill, outline=UI.BORDER)
            border = str(style.get("border") or "")
            if border:
                canvas.create_rectangle(x + 1, y + 1, x + w - 1, y + height_row - 1,
                                        outline=border, width=2)
            raw = cell.get("v", "")
            if show_formulas and gc.is_formula(raw):
                text = raw
                error = False
            else:
                value = values.get(ref)
                text = gc.display_value(value, style)
                error = isinstance(value, str) and value in gc.ERROR_TEXT
            if text in (None, ""):
                continue
            bold = bool(style.get("bold"))
            italic = bool(style.get("italic"))
            underline = bool(style.get("underline"))
            try:
                font_size = max(6, min(36, int(style.get("size") or 9)))
            except (TypeError, ValueError):
                font_size = 9
            font = self._gc_font(bold, italic, font_size, underline)
            align = style.get("align") or (
                "right" if isinstance(values.get(ref), (int, float))
                and not isinstance(values.get(ref), bool) else "left")
            colour = style.get("color") or (UI.RED if error else UI.TEXT)
            if style.get("wrap"):
                canvas.create_text(x + 4, y + 3, text=str(text), anchor="nw",
                                   width=max(20, w - 8), font=font, fill=colour)
                continue
            if align == "center":
                tx, anchor = x + w / 2, "center"
            elif align == "right":
                tx, anchor = x + w - 4, "e"
            else:
                tx, anchor = x + 4, "w"
            shown = str(text)
            if font.measure(shown) > w - 8:
                while shown and font.measure(shown + "…") > w - 8:
                    shown = shown[:-1]
                shown += "…"
            canvas.create_text(tx, y + height_row / 2, text=shown, anchor=anchor,
                               font=font, fill=colour)
    # Pied de grille au-delà des colonnes.
    if starts:
        last_x = max(starts[col] + widths[col] for col in starts)
        canvas.create_rectangle(last_x, HEADER_H, width, height, fill="#FFFFFF",
                                outline="")
    # Sélection.
    r1, c1 = state.get("anchor") or (1, 1)
    r2, c2 = state.get("sel") or (1, 1)
    top = min(r1, r2)
    bottom = max(r1, r2)
    left = min(c1, c2)
    right = max(c1, c2)
    sel_box = _gc_box(self, sheet, top, left, bottom, right, starts, widths,
                      visible_rows, scroll_y)
    if sel_box:
        x0, y0, x1, y1 = sel_box
        canvas.create_rectangle(x0, y0, x1, y1, outline=UI.ORANGE, width=2)
        if (top, left) != (bottom, right):
            canvas.create_rectangle(x0, y0, x1, y1, outline="", fill="",
                                    stipple="gray12")
    # Curseur de la cellule active.
    cursor = _gc_box(self, sheet, state.get("sel", (1, 1))[0],
                     state.get("sel", (1, 1))[1],
                     state.get("sel", (1, 1))[0], state.get("sel", (1, 1))[1],
                     starts, widths, visible_rows, scroll_y)
    if cursor:
        x0, y0, x1, y1 = cursor
        canvas.create_rectangle(x0 + 1, y0 + 1, x1 - 1, y1 - 1,
                                outline=UI.ORANGE_DARK, width=1)
    # Barres de défilement.
    total_h = rows * row_h + HEADER_H
    view_h = max(1, height - HEADER_H)
    try:
        self.gc_vsb.set(min(1.0, scroll_y / total_h),
                        min(1.0, (scroll_y + view_h) / total_h))
    except tk.TclError:
        pass
    total_w = GUTTER + sum(self._gc_col_width(sheet, c) for c in range(1, cols + 1))
    view_w = max(1, width - GUTTER)
    try:
        self.gc_hsb.set(min(1.0, scroll_x / total_w),
                        min(1.0, (scroll_x + view_w) / total_w))
    except tk.TclError:
        pass
    # Pied de page.
    try:
        active = values.get(_gc_ref(self))
        sel_count = len(_gc_selected_cells(self))
        text = "Sélection : %s · %d cellule%s" % (
            _gc_range_ref(self), sel_count, "s" if sel_count > 1 else "")
        if isinstance(active, (int, float)) and not isinstance(active, bool):
            text += " · valeur %s" % gc.format_number(active, 2)
        elif active is not None and active != "":
            text += " · %s" % gc.text_value(active)[:60]
        self.gc_foot.configure(text=text)
    except Exception:
        pass


def _gc_box(self, sheet, top, left, bottom, right, starts, widths, visible_rows,
            scroll_y):
    if not starts or not visible_rows:
        return None
    rows = dict(visible_rows)
    if top not in rows and left not in starts:
        return None
    x0 = starts.get(left)
    if x0 is None:
        # Cellule sélectionnée hors écran : on ne dessine pas la sélection.
        return None
    x1 = x0 + widths.get(left, DEFAULT_W)
    for c in range(left + 1, right + 1):
        if c in starts:
            x1 = starts[c] + widths[c]
    y0 = rows.get(top)
    if y0 is None:
        return None
    y1 = y0 + ROW_H
    for row in range(top + 1, bottom + 1):
        if row in rows:
            y1 = rows[row] + ROW_H
    return x0, y0, x1, y1


def _gc_visible_rows(self, sheet, height):
    scroll_y = max(0, getattr(self, "_gc_scroll_y", 0))
    first = max(1, int(scroll_y // ROW_H) + 1)
    total = max(1, (height - HEADER_H) // ROW_H + 2)
    return first, total


def _gc_scroll_to(self, row, col):
    canvas = getattr(self, "gc_canvas", None)
    sheet = _gc_sheet(self)
    if canvas is None or sheet is None:
        return
    try:
        width = canvas.winfo_width()
        height = canvas.winfo_height()
    except tk.TclError:
        return
    y = (row - 1) * ROW_H
    view_h = max(ROW_H, height - HEADER_H)
    if y < getattr(self, "_gc_scroll_y", 0):
        self._gc_scroll_y = max(0, y)
    elif y + ROW_H > getattr(self, "_gc_scroll_y", 0) + view_h:
        self._gc_scroll_y = max(0, y + ROW_H - view_h)
    x = sum(self._gc_col_width(sheet, c) for c in range(1, col))
    total = sum(self._gc_col_width(sheet, c)
                for c in range(1, int(sheet.get("cols") or 12) + 1))
    if total + GUTTER <= width:
        self._gc_scroll_x = 0
        return
    view_w = max(60, width - GUTTER)
    if x < getattr(self, "_gc_scroll_x", 0):
        self._gc_scroll_x = max(0, x)
    elif x + self._gc_col_width(sheet, col) > getattr(self, "_gc_scroll_x", 0) + view_w:
        self._gc_scroll_x = max(0, x + self._gc_col_width(sheet, col) - view_w)


def _gc_select(self, row, col, extend=False):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    row = max(1, min(int(sheet.get("rows") or 40), int(row)))
    col = max(1, min(int(sheet.get("cols") or 12), int(col)))
    state = self._gc_state
    if not extend:
        state["anchor"] = (row, col)
    state["sel"] = (row, col)
    self._gc_close_edit(commit=False)
    _gc_scroll_to(self, row, col)
    _gc_draw(self)
    _gc_sync_formula(self)


def _gc_cell_at(self, x, y):
    sheet = _gc_sheet(self)
    if sheet is None:
        return None
    if y < HEADER_H:
        return None
    scroll_y = getattr(self, "_gc_scroll_y", 0)
    row = int((y + scroll_y - HEADER_H) // ROW_H) + 1
    if x < GUTTER:
        return (row, 1)
    scroll_x = getattr(self, "_gc_scroll_x", 0)
    px = GUTTER - scroll_x
    col = 1
    cols = max(1, int(sheet.get("cols") or 12))
    while col <= cols:
        w = self._gc_col_width(sheet, col)
        if px <= x < px + w:
            return (row, col)
        px += w
        col += 1
    if x < px:
        return (row, max(1, col - 1))
    return None


def _gc_click(self, event):
    self.gc_canvas.focus_set()
    self._gc_close_edit(commit=True)
    cell = self._gc_cell_at(event.x, event.y)
    if not cell:
        return
    row, col = cell
    extend = bool(event.state & 0x0001)  # Maj
    _gc_select(self, row, col, extend=extend)


def _gc_drag_select(self, event):
    if getattr(self, "_gc_dragging", False) is False:
        self._gc_dragging = True
    cell = self._gc_cell_at(event.x, event.y)
    if cell:
        _gc_select(self, cell[0], cell[1], extend=True)
    # Redimensionnement de colonne : poignée dans l'en-tête.
    if event.y < HEADER_H and getattr(self, "_gc_resize", None):
        col, start_x, start_w = self._gc_resize
        self._gc_resize = (col, start_x, start_w)
        sheet = _gc_sheet(self)
        if sheet:
            sheet.setdefault("col_widths", {})[gc.col_letters(col)] = max(
                40, start_w + int(event.x - start_x))
            _gc_draw(self)


def _gc_release(self, event):
    self._gc_dragging = False
    self._gc_resize = None


def _gc_double_click(self, event):
    cell = self._gc_cell_at(event.x, event.y)
    if cell:
        _gc_select(self, cell[0], cell[1])
        self._gc_start_edit()


def _gc_key(self, event):
    state = self._gc_state
    key = event.keysym
    extend = bool(event.state & 0x0001)
    row, col = state.get("sel") or (1, 1)
    if getattr(self, "_gc_edit", None):
        return
    if key == "Left":
        _gc_select(self, row, col - 1, extend)
    elif key == "Right":
        _gc_select(self, row, col + 1, extend)
    elif key == "Up":
        _gc_select(self, row - 1, col, extend)
    elif key == "Down":
        _gc_select(self, row + 1, col, extend)
    elif key == "Tab":
        _gc_select(self, row, col + 1)
    elif key == "Shift-Tab":
        _gc_select(self, row, col - 1)
    elif key == "Return":
        _gc_select(self, row + 1, col)
    elif key in ("Delete", "BackSpace"):
        _gc_clear_contents()
    elif key == "F2":
        self._gc_start_edit()
    elif key == "Escape":
        _gc_sync_formula(self)
    elif key == "Home":
        _gc_select(self, row, 1)
    elif key == "End":
        _gc_select(self, row, (int(_gc_sheet(self).get("cols") or 12)))
    elif key == "Prior":
        _gc_select(self, max(1, row - 18), col)
    elif key == "Next":
        _gc_select(self, row + 18, col)
    elif key.lower() == "c" and (event.state & 0x0004):
        _gc_copy(self)
    elif key.lower() == "v" and (event.state & 0x0004):
        _gc_paste(self)
    elif key.lower() == "z" and (event.state & 0x0004):
        self._gc_undo()
    elif key.lower() == "y" and (event.state & 0x0004):
        self._gc_redo()
    elif key.lower() == "b" and (event.state & 0x0004):
        self._gc_toggle("bold")
    elif key.lower() == "i" and (event.state & 0x0004):
        self._gc_toggle("italic")
    elif key.lower() == "s" and (event.state & 0x0004):
        self._gc_save_book(force=True)
    else:
        return
    return "break"


def _gc_typed(self, event):
    if getattr(self, "_gc_edit", None):
        return
    if event.state & 0x0004 or event.state & 0x0008:
        return
    char = event.char
    if char and char.isprintable() and char not in ("\t", "\r", "\n"):
        self._gc_start_edit(char)
        return "break"


def _gc_start_edit(self, initial=None):
    sheet = _gc_sheet(self)
    canvas = getattr(self, "gc_canvas", None)
    if sheet is None or canvas is None:
        return
    self._gc_close_edit(commit=False)
    row, col = self._gc_state.get("sel") or (1, 1)
    _gc_scroll_to(self, row, col)
    _gc_draw(self)
    box = _gc_cell_box_on_canvas(self, row, col)
    if not box:
        return
    x, y, w, h = box
    entry = tk.Entry(canvas, font=self._gc_font(False, False, 9),
                     relief="solid", bd=1, highlightthickness=1,
                     highlightbackground=UI.ORANGE, highlightcolor=UI.ORANGE,
                     bg=UI.WHITE, fg=UI.TEXT)
    entry.place(x=x + 1, y=y + 1, width=max(40, w - 2), height=max(18, h - 2))
    current = gc.get_raw(sheet, gc.cell_ref(row, col))
    if initial is None:
        entry.insert(0, current if not gc.is_formula(current) else current)
        entry.select_range(0, "end")
    else:
        entry.insert(0, initial)
        entry.icursor("end")
    entry.focus_set()
    self._gc_edit = entry
    self._gc_editing_ref = gc.cell_ref(row, col)
    entry.bind("<Return>", lambda e: self._gc_commit_edit(1, 0))
    entry.bind("<Tab>", lambda e: self._gc_commit_edit(0, 1))
    entry.bind("<Shift-Tab>", lambda e: self._gc_commit_edit(0, -1))
    entry.bind("<Escape>", lambda e: self._gc_close_edit(commit=False))
    entry.bind("<FocusOut>", lambda e: self._gc_commit_edit(0, 0, focus_out=True))


def _gc_cell_box_on_canvas(self, row, col):
    sheet = _gc_sheet(self)
    canvas = getattr(self, "gc_canvas", None)
    if sheet is None or canvas is None:
        return None
    try:
        height = canvas.winfo_height()
    except tk.TclError:
        return None
    # Une fenêtre pas encore affichée (ou réduite) renvoie 1 : on garde la
    # saisie utilisable avec la même surface de repli que le dessin.
    if height <= 1:
        height = 500
    first, count = _gc_visible_rows(self, sheet, height)
    if row < first or row >= first + count:
        return None
    y = HEADER_H + (row - 1) * ROW_H - getattr(self, "_gc_scroll_y", 0)
    x = GUTTER - getattr(self, "_gc_scroll_x", 0)
    for c in range(1, col):
        x += self._gc_col_width(sheet, c)
    return x, y, self._gc_col_width(sheet, col), ROW_H


def _gc_commit_edit(self, drow=0, dcol=0, focus_out=False):
    entry = getattr(self, "_gc_edit", None)
    if entry is None:
        return
    ref = getattr(self, "_gc_editing_ref", _gc_ref(self))
    try:
        value = entry.get()
    except tk.TclError:
        self._gc_edit = None
        return
    self._gc_edit = None
    try:
        entry.destroy()
    except tk.TclError:
        pass
    sheet = _gc_sheet(self)
    if sheet is not None:
        _gc_snapshot(self)
        gc.set_cell(sheet, ref, value)
        _gc_touch(self)
        self._gc_state["saved"] = "Modifié"
        if hasattr(self, "gc_saved_label"):
            self.gc_saved_label.configure(text="Modifié", fg=UI.ORANGE_DARK)
    parsed = gc.parse_ref(ref) or (1, 1)
    _gc_select(self, parsed[0] + drow, parsed[1] + dcol)
    _gc_draw(self)


def _gc_close_edit(self, commit=False):
    entry = getattr(self, "_gc_edit", None)
    if entry is None:
        return
    if commit:
        self._gc_commit_edit(0, 0)
        return
    self._gc_edit = None
    try:
        entry.destroy()
    except tk.TclError:
        pass


def _gc_sync_formula(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    state = self._gc_state
    ref = _gc_ref(self)
    raw = gc.get_raw(sheet, ref)
    if hasattr(self, "gc_formula_var"):
        self.gc_formula_var.set(raw)
    if hasattr(self, "gc_name_var"):
        self.gc_name_var.set(_gc_range_ref(self))
    _gc_draw(self)


def _gc_formula_commit(self, event=None):
    sheet = _gc_sheet(self)
    if sheet is None:
        return "break"
    ref = _gc_ref(self)
    _gc_snapshot(self)
    gc.set_cell(sheet, ref, self.gc_formula_var.get())
    _gc_touch(self)
    _gc_sync_formula(self)
    return "break"


def _gc_name_commit(self, event=None):
    sheet = _gc_sheet(self)
    if sheet is None:
        return "break"
    text = self.gc_name_var.get().strip().upper()
    match = re.match(r"^([A-Z]{1,3})(\d+)$", text)
    if match:
        _gc_select(self, int(match.group(2)), gc.col_index(match.group(1)))
        self.gc_canvas.focus_set()
    return "break"


def _gc_wheel(self, event):
    self._gc_scroll_y = max(0, getattr(self, "_gc_scroll_y", 0)
                            - int(event.delta / 120) * ROW_H * 3)
    _gc_draw(self)
    return "break"


def _gc_wheel_x(self, event):
    self._gc_scroll_x = max(0, getattr(self, "_gc_scroll_x", 0)
                            - int(event.delta / 120) * 60)
    _gc_draw(self)
    return "break"


def _gc_yview(self, *args):
    canvas = getattr(self, "gc_canvas", None)
    sheet = _gc_sheet(self)
    if canvas is None or sheet is None:
        return
    try:
        height = canvas.winfo_height()
    except tk.TclError:
        return
    total = max(1, int(sheet.get("rows") or 40) * ROW_H + HEADER_H)
    view = max(1, height - HEADER_H)
    if args and args[0] == "moveto":
        self._gc_scroll_y = max(0, int(float(args[1]) * total))
    elif args and args[0] == "scroll":
        amount = int(args[1])
        unit = view if args[2] == "pages" else ROW_H * 3
        self._gc_scroll_y = max(0, getattr(self, "_gc_scroll_y", 0) + amount * unit)
    _gc_draw(self)


def _gc_xview(self, *args):
    canvas = getattr(self, "gc_canvas", None)
    sheet = _gc_sheet(self)
    if canvas is None or sheet is None:
        return
    try:
        width = canvas.winfo_width()
    except tk.TclError:
        return
    total = max(1, GUTTER + sum(self._gc_col_width(sheet, c)
                                for c in range(1, int(sheet.get("cols") or 12) + 1)))
    view = max(1, width - GUTTER)
    if args and args[0] == "moveto":
        self._gc_scroll_x = max(0, int(float(args[1]) * total))
    elif args and args[0] == "scroll":
        amount = int(args[1])
        unit = view if args[2] == "pages" else 60
        self._gc_scroll_x = max(0, getattr(self, "_gc_scroll_x", 0) + amount * unit)
    _gc_draw(self)


def _gc_redraw(self):
    _gc_draw(self)


# ---------------------------------------------------------------------------
# instantanés, sauvegarde
# ---------------------------------------------------------------------------
def _gc_capture(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return None
    return {
        "sheet": self._gc_state.get("sheet"),
        "cells": copy.deepcopy(sheet.get("cells") or {}),
        "table": copy.deepcopy(sheet.get("table")),
        "rows": sheet.get("rows"),
        "cols": sheet.get("cols"),
        "col_widths": copy.deepcopy(sheet.get("col_widths") or {}),
    }


def _gc_snapshot(self):
    snapshot = _gc_capture(self)
    if snapshot is None:
        return
    undo = self._gc_state.setdefault("undo", [])
    undo.append(snapshot)
    del undo[:-60]
    self._gc_state["redo"] = []


def _gc_restore(self, snapshot):
    book = _gc_book(self)
    if not book:
        return
    name = snapshot.get("sheet")
    sheet = gc.sheet(book, name)
    if not sheet:
        return
    sheet["cells"] = copy.deepcopy(snapshot.get("cells") or {})
    sheet["table"] = copy.deepcopy(snapshot.get("table"))
    sheet["rows"] = snapshot.get("rows") or sheet.get("rows")
    sheet["cols"] = snapshot.get("cols") or sheet.get("cols")
    sheet["col_widths"] = copy.deepcopy(snapshot.get("col_widths") or {})
    self._gc_state["sheet"] = name
    _gc_touch(self)
    _gc_sheet_tabs(self)
    _gc_draw(self)
    _gc_sync_formula(self)


def _gc_undo(self):
    undo = self._gc_state.get("undo") or []
    if not undo:
        return
    current = _gc_capture(self)
    snapshot = undo.pop()
    if current is not None:
        self._gc_state.setdefault("redo", []).append(current)
    _gc_restore(self, snapshot)
    self._gc_state["saved"] = "Modifié"


def _gc_redo(self):
    redo = self._gc_state.get("redo") or []
    if not redo:
        return
    current = _gc_capture(self)
    snapshot = redo.pop()
    if current is not None:
        self._gc_state.setdefault("undo", []).append(current)
    _gc_restore(self, snapshot)
    self._gc_state["saved"] = "Modifié"


def _gc_touch(self):
    book = _gc_book(self)
    if not book:
        return
    book["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    gc.save(self.dossier, book)
    self._gc_state["dirty"] = True
    self._gc_state["saved"] = "Modifié"
    try:
        if getattr(self, "_gc_save_after", None):
            self.root.after_cancel(self._gc_save_after)
    except Exception:
        pass
    try:
        self._gc_save_after = self.root.after(900, lambda: self._gc_save_book())
    except Exception:
        pass


def _gc_save_book(self, force=False):
    book = _gc_book(self)
    if not book:
        return
    try:
        if getattr(self, "_gc_save_after", None):
            self.root.after_cancel(self._gc_save_after)
    except Exception:
        pass
    self._gc_save_after = None
    gc.save(self.dossier, book)
    if force or self._gc_state.get("dirty"):
        self.dossier.save()
    self._gc_state["dirty"] = False
    self._gc_state["saved"] = "Enregistré"
    if hasattr(self, "gc_saved_label"):
        try:
            self.gc_saved_label.configure(text="Enregistré", fg=UI.MUTED)
        except tk.TclError:
            pass
    if force:
        self._gc_toast("Classeur enregistré.")


def _gc_save(self):
    _gc_save_book(self, force=True)


def _gc_save_and_new(self):
    _gc_save_book(self, force=True)
    self._gc_new_dialog()


def _gc_save_and_close(self):
    _gc_save_book(self, force=True)
    self._gc_state["book_id"] = None
    self._gc_state["sheet"] = None
    self.params = {}
    self._render_content()


def _gc_cancel_edits(self):
    """Recharge le classeur depuis la base, en abandonnant les modifications."""
    book = _gc_book(self)
    if not book:
        return
    if self._gc_state.get("dirty") and not messagebox.askyesno(
            "Annuler les modifications",
            "Revenir à la dernière version enregistrée ?\n"
            "Les modifications non enregistrées seront perdues.",
            parent=self.root):
        return
    fresh = gc.get(self.dossier, book.get("id"))
    if fresh:
        self._gc_state["dirty"] = False
        self._gc_state["undo"] = []
        self._gc_state["redo"] = []
        self._gc_build_editor()
        self._gc_toast("Modifications annulées : dernière version restaurée.", "info")


def gridcraft_shortcut_save(self):
    _gc_save_book(self, force=True)


# ---------------------------------------------------------------------------
# feuilles
# ---------------------------------------------------------------------------
def _gc_select_sheet(self, name):
    self._gc_close_edit(commit=True)
    self._gc_state["sheet"] = name
    self._gc_state["sel"] = (1, 1)
    self._gc_state["anchor"] = (1, 1)
    self._gc_scroll_y = 0
    self._gc_scroll_x = 0
    _gc_sheet_tabs(self)
    _gc_draw(self)
    _gc_sync_formula(self)


def _gc_add_sheet(self):
    book = _gc_book(self)
    if not book:
        return
    name = simpledialog.askstring("Nouvelle feuille", "Nom de la feuille :",
                                  initialvalue="Feuille %d" % (
                                      len(book.get("sheet_order") or []) + 1),
                                  parent=self.root)
    if not name:
        return
    sheet = gc.add_sheet(book, name=name)
    _gc_snapshot(self)
    _gc_touch(self)
    self._gc_state["sheet"] = sheet["name"]
    _gc_sheet_tabs(self)
    self._gc_build_editor()
    self._gc_toast("Feuille « %s » créée." % sheet["name"])


def _gc_rename_sheet(self, name=None):
    book = _gc_book(self)
    name = name or self._gc_state.get("sheet")
    if not book or not name:
        return
    new = simpledialog.askstring("Renommer la feuille", "Nouveau nom :",
                                 initialvalue=name, parent=self.root)
    if not new or new == name:
        return
    final = gc.rename_sheet(book, name, new)
    if final:
        self._gc_state["sheet"] = final
        _gc_touch(self)
        _gc_sheet_tabs(self)
        self._gc_build_editor()


def _gc_delete_sheet(self, name=None):
    book = _gc_book(self)
    name = name or self._gc_state.get("sheet")
    if not book or not name:
        return
    if len(book.get("sheet_order") or []) <= 1:
        self._gc_toast("Un classeur doit garder au moins une feuille.", "info")
        return
    if not messagebox.askyesno("Supprimer la feuille",
                               "Supprimer « %s » et son contenu ?" % name,
                               parent=self.root):
        return
    gc.delete_sheet(book, name)
    _gc_touch(self)
    self._gc_state["sheet"] = (book.get("sheet_order") or [None])[0]
    _gc_sheet_tabs(self)
    self._gc_build_editor()


def _gc_sheet_menu(self, event, name):
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    menu.add_command(label="Renommer…", command=lambda: self._gc_rename_sheet(name))
    menu.add_command(label="Dupliquer", command=lambda: self._gc_duplicate_sheet(name))
    menu.add_separator()
    menu.add_command(label="Supprimer…", command=lambda: self._gc_delete_sheet(name))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


def _gc_duplicate_sheet(self, name):
    book = _gc_book(self)
    if not book:
        return
    source = gc.sheet(book, name)
    if not source:
        return
    copy_sheet = copy.deepcopy(source)
    copy_sheet["name"] = gc.unique_sheet_name(book, name + " (copie)")
    gc.add_sheet(book, copy_sheet)
    _gc_touch(self)
    self._gc_state["sheet"] = copy_sheet["name"]
    self._gc_sheet_tabs(self)
    self._gc_build_editor()


# ---------------------------------------------------------------------------
# opérations de grille
# ---------------------------------------------------------------------------
def _gc_toggle(self, key):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    style = gc.style_of(sheet, _gc_ref(self))
    value = not bool(style.get(key))
    for row, col in _gc_selected_cells(self):
        gc.set_style(sheet, gc.cell_ref(row, col), **{key: value})
    _gc_touch(self)
    _gc_draw(self)


def _gc_align(self, align):
    _gc_apply_style(self, align=align)


def _gc_format(self, fmt):
    _gc_apply_style(self, fmt=fmt)


def _gc_apply_style(self, **values):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    for row, col in _gc_selected_cells(self):
        gc.set_style(sheet, gc.cell_ref(row, col), **values)
    _gc_touch(self)
    _gc_draw(self)


def _gc_fill_color(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    color = colorchooser.askcolor(title="Couleur de fond", parent=self.root)[1]
    if color:
        _gc_apply_style(self, fill=color.upper())


def _gc_text_color(self):
    color = colorchooser.askcolor(title="Couleur du texte", parent=self.root)[1]
    if color:
        _gc_apply_style(self, color=color.upper())


def _gc_border_color(self):
    color = colorchooser.askcolor(title="Couleur de bordure", parent=self.root)[1]
    if color:
        _gc_apply_style(self, border=color.upper())


def _gc_clear_colors(self):
    _gc_apply_style(self, fill="", color="", border="")


def _gc_toggle_wrap(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    ref = _gc_ref(self)
    style = gc.style_of(sheet, ref)
    _gc_apply_style(self, wrap=not bool(style.get("wrap")))


def _gc_font_combo(self, row):
    var = tk.StringVar(value="9")
    combo = ttk.Combobox(row, textvariable=var,
                         values=["8", "9", "10", "11", "12", "14", "16", "18", "24"],
                         state="readonly", width=3, font=_f(8))
    combo.pack(side="left", padx=2)
    combo.bind("<<ComboboxSelected>>",
               lambda e: _gc_apply_style(self, size=int(var.get())))
    return combo


def _gc_cut(self):
    _gc_copy(self)
    _gc_clear_contents(self)


def _gc_link_partner_any(self, book_id=None):
    return _gc_link_partner(self, book_id)


def _gc_clear_partner_current(self):
    book_id = self._gc_state.get("book_id")
    if book_id:
        _gc_clear_partner(self, book_id)


def _gc_open_from_computer(self):
    """Ouvre un classeur de l'ordinateur et l'enregistre dans la base."""
    path = filedialog.askopenfilename(
        parent=self.root, title="Ouvrir un classeur de mon ordinateur",
        filetypes=[("Classeurs Excel, CSV ou TSV",
                    "*.xlsx *.xlsm *.csv *.tsv *.txt"),
                   ("Classeur Excel", "*.xlsx *.xlsm"),
                   ("Fichiers CSV / TSV", "*.csv *.tsv *.txt"),
                   ("Tous les fichiers", "*.*")])
    if not path:
        return
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".xlsx", ".xlsm"):
            book = gc.workbook_from_xlsx(path)
        else:
            book = gc.import_csv(path)
    except Exception as exc:
        messagebox.showerror("Ouverture impossible",
                             "Le fichier n'a pas pu être lu :\n%s" % exc,
                             parent=self.root)
        return
    if not book:
        self._gc_toast("Le fichier ne contient aucune donnée.", "info")
        return
    _gc_register_opened_book(self, book, path)


def _gc_register_opened_book(self, book, path):
    """Demande le nom et le tiers, puis range le classeur dans la base."""
    win = tk.Toplevel(self.root)
    win.title("Ouvrir un classeur")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    win.grab_set()
    tk.Label(win, text="Ouvrir un classeur", bg=UI.BG, fg=UI.TEXT,
             font=_f(13, True)).pack(anchor="w", padx=18, pady=(16, 2))
    tk.Label(win, text=os.path.basename(path), bg=UI.BG, fg=UI.MUTED,
             font=_f(9, True), wraplength=450, justify="left").pack(anchor="w", padx=18)
    tk.Label(win, text=("Les valeurs et les formules sont enregistrées dans la base Gestion Plus. "
                        "Les couleurs et images d'Excel ne sont pas reprises."),
             bg=UI.BG, fg=UI.MUTED, font=_f(8), wraplength=460,
             justify="left").pack(anchor="w", padx=18, pady=(2, 8))
    name_var = tk.StringVar(value=book.get("name") or "Classeur importé")
    tk.Label(win, text="Nom du classeur", bg=UI.BG, fg=UI.TEXT,
             font=_f(8, True)).pack(anchor="w", padx=18)
    ttk.Entry(win, textvariable=name_var, font=_f(10)).pack(fill="x", padx=18, pady=(3, 8))
    partners = ["Aucun"] + [
        "%s — %s · %s" % (p.get("name", ""), p.get("id", ""),
                          "Client" if p.get("kind") == "customer" else "Fournisseur")
        for p in sorted(self.dossier.partners, key=lambda x: str(x.get("name", "")).lower())]
    partner_var = tk.StringVar(value="Aucun")
    tk.Label(win, text="Client ou fournisseur lié (facultatif)", bg=UI.BG,
             fg=UI.TEXT, font=_f(8, True)).pack(anchor="w", padx=18)
    combo = ttk.Combobox(win, textvariable=partner_var, values=partners,
                         state="readonly", font=_f(9))
    combo.pack(fill="x", padx=18, pady=(3, 12))
    actions = tk.Frame(win, bg=UI.BG)
    actions.pack(fill="x", padx=18, pady=(2, 16))

    def confirm():
        raw = partner_var.get().strip()
        pid = ""
        if raw and raw != "Aucun" and " — " in raw:
            pid = raw.split(" — ", 1)[1].split(" · ", 1)[0].strip()
        partner = self.dossier.partner(pid) if pid else None
        book["name"] = name_var.get().strip() or "Classeur importé"
        if partner:
            book["partner_id"] = partner.get("id", "")
            book["partner_name"] = partner.get("name", "")
        gc.add(self.dossier, book)
        win.destroy()
        _gc_refresh_library(self)
        self._gc_open_book(book.get("id"))
        self._gc_toast("Classeur ouvert et enregistré" +
                       (" pour %s." % partner.get("name") if partner else " dans la base."))

    ttk.Button(actions, text="Ouvrir et enregistrer", style="Accent.TButton",
               command=confirm).pack(side="right")
    ttk.Button(actions, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=8)
    self._center(win, 560, 340)
    combo.focus_set()


def _gc_find_replace(self, replace=False):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    win = tk.Toplevel(self.root)
    win.title("Remplacer" if replace else "Rechercher")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    find_var = tk.StringVar()
    replace_var = tk.StringVar()
    status_var = tk.StringVar(value="")
    box = tk.Frame(win, bg=UI.BG)
    box.pack(fill="both", expand=True, padx=16, pady=12)
    tk.Label(box, text="Rechercher", bg=UI.BG, fg=UI.TEXT,
             font=_f(8, True)).pack(anchor="w")
    find_entry = ttk.Entry(box, textvariable=find_var, font=_f(9))
    find_entry.pack(fill="x", pady=(2, 8))
    if replace:
        tk.Label(box, text="Remplacer par", bg=UI.BG, fg=UI.TEXT,
                 font=_f(8, True)).pack(anchor="w")
        ttk.Entry(box, textvariable=replace_var, font=_f(9)).pack(fill="x", pady=(2, 8))
    tk.Label(box, textvariable=status_var, bg=UI.BG, fg=UI.MUTED,
             font=_f(8)).pack(anchor="w", pady=(0, 6))
    actions = tk.Frame(box, bg=UI.BG)
    actions.pack(fill="x")

    def visible_values():
        values = gc.compute_sheet(_gc_book(self), self._gc_state.get("sheet"))
        out = []
        for ref, cell in (sheet.get("cells") or {}).items():
            raw = str(cell.get("v", ""))
            shown = str(gc.display_value(values.get(ref), gc.style_of(sheet, ref)))
            out.append((gc.parse_ref(ref), ref, raw, shown))
        out.sort(key=lambda item: item[0] or (0, 0))
        return out

    def find_next():
        needle = find_var.get().strip()
        if not needle:
            return
        needle_low = needle.lower()
        current = self._gc_state.get("sel") or (1, 1)
        rows = visible_values()
        after = [row for row in rows if (row[0] or (0, 0)) > current]
        matches = [row for row in after
                   if needle_low in row[2].lower() or needle_low in row[3].lower()]
        if not matches:
            matches = [row for row in rows
                       if needle_low in row[2].lower() or needle_low in row[3].lower()]
        if not matches:
            status_var.set("Aucune occurrence.")
            return
        _row, ref, raw, shown = matches[0]
        self._gc_select(*gc.parse_ref(ref))
        _gc_draw(self)
        status_var.set("Trouvé en %s : %s" % (ref, shown or raw))
        self._gc_toast("Cellule %s sélectionnée." % ref)

    def replace_all():
        needle = find_var.get().strip()
        if not needle:
            return
        count = 0
        _gc_snapshot(self)
        for row, ref, raw, shown in visible_values():
            if needle.lower() in raw.lower() or needle.lower() in shown.lower():
                gc.set_cell(sheet, ref, replace_var.get())
                count += 1
        _gc_touch(self)
        _gc_draw(self)
        status_var.set("%d cellule(s) remplacée(s)." % count)

    ttk.Button(actions, text="Suivant", style="Ghost.TButton",
               command=find_next).pack(side="left")
    if replace:
        ttk.Button(actions, text="Tout remplacer", style="Ghost.TButton",
                   command=replace_all).pack(side="left", padx=4)
    ttk.Button(actions, text="Fermer", style="Accent.TButton",
               command=win.destroy).pack(side="right")
    win.bind("<Return>", lambda e: find_next())
    win.bind("<Escape>", lambda e: win.destroy())
    self._center(win, 470 if replace else 430, 300 if replace else 220)
    find_entry.focus_set()


def _gc_check_errors(self):
    sheet = _gc_sheet(self)
    book = _gc_book(self)
    if sheet is None or book is None:
        return
    values = gc.compute_sheet(book, self._gc_state.get("sheet"))
    errors = [(ref, value) for ref, value in values.items()
              if isinstance(value, str) and value in gc.ERROR_TEXT]
    if not errors:
        messagebox.showinfo("Vérification", "Aucune cellule en erreur.", parent=self.root)
        return
    text = "\n".join("%s : %s" % (ref, value) for ref, value in sorted(errors)[:40])
    messagebox.showwarning("Cellules en erreur",
                           "%d cellule(s) en erreur :\n\n%s" % (len(errors), text),
                           parent=self.root)


def _gc_statistics(self):
    book = _gc_book(self)
    sheet = _gc_sheet(self)
    if book is None or sheet is None:
        return
    cells = sheet.get("cells") or {}
    formulas = [cell for cell in cells.values() if cell.get("f")]
    messagebox.showinfo(
        "Statistiques Tableur",
        "Feuille : %s\n%d ligne(s), %d colonne(s)\n"
        "%d cellule(s) remplie(s), dont %d formule(s)\n%d feuille(s) dans le classeur"
        % (self._gc_state.get("sheet"), sheet.get("rows", 0), sheet.get("cols", 0),
           len(cells), len(formulas), len(book.get("sheet_order") or [])),
        parent=self.root)


def _gc_clear_format(self):
    _gc_snapshot(self)
    for row, col in _gc_selected_cells(self):
        sheet = _gc_sheet(self)
        ref = gc.cell_ref(row, col)
        cell = sheet.setdefault("cells", {}).setdefault(ref, {"v": ""})
        cell["style"] = {}
    _gc_touch(self)
    _gc_draw(self)


def _gc_clear_contents(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    for row, col in _gc_selected_cells(self):
        ref = gc.cell_ref(row, col)
        cell = sheet.setdefault("cells", {}).setdefault(ref, {"v": ""})
        cell["v"] = ""
        cell.pop("f", None)
    _gc_touch(self)
    _gc_draw(self)


def _gc_copy(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    r1, c1 = self._gc_state.get("anchor") or (1, 1)
    r2, c2 = self._gc_state.get("sel") or (1, 1)
    lines = []
    for row in range(min(r1, r2), max(r1, r2) + 1):
        cells = []
        for col in range(min(c1, c2), max(c1, c2) + 1):
            cells.append(gc.get_raw(sheet, gc.cell_ref(row, col)))
        lines.append("\t".join(cells))
    text = "\n".join(lines)
    try:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
    except tk.TclError:
        pass
    self._gc_toast("Copié.")


def _gc_paste(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    try:
        text = self.root.clipboard_get()
    except tk.TclError:
        return
    if not text:
        return
    _gc_snapshot(self)
    row0, col0 = self._gc_state.get("sel") or (1, 1)
    for r, line in enumerate(str(text).replace("\r", "").split("\n")):
        for c, value in enumerate(line.split("\t")):
            gc.set_cell(sheet, gc.cell_ref(row0 + r, col0 + c), value)
    _gc_touch(self)
    _gc_draw(self)
    self._gc_toast("Collé.")


def _gc_insert_row(self, count=1):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    row = (self._gc_state.get("sel") or (1, 1))[0]
    cells = sheet.get("cells") or {}
    moved = {}
    for ref, cell in cells.items():
        parsed = gc.parse_ref(ref)
        if not parsed:
            continue
        r, c = parsed
        moved[gc.cell_ref(r + count if r >= row else r, c)] = cell
    sheet["cells"] = moved
    sheet["rows"] = int(sheet.get("rows") or 40) + count
    meta = sheet.get("table")
    if meta:
        bounds = gc.table_bounds(sheet)
        if bounds and bounds[0] >= row:
            meta["range"] = "%s%d:%s%d" % (
                gc.col_letters(bounds[1]), bounds[0] + count,
                gc.col_letters(bounds[3]), bounds[2] + count)
    _gc_touch(self)
    _gc_draw(self)
    _gc_sync_formula(self)


def _gc_insert_col(self, count=1):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    col = (self._gc_state.get("sel") or (1, 1))[1]
    moved = {}
    for ref, cell in (sheet.get("cells") or {}).items():
        parsed = gc.parse_ref(ref)
        if not parsed:
            continue
        r, c = parsed
        moved[gc.cell_ref(r, c + count if c >= col else c)] = cell
    sheet["cells"] = moved
    sheet["cols"] = int(sheet.get("cols") or 12) + count
    widths = {}
    for letter, width in (sheet.get("col_widths") or {}).items():
        index = gc.col_index(letter)
        widths[gc.col_letters(index + count if index >= col else index)] = width
    sheet["col_widths"] = widths
    meta = sheet.get("table")
    if meta:
        bounds = gc.table_bounds(sheet)
        if bounds and bounds[1] >= col:
            meta["range"] = "%s%d:%s%d" % (
                gc.col_letters(bounds[1] + count), bounds[0],
                gc.col_letters(bounds[3] + count), bounds[2])
    _gc_touch(self)
    _gc_draw(self)


def _gc_delete_row(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    row = (self._gc_state.get("sel") or (1, 1))[0]
    _gc_snapshot(self)
    moved = {}
    for ref, cell in (sheet.get("cells") or {}).items():
        parsed = gc.parse_ref(ref)
        if not parsed:
            continue
        r, c = parsed
        if r == row:
            continue
        moved[gc.cell_ref(r - 1 if r > row else r, c)] = cell
    sheet["cells"] = moved
    _gc_touch(self)
    _gc_draw(self)


def _gc_delete_col(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    col = (self._gc_state.get("sel") or (1, 1))[1]
    _gc_snapshot(self)
    moved = {}
    for ref, cell in (sheet.get("cells") or {}).items():
        parsed = gc.parse_ref(ref)
        if not parsed:
            continue
        r, c = parsed
        if c == col:
            continue
        moved[gc.cell_ref(r, c - 1 if c > col else c)] = cell
    sheet["cells"] = moved
    _gc_touch(self)
    _gc_draw(self)


def _gc_make_table(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    name = simpledialog.askstring("Créer un tableau", "Nom du tableau :",
                                  initialvalue="Tableau%d" % (
                                      len([s for s in (_gc_book(self).get("sheets") or {}).values()
                                           if s.get("table")]) + 1),
                                  parent=self.root)
    if not name:
        return
    rg = _gc_range_ref(self)
    if ":" not in rg:
        used = gc.used_range(sheet)
        rg = "A1:%s%d" % (gc.col_letters(used[3]), max(used[2], used[0] + 1))
    gc.make_table(sheet, name, rg)
    _gc_touch(self)
    _gc_draw(self)
    self._gc_toast("Tableau « %s » créé." % name)


def _gc_table_totals(self):
    sheet = _gc_sheet(self)
    if sheet is None or not sheet.get("table"):
        self._gc_toast("Créez d'abord un tableau.", "info")
        return
    _gc_snapshot(self)
    gc.table_totals(sheet)
    _gc_touch(self)
    _gc_draw(self)
    self._gc_toast("Ligne de totaux ajoutée.")


def _gc_clear_table(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    gc.clear_table(sheet)
    _gc_touch(self)
    _gc_draw(self)


def _gc_sort(self, descending):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    col = (self._gc_state.get("sel") or (1, 1))[1]
    gc.sort_table(sheet, col, descending)
    _gc_touch(self)
    _gc_draw(self)
    self._gc_toast("Tri %s effectué." % ("décroissant" if descending else "croissant"))


def _gc_freeze(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    sheet["freeze"] = 0 if sheet.get("freeze") else 1
    _gc_touch(self)
    _gc_draw(self)


def _gc_autofit(self):
    sheet = _gc_sheet(self)
    if sheet is None:
        return
    _gc_snapshot(self)
    r1, c1, r2, c2 = gc.used_range(sheet)
    values = gc.compute_sheet(_gc_book(self), self._gc_state.get("sheet"))
    for col in range(1, c2 + 1):
        width = 70
        for row in range(1, r2 + 1):
            ref = gc.cell_ref(row, col)
            value = gc.display_value(values.get(ref), gc.style_of(sheet, ref))
            width = max(width, min(320, self._gc_font().measure(str(value)) + 22))
        sheet.setdefault("col_widths", {})[gc.col_letters(col)] = width
    _gc_touch(self)
    _gc_draw(self)


def _gc_insert_function(self, text):
    self.gc_formula_entry.focus_set()
    self.gc_formula_var.set((self.gc_formula_var.get() or "=") + text)
    self.gc_formula_entry.icursor("end")


def _gc_toggle_formulas(self):
    self._gc_state["show_formulas"] = not self._gc_state.get("show_formulas")
    _gc_set_ribbon(self, "Formules")
    _gc_draw(self)


def _gc_recalculate(self):
    _gc_draw(self)
    self._gc_toast("Feuille recalculée.")


# ---------------------------------------------------------------------------
# création, base de données, export
# ---------------------------------------------------------------------------
def _gc_new_dialog(self):
    win = tk.Toplevel(self.root)
    win.title("Nouveau classeur")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    tk.Label(win, text="Nouveau classeur", bg=UI.BG, fg=UI.TEXT,
             font=_f(14, True)).pack(anchor="w", padx=18, pady=(16, 2))
    tk.Label(win, text="Partez d'une feuille vide ou d'un modèle avec formules.",
             bg=UI.BG, fg=UI.MUTED, font=_f(8)).pack(anchor="w", padx=18)
    name_var = tk.StringVar(value="Classeur %s" % model.today().strftime("%d/%m/%Y"))
    field = tk.Frame(win, bg=UI.BG)
    field.pack(fill="x", padx=18, pady=(12, 6))
    tk.Label(field, text="Nom", bg=UI.BG, fg=UI.TEXT, font=_f(8, True)).pack(anchor="w")
    entry = ttk.Entry(field, textvariable=name_var, font=_f(10))
    entry.pack(fill="x", pady=3)
    client_field = tk.Frame(win, bg=UI.BG)
    client_field.pack(fill="x", padx=18, pady=(4, 2))
    tk.Label(client_field, text="Client ou fournisseur lié (facultatif)", bg=UI.BG,
             fg=UI.TEXT, font=_f(8, True)).pack(anchor="w")
    client_var = tk.StringVar(value="")
    client_values = [""] + [str(p.get("id", "")) + " — " + str(p.get("name", ""))
                            + " · " + ("Client" if p.get("kind") == "customer" else "Fournisseur")
                            for p in sorted(self.dossier.partners,
                                            key=lambda x: str(x.get("name", "")).lower())]
    ttk.Combobox(client_field, textvariable=client_var, values=client_values,
                 state="readonly", font=_f(9)).pack(fill="x", pady=3)
    card = UI.card(win)
    card.pack(fill="both", expand=True, padx=18, pady=6)
    choice = {"value": "vide"}
    rows = []
    for template in gc.TEMPLATES:
        active = template["id"] == "vide"
        bg = GC_GREEN_SOFT if active else UI.CARD
        row = tk.Frame(card, bg=bg, cursor="hand2", highlightbackground=UI.BORDER,
                       highlightthickness=1)
        row.pack(fill="x", padx=8, pady=2)
        icon = tk.Canvas(row, width=26, height=38, bg=bg, highlightthickness=0)
        icon.pack(side="left", padx=4)
        UI.draw_icon(icon, "grid", 13, 19, 14, UI.ORANGE_DARK)
        box = tk.Frame(row, bg=bg)
        box.pack(side="left", fill="x", expand=True, pady=4)
        tk.Label(box, text=template["name"], bg=bg, fg=UI.TEXT, font=_f(9, True),
                 anchor="w").pack(anchor="w")
        tk.Label(box, text=template["description"], bg=bg, fg=UI.MUTED,
                 font=_f(7), anchor="w", wraplength=420, justify="left").pack(anchor="w")
        rows.append((row, template["id"], box, icon))

        def choose(_=None, tid=template["id"]):
            choice["value"] = tid
            for r, key, b, ic in rows:
                on = key == tid
                bg = UI.ORANGE_SOFT if on else UI.CARD
                r.configure(bg=bg)
                b.configure(bg=bg)
                ic.configure(bg=bg)
                for child in b.winfo_children():
                    child.configure(bg=bg)
        for widget in (row, box, *box.winfo_children(), icon):
            widget.bind("<Button-1>", choose)
    actions = tk.Frame(win, bg=UI.BG)
    actions.pack(fill="x", padx=18, pady=(4, 14))

    def create():
        name = name_var.get().strip() or "Nouveau classeur"
        book = gc.create(self.dossier, name, template=choice["value"])
        raw = client_var.get().strip()
        if raw:
            gc.set_partner(self.dossier, book.get("id"),
                           raw.split(" — ", 1)[0].strip())
        win.destroy()
        self._gc_open_book(book.get("id"))

    ttk.Button(actions, text="Créer", style="Accent.TButton",
               command=create).pack(side="right")
    ttk.Button(actions, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=6)
    self._center(win, 620, 560)
    entry.focus_set()


def _gc_new_from_template(self, template_id):
    template = gc.TEMPLATE_BY_ID.get(template_id) or {}
    book = gc.create(self.dossier, template.get("name") or "Nouveau classeur",
                     template=template_id)
    self._gc_open_book(book.get("id"))


def _gc_rename_book(self, book_id=None):
    book = gc.get(self.dossier, book_id or self._gc_state.get("book_id"))
    if not book:
        return
    name = simpledialog.askstring("Renommer le classeur", "Nom :",
                                  initialvalue=book.get("name"), parent=self.root)
    if not name:
        return
    gc.rename(self.dossier, book.get("id"), name)
    _gc_refresh_library(self)
    self._gc_build_editor()


def _gc_clear_partner(self, book_id):
    gc.set_partner(self.dossier, book_id, "")
    _gc_refresh_library(self)
    self._gc_build_editor()


def _gc_link_partner(self, book_id):
    """Rattacher un classeur Tableur à un client ou à un fournisseur."""
    book_id = book_id or self._gc_state.get("book_id")
    book = gc.get(self.dossier, book_id)
    if not book:
        return
    win = tk.Toplevel(self.root)
    win.title("Lier le classeur à un client ou un fournisseur")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    win.grab_set()
    tk.Label(win, text="Lier à un client ou à un fournisseur", bg=UI.BG, fg=UI.TEXT,
             font=_f(13, True)).pack(anchor="w", padx=18, pady=(16, 2))
    tk.Label(win, text=(f"« {book.get('name') or 'Classeur'} » sera identifié par "
                        "ce tiers dans la bibliothèque, les recherches et les copies."),
             bg=UI.BG, fg=UI.MUTED, font=_f(8), wraplength=440,
             justify="left").pack(anchor="w", padx=18)
    current = ""
    if book.get("partner_id"):
        current = (str(book.get("partner_id")) + " — "
                   + str(book.get("partner_name") or ""))
    values = [""]
    for partner in sorted(self.dossier.partners,
                          key=lambda p: str(p.get("name", "")).lower()):
        values.append(str(partner.get("id", "")) + " — "
                      + str(partner.get("name", "")) + " · "
                      + ("Client" if partner.get("kind") == "customer" else "Fournisseur"))
    var = tk.StringVar(value=current)
    field = tk.Frame(win, bg=UI.BG)
    field.pack(fill="x", padx=18, pady=(14, 4))
    tk.Label(field, text="Tiers lié (vide pour retirer le lien)", bg=UI.BG,
             fg=UI.TEXT, font=_f(8, True)).pack(anchor="w")
    combo = ttk.Combobox(field, textvariable=var, values=values,
                         state="readonly", font=_f(9))
    combo.pack(fill="x", pady=4)
    actions = tk.Frame(win, bg=UI.BG)
    actions.pack(fill="x", padx=18, pady=(8, 16))

    def apply():
        raw = var.get().strip()
        partner_id = raw.split(" — ", 1)[0].strip() if raw else ""
        gc.set_partner(self.dossier, book_id, partner_id)
        win.destroy()
        _gc_refresh_library(self)
        self._gc_build_editor()
        self.toast("Tiers lié au classeur.")

    ttk.Button(actions, text="Lier", style="Accent.TButton",
               command=apply).pack(side="right")
    ttk.Button(actions, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=6)
    self._center(win, 540, 260)
    combo.focus_set()


def _gc_duplicate_book(self, book_id=None):
    book = gc.duplicate(self.dossier, book_id or self._gc_state.get("book_id"))
    if book:
        _gc_refresh_library(self)
        self._gc_open_book(book.get("id"))


def _gc_delete_book(self, book_id=None):
    book = gc.get(self.dossier, book_id or self._gc_state.get("book_id"))
    if not book:
        return
    if not messagebox.askyesno("Supprimer le classeur",
                               "Supprimer « %s » ? Cette action est définitive." % book.get("name"),
                               parent=self.root):
        return
    gc.delete(self.dossier, book.get("id"))
    self._gc_state["book_id"] = None
    self._gc_state["sheet"] = None
    _gc_refresh_library(self)
    self._render_content()


def _gc_table_from_sheet(self, book, sheet=None):
    """Titres et lignes saisies dans une feuille, prêts pour l'import clients.

    La première ligne qui contient au moins deux cellules est l'en-tête ; les
    formules sont lues avec leur valeur calculée, le reste avec la valeur
    saisie (les pourcentages et les nombres restent numériques).
    """
    if sheet is None:
        sheet = _gc_sheet(self)
    if not book or not sheet:
        return [], []
    name = None
    for sheet_name, candidate in (book.get("sheets") or {}).items():
        if candidate is sheet:
            name = sheet_name
            break
    values = gc.compute_sheet(book, name) if name else {}
    first, col1, last, col2 = gc.used_range(sheet)
    header_row = None
    for row in range(first, last + 1):
        filled = 0
        for col in range(col1, col2 + 1):
            if str(gc.get_raw(sheet, gc.cell_ref(row, col)) or "").strip():
                filled += 1
        if filled >= 2:
            header_row = row
            break
    if header_row is None:
        return [], []
    headers = []
    for col in range(col1, col2 + 1):
        label = str(gc.get_raw(sheet, gc.cell_ref(header_row, col)) or "").strip()
        headers.append(label or "Colonne %d" % (col - col1 + 1))
    rows = []
    for row in range(header_row + 1, last + 1):
        line = []
        for col in range(col1, col2 + 1):
            ref = gc.cell_ref(row, col)
            raw = gc.get_raw(sheet, ref)
            if gc.is_formula(raw):
                raw = gc.display_value(values.get(ref),
                                       gc.style_of(sheet, ref))
            line.append(raw)
        if any(str(value or "").strip() for value in line):
            rows.append(line)
    return headers, rows


def _gc_clients_sheet(self, book=None):
    """Feuille clients du classeur ouvert (ou celle qui y ressemble)."""
    import client_import as ci
    book = book or _gc_book(self)
    if not book:
        return None
    current = _gc_sheet(self)
    sheets = []
    if current is not None:
        sheets.append(current)
    for name in book.get("sheet_order") or []:
        candidate = gc.sheet(book, name)
        if candidate is not None and candidate is not current:
            sheets.append(candidate)
    fallback = None
    for candidate in sheets:
        headers, rows = _gc_table_from_sheet(self, book, candidate)
        if ci.looks_like_client_table(headers):
            if fallback is None:
                fallback = candidate
            for name, item in (book.get("sheets") or {}).items():
                if item is candidate and "client" in str(name).casefold():
                    return candidate
    return fallback


def _gc_can_update_clients(self, book=None):
    try:
        return _gc_clients_sheet(self, book) is not None
    except Exception:
        return False


def _gc_client_preview(self, book=None, sheet=None):
    """Aperçu de la mise à jour des fiches clients depuis la feuille."""
    import client_import as ci
    book = book or _gc_book(self)
    sheet = sheet or _gc_clients_sheet(self, book)
    if book is None or sheet is None:
        return None, ("Aucune feuille de clients n'est reconnue dans ce "
                      "classeur. La première ligne doit contenir les titres "
                      "(Code, Nom, Ville…).")
    headers, rows = _gc_table_from_sheet(self, book, sheet)
    mapping = ci.guess_mapping(headers)
    if "name" not in mapping.values():
        return None, ("La colonne du nom ou de la raison sociale n'a pas été "
                      "reconnue. Ajoutez un titre « Nom » sur la première "
                      "ligne, puis réessayez.")
    if not rows:
        return None, "La feuille ne contient aucune ligne de clients."
    preview = ci.build_preview(self.dossier, headers, rows, mapping,
                               {"policy": "update"})
    return preview, ""


def _gc_apply_client_preview(self, book, preview):
    """Écrit les fiches modifiées dans le dossier et enregistre le classeur."""
    import client_import as ci
    result = ci.apply_preview(self.dossier, preview)
    self.dossier.save()
    book["last_clients_update"] = dt.datetime.now().isoformat(timespec="seconds")
    try:
        gc.save(self.dossier, book)
    except Exception:
        pass
    return result


def _gc_update_clients_dialog(self, book_id=None):
    """Bouton « Mettre à jour la base » : aperçu puis écriture des clients."""
    book = gc.get(self.dossier, book_id or self._gc_state.get("book_id"))
    if not book:
        return
    preview, error = _gc_client_preview(self, book)
    if preview is None:
        messagebox.showwarning("Mettre à jour la base clients", error,
                               parent=self.root)
        return
    summary = preview.get("summary") or {}
    actions = {"create": "Créer", "update": "Mettre à jour",
               "skip": "Ignorer", "error": "Erreur"}
    win = tk.Toplevel(self.root)
    win.title("Mettre à jour la base clients")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    win.grab_set()
    tk.Label(win, text="Mettre à jour la base clients", bg=UI.BG, fg=UI.TEXT,
             font=_f(14, True)).pack(anchor="w", padx=18, pady=(16, 2))
    tk.Label(win, text=("Les lignes de la feuille « Clients » vont créer ou "
                        "mettre à jour les fiches du dossier. Une cellule vide "
                        "conserve la valeur déjà enregistrée. Rien n'est écrit "
                        "avant la confirmation ci-dessous."),
             bg=UI.BG, fg=UI.MUTED, font=_f(8), wraplength=660,
             justify="left").pack(anchor="w", padx=18)
    kpis = tk.Frame(win, bg=UI.BG)
    kpis.pack(fill="x", padx=18, pady=(10, 4))
    for label, value, color in (
            ("Lignes", summary.get("rows", 0), UI.BLUE),
            ("Nouvelles", summary.get("new", 0), UI.GREEN),
            ("Mises à jour", summary.get("updates", 0), UI.ORANGE_DARK),
            ("Erreurs", summary.get("errors", 0), UI.RED)):
        box = UI.card(kpis)
        box.pack(side="left", fill="x", expand=True, padx=(0, 6))
        tk.Label(box, text=str(value), bg=UI.CARD, fg=color,
                 font=_f(17, True)).pack(anchor="w", padx=10, pady=(6, 0))
        tk.Label(box, text=label, bg=UI.CARD, fg=UI.MUTED,
                 font=_f(7)).pack(anchor="w", padx=10, pady=(0, 6))
    card = UI.card(win)
    card.pack(fill="both", expand=True, padx=18, pady=(4, 8))
    holder = UI.ScrollFrame(card, bg=UI.CARD, pad=0)
    holder.pack(fill="both", expand=True, padx=6, pady=6)
    shown = 0
    for entry in preview.get("entries") or []:
        if entry.get("action") == "skip" and shown >= 6:
            continue
        row = tk.Frame(holder.body, bg=UI.CARD)
        row.pack(fill="x", padx=2, pady=1)
        color = {"create": UI.GREEN, "update": UI.ORANGE_DARK,
                 "error": UI.RED}.get(entry.get("action"), UI.MUTED)
        tk.Label(row, text=actions.get(entry.get("action"), ""), bg=UI.CARD,
                 fg=color, font=_f(8, True), width=13, anchor="w").pack(side="left")
        tk.Label(row, text=str(entry.get("code") or "—"), bg=UI.CARD,
                 fg=UI.TEXT, font=_f(8, True), width=12, anchor="w").pack(side="left")
        tk.Label(row, text=_elide(entry.get("name") or "", 44), bg=UI.CARD,
                 fg=UI.TEXT, font=_f(8), anchor="w").pack(side="left")
        if entry.get("errors"):
            tk.Label(row, text=_elide(" · ".join(entry["errors"]), 52),
                     bg=UI.CARD, fg=UI.RED, font=_f(7), anchor="w").pack(
                side="left", padx=6)
        shown += 1
        if shown >= 24:
            break
    if not shown:
        tk.Label(holder.body, text="Aucune ligne à mettre à jour.",
                 bg=UI.CARD, fg=UI.MUTED, font=_f(9)).pack(anchor="w", padx=8, pady=10)
    warnings = []
    for entry in preview.get("entries") or []:
        warnings.extend(entry.get("warnings") or [])
    if warnings:
        tk.Label(win, text=_elide(" · ".join(warnings), 180), bg=UI.BG,
                 fg=UI.ORANGE_DARK, font=_f(7), wraplength=680,
                 justify="left").pack(anchor="w", padx=18)
    accept = tk.BooleanVar(value=False)
    actions_row = tk.Frame(win, bg=UI.BG)
    actions_row.pack(fill="x", padx=18, pady=(4, 14))
    button = ttk.Button(actions_row, text="Mettre à jour la base",
                        style="Accent.TButton", state="disabled")

    def toggle():
        button.configure(state="normal" if accept.get() else "disabled")

    ttk.Checkbutton(actions_row, variable=accept, command=toggle,
                    text="Je confirme la mise à jour des fiches clients").pack(
        side="left")

    def apply():
        result = _gc_apply_client_preview(self, book, preview)
        win.destroy()
        message = ("%d fiche(s) créée(s) · %d mise(s) à jour · %d échec(s)."
                   % (result.get("created", 0), result.get("updated", 0),
                      result.get("failed", 0)))
        self._gc_toast(message)
        if hasattr(self, "gc_saved_label"):
            self.gc_saved_label.configure(text="Base à jour", fg=UI.GREEN)
        _gc_draw(self)

    button.configure(command=apply)
    button.pack(side="right")
    ttk.Button(actions_row, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=8)
    useful = summary.get("new", 0) + summary.get("updates", 0)
    if not useful:
        button.configure(state="disabled",
                         text="Aucune fiche à mettre à jour")
    self._center(win, 760, 560)


def _gc_database_dialog(self):
    win = tk.Toplevel(self.root)
    win.title("Bases de données du dossier")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    tk.Label(win, text="Bases de données", bg=UI.BG, fg=UI.TEXT,
             font=_f(14, True)).pack(anchor="w", padx=18, pady=(16, 2))
    tk.Label(win, text=("Générez des tables Tableur depuis les données du dossier, "
                        "ou exportez-les toutes en une fois au format .xlsx."),
             bg=UI.BG, fg=UI.MUTED, font=_f(8), wraplength=640,
             justify="left").pack(anchor="w", padx=18)
    card = UI.card(win)
    card.pack(fill="both", expand=True, padx=18, pady=8)
    holder = UI.ScrollFrame(card, bg=UI.CARD, pad=0)
    holder.pack(fill="both", expand=True, padx=6, pady=6)
    vars_ = {}
    for key, label, func in gc.DATASETS:
        data = func(self.dossier)
        row = tk.Frame(holder.body, bg=UI.CARD)
        row.pack(fill="x", padx=4, pady=2)
        var = tk.BooleanVar(value=True)
        vars_[key] = var
        ttk.Checkbutton(row, variable=var).pack(side="left")
        tk.Label(row, text=label, bg=UI.CARD, fg=UI.TEXT, font=_f(9, True),
                 width=22, anchor="w").pack(side="left")
        tk.Label(row, text="%d ligne%s · %d colonne%s" % (
            len(data["rows"]), "s" if len(data["rows"]) > 1 else "",
            len(data["columns"]), "s" if len(data["columns"]) > 1 else ""),
            bg=UI.CARD, fg=UI.MUTED, font=_f(8)).pack(side="left")
    actions = tk.Frame(win, bg=UI.BG)
    actions.pack(fill="x", padx=18, pady=(2, 14))
    tk.Label(actions, text="Toutes les tables sont incluses par défaut.",
             bg=UI.BG, fg=UI.MUTED, font=_f(7)).pack(side="left")

    def keys():
        return [k for k in vars_ if vars_[k].get()]

    def create():
        chosen = keys()
        if not chosen:
            return
        book = gc.workbook_from_datasets(self.dossier, chosen)
        gc.add(self.dossier, book)
        win.destroy()
        _gc_refresh_library(self)
        self._gc_open_book(book.get("id"))

    def export():
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Exporter les bases en Excel",
            defaultextension=".xlsx",
            initialfile="bases_compta_%s.xlsx" % model.today().isoformat(),
            filetypes=[("Classeur Excel", "*.xlsx"), ("Tous les fichiers", "*.*")])
        if not path:
            return
        try:
            sheets = gc.export_database(path, self.dossier, keys())
            win.destroy()
            self._gc_toast("Export Excel terminé : %d feuilles." % len(sheets))
        except Exception as exc:
            messagebox.showerror("Export impossible", str(exc), parent=self.root)

    ttk.Button(actions, text="Créer le classeur", style="Accent.TButton",
               command=create).pack(side="right", padx=(6, 0))
    ttk.Button(actions, text="Exporter .xlsx", style="Ghost.TButton",
               command=export).pack(side="right")
    ttk.Button(actions, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=6)
    self._center(win, 700, 520)


def _gc_refresh_current(self):
    book = _gc_book(self)
    if not book:
        return
    if (book.get("source") or {}).get("type") == "database":
        self._gc_refresh_database(book.get("id"))
    else:
        _gc_draw(self)
        self._gc_toast("Feuille recalculée.")


def _gc_refresh_database(self, book_id=None):
    book = gc.get(self.dossier, book_id or self._gc_state.get("book_id"))
    if not book or (book.get("source") or {}).get("type") != "database":
        self._gc_toast("Ce classeur n'est pas une base du dossier.", "info")
        return
    if not messagebox.askyesno(
            "Actualiser la base",
            "Recharger les tables depuis le dossier ? Les modifications faites "
            "dans ce classeur seront remplacées.", parent=self.root):
        return
    gc.refresh_database_workbook(self.dossier, book)
    gc.save(self.dossier, book)
    self.dossier.save()
    self._gc_state["sheet"] = (book.get("sheet_order") or [None])[0]
    _gc_sheet_tabs(self)
    self._gc_build_editor()
    self._gc_toast("Base actualisée depuis le dossier.")


def _gc_export_book(self, book_id=None):
    book = gc.get(self.dossier, book_id or self._gc_state.get("book_id"))
    if not book:
        self._gc_toast("Aucun classeur à exporter.", "info")
        return
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter le classeur en Excel",
        defaultextension=".xlsx",
        initialfile=re.sub(r"[^\w\- ]", "_", book.get("name") or "classeur") + ".xlsx",
        filetypes=[("Classeur Excel", "*.xlsx"), ("Tous les fichiers", "*.*")])
    if not path:
        return
    try:
        gc.export_workbook(path, book)
        self._gc_toast("Classeur exporté : %s" % os.path.basename(path))
    except Exception as exc:
        messagebox.showerror("Export impossible", str(exc), parent=self.root)


def _gc_export_all(self):
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter toutes les bases en Excel",
        defaultextension=".xlsx",
        initialfile="bases_compta_%s.xlsx" % model.today().isoformat(),
        filetypes=[("Classeur Excel", "*.xlsx"), ("Tous les fichiers", "*.*")])
    if not path:
        return
    try:
        sheets = gc.export_database(path, self.dossier)
        self._gc_toast("Export Excel terminé : %d feuilles." % len(sheets))
    except Exception as exc:
        messagebox.showerror("Export impossible", str(exc), parent=self.root)


def _gc_import_csv(self):
    path = filedialog.askopenfilename(
        parent=self.root, title="Importer un CSV dans Tableur",
        filetypes=[("Fichiers CSV", "*.csv *.txt *.tsv"),
                   ("Tous les fichiers", "*.*")])
    if not path:
        return
    try:
        book = gc.import_csv(path)
    except Exception as exc:
        messagebox.showerror("Import impossible", str(exc), parent=self.root)
        return
    if not book:
        self._gc_toast("Le fichier ne contient aucune ligne.", "info")
        return
    gc.add(self.dossier, book)
    _gc_refresh_library(self)
    self._gc_open_book(book.get("id"))
    self._gc_toast("CSV importé dans un nouveau classeur.")


def _gc_formula_help(self):
    win = tk.Toplevel(self.root)
    win.title("Fonctions Tableur")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    tk.Label(win, text="Fonctions disponibles", bg=UI.BG, fg=UI.TEXT,
             font=_f(14, True)).pack(anchor="w", padx=18, pady=(16, 4))
    text = tk.Text(win, bg=UI.CARD, fg=UI.TEXT, relief="flat",
                   font=("Consolas", 9), padx=12, pady=10, wrap="word")
    text.pack(fill="both", expand=True, padx=18, pady=6)
    groups = [
        ("Calcul", "SOMME, MOYENNE, MIN, MAX, NB, NBVAL, PRODUIT, ARRONDI, "
                   "ARRONDI.SUP, ARRONDI.INF, ABS, ENT, MOD, PUISSANCE, RACINE"),
        ("Conditions", "SI, SIERREUR, ET, OU, NON, ESTVIDE, ESTERREUR, ESTNUM"),
        ("Recherche", "RECHERCHEV, RECHERCHEH, INDEX, EQUIV, NB.SI, SOMME.SI"),
        ("Texte", "CONCATENER, GAUCHE, DROITE, STXT, NBCAR, MAJUSCULE, "
                  "MINUSCULE, SUPPRESPACE, SUBSTITUE, TROUVE, TEXTE, JOINDRE"),
        ("Dates", "DATE, AUJOURDHUI, MAINTENANT, ANNEE, MOIS, JOUR"),
        ("Tableaux", "Référence structurée : =SOMME(Tableau1[Montant])"),
    ]
    text.insert("end", "Saisissez une formule précédée de « = ».\n"
                       "Les arguments se séparent par « ; » ou « , » et les "
                       "décimales utilisent la virgule ou le point.\n\n")
    for title, body in groups:
        text.insert("end", title + "\n", "title")
        text.insert("end", body + "\n\n")
    text.tag_configure("title", font=("Segoe UI", 10, "bold"), foreground=UI.ORANGE_DARK)
    text.configure(state="disabled")
    ttk.Button(win, text="Fermer", style="Accent.TButton",
               command=win.destroy).pack(side="right", padx=18, pady=(0, 14))
    self._center(win, 700, 560)


def _gc_about(self):
    messagebox.showinfo(
        "Tableur",
        "Tableur pour Gestion Plus\n\n"
        "Classeurs multi-feuilles, formules, tableaux, tri, totaux et "
        "export .xlsx.\n"
        "Réimplémentation indépendante inspirée du README public de GridCraft "
        "(ArtCraft, licence MIT OR Apache-2.0). Aucun code de GridCraft n'est "
        "repris.\n\n"
        "Les données restent dans le dossier portable Gestion Plus.",
        parent=self.root)


def _gc_toast(self, message, kind="success"):
    try:
        self.toast(message, kind)
    except Exception:
        pass
