"""Application shell: window chrome, navigation, local saving and modals."""

from __future__ import annotations

import ctypes
import os
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

import model
from runtime_paths import VERSION
import theme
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
    SIDEBAR,
    SUBTLE,
    TEXT,
    TOPBAR,
    TOPBAR_LINE,
    TOPBAR_SOFT,
    font,
    label,
)
from widgets import (
    ScrollFrame,
    Tooltip,
    check_row,
    draw_icon,
    icon_button,
    icon_canvas,
)

from pages_actions import build_actions
from pages_audit import build_audit
from pages_bilan import build_bilan
from pages_dashboard import build_dashboard
from pages_dossiers import build_dossiers, new_dossier_dialog, new_diagnostic_dialog
from pages_documents import build_eatonnement, build_opportunite, open_preview, show_generated
from pages_duerp import build_duerp
from pages_guide import build_guide
from pages_matrix import build_matrix
from pages_objectives import build_objectives, objective_dialog
from pages_priority import build_priority
from pages_quality import build_quality
from pages_risks import build_risks, _new_risk

PAGES = {
    "dashboard": ("Tableau de bord", "Vue d’ensemble de votre diagnostic qualité et risques", "dashboard"),
    "dossiers": ("Dossiers & entités", "Plusieurs entreprises, sites, clients ou dossiers fictifs", "folder"),
    "audit": ("Diagnostic qualité", "Observer les pratiques, coter chaque point et documenter les constats", "clipboard"),
    "risks": ("Analyse des risques", "Identifier, coter et maîtriser les risques de la PME", "warning"),
    "priority": ("Risques prioritaires", "Les risques à traiter en premier, selon la maîtrise et la gravité", "star"),
    "matrix": ("Matrice de criticité", "Situer chaque risque selon sa fréquence et sa gravité globale", "matrix"),
    "actions": ("Plan d’actions", "Des améliorations réalistes, avec un responsable et une échéance", "checklist"),
    "duerp": ("DUERP", "Document unique d’évaluation des risques professionnels", "shield"),
    "eatonnement": ("Rapport d’étonnement", "Vos premières observations de terrain, mises en forme", "sparkle"),
    "opportunite": ("Note d’opportunité", "Aider votre responsable à décider : constat, enjeux, préconisations", "document"),
    "objectives": ("Objectifs SMART", "Un résultat, une mesure, des moyens et une échéance", "target"),
    "quality": ("Suivi objectifs & qualité", "Tableau de bord des objectifs et de la progression qualité", "chart"),
    "guide": ("Guide & échelles", "Mode d’emploi, échelles de cotation et référentiels", "book"),
    "bilan": ("Mon bilan", "Ce qui fonctionne, ce qui doit progresser et vos priorités", "document"),
}

BUILDERS = {
    "dashboard": build_dashboard,
    "dossiers": build_dossiers,
    "audit": build_audit,
    "risks": build_risks,
    "priority": build_priority,
    "matrix": build_matrix,
    "actions": build_actions,
    "duerp": build_duerp,
    "eatonnement": build_eatonnement,
    "opportunite": build_opportunite,
    "objectives": build_objectives,
    "quality": build_quality,
    "guide": build_guide,
    "bilan": build_bilan,
}


def _top_duerp_risk(state):
    risks = state.get("duerp", {}).get("risks", [])
    if not risks:
        return None
    return max(risks, key=lambda r: model.duerp_risk_score(r) or 0)["id"]


class PlaceholderEntry(tk.Entry):
    def __init__(self, parent, placeholder: str, **kwargs):
        super().__init__(parent, **kwargs)
        self.placeholder = placeholder
        self.placeholder_color = "#94a3b8"
        self.normal_color = kwargs.get("fg", "#ffffff")
        self._showing = False
        self.bind("<FocusIn>", self._focus_in, add="+")
        self.bind("<FocusOut>", self._focus_out, add="+")
        self._show_placeholder()

    def _show_placeholder(self):
        if not super().get():
            self._showing = True
            self.configure(fg=self.placeholder_color)
            self.insert(0, self.placeholder)

    def _focus_in(self, _event=None):
        if self._showing:
            self.delete(0, "end")
            self.configure(fg=self.normal_color)
            self._showing = False

    def _focus_out(self, _event=None):
        if not super().get():
            self._show_placeholder()

    def real_value(self):
        return "" if self._showing else super().get()


