# -*- coding: utf-8 -*-
"""Interface du studio Document, greffée sur GestionPlusApp.

Le module reste séparé pour ne pas alourdir l'écran principal ; `install`
attache les méthodes à la classe au moment de l'import de `ui`.
"""
from __future__ import annotations

import copy
import datetime as dt
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import doc_design as dd
import model
import wordcraft as wc

UI = None
STYLE_TAG_NAMES = [key for key, _label in wc.STYLE_LABELS]
RUN_TAGS = {"bold", "italic", "bolditalic", "underline", "strike"}


def _f(size=9, bold=False, italic=False):
    return UI._font(size, bold, italic)


def _blend(a, b, t):
    return UI.blend(a, b, t)


def _doc_fonts(root):
    try:
        available = set(tkfont.families(root))
    except Exception:
        available = set()
    for candidate in ("Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"):
        if candidate in available:
            return candidate
    return "Arial"


def _safe_tag(value):
    return re.sub(r"[^A-Za-z0-9_]", "_", str(value))


def _short_date(value):
    text = str(value or "")[:10]
    try:
        return model.fr_date(text)
    except Exception:
        return text


def _elide(value, limit=40):
    value = str(value or "")
    return value if len(value) <= limit else value[:limit - 1] + "…"


def install(cls, module):
    global UI
    UI = module
    for name, value in list(globals().items()):
        if name.startswith("_wc_") or name in ("build_wordcraft", "open_wordcraft",
                                                "wordcraft_shortcut_save",
                                                "wordcraft_on_close"):
            setattr(cls, name, value)
    return cls


# ---------------------------------------------------------------------------
# état et ouverture
# ---------------------------------------------------------------------------
def open_wordcraft(self, doc_id=None):
    self.open_screen("wordcraft", {"doc_id": doc_id} if doc_id else {})


def _wc_init(self):
    if not hasattr(self, "_wc_state") or not isinstance(getattr(self, "_wc_state"), dict):
        self._wc_state = {
            "doc_id": None, "ribbon": "Accueil", "libtab": "documents",
            "search": "", "zoom": 1.0, "focus": False, "dirty": False,
            "saved_text": "Enregistré", "selected_template": "lettre",
            "assistant_tab": "document", "font": _doc_fonts(self.root), "size": 10.5,
            "show_fields": True, "last_preview": None,
            "library": None, "assistant": None,
        }
    state = self._wc_state
    state.setdefault("font", _doc_fonts(self.root))
    state.setdefault("size", 10.5)
    docs = wc.all_documents(self.dossier)
    if self.demo and not docs:
        docs = wc.sample_documents(self.dossier)
    wanted = (self.params or {}).get("doc_id") if self.screen == "wordcraft" else None
    if wanted and wc.get(self.dossier, wanted):
        state["doc_id"] = wanted
    elif not state.get("doc_id") or not wc.get(self.dossier, state.get("doc_id")):
        state["doc_id"] = docs[0].get("id") if docs else None
    return state


def _wc_doc(self):
    state = self._wc_state
    return wc.get(self.dossier, state.get("doc_id")) if state.get("doc_id") else None


def _wc_paper(self, doc):
    paper = doc.setdefault("paper", {})
    state = self._wc_state
    paper.setdefault("font", state.get("font") or _doc_fonts(self.root))
    paper.setdefault("font_size", state.get("size") or 10.5)
    paper.setdefault("margin", wc.DEFAULT_MARGIN)
    paper.setdefault("margin_mm", wc.DEFAULT_MARGIN_MM)
    paper.setdefault("header", "{{societe.nom}}")
    paper.setdefault("footer", "{{societe.nom}}  ·  {{societe.siret}}  ·  {{societe.cpville}}")
    paper.setdefault("show_header", True)
    paper.setdefault("show_footer", True)
    paper.setdefault("watermark_draft", False)
    return paper


def _wc_partner_names(self):
    values = ["Aucun"]
    self._wc_partner_map = {}
    for partner in sorted(self.dossier.partners, key=lambda p: str(p.get("name", "")).lower()):
        kind = "Client" if partner.get("kind") == "customer" else "Fournisseur"
        label = "%s — %s · %s" % (partner.get("name", ""), partner.get("id", ""), kind)
        values.append(label)
        self._wc_partner_map[label] = partner.get("id", "")
    return values


def _wc_contact_choices(self, partner_id):
    """Contacts du tiers, premier contact proposé par défaut."""
    partner = self.dossier.partner(partner_id) if partner_id else None
    contacts = model.partner_contacts(partner) if partner else []
    values = ["Premier contact" if contacts else "Aucun contact"]
    mapping = {"Premier contact": "", "Aucun contact": ""}
    for contact in contacts:
        label = model.contact_display(contact) or "Contact"
        if contact.get("function"):
            label += " · " + str(contact.get("function"))
        values.append(label)
        mapping[label] = str(contact.get("id") or "")
    return values, mapping


def _wc_document_names(self, partner_id=""):
    values = ["Aucune"]
    self._wc_document_map = {}
    docs = [d for d in self.dossier.documents
            if not partner_id or d.get("partner_id") == partner_id]
    docs.sort(key=lambda d: str(d.get("date") or ""), reverse=True)
    for doc in docs[:120]:
        label = "%s %s — %s" % (model.doc_type_label(int(doc.get("type") or 0)),
                                  doc.get("number") or "brouillon",
                                  doc.get("partner_name") or "")
        values.append(label)
        self._wc_document_map[label] = doc.get("id", "")
    return values


# ---------------------------------------------------------------------------
# écran principal
# ---------------------------------------------------------------------------
def build_wordcraft(self):
    state = _wc_init(self)
    doc = _wc_doc(self)
    outer = tk.Frame(self.content, bg=UI.BG)
    outer.pack(fill="both", expand=True)
    UI.accent_bar(outer, 3)
    head = tk.Frame(outer, bg=UI.BG)
    head.pack(fill="x", padx=14, pady=(6, 3))
    left = tk.Frame(head, bg=UI.BG)
    left.pack(side="left")
    tk.Label(left, text="Document", bg=UI.BG, fg=UI.TEXT,
             font=_f(17, True)).pack(anchor="w")
    tk.Label(left, text=("Studio de documents, modèles, contrats, relances et courriers — "
                         "publipostage et export .docx / PDF"),
             bg=UI.BG, fg=UI.MUTED, font=_f(8)).pack(anchor="w")
    right = tk.Frame(head, bg=UI.BG)
    right.pack(side="right", pady=3)
    UI.badge(right, "A4", UI.GREEN, size=8).pack(side="left", padx=4)
    ttk.Button(right, text="Ouvrir", style="Ghost.TButton",
               command=self._wc_open_from_computer).pack(side="left", padx=3)
    ttk.Button(right, text="Panneaux", style="Ghost.TButton",
               command=self._wc_panels_menu).pack(side="left", padx=3)
    ttk.Button(right, text="Aperçu", style="Ghost.TButton",
               command=self._wc_preview).pack(side="left", padx=3)
    ttk.Button(right, text="Nouveau", style="Accent.TButton",
               command=self._wc_new_dialog).pack(side="left", padx=(5, 0))

    body = tk.Frame(outer, bg=UI.BG)
    body.pack(fill="both", expand=True, padx=14, pady=(0, 6))
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(1, weight=1, minsize=420)
    library = UI.card(body)
    library.grid(row=0, column=0, sticky="nsw", padx=(0, 7))
    library.configure(width=250)
    library.grid_propagate(False)
    editor = UI.card(body)
    editor.grid(row=0, column=1, sticky="nsew")
    assistant = UI.card(body)
    assistant.grid(row=0, column=2, sticky="nse", padx=(7, 0))
    assistant.configure(width=262)
    assistant.grid_propagate(False)
    self.wc_library = library
    self.wc_editor_card = editor
    self.wc_assistant = assistant
    self.wc_body = body
    _wc_build_library(self, library)
    _wc_build_editor(self, editor, doc)
    _wc_build_assistant(self, assistant, doc)
    body.bind("<Configure>", lambda e: _wc_apply_layout(self, e.width), add="+")
    self.root.after(60, lambda: _wc_apply_layout(self))


def _wc_panels_menu(self):
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    state = self._wc_state
    menu.add_checkbutton(label="Bibliothèque", command=lambda: _wc_toggle_panel(self, "library"),
                         variable=tk.BooleanVar(value=state.get("library") is not False))
    menu.add_checkbutton(label="Assistant du document", command=lambda: _wc_toggle_panel(self, "assistant"),
                         variable=tk.BooleanVar(value=state.get("assistant") is not False))
    menu.add_separator()
    menu.add_command(label="Mode plein écran (F11)",
                     command=lambda: self._wc_toggle_focus())
    try:
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
    finally:
        menu.grab_release()


def _wc_toggle_panel(self, name):
    state = self._wc_state
    current = state.get(name)
    if current is None:
        current = True
    state[name] = not current
    _wc_apply_layout(self)


def _wc_apply_layout(self, width=None):
    """Adapte les panneaux à la largeur : rien n'est coupé sur petit écran."""
    body = getattr(self, "wc_body", None)
    library = getattr(self, "wc_library", None)
    assistant = getattr(self, "wc_assistant", None)
    if body is None or library is None or assistant is None:
        return
    try:
        if not body.winfo_exists() or not library.winfo_exists():
            return
        if width is None:
            width = body.winfo_width()
    except tk.TclError:
        return
    state = self._wc_state
    try:
        if state.get("focus"):
            library.grid_remove()
            assistant.grid_remove()
            return
        show_lib = state.get("library")
        if show_lib is None:
            show_lib = width >= 900
        show_assistant = state.get("assistant")
        if show_assistant is None:
            show_assistant = width >= 1080
        if show_lib and not library.winfo_ismapped():
            library.grid()
        elif not show_lib:
            library.grid_remove()
        if show_assistant and not assistant.winfo_ismapped():
            assistant.grid()
        elif not show_assistant:
            assistant.grid_remove()
    except tk.TclError:
        return


# ---------------------------------------------------------------------------
# bibliothèque
# ---------------------------------------------------------------------------
def _wc_build_library(self, card):
    clear = UI.clear
    clear(card)
    state = self._wc_state
    top = tk.Frame(card, bg=UI.CARD)
    top.pack(fill="x", padx=11, pady=(10, 4))
    tk.Label(top, text="Bibliothèque", bg=UI.CARD, fg=UI.TEXT,
             font=_f(11, True)).pack(side="left")
    count = len([d for d in wc.all_documents(self.dossier) if d.get("status") != "Archivé"])
    UI.badge(top, str(count), UI.BLUE, size=7).pack(side="right")
    search = tk.Frame(card, bg=UI.CARD)
    search.pack(fill="x", padx=10, pady=(2, 5))
    self.wc_search_var = tk.StringVar(value=state.get("search", ""))
    entry = ttk.Entry(search, textvariable=self.wc_search_var, font=_f(8))
    entry.pack(fill="x")
    self.wc_search_entry = entry
    self.wc_search_var.trace_add("write", lambda *_: self._wc_refresh_library())
    tabs = tk.Frame(card, bg=UI.CARD)
    tabs.pack(fill="x", padx=9, pady=(0, 4))
    self.wc_lib_tabs = {}
    for key, label in (("documents", "Documents"), ("templates", "Modèles"),
                       ("tenders", "Appels d'offres"), ("archived", "Archivés")):
        active = state.get("libtab") == key
        b = tk.Label(tabs, text=label, bg=UI.ORANGE_SOFT if active else UI.CARD,
                     fg=UI.ORANGE_DARK if active else UI.MUTED,
                     font=_f(8, active), padx=7, pady=3, cursor="hand2")
        b.pack(side="left", padx=(0, 2))
        b.bind("<Button-1>", lambda e, k=key: self._wc_set_libtab(k))
        self.wc_lib_tabs[key] = b
    self.wc_list_holder = UI.ScrollFrame(card, bg=UI.CARD, pad=0)
    self.wc_list_holder.pack(fill="both", expand=True, padx=3, pady=(0, 3))
    self.wc_doc_rows = []
    _wc_refresh_library(self)
    bottom = tk.Frame(card, bg=UI.CARD)
    bottom.pack(fill="x", padx=9, pady=(2, 9))
    ttk.Button(bottom, text="Nouveau", style="Accent.TButton",
               command=self._wc_new_dialog).pack(side="left", fill="x", expand=True, padx=(0, 3))
    ttk.Button(bottom, text="Ouvrir", style="Ghost.TButton",
               command=self._wc_open_from_computer).pack(side="left")


def _wc_set_libtab(self, key):
    self._wc_state["libtab"] = key
    for name, widget in (getattr(self, "wc_lib_tabs", {}) or {}).items():
        active = name == key
        widget.configure(bg=UI.ORANGE_SOFT if active else UI.CARD,
                         fg=UI.ORANGE_DARK if active else UI.MUTED,
                         font=_f(8, active))
    _wc_refresh_library(self)


def _wc_filtered_docs(self):
    state = self._wc_state
    query = (state.get("search") or "").strip().lower()
    tab = state.get("libtab") or "documents"
    docs = wc.all_documents(self.dossier)
    if tab == "archived":
        docs = [d for d in docs if d.get("status") == "Archivé"]
    else:
        docs = [d for d in docs if d.get("status") != "Archivé"]
        if tab == "templates":
            docs = [d for d in docs if d.get("kind") == "modele"]
    if query:
        def match(doc):
            partner = self.dossier.partner(doc.get("partner_id")) or {}
            haystack = " ".join(str(x or "") for x in (
                doc.get("title"), wc.KIND_LABELS.get(doc.get("kind"), ""),
                partner.get("name"), doc.get("status"), wc.plain_text(doc)))
            return query in haystack.lower()
        docs = [d for d in docs if match(d)]
    return docs


def _wc_refresh_library(self):
    holder = getattr(self, "wc_list_holder", None)
    if holder is None:
        return
    clear = UI.clear
    clear(holder.body)
    self.wc_doc_rows = []
    current = self._wc_state.get("doc_id")
    docs = _wc_filtered_docs(self)
    state = self._wc_state
    if state.get("libtab") == "tenders":
        _wc_tender_library(self)
        return
    if state.get("libtab") == "templates":
        builtins = [t for t in wc.TEMPLATES if t["kind"] == "modele"] + [
            t for t in wc.TEMPLATES if t["kind"] != "modele"]
        for template in builtins:
            row = tk.Frame(holder.body, bg=UI.CARD, cursor="hand2")
            row.pack(fill="x", padx=3, pady=1)
            icon = tk.Canvas(row, width=23, height=30, bg=UI.CARD, highlightthickness=0)
            icon.pack(side="left", padx=(2, 3))
            UI.draw_icon(icon, "pencil", 11, 15, 13, UI.ORANGE_DARK)
            box = tk.Frame(row, bg=UI.CARD)
            box.pack(side="left", fill="x", expand=True, pady=3)
            tk.Label(box, text=wc._text(template["name"]), bg=UI.CARD, fg=UI.TEXT,
                     font=_f(8, True), anchor="w").pack(anchor="w")
            tk.Label(box, text="%s · %s" % (template["category"], template["description"]),
                     bg=UI.CARD, fg=UI.MUTED, font=_f(7), anchor="w",
                     wraplength=170, justify="left").pack(anchor="w")
            for widget in (row, box, *box.winfo_children()):
                widget.bind("<Button-1>", lambda e, tid=template["id"]: self._wc_new_dialog(tid))
            self.wc_doc_rows.append(row)
        if not builtins and not docs:
            _wc_library_empty(self, "Aucun modèle.")
    if not docs and state.get("libtab") != "templates":
        _wc_library_empty(self, ("Aucun document archivé." if state.get("libtab") == "archived"
                                 else "Aucun document.\nCréez le premier depuis un modèle."))
        return
    for doc in docs:
        active = doc.get("id") == current
        bg = UI.ORANGE_SOFT if active else UI.CARD
        row = tk.Frame(holder.body, bg=bg, cursor="hand2",
                       highlightbackground=UI.BORDER, highlightthickness=1)
        row.pack(fill="x", padx=2, pady=1)
        icon = tk.Canvas(row, width=23, height=38, bg=bg, highlightthickness=0)
        icon.pack(side="left", padx=(2, 2))
        UI.draw_icon(icon, "pencil", 11, 19, 13,
                     UI.ORANGE_DARK if active else "#5C7187")
        box = tk.Frame(row, bg=bg)
        box.pack(side="left", fill="x", expand=True, pady=3)
        tk.Label(box, text=_elide(doc.get("title", "Document"), 34), bg=bg,
                 fg=UI.ORANGE_DARK if active else UI.TEXT, font=_f(8, True),
                 anchor="w").pack(anchor="w")
        partner = self.dossier.partner(doc.get("partner_id")) or {}
        meta = "%s · %s" % (wc.KIND_LABELS.get(doc.get("kind"), "Document"),
                            _short_date(doc.get("updated")))
        if partner.get("name"):
            meta += " · " + _elide(partner.get("name"), 15)
        tk.Label(box, text=meta, bg=bg, fg=UI.MUTED, font=_f(7),
                 anchor="w").pack(anchor="w")
        dot = tk.Canvas(row, width=11, height=38, bg=bg, highlightthickness=0)
        dot.pack(side="right", padx=(0, 5))
        colour = (UI.GREEN if doc.get("status") == "Finalisé" else
                  (UI.MUTED if doc.get("status") == "Archivé" else UI.ORANGE))
        dot.create_oval(3, 17, 8, 22, fill=colour, outline="")
        for widget in (row, box, *box.winfo_children(), icon, dot):
            widget.bind("<Button-1>", lambda e, did=doc.get("id"): self._wc_open_doc(did))
            widget.bind("<Button-3>", lambda e, did=doc.get("id"): self._wc_context_menu(e, did))
        self.wc_doc_rows.append(row)


def _wc_library_empty(self, text):
    box = tk.Frame(self.wc_list_holder.body, bg=UI.CARD)
    box.pack(fill="both", expand=True, padx=14, pady=24)
    tk.Label(box, text="Aucun document", bg=UI.CARD, fg=UI.TEXT,
             font=_f(9, True)).pack(anchor="w")
    tk.Label(box, text=text, bg=UI.CARD, fg=UI.MUTED, font=_f(8),
             wraplength=190, justify="left").pack(anchor="w", pady=(3, 8))
    ttk.Button(box, text="Créer depuis un modèle", style="Ghost.TButton",
               command=self._wc_new_dialog).pack(anchor="w")


