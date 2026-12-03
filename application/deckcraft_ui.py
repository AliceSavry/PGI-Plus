# -*- coding: utf-8 -*-
"""Interface du studio Deckcraft, greffée sur la classe principale.

Présentations, dispositions, thèmes, diaporama plein écran, export PDF et
PowerPoint. Le module reste séparé pour ne pas alourdir `ui.py` ; `install`
attache les méthodes à la classe au moment de l'import.
"""
from __future__ import annotations

import os
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

import deckcraft as dc
import doc_design as dd

UI = None


def _f(size=9, bold=False, italic=False):
    family = getattr(UI, "FONT", "Segoe UI") if UI else "Segoe UI"
    return (family, size, "bold" if bold else ("italic" if italic else "normal"))


def install(cls, module):
    UI = module
    globals()["UI"] = module
    cls.build_deckcraft = build_deckcraft
    cls._dc_init = _dc_init
    cls._dc_state_for = _dc_state_for
    cls._dc_deck = _dc_deck
    cls._dc_slide = _dc_slide
    cls._dc_new_deck = _dc_new_deck
    cls._dc_pick_template = _dc_pick_template
    cls._dc_refresh_library = _dc_refresh_library
    cls._dc_open_deck = _dc_open_deck
    cls._dc_deck_menu = _dc_deck_menu
    cls._dc_duplicate = _dc_duplicate
    cls._dc_delete = _dc_delete
    cls._dc_add_slide = _dc_add_slide
    cls._dc_duplicate_slide = _dc_duplicate_slide
    cls._dc_delete_slide = _dc_delete_slide
    cls._dc_select_slide = _dc_select_slide
    cls._dc_load_slide = _dc_load_slide
    cls._dc_pull = _dc_pull
    cls._dc_mark_dirty = _dc_mark_dirty
    cls._dc_save = _dc_save
    cls._dc_set_layout = _dc_set_layout
    cls._dc_set_theme = _dc_set_theme
    cls._dc_draw_preview = _dc_draw_preview
    cls._dc_draw_slide = _dc_draw_slide
    cls._dc_present = _dc_present
    cls._dc_export_pdf = _dc_export_pdf
    cls._dc_export_pptx = _dc_export_pptx
    cls.deckcraft_shortcut_save = deckcraft_shortcut_save
    return cls


def _dc_init(self):
    state = self.__dict__.setdefault("_dc_state", {})
    state.setdefault("deck_id", "")
    state.setdefault("slide", 0)
    state.setdefault("dirty", False)
    state.setdefault("search", "")
    state.setdefault("_after", None)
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
    deck = dc.get(self.dossier, state.get("deck_id")) if state.get("deck_id") else None
    return deck


def _dc_slide(self, deck=None):
    deck = deck if deck is not None else _dc_deck(self)
    if not deck or not deck.get("slides"):
        return None
    state = _dc_state_for(self)
    index = max(0, min(int(state.get("slide") or 0), len(deck["slides"]) - 1))
    state["slide"] = index
    return deck["slides"][index]