class App:
    def __init__(self, root: tk.Tk, screenshot: str | None = None, start_page: str | None = None, start_duerp_tab: str | None = None):
        self.root = root
        self.shot_path = screenshot
        self.shot_mode = screenshot is not None
        self.workspace = model.demo_workspace() if screenshot else model.load_workspace()
        dossier = model.active_dossier(self.workspace)
        self.state = dossier["state"]
        self.page = start_page if start_page in PAGES else "dashboard"
        self.tabs = [self.page]
        self.history = [self.page]
        self.history_idx = 0
        self.audit = {"theme": None, "status": None, "doc": None, "query": "", "page": 0, "only_active": True}
        self.selected_risk = next((r["id"] for r in self.state["risks"]), None)
        self.risk_query = ""
        self.risk_category = "Toutes"
        self.guide_tab = "start"
        self.matrix_all = False
        self.dirty = False
        self.save_job = None
        self.save_path = model.WORKSPACE_PATH
        self.duerp_tab = start_duerp_tab if start_duerp_tab in ("overview", "evaluation", "actions", "compliance") else "overview"
        self.duerp_query = ""
        self.duerp_severity = "Toutes"
        self.duerp_unit = None
        self.selected_duerp_risk = _top_duerp_risk(self.state)
        self.dossier_query = ""
        self.dossier_filter = "Tous"
        self.show_archived = False
        self.top_save_label = None
        self.top_save_dot = None
        self.status_dirty_label = None
        self.sidebar_dirty_label = None
        self.audit_stats_label = None
        self.toast_label = None
        self.toast_job = None
        self.search_entry = None
        self._search_win = None
        self.dossier_label = None
        self.current_scroll = None

        root.title("Risk Plus — Qualité, risques & DUERP")
        try:
            self.icon_photo = tk.PhotoImage(file=os.path.join(model.BASE_DIR, "assets", "icon.png"))
            root.iconphoto(True, self.icon_photo)
        except tk.TclError:
            self.icon_photo = None
        root.geometry("1440x900")
        root.minsize(1240, 760)
        root.configure(bg=PAGE)
        theme.apply_ttk(root)
        self._build_shell()
        self.render_page()
        if not self.shot_mode and not os.path.exists(model.WORKSPACE_PATH):
            model.save_workspace(self.workspace)
        root.bind("<Control-s>", lambda e: self.save_now(False))
        root.bind("<Control-f>", self._focus_search)
        root.bind("<F1>", lambda e: self.navigate("guide"))
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._install_focus_traversal()

    # ---------------------------------------------------------- keyboard
    FOCUSABLE_CLASSES = {"Entry", "Text", "TCombobox", "TSpinbox", "Spinbox"}

    def _install_focus_traversal(self):
        """Tab moves to the next *visible* input, in reading order.

        Tk's default order is the creation order, which does not match the
        form layout, and a multiline Text inserts a tab character instead of
        leaving the field. Replacing the class bindings fixes both everywhere,
        including dialogs created later.
        """
        for cls in ("Entry", "Text", "TCombobox", "TSpinbox", "Spinbox"):
            self.root.bind_class(cls, "<Tab>", self._focus_next)
            self.root.bind_class(cls, "<Shift-Tab>", self._focus_previous)
            self.root.bind_class(cls, "<ISO_Left_Tab>", self._focus_previous)
        # Also catch Tab when the focus sits on a button or a canvas.
        self.root.bind("<Tab>", self._focus_next, add="+")
        self.root.bind("<Shift-Tab>", self._focus_previous, add="+")
        self.root.bind("<ISO_Left_Tab>", self._focus_previous, add="+")

    def _focus_next(self, event=None):
        return self._move_focus(event.widget if event is not None else None, 1)

    def _focus_previous(self, event=None):
        return self._move_focus(event.widget if event is not None else None, -1)

    def _focusable_widgets(self, widget):
        top = widget.winfo_toplevel()
        found = []

        def walk(node):
            try:
                if not node.winfo_ismapped():
                    return
            except tk.TclError:
                return
            cls = node.winfo_class()
            if cls in App.FOCUSABLE_CLASSES or getattr(node, "_folio_input", False):
                try:
                    state = str(node.cget("state"))
                except tk.TclError:
                    state = "normal"
                if state != "disabled":
                    found.append(node)
            for child in node.winfo_children():
                walk(child)

        walk(top)
        # Reading order: group fields that share a visual row, then left to right.
        found.sort(key=lambda w: (w.winfo_rooty() // 9, w.winfo_rootx()))
        return found

    def _move_focus(self, widget, step):
        if widget is None:
            widget = self.root.focus_get()
        if widget is None:
            return "break"
        widgets = self._focusable_widgets(widget)
        if not widgets:
            return "break"
        if widget not in widgets:
            focused = self.root.focus_get()
            if focused in widgets:
                widget = focused
        try:
            index = widgets.index(widget)
        except ValueError:
            index = -1 if step > 0 else 0
        target = widgets[(index + step) % len(widgets)]
        self._focus_widget(target)
        return "break"

    def _focus_widget(self, widget):
        try:
            widget.focus_set()
        except tk.TclError:
            return
        if isinstance(widget, tk.Text):
            try:
                widget.mark_set("insert", "end-1c")
                widget.see("insert")
            except tk.TclError:
                pass
        elif isinstance(widget, tk.Entry):
            try:
                widget.selection_range(0, "end")
                widget.icursor("end")
            except tk.TclError:
                pass
        self._reveal_widget(widget)

    def _reveal_widget(self, widget):
        """Bring a field reached with Tab into view inside its scroll area."""
        node = widget
        while node is not None:
            if isinstance(node, ScrollFrame):
                try:
                    top = node.canvas.canvasy(0)
                    view = node.canvas.winfo_height()
                    y = widget.winfo_rooty() - node.inner.winfo_rooty()
                    height = widget.winfo_height()
                    inner_height = max(1, node.inner.winfo_height())
                    if y < top + 8 or y + height > top + view - 8:
                        node.canvas.yview_moveto(max(0.0, (y - 24) / inner_height))
                except (tk.TclError, ValueError):
                    pass
                break
            node = node.master
        return "break"

    # -------------------------------------------------------------- shell
    def _build_shell(self):
        root = self.root
        root.grid_rowconfigure(2, weight=1)
        root.grid_columnconfigure(1, weight=1)

        self.topbar = tk.Frame(root, bg=TOPBAR, height=60)
        self.topbar.grid(row=0, column=0, columnspan=2, sticky="nsew")
        self.topbar.grid_propagate(False)
        self._build_topbar()

        self.tabsbar = tk.Frame(root, bg=SUBTLE, height=37)
        self.tabsbar.grid(row=1, column=0, columnspan=2, sticky="nsew")
        self.tabsbar.grid_propagate(False)

        nav_font = tkfont.Font(family=theme.SEMI, size=9)
        longest = max(nav_font.measure(name) for name, _sub, _icon in PAGES.values())
        # The rail widens with the display scale so no navigation label is cut.
        self.sidebar = tk.Frame(root, bg=SIDEBAR, width=max(246, longest + 64))
        self.sidebar.grid(row=2, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        # The rail's children are packed: without this, the frame shrinks to the
        # longest label and the width option is ignored.
        self.sidebar.pack_propagate(False)

        self.main = tk.Frame(root, bg=PAGE)
        self.main.grid(row=2, column=1, sticky="nsew")

        self.statusbar = tk.Frame(root, bg=SUBTLE, height=27)
        self.statusbar.grid(row=3, column=0, columnspan=2, sticky="nsew")
        self.statusbar.grid_propagate(False)
        self._build_statusbar()

        self.page_host = None
        self._build_tabs()
        self._build_sidebar()

    def check_release(self):
        from release_updates import open_update_check

        open_update_check(self.root)

    def _build_topbar(self):
        top = self.topbar
        right = tk.Frame(top, bg=TOPBAR)
        right.pack(side="right", fill="y", padx=(0, 12))
        left = tk.Frame(top, bg=TOPBAR)
        left.pack(side="left", fill="both", expand=True, padx=(14, 0))

        logo = tk.Canvas(left, width=36, height=36, bg=TOPBAR, highlightthickness=0, bd=0)
        logo.pack(side="left", pady=12)
        logo.create_polygon(
            [4, 0, 32, 0, 36, 4, 36, 32, 32, 36, 4, 36, 0, 32, 0, 4],
            smooth=True,
            fill=ORANGE,
            outline="",
        )
        logo.create_text(18, 18, text="R+", font=(theme.SEMI, 12), fill="#ffffff")

        name = tk.Frame(left, bg=TOPBAR)
        name.pack(side="left", padx=(9, 10))
        tk.Label(name, text="Risk Plus", font=(theme.SEMI, 11), bg=TOPBAR, fg="#ffffff", anchor="w").pack(fill="x")
        tk.Label(name, text="QUALITÉ & RISQUES", font=font(7), bg=TOPBAR, fg="#94a3b8", anchor="w").pack(fill="x")

        sep = tk.Frame(left, bg=TOPBAR_LINE, width=1, height=24)
        sep.pack(side="left", padx=(0, 8), pady=18)

        self.quick_btn = icon_button(
            left, "grid", self.open_quick_actions, TOPBAR_SOFT, "#1e293b", "#cbd5e1", 30, "Actions rapides"
        )
        self.quick_btn.pack(side="left")
        icon_button(left, "home", lambda: self.navigate("dashboard"), TOPBAR_SOFT, "#1e293b", "#cbd5e1", 30, "Accueil").pack(side="left")
        self.back_btn = icon_button(left, "arrow_left", self.back, TOPBAR_SOFT, "#1e293b", "#cbd5e1", 28, "Précédent")
        self.back_btn.pack(side="left")
        self.forward_btn = icon_button(left, "arrow_right", self.forward, TOPBAR_SOFT, "#1e293b", "#cbd5e1", 28, "Suivant")
        self.forward_btn.pack(side="left")

        chip = tk.Frame(left, bg=TOPBAR_SOFT, highlightthickness=1, highlightbackground=TOPBAR_LINE)
        chip.pack(side="left", padx=(8, 8), pady=14)
        folder = icon_canvas(chip, "folder", 13, "#94a3b8", TOPBAR_SOFT)
        folder.pack(side="left", padx=(9, 5))
        self.dossier_label = tk.Label(chip, text="Dossier", font=font(9), bg=TOPBAR_SOFT, fg="#e2e8f0")
        self.dossier_label.pack(side="left", padx=(0, 9), pady=5)
        for widget in (chip, folder, self.dossier_label):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda e: self.open_dossier_switcher(), add="+")
        Tooltip(chip, "Changer de dossier")

        search_box = tk.Frame(left, bg=TOPBAR_SOFT, highlightthickness=1, highlightbackground=TOPBAR_LINE)
        search_box.pack(side="left", pady=14)
        icon_canvas(search_box, "search", 14, "#94a3b8", TOPBAR_SOFT).pack(side="left", padx=(9, 3))
        self.search_entry = PlaceholderEntry(
            search_box,
            "Rechercher un dossier, un risque…",
            width=40,
            font=font(9),
            bg=TOPBAR_SOFT,
            fg="#ffffff",
            insertbackground="#ffffff",
            relief="flat",
            bd=0,
        )
        self.search_entry.pack(side="left", padx=(0, 8), pady=5)
        self.search_entry.bind("<Return>", self._global_search)

        # right side
        status = tk.Frame(right, bg=TOPBAR)
        status.pack(side="left", padx=(8, 4))
        self.top_save_dot = tk.Canvas(status, width=8, height=8, bg=TOPBAR, highlightthickness=0)
        self.top_save_dot.pack(side="left")
        self.top_save_dot.create_oval(1, 1, 7, 7, fill=GREEN, outline="")
        self.top_save_label = tk.Label(status, text="Enregistré", font=font(8), bg=TOPBAR, fg="#94a3b8")
        self.top_save_label.pack(side="left", padx=(4, 0))

        icon_button(right, "save", lambda: self.save_now(False), TOPBAR, TOPBAR_SOFT, "#cbd5e1", 30, "Enregistrer (Ctrl+S)").pack(side="left")
        icon_button(right, "download", self.export_report, TOPBAR, TOPBAR_SOFT, "#cbd5e1", 30, "Exporter le rapport").pack(side="left")
        icon_button(right, "help", lambda: self.navigate("guide"), TOPBAR, TOPBAR_SOFT, "#cbd5e1", 30, "Guide & échelles").pack(side="left")
        tk.Button(right, text="Vérifier la mise à jour", font=font(8),
                  command=self.check_release, relief="flat", bg=TOPBAR_SOFT,
                  fg="#ffffff", cursor="hand2").pack(side="left", padx=(6, 0))

        avatar = tk.Canvas(right, width=30, height=30, bg=TOPBAR, highlightthickness=0, cursor="hand2")
        avatar.pack(side="left", padx=(8, 2))
        avatar.create_oval(1, 1, 29, 29, fill=ORANGE, outline="")
        initial = (self.state["meta"].get("etudiant") or "A")[:1].upper()
        avatar.create_text(15, 15, text=initial, font=(theme.SEMI, 9), fill="#ffffff")
        avatar.bind("<Button-1>", lambda e: self.open_dossier_modal(), add="+")
        Tooltip(avatar, "Mon dossier")

    def _build_tabs(self):
        for child in self.tabsbar.winfo_children():
            child.destroy()
        bottom = tk.Frame(self.tabsbar, bg=BORDER, height=1)
        bottom.pack(side="bottom", fill="x")
        holder = tk.Frame(self.tabsbar, bg=SUBTLE)
        holder.pack(side="left", fill="both", expand=True, padx=(14, 0))

        for page in list(self.tabs):
            active = page == self.page
            tab = tk.Frame(holder, bg=CARD if active else SUBTLE, cursor="hand2", highlightthickness=0)
            tab.pack(side="left", padx=(0, 1), fill="y")
            if active:
                tk.Frame(tab, bg=ORANGE, height=2).pack(fill="x")
            inner = tk.Frame(tab, bg=CARD if active else SUBTLE)
            inner.pack(fill="both", expand=True, padx=(12, 6), pady=(5, 5))
            tk.Label(
                inner,
                text=PAGES[page][0],
                font=font(9, active),
                bg=CARD if active else SUBTLE,
                fg=TEXT if active else MUTED,
            ).pack(side="left")
            if page != "dashboard":
                close = tk.Label(inner, text="×", font=font(10), bg=CARD if active else SUBTLE, fg=FAINT, cursor="hand2")
                close.pack(side="left", padx=(8, 0))
                close.bind("<Button-1>", lambda e, p=page: self.close_tab(p), add="+")
                close._is_close = True

            def bind_tab(widget, p=page):
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>", lambda e: self.navigate(p), add="+")
                for child in widget.winfo_children():
                    if getattr(child, "_is_close", False):
                        continue
                    bind_tab(child, p)

            bind_tab(tab)

        plus = icon_button(holder, "plus", lambda: self.navigate("dashboard"), SUBTLE, "#e2e8f0", MUTED, 24, "Nouvel onglet")
        plus.pack(side="left", padx=(6, 0), pady=5)

        right = tk.Frame(self.tabsbar, bg=SUBTLE)
        right.pack(side="right", fill="y", padx=(0, 14))
        if self.page == "duerp":
            duerp = model.compute_duerp(self.state)
            text = f"Effectif · {duerp['effectif']} salariés"
            command = self.open_dossier_modal
        elif self.page == "dossiers":
            active = sum(1 for d in self.workspace.get("dossiers", []) if not d.get("archived"))
            text = f"{active} diagnostics actifs"
            command = lambda: self.navigate("dossiers")
        elif self.page in ("objectives", "quality"):
            objectives = model.compute_objectives(self.state)
            text = f"Objectifs · {objectives['valid']}/{objectives['active']} validés SMART"
            command = lambda: self.navigate("objectives")
        else:
            text = f"Périmètre · {model.scope_summary(self.state)}"
            command = self.open_scope_modal
        scope = theme.button(right, text, command, kind="secondary", size=8)
        scope.configure(pady=2)
        scope.pack(side="right", pady=5)

    # -------------------------------------------------------- quick actions
    def open_quick_actions(self):
        """The “damier” menu of the Gestion Plus shell: a few common actions."""
        current = getattr(self, "_quick_win", None)
        if current is not None and current.winfo_exists():
            self._close_quick()
            return
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.configure(bg=BORDER)
        win.transient(self.root)
        self._quick_win = win

        holder = tk.Frame(win, bg=CARD)
        holder.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(holder, bg=CARD)
        head.pack(fill="x", padx=14, pady=(11, 6))
        tk.Label(head, text="ACTIONS RAPIDES", font=(theme.SEMI, 7), bg=CARD, fg=FAINT, anchor="w").pack(side="left")
        tk.Label(head, text="Échap", font=font(7), bg=CARD, fg=FAINT).pack(side="right")

        actions = [
            ("folder", "Nouveau diagnostic daté", "Conserver l’historique de l’entité", lambda: new_diagnostic_dialog(self)),
            ("warning", "Nouveau risque", "Ouvrir une fiche de cotation", self._quick_new_risk),
            ("target", "Nouvel objectif SMART", "Un résultat mesurable et daté", lambda: objective_dialog(self)),
            ("download", "Exporter le rapport", "Une version imprimable du diagnostic", self.export_report),
            ("book", "Guide & échelles", "Mode d’emploi et barèmes du classeur", lambda: self.navigate("guide")),
            ("folder", "Dossiers & entités", "Changer d’entreprise, de site ou de client", lambda: self.navigate("dossiers")),
        ]

        for icon_name, title, hint, command in actions:
            row = tk.Frame(holder, bg=CARD, cursor="hand2")
            row.pack(fill="x", padx=6, pady=1)
            tile = tk.Frame(row, bg=CARD, width=32, height=32)
            tile.pack(side="left", padx=(8, 8), pady=7)
            tile.pack_propagate(False)
            icon = icon_canvas(tile, icon_name, 16, ORANGE_DARK, CARD)
            icon.pack(expand=True)
            texts = tk.Frame(row, bg=CARD)
            texts.pack(side="left", fill="x", expand=True)
            title_label = tk.Label(texts, text=title, font=(theme.SEMI, 9), bg=CARD, fg=TEXT, anchor="w")
            title_label.pack(fill="x")
            hint_label = tk.Label(texts, text=hint, font=font(7), bg=CARD, fg=MUTED, anchor="w")
            hint_label.pack(fill="x")
            arrow = icon_canvas(row, "chevron_right", 12, FAINT, CARD)
            arrow.pack(side="right", padx=(6, 8))

            parts = (row, tile, icon, texts, title_label, hint_label, arrow)

            def hover_on(_event=None, ws=parts):
                for widget in ws:
                    try:
                        widget.configure(bg=ORANGE_SOFT)
                    except tk.TclError:
                        pass

            def hover_off(_event=None, ws=parts):
                for widget in ws:
                    try:
                        widget.configure(bg=CARD)
                    except tk.TclError:
                        pass

            for widget in parts:
                widget.configure(cursor="hand2")
                widget.bind("<Enter>", hover_on, add="+")
                widget.bind("<Leave>", hover_off, add="+")
                widget.bind("<Button-1>", lambda e, c=command: self._run_quick(c), add="+")

        footer = tk.Frame(holder, bg=SUBTLE)
        footer.pack(fill="x", pady=(7, 0))
        tk.Label(
            footer,
            text="Ctrl+S enregistre  ·  Ctrl+F recherche  ·  F1 ouvre le guide",
            font=font(7),
            bg=SUBTLE,
            fg=MUTED,
            anchor="w",
        ).pack(fill="x", padx=14, pady=7)

        win.update_idletasks()
        width = 320
        height = win.winfo_reqheight()
        x = self.quick_btn.winfo_rootx()
        y = self.quick_btn.winfo_rooty() + self.quick_btn.winfo_height() + 6
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(8, min(x, screen_w - width - 8))
        y = max(8, min(y, screen_h - height - 8))
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.deiconify()
        win.lift()
        win.bind("<Escape>", lambda e: self._close_quick())
        win.bind("<FocusOut>", lambda e: self._close_quick())

        def grab_focus():
            try:
                win.focus_force()
            except tk.TclError:
                pass

        win.after(40, grab_focus)

    def _run_quick(self, command):
        self._close_quick()
        command()

    def _quick_new_risk(self):
        self.navigate("risks")
        _new_risk(self)

    def _close_quick(self):
        win = getattr(self, "_quick_win", None)
        self._quick_win = None
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass

    def _build_sidebar(self):
        for child in self.sidebar.winfo_children():
            child.destroy()
        metrics = model.compute_metrics(self.state)
        duerp = model.compute_duerp(self.state)
        objectives = model.compute_objectives(self.state)
        active_folders = sum(1 for d in self.workspace.get("dossiers", []) if not d.get("archived"))
        border = tk.Frame(self.sidebar, bg=BORDER, width=1)
        border.pack(side="right", fill="y")

        # bottom card first so the nav keeps the remaining space
        version = tk.Frame(self.sidebar, bg=SIDEBAR)
        version.pack(side="bottom", fill="x", padx=18, pady=(0, 8))
        tk.Label(version, text=f"Risk Plus {VERSION}", font=font(7), bg=SIDEBAR, fg=FAINT, anchor="w").pack(fill="x")

        card = tk.Frame(self.sidebar, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        card.pack(side="bottom", fill="x", padx=12, pady=(0, 4))
        body = tk.Frame(card, bg=CARD)
        body.pack(fill="x", padx=11, pady=10)
        head = tk.Frame(body, bg=CARD)
        head.pack(fill="x")
        dot = tk.Canvas(head, width=8, height=8, bg=CARD, highlightthickness=0)
        dot.pack(side="left", padx=(0, 5))
        dot.create_oval(1, 1, 7, 7, fill=GREEN, outline="")
        tk.Label(head, text="Données locales", font=(theme.SEMI, 8), bg=CARD, fg=TEXT).pack(side="left")
        self.sidebar_dirty_label = tk.Label(
            body,
            text="Sauvegarde automatique",
            font=font(7),
            bg=CARD,
            fg=FAINT,
            anchor="w",
        )
        self.sidebar_dirty_label.pack(fill="x", pady=(2, 6))
        save_btn = tk.Button(
            body,
            text="Enregistrer",
            command=lambda: self.save_now(False),
            font=font(8),
            bg=SUBTLE,
            fg=TEXT,
            activebackground="#eef2f7",
            bd=0,
            relief="flat",
            pady=4,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        save_btn.pack(fill="x")
        reset_btn = tk.Button(
            body,
            text="Nouveau diagnostic daté",
            command=lambda: new_diagnostic_dialog(self),
            font=font(7),
            bg=CARD,
            fg=MUTED,
            activebackground=SUBTLE,
            bd=0,
            relief="flat",
            pady=3,
            cursor="hand2",
        )
        reset_btn.pack(fill="x", pady=(3, 0))

        # The rail scrolls on short windows instead of losing its last items.
        holder = tk.Frame(self.sidebar, bg=SIDEBAR)
        holder.pack(side="top", fill="both", expand=True)
        nav_canvas = tk.Canvas(holder, bg=SIDEBAR, highlightthickness=0, bd=0)
        nav_canvas.pack(side="left", fill="both", expand=True)
        nav_bar = ttk.Scrollbar(holder, orient="vertical", command=nav_canvas.yview, style="App.Vertical.TScrollbar")
        nav_canvas.configure(yscrollcommand=nav_bar.set)
        nav = tk.Frame(nav_canvas, bg=SIDEBAR)
        nav_window = nav_canvas.create_window((0, 0), window=nav, anchor="nw")

        def sync_nav(_event=None):
            try:
                if not nav_canvas.winfo_exists() or not nav.winfo_exists():
                    return
                nav_canvas.itemconfigure(nav_window, width=nav_canvas.winfo_width())
                nav_canvas.configure(scrollregion=nav_canvas.bbox("all"))
                needed = nav.winfo_reqheight() > nav_canvas.winfo_height() + 2
                if needed and not nav_bar.winfo_ismapped():
                    # Insert before the canvas: the canvas is the expanding
                    # child and would otherwise take the scrollbar's width.
                    nav_bar.pack(side="right", fill="y", before=nav_canvas)
                elif not needed and nav_bar.winfo_ismapped():
                    nav_bar.pack_forget()
            except tk.TclError:
                return

        def nav_wheel(event):
            if nav.winfo_reqheight() > nav_canvas.winfo_height() + 2:
                nav_canvas.yview_scroll(int(-event.delta / 120), "units")
            return "break"

        nav.bind("<Configure>", sync_nav)
        nav_canvas.bind("<Configure>", sync_nav)
        holder.bind("<Configure>", sync_nav)

        def bind_nav_wheel(widget):
            widget.bind("<MouseWheel>", nav_wheel, add="+")
            for child in widget.winfo_children():
                bind_nav_wheel(child)

        tk.Frame(nav, bg=SIDEBAR, height=8).pack()
        tk.Label(nav, text="NAVIGATION", font=(theme.SEMI, 7), bg=SIDEBAR, fg=FAINT, anchor="w").pack(fill="x", padx=20)
        tk.Frame(nav, bg=SIDEBAR, height=4).pack()
        self._nav_item(nav, "dashboard", "Tableau de bord", "dashboard", self.page == "dashboard", None, lambda: self.navigate("dashboard"))
        self._nav_group(nav, "Diagnostic qualité")
        badge = f"{metrics['evaluated']}/{metrics['planned']}"
        self._nav_item(nav, "clipboard", "Diagnostic qualité", "audit", self.page == "audit", badge, lambda: self.navigate("audit"))
        self._nav_item(nav, "warning", "Analyse des risques", "risks", self.page == "risks", str(metrics["risks_total"]), lambda: self.navigate("risks"))
        self._nav_item(nav, "star", "Risques prioritaires", "priority", self.page == "priority", str(len(metrics["priority_indices"])), lambda: self.navigate("priority"))
        self._nav_item(nav, "matrix", "Matrice de criticité", "matrix", self.page == "matrix", None, lambda: self.navigate("matrix"))
        self._nav_item(nav, "checklist", "Plan d’actions", "actions", self.page == "actions", str(metrics["actions_proposed"]), lambda: self.navigate("actions"))
        self._nav_group(nav, "Santé & sécurité")
        self._nav_item(nav, "shield", "DUERP", "duerp", self.page == "duerp", str(len(duerp["risks"])), lambda: self.navigate("duerp"))
        self._nav_group(nav, "Documents internes", "Risques / Qualité")
        self._nav_item(nav, "sparkle", "Rapport d’étonnement", "eatonnement", self.page == "eatonnement", None, lambda: self.navigate("eatonnement"))
        self._nav_item(nav, "document", "Note d’opportunité", "opportunite", self.page == "opportunite", None, lambda: self.navigate("opportunite"))
        self._nav_item(nav, "target", "Objectifs SMART", "objectives", self.page == "objectives", str(objectives["active"]) if objectives["active"] else None, lambda: self.navigate("objectives"))
        self._nav_item(nav, "chart", "Suivi objectifs & qualité", "quality", self.page == "quality", str(objectives["late"] + objectives["at_risk"]) if (objectives["late"] + objectives["at_risk"]) else None, lambda: self.navigate("quality"))
        self._nav_group(nav, "Références")
        self._nav_item(nav, "book", "Guide & échelles", "book", self.page == "guide", None, lambda: self.navigate("guide"))
        self._nav_item(nav, "document", "Mon bilan", "document", self.page == "bilan", None, lambda: self.navigate("bilan"))
        # Dossiers are management, not part of the diagnostic walk: keep them
        # in their own section at the bottom of the rail.
        tk.Frame(nav, bg=BORDER, height=1).pack(fill="x", padx=18, pady=(10, 0))
        self._nav_group(nav, "Gestion")
        self._nav_item(nav, "folder", "Dossiers & entités", "dossiers", self.page == "dossiers", str(active_folders), lambda: self.navigate("dossiers"))
        self._nav_item(nav, "user", "Mon dossier", "user", False, None, self.open_dossier_modal)
        bind_nav_wheel(nav)
        self.sidebar.after_idle(sync_nav)
        self.sidebar.after(80, sync_nav)
        self.refresh_save_indicators()

    def _nav_group(self, parent, text, sub=None):
        block = tk.Frame(parent, bg=SIDEBAR)
        block.pack(fill="x", padx=20, pady=(4, 1))
        tk.Label(block, text=text.upper(), font=(theme.SEMI, 7), bg=SIDEBAR, fg=FAINT, anchor="w").pack(fill="x")
        if sub:
            tk.Label(block, text=sub.upper(), font=(theme.SEMI, 7), bg=SIDEBAR, fg=MUTED, anchor="w").pack(
                fill="x", pady=(1, 0)
            )

    def _nav_item(self, parent, icon, text, kind, active, badge, command):
        bg = ORANGE_SOFT if active else SIDEBAR
        row = tk.Frame(parent, bg=bg, height=29, cursor="hand2")
        row.pack(fill="x")
        row.pack_propagate(False)
        if active:
            tk.Frame(row, bg=ORANGE, width=3).pack(side="left", fill="y")
        icon_color = ORANGE_DARK if active else MUTED
        ic = icon_canvas(row, icon, 16, icon_color, bg)
        ic.pack(side="left", padx=(14 if not active else 13, 5))
        # The badge is placed before the label so that pack reserves its width
        # first and a long label can never push the count out of the rail.
        widgets_badge = None
        if badge:
            widgets_badge = tk.Label(
                row,
                text=badge,
                font=font(7),
                bg="#eef2f7" if not active else "#ffedd5",
                fg=ORANGE_DARK if active else MUTED,
                padx=5,
                pady=1,
            )
            widgets_badge.pack(side="right", padx=(4, 10))
        lab = tk.Label(
            row,
            text=text,
            font=font(9, active),
            bg=bg,
            fg=ORANGE_DARK if active else TEXT,
            anchor="w",
        )
        lab.pack(side="left", fill="x", expand=True)
        children = [row, ic, lab] + ([widgets_badge] if widgets_badge else [])

        def enter(_e=None):
            if not active:
                for w in [row, ic, lab] + ([widgets_badge] if widgets_badge else []):
                    try:
                        w.configure(bg="#f1f5f9")
                    except tk.TclError:
                        pass

        def leave(_e=None):
            if not active:
                for w in [row, ic, lab] + ([widgets_badge] if widgets_badge else []):
                    try:
                        w.configure(bg=bg)
                    except tk.TclError:
                        pass

        for w in children:
            w.bind("<Button-1>", lambda e: command(), add="+")
            w.bind("<Enter>", enter, add="+")
            w.bind("<Leave>", leave, add="+")
        return row

    def _doc_badge(self, kind):
        import documents

        try:
            doc = self.state[kind]
            rows = documents.eatonnement_progress(doc) if kind == "eatonnement" else documents.opportunite_progress(doc)
            return f"{round(documents.progress(rows) * 100)}"
        except Exception:
            return None

    def _build_statusbar(self):
        for child in self.statusbar.winfo_children():
            child.destroy()
        left = tk.Frame(self.statusbar, bg=SUBTLE)
        left.pack(side="left", fill="y", padx=16)
        dot = tk.Canvas(left, width=8, height=8, bg=SUBTLE, highlightthickness=0)
        dot.pack(side="left", pady=9)
        dot.create_oval(1, 1, 7, 7, fill=GREEN, outline="")
        tk.Label(left, text="Prêt", font=font(7), bg=SUBTLE, fg=MUTED).pack(side="left", padx=(4, 6), pady=6)
        tk.Label(left, text="·", font=font(7), bg=SUBTLE, fg=FAINT).pack(side="left", padx=2)
        folder = self.active_dossier()
        tk.Label(left, text=f"{len(self.workspace.get('dossiers', []))} diagnostics · {folder.get('entity_name') or folder.get('name','')}", font=font(7), bg=SUBTLE, fg=MUTED).pack(side="left", padx=4)
        tk.Label(left, text="·", font=font(7), bg=SUBTLE, fg=FAINT).pack(side="left", padx=2)
        self.status_dirty_label = tk.Label(left, text="Sauvegarde automatique active", font=font(7), bg=SUBTLE, fg=MUTED)
        self.status_dirty_label.pack(side="left", padx=4)

        right = tk.Frame(self.statusbar, bg=SUBTLE)
        right.pack(side="right", fill="y", padx=16)
        user = folder.get("owner", "").strip() or self.state["meta"].get("etudiant", "").strip() or "Administrateur"
        tk.Label(right, text=f"Risk Plus {VERSION}  ·  {user}", font=font(7), bg=SUBTLE, fg=FAINT).pack(side="right", pady=6)

    # -------------------------------------------------------------- navigation
    def navigate(self, page: str):
        if page not in PAGES:
            return
        if page == self.page:
            return
        self.history = self.history[: self.history_idx + 1]
        self.history.append(page)
        self.history_idx = len(self.history) - 1
        if page not in self.tabs:
            self.tabs.append(page)
        self.page = page
        self.render_page()

    def back(self):
        if self.history_idx > 0:
            self.history_idx -= 1
            self.page = self.history[self.history_idx]
            if self.page not in self.tabs:
                self.tabs.append(self.page)
            self.render_page()

    def forward(self):
        if self.history_idx + 1 < len(self.history):
            self.history_idx += 1
            self.page = self.history[self.history_idx]
            if self.page not in self.tabs:
                self.tabs.append(self.page)
            self.render_page()

    def close_tab(self, page):
        if page == "dashboard":
            return
        self.tabs = [p for p in self.tabs if p != page]
        if self.page == page:
            self.page = self.tabs[-1] if self.tabs else "dashboard"
            if self.page not in self.tabs:
                self.tabs.append(self.page)
            self.render_page()
        else:
            self._build_tabs()

    def render_page(self):
        if self.page_host is not None:
            self.page_host.destroy()
        self.page_host = tk.Frame(self.main, bg=PAGE)
        self.page_host.pack(fill="both", expand=True)
        builder = BUILDERS.get(self.page, build_dashboard)
        builder(self, self.page_host)
        self._build_tabs()
        self._build_sidebar()
        self._build_statusbar()
        self.refresh_save_indicators()
        self.update_dossier_label()

    def active_dossier(self):
        return model.active_dossier(self.workspace)

    def switch_dossier(self, dossier_id):
        dossier = model.find_dossier(self.workspace, dossier_id)
        if dossier is None:
            return
        if self.dirty and not self.shot_mode:
            self.save_now(silent=True)
        self.workspace["active"] = dossier["id"]
        self.state = dossier["state"]
        self.selected_risk = next((r["id"] for r in self.state["risks"]), None)
        self.selected_duerp_risk = _top_duerp_risk(self.state)
        self.duerp_unit = None
        self.duerp_query = ""
        self.duerp_severity = "Toutes"
        self.risk_query = ""
        self.risk_category = "Toutes"
        self.audit.update({"theme": None, "status": None, "doc": None, "query": "", "page": 0, "only_active": True})
        self.dirty = False
        if not self.shot_mode:
            model.save_workspace(self.workspace)
        self.history = [self.page]
        self.history_idx = 0
        self.render_page()
        self.toast(f"Dossier ouvert : {dossier.get('name','')}")

    def update_dossier_label(self):
        if self.dossier_label is None:
            return
        dossier = self.active_dossier()
        entity = dossier.get("entity_name") or dossier.get("name") or "Dossier"
        label = dossier.get("diagnostic_label") or (dossier.get("diagnostic_date") or "")[:4]
        text = f"{theme.truncate(entity, 19)}  ·  {theme.truncate(label, 16)}"
        self.dossier_label.configure(text=text)

    def reload_current(self):
        self.render_page()

    def open_risk(self, risk_id):
        self.selected_risk = risk_id
        self.navigate("risks")

    def open_audit(self, code):
        self.audit = {
            "theme": None,
            "status": None,
            "doc": None,
            "query": code,
            "page": 0,
            "only_active": False,
        }
        self.navigate("audit")

    # -------------------------------------------------------------- saving
    def mark_dirty(self):
        if self.shot_mode:
            return
        self.dirty = True
        self.refresh_save_indicators()
        if self.save_job:
            try:
                self.root.after_cancel(self.save_job)
            except tk.TclError:
                pass
        self.save_job = self.root.after(900, self._autosave)

    def _autosave(self):
        self.save_job = None
        self.save_now(silent=True)

    def save_now(self, silent=False):
        if self.shot_mode:
            return
        dossier = self.active_dossier()
        model.touch_dossier(dossier)
        error = model.save_workspace(self.workspace, self.save_path)
        if error:
            self.toast(f"Sauvegarde impossible : {error}")
            return
        self.dirty = False
        self.refresh_save_indicators()
        if not silent:
            self.toast("Dossier enregistré")

    def refresh_save_indicators(self):
        if self.top_save_label is not None:
            self.top_save_label.configure(
                text="Non enregistré" if self.dirty else "Enregistré",
                fg=AMBER if self.dirty else "#94a3b8",
            )
        if self.top_save_dot is not None:
            self.top_save_dot.delete("all")
            self.top_save_dot.create_oval(1, 1, 7, 7, fill=AMBER if self.dirty else GREEN, outline="")
        if self.status_dirty_label is not None:
            self.status_dirty_label.configure(
                text="Modifications à enregistrer" if self.dirty else "Sauvegarde automatique active",
                fg=AMBER if self.dirty else MUTED,
            )
        if self.sidebar_dirty_label is not None:
            self.sidebar_dirty_label.configure(
                text="Modifications non enregistrées" if self.dirty else "Sauvegarde automatique",
                fg=AMBER if self.dirty else FAINT,
            )

    def on_close(self):
        if not self.shot_mode:
            dossier = self.active_dossier()
            model.touch_dossier(dossier)
            model.save_workspace(self.workspace, self.save_path)
        self.root.destroy()

    def toast(self, text: str):
        if self.toast_label is not None:
            try:
                self.toast_label.destroy()
            except tk.TclError:
                pass
        if self.toast_job:
            try:
                self.root.after_cancel(self.toast_job)
            except tk.TclError:
                pass
        frame = tk.Frame(self.root, bg=TEXT, highlightthickness=0)
        inner = tk.Frame(frame, bg=TEXT)
        inner.pack(padx=14, pady=9)
        icon_canvas(inner, "check", 13, "#ffffff", TEXT).pack(side="left", padx=(0, 6))
        tk.Label(inner, text=text, font=font(9), bg=TEXT, fg="#ffffff").pack(side="left")
        frame.place(relx=1.0, rely=1.0, x=-24, y=-44, anchor="se")
        self.toast_label = frame
        self.toast_job = self.root.after(3800, self._clear_toast)

    def _clear_toast(self):
        if self.toast_label is not None:
            try:
                self.toast_label.destroy()
            except tk.TclError:
                pass
        self.toast_label = None
        self.toast_job = None

    def export_report(self):
        try:
            metrics = model.compute_metrics(self.state)
            path = model.export_html(self.state, metrics)
            self.toast(f"Rapport exporté : {os.path.basename(path)}")
        except RuntimeError as exc:
            self.toast(f"Export impossible : {exc}")

    def export_duerp(self):
        try:
            path = model.export_duerp_html(self.state)
            self.toast(f"DUERP exporté : {os.path.basename(path)}")
        except RuntimeError as exc:
            self.toast(f"Export impossible : {exc}")

    def _document_risk_id(self, kind):
        if kind != "opportunite":
            return None
        return self.state["opportunite"].get("risk_id")

    def preview_document(self, kind):
        try:
            spec = model.document_spec(kind, self.state, self._document_risk_id(kind))
        except Exception as exc:
            self.toast(f"Aperçu impossible : {exc}")
            return
        open_preview(self, spec)

    def generate_document(self, kind):
        try:
            spec, paths = model.export_document(kind, self.state, self._document_risk_id(kind))
        except Exception as exc:
            self.toast(f"Génération impossible : {exc}")
            return
        model.mark_document_generated(self.state, kind, paths)
        self.mark_dirty()
        self.toast(f"Document généré : {os.path.basename(paths['docx'])}")
        if not self.shot_mode:
            show_generated(self, spec, paths)

    # -------------------------------------------------------------- search
    def _global_search(self, _event=None):
        """Search the whole workspace and show what was found before moving."""
        query = self.search_entry.real_value().strip() if self.search_entry else ""
        if not query:
            return "break"
        results = self._search_results(query)
        if not results:
            self.toast(f"Aucun résultat pour « {theme.truncate(query, 38)} »")
            try:
                self.root.bell()
            except tk.TclError:
                pass
            return "break"
        if len(results) == 1:
            self._open_search_result(results[0])
            return "break"
        self.open_search_results(query, results)
        return "break"

    def _focus_search(self, _event=None):
        if self.search_entry is not None:
            try:
                self.search_entry.focus_set()
                self.search_entry.select_range(0, "end")
            except tk.TclError:
                pass
        return "break"

    def _search_results(self, query):
        """Grouped matches for the top bar: dossiers, risks, DUERP and questions."""
        needle = query.casefold().strip()
        results = []

        def add(group, icon, title, hint, command):
            results.append({"group": group, "icon": icon, "title": title, "hint": hint, "run": command})

        for dossier in self.workspace.get("dossiers", []):
            hay = " ".join(
                str(dossier.get(key) or "")
                for key in ("name", "client", "entity", "entity_name", "site", "sector", "owner", "code", "diagnostic_label")
            ).casefold()
            if needle not in hay:
                continue
            title = dossier.get("entity_name") or dossier.get("name") or "Dossier"
            bits = [str(dossier.get("diagnostic_label") or ""), str(dossier.get("site") or ""), str(dossier.get("code") or "")]
            hint = " · ".join(bit for bit in bits if bit) or "Ouvrir le dossier"
            add(
                "Dossiers & entités",
                "folder",
                title,
                hint,
                lambda did=dossier.get("id"): self.switch_dossier(did),
            )

        for risk in self.state.get("risks", []):
            hay = " ".join(
                str(risk.get(key) or "") for key in ("title", "category", "situation", "scenario", "controls_text", "plan")
            ).casefold()
            if needle not in hay:
                continue
            criticality = model.risk_criticality(risk)
            level = model.risk_level(criticality)["label"] if criticality is not None else "Non coté"
            gravity = model.risk_gravity(risk)
            hint = f"{risk.get('category') or 'Risque'} · F{risk.get('frequency', '?')} · G{gravity if gravity is not None else '?'} · {level}"
            add("Risques", "warning", risk.get("title") or "Risque", hint, lambda rid=risk.get("id"): self.open_risk(rid))

        units = {str(unit.get("id")): unit.get("name") or "" for unit in self.state.get("duerp", {}).get("units", [])}
        for risk in self.state.get("duerp", {}).get("risks", []):
            hay = " ".join(
                str(risk.get(key) or "") for key in ("title", "family", "situation", "existing", "prevention")
            ).casefold()
            if needle not in hay:
                continue
            unit_name = units.get(str(risk.get("unit_id")), "")
            hint = " · ".join(bit for bit in ("DUERP", risk.get("family") or "", unit_name) if bit)
            add(
                "DUERP",
                "shield",
                risk.get("title") or "Risque professionnel",
                hint,
                lambda item=risk: self._open_duerp_search_result(item),
            )

        for question in model.QUESTIONS:
            hay = " ".join(
                str(question.get(key, "")) for key in ("code", "question", "tip", "theme", "frameworks")
            ).casefold()
            if needle not in hay:
                continue
            add(
                "Diagnostic qualité",
                "clipboard",
                question.get("question") or question.get("code") or "Question",
                f"{question.get('code', '')} · {question.get('theme', '')}".strip(" ·"),
                lambda code=question.get("code"): self.open_audit(code),
            )

        return results

    def _open_duerp_search_result(self, risk):
        self.duerp_tab = "evaluation"
        self.duerp_query = risk.get("title") or ""
        self.duerp_severity = "Toutes"
        self.duerp_unit = None
        self.selected_duerp_risk = risk.get("id")
        if self.page == "duerp":
            self.reload_current()
        else:
            self.navigate("duerp")

    def open_search_results(self, query, results):
        """A grouped results panel, in the spirit of the Gestion Plus quick menu."""
        if not results:
            return
        groups = {}
        for item in results:
            groups.setdefault(item["group"], []).append(item)
        visible = sum(min(len(items), 8) + (1 if len(items) > 8 else 0) for items in groups.values())
        height = max(330, min(640, 205 + visible * 55 + len(groups) * 28))
        win = self._modal("Résultats de recherche", 660, height)
        win.resizable(False, True)
        self._search_win = win

        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=20, pady=(16, 10))

        head = tk.Frame(body, bg=PAGE)
        head.pack(fill="x")
        tk.Label(
            head,
            text=f"Résultats pour « {theme.truncate(query, 50)} »",
            font=(theme.SEMI, 14),
            bg=PAGE,
            fg=TEXT,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            head,
            text=f"{len(results)} résultat(s) dans {len(groups)} rubrique(s). Cliquez pour ouvrir.",
            font=font(8),
            bg=PAGE,
            fg=MUTED,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        scroll = ScrollFrame(body, bg=PAGE)
        scroll.pack(fill="both", expand=True, pady=(10, 0))
        inner = tk.Frame(scroll.inner, bg=PAGE)
        inner.pack(fill="x")

        for group_name in ("Dossiers & entités", "Risques", "DUERP", "Diagnostic qualité"):
            items = groups.get(group_name)
            if not items:
                continue
            heading = tk.Frame(inner, bg=PAGE)
            heading.pack(fill="x", pady=(9, 4))
            tk.Label(
                heading,
                text=group_name.upper(),
                font=(theme.SEMI, 7),
                bg=PAGE,
                fg=FAINT,
                anchor="w",
            ).pack(side="left")
            tk.Label(
                heading,
                text=str(len(items)),
                font=font(7),
                bg=PAGE,
                fg=FAINT,
            ).pack(side="right")
            for item in items[:8]:
                self._search_row(inner, item, win)
            if len(items) > 8:
                tk.Label(
                    inner,
                    text=f"+ {len(items) - 8} autre(s) — précisez la recherche",
                    font=font(7),
                    bg=PAGE,
                    fg=MUTED,
                    anchor="w",
                ).pack(fill="x", padx=10, pady=(1, 2))

        scroll.bind_all_wheels()

        footer = tk.Frame(body, bg=PAGE)
        footer.pack(fill="x", pady=(8, 0))
        tk.Label(
            footer,
            text="Entrée ouvre le premier résultat  ·  Échap ferme",
            font=font(7),
            bg=PAGE,
            fg=FAINT,
            anchor="w",
        ).pack(side="left")

        first = results[0]

        def open_first(_event=None):
            self._open_search_result(first)
            return "break"

        def close_search(_event=None):
            self._search_win = None
            try:
                win.grab_release()
            except tk.TclError:
                pass
            win.destroy()
            return "break"

        win.bind("<Return>", open_first, add="+")
        win.bind("<KP_Enter>", open_first, add="+")
        win.bind("<Escape>", close_search, add="+")
        win.after(40, lambda: self._focus_search_window(win))

    def _focus_search_window(self, win):
        try:
            win.focus_force()
        except tk.TclError:
            pass

    def _search_row(self, parent, item, win):
        row = tk.Frame(parent, bg=CARD, cursor="hand2", highlightthickness=1, highlightbackground=BORDER)
        row.pack(fill="x", padx=2, pady=2)
        tile = tk.Frame(row, bg=CARD, width=30, height=30)
        tile.pack(side="left", padx=(9, 8), pady=7)
        tile.pack_propagate(False)
        icon = icon_canvas(tile, item["icon"], 15, ORANGE_DARK, CARD)
        icon.pack(expand=True)
        texts = tk.Frame(row, bg=CARD)
        texts.pack(side="left", fill="x", expand=True)
        title = tk.Label(
            texts,
            text=theme.truncate(item["title"], 62),
            font=(theme.SEMI, 9),
            bg=CARD,
            fg=TEXT,
            anchor="w",
        )
        title.pack(fill="x")
        hint = tk.Label(
            texts,
            text=theme.truncate(item["hint"], 72),
            font=font(7),
            bg=CARD,
            fg=MUTED,
            anchor="w",
        )
        hint.pack(fill="x")
        arrow = icon_canvas(row, "chevron_right", 12, FAINT, CARD)
        arrow.pack(side="right", padx=(6, 9))

        parts = (row, tile, texts, title, hint, arrow)

        def hover_on(_event=None):
            for widget in (row, tile, texts, title, hint):
                widget.configure(bg=ORANGE_SOFT)
            for widget in (icon, arrow):
                widget.configure(bg=ORANGE_SOFT)

        def hover_off(_event=None):
            for widget in (row, tile, texts, title, hint):
                widget.configure(bg=CARD)
            for widget in (icon, arrow):
                widget.configure(bg=CARD)

        for widget in parts:
            widget.configure(cursor="hand2")
            widget.bind("<Enter>", hover_on, add="+")
            widget.bind("<Leave>", hover_off, add="+")
            widget.bind("<Button-1>", lambda e: self._open_search_result(item, win), add="+")

    def _open_search_result(self, item, win=None):
        window = win or getattr(self, "_search_win", None)
        if window is not None:
            try:
                window.grab_release()
            except tk.TclError:
                pass
            try:
                window.destroy()
            except tk.TclError:
                pass
            self._search_win = None
        if self.search_entry is not None:
            try:
                self.search_entry.select_range(0, "end")
            except tk.TclError:
                pass
        item["run"]()

    # -------------------------------------------------------------- modals
    def _center(self, win, width, height):
        self.root.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")

    def _modal(self, title, width=560, height=520):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=PAGE)
        win.transient(self.root)
        win.resizable(False, False)
        self._center(win, width, height)
        win.grab_set()
        win.bind("<Tab>", self._focus_next, add="+")
        win.bind("<Shift-Tab>", self._focus_previous, add="+")
        win.bind("<ISO_Left_Tab>", self._focus_previous, add="+")
        return win

    def open_scope_modal(self):
        win = self._modal("Périmètre du diagnostic", 560, 440)
        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(body, text="Périmètre du diagnostic", font=(theme.SEMI, 15), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(
            body,
            text="Sélectionnez les référentiels que vous étudiez. Les 25 questions communes restent actives pour chaque choix.",
            font=font(9),
            bg=PAGE,
            fg=MUTED,
            wraplength=480,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(3, 12))
        vars = {}
        for scope in model.SCOPES:
            row = tk.Frame(body, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
            row.pack(fill="x", pady=3)
            inner = tk.Frame(row, bg=SUBTLE)
            inner.pack(fill="x", padx=10, pady=6)
            var = tk.BooleanVar(value=bool(self.state["meta"]["scopes"] & scope["bit"]))
            vars[scope["key"]] = var
            check_row(inner, scope["key"], var, bg=SUBTLE, size=9).pack(side="left")
            tk.Label(inner, text=scope["desc"], font=font(8), bg=SUBTLE, fg=MUTED, wraplength=300, justify="left").pack(side="left", padx=(10, 0))
            tk.Label(inner, text=f"{model.question_count_for_scope(scope['key'])} questions", font=font(7), bg=SUBTLE, fg=FAINT).pack(side="right")
        error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED)
        error.pack(fill="x", pady=(6, 0))
        buttons = tk.Frame(body, bg=PAGE)
        buttons.pack(fill="x", pady=(12, 0))
        theme.button(buttons, "Annuler", win.destroy).pack(side="left")

        def apply():
            mask = 0
            for scope in model.SCOPES:
                if vars[scope["key"]].get():
                    mask |= scope["bit"]
            if not mask:
                error.configure(text="Sélectionnez au moins un périmètre.")
                return
            self.state["meta"]["scopes"] = mask
            self.mark_dirty()
            win.destroy()
            self.reload_current()

        theme.button(buttons, "Appliquer", apply, kind="primary").pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        return win

    def open_dossier_switcher(self):
        win = self._modal("Changer de dossier", 700, 620)
        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=22, pady=16)
        tk.Label(body, text="Changer de dossier", font=(theme.SEMI, 16), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(
            body,
            text="Chaque dossier garde son diagnostic qualité, son DUERP et ses actions. Le dossier actif est surligné.",
            font=font(8),
            bg=PAGE,
            fg=MUTED,
            anchor="w",
        ).pack(fill="x", pady=(2, 8))
        scroll = ScrollFrame(body, bg=PAGE)
        scroll.pack(fill="both", expand=True)
        current = self.workspace.get("active")
        for dossier in self.workspace.get("dossiers", []):
            info = model.DOSSIER_KINDS.get(dossier.get("kind"), model.DOSSIER_KINDS["entreprise"])
            active = dossier["id"] == current
            row = tk.Frame(
                scroll.inner,
                bg=ORANGE_SOFT if active else CARD,
                highlightthickness=1,
                highlightbackground=ORANGE if active else BORDER,
                cursor="hand2",
            )
            row.pack(fill="x", pady=3)
            inner = tk.Frame(row, bg=row.cget("bg"))
            inner.pack(fill="x", padx=10, pady=7)
            icon_canvas(inner, info["icon"], 22, info["color"], row.cget("bg")).pack(side="left", padx=(0, 8))
            text = tk.Frame(inner, bg=row.cget("bg"))
            text.pack(side="left", fill="x", expand=True)
            title = tk.Frame(text, bg=row.cget("bg"))
            title.pack(fill="x")
            tk.Label(title, text=dossier.get("name", ""), font=(theme.SEMI, 9), bg=row.cget("bg"), fg=TEXT, anchor="w").pack(side="left")
            if dossier.get("archived"):
                theme.badge(title, "Archivé", "#64748b", "#f1f5f9", size=6).pack(side="left", padx=4)
            if active:
                theme.badge(title, "Actif", ORANGE_DARK, "#ffedd5", size=6).pack(side="right")
            tk.Label(
                text,
                text=f"{info['label']} · {dossier.get('effectif', 0)} salarié(s) · {dossier.get('site') or dossier.get('client','')}",
                font=font(7),
                bg=row.cget("bg"),
                fg=MUTED,
                anchor="w",
            ).pack(fill="x")

            def choose(_e=None, did=dossier["id"]):
                win.destroy()
                self.switch_dossier(did)

            def bind_choose(widget):
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>", choose, add="+")
                for child in widget.winfo_children():
                    bind_choose(child)

            bind_choose(row)
        scroll.bind_all_wheels()
        foot = tk.Frame(body, bg=PAGE)
        foot.pack(fill="x", pady=(10, 0))
        theme.button(foot, "Nouveau dossier", lambda: (win.destroy(), new_dossier_dialog(self)), kind="primary").pack(side="right")
        theme.button(foot, "Gérer les dossiers", lambda: (win.destroy(), self.navigate("dossiers")), kind="secondary").pack(side="right", padx=6)
        theme.button(foot, "Fermer", win.destroy).pack(side="left")
        win.bind("<Escape>", lambda e: win.destroy())
        return win

    def open_dossier_modal(self):
        win = self._modal("Mon dossier", 700, 680)
        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=24, pady=18)
        tk.Label(body, text="Mon dossier", font=(theme.SEMI, 15), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(body, text="Le contexte de la séance et les référentiels étudiés.", font=font(9), bg=PAGE, fg=MUTED, anchor="w").pack(fill="x", pady=(2, 12))

        vars = {key: tk.StringVar(value=self.state["meta"].get(key, "")) for key in ("entreprise", "activite", "etudiant", "date", "site")}
        vars["effectif"] = tk.StringVar(value=str(self.state["meta"].get("effectif", 0)))
        grid = tk.Frame(body, bg=PAGE)
        grid.pack(fill="x")
        for i, (key, text, hint) in enumerate(
            [
                ("entreprise", "Nom du dossier", "Nom de la PME, du site ou du client"),
                ("activite", "Activité", "Secteur, métier…"),
                ("site", "Site / lieu", "Ville ou établissement"),
                ("effectif", "Effectif (salariés)", "Détermine les obligations DUERP"),
                ("etudiant", "Responsable / apprenant", "Votre nom"),
                ("date", "Date du diagnostic", "JJ/MM/AAAA"),
            ]
        ):
            row = tk.Frame(grid, bg=PAGE)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=text, font=(theme.SEMI, 8), bg=PAGE, fg=MUTED, width=18, anchor="w").pack(side="left")
            entry = tk.Entry(
                row,
                textvariable=vars[key],
                width=38,
                font=font(10),
                bg=CARD,
                fg=TEXT,
                relief="flat",
                bd=0,
                highlightthickness=1,
                highlightbackground=BORDER,
                highlightcolor=ORANGE,
            )
            entry.pack(side="left", ipady=5)
            if key == "date":
                tk.Label(row, text=hint, font=font(7), bg=PAGE, fg=FAINT).pack(side="left", padx=8)

        tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=(12, 10))
        tk.Label(body, text="Périmètres étudiés", font=(theme.SEMI, 10), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(
            body,
            text="Chaque périmètre ajoute 25 questions spécifiques aux 25 questions communes. Les questions communes ne sont comptées qu’une fois.",
            font=font(8),
            bg=PAGE,
            fg=MUTED,
            wraplength=620,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(2, 6))
        scope_vars = {}
        for scope in model.SCOPES:
            row = tk.Frame(body, bg=PAGE)
            row.pack(fill="x", pady=2)
            var = tk.BooleanVar(value=bool(self.state["meta"]["scopes"] & scope["bit"]))
            scope_vars[scope["key"]] = var
            check_row(row, scope["key"], var, bg=PAGE, size=9).pack(side="left")
            tk.Label(row, text=scope["desc"], font=font(8), bg=PAGE, fg=MUTED).pack(side="left", padx=(10, 0))
        include_var = tk.BooleanVar(value=self.state["meta"].get("include_examples", True))
        check_row(
            body,
            "Inclure les exemples dans le classement des risques",
            include_var,
            bg=PAGE,
            size=9,
        ).pack(fill="x", pady=(8, 0))
        error = tk.Label(body, text="", font=font(8), bg=PAGE, fg=RED)
        error.pack(fill="x", pady=(4, 0))
        buttons = tk.Frame(body, bg=PAGE)
        buttons.pack(fill="x", pady=(10, 0))
        theme.button(buttons, "Annuler", win.destroy).pack(side="left")
        theme.button(buttons, "Nouveau diagnostic daté", lambda: (win.destroy(), new_diagnostic_dialog(self)), kind="secondary").pack(side="left", padx=8)
        theme.button(buttons, "Réinitialiser ce diagnostic", lambda: (win.destroy(), self.confirm_reset()), kind="danger").pack(side="left", padx=8)

        def apply():
            mask = 0
            for scope in model.SCOPES:
                if scope_vars[scope["key"]].get():
                    mask |= scope["bit"]
            if not mask:
                error.configure(text="Sélectionnez au moins un périmètre.")
                return
            try:
                effectif = max(0, int(vars["effectif"].get().strip() or 0))
            except ValueError:
                effectif = 0
            self.state["meta"].update(
                {
                    "entreprise": vars["entreprise"].get().strip(),
                    "activite": vars["activite"].get().strip(),
                    "site": vars["site"].get().strip(),
                    "effectif": effectif,
                    "etudiant": vars["etudiant"].get().strip(),
                    "date": vars["date"].get().strip(),
                    "scopes": mask,
                    "include_examples": include_var.get(),
                }
            )
            dossier = self.active_dossier()
            dossier.update(
                {
                    "name": self.state["meta"]["entreprise"] or dossier.get("name", "Dossier"),
                    "site": self.state["meta"]["site"],
                    "sector": self.state["meta"]["activite"],
                    "effectif": effectif,
                    "owner": self.state["meta"]["etudiant"],
                }
            )
            self.mark_dirty()
            win.destroy()
            self.update_dossier_label()
            self.reload_current()

        theme.button(buttons, "Enregistrer", apply, kind="primary").pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        return win

    def confirm_reset(self):
        if not messagebox.askyesno(
            "Réinitialiser ce diagnostic ?",
            "Les réponses, constats, risques qualité, actions et le bilan de CE diagnostic seront effacés.\n"
            "Les autres diagnostics de l’entité, le DUERP, les objectifs, les documents joints et les informations du dossier sont conservés.\n\n"
            "Pour conserver une trace, utilisez plutôt « Nouveau diagnostic daté ».\n\nContinuer ?",
            parent=self.root,
        ):
            return
        model.reset_content(self.state)
        self.selected_risk = None
        self.audit["page"] = 0
        self.mark_dirty()
        self.toast("Ce diagnostic a été réinitialisé")
        if self.page == "dashboard":
            self.render_page()
        else:
            self.navigate("dashboard")

    def open_question_picker(self, action_index):
        win = self._modal("Lier une question", 760, 650)
        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=20, pady=16)
        tk.Label(body, text="Lier une question", font=(theme.SEMI, 15), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
        tk.Label(
            body,
            text="Le constat du diagnostic sera repris automatiquement dans l’action.",
            font=font(9),
            bg=PAGE,
            fg=MUTED,
            anchor="w",
        ).pack(fill="x", pady=(2, 8))
        search_var = tk.StringVar()
        entry = tk.Entry(
            body,
            textvariable=search_var,
            font=font(10),
            bg=SUBTLE,
            fg=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ORANGE,
        )
        entry.pack(fill="x", ipady=6)
        entry.insert(0, "")
        list_frame = tk.Frame(body, bg=PAGE)
        list_frame.pack(fill="both", expand=True, pady=(8, 8))
        scroll = ScrollFrame(list_frame, bg=PAGE)
        scroll.pack(fill="both", expand=True)
        result_label = tk.Label(body, text="", font=font(8), bg=PAGE, fg=FAINT, anchor="w")
        result_label.pack(fill="x")

        def choose(code):
            self.state["actions"][action_index]["question"] = code
            self.mark_dirty()
            win.destroy()
            if self.page == "actions":
                self.reload_current()

        def clear():
            self.state["actions"][action_index]["question"] = None
            self.mark_dirty()
            win.destroy()
            if self.page == "actions":
                self.reload_current()

        def render_list():
            for child in scroll.inner.winfo_children():
                child.destroy()
            query = search_var.get().strip().lower()
            current = self.state["actions"][action_index].get("question")
            count = 0
            for i, q in enumerate(model.QUESTIONS):
                hay = f"{q['code']} {q['theme']} {q['question']}".lower()
                if query and query not in hay:
                    continue
                count += 1
                row = tk.Frame(scroll.inner, bg=ORANGE_SOFT if current == q["code"] else CARD, highlightthickness=1, highlightbackground=BORDER)
                row.pack(fill="x", pady=2)
                inner = tk.Frame(row, bg=row.cget("bg"))
                inner.pack(fill="x", padx=10, pady=6)
                top = tk.Frame(inner, bg=row.cget("bg"))
                top.pack(fill="x")
                theme.badge(top, q["code"], MUTED, SUBTLE).pack(side="left")
                tk.Label(top, text=q["theme"], font=font(7), bg=row.cget("bg"), fg=FAINT).pack(side="left", padx=6)
                status = self.state["audit"][i]["status"]
                info = model.status_info(status)
                theme.badge(top, status, info["fg"], info["bg"]).pack(side="right")
                tk.Label(
                    inner,
                    text=model.question_body(q["question"]),
                    font=font(9),
                    bg=row.cget("bg"),
                    fg=TEXT,
                    anchor="w",
                    justify="left",
                    wraplength=650,
                ).pack(fill="x", pady=(3, 0))
                def bind_choose(widget, code=q["code"]):
                    widget.configure(cursor="hand2")
                    widget.bind("<Button-1>", lambda e, c=code: choose(c), add="+")
                    for child in widget.winfo_children():
                        bind_choose(child, code)

                bind_choose(row)
            result_label.configure(text=f"{count} question(s) · cliquez pour lier")
            scroll.bind_all_wheels()
            scroll.scroll_top()

        search_var.trace_add("write", lambda *_: render_list())
        render_list()
        foot = tk.Frame(body, bg=PAGE)
        foot.pack(fill="x")
        if self.state["actions"][action_index].get("question"):
            theme.button(foot, "Retirer la liaison", clear, kind="danger").pack(side="left")
        theme.button(foot, "Fermer", win.destroy).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        entry.focus_set()
        return win


def run(screenshot: str | None = None, start_page: str | None = None, start_duerp_tab: str | None = None):
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    try:
        image = tk.PhotoImage(master=root, file=os.path.join(os.path.dirname(__file__), "assets", "icon.png"))
        root.iconphoto(True, image if sys.platform == "darwin" else image.subsample(8))
    except tk.TclError:
        pass
    if screenshot:
        root.withdraw()
    app = App(root, screenshot=screenshot, start_page=start_page, start_duerp_tab=start_duerp_tab)
    if screenshot:
        root.update_idletasks()
        if sys.platform == "win32":
            hwnd = int(root.wm_frame(), 16)
            user32 = ctypes.windll.user32
            user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
            user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040)  # HWND_BOTTOM, NOACTIVATE, SHOWWINDOW

        def finish():
            try:
                for _ in range(120):
                    root.update_idletasks()
                    root.update()
                    time.sleep(0.008)
                if save_screenshot(root, screenshot):
                    print(f"screenshot saved to {screenshot}")
                else:
                    print("screenshot mode is available on Windows only")
            finally:
                root.destroy()

        root.after(250, finish)
        root.mainloop()
    else:
        from release_updates import watch_for_updates

        watch_for_updates(root)
        root.mainloop()


def save_screenshot(root: tk.Tk, path: str):
    if sys.platform != "win32":
        return False
    from ctypes import wintypes

    hwnd = int(root.wm_frame(), 16)
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowDC.argtypes = [wintypes.HWND]
    user32.GetWindowDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]

    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    width, height = rect.right, rect.bottom
    if width <= 0 or height <= 0:
        return
    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    gdi32.SelectObject(mdc, bmp)
    user32.PrintWindow(hwnd, mdc, 1)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth = width
    bi.biHeight = -height
    bi.biPlanes = 1
    bi.biBitCount = 32
    bi.biCompression = 0
    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mdc, bmp, 0, height, buf, ctypes.byref(bi), 0)
    raw = buf.raw
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)

    import struct
    import zlib

    rows = []
    for y in range(height):
        row = raw[y * width * 4 : (y + 1) * width * 4]
        rgb = bytearray(width * 3)
        rgb[0::3] = row[2::4]
        rgb[1::3] = row[1::4]
        rgb[2::3] = row[0::4]
        rows.append(b"\x00" + bytes(rgb))
    compressed = zlib.compress(b"".join(rows), 6)

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return True