def _wc_context_menu(self, event, doc_id):
    doc = wc.get(self.dossier, doc_id)
    if not doc:
        return
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    menu.add_command(label="Ouvrir", command=lambda: self._wc_open_doc(doc_id))
    menu.add_command(label="Dupliquer", command=lambda: self._wc_duplicate(doc_id))
    menu.add_separator()
    menu.add_command(label="Exporter en PDF…", command=lambda: self._wc_export_pdf(doc))
    menu.add_command(label="Exporter en Word (.docx)…", command=lambda: self._wc_export_docx(doc))
    menu.add_separator()
    menu.add_command(label="Archiver", command=lambda: self._wc_archive(doc_id))
    menu.add_command(label="Supprimer…", command=lambda: self._wc_delete(doc_id))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


def _wc_open_doc(self, doc_id):
    if not wc.get(self.dossier, doc_id):
        return
    _wc_init(self)
    self._wc_autosave()
    self._wc_state["doc_id"] = doc_id
    self._wc_state["dirty"] = False
    if self.screen != "wordcraft":
        self.open_screen("wordcraft", {"doc_id": doc_id})
        return
    self.params = {"doc_id": doc_id}
    self._render_content()


# ---------------------------------------------------------------------------
# éditeur
# ---------------------------------------------------------------------------
def _wc_build_editor(self, card, doc):
    clear = UI.clear
    clear(card)
    state = self._wc_state
    ribbon = tk.Frame(card, bg=UI.CARD)
    ribbon.pack(fill="x")
    self.wc_ribbon = ribbon
    tabs_row = UI.ScrollRow(ribbon, bg=UI.CARD, height=34)
    tabs_row.pack(fill="x", padx=5, pady=(3, 0))
    self.wc_ribbon_tabs = tabs_row.body
    body = UI.ScrollRow(ribbon, bg=UI.CARD, height=90)
    body.pack(fill="x", padx=5, pady=(0, 3))
    self.wc_ribbon_holder = body
    self.wc_ribbon_body = body.body
    _wc_ribbon_tabs(self)
    _wc_ribbon_body(self)
    bar = tk.Frame(card, bg=UI.CARD_ALT)
    bar.pack(fill="x", padx=8, pady=(0, 3))
    self.wc_title_var = tk.StringVar(value=doc.get("title", "Nouveau document") if doc else "")
    title_entry = tk.Entry(bar, textvariable=self.wc_title_var, bg=UI.CARD_ALT,
                           fg=UI.TEXT, relief="flat", font=_f(13, True),
                           insertbackground=UI.TEXT)
    title_entry.pack(side="left", fill="x", expand=True, padx=(5, 6), pady=5)
    self.wc_title_entry = title_entry
    self.wc_title_var.trace_add("write", lambda *_: _wc_title_changed(self))
    self.wc_status_badge = tk.Label(bar, text="", bg=UI.CARD_ALT, fg=UI.MUTED,
                                    font=_f(8, True), padx=6)
    self.wc_status_badge.pack(side="right", padx=3)
    self.wc_saved_label = tk.Label(bar, text="", bg=UI.CARD_ALT, fg=UI.MUTED,
                                   font=_f(7), padx=6)
    self.wc_saved_label.pack(side="right")
    # Le pied est réservé avant la page : sur une petite fenêtre, les gestes
    # d'enregistrement ne sont jamais repoussés hors de l'écran.
    footer_host = tk.Frame(card, bg=UI.CARD)
    footer_host.pack(fill="x", side="bottom")
    self.wc_footer_host = footer_host
    if not doc:
        _wc_empty_editor(self, card)
        return
    _wc_paper(self, doc)
    page_wrap = tk.Frame(card, bg="#E8ECF1")
    page_wrap.pack(fill="both", expand=True, padx=7, pady=(2, 4))
    sheet_shadow = tk.Frame(page_wrap, bg="#D2DAE4")
    sheet_shadow.pack(fill="both", expand=True, padx=13, pady=7)
    sheet = tk.Frame(sheet_shadow, bg=UI.WHITE)
    sheet.pack(fill="both", expand=True, padx=(0, 3), pady=(0, 3))
    self.wc_sheet = sheet
    paper = doc.get("paper") or {}
    accent = doc.get("accent") or "#14263D"
    band = str(paper.get("header_style") or "band") == "band"
    head_bg = accent if band else UI.WHITE
    head_fg = UI.WHITE if band else "#6F7F91"
    title_fg = "#E8EEF5" if band else "#40536A"
    head = tk.Frame(sheet, bg=head_bg)
    head.pack(fill="x", padx=(10 if band else 34),
              pady=(6 if band else 12, 3))
    logo_path = str(paper.get("logo_path")
                    or ((self.dossier.settings or {}).get("company") or {}).get(
                        "logo_path") or "")
    if band and paper.get("show_logo", True) and logo_path and os.path.isfile(logo_path):
        try:
            image = tk.PhotoImage(file=logo_path)
            factor = max(1, int(image.height() / 28)) if image.height() > 28 else 1
            if factor > 1:
                image = image.subsample(factor, factor)
            self._wc_brand_logo = image
            tk.Label(head, image=image, bg=head_bg).pack(side="left", padx=(6, 10))
        except Exception:
            pass
    self.wc_page_header_left = tk.Label(head, text="", bg=head_bg, fg=head_fg,
                                        font=_f(8 if band else 7, band), anchor="w")
    self.wc_page_header_left.pack(side="left", fill="x", expand=True)
    self.wc_page_header_right = tk.Label(head, text="", bg=head_bg, fg=title_fg,
                                         font=_f(7, True), anchor="e")
    self.wc_page_header_right.pack(side="right")
    tk.Frame(sheet, bg=(accent if band else "#DCE3EB"), height=1).pack(
        fill="x", padx=(0 if band else 34), pady=(1, 1))
    text_wrap = tk.Frame(sheet, bg=UI.WHITE)
    text_wrap.pack(fill="both", expand=True, padx=12, pady=(1, 2))
    scroll = ttk.Scrollbar(text_wrap, orient="vertical")
    scroll.pack(side="right", fill="y")
    self.wc_text = tk.Text(text_wrap, wrap="word", undo=True, maxundo=200,
                           bg=UI.WHITE, fg=UI.TEXT, relief="flat", bd=0,
                           padx=22, pady=4, insertwidth=1,
                           selectbackground="#CFE0F7", selectforeground=UI.TEXT,
                           font=(state.get("font"), 10), spacing1=1, spacing3=2,
                           yscrollcommand=scroll.set)
    self.wc_text.pack(side="left", fill="both", expand=True)
    scroll.configure(command=self.wc_text.yview)
    self.wc_text.bind("<<Modified>>", lambda e: _wc_modified(self))
    self.wc_text.bind("<Control-b>", lambda e: _wc_toggle_run(self, "bold"))
    self.wc_text.bind("<Control-i>", lambda e: _wc_toggle_run(self, "italic"))
    self.wc_text.bind("<Control-u>", lambda e: _wc_toggle_run(self, "underline"))
    self.wc_text.bind("<Control-s>", lambda e: self._wc_save())
    self.wc_text.bind("<Control-p>", lambda e: self._wc_preview())
    self.wc_text.bind("<Control-Return>", lambda e: _wc_insert_pagebreak(self))
    self.wc_text.bind("<Return>", lambda e: _wc_return(self, e))
    self.wc_text.bind("<Tab>", lambda e: _wc_tab(self, e))
    self.wc_text.bind("<ButtonRelease-1>", lambda e: _wc_sync_toolbar(self))
    self.wc_text.bind("<KeyRelease>", lambda e: _wc_update_stats(self))
    self.wc_text.bind("<Escape>", lambda e: "break")
    self.wc_text.bind("<F5>", lambda e: "break")
    self.wc_text.tag_configure("field", foreground="#2F6FED", background="#EAF1FF")
    self._wc_loading = True
    _wc_configure_tags(self, doc)
    _wc_load_editor(self, doc)
    self._wc_loading = False
    self.wc_text.edit_modified(False)
    foot = tk.Frame(sheet, bg=UI.WHITE)
    foot.pack(fill="x", padx=34, pady=(2, 8))
    self.wc_page_footer = tk.Label(foot, text="", bg=UI.WHITE, fg="#8A99A8",
                                   font=_f(6), anchor="w")
    self.wc_page_footer.pack(side="left", fill="x", expand=True)
    self.wc_page_number = tk.Label(foot, text="Page 1", bg=UI.WHITE, fg="#8A99A8",
                                   font=_f(6), anchor="e")
    self.wc_page_number.pack(side="right")
    status = tk.Frame(footer_host, bg=UI.CARD)
    status.pack(fill="x", padx=10, pady=(0, 3))
    self.wc_stats_label = tk.Label(status, text="", bg=UI.CARD, fg=UI.MUTED,
                                   font=_f(7))
    self.wc_stats_label.pack(side="left")
    self.wc_zoom_label = tk.Label(status, text="100 %", bg=UI.CARD, fg=UI.MUTED,
                                  font=_f(7, True))
    self.wc_zoom_label.pack(side="right", padx=4)
    for label, delta in (("+", 0.1), ("−", -0.1)):
        ttk.Button(status, text=label, style="Ghost.TButton", width=2,
                   command=lambda d=delta: self._wc_zoom(d)).pack(side="right", padx=1)
    tk.Label(status, text="A4", bg=UI.CARD, fg=UI.MUTED, font=_f(7, True)).pack(
        side="right", padx=5)
    # Barre d'actions fixe : les gestes d'enregistrement restent visibles même
    # quand la fenêtre est petite ou que le document défile.
    actions = tk.Frame(footer_host, bg=UI.CARD)
    actions.pack(fill="x", padx=8, pady=(0, 5))
    row1 = tk.Frame(actions, bg=UI.CARD)
    row1.pack(fill="x")
    row2 = tk.Frame(actions, bg=UI.CARD)
    row2.pack(fill="x")
    ttk.Button(row1, text="Enregistrer", style="Accent.TButton",
               command=lambda: self._wc_save()).pack(side="right", padx=3, pady=1)
    ttk.Button(row1, text="Enregistrer et nouveau", style="Ghost.TButton",
               command=self._wc_save_and_new).pack(side="right", padx=3, pady=1)
    ttk.Button(row2, text="Enregistrer et fermer", style="Ghost.TButton",
               command=self._wc_save_and_close).pack(side="right", padx=3, pady=1)
    ttk.Button(row2, text="Annuler les modifications", style="Ghost.TButton",
               command=self._wc_cancel_edits).pack(side="right", padx=3, pady=1)
    _wc_update_page_head(self, doc)
    _wc_update_stats(self)
    _wc_update_save_label(self)
    self.wc_text.focus_set()


def _wc_empty_editor(self, card):
    box = tk.Frame(card, bg=UI.CARD)
    box.pack(fill="both", expand=True, padx=30, pady=40)
    canvas = tk.Canvas(box, width=54, height=54, bg=UI.CARD, highlightthickness=0)
    canvas.pack(anchor="w")
    UI.draw_icon(canvas, "pencil", 27, 27, 32, UI.ORANGE)
    tk.Label(box, text="Votre studio de documents", bg=UI.CARD, fg=UI.TEXT,
             font=_f(16, True)).pack(anchor="w", pady=(8, 2))
    tk.Label(box, text=("Créez une lettre, un contrat, une relance ou partez d'un modèle. "
                        "Les champs de fusion reprennent vos clients, vos pièces et votre société."),
             bg=UI.CARD, fg=UI.MUTED, font=_f(9), wraplength=420,
             justify="left").pack(anchor="w", pady=(0, 14))
    ttk.Button(box, text="Nouveau document", style="Accent.TButton",
               command=self._wc_new_dialog).pack(anchor="w")
    ttk.Button(box, text="Importer un .docx", style="Ghost.TButton",
               command=self._wc_import_docx).pack(anchor="w", pady=6)
    tk.Label(box, text="Le module Document s'inspire de l'ergonomie de WordCraft "
                       "(projet libre MIT / Apache-2.0) ; cette intégration est une "
                       "réimplémentation indépendante dans Gestion Plus.",
             bg=UI.CARD, fg="#93A2B2", font=_f(7), wraplength=430,
             justify="left").pack(anchor="w", pady=(22, 0))


def _wc_ribbon_tabs(self):
    clear = UI.clear
    clear(self.wc_ribbon_tabs)
    state = self._wc_state
    for label in ("Fichier", "Accueil", "Insertion", "Dessin", "Mise en page",
                  "Références", "Publipostage", "Révision", "Affichage",
                  "Développeur"):
        active = state.get("ribbon") == label
        holder = tk.Frame(self.wc_ribbon_tabs, bg=UI.CARD)
        holder.pack(side="left", padx=(0, 1))
        lbl = tk.Label(holder, text=label, bg=UI.CARD,
                       fg=UI.ORANGE_DARK if active else "#5D6E80",
                       font=_f(8, active), padx=7, pady=3, cursor="hand2")
        lbl.pack()
        if active:
            tk.Frame(holder, bg=UI.ORANGE, height=2).pack(fill="x")
        lbl.bind("<Button-1>", lambda e, name=label: self._wc_set_ribbon(name))


def _wc_set_ribbon(self, name):
    self._wc_state["ribbon"] = name
    _wc_ribbon_tabs(self)
    _wc_ribbon_body(self)


def _wc_button(self, parent, text, command, width=None, bold=False, tip=None, style=None):
    b = tk.Button(parent, text=text, command=command, bg=UI.CARD, fg=UI.TEXT,
                  activebackground=UI.BLUE_SOFT, activeforeground=UI.TEXT,
                  relief="flat", bd=0, padx=4, pady=2,
                  font=_f(8, bold), cursor="hand2", width=width)
    b.pack(side="left", padx=1)
    if tip:
        try:
            UI.tooltip(b, tip)
        except Exception:
            pass
    return b


def _wc_group(self, parent, label, builder):
    group = tk.Frame(parent, bg=UI.CARD)
    group.pack(side="left", fill="y", padx=(0, 5))
    row = tk.Frame(group, bg=UI.CARD)
    row.pack(side="top", anchor="w")
    builder(row)
    tk.Label(group, text=label, bg=UI.CARD, fg="#93A2B2", font=_f(6)).pack(
        side="bottom", anchor="w")
    sep = tk.Frame(parent, bg=UI.BORDER, width=1)
    sep.pack(side="left", fill="y", padx=(0, 5), pady=3)