def build_deckcraft(self):
    state = _dc_init(self)
    deck = _dc_deck(self)
    outer = tk.Frame(self.content, bg=UI.BG)
    outer.pack(fill="both", expand=True)
    head = tk.Frame(outer, bg=UI.BG)
    head.pack(fill="x", padx=14, pady=(6, 3))
    left = tk.Frame(head, bg=UI.BG)
    left.pack(side="left")
    tk.Label(left, text="Deckcraft", bg=UI.BG, fg=UI.TEXT,
             font=_f(17, True)).pack(anchor="w")
    tk.Label(left, text=("Présentations, diaporamas et slides — thèmes, "
                         "diaporama plein écran, export PDF et PowerPoint"),
             bg=UI.BG, fg=UI.MUTED, font=_f(8)).pack(anchor="w")
    right = tk.Frame(head, bg=UI.BG)
    right.pack(side="right", pady=3)
    UI.badge(right, "Moteur local · 16:9", UI.GREEN, size=8).pack(side="left", padx=4)
    ttk.Button(right, text="Modèles", style="Ghost.TButton",
               command=self._dc_pick_template).pack(side="left", padx=3)
    ttk.Button(right, text="Diaporama", style="Ghost.TButton",
               command=self._dc_present).pack(side="left", padx=3)
    ttk.Button(right, text="Enregistrer", style="Ghost.TButton",
               command=lambda: self._dc_save(force=True)).pack(side="left", padx=3)
    ttk.Button(right, text="Nouvelle présentation", style="Accent.TButton",
               command=self._dc_new_deck).pack(side="left", padx=(5, 0))

    body = tk.Frame(outer, bg=UI.BG)
    body.pack(fill="both", expand=True, padx=14, pady=(0, 6))
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(1, weight=1, minsize=460)
    library = UI.card(body)
    library.grid(row=0, column=0, sticky="nsw", padx=(0, 7))
    library.configure(width=232)
    library.grid_propagate(False)
    editor = UI.card(body)
    editor.grid(row=0, column=1, sticky="nsew")
    props = UI.card(body)
    props.grid(row=0, column=2, sticky="nse", padx=(7, 0))
    props.configure(width=292)
    props.grid_propagate(False)
    self.dc_library = library
    self.dc_editor = editor
    self.dc_props = props
    _dc_build_library(self, library)
    _dc_build_editor(self, editor, deck)
    _dc_build_props(self, props, deck)
    _dc_load_slide(self, deck)


def _dc_build_library(self, card):
    clear = UI.clear
    clear(card)
    top = tk.Frame(card, bg=UI.CARD)
    top.pack(fill="x", padx=10, pady=(9, 3))
    tk.Label(top, text="Présentations", bg=UI.CARD, fg=UI.TEXT,
             font=_f(11, True)).pack(side="left")
    UI.badge(top, str(len(dc.all_decks(self.dossier))), UI.BLUE, size=7).pack(
        side="right")
    search = tk.Frame(card, bg=UI.CARD)
    search.pack(fill="x", padx=9, pady=(2, 5))
    self.dc_search_var = tk.StringVar(value=_dc_state_for(self).get("search", ""))
    entry = ttk.Entry(search, textvariable=self.dc_search_var, font=_f(8))
    entry.pack(fill="x")
    self.dc_search_var.trace_add("write", lambda *_: self._dc_refresh_library())
    self.dc_list_holder = UI.ScrollFrame(card, bg=UI.CARD, pad=0)
    self.dc_list_holder.pack(fill="both", expand=True, padx=3, pady=(0, 3))
    bottom = tk.Frame(card, bg=UI.CARD)
    bottom.pack(fill="x", padx=9, pady=(3, 8))
    ttk.Button(bottom, text="Nouvelle", style="Accent.TButton",
               command=self._dc_new_deck).pack(side="left", fill="x",
                                               expand=True, padx=(0, 3))
    ttk.Button(bottom, text="Modèles", style="Ghost.TButton",
               command=self._dc_pick_template).pack(side="left")
    self._dc_refresh_library()