def _wc_ribbon_body(self):
    clear = UI.clear
    clear(self.wc_ribbon_body)
    body = self.wc_ribbon_body
    name = self._wc_state.get("ribbon") or "Accueil"
    doc = _wc_doc(self)
    if not _wc_doc(self):
        _wc_group(self, body, "Fichier", lambda row: (
            _wc_button(self, row, "Nouveau", self._wc_new_dialog, bold=True),
            _wc_button(self, row, "Importer .docx", self._wc_import_docx)))
        return
    self.wc_style_var = getattr(self, "wc_style_var", tk.StringVar(value="Normal"))
    if name == "Fichier":
        _wc_group(self, body, "Document", lambda row: (
            _wc_button(self, row, "Ouvrir un document…", self._wc_open_from_computer,
                       bold=True),
            _wc_button(self, row, "Enregistrer", lambda: self._wc_save(), bold=True),
            _wc_button(self, row, "Aperçu", self._wc_preview),
            _wc_button(self, row, "Fermer", self._wc_close_document)))
        _wc_group(self, body, "Exporter", lambda row: (
            _wc_button(self, row, "Word (.docx)", lambda: self._wc_export_docx(doc)),
            _wc_button(self, row, "PDF", lambda: self._wc_export_pdf(doc)),
            _wc_button(self, row, "HTML", lambda: self._wc_export_other(doc, "html")),
            _wc_button(self, row, "Texte", lambda: self._wc_export_other(doc, "txt"))))
        _wc_group(self, body, "Modèles et versions", lambda row: (
            _wc_button(self, row, "Modèles…", self._wc_new_dialog),
            _wc_button(self, row, "Charte…", self._wc_brand_dialog),
            _wc_button(self, row, "Dossier d'appel d'offres…", self._wc_tender_kit_dialog),
            _wc_button(self, row, "Dupliquer", lambda: self._wc_duplicate(doc.get("id"))),
            _wc_button(self, row, "Enregistrer comme modèle", self._wc_save_as_model),
            _wc_button(self, row, "Nouvelle version", lambda: self._wc_version(doc))))
        found = _wc_wordcraft_executable()
        _wc_group(self, body, "WordCraft", lambda row: (
            _wc_button(self, row, "Ouvrir dans WordCraft" if found else "WordCraft non installé",
                       (lambda: self._wc_open_external(doc)) if found else (lambda: None),
                       bold=bool(found))))
        return
    if name == "Accueil":
        _wc_group(self, body, "Presse-papiers", lambda row: (
            _wc_button(self, row, "Coller", lambda: _wc_clipboard(self, "paste"),
                       bold=True, tip="Coller (Ctrl+V)"),
            _wc_button(self, row, "Couper", lambda: _wc_clipboard(self, "cut"),
                       tip="Couper (Ctrl+X)"),
            _wc_button(self, row, "Copier", lambda: _wc_clipboard(self, "copy"),
                       tip="Copier (Ctrl+C)")))

        def styles(row):
            combo = ttk.Combobox(row, textvariable=self.wc_style_var,
                                 values=[label for _key, label in wc.STYLE_LABELS],
                                 state="readonly", width=9, font=_f(8))
            combo.pack(side="left", padx=2)
            combo.bind("<<ComboboxSelected>>",
                       lambda e: _wc_apply_style(self, wc.STYLE_FROM_LABEL.get(
                           self.wc_style_var.get(), "body")))
            self.wc_style_combo = combo
        _wc_group(self, body, "Styles", styles)

        def fonts(row):
            self.wc_font_var = tk.StringVar(value=self._wc_state.get("font"))
            combo = ttk.Combobox(row, textvariable=self.wc_font_var,
                                 values=wc.FONT_CHOICES, state="readonly",
                                 width=11, font=_f(8))
            combo.pack(side="left", padx=2)
            combo.bind("<<ComboboxSelected>>", lambda e: _wc_apply_font(self))
            self.wc_font_combo = combo
            self.wc_size_var = tk.StringVar(value=str(int(self._wc_state.get("size", 10))))
            size = ttk.Combobox(row, textvariable=self.wc_size_var, values=wc.SIZE_CHOICES,
                                state="readonly", width=2, font=_f(8))
            size.pack(side="left", padx=2)
            size.bind("<<ComboboxSelected>>", lambda e: _wc_apply_size(self))
            _wc_button(self, row, "A+", lambda: self._wc_zoom(0.1), width=2,
                       tip="Agrandir l'affichage")
            _wc_button(self, row, "A−", lambda: self._wc_zoom(-0.1), width=2,
                       tip="Réduire l'affichage")
        _wc_group(self, body, "Police", fonts)

        def fmt(row):
            _wc_button(self, row, "B", lambda: _wc_toggle_run(self, "bold"), width=2, bold=True,
                       tip="Gras (Ctrl+B)")
            _wc_button(self, row, "I", lambda: _wc_toggle_run(self, "italic"), width=2,
                       tip="Italique (Ctrl+I)")
            _wc_button(self, row, "U", lambda: _wc_toggle_run(self, "underline"), width=2,
                       tip="Souligné (Ctrl+U)")
            _wc_button(self, row, "S", lambda: _wc_toggle_run(self, "strike"), width=2,
                       tip="Barré")
            _wc_button(self, row, "x²", lambda: _wc_toggle_script(self, "sup"), width=2,
                       tip="Exposant")
            _wc_button(self, row, "x₂", lambda: _wc_toggle_script(self, "sub"), width=2,
                       tip="Indice")
            _wc_button(self, row, "A", lambda: _wc_pick_colour(self), width=2,
                       tip="Couleur du texte")
            _wc_button(self, row, "▮", lambda: _wc_highlight(self), width=2,
                       tip="Surligner")
        _wc_group(self, body, "Mise en forme", fmt)

        def aligns(row):
            for symbol, align, tip in (("G", "left", "Aligner à gauche"),
                                       ("C", "center", "Centrer"),
                                       ("D", "right", "Aligner à droite"),
                                       ("J", "justify", "Justifier")):
                _wc_button(self, row, symbol, lambda a=align: _wc_apply_align(self, a),
                           width=2, tip=tip)
            _wc_button(self, row, "•", lambda: _wc_apply_style(self, "bullet"), width=2,
                       tip="Liste à puces")
            _wc_button(self, row, "1.", lambda: _wc_apply_style(self, "numbered"), width=2,
                       tip="Liste numérotée")
            _wc_button(self, row, "≡", lambda: _wc_line_spacing(self), width=2,
                       tip="Interligne")
            _wc_button(self, row, "→", lambda: _wc_indent(self), width=2,
                       tip="Retrait de paragraphe")
        _wc_group(self, body, "Paragraphe", aligns)

        _wc_group(self, body, "Modification", lambda row: (
            _wc_button(self, row, "Rechercher…", lambda: _wc_find_replace(self, False),
                       tip="Rechercher dans le document"),
            _wc_button(self, row, "Remplacer…", lambda: _wc_find_replace(self, True),
                       tip="Rechercher et remplacer"),
            _wc_button(self, row, "Tout sélectionner", lambda: _wc_select_all(self),
                       tip="Sélectionner tout le texte (Ctrl+A)")))
        _wc_group(self, body, "Éditeur", lambda row: (
            _wc_button(self, row, "Vérifier les champs…", self._wc_check_fields),
            _wc_button(self, row, "Statistiques…", lambda: self._wc_show_stats(doc))))
        return
    if name == "Insertion":
        _wc_group(self, body, "Champs", lambda row: (
            _wc_button(self, row, "Insérer un champ…", self._wc_insert_field, bold=True),
            _wc_button(self, row, "Date", lambda: self._wc_insert_text(
                model.fr_date(model.today()))),
            _wc_button(self, row, "Signature", self._wc_insert_signature)))
        _wc_group(self, body, "Listes", lambda row: (
            _wc_button(self, row, "• Puce", lambda: _wc_apply_style(self, "bullet"),
                       tip="Liste à puces"),
            _wc_button(self, row, "1. Liste", lambda: _wc_apply_style(self, "numbered"),
                       tip="Liste numérotée")))
        _wc_group(self, body, "Structure", lambda row: (
            _wc_button(self, row, "Saut de page", lambda: _wc_insert_pagebreak(self)),
            _wc_button(self, row, "Sommaire", lambda: _wc_insert_toc(self)),
            _wc_button(self, row, "Trait", lambda: self._wc_insert_text("─" * 54)),
            _wc_button(self, row, "Espace réservé", lambda: self._wc_insert_text("[À compléter]"))))
        _wc_group(self, body, "Fichier", lambda row: (
            _wc_button(self, row, "Ouvrir un document…", self._wc_open_from_computer),
            _wc_button(self, row, "Importer .docx", self._wc_import_docx),
            _wc_button(self, row, "Image (logo)", self._wc_insert_logo_placeholder)))
        return
    if name == "Dessin":
        _wc_group(self, body, "Accent", lambda row: (
            _wc_button(self, row, "Couleur d'accent…", self._wc_brand_dialog),
            _wc_button(self, row, "Surligner", lambda: _wc_highlight(self)),
            _wc_button(self, row, "Couleur du texte", lambda: _wc_pick_colour(self))))
        _wc_group(self, body, "Filigrane", lambda row: (
            _wc_button(self, row, "Brouillon",
                       lambda: _wc_toggle_watermark(self),
                       bold=bool(_wc_paper(self, doc).get("watermark_draft"))),
            _wc_button(self, row, "Trait", lambda: self._wc_insert_text("─" * 54))))
        return
    if name == "Références":
        _wc_group(self, body, "Contenu", lambda row: (
            _wc_button(self, row, "Date du jour", lambda: self._wc_insert_text(
                model.fr_date(model.today()))),
            _wc_button(self, row, "Sommaire", lambda: _wc_insert_toc(self)),
            _wc_button(self, row, "Signature", self._wc_insert_signature)))
        _wc_group(self, body, "Champs", lambda row: (
            _wc_button(self, row, "Insérer un champ…", self._wc_insert_field),
            _wc_button(self, row, "Fusionner les champs", self._wc_merge_fields)))
        _wc_group(self, body, "Document lié", lambda row: (
            _wc_button(self, row, "Choisir la pièce…", self._wc_choose_document),
            _wc_button(self, row, "Choisir le tiers…", self._wc_choose_partner)))
        return
    if name == "Développeur":
        _wc_group(self, body, "Champs de fusion", lambda row: (
            _wc_button(self, row, "Afficher les champs" if self._wc_state.get("show_fields", True)
                       else "Champs neutres", self._wc_toggle_fields, bold=True),
            _wc_button(self, row, "Vérifier les champs…", self._wc_check_fields)))
        _wc_group(self, body, "Document", lambda row: (
            _wc_button(self, row, "Statistiques…", lambda: self._wc_show_stats(doc)),
            _wc_button(self, row, "Historique…", lambda: self._wc_history(doc)),
            _wc_button(self, row, "Importer un fichier", self._wc_open_from_computer)))
        return
    if name == "Mise en page":
        paper = _wc_paper(self, doc)

        def margins(row):
            self.wc_margin_var = tk.StringVar(value=next(
                (label for label, value in wc.MARGIN_PRESETS.items()
                 if abs(value - float(paper.get("margin", wc.DEFAULT_MARGIN))) < 1), "Normale (2,5 cm)"))
            combo = ttk.Combobox(row, textvariable=self.wc_margin_var,
                                 values=list(wc.MARGIN_PRESETS), state="readonly",
                                 width=16, font=_f(8))
            combo.pack(side="left", padx=2)
            combo.bind("<<ComboboxSelected>>", lambda e: _wc_apply_margin(self))
        _wc_group(self, body, "Marges", margins)
        _wc_group(self, body, "En-tête et pied", lambda row: (
            _wc_button(self, row, "Modifier…", self._wc_page_settings),
            _wc_button(self, row, "Filigrane brouillon",
                       lambda: _wc_toggle_watermark(self), bold=bool(paper.get("watermark_draft")))))
        _wc_group(self, body, "Sauts", lambda row: (
            _wc_button(self, row, "Saut de page", lambda: _wc_insert_pagebreak(self)),
            _wc_button(self, row, "Paragraphe", lambda: self._wc_insert_text("\n"))))
        return
    if name == "Publipostage":
        partner = self.dossier.partner(doc.get("partner_id")) or {}
        _wc_group(self, body, "Tiers lié", lambda row: (
            _wc_button(self, row, _elide(partner.get("name", "Aucun"), 22),
                       self._wc_choose_partner, bold=True),
            _wc_button(self, row, "Aucun", lambda: self._wc_set_partner(""))))
        linked = self.dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
        _wc_group(self, body, "Pièce liée", lambda row: (
            _wc_button(self, row, _elide(linked.get("number", "Aucune") if linked else "Aucune", 18),
                       self._wc_choose_document, bold=True),
            _wc_button(self, row, "Aucune", lambda: self._wc_set_document(""))))
        _wc_group(self, body, "Fusion", lambda row: (
            _wc_button(self, row, "Fusionner les champs", self._wc_merge_fields, bold=True),
            _wc_button(self, row, "Insérer un champ…", self._wc_insert_field),
            _wc_button(self, row, "Aperçu", self._wc_preview)))
        return
    if name == "Révision":
        _wc_group(self, body, "Document", lambda row: (
            _wc_button(self, row, "Finaliser", lambda: self._wc_set_status("Finalisé"), bold=True),
            _wc_button(self, row, "Rouvrir", lambda: self._wc_set_status("Brouillon")),
            _wc_button(self, row, "Archiver", lambda: self._wc_archive(doc.get("id")))))
        _wc_group(self, body, "Versions", lambda row: (
            _wc_button(self, row, "Créer une version", lambda: self._wc_version(doc)),
            _wc_button(self, row, "Historique…", lambda: self._wc_history(doc)),
            _wc_button(self, row, "Statistiques…", lambda: self._wc_show_stats(doc))))
        _wc_group(self, body, "Contrôle", lambda row: (
            _wc_button(self, row, "Vérifier les champs…", self._wc_check_fields),
            _wc_button(self, row, "Effacer la mise en forme", lambda: _wc_clear_format(self))))
        return
    if name == "Affichage":
        _wc_group(self, body, "Zoom", lambda row: (
            _wc_button(self, row, "−", lambda: self._wc_zoom(-0.1), width=2),
            _wc_button(self, row, "+", lambda: self._wc_zoom(0.1), width=2),
            _wc_button(self, row, "100 %", lambda: self._wc_zoom(0, absolute=1.0))))
        _wc_group(self, body, "Espace de travail", lambda row: (
            _wc_button(self, row, "Plein écran" if not self._wc_state.get("focus") else "Quitter le plein écran",
                       self._wc_toggle_focus),
            _wc_button(self, row, "Champs en couleur" if self._wc_state.get("show_fields", True) else "Champs neutres",
                       self._wc_toggle_fields)))
        _wc_group(self, body, "Navigation", lambda row: (
            _wc_button(self, row, "Plan du document", lambda: self._wc_scroll_to_outline()),
            _wc_button(self, row, "Début", lambda: self.wc_text.see("1.0")),
            _wc_button(self, row, "Fin", lambda: self.wc_text.see("end"))))
        return


# ---------------------------------------------------------------------------
# chargement / formatage
# ---------------------------------------------------------------------------
def _wc_configure_tags(self, doc):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    paper = _wc_paper(self, doc)
    family = paper.get("font") or self._wc_state.get("font") or _doc_fonts(self.root)
    base = float(paper.get("font_size") or self._wc_state.get("size") or 10.5)
    zoom = float(self._wc_state.get("zoom") or 1.0)
    for key, metric in wc.STYLE_METRICS.items():
        size = max(6, int(round(float(metric.get("size", 10)) * (base / 10.0) * zoom)))
        style = "italic" if metric.get("italic") else ("bold" if metric.get("bold") else "normal")
        text.tag_configure(key, font=(family, size, style),
                           foreground=metric.get("color") or UI.TEXT,
                           spacing1=int(round(float(metric.get("before", 0)) * zoom)),
                           spacing3=int(round(float(metric.get("after", 3)) * zoom)),
                           lmargin1=int(metric.get("indent", 0) * zoom),
                           lmargin2=int(metric.get("indent", 0) * zoom))
    for key in ("left", "center", "right"):
        text.tag_configure("align_" + key, justify=key)
    # Tk Text ne sait pas justifier ; l'aperçu A4 et le PDF le font, l'éditeur
    # aligne à gauche pour rester lisible et fidèle au contenu.
    text.tag_configure("align_justify", justify="left")
    text.tag_configure("pagebreak", justify="center", foreground="#93A2B2",
                       font=(family, max(7, int(8 * zoom)), "italic"))
    text.tag_configure("field", foreground="#2F6FED", background="#EAF1FF")
    _wc_configure_run_tags(self, "body")
    if self._wc_state.get("show_fields", True):
        text.tag_configure("field", foreground="#2F6FED", background="#EAF1FF")
    else:
        text.tag_configure("field", foreground=UI.TEXT, background=UI.WHITE)


def _wc_configure_run_tags(self, style="body"):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    paper = _wc_paper(self, _wc_doc(self) or {})
    family = paper.get("font") or self._wc_state.get("font") or _doc_fonts(self.root)
    base = float(paper.get("font_size") or self._wc_state.get("size") or 10.5)
    metric = wc.STYLE_METRICS.get(style, wc.STYLE_METRICS["body"])
    size = max(6, int(round(float(metric.get("size", 10)) * (base / 10.0)
                            * float(self._wc_state.get("zoom") or 1.0))))
    text.tag_configure("bold", font=(family, size, "bold"))
    text.tag_configure("italic", font=(family, size, "italic"))
    text.tag_configure("bolditalic", font=(family, size, "bold italic"))
    text.tag_configure("underline", underline=1)
    text.tag_configure("strike", overstrike=1)


def _wc_load_editor(self, doc):
    text = self.wc_text
    text.configure(state="normal")
    text.delete("1.0", "end")
    paragraphs = doc.get("paragraphs") or []
    if not paragraphs:
        paragraphs = [{"style": "body", "align": "left", "runs": []}]
    for index, paragraph in enumerate(paragraphs):
        style = paragraph.get("style", "body")
        align = paragraph.get("align", "left")
        start = text.index("end-1c")
        if style == "pagebreak" or wc.paragraph_text(paragraph) == wc.PAGE_BREAK:
            text.insert("end-1c", wc.PAGE_BREAK_LABEL, ("pagebreak",))
        else:
            _wc_configure_run_tags(self, style)
            for item in paragraph.get("runs") or []:
                value = item.get("text", "")
                if not value:
                    continue
                tags = _wc_tags_for_run(self, item, style)
                text.insert("end-1c", value, tuple(tags))
        end = text.index("end-1c")
        if end != start:
            text.tag_add(style if style in STYLE_TAG_NAMES else "body", start, end)
            text.tag_add("align_" + (align if align in ("left", "center", "right", "justify")
                                    else "left"), start, end)
        if index < len(paragraphs) - 1:
            text.insert("end-1c", "\n", ("body",))
    text.edit_reset()
    text.edit_modified(False)
    text.mark_set("insert", "1.0")


def _wc_tags_for_run(self, item, style):
    tags = []
    bold = bool(item.get("bold"))
    italic = bool(item.get("italic"))
    if bold and italic:
        tags.append("bolditalic")
    elif bold:
        tags.append("bold")
    elif italic:
        tags.append("italic")
    if item.get("underline"):
        tags.append("underline")
    if item.get("strike"):
        tags.append("strike")
    if item.get("color"):
        tags.append(_wc_colour_tag(self, item.get("color")))
    if item.get("font"):
        tags.append(_wc_font_tag(self, item.get("font")))
    if item.get("size"):
        tags.append(_wc_size_tag(self, item.get("size")))
    if wc.TOKEN_RE.search(item.get("text", "")) and self._wc_state.get("show_fields", True):
        tags.append("field")
    return tags


def _wc_colour_tag(self, value):
    text = self.wc_text
    colour = "#" + str(value).lstrip("#")
    tag = "colour_" + _safe_tag(colour)
    try:
        text.tag_configure(tag, foreground=colour)
    except tk.TclError:
        pass
    return tag


def _wc_font_tag(self, value):
    tag = "font_" + _safe_tag(value)
    try:
        self.wc_text.tag_configure(tag, font=(value, int(self._wc_state.get("size", 10))))
    except tk.TclError:
        pass
    return tag


def _wc_size_tag(self, value):
    tag = "size_" + _safe_tag(value)
    try:
        self.wc_text.tag_configure(tag, font=(self._wc_state.get("font", "Georgia"),
                                             max(6, int(float(value)))))
    except (tk.TclError, ValueError):
        pass
    return tag


def _wc_extract_paragraphs(self):
    text = self.wc_text
    end = text.index("end-1c")
    lines = int(end.split(".")[0])
    paragraphs = []
    for index in range(1, lines + 1):
        start = "%d.0" % index
        stop = "%d.end" % index
        value = text.get(start, stop)
        tags = set(text.tag_names(start))
        if value.strip() == wc.PAGE_BREAK_LABEL:
            paragraphs.append({"style": "pagebreak", "align": "left", "runs": []})
            continue
        style = next((tag for tag in STYLE_TAG_NAMES if tag in tags), "body")
        align = next((tag.split("_", 1)[1] for tag in tags
                      if tag.startswith("align_")), "left")
        runs = _wc_extract_runs(self, start, stop)
        if value and not runs:
            runs = [wc.run(value)]
        paragraphs.append({"style": style, "align": align, "runs": runs})
    if not paragraphs:
        paragraphs = [{"style": "body", "align": "left", "runs": []}]
    return paragraphs


def _wc_extract_runs(self, start, stop):
    try:
        events = self.wc_text.dump(start, stop, text=True, tag=True, mark=False,
                                   image=False, window=False)
    except tk.TclError:
        return []
    runs = []
    current = set()
    buffer = ""
    last_key = None

    def key_for(tags):
        bold = "bold" in tags or "bolditalic" in tags
        italic = "italic" in tags or "bolditalic" in tags
        underline = "underline" in tags
        strike = "strike" in tags
        colour = ""
        for tag in tags:
            if tag.startswith("colour_"):
                colour = "#" + tag[len("colour_"):].replace("_", "")
        font = ""
        for tag in tags:
            if tag.startswith("font_"):
                font = tag[len("font_"):].replace("_", " ")
        size = 0
        for tag in tags:
            if tag.startswith("size_"):
                try:
                    size = int(float(tag[len("size_"):].replace("_", ".")))
                except ValueError:
                    size = 0
        return (bold, italic, underline, strike, colour, font, size)

    def flush():
        nonlocal buffer, last_key
        if buffer:
            bold, italic, underline, strike, colour, font, size = last_key
            runs.append(wc.run(buffer, bold=bold, italic=italic, underline=underline,
                               strike=strike, color=colour, size=size, font=font))
            buffer = ""
    for kind, value, _index in events:
        if kind == "tagon":
            if value in RUN_TAGS or value.startswith(("colour_", "font_", "size_")):
                flush()
                current.add(value)
                last_key = key_for(current)
        elif kind == "tagoff":
            if value in current:
                flush()
                current.discard(value)
                last_key = key_for(current)
        elif kind == "text":
            new_key = key_for(current)
            if buffer and new_key != last_key:
                flush()
            if not buffer:
                last_key = new_key
            buffer += value
    flush()
    return [item for item in runs if item.get("text")]


def _wc_current_style(self):
    tags = set(self.wc_text.tag_names("insert"))
    return next((tag for tag in STYLE_TAG_NAMES if tag in tags), "body")


def _wc_line_range(self):
    text = self.wc_text
    try:
        if text.tag_ranges("sel"):
            return "%s linestart" % text.index("sel.first"), "%s lineend" % text.index("sel.last")
    except tk.TclError:
        pass
    return "%s linestart" % text.index("insert"), "%s lineend" % text.index("insert")


def _wc_apply_style(self, style):
    if not hasattr(self, "wc_text"):
        return
    start, stop = _wc_line_range(self)
    for tag in STYLE_TAG_NAMES:
        self.wc_text.tag_remove(tag, start, stop)
    self.wc_text.tag_add(style, start, stop)
    if style == "pagebreak":
        self.wc_text.delete(start, stop)
        self.wc_text.insert(start, wc.PAGE_BREAK_LABEL, ("pagebreak",))
    self.wc_text.edit_modified(True)
    _wc_mark_dirty(self)
    _wc_sync_toolbar(self)


def _wc_apply_align(self, align):
    if not hasattr(self, "wc_text"):
        return
    start, stop = _wc_line_range(self)
    for name in ("left", "center", "right", "justify"):
        self.wc_text.tag_remove("align_" + name, start, stop)
    self.wc_text.tag_add("align_" + align, start, stop)
    self.wc_text.edit_modified(True)
    _wc_mark_dirty(self)


def _wc_toggle_run(self, kind):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    try:
        if text.tag_ranges("sel"):
            start, stop = text.index("sel.first"), text.index("sel.last")
        else:
            start, stop = text.index("insert wordstart"), text.index("insert wordend")
            if start == stop:
                start, stop = "%s linestart" % text.index("insert"), "%s lineend" % text.index("insert")
    except tk.TclError:
        return
    if start == stop:
        return
    tags = set(text.tag_names(start))
    if kind == "bold":
        new = "bold" not in tags and "bolditalic" not in tags
    elif kind == "italic":
        new = "italic" not in tags and "bolditalic" not in tags
    else:
        new = kind not in tags
    if kind in ("bold", "italic"):
        bold = ("bold" in tags or "bolditalic" in tags)
        italic = ("italic" in tags or "bolditalic" in tags)
        if kind == "bold":
            bold = new
        else:
            italic = new
        for tag in ("bold", "italic", "bolditalic"):
            text.tag_remove(tag, start, stop)
        if bold and italic:
            text.tag_add("bolditalic", start, stop)
        elif bold:
            text.tag_add("bold", start, stop)
        elif italic:
            text.tag_add("italic", start, stop)
    else:
        if new:
            text.tag_add(kind, start, stop)
        else:
            text.tag_remove(kind, start, stop)
    text.edit_modified(True)
    _wc_mark_dirty(self)