def _dc_refresh_library(self):
    holder = getattr(self, "dc_list_holder", None)
    if holder is None:
        return
    clear = UI.clear
    clear(holder.body)
    state = _dc_state_for(self)
    state["search"] = (getattr(self, "dc_search_var", None).get()
                       if getattr(self, "dc_search_var", None) else "")
    query = (state.get("search") or "").strip().lower()
    decks = dc.all_decks(self.dossier)
    if query:
        decks = [deck for deck in decks
                 if query in str(deck.get("title", "")).lower()]
    if not decks:
        box = tk.Frame(holder.body, bg=UI.CARD)
        box.pack(fill="both", expand=True, padx=12, pady=18)
        tk.Label(box, text="Aucune présentation", bg=UI.CARD, fg=UI.TEXT,
                 font=_f(9, True)).pack(anchor="w")
        tk.Label(box, text=("Créez une présentation depuis un modèle ou "
                            "partez d'une page blanche."),
                 bg=UI.CARD, fg=UI.MUTED, font=_f(8), wraplength=180,
                 justify="left").pack(anchor="w", pady=(3, 8))
        ttk.Button(box, text="Créer", style="Ghost.TButton",
                   command=self._dc_new_deck).pack(anchor="w")
        return
    for deck in decks:
        active = deck.get("id") == state.get("deck_id")
        bg = UI.ORANGE_SOFT if active else UI.CARD
        row = tk.Frame(holder.body, bg=bg, cursor="hand2",
                       highlightbackground=UI.BORDER, highlightthickness=1)
        row.pack(fill="x", padx=2, pady=1)
        box = tk.Frame(row, bg=bg)
        box.pack(fill="x", padx=7, pady=4)
        tk.Label(box, text=_dc_elide(deck.get("title", "Présentation"), 26),
                 bg=bg, fg=UI.ORANGE_DARK if active else UI.TEXT,
                 font=_f(8, True), anchor="w").pack(anchor="w")
        meta = "%d diapositive(s) · %s" % (
            len(deck.get("slides") or []),
            dc.THEMES.get(deck.get("theme"), {}).get("label", "Nuit"))
        tk.Label(box, text=meta, bg=bg, fg=UI.MUTED, font=_f(7)).pack(anchor="w")
        for widget in (row, box, *box.winfo_children()):
            widget.bind("<Button-1>", lambda e, did=deck.get("id"):
                        self._dc_open_deck(did))
            widget.bind("<Button-3>", lambda e, did=deck.get("id"):
                        self._dc_deck_menu(e, did))


def _dc_elide(value, limit):
    value = str(value or "")
    return value if len(value) <= limit else value[:max(1, limit - 1)] + "…"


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
    deck = dc.create(self.dossier, "commercial")
    _dc_state_for(self)["deck_id"] = deck["id"]
    _dc_state_for(self)["slide"] = 0
    self._render_content()
    self.toast("Présentation créée depuis le modèle commercial.", "ok")


def _dc_pick_template(self):
    win, body, footer = self._form_window(
        "Nouvelle présentation Deckcraft",
        "Choisissez un modèle, puis donnez-lui un titre", 780, 620,
        "grid", UI.PURPLE)
    left = tk.Frame(body, bg=UI.CARD, highlightbackground=UI.BORDER,
                    highlightthickness=1)
    left.pack(side="left", fill="y", padx=(0, 8))
    left.configure(width=250)
    left.grid_propagate(False)
    titles = [template["name"] for template in dc.TEMPLATES]
    selected = {"index": 0}
    listbox = tk.Listbox(left, font=_f(9), activestyle="none",
                         selectbackground=UI.ORANGE_SOFT,
                         selectforeground=UI.ORANGE_DARK, relief="flat",
                         highlightthickness=0, bg=UI.CARD, fg=UI.TEXT)
    for title in titles:
        listbox.insert("end", title)
    listbox.pack(fill="both", expand=True, padx=8, pady=8)
    listbox.selection_set(0)
    right = tk.Frame(body, bg=UI.CARD)
    right.pack(side="left", fill="both", expand=True)
    tk.Label(right, text="Titre de la présentation", bg=UI.CARD, fg=UI.MUTED,
             font=_f(8, True)).pack(anchor="w", pady=(2, 2))
    title_var = tk.StringVar(value=titles[0])
    ttk.Entry(right, textvariable=title_var, font=_f(10)).pack(fill="x")
    preview = tk.Text(right, height=16, bg=UI.CARD_ALT, fg=UI.TEXT,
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
            text.append("%d. [%s] %s" % (index, slide.get("layout"),
                                         slide.get("title", "")))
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

    ttk.Button(footer, text="Créer la présentation", style="Accent.TButton",
               command=create).pack(side="right", padx=14, pady=10)
    ttk.Button(footer, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", pady=10)
    return win


def _dc_build_editor(self, card, deck):
    clear = UI.clear
    clear(card)
    bar = tk.Frame(card, bg=UI.CARD_ALT)
    bar.pack(fill="x", padx=6, pady=(5, 3))
    ttk.Button(bar, text="+ Diapositive", style="Ghost.TButton",
               command=self._dc_add_slide).pack(side="left", padx=2)
    ttk.Button(bar, text="Dupliquer", style="Ghost.TButton",
               command=self._dc_duplicate_slide).pack(side="left", padx=2)
    ttk.Button(bar, text="Supprimer", style="Ghost.TButton",
               command=self._dc_delete_slide).pack(side="left", padx=2)
    tk.Label(bar, text="Disposition", bg=UI.CARD_ALT, fg=UI.MUTED,
             font=_f(7, True)).pack(side="left", padx=(10, 3))
    layout_labels = [label for _key, label in dc.LAYOUTS]
    slide = _dc_slide(self, deck)
    current_layout = next((label for key, label in dc.LAYOUTS
                           if slide and key == slide.get("layout")),
                          layout_labels[0])
    self.dc_layout_var = tk.StringVar(value=current_layout)
    combo = ttk.Combobox(bar, textvariable=self.dc_layout_var,
                         values=layout_labels, state="readonly",
                         font=_f(8), width=18)
    combo.pack(side="left", padx=2)
    combo.bind("<<ComboboxSelected>>", lambda e: self._dc_set_layout())
    tk.Label(bar, text="Thème", bg=UI.CARD_ALT, fg=UI.MUTED,
             font=_f(7, True)).pack(side="left", padx=(10, 3))
    theme_labels = [theme["label"] for theme in dc.THEMES.values()]
    theme_keys = list(dc.THEMES.keys())
    current_theme = (dc.THEMES.get(deck.get("theme"), dc.THEMES["nuit"])["label"]
                     if deck else theme_labels[0])
    self.dc_theme_var = tk.StringVar(value=current_theme)
    theme_combo = ttk.Combobox(bar, textvariable=self.dc_theme_var,
                               values=theme_labels, state="readonly",
                               font=_f(8), width=13)
    theme_combo.pack(side="left", padx=2)
    theme_combo.bind("<<ComboboxSelected>>", lambda e: self._dc_set_theme())
    ttk.Button(bar, text="Exporter PDF", style="Ghost.TButton",
               command=self._dc_export_pdf).pack(side="right", padx=2)
    ttk.Button(bar, text="Exporter .pptx", style="Ghost.TButton",
               command=self._dc_export_pptx).pack(side="right", padx=2)
    ttk.Button(bar, text="Diaporama", style="Accent.TButton",
               command=self._dc_present).pack(side="right", padx=4)

    main = tk.Frame(card, bg="#E8ECF1")
    main.pack(fill="both", expand=True, padx=6, pady=(0, 6))
    strip = tk.Frame(main, bg=UI.CARD)
    strip.pack(side="left", fill="y", padx=(0, 6))
    strip.configure(width=158)
    strip.pack_propagate(False)
    tk.Label(strip, text="Diapositives", bg=UI.CARD, fg=UI.TEXT,
             font=_f(8, True)).pack(anchor="w", padx=6, pady=(4, 2))
    self.dc_slide_list = tk.Listbox(
        strip, font=_f(8), activestyle="none", width=22,
        selectbackground=UI.ORANGE_SOFT, selectforeground=UI.ORANGE_DARK,
        relief="flat", highlightthickness=0, bg=UI.CARD, fg=UI.TEXT)
    self.dc_slide_list.pack(fill="both", expand=True, padx=5, pady=(0, 4))
    self.dc_slide_list.bind("<<ListboxSelect>>", lambda e: self._dc_select_slide())
    wrap = tk.Frame(main, bg="#D2DAE4")
    wrap.pack(side="left", fill="both", expand=True, padx=(0, 0))
    self.dc_canvas = tk.Canvas(wrap, bg="#D2DAE4", highlightthickness=0, bd=0)
    self.dc_canvas.pack(fill="both", expand=True, padx=10, pady=10)
    self.dc_canvas.bind("<Configure>", lambda e: self._dc_draw_preview())
    self.dc_slide_list.bind("<Double-1>", lambda e: self._dc_present())
    _dc_fill_slides(self)
    self.root.after(40, self._dc_draw_preview)


def _dc_fill_slides(self):
    if not hasattr(self, "dc_slide_list"):
        return
    deck = _dc_deck(self)
    state = _dc_state_for(self)
    self.dc_slide_list.delete(0, "end")
    if not deck:
        return
    for index, slide in enumerate(deck.get("slides") or [], 1):
        title = str(slide.get("title") or "Diapositive").replace("\n", " ")
        self.dc_slide_list.insert("end", "%d. %s" % (index, _dc_elide(title, 16)))
    index = min(int(state.get("slide") or 0),
                max(0, len(deck.get("slides") or []) - 1))
    state["slide"] = index
    if deck.get("slides"):
        self.dc_slide_list.selection_clear(0, "end")
        self.dc_slide_list.selection_set(index)
        self.dc_slide_list.see(index)


def _dc_build_props(self, card, deck):
    clear = UI.clear
    clear(card)
    tk.Label(card, text="Diapositive", bg=UI.CARD, fg=UI.TEXT,
             font=_f(11, True)).pack(anchor="w", padx=10, pady=(9, 2))
    tk.Label(card, text=("Les puces s'écrivent une par ligne. Les chiffres "
                         "clés utilisent « valeur | libellé »."),
             bg=UI.CARD, fg=UI.MUTED, font=_f(7), wraplength=260,
             justify="left").pack(anchor="w", padx=10, pady=(0, 6))
    slide = _dc_slide(self, deck)
    self.dc_title_var = tk.StringVar(value=(slide or {}).get("title", ""))
    self.dc_subtitle_var = tk.StringVar(value=(slide or {}).get("subtitle", ""))
    for label, var in (("Titre", self.dc_title_var),
                       ("Sous-titre / citation", self.dc_subtitle_var)):
        tk.Label(card, text=label, bg=UI.CARD, fg=UI.MUTED,
                 font=_f(8, True)).pack(anchor="w", padx=10, pady=(3, 1))
        entry = ttk.Entry(card, textvariable=var, font=_f(9))
        entry.pack(fill="x", padx=10)
        entry.bind("<KeyRelease>", lambda e: self._dc_pull())
    tk.Label(card, text="Puces", bg=UI.CARD, fg=UI.MUTED,
             font=_f(8, True)).pack(anchor="w", padx=10, pady=(7, 1))
    self.dc_bullets_text = tk.Text(card, height=6, bg=UI.WHITE, fg=UI.TEXT,
                                   relief="flat", highlightbackground=UI.BORDER,
                                   highlightthickness=1, font=_f(8), wrap="word",
                                   padx=5, pady=4)
    self.dc_bullets_text.pack(fill="x", padx=10)
    self.dc_bullets_text.insert("1.0", "\n".join((slide or {}).get("bullets") or []))
    self.dc_bullets_text.bind("<KeyRelease>", lambda e: self._dc_pull())
    tk.Label(card, text="Seconde colonne (deux colonnes)", bg=UI.CARD,
             fg=UI.MUTED, font=_f(8, True)).pack(anchor="w", padx=10,
                                                 pady=(7, 1))
    self.dc_bullets2_text = tk.Text(card, height=4, bg=UI.WHITE, fg=UI.TEXT,
                                    relief="flat", highlightbackground=UI.BORDER,
                                    highlightthickness=1, font=_f(8), wrap="word",
                                    padx=5, pady=4)
    self.dc_bullets2_text.pack(fill="x", padx=10)
    self.dc_bullets2_text.insert("1.0", "\n".join((slide or {}).get("bullets2") or []))
    self.dc_bullets2_text.bind("<KeyRelease>", lambda e: self._dc_pull())
    tk.Label(card, text="Notes du présentateur", bg=UI.CARD, fg=UI.MUTED,
             font=_f(8, True)).pack(anchor="w", padx=10, pady=(7, 1))
    self.dc_notes_text = tk.Text(card, height=4, bg=UI.WHITE, fg=UI.TEXT,
                                 relief="flat", highlightbackground=UI.BORDER,
                                 highlightthickness=1, font=_f(8), wrap="word",
                                 padx=5, pady=4)
    self.dc_notes_text.pack(fill="x", padx=10)
    self.dc_notes_text.insert("1.0", (slide or {}).get("note", ""))
    self.dc_notes_text.bind("<KeyRelease>", lambda e: self._dc_pull())
    ttk.Button(card, text="Enregistrer", style="Accent.TButton",
               command=lambda: self._dc_save(force=True)).pack(
                   fill="x", padx=10, pady=(8, 4))
    self.dc_saved_label = tk.Label(card, text="", bg=UI.CARD, fg=UI.MUTED,
                                   font=_f(7))
    self.dc_saved_label.pack(anchor="w", padx=10)


def _dc_load_slide(self, deck=None):
    deck = deck if deck is not None else _dc_deck(self)
    slide = _dc_slide(self, deck)
    if slide is None:
        return
    self.dc_title_var.set(slide.get("title", ""))
    self.dc_subtitle_var.set(slide.get("subtitle", ""))
    for widget, key in ((getattr(self, "dc_bullets_text", None), "bullets"),
                        (getattr(self, "dc_bullets2_text", None), "bullets2")):
        if widget is None:
            continue
        widget.delete("1.0", "end")
        widget.insert("1.0", "\n".join(slide.get(key) or []))
    if getattr(self, "dc_notes_text", None) is not None:
        self.dc_notes_text.delete("1.0", "end")
        self.dc_notes_text.insert("1.0", slide.get("note", ""))
    if getattr(self, "dc_layout_var", None) is not None:
        self.dc_layout_var.set(dc.LAYOUT_LABELS.get(slide.get("layout"),
                                                     "Titre et puces"))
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
    for widget, key in ((getattr(self, "dc_bullets_text", None), "bullets"),
                        (getattr(self, "dc_bullets2_text", None), "bullets2")):
        if widget is not None:
            slide[key] = [line for line in
                          widget.get("1.0", "end-1c").splitlines()]
    if getattr(self, "dc_notes_text", None) is not None:
        slide["note"] = self.dc_notes_text.get("1.0", "end-1c")
    _dc_fill_slides(self)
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
    state["_after"] = self.root.after(900, lambda: self._dc_save())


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
        self.dc_saved_label.configure(text="Enregistré · %s" % deck.get("updated", "")[-8:])


def _dc_theme_key(self):
    label = getattr(self, "dc_theme_var", None).get() if getattr(self, "dc_theme_var", None) else ""
    for key, theme in dc.THEMES.items():
        if theme["label"] == label:
            return key
    return _dc_deck(self).get("theme", "nuit") if _dc_deck(self) else "nuit"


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
    self._dc_mark_dirty()
    self._dc_draw_preview()


def _dc_select_slide(self):
    if not hasattr(self, "dc_slide_list"):
        return
    selection = self.dc_slide_list.curselection()
    if not selection:
        return
    index = int(selection[0])
    state = _dc_state_for(self)
    if index == state.get("slide"):
        return
    self._dc_pull()
    state["slide"] = index
    _dc_load_slide(self)


def _dc_add_slide(self):
    deck = _dc_deck(self)
    if not deck:
        return
    deck.setdefault("slides", []).append(
        dc.new_slide("titre_contenu", "Nouvelle diapositive",
                     bullets=["Point 1", "Point 2"]))
    _dc_state_for(self)["slide"] = len(deck["slides"]) - 1
    _dc_fill_slides(self)
    _dc_load_slide(self)
    self._dc_mark_dirty()
    self._dc_save(force=True)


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
    _dc_fill_slides(self)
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
    _dc_fill_slides(self)
    _dc_load_slide(self)
    self._dc_mark_dirty()
    self._dc_save(force=True)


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
                                "la bibliothèque.", fill=UI.MUTED,
                           font=_f(9))
        return
    width = max(120, canvas.winfo_width())
    height = max(80, canvas.winfo_height())
    scale = min((width - 20) / dc.SLIDE_W, (height - 20) / dc.SLIDE_H)
    ox = (width - dc.SLIDE_W * scale) / 2.0
    oy = (height - dc.SLIDE_H * scale) / 2.0
    shadow = 3
    canvas.create_rectangle(ox + shadow, oy + shadow,
                            ox + dc.SLIDE_W * scale + shadow,
                            oy + dc.SLIDE_H * scale + shadow,
                            fill="#AEB9C6", outline="")
    total = len(deck.get("slides") or [])
    footer = ((self.dossier.settings.get("company") or {}).get("name") or "")
    self._dc_draw_slide(canvas, deck, slide, _dc_state_for(self)["slide"],
                        total, footer, scale, ox, oy)
    canvas.create_text(ox, oy + dc.SLIDE_H * scale + 6, anchor="nw",
                       text="%d / %d · %s" % (_dc_state_for(self)["slide"] + 1,
                                              total, deck.get("title", "")),
                       fill=UI.MUTED, font=_f(8))


def _dc_draw_slide(self, canvas, deck, slide, index, total, footer,
                   scale, ox, oy):
    family = UI.FONT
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
            font_size = max(4, int(round(size * scale)))
            canvas.create_text(ox + x * scale, oy + y * scale,
                               anchor=anchor, text=text,
                               fill=color,
                               width=max(20, (dc.SLIDE_W - x - 30) * scale),
                               font=(family, font_size,
                                     "bold" if bold else "normal"))


def _dc_present(self):
    deck = _dc_deck(self)
    if not deck or not deck.get("slides"):
        self.toast("Aucune diapositive à présenter.", "info")
        return
    self._dc_pull()
    win = tk.Toplevel(self.root)
    win.configure(bg="#000000")
    win.title("Diaporama — %s" % deck.get("title", "Deckcraft"))
    try:
        win.attributes("-fullscreen", True)
    except tk.TclError:
        win.geometry("1200x700")
    canvas = tk.Canvas(win, bg="#000000", highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)
    state = {"index": _dc_state_for(self)["slide"]}
    total = len(deck.get("slides") or [])

    def draw():
        canvas.delete("all")
        width = max(200, canvas.winfo_width())
        height = max(120, canvas.winfo_height())
        scale = min(width / dc.SLIDE_W, height / dc.SLIDE_H)
        ox = (width - dc.SLIDE_W * scale) / 2.0
        oy = (height - dc.SLIDE_H * scale) / 2.0
        footer = ((self.dossier.settings.get("company") or {}).get("name") or "")
        self._dc_draw_slide(canvas, deck, deck["slides"][state["index"]],
                            state["index"], total, footer, scale, ox, oy)
        canvas.create_text(width - 22, height - 16, anchor="se",
                           text="%d / %d · Échap pour quitter"
                                % (state["index"] + 1, total),
                           fill="#8A99A8", font=_f(8))

    def move(delta):
        state["index"] = max(0, min(total - 1, state["index"] + delta))
        draw()

    def quit_show(_event=None):
        win.destroy()

    for sequence in ("<Right>", "<Down>", "<space>", "<Next>"):
        win.bind(sequence, lambda e: move(1))
    for sequence in ("<Left>", "<Up>", "<Prior>"):
        win.bind(sequence, lambda e: move(-1))
    win.bind("<Escape>", quit_show)
    win.bind("<F5>", quit_show)
    canvas.bind("<Button-1>", lambda e: move(1))
    win.bind("<Configure>", lambda e: draw())
    win.focus_set()
    self.root.after(60, draw)
    return win


def _dc_export_pdf(self):
    deck = _dc_deck(self)
    if not deck:
        return
    self._dc_pull()
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter la présentation en PDF",
        defaultextension=".pdf", initialfile=(deck.get("title") or "presentation") + ".pdf",
        filetypes=[("PDF", "*.pdf")])
    if not path:
        return
    try:
        company = ((self.dossier.settings.get("company") or {}).get("name") or "")
        dc.export_pdf(deck, path, company)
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
        company = ((self.dossier.settings.get("company") or {}).get("name") or "")
        dc.export_pptx(deck, path, company)
        self.toast("Présentation exportée en .pptx.", "ok")
    except Exception as exc:
        messagebox.showerror("Export PowerPoint", str(exc), parent=self.root)


def deckcraft_shortcut_save(self):
    if self.screen == "deckcraft":
        self._dc_save(force=True)
        return "break"
    return None