def _wc_apply_font(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    family = self.wc_font_var.get()
    self._wc_state["font"] = family
    doc = _wc_doc(self)
    if doc:
        _wc_paper(self, doc)["font"] = family
    _wc_configure_tags(self, doc or {})
    text.edit_modified(True)
    _wc_mark_dirty(self)


def _wc_apply_size(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    try:
        size = int(float(self.wc_size_var.get()))
    except ValueError:
        return
    self._wc_state["size"] = size
    doc = _wc_doc(self)
    if doc:
        _wc_paper(self, doc)["font_size"] = float(size)
    _wc_configure_tags(self, doc or {})
    text.edit_modified(True)
    _wc_mark_dirty(self)


def _wc_pick_colour(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    try:
        if text.tag_ranges("sel"):
            start, stop = text.index("sel.first"), text.index("sel.last")
        else:
            start, stop = text.index("insert wordstart"), text.index("insert wordend")
    except tk.TclError:
        return
    if start == stop:
        return
    colour = colorchooser.askcolor(color="#1D2B3A", parent=self.root,
                                   title="Couleur du texte")[1]
    if not colour:
        return
    tag = _wc_colour_tag(self, colour)
    for existing in text.tag_names(start):
        if existing.startswith("colour_"):
            text.tag_remove(existing, start, stop)
    text.tag_add(tag, start, stop)
    text.edit_modified(True)
    _wc_mark_dirty(self)


def _wc_clear_format(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    start, stop = _wc_line_range(self)
    for tag in list(text.tag_names(start)) + ["bold", "italic", "bolditalic", "underline",
                                               "strike"]:
        if tag.startswith(("colour_", "font_", "size_")) or tag in RUN_TAGS:
            text.tag_remove(tag, start, stop)
    _wc_mark_dirty(self)


def _wc_sync_toolbar(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    style = _wc_current_style(self)
    if hasattr(self, "wc_style_var"):
        self.wc_style_var.set(dict(wc.STYLE_LABELS).get(style, "Normal"))
    if hasattr(self, "wc_font_var"):
        self.wc_font_var.set(self._wc_state.get("font", "Georgia"))


def _wc_return(self, event):
    text = self.wc_text
    line = text.get("insert linestart", "insert")
    tags = set(text.tag_names("insert linestart"))
    style = next((tag for tag in STYLE_TAG_NAMES if tag in tags), "body")
    if style == "bullet":
        text.insert("insert", "\n• ")
    elif style == "numbered":
        match = re.match(r"\s*(\d+)\.\s", line)
        number = (int(match.group(1)) + 1) if match else 1
        text.insert("insert", "\n%d. " % number)
    else:
        text.insert("insert", "\n")
    text.tag_add(style, "insert linestart", "insert lineend")
    text.see("insert")
    return "break"


def _wc_tab(self, event):
    self.wc_text.insert("insert", "    ")
    return "break"


def _wc_insert_text(self, value):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    text.insert("insert", value)
    text.focus_set()
    _wc_mark_dirty(self)


def _wc_insert_pagebreak(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    text.insert("insert", "\n" + wc.PAGE_BREAK_LABEL + "\n", ("pagebreak",))
    text.see("insert")
    _wc_mark_dirty(self)


def _wc_insert_signature(self):
    doc = _wc_doc(self)
    company = self.dossier.company
    value = "\n\n%s\n%s" % (company.get("manager") or "", company.get("name") or "")
    _wc_insert_text(self, value)


def _wc_insert_logo_placeholder(self):
    _wc_insert_text(self, "\n[Emplacement du logo — ajoutez l'image dans le modèle d'impression]\n")


def _wc_clipboard(self, action):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    try:
        text.event_generate("<<%s>>" % {"copy": "Copy", "cut": "Cut",
                                        "paste": "Paste"}.get(action, "Copy"))
    except tk.TclError:
        pass
    _wc_mark_dirty(self)


def _wc_select_all(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    text.tag_add("sel", "1.0", "end-1c")
    text.focus_set()


def _wc_highlight(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    color = colorchooser.askcolor(title="Surligner", parent=self.root,
                                  color="#FFF2A8")[1]
    if not color:
        return
    text.tag_configure("highlight", background=color)
    try:
        if text.tag_ranges("sel"):
            text.tag_add("highlight", "sel.first", "sel.last")
        else:
            text.tag_add("highlight", "insert linestart", "insert lineend")
    except tk.TclError:
        return
    _wc_mark_dirty(self)


def _wc_toggle_script(self, kind):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    tag = "superscript" if kind == "sup" else "subscript"
    text.tag_configure("superscript", offset=6, font=(self._wc_state.get("font"), 7))
    text.tag_configure("subscript", offset=-4, font=(self._wc_state.get("font"), 7))
    try:
        if not text.tag_ranges("sel"):
            return
        if text.tag_nextrange(tag, "sel.first", "sel.last"):
            text.tag_remove(tag, "sel.first", "sel.last")
        else:
            text.tag_add(tag, "sel.first", "sel.last")
    except tk.TclError:
        return
    _wc_mark_dirty(self)


def _wc_line_spacing(self):
    """Interligne simple / 1,5 / double sur les paragraphes sélectionnés."""
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    for label, value in (("Simple", 0), ("1,5 ligne", 4), ("Double", 9)):
        menu.add_command(label=label,
                         command=lambda v=value: _wc_apply_spacing(self, v))
    try:
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
    finally:
        menu.grab_release()


def _wc_apply_spacing(self, value):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    tag = "spacing_%d" % value
    text.tag_configure(tag, spacing1=max(0, value // 2), spacing3=value)
    start, end = _wc_line_range(self)
    for name in ("spacing_0", "spacing_4", "spacing_9"):
        text.tag_remove(name, start, end)
    text.tag_add(tag, start, end)
    _wc_mark_dirty(self)


def _wc_indent(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    start, end = _wc_line_range(self)
    present = bool(text.tag_nextrange("indent", start, end))
    if present:
        text.tag_remove("indent", start, end)
    else:
        text.tag_configure("indent", lmargin1=36, lmargin2=36)
        text.tag_add("indent", start, end)
    _wc_mark_dirty(self)


def _wc_find_replace(self, replace=False):
    text = getattr(self, "wc_text", None)
    if text is None:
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

    def find_next():
        needle = find_var.get()
        if not needle:
            return
        start = text.index("insert")
        found = text.search(needle, start, stopindex="end", nocase=True)
        if not found:
            found = text.search(needle, "1.0", stopindex="end", nocase=True)
        if not found:
            status_var.set("Aucune occurrence.")
            return
        end = "%s+%dc" % (found, len(needle))
        text.tag_remove("sel", "1.0", "end")
        text.tag_add("sel", found, end)
        text.mark_set("insert", end)
        text.see(found)
        text.focus_set()
        status_var.set("Occurrence trouvée.")

    def replace_one():
        needle = find_var.get()
        if needle and text.tag_ranges("sel"):
            try:
                current = text.get("sel.first", "sel.last")
            except tk.TclError:
                current = ""
            if current.lower() == needle.lower():
                text.delete("sel.first", "sel.last")
                text.insert("insert", replace_var.get())
        find_next()
        _wc_mark_dirty(self)

    def replace_all():
        needle = find_var.get()
        if not needle:
            return
        count = 0
        position = "1.0"
        while True:
            found = text.search(needle, position, stopindex="end", nocase=True)
            if not found:
                break
            end = "%s+%dc" % (found, len(needle))
            text.delete(found, end)
            text.insert(found, replace_var.get())
            position = "%s+%dc" % (found, len(replace_var.get()))
            count += 1
        status_var.set("%d remplacement(s)." % count)
        _wc_mark_dirty(self)

    ttk.Button(actions, text="Suivant", style="Ghost.TButton",
               command=find_next).pack(side="left")
    if replace:
        ttk.Button(actions, text="Remplacer", style="Ghost.TButton",
                   command=replace_one).pack(side="left", padx=4)
        ttk.Button(actions, text="Tout remplacer", style="Ghost.TButton",
                   command=replace_all).pack(side="left")
    ttk.Button(actions, text="Fermer", style="Accent.TButton",
               command=win.destroy).pack(side="right")
    win.bind("<Return>", lambda e: find_next())
    win.bind("<Escape>", lambda e: win.destroy())
    self._center(win, 470 if replace else 430, 300 if replace else 220)
    find_entry.focus_set()


def _wc_insert_toc(self):
    """Insère un sommaire à partir des styles de titre du document."""
    doc = _wc_doc(self)
    text = getattr(self, "wc_text", None)
    if not doc or text is None:
        return
    entries = [(p.get("style"), wc.paragraph_text(p).strip())
               for p in doc.get("paragraphs") or []]
    titles = [(style, value) for style, value in entries
              if value and style in ("title", "h1", "h2", "h3")]
    if not titles:
        self.toast("Ajoutez des titres (style Titre ou Sous-titre) pour créer un sommaire.", "info")
        return
    lines = ["SOMMAIRE"]
    for style, value in titles:
        prefix = "" if style == "title" else ("   " if style == "h2" else "      ")
        lines.append(prefix + "• " + value)
    lines.append("")
    text.insert("insert", "\n".join(lines) + "\n")
    text.see("insert")
    _wc_mark_dirty(self)
    self.toast("Sommaire inséré.")


def _wc_set_status(self, status):
    doc = _wc_doc(self)
    if not doc:
        return
    self._wc_save(status=status, action="Statut : " + status)
    _wc_build_editor_quick(self)


def _wc_build_editor_quick(self):
    if self.screen == "wordcraft":
        self._render_content()


def _wc_apply_margin(self):
    doc = _wc_doc(self)
    if not doc:
        return
    label = self.wc_margin_var.get()
    paper = _wc_paper(self, doc)
    paper["margin"] = wc.MARGIN_PRESETS.get(label, wc.DEFAULT_MARGIN)
    paper["margin_mm"] = max(8, int(round(paper["margin"] / 2.83465)))
    doc["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    _wc_mark_dirty(self)
    self.toast("Marges appliquées : %s." % label)


def _wc_toggle_watermark(self):
    doc = _wc_doc(self)
    if not doc:
        return
    paper = _wc_paper(self, doc)
    paper["watermark_draft"] = not bool(paper.get("watermark_draft"))
    _wc_mark_dirty(self)
    _wc_ribbon_body(self)
    self.toast("Filigrane brouillon %s." % ("activé" if paper["watermark_draft"] else "désactivé"))


def _wc_page_settings(self):
    doc = _wc_doc(self)
    if not doc:
        return
    paper = _wc_paper(self, doc)
    win = tk.Toplevel(self.root)
    win.title("Mise en page — Document")
    win.configure(bg=UI.CARD)
    win.transient(self.root)
    win.grab_set()
    tk.Label(win, text="En-tête et pied de page", bg=UI.CARD, fg=UI.TEXT,
             font=_f(13, True)).pack(anchor="w", padx=18, pady=(14, 2))
    tk.Label(win, text="Les champs {{societe.nom}} et {{document.numero}} sont remplacés à l'aperçu.",
             bg=UI.CARD, fg=UI.MUTED, font=_f(8)).pack(anchor="w", padx=18)
    header_var = tk.StringVar(value=paper.get("header", ""))
    footer_var = tk.StringVar(value=paper.get("footer", ""))
    header_on = tk.BooleanVar(value=bool(paper.get("show_header", True)))
    footer_on = tk.BooleanVar(value=bool(paper.get("show_footer", True)))
    watermark_on = tk.BooleanVar(value=bool(paper.get("watermark_draft")))
    for label, var in (("En-tête", header_var), ("Pied de page", footer_var)):
        tk.Label(win, text=label, bg=UI.CARD, fg=UI.TEXT, font=_f(9, True)).pack(
            anchor="w", padx=18, pady=(8, 2))
        ttk.Entry(win, textvariable=var, font=_f(9), width=70).pack(fill="x", padx=18)
    ttk.Checkbutton(win, text="Afficher l'en-tête", variable=header_on).pack(anchor="w", padx=18, pady=4)
    ttk.Checkbutton(win, text="Afficher le pied de page", variable=footer_on).pack(anchor="w", padx=18)
    ttk.Checkbutton(win, text="Filigrane BROUILLON", variable=watermark_on).pack(
        anchor="w", padx=18, pady=(4, 0))

    def apply():
        paper["header"] = header_var.get()
        paper["footer"] = footer_var.get()
        paper["show_header"] = bool(header_on.get())
        paper["show_footer"] = bool(footer_on.get())
        paper["watermark_draft"] = bool(watermark_on.get())
        _wc_mark_dirty(self)
        win.destroy()
        self._render_content()
    ttk.Button(win, text="Appliquer", style="Accent.TButton", command=apply).pack(
        side="right", padx=18, pady=12)
    ttk.Button(win, text="Annuler", style="Ghost.TButton", command=win.destroy).pack(
        side="right", pady=12)
    self._center(win, 690, 390)


def _wc_update_page_head(self, doc):
    if not hasattr(self, "wc_page_header_left") or not doc:
        return
    partner = self.dossier.partner(doc.get("partner_id"))
    linked = self.dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    values = wc.merge_values(self.dossier, linked, partner, doc.get("merge_extra") or {})
    paper = _wc_paper(self, doc)
    header = wc.TOKEN_RE.sub(lambda m: values.get(m.group(1), ""), paper.get("header", ""))
    footer = wc.TOKEN_RE.sub(lambda m: values.get(m.group(1), ""), paper.get("footer", ""))
    self.wc_page_header_left.configure(text=header)
    self.wc_page_header_right.configure(text=_elide(doc.get("title", ""), 46))
    if hasattr(self, "wc_page_footer"):
        self.wc_page_footer.configure(text=footer)
        self.wc_page_number.configure(text="Page 1")
    if hasattr(self, "wc_status_badge"):
        status = doc.get("status", "Brouillon")
        colour = UI.GREEN if status == "Finalisé" else (UI.MUTED if status == "Archivé" else UI.ORANGE)
        self.wc_status_badge.configure(text=status, fg=colour)
    if hasattr(self, "wc_saved_label"):
        _wc_update_save_label(self, doc)


# ---------------------------------------------------------------------------
# assistant
# ---------------------------------------------------------------------------
def _wc_build_assistant(self, card, doc):
    clear = UI.clear
    clear(card)
    top = tk.Frame(card, bg=UI.CARD)
    top.pack(fill="x", padx=11, pady=(10, 2))
    tk.Label(top, text="Assistant", bg=UI.CARD, fg=UI.TEXT,
             font=_f(11, True)).pack(side="left")
    UI.badge(top, "Document", UI.PURPLE, size=7).pack(side="right")
    self.wc_assistant_body = tk.Frame(card, bg=UI.CARD)
    self.wc_assistant_body.pack(fill="both", expand=True, padx=11, pady=(2, 8))
    _wc_fill_assistant(self, self.wc_assistant_body, doc)


def _wc_fill_assistant(self, parent, doc):
    clear = UI.clear
    clear(parent)
    if not doc:
        tk.Label(parent, text="Aucun document sélectionné.", bg=UI.CARD, fg=UI.MUTED,
                 font=_f(8), wraplength=225, justify="left").pack(anchor="w", pady=10)
        ttk.Button(parent, text="Créer un document", style="Accent.TButton",
                   command=self._wc_new_dialog).pack(anchor="w")
        return
    _wc_paper(self, doc)
    tk.Label(parent, text=_elide(doc.get("title", ""), 40), bg=UI.CARD, fg=UI.TEXT,
             font=_f(9, True), wraplength=230, justify="left").pack(anchor="w")
    meta = "%s · %s" % (wc.KIND_LABELS.get(doc.get("kind"), "Document"),
                        doc.get("status", "Brouillon"))
    tk.Label(parent, text=meta, bg=UI.CARD, fg=UI.MUTED, font=_f(7)).pack(anchor="w",
                                                                         pady=(1, 6))
    tk.Frame(parent, bg=UI.BORDER, height=1).pack(fill="x", pady=4)

    def label(text):
        tk.Label(parent, text=text, bg=UI.CARD, fg=UI.MUTED, font=_f(7, True)).pack(
            anchor="w", pady=(4, 1))

    label("Type de document")
    kind_var = tk.StringVar(value=wc.KIND_LABELS.get(doc.get("kind"), "Document"))
    kind_combo = ttk.Combobox(parent, textvariable=kind_var,
                              values=[label for _key, label in wc.KINDS],
                              state="readonly", font=_f(8))
    kind_combo.pack(fill="x")
    kind_combo.bind("<<ComboboxSelected>>", lambda e: self._wc_set_kind(
        {v: k for k, v in wc.KIND_LABELS.items()}.get(kind_var.get(), "document")))
    label("Statut")
    status_var = tk.StringVar(value=doc.get("status", "Brouillon"))
    status_combo = ttk.Combobox(parent, textvariable=status_var, values=wc.STATUSES,
                                state="readonly", font=_f(8))
    status_combo.pack(fill="x")
    status_combo.bind("<<ComboboxSelected>>", lambda e: self._wc_set_status(status_var.get()))

    label("Tiers lié (publipostage)")
    names = _wc_partner_names(self)
    partner = self.dossier.partner(doc.get("partner_id")) or {}
    current = next((key for key, value in self._wc_partner_map.items()
                    if value == doc.get("partner_id")), "Aucun")
    partner_var = tk.StringVar(value=current)
    partner_combo = ttk.Combobox(parent, textvariable=partner_var, values=names,
                                 state="readonly", font=_f(8))
    partner_combo.pack(fill="x")
    partner_combo.bind("<<ComboboxSelected>>", lambda e: self._wc_set_partner(
        self._wc_partner_map.get(partner_var.get(), "")))
    label("Contact destinataire")
    contact_values, contact_map = _wc_contact_choices(self, doc.get("partner_id") or "")
    chosen_contact = str(doc.get("contact_id") or "")
    contact_label = next((key for key, value in contact_map.items()
                          if value and value == chosen_contact),
                         "Premier contact" if contact_values else "Aucun contact")
    contact_var = tk.StringVar(value=contact_label)
    contact_combo = ttk.Combobox(parent, textvariable=contact_var,
                                 values=contact_values, state="readonly", font=_f(8))
    contact_combo.pack(fill="x")
    contact_combo.bind("<<ComboboxSelected>>", lambda e: self._wc_set_contact(
        contact_map.get(contact_var.get(), "")))
    tk.Label(parent, text=("Un courrier sans choix explicite part au premier contact."
                           if len(contact_values) > 1 else
                           "Aucun contact sur cette fiche : le courrier part au tiers."),
             bg=UI.CARD, fg=UI.MUTED, font=_f(6), wraplength=225,
             justify="left").pack(anchor="w", pady=(1, 0))
    label("Pièce liée")
    linked = self.dossier.doc(doc.get("document_id")) if doc.get("document_id") else None
    doc_names = _wc_document_names(self, doc.get("partner_id") or "")
    linked_label = next((key for key, value in self._wc_document_map.items()
                         if value == doc.get("document_id")), "Aucune")
    doc_var = tk.StringVar(value=linked_label)
    doc_combo = ttk.Combobox(parent, textvariable=doc_var, values=doc_names,
                             state="readonly", font=_f(8))
    doc_combo.pack(fill="x")
    doc_combo.bind("<<ComboboxSelected>>", lambda e: self._wc_set_document(
        self._wc_document_map.get(doc_var.get(), "")))
    if linked:
        tk.Label(parent, text=("La pièce liée suit le courrier dans l'aperçu, "
                               "le PDF et l'impression."),
                 bg=UI.CARD, fg=UI.MUTED, font=_f(6), wraplength=225,
                 justify="left").pack(anchor="w", pady=(1, 0))
    ttk.Button(parent, text="Mettre à jour depuis les fiches",
               style="Ghost.TButton",
               command=self._wc_refresh_from_records).pack(fill="x", pady=(6, 0))
    tk.Frame(parent, bg=UI.BORDER, height=1).pack(fill="x", pady=6)
    count = _wc_field_count(self, doc)
    tk.Label(parent, text="Champs de fusion", bg=UI.CARD, fg=UI.TEXT,
             font=_f(8, True)).pack(anchor="w")
    tk.Label(parent, text=("%d champ(s) non résolu(s)" % count) if count else
             "Tous les champs sont résolus", bg=UI.CARD,
             fg=UI.ORANGE_DARK if count else UI.GREEN, font=_f(7)).pack(anchor="w")
    field_var = tk.StringVar(value="Société · Raison sociale")
    values = ["%s · %s" % (group, label) for group, rows in wc.FIELD_GROUPS
              for _token, label in rows]
    field_combo = ttk.Combobox(parent, textvariable=field_var, values=values,
                               state="readonly", font=_f(7))
    field_combo.pack(fill="x", pady=(2, 2))
    self.wc_field_combo = field_combo
    self.wc_field_var = field_var
    buttons = tk.Frame(parent, bg=UI.CARD)
    buttons.pack(fill="x")
    ttk.Button(buttons, text="Insérer", style="Ghost.TButton",
               command=self._wc_insert_field).pack(side="left", fill="x", expand=True, padx=(0, 2))
    ttk.Button(buttons, text="Fusionner", style="Ghost.TButton",
               command=self._wc_merge_fields).pack(side="left", fill="x", expand=True)
    tk.Frame(parent, bg=UI.BORDER, height=1).pack(fill="x", pady=6)
    tk.Label(parent, text="Plan", bg=UI.CARD, fg=UI.TEXT,
             font=_f(8, True)).pack(anchor="w")
    outline = [p for p in (doc.get("paragraphs") or [])
               if p.get("style") in ("title", "h1", "h2", "h3")
               and wc.paragraph_text(p).strip()]
    self.wc_outline_list = None
    if outline:
        listbox = tk.Listbox(parent, height=4, bg=UI.CARD_ALT, fg=UI.TEXT,
                             relief="flat", font=_f(7), activestyle="none",
                             highlightthickness=0)
        for item in outline[:20]:
            listbox.insert("end", _elide(wc.paragraph_text(item), 38))
        listbox.pack(fill="x", pady=(1, 2))
        listbox.bind("<<ListboxSelect>>", lambda e: self._wc_scroll_to_outline())
        self.wc_outline_list = listbox
    else:
        tk.Label(parent, text="Ajoutez un titre pour créer le plan.", bg=UI.CARD,
                 fg=UI.MUTED, font=_f(7)).pack(anchor="w")
    stats = wc.stats(doc)
    tk.Frame(parent, bg=UI.BORDER, height=1).pack(fill="x", pady=6)
    tk.Label(parent, text="%d mots · %d caractères · %d page(s) estimée(s)" % (
        stats["words"], stats["characters"], stats["pages"]),
        bg=UI.CARD, fg=UI.MUTED, font=_f(7), wraplength=230,
        justify="left").pack(anchor="w")
    history = (doc.get("history") or [])[:3]
    if history:
        tk.Label(parent, text="Dernières actions", bg=UI.CARD, fg=UI.TEXT,
                 font=_f(7, True)).pack(anchor="w", pady=(5, 1))
        for item in history:
            tk.Label(parent, text="%s · %s" % (_short_date(item.get("at", "")),
                                                _elide(item.get("action", ""), 30)),
                     bg=UI.CARD, fg=UI.MUTED, font=_f(6), anchor="w",
                     wraplength=225, justify="left").pack(anchor="w")


def _wc_field_count(self, doc):
    text = wc.plain_text(doc)
    return len(wc.TOKEN_RE.findall(text))


def _wc_set_kind(self, kind):
    doc = _wc_doc(self)
    if not doc:
        return
    doc["kind"] = kind
    self._wc_save(action="Type modifié")


def _wc_set_partner(self, partner_id):
    doc = _wc_doc(self)
    if not doc:
        return
    self._wc_save(partner_id=partner_id, action="Tiers lié modifié")
    self._render_content()


def _wc_set_contact(self, contact_id):
    doc = _wc_doc(self)
    if not doc:
        return
    self._wc_save(contact_id=contact_id, action="Contact destinataire modifié")
    self._render_content()


def _wc_refresh_from_records(self):
    """Met à jour les noms, adresses et contact depuis les fiches."""
    doc = _wc_doc(self)
    if not doc:
        return
    self._wc_save(silent=True, action="Avant mise à jour")
    changed, message = wc.refresh_document(self.dossier, doc.get("id"))
    self.toast(message, "success" if changed else "info")
    self._wc_open_doc(doc.get("id"))


def _wc_set_document(self, document_id):
    doc = _wc_doc(self)
    if not doc:
        return
    self._wc_save(document_id=document_id, action="Pièce liée modifiée")
    self._render_content()


def _wc_choose_partner(self):
    doc = _wc_doc(self)
    if not doc:
        return
    win = tk.Toplevel(self.root)
    win.title("Choisir le tiers")
    win.configure(bg=UI.CARD)
    win.transient(self.root)
    win.grab_set()
    tk.Label(win, text="Tiers lié au document", bg=UI.CARD, fg=UI.TEXT,
             font=_f(12, True)).pack(anchor="w", padx=16, pady=(12, 2))
    var = tk.StringVar(value="")
    values = ["Aucun"] + [
        "%s — %s (%s)" % (p.get("name"), p.get("id"),
                          "client" if p.get("kind") == "customer" else "fournisseur")
        for p in sorted(self.dossier.partners, key=lambda x: str(x.get("name", "")).lower())]
    combo = ttk.Combobox(win, textvariable=var, values=values, state="readonly",
                         font=_f(9), width=48)
    combo.pack(fill="x", padx=16, pady=10)
    combo.focus_set()

    def apply():
        if var.get() == "Aucun":
            self._wc_set_partner("")
        else:
            code = var.get().rsplit(" — ", 1)[-1].split(" (", 1)[0]
            self._wc_set_partner(code)
        win.destroy()
    ttk.Button(win, text="Choisir", style="Accent.TButton", command=apply).pack(
        side="right", padx=16, pady=10)
    ttk.Button(win, text="Annuler", style="Ghost.TButton", command=win.destroy).pack(
        side="right", pady=10)
    self._center(win, 600, 220)


def _wc_choose_document(self):
    doc = _wc_doc(self)
    if not doc:
        return
    win = tk.Toplevel(self.root)
    win.title("Choisir la pièce")
    win.configure(bg=UI.CARD)
    win.transient(self.root)
    win.grab_set()
    tk.Label(win, text="Pièce liée au document", bg=UI.CARD, fg=UI.TEXT,
             font=_f(12, True)).pack(anchor="w", padx=16, pady=(12, 2))
    names = _wc_document_names(self, doc.get("partner_id") or "")
    var = tk.StringVar(value=names[0] if names else "Aucune")
    combo = ttk.Combobox(win, textvariable=var, values=names, state="readonly",
                         font=_f(9), width=58)
    combo.pack(fill="x", padx=16, pady=10)
    combo.focus_set()

    def apply():
        self._wc_set_document(self._wc_document_map.get(var.get(), ""))
        win.destroy()
    ttk.Button(win, text="Choisir", style="Accent.TButton", command=apply).pack(
        side="right", padx=16, pady=10)
    ttk.Button(win, text="Annuler", style="Ghost.TButton", command=win.destroy).pack(
        side="right", pady=10)
    self._center(win, 680, 220)


def _wc_insert_field(self):
    doc = _wc_doc(self)
    if not doc or not hasattr(self, "wc_text"):
        return
    label = self.wc_field_var.get() if hasattr(self, "wc_field_var") else ""
    token = None
    for group, rows in wc.FIELD_GROUPS:
        for key, caption in rows:
            if "%s · %s" % (group, caption) == label:
                token = key
                break
    if not token:
        token = "societe.nom"
    value = wc.merge_values(self.dossier,
                            self.dossier.doc(doc.get("document_id")) if doc.get("document_id") else None,
                            self.dossier.partner(doc.get("partner_id")),
                            doc.get("merge_extra") or {}).get(token, "")
    if doc.get("kind") == "modele" or not value:
        value = "{{%s}}" % token
    self.wc_text.insert("insert", value, ("field",))
    self.wc_text.focus_set()
    _wc_mark_dirty(self)


def _wc_merge_fields(self):
    doc = _wc_doc(self)
    if not doc:
        return
    self._wc_save(silent=True)
    count = wc.merge_document(self.dossier, doc.get("id"))
    if count:
        self.toast("%d paragraphe(s) fusionné(s)." % count)
    else:
        self.toast("Aucun champ de fusion à résoudre.", "info")
    self._render_content()


# ---------------------------------------------------------------------------
# sauvegarde et états
# ---------------------------------------------------------------------------
def _wc_save(self, silent=False, status=None, action="Enregistré",
             partner_id=None, document_id=None):
    doc = _wc_doc(self)
    if not doc or not hasattr(self, "wc_text"):
        return doc
    paragraphs = _wc_extract_paragraphs(self)
    title = self.wc_title_var.get() if hasattr(self, "wc_title_var") else doc.get("title")
    saved = wc.save_document(self.dossier, doc.get("id"), title=title,
                             paragraphs=paragraphs, status=status,
                             partner_id=partner_id, document_id=document_id,
                             action=action)
    try:
        self.wc_text.edit_modified(False)
    except tk.TclError:
        pass
    self._wc_state["dirty"] = False
    self._wc_state["saved_text"] = "Enregistré à %s" % dt.datetime.now().strftime("%H:%M")
    if saved:
        self._wc_state["doc_id"] = saved.get("id")
        _wc_update_page_head(self, saved)
        _wc_update_stats(self)
        _wc_update_save_label(self, saved)
        _wc_refresh_library(self)
    if not silent:
        self.toast("Document enregistré.")
    return saved


def _wc_autosave(self):
    if self.screen != "wordcraft" or not getattr(self, "_wc_state", None):
        return
    if not self._wc_state.get("dirty"):
        return
    if not hasattr(self, "wc_text") or not _wc_doc(self):
        return
    try:
        self._wc_save(silent=True, action="Enregistrement automatique")
    except Exception:
        pass


def _wc_save_and_close(self):
    self._wc_save(action="Enregistré et fermé")
    _wc_close_document(self)


def _wc_save_and_new(self):
    self._wc_save(action="Enregistré, nouveau document")
    doc = wc.add_blank(self.dossier, "document", "Nouveau document")
    self._wc_refresh_library()
    self._wc_open_doc(doc.get("id"))
    self.toast("Nouveau document ouvert.")


def _wc_cancel_edits(self):
    """Revient au dernier enregistrement sans rien perdre d'autre."""
    doc = _wc_doc(self)
    if not doc or not hasattr(self, "wc_text"):
        return
    if self._wc_state.get("dirty") and not messagebox.askyesno(
            "Annuler les modifications",
            "Revenir à la dernière version enregistrée ?\n"
            "Les modifications non enregistrées seront perdues.",
            parent=self.root):
        return
    self._wc_state["dirty"] = False
    _wc_load_editor(self, wc.get(self.dossier, doc.get("id")) or doc)
    _wc_update_stats(self)
    _wc_update_save_label(self)
    self.toast("Modifications annulées : dernière version restaurée.", "info")


def _wc_mark_dirty(self):
    if getattr(self, "_wc_loading", False):
        return
    self._wc_state["dirty"] = True
    self._wc_state["saved_text"] = "Modifications non enregistrées"
    _wc_update_save_label(self)


def _wc_title_changed(self):
    if getattr(self, "_wc_loading", False):
        return
    _wc_mark_dirty(self)
    if hasattr(self, "wc_page_header_right"):
        self.wc_page_header_right.configure(text=_elide(self.wc_title_var.get(), 46))


def _wc_modified(self):
    text = getattr(self, "wc_text", None)
    if text is None:
        return
    if text.edit_modified():
        text.edit_modified(False)
        if not getattr(self, "_wc_loading", False):
            _wc_mark_dirty(self)
            _wc_update_stats(self)


def _wc_update_stats(self):
    if not hasattr(self, "wc_stats_label") or not hasattr(self, "wc_text"):
        return
    value = self.wc_text.get("1.0", "end-1c")
    count = wc.words(value)
    pages = max(1, (len(value) + 2399) // 2400)
    self.wc_stats_label.configure(text="%d mot(s) · %d caractère(s) · %d page(s)" % (
        count, len(value), pages))
    self.wc_page_number.configure(text="Page %d" % pages) if hasattr(
        self, "wc_page_number") else None


def _wc_update_save_label(self, doc=None):
    if not hasattr(self, "wc_saved_label"):
        return
    doc = doc or _wc_doc(self)
    text = self._wc_state.get("saved_text") or "Enregistré"
    colour = UI.ORANGE_DARK if self._wc_state.get("dirty") else UI.MUTED
    self.wc_saved_label.configure(text=text, fg=colour)
    if doc and hasattr(self, "wc_status_badge"):
        status = doc.get("status", "Brouillon")
        colour = UI.GREEN if status == "Finalisé" else (UI.MUTED if status == "Archivé" else UI.ORANGE)
        self.wc_status_badge.configure(text=status, fg=colour)


def _wc_zoom(self, delta, absolute=None):
    current = float(self._wc_state.get("zoom") or 1.0)
    value = absolute if absolute is not None else current + delta
    self._wc_state["zoom"] = max(0.7, min(1.6, round(value, 2)))
    if hasattr(self, "wc_zoom_label"):
        self.wc_zoom_label.configure(text="%d %%" % int(self._wc_state["zoom"] * 100))
    if hasattr(self, "wc_text"):
        doc = _wc_doc(self)
        _wc_configure_tags(self, doc or {})


def _wc_toggle_focus(self):
    self._wc_state["focus"] = not self._wc_state.get("focus")
    self._render_content()


def _wc_toggle_fields(self):
    self._wc_state["show_fields"] = not self._wc_state.get("show_fields", True)
    doc = _wc_doc(self)
    if doc:
        self._render_content()


def _wc_scroll_to_outline(self):
    if not hasattr(self, "wc_text"):
        return
    listbox = getattr(self, "wc_outline_list", None)
    if listbox is None or not listbox.curselection():
        self.wc_text.see("1.0")
        return
    index = int(listbox.curselection()[0])
    positions = []
    for line in range(1, int(self.wc_text.index("end-1c").split(".")[0]) + 1):
        tags = self.wc_text.tag_names("%d.0" % line)
        if any(tag in ("title", "h1", "h2", "h3") for tag in tags):
            positions.append("%d.0" % line)
    if positions:
        self.wc_text.see(positions[min(index, len(positions) - 1)])
        self.wc_text.mark_set("insert", positions[min(index, len(positions) - 1)])


def _wc_close_document(self):
    self._wc_autosave()
    self._wc_state["doc_id"] = None
    self._render_content()


def _wc_version(self, doc):
    if not doc:
        return
    self._wc_save(action="Nouvelle version")
    version = int(doc.get("version") or 1)
    self.toast("Version %d enregistrée." % version)


def _wc_history(self, doc):
    if not doc:
        return
    win = tk.Toplevel(self.root)
    win.title("Historique du document")
    win.configure(bg=UI.CARD)
    win.transient(self.root)
    tk.Label(win, text="Historique", bg=UI.CARD, fg=UI.TEXT,
             font=_f(13, True)).pack(anchor="w", padx=18, pady=(14, 4))
    listbox = tk.Listbox(win, font=_f(9), bg=UI.CARD_ALT, relief="flat",
                         highlightthickness=0)
    for item in doc.get("history") or []:
        listbox.insert("end", "%s — %s (%s mot(s))" % (
            item.get("at", "").replace("T", " ")[:16], item.get("action", ""),
            item.get("words", "")))
    listbox.pack(fill="both", expand=True, padx=18, pady=8)
    ttk.Button(win, text="Fermer", style="Ghost.TButton", command=win.destroy).pack(
        side="right", padx=18, pady=10)
    self._center(win, 640, 420)


def _wc_show_stats(self, doc):
    if not doc:
        return
    stats = wc.stats(doc)
    messagebox.showinfo("Statistiques", "%s\n\n%d mots\n%d caractères\n%d paragraphe(s)\n"
                        "%d page(s) estimée(s)" % (doc.get("title", ""), stats["words"],
                                                    stats["characters"], stats["paragraphs"],
                                                    stats["pages"]), parent=self.root)


def _wc_check_fields(self):
    doc = _wc_doc(self)
    if not doc:
        return
    count = _wc_field_count(self, doc)
    if count:
        messagebox.showwarning("Champs de fusion",
                               "%d champ(s) de fusion ne sont pas résolus. Utilisez "
                               "« Fusionner les champs » dans l'onglet Publipostage." % count,
                               parent=self.root)
    else:
        messagebox.showinfo("Champs de fusion", "Tous les champs sont résolus.",
                            parent=self.root)


# ---------------------------------------------------------------------------
# création, duplication, suppression
# ---------------------------------------------------------------------------
def _wc_tender_library(self):
    """Onglet « Appels d'offres » : un dossier = toutes les pièces à produire."""
    holder = getattr(self, "wc_list_holder", None)
    if holder is None:
        return
    clear = UI.clear
    clear(holder.body)
    kits = wc.tender_kits(self.dossier)
    top = tk.Frame(holder.body, bg=UI.CARD)
    top.pack(fill="x", padx=4, pady=(4, 3))
    tk.Label(top, text="Dossiers d'appel d'offres", bg=UI.CARD, fg=UI.TEXT,
             font=_f(9, True)).pack(side="left")
    UI.badge(top, str(len(kits)), UI.PURPLE, size=7).pack(side="right")
    if not kits:
        box = tk.Frame(holder.body, bg=UI.CARD)
        box.pack(fill="both", expand=True, padx=14, pady=18)
        tk.Label(box, text="Aucun dossier", bg=UI.CARD, fg=UI.TEXT,
                 font=_f(9, True)).pack(anchor="w")
        tk.Label(box, text=("Créez un dossier d'appel d'offres : Document "
                            "génère la lettre de soumission, l'acte d'engagement, "
                            "le mémoire technique, les références, les CV, les "
                            "attestations, le bordereau et le planning."),
                 bg=UI.CARD, fg=UI.MUTED, font=_f(8), wraplength=200,
                 justify="left").pack(anchor="w", pady=(3, 8))
        ttk.Button(box, text="Créer un dossier", style="Accent.TButton",
                   command=self._wc_tender_kit_dialog).pack(anchor="w")
        return
    for kit in kits:
        row = tk.Frame(holder.body, bg=UI.CARD, cursor="hand2",
                       highlightbackground=UI.BORDER, highlightthickness=1)
        row.pack(fill="x", padx=2, pady=2)
        box = tk.Frame(row, bg=UI.CARD)
        box.pack(fill="x", padx=9, pady=6)
        tk.Label(box, text=_elide(kit.get("title", "Appel d'offres"), 30),
                 bg=UI.CARD, fg=UI.TEXT, font=_f(8, True), anchor="w").pack(
                     anchor="w")
        meta = "%s · %s · %d pièce(s)" % (
            kit.get("buyer") or "Acheteur non précisé",
            model.fr_date(kit.get("deadline")) or "sans date limite",
            len(kit.get("doc_ids") or []))
        tk.Label(box, text=meta, bg=UI.CARD, fg=UI.MUTED, font=_f(7),
                 anchor="w", wraplength=200, justify="left").pack(anchor="w")
        for widget in (row, box, *box.winfo_children()):
            widget.bind("<Button-1>", lambda e, k=kit: _wc_open_kit(self, k))


def _wc_open_kit(self, kit):
    win, body, footer = self._form_window(
        kit.get("title", "Dossier d'appel d'offres"),
        "Les pièces à produire pour ce marché", 760, 600,
        "pencil", UI.PURPLE)
    tk.Label(body, text=("Acheteur : %s · Référence : %s · Date limite : %s"
                         % (kit.get("buyer") or "—", kit.get("reference") or "—",
                            model.fr_date(kit.get("deadline")) or "—")),
             bg=UI.BG, fg=UI.MUTED, font=_f(8)).pack(anchor="w", pady=(0, 6))
    holder = UI.ScrollFrame(body, bg=UI.CARD, pad=2)
    holder.pack(fill="both", expand=True)
    docs = [wc.get(self.dossier, doc_id) for doc_id in (kit.get("doc_ids") or [])]
    docs = [doc for doc in docs if doc]
    for doc in docs:
        row = tk.Frame(holder.body, bg=UI.CARD, highlightbackground=UI.BORDER,
                       highlightthickness=1)
        row.pack(fill="x", padx=2, pady=2)
        left = tk.Frame(row, bg=UI.CARD)
        left.pack(side="left", fill="x", expand=True, padx=8, pady=5)
        tk.Label(left, text=_elide(doc.get("title", "Document"), 60),
                 bg=UI.CARD, fg=UI.TEXT, font=_f(8, True), anchor="w").pack(
                     anchor="w")
        tk.Label(left, text="%s · %s" % (doc.get("status", "Brouillon"),
                                         _short_date(doc.get("updated"))),
                 bg=UI.CARD, fg=UI.MUTED, font=_f(7)).pack(anchor="w")

        def open_doc(did=doc.get("id")):
            win.destroy()
            self._wc_open_doc(did)

        ttk.Button(row, text="Ouvrir", style="Ghost.TButton",
                   command=open_doc).pack(side="right", padx=6)
    ttk.Button(footer, text="Fermer", style="Accent.TButton",
               command=win.destroy).pack(side="right", padx=14, pady=10)
    ttk.Button(footer, text="Exporter le dossier (PDF)",
               style="Ghost.TButton",
               command=lambda: _wc_export_kit(self, kit)).pack(
                   side="right", padx=4, pady=10)
    ttk.Button(footer, text="Classeur Tableur",
               style="Ghost.TButton",
               command=lambda: _wc_kit_gridcraft(self, kit)).pack(
                   side="left", padx=(14, 4), pady=10)
    ttk.Button(footer, text="Présentation Présentation",
               style="Ghost.TButton",
               command=lambda: _wc_kit_deckcraft(self, kit)).pack(
                   side="left", padx=4, pady=10)
    return win


def _wc_kit_gridcraft(self, kit):
    """Crée le classeur Tableur du dossier (checklist, prix, planning)."""
    try:
        import gridcraft as gc
        book = gc.create(self.dossier,
                         name="Dossier AO — %s" % kit.get("title", ""),
                         template="appel_offres")
        self.toast("Classeur Tableur créé : %s." % book.get("name", ""), "ok")
    except Exception as exc:
        messagebox.showerror("Classeur Tableur", str(exc), parent=self.root)


def _wc_kit_deckcraft(self, kit):
    """Crée la présentation de soutenance Présentation du dossier."""
    try:
        import deckcraft as dc
        deck = dc.create(self.dossier, "Réponse à appel d'offres",
                         title="Soutenance — %s" % kit.get("title", ""))
        dc.resolve_deck(deck, self.dossier)
        dc.save(self.dossier, deck)
        self.toast("Présentation créée : %s." % deck.get("title", ""), "ok")
    except Exception as exc:
        messagebox.showerror("Présentation", str(exc), parent=self.root)


def _wc_export_kit(self, kit):
    """Écrit toutes les pièces du dossier en PDF dans un folder choisi."""
    folder = filedialog.askdirectory(
        parent=self.root, title="Dossier de destination de l'appel d'offres")
    if not folder:
        return
    docs = [wc.get(self.dossier, doc_id)
            for doc_id in (kit.get("doc_ids") or [])]
    docs = [doc for doc in docs if doc]
    if not docs:
        self.toast("Ce dossier ne contient aucune pièce.", "error")
        return
    written = 0
    try:
        for index, doc in enumerate(docs, 1):
            safe = re.sub(r"[^0-9A-Za-zÀ-ÿ _-]+", "-",
                          doc.get("title", "Piece")).strip(" -")
            path = os.path.join(folder, "%02d - %s.pdf" % (index, safe[:90]))
            wc.export_pdf(doc, self.dossier, path)
            written += 1
        lines = [
            "DOSSIER D'APPEL D'OFFRES — %s" % kit.get("title", ""),
            "Acheteur : %s" % (kit.get("buyer") or "—"),
            "Référence : %s" % (kit.get("reference") or "—"),
            "Date limite : %s" % (kit.get("deadline") or "—"),
            "",
            "Pièces du dossier :",
        ]
        for index, doc in enumerate(docs, 1):
            lines.append("  %02d. %s" % (index, doc.get("title", "")))
        with open(os.path.join(folder, "00 - Checklist du dossier.txt"),
                  "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        self.toast("%d pièce(s) exportée(s) dans %s." % (written, folder), "ok")
        try:
            if os.name == "nt":
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            pass
    except Exception as exc:
        messagebox.showerror("Export du dossier", str(exc), parent=self.root)


def _wc_tender_kit_dialog(self):
    win, body, footer = self._form_window(
        "Nouveau dossier d'appel d'offres",
        "Document génère toutes les pièces de la réponse", 820, 620,
        "pencil", UI.PURPLE)
    form = tk.Frame(body, bg=UI.CARD, highlightbackground=UI.BORDER,
                    highlightthickness=1)
    form.pack(fill="x")
    fields = tk.Frame(form, bg=UI.CARD)
    fields.pack(fill="x", padx=12, pady=10)
    for col in (0, 1):
        fields.grid_columnconfigure(col, weight=1)
    title_var = tk.StringVar(value="")
    buyer_var = tk.StringVar(value="")
    ref_var = tk.StringVar(value="")
    deadline_var = tk.StringVar(value="")
    vars_ = (("title", title_var), ("buyer", buyer_var),
             ("reference", ref_var), ("deadline", deadline_var))
    labels = {"title": "Intitulé du dossier *", "buyer": "Acheteur / pouvoir adjudicateur",
              "reference": "Référence du marché", "deadline": "Date limite (JJ/MM/AAAA)"}
    for index, (key, var) in enumerate(vars_):
        row, col = divmod(index, 2)
        tk.Label(fields, text=labels[key], bg=UI.CARD, fg=UI.MUTED,
                 font=_f(8, True)).grid(row=row * 2, column=col, sticky="w",
                                        padx=8, pady=(6, 0))
        entry = ttk.Entry(fields, textvariable=var, font=_f(9))
        entry.grid(row=row * 2 + 1, column=col, sticky="ew", padx=8, pady=(1, 2))
    tk.Label(form, text=("Pièces générées : lettre de soumission, acte "
                         "d'engagement, mémoire technique, présentation de la "
                         "société, références, CV, attestations, bordereau des "
                         "prix et planning."),
             bg=UI.CARD_ALT, fg=UI.MUTED, font=_f(8), anchor="w", justify="left",
             wraplength=740, padx=12, pady=6).pack(fill="x")

    def create():
        title = title_var.get().strip()
        if not title:
            messagebox.showwarning("Dossier d'appel d'offres",
                                   "Donnez un intitulé au dossier.", parent=win)
            return
        deadline = ""
        raw = deadline_var.get().strip()
        if raw:
            parsed = UI.parse_date(raw)
            if not parsed:
                messagebox.showwarning("Date limite",
                                       "Date invalide : utilisez JJ/MM/AAAA.",
                                       parent=win)
                return
            deadline = parsed.isoformat()
        wc.create_tender_kit(self.dossier, title=title,
                             buyer=buyer_var.get().strip(),
                             reference=ref_var.get().strip(),
                             deadline=deadline)
        win.destroy()
        self._wc_state["libtab"] = "tenders"
        self._render_content()
        self.toast("Dossier d'appel d'offres créé : %d pièces."
                   % len(wc.TENDER_TEMPLATE_IDS), "ok")

    ttk.Button(footer, text="Créer le dossier", style="Accent.TButton",
               command=create).pack(side="right", padx=14, pady=10)
    ttk.Button(footer, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", pady=10)
    return win


def _wc_brand_dialog(self):
    brand = wc.brand_settings(self.dossier)
    win, body, footer = self._form_window(
        "Charte graphique Document",
        "Police, couleurs, logo et en-tête repris par tous les documents",
        820, 660, "pencil", UI.ORANGE)
    form = tk.Frame(body, bg=UI.CARD, highlightbackground=UI.BORDER,
                    highlightthickness=1)
    form.pack(fill="both", expand=True)
    form.grid_columnconfigure(1, weight=1)
    vars_ = {}
    rows = [
        ("font", "Police", wc.FONT_CHOICES, brand.get("font")),
        ("base_size", "Taille de base", wc.SIZE_CHOICES,
         str(brand.get("base_size") or 10.5)),
        ("margin_mm", "Marges (mm)", ["15", "20", "25", "30"],
         str(brand.get("margin_mm") or 20)),
    ]
    style_labels = [label for _key, label in wc.HEADER_STYLES]
    style_map = {label: key for key, label in wc.HEADER_STYLES}
    current_style = next((label for key, label in wc.HEADER_STYLES
                          if key == brand.get("header_style")), style_labels[0])
    for row, (key, label, values, value) in enumerate(rows):
        tk.Label(form, text=label, bg=UI.CARD, fg=UI.MUTED,
                 font=_f(8, True)).grid(row=row, column=0, sticky="w",
                                        padx=12, pady=(8, 0))
        var = tk.StringVar(value=value)
        combo = ttk.Combobox(form, textvariable=var, values=values,
                             state="readonly", font=_f(9), width=40)
        combo.grid(row=row, column=1, sticky="ew", padx=12, pady=(8, 0))
        vars_[key] = var
    tk.Label(form, text="Style d'en-tête", bg=UI.CARD, fg=UI.MUTED,
             font=_f(8, True)).grid(row=3, column=0, sticky="w", padx=12,
                                    pady=(8, 0))
    style_var = tk.StringVar(value=current_style)
    ttk.Combobox(form, textvariable=style_var, values=style_labels,
                 state="readonly", font=_f(9), width=40).grid(
                     row=3, column=1, sticky="ew", padx=12, pady=(8, 0))
    tk.Label(form, text="Couleur d'accent", bg=UI.CARD, fg=UI.MUTED,
             font=_f(8, True)).grid(row=4, column=0, sticky="w", padx=12,
                                    pady=(8, 0))
    accent_row = tk.Frame(form, bg=UI.CARD)
    accent_row.grid(row=4, column=1, sticky="ew", padx=12, pady=(8, 0))
    accent_var = tk.StringVar(value=brand.get("accent") or "#14263D")
    swatch = tk.Frame(accent_row, bg=accent_var.get(), width=26, height=20,
                      highlightbackground=UI.BORDER, highlightthickness=1)
    swatch.pack(side="left")
    entry = ttk.Entry(accent_row, textvariable=accent_var, font=_f(9), width=12)
    entry.pack(side="left", padx=6)

    def pick_colour():
        value = colorchooser.askcolor(color=accent_var.get(), parent=win,
                                      title="Couleur d'accent")[1]
        if value:
            accent_var.set(value)
            swatch.configure(bg=value)

    ttk.Button(accent_row, text="Choisir…", style="Ghost.TButton",
               command=pick_colour).pack(side="left")
    logo_var = tk.StringVar(value=brand.get("logo_path") or "")
    show_logo_var = tk.BooleanVar(value=bool(brand.get("show_logo", True)))
    tk.Label(form, text="Logo", bg=UI.CARD, fg=UI.MUTED,
             font=_f(8, True)).grid(row=5, column=0, sticky="w", padx=12,
                                    pady=(8, 0))
    logo_row = tk.Frame(form, bg=UI.CARD)
    logo_row.grid(row=5, column=1, sticky="ew", padx=12, pady=(8, 0))
    ttk.Checkbutton(logo_row, text="Afficher le logo dans l'en-tête",
                    variable=show_logo_var).pack(side="left")
    tk.Label(logo_row, text=os.path.basename(logo_var.get()) or "logo de la société",
             bg=UI.CARD, fg=UI.MUTED, font=_f(7)).pack(side="left", padx=8)

    def choose_logo():
        path = filedialog.askopenfilename(
            parent=win, title="Logo de la société",
            filetypes=[("Images", "*.png *.jpg *.jpeg"), ("Tous", "*.*")])
        if path:
            logo_var.set(path)

    ttk.Button(logo_row, text="Choisir…", style="Ghost.TButton",
               command=choose_logo).pack(side="right")
    header_var = tk.StringVar(value=brand.get("header") or "{{societe.nom}}")
    note_var = tk.StringVar(value=brand.get("header_note") or "")
    footer_var = tk.StringVar(value=brand.get("footer") or "")
    for row, (label, var) in enumerate((("En-tête", header_var),
                                        ("Sous-titre d'en-tête", note_var),
                                        ("Pied de page", footer_var)), start=6):
        tk.Label(form, text=label, bg=UI.CARD, fg=UI.MUTED,
                 font=_f(8, True)).grid(row=row, column=0, sticky="w", padx=12,
                                        pady=(8, 0))
        ttk.Entry(form, textvariable=var, font=_f(9)).grid(
            row=row, column=1, sticky="ew", padx=12, pady=(8, 0))
    tk.Label(form, text=("Les champs {{societe.nom}}, {{societe.adresse}}, "
                         "{{societe.cpville}}, {{societe.siret}} sont remplacés "
                         "à l'édition. La police et la taille s'appliquent à "
                         "l'éditeur, au PDF et au .docx."),
             bg=UI.CARD_ALT, fg=UI.MUTED, font=_f(8), justify="left",
             wraplength=740, anchor="w", padx=12, pady=6).grid(
                 row=9, column=0, columnspan=2, sticky="ew", pady=(10, 0))

    def save():
        try:
            size = float(str(vars_["base_size"].get()).replace(",", "."))
        except ValueError:
            size = 10.5
        try:
            margin = int(vars_["margin_mm"].get())
        except ValueError:
            margin = 20
        wc.save_brand_settings(self.dossier, {
            "font": vars_["font"].get(),
            "base_size": size,
            "margin_mm": margin,
            "header_style": style_map.get(style_var.get(), "band"),
            "accent": accent_var.get(),
            "logo_path": logo_var.get(),
            "show_logo": bool(show_logo_var.get()),
            "header": header_var.get(),
            "header_note": note_var.get(),
            "footer": footer_var.get(),
        })
        if messagebox.askyesno(
                "Charte Document",
                "Appliquer cette charte à tous les documents Document "
                "existants (hors archives) ?", parent=win):
            count = wc.apply_brand_to_all(self.dossier)
            self.toast("Charte appliquée à %d document(s)." % count, "ok")
        else:
            self.toast("Charte enregistrée pour les nouveaux documents.", "ok")
        win.destroy()
        self._render_content()

    ttk.Button(footer, text="Enregistrer la charte", style="Accent.TButton",
               command=save).pack(side="right", padx=14, pady=10)
    ttk.Button(footer, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", pady=10)
    return win


def _wc_new_dialog(self, template_id=None):
    state = self._wc_state
    selected = {"id": template_id or state.get("selected_template") or "lettre"}
    win = tk.Toplevel(self.root)
    win.title("Nouveau document — Document")
    win.configure(bg=UI.CARD)
    win.transient(self.root)
    win.grab_set()
    top = tk.Frame(win, bg=UI.NAVY, height=54)
    top.pack(fill="x")
    tk.Label(top, text="Nouveau document", bg=UI.NAVY, fg=UI.WHITE,
             font=_f(13, True)).pack(side="left", padx=16, pady=12)
    tk.Label(top, text="Modèles, contrats, relances et courriers", bg=UI.NAVY,
             fg="#9DB3C9", font=_f(8)).pack(side="left", padx=8)
    body = tk.Frame(win, bg=UI.CARD)
    body.pack(fill="both", expand=True, padx=12, pady=10)
    body.grid_columnconfigure(1, weight=1)
    body.grid_rowconfigure(0, weight=1)
    left = tk.Frame(body, bg=UI.CARD)
    left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
    left.configure(width=160)
    left.grid_propagate(False)
    category = tk.StringVar(value="Tous")
    for label in wc.CATEGORIES:
        b = tk.Label(left, text=label, bg=UI.ORANGE_SOFT if label == "Tous" else UI.CARD,
                     fg=UI.ORANGE_DARK if label == "Tous" else UI.TEXT,
                     font=_f(8, label == "Tous"), padx=8, pady=6, anchor="w",
                     cursor="hand2")
        b.pack(fill="x", pady=1)
        b.bind("<Button-1>", lambda e, value=label: _select_cat(value))
    center = tk.Frame(body, bg=UI.CARD)
    center.grid(row=0, column=1, sticky="nsew", padx=4)
    center.grid_rowconfigure(0, weight=1)
    center.grid_columnconfigure(0, weight=1)
    holder = UI.ScrollFrame(center, bg=UI.CARD, pad=0)
    holder.grid(row=0, column=0, sticky="nsew")
    right = tk.Frame(body, bg=UI.CARD_ALT, width=270)
    right.grid(row=0, column=2, sticky="ns", padx=(8, 0))
    right.grid_propagate(False)
    tk.Label(right, text="Aperçu", bg=UI.CARD_ALT, fg=UI.TEXT,
             font=_f(10, True)).pack(anchor="w", padx=12, pady=(10, 2))
    preview = tk.Text(right, width=34, height=20, bg=UI.CARD_ALT, fg=UI.TEXT,
                      relief="flat", font=_f(8), wrap="word", padx=10, pady=2)
    preview.pack(fill="both", expand=True, padx=8, pady=(0, 4))
    preview.configure(state="disabled")
    footer = tk.Frame(win, bg=UI.CARD)
    footer.pack(fill="x", padx=12, pady=(0, 12))
    tk.Label(footer, text="Tiers :", bg=UI.CARD, fg=UI.MUTED, font=_f(8)).pack(side="left")
    partner_names = _wc_partner_names(self)
    default_partner = next((p.get("id") for p in self.dossier.partners
                            if p.get("kind") == "customer" and p.get("active_state", 0) == 0), "")
    default_label = next((key for key, value in self._wc_partner_map.items()
                          if value == default_partner), "Aucun")
    partner_var = tk.StringVar(value=default_label)
    partner_combo = ttk.Combobox(footer, textvariable=partner_var, values=partner_names,
                                 state="readonly", font=_f(8), width=28)
    partner_combo.pack(side="left", padx=(4, 12))
    tk.Label(footer, text="Pièce :", bg=UI.CARD, fg=UI.MUTED, font=_f(8)).pack(side="left")
    doc_names = _wc_document_names(self, default_partner)
    doc_var = tk.StringVar(value="Aucune")
    doc_combo = ttk.Combobox(footer, textvariable=doc_var, values=doc_names,
                             state="readonly", font=_f(8), width=32)
    doc_combo.pack(side="left", padx=4)
    tk.Label(footer, text="Contact :", bg=UI.CARD, fg=UI.MUTED, font=_f(8)).pack(side="left")
    contact_values, contact_map = _wc_contact_choices(self, default_partner)
    contact_state = {"map": contact_map}
    contact_var = tk.StringVar(value=contact_values[0] if contact_values else "Aucun contact")
    contact_combo = ttk.Combobox(footer, textvariable=contact_var, values=contact_values,
                                 state="readonly", font=_f(8), width=24)
    contact_combo.pack(side="left", padx=4)
    create_btn = ttk.Button(footer, text="Créer le document", style="Accent.TButton")
    create_btn.pack(side="right")
    ttk.Button(footer, text="Annuler", style="Ghost.TButton", command=win.destroy).pack(
        side="right", padx=8)
    cards = []
    current_cat = {"value": "Tous"}

    def refresh_preview():
        template = wc.TEMPLATE_BY_ID.get(selected["id"])
        if not template:
            text = "Document vierge.\n\nCommencez à écrire ou insérez des champs de fusion."
        else:
            partner = self.dossier.partner(self._wc_partner_map.get(partner_var.get(), ""))
            linked = self.dossier.doc(self._wc_document_map.get(doc_var.get(), ""))
            paragraphs = wc.resolve_paragraphs(template["paragraphs"], self.dossier,
                                               linked, partner, {},
                                               contact_id=contact_state["map"].get(
                                                   contact_var.get(), ""))
            text = "\n".join(wc.paragraph_text(p) for p in paragraphs)
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        preview.insert("1.0", text[:2200])
        preview.configure(state="disabled")

    def select_card(tid, card):
        selected["id"] = tid
        for other in cards:
            active = other is card
            other.configure(highlightbackground=UI.ORANGE if active else UI.BORDER,
                            bg=UI.ORANGE_SOFT if active else UI.CARD)
            for child in other.winfo_children():
                try:
                    if isinstance(child, tk.Frame):
                        child.configure(bg=UI.ORANGE_SOFT if active else UI.CARD)
                        for sub in child.winfo_children():
                            sub.configure(bg=UI.ORANGE_SOFT if active else UI.CARD)
                    else:
                        child.configure(bg=UI.ORANGE_SOFT if active else UI.CARD)
                except tk.TclError:
                    pass
        refresh_preview()

    def build_cards():
        clear = UI.clear
        clear(holder.body)
        cards.clear()
        templates = [{"id": "__blank__", "name": "Document vierge", "category": "Tous",
                      "description": "Page A4 sans en-tête, à composer librement.",
                      "kind": "document"}] + [dict(t) for t in wc.TEMPLATES]
        for template in templates:
            if current_cat["value"] != "Tous" and template.get("category") != current_cat["value"]:
                continue
            card = tk.Frame(holder.body, bg=UI.CARD, highlightbackground=UI.BORDER,
                            highlightthickness=1, cursor="hand2")
            card.pack(fill="x", padx=3, pady=3)
            card._wc_tid = template["id"]
            head = tk.Frame(card, bg=UI.CARD)
            head.pack(fill="x", padx=10, pady=(7, 1))
            tk.Label(head, text=template["name"], bg=UI.CARD, fg=UI.TEXT,
                     font=_f(9, True), anchor="w").pack(side="left")
            tk.Label(head, text=template.get("category", ""), bg=UI.CARD,
                     fg=UI.MUTED, font=_f(7)).pack(side="right")
            tk.Label(card, text=template.get("description", ""), bg=UI.CARD, fg=UI.MUTED,
                     font=_f(8), anchor="w", justify="left", wraplength=430).pack(
                anchor="w", padx=10, pady=(0, 7))
            for widget in (card, head, *head.winfo_children(), *card.winfo_children()):
                widget.bind("<Button-1>", lambda e, tid=template["id"], c=card: select_card(tid, c))
                widget.bind("<Double-1>", lambda e, tid=template["id"]: create(tid))
            cards.append(card)
        if cards:
            target = next((card for card in cards
                           if getattr(card, "_wc_tid", "") == selected.get("id")), cards[0])
            select_card(getattr(target, "_wc_tid", "lettre"), target)

    def _select_cat(value):
        current_cat["value"] = value
        for child in left.winfo_children():
            active = str(child.cget("text")) == value
            child.configure(bg=UI.ORANGE_SOFT if active else UI.CARD,
                            fg=UI.ORANGE_DARK if active else UI.TEXT,
                            font=_f(8, active))
        build_cards()

    def create(tid=None):
        tid = tid or selected["id"]
        partner_id = self._wc_partner_map.get(partner_var.get(), "")
        document_id = self._wc_document_map.get(doc_var.get(), "")
        contact_id = contact_state["map"].get(contact_var.get(), "")
        if tid == "__blank__":
            doc = wc.add_blank(self.dossier, "document", "Document sans titre")
            doc["partner_id"] = partner_id
            doc["contact_id"] = contact_id
            doc["document_id"] = document_id
            wc.save_document(self.dossier, doc["id"], action="Création")
        else:
            doc = wc.create_from_template(self.dossier, tid, partner_id, document_id,
                                          resolve_now=True, contact_id=contact_id)
        state["selected_template"] = tid if tid != "__blank__" else "lettre"
        win.destroy()
        self._wc_open_doc(doc.get("id"))
        self.toast("Document créé depuis « %s »." % (
            wc.TEMPLATE_BY_ID.get(tid, {}).get("name", "Document vierge")))

    create_btn.configure(command=create)
    bindings = sorted({t.get("category", "") for t in wc.TEMPLATES if t.get("category")})
    build_cards()
    refresh_preview()
    def partner_changed(_event=None):
        partner_id = self._wc_partner_map.get(partner_var.get(), "")
        doc_combo.configure(values=_wc_document_names(self, partner_id))
        doc_var.set("Aucune")
        values, mapping = _wc_contact_choices(self, partner_id)
        contact_state["map"] = mapping
        contact_combo.configure(values=values)
        contact_var.set(values[0] if values else "Aucun contact")
        refresh_preview()

    partner_combo.bind("<<ComboboxSelected>>", partner_changed)
    doc_combo.bind("<<ComboboxSelected>>", lambda e: refresh_preview())
    win.bind("<Escape>", lambda e: win.destroy())
    self._center(win, 1050, 680)
    win.after(60, lambda: preview.focus_set())


def _wc_duplicate(self, doc_id):
    if not doc_id:
        return
    self._wc_autosave()
    copy_doc = wc.duplicate(self.dossier, doc_id)
    if copy_doc:
        self._wc_open_doc(copy_doc.get("id"))
        self.toast("Document dupliqué.")


def _wc_delete(self, doc_id):
    doc = wc.get(self.dossier, doc_id)
    if not doc:
        return
    if not messagebox.askyesno("Supprimer le document",
                               "Supprimer « %s » ? Cette action est définitive." %
                               doc.get("title", ""), parent=self.root):
        return
    if doc_id == self._wc_state.get("doc_id"):
        self._wc_state["doc_id"] = None
    wc.delete(self.dossier, doc_id)
    self._render_content()
    self.toast("Document supprimé.")


def _wc_archive(self, doc_id):
    if not doc_id:
        return
    wc.archive(self.dossier, doc_id)
    if doc_id == self._wc_state.get("doc_id"):
        self._wc_state["doc_id"] = None
    self._render_content()
    self.toast("Document archivé.")


def _wc_save_as_model(self):
    doc = _wc_doc(self)
    if not doc:
        return
    self._wc_save(silent=True)
    title = simpledialog.askstring("Enregistrer comme modèle", "Nom du modèle :",
                                    initialvalue="Modèle — " + doc.get("title", ""),
                                    parent=self.root)
    if not title:
        return
    copy_doc = wc.duplicate(self.dossier, doc.get("id"))
    if not copy_doc:
        return
    copy_doc["kind"] = "modele"
    copy_doc["title"] = title
    copy_doc["status"] = "Brouillon"
    # Le modèle conserve les champs de fusion non résolus : on ne peut pas les
    # reconstituer après fusion, donc on repart du modèle d'origine quand il
    # existe, sinon le document est conservé tel quel.
    if doc.get("template_id") and doc.get("template_id") in wc.TEMPLATE_BY_ID:
        copy_doc["paragraphs"] = copy.deepcopy(wc.TEMPLATE_BY_ID[doc["template_id"]]["paragraphs"])
    wc.save_document(self.dossier, copy_doc["id"], action="Enregistré comme modèle")
    self._wc_open_doc(copy_doc["id"])
    self.toast("Modèle enregistré.")


# ---------------------------------------------------------------------------
# export et aperçu
# ---------------------------------------------------------------------------
def _wc_export_dialog(self, doc):
    if not doc:
        return
    menu = tk.Menu(self.root, tearoff=0, font=_f(9))
    menu.add_command(label="PDF (.pdf)", command=lambda: self._wc_export_pdf(doc))
    menu.add_command(label="Word (.docx)", command=lambda: self._wc_export_docx(doc))
    menu.add_command(label="Page HTML (.html)", command=lambda: self._wc_export_other(doc, "html"))
    menu.add_command(label="Texte (.txt)", command=lambda: self._wc_export_other(doc, "txt"))
    menu.add_command(label="Markdown (.md)", command=lambda: self._wc_export_other(doc, "md"))
    try:
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
    finally:
        menu.grab_release()


def _wc_export_pdf(self, doc=None):
    doc = doc or _wc_doc(self)
    if not doc:
        return
    self._wc_save(silent=True)
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter le document en PDF",
        defaultextension=".pdf", initialfile=wc.default_filename(doc, ".pdf"),
        filetypes=[("PDF", "*.pdf"), ("Tous les fichiers", "*.*")])
    if not path:
        return
    self._wc_export_to(path, "pdf", doc)
    self.toast("PDF exporté.")


def _wc_export_docx(self, doc=None):
    doc = doc or _wc_doc(self)
    if not doc:
        return
    self._wc_save(silent=True)
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter le document en Word",
        defaultextension=".docx", initialfile=wc.default_filename(doc, ".docx"),
        filetypes=[("Document Word", "*.docx"), ("Tous les fichiers", "*.*")])
    if not path:
        return
    self._wc_export_to(path, "docx", doc)
    self.toast("Document Word exporté.")


def _wc_export_other(self, doc, kind):
    if not doc:
        return
    self._wc_save(silent=True)
    ext = {"html": ".html", "txt": ".txt", "md": ".md"}.get(kind, ".txt")
    path = filedialog.asksaveasfilename(
        parent=self.root, title="Exporter le document",
        defaultextension=ext, initialfile=wc.default_filename(doc, ext),
        filetypes=[("Tous les fichiers", "*.*")])
    if not path:
        return
    self._wc_export_to(path, kind, doc)
    self.toast("Document exporté.")


def _wc_export_to(self, path, kind, doc=None):
    doc = doc or _wc_doc(self)
    if not doc:
        return None
    if kind == "pdf":
        return wc.export_pdf(doc, self.dossier, path)
    if kind == "docx":
        return wc.export_docx(doc, self.dossier, path)
    if kind == "html":
        return wc.export_html(doc, self.dossier, path)
    if kind == "md":
        return wc.export_text(doc, self.dossier, path, markdown=True)
    return wc.export_text(doc, self.dossier, path)


def _wc_preview(self, doc=None):
    doc = doc or _wc_doc(self)
    if not doc:
        return
    self._wc_save(silent=True)
    pages = wc.build_preview_pages(doc, self.dossier)
    linked = wc.linked_document(doc, self.dossier)
    win = tk.Toplevel(self.root)
    win.title("Aperçu — Document")
    win.configure(bg="#E9EDF2")
    win.transient(self.root)
    win.grab_set()
    top = tk.Frame(win, bg=UI.NAVY, height=52)
    top.pack(fill="x")
    tk.Label(top, text="Aperçu avant impression", bg=UI.NAVY, fg=UI.WHITE,
             font=_f(11, True)).pack(side="left", padx=14, pady=10)
    hint = tk.Label(top, text="", bg=UI.NAVY, fg="#8FA9C2", font=_f(7))
    hint.pack(side="left", padx=10)
    UI.icon_button(top, "close", win.destroy, "Fermer", size=30, bg=UI.NAVY,
                   fg="#B9C9D9").pack(side="right", padx=8, pady=7)
    canvas = tk.Canvas(win, bg="#E9EDF2", highlightthickness=0)
    canvas.pack(fill="both", expand=True, padx=18, pady=12)
    state = {"index": 0, "count": len(pages)}
    nav = tk.Frame(win, bg=UI.CARD)
    nav.pack(fill="x")
    label = tk.Label(nav, text="Page 1 / %d" % len(pages), bg=UI.CARD, fg=UI.MUTED,
                     font=_f(8, True), width=12)
    prev_btn = ttk.Button(nav, text="‹", style="Ghost.TButton", width=3)
    next_btn = ttk.Button(nav, text="›", style="Ghost.TButton", width=3)
    prev_btn.pack(side="left", padx=(12, 0), pady=9)
    label.pack(side="left", padx=6)
    next_btn.pack(side="left")
    join_btn = None
    if linked:
        join_btn = ttk.Button(nav, text="Joindre la pièce liée",
                              style="Ghost.TButton", command=lambda: toggle_linked())
        join_btn.pack(side="left", padx=(18, 0), pady=9)

    def linked_attached():
        return bool(linked and doc.get("attach_linked", True))

    def hint_text():
        if not linked:
            return "A4 · en-tête et pied de page · pagination automatique"
        piece = "%s %s" % (model.doc_type_label(linked.get("type")),
                           linked.get("number") or "")
        piece = piece.strip()
        if linked_attached():
            return "2 documents · courrier + %s" % piece
        return "A4 · %s non jointe" % piece

    def refresh_nav():
        label.configure(text="Page %d / %d" % (state["index"] + 1, state["count"]))
        prev_btn.configure(state="normal" if state["index"] > 0 else "disabled")
        next_btn.configure(state="normal" if state["index"] < state["count"] - 1
                           else "disabled")
        hint.configure(text=hint_text())
        if join_btn is not None:
            joined = linked_attached()
            join_btn.configure(
                text=("Pièce liée jointe — retirer" if joined
                      else "Joindre la pièce liée"),
                style=("Accent.TButton" if joined else "Ghost.TButton"))

    def redraw():
        cw = max(160, canvas.winfo_width() - 36)
        ch = max(200, canvas.winfo_height() - 20)
        scale = max(0.3, min(cw / dd.A4_W, ch / dd.A4_H))
        page = pages[state["index"]]
        if getattr(page, "from_linked_document", False):
            _wc_draw_piece_page(self, canvas, page, scale)
        else:
            self._wc_draw_page(canvas, page, scale)
        refresh_nav()

    def go(delta):
        state["index"] = max(0, min(state["count"] - 1, state["index"] + delta))
        redraw()

    def toggle_linked():
        doc["attach_linked"] = not bool(doc.get("attach_linked", True))
        try:
            self.dossier.save()
        except Exception:
            pass
        pages[:] = wc.build_preview_pages(doc, self.dossier)
        state["count"] = len(pages)
        state["index"] = max(0, min(state["index"], state["count"] - 1))
        redraw()

    prev_btn.configure(command=lambda: go(-1))
    next_btn.configure(command=lambda: go(1))
    canvas.bind("<Configure>", lambda e: redraw())
    canvas.bind("<MouseWheel>", lambda e: go(-1 if e.delta > 0 else 1))
    ttk.Button(nav, text="Exporter PDF", style="Accent.TButton",
               command=lambda: self._wc_export_pdf(doc)).pack(side="right", padx=12, pady=9)
    ttk.Button(nav, text="Imprimer", style="Ghost.TButton",
               command=lambda: self._wc_print_pdf(doc)).pack(side="right", padx=6, pady=9)
    ttk.Button(nav, text="Word (.docx)", style="Ghost.TButton",
               command=lambda: self._wc_export_docx(doc)).pack(side="right", padx=6, pady=9)
    self._center(win, 1060, 900)
    win.after(60, redraw)


def _wc_draw_piece_page(self, canvas, page, scale):
    """Dessine une page d'une pièce commerciale liée (facture, demande de prix…).

    Même composition que l'aperçu d'une pièce EBP : cartes arrondies, tableau,
    montants alignés à droite et logo. Les mots ne sont pas reposés un par un,
    car les ancrages (à droite, au centre) portent déjà la position exacte.
    """
    canvas.delete("all")
    cw = max(1, canvas.winfo_width())
    ch = max(1, canvas.winfo_height())
    w, h = dd.A4_W * scale, dd.A4_H * scale
    x0 = (cw - w) / 2
    y0 = max(6, (ch - h) / 2)
    canvas.create_rectangle(x0 + 5, y0 + 6, x0 + w + 5, y0 + h + 6,
                            fill="#D2DAE4", outline="")
    canvas.create_rectangle(x0, y0, x0 + w, y0 + h, fill=UI.WHITE,
                            outline="#C9D3DF")

    def X(value):
        return x0 + float(value) * scale

    def Y(value):
        return y0 + float(value) * scale

    def rounded(x, y, ww, hh, radius, fill, stroke=None, width=0.6):
        r = max(0.0, min(float(radius), ww / 2.0, hh / 2.0))
        if r <= 0.2:
            canvas.create_rectangle(X(x), Y(y), X(x + ww), Y(y + hh),
                                    fill=fill, outline=stroke or fill,
                                    width=max(0.5, width * scale))
            return
        points = []
        for cx, cy, start, end in ((x + r, y + r, 180, 270),
                                   (x + ww - r, y + r, 270, 360),
                                   (x + ww - r, y + hh - r, 0, 90),
                                   (x + r, y + hh - r, 90, 180)):
            for step in range(7):
                angle = math.radians(start + (end - start) * step / 6.0)
                points.extend((X(cx + r * math.cos(angle)),
                               Y(cy + r * math.sin(angle))))
        canvas.create_polygon(points, fill=fill, outline=stroke or fill,
                              width=max(0.5, width * scale))

    if page.watermark:
        canvas.create_text(x0 + w / 2, y0 + h / 2, text=page.watermark,
                           fill="#E1E8F0", font=_f(max(14, int(50 * scale)), True),
                           angle=30)
    for op in page.ops:
        kind = op.get("op")
        if kind == "rect":
            canvas.create_rectangle(
                X(op["x"]), Y(op["y"]), X(op["x"] + op["w"]), Y(op["y"] + op["h"]),
                fill=op.get("fill") or UI.WHITE,
                outline=op.get("stroke") or op.get("fill") or UI.WHITE,
                width=max(0.5, (op.get("width") or 0.6) * scale))
        elif kind == "round":
            rounded(op["x"], op["y"], op["w"], op["h"], op.get("r", 6),
                    op.get("fill") or UI.WHITE, op.get("stroke"),
                    op.get("width") or 0.6)
        elif kind == "line":
            canvas.create_line(X(op["x1"]), Y(op["y1"]), X(op["x2"]), Y(op["y2"]),
                               fill=op.get("color") or UI.BORDER,
                               width=max(0.5, (op.get("width") or 0.6) * scale))
        elif kind == "text":
            size = max(4, int(round(float(op.get("size", 7)) * scale)))
            canvas.create_text(X(op["x"]), Y(op["y"]), text=op.get("text", ""),
                               fill=op.get("color") or UI.TEXT,
                               font=_f(size, bool(op.get("bold")),
                                       bool(op.get("italic"))),
                               anchor=op.get("anchor", "nw"))
        elif kind == "image":
            box_w = op["w"] * scale
            box_h = op["h"] * scale
            photo = self._load_logo_photo(op.get("path", ""),
                                          max(1, int(box_w)), max(1, int(box_h)))
            if photo is not None:
                px = X(op["x"]) + (box_w - photo.width()) / 2
                py = Y(op["y"]) + (box_h - photo.height()) / 2
                canvas.create_image(px, py, image=photo, anchor="nw")
                canvas._doc_logo = photo


def _wc_draw_page(self, canvas, page, scale):
    canvas.delete("all")
    cw = max(1, canvas.winfo_width())
    ch = max(1, canvas.winfo_height())
    w, h = dd.A4_W * scale, dd.A4_H * scale
    x0 = (cw - w) / 2
    y0 = max(6, (ch - h) / 2)
    canvas.create_rectangle(x0 + 5, y0 + 6, x0 + w + 5, y0 + h + 6,
                            fill="#D2DAE4", outline="")
    canvas.create_rectangle(x0, y0, x0 + w, y0 + h, fill=UI.WHITE, outline="#C9D3DF")

    def X(value):
        return x0 + float(value) * scale

    def Y(value):
        return y0 + float(value) * scale

    if page.watermark:
        canvas.create_text(x0 + w / 2, y0 + h / 2, text=page.watermark,
                           fill="#E1E8F0", font=_f(max(14, int(50 * scale)), True),
                           angle=30)
    fonts = {}
    for op in page.ops:
        kind = op.get("op")
        if kind == "rect":
            canvas.create_rectangle(X(op["x"]), Y(op["y"]), X(op["x"] + op["w"]),
                                    Y(op["y"] + op["h"]), fill=op.get("fill") or UI.WHITE,
                                    outline=op.get("stroke") or op.get("fill") or UI.WHITE)
        elif kind == "line":
            canvas.create_line(X(op["x1"]), Y(op["y1"]), X(op["x2"]), Y(op["y2"]),
                               fill=op.get("color") or UI.BORDER,
                               width=max(0.5, float(op.get("width") or 0.6) * scale))
    # Les mots sont posés un par un : on recalcule leur avance avec la police
    # réellement utilisée par Tk, sinon certains espaces se referment. Les
    # lignes sont regroupées par ordonnée, puis par colonne (en-tête/pied).
    groups = {}
    for op in page.ops:
        if op.get("op") == "text":
            groups.setdefault(round(float(op.get("y", 0)), 1), []).append(op)
    for y, line in groups.items():
        line.sort(key=lambda item: float(item.get("x", 0)))
        runs = []
        current = []
        for op in line:
            if current:
                previous = current[-1]
                prev_width = wc.text_width(previous.get("text", ""),
                                           float(previous.get("size", 7)),
                                           bool(previous.get("bold")))
                if float(op.get("x", 0)) - (float(previous.get("x", 0)) + prev_width) > 20:
                    runs.append(current)
                    current = []
            current.append(op)
        if current:
            runs.append(current)
        for run in runs:
            if not run:
                continue
            measured = []
            for op in run:
                px = max(3, int(round(float(op.get("size", 7)) * scale)))
                key = (px, bool(op.get("bold")), bool(op.get("italic")))
                font = fonts.get(key)
                if font is None:
                    font = tkfont.Font(family="Arial", size=-px,
                                       weight=("bold" if key[1] else "normal"),
                                       slant=("italic" if key[2] else "roman"))
                    fonts[key] = font
                measured.append(font.measure(op.get("text", "")))
            allocated = [wc.text_width(op.get("text", ""), float(op.get("size", 7)),
                                       bool(op.get("bold"))) for op in run]
            original_width = (float(run[-1].get("x", 0)) + allocated[-1]
                              - float(run[0].get("x", 0)))
            actual_width = sum(measured) / max(scale, 0.01)
            first_x = float(run[0].get("x", 0))
            last_x = float(run[-1].get("x", 0)) + allocated[-1]
            shift = 0.0
            if last_x > dd.A4_W - 90 and first_x > dd.A4_W * 0.45:
                shift = original_width - actual_width
            elif abs((first_x + last_x) / 2.0 - dd.A4_W / 2.0) < 30:
                shift = (original_width - actual_width) / 2.0
            x = first_x + shift
            for op, width in zip(run, measured):
                key = (max(3, int(round(float(op.get("size", 7)) * scale))),
                       bool(op.get("bold")), bool(op.get("italic")))
                canvas.create_text(X(x), Y(op.get("y", 0)), text=op.get("text", ""),
                                   fill=op.get("color") or UI.TEXT,
                                   font=fonts[key], anchor=op.get("anchor", "nw"))
                x += width / max(scale, 0.01)


def _wc_print_pdf(self, doc):
    if not doc:
        return
    tmp = os.path.join(tempfile.gettempdir(), wc.default_filename(doc, ".pdf"))
    try:
        wc.export_pdf(doc, self.dossier, tmp)
        if os.name == "nt":
            os.startfile(tmp, "print")
        elif shutil.which("lp"):
            subprocess.Popen(["lp", tmp])
        else:
            self.toast("PDF créé : %s" % tmp, "info")
    except Exception as exc:
        messagebox.showerror("Impression", str(exc), parent=self.root)


def _wc_wordcraft_executable():
    candidates = [shutil.which("wordcraft"), shutil.which("wordcraft.exe")]
    for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("PROGRAMFILES"),
                 os.environ.get("PROGRAMFILES(X86)")):
        if not base:
            continue
        candidates.append(os.path.join(base, "Programs", "ArtCraft", "WordCraft",
                                       "wordcraft.exe"))
        candidates.append(os.path.join(base, "ArtCraft", "WordCraft", "wordcraft.exe"))
        candidates.append(os.path.join(base, "WordCraft", "wordcraft.exe"))
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _wc_open_external(self, doc):
    exe = _wc_wordcraft_executable()
    if not exe:
        messagebox.showinfo("WordCraft",
                            "WordCraft n'est pas installé sur cet ordinateur. Le studio "
                            "intégré reste disponible ; vous pouvez exporter un .docx.",
                            parent=self.root)
        return
    path = os.path.join(tempfile.gettempdir(), wc.default_filename(doc, ".docx"))
    try:
        wc.export_docx(doc, self.dossier, path)
        subprocess.Popen([exe, path])
        self.toast("Document ouvert dans WordCraft.")
    except Exception as exc:
        messagebox.showerror("WordCraft", str(exc), parent=self.root)


def _wc_import_docx(self):
    """Ouvre un document de l'ordinateur, avec rattachement à un tiers."""
    return _wc_open_from_computer(self)


def _wc_open_from_computer(self):
    """Ouvre un fichier Word, texte ou Markdown et l'enregistre dans le dossier.

    Le document peut être rattaché à un client ou à un fournisseur : le lien
    est enregistré dans le document Document, donc dans la base portable.
    """
    path = filedialog.askopenfilename(
        parent=self.root, title="Ouvrir un document de mon ordinateur",
        filetypes=[("Documents Word, texte ou Markdown",
                    "*.docx *.txt *.md *.markdown *.rtf"),
                   ("Document Word", "*.docx"),
                   ("Texte", "*.txt *.md *.markdown"),
                   ("Tous les fichiers", "*.*")])
    if not path:
        return
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".docx", ".txt", ".md", ".markdown", ".rtf"):
        messagebox.showinfo(
            "Format non pris en charge",
            "Document ouvre les fichiers .docx, .txt, .md et .rtf.\n"
            "Pour un PDF, joignez-le plutôt à la fiche du tiers.",
            parent=self.root)
        return
    title = os.path.splitext(os.path.basename(path))[0]
    # Choix du tiers : client ou fournisseur, ou aucun.
    win = tk.Toplevel(self.root)
    win.title("Ouvrir un document")
    win.configure(bg=UI.BG)
    win.transient(self.root)
    win.grab_set()
    tk.Label(win, text="Ouvrir un document", bg=UI.BG, fg=UI.TEXT,
             font=_f(14, True)).pack(anchor="w", padx=18, pady=(16, 2))
    tk.Label(win, text=os.path.basename(path), bg=UI.BG, fg=UI.MUTED,
             font=_f(9, True), wraplength=430, justify="left").pack(anchor="w", padx=18)
    tk.Label(win, text=("Le contenu est enregistré dans la base Gestion Plus. "
                        "Vous pouvez le rattacher à un client ou à un fournisseur."),
             bg=UI.BG, fg=UI.MUTED, font=_f(8), wraplength=440,
             justify="left").pack(anchor="w", padx=18, pady=(2, 10))
    partner_values = ["Aucun"] + [
        "%s — %s · %s" % (p.get("name", ""), p.get("id", ""),
                          "Client" if p.get("kind") == "customer" else "Fournisseur")
        for p in sorted(self.dossier.partners, key=lambda x: str(x.get("name", "")).lower())]
    partner_var = tk.StringVar(value=partner_values[0])
    tk.Label(win, text="Client ou fournisseur lié (facultatif)", bg=UI.BG,
             fg=UI.TEXT, font=_f(8, True)).pack(anchor="w", padx=18)
    combo = ttk.Combobox(win, textvariable=partner_var, values=partner_values,
                         state="readonly", font=_f(9))
    combo.pack(fill="x", padx=18, pady=(3, 10))
    kind_var = tk.StringVar(value="Document")
    tk.Label(win, text="Type de document Document", bg=UI.BG,
             fg=UI.TEXT, font=_f(8, True)).pack(anchor="w", padx=18)
    ttk.Combobox(win, textvariable=kind_var,
                 values=["Document", "Courrier", "Contrat", "Note", "Relance"],
                 state="readonly", font=_f(9)).pack(fill="x", padx=18, pady=(3, 12))
    actions = tk.Frame(win, bg=UI.BG)
    actions.pack(fill="x", padx=18, pady=(2, 16))

    def do_open():
        raw = partner_var.get().strip()
        pid = ""
        if raw and raw != "Aucun" and " — " in raw:
            pid = raw.split(" — ", 1)[1].split(" · ", 1)[0].strip()
        kind = {"Document": "document", "Courrier": "courrier", "Contrat": "contrat",
                "Note": "document", "Relance": "relance"}.get(kind_var.get(), "document")
        try:
            if ext == ".docx":
                paragraphs = wc.import_docx(path)
                doc = wc.add_blank(self.dossier, kind, title)
                doc["paragraphs"] = paragraphs
                doc["template_id"] = ""
            else:
                if ext == ".rtf":
                    text = _read_text_file(path)
                    text = re.sub(r"\\[a-zA-Z]+-?\d* ?|[{}]", "", text)
                else:
                    text = _read_text_file(path)
                doc = wc.create_from_text(self.dossier, title, text, kind=kind,
                                          partner_id=pid, register=True)
            doc["partner_id"] = pid
            doc["source_path"] = path
            doc["source_name"] = os.path.basename(path)
            wc.save_document(self.dossier, doc["id"],
                             action="Ouvert depuis %s" % os.path.basename(path))
        except Exception as exc:
            messagebox.showerror("Ouverture impossible",
                                 "Le fichier n'a pas pu être lu :\n%s" % exc,
                                 parent=win)
            return
        win.destroy()
        self._wc_refresh_library()
        self._wc_open_doc(doc["id"])
        partner = self.dossier.partner(pid) if pid else None
        self.toast("Document ouvert et enregistré" +
                   (" pour %s." % partner.get("name") if partner else " dans la base."))

    ttk.Button(actions, text="Ouvrir et enregistrer", style="Accent.TButton",
               command=do_open).pack(side="right")
    ttk.Button(actions, text="Annuler", style="Ghost.TButton",
               command=win.destroy).pack(side="right", padx=8)
    self._center(win, 540, 330)
    combo.focus_set()


def _read_text_file(path):
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=encoding) as handle:
                return handle.read()
        except (UnicodeDecodeError, LookupError):
            continue
    with open(path, "rb") as handle:
        return handle.read().decode("utf-8", "replace")


# ---------------------------------------------------------------------------
# intégration relances
# ---------------------------------------------------------------------------
def _wc_from_reminder(self, candidate, level, model_name, preview_text, window=None):
    """Crée une relance Document à partir du courrier affiché dans Relances."""
    if not candidate:
        return
    try:
        doc = wc.create_reminder(self.dossier, candidate, model_name, level)
    except Exception:
        doc = wc.create_from_template(
            self.dossier, "relance_%d" % max(1, min(3, int(level))),
            (candidate.get("partner") or {}).get("id", ""), resolve_now=True)
    # Reprend exactement le texte affiché et contrôlé par la personne.
    lines = str(preview_text or "").split("\n")
    paragraphs = []
    for index, line in enumerate(lines):
        paragraphs.append({"style": "body", "align": "left",
                           "runs": [wc.run(line)] if line else []})
    doc["paragraphs"] = paragraphs
    doc["status"] = "Brouillon"
    wc.save_document(self.dossier, doc.get("id"), action="Relance depuis l'échéancier")
    try:
        if window is not None:
            window.destroy()
    except Exception:
        pass
    self._wc_open_doc(doc.get("id"))
    self.toast("Relance ouverte dans Document.")


def wordcraft_shortcut_save(self):
    if self.screen == "wordcraft":
        self._wc_save()
        return True
    return False


def wordcraft_on_close(self):
    if self.screen == "wordcraft" and getattr(self, "_wc_state", None):
        self._wc_autosave()
