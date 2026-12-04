"""Shared visual language inspired by the Gestion Plus desktop shell."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

# ---------------------------------------------------------------- colours
# Exact palette read from the Gestion Plus design reference (sibling project,
# app/ui.py): navy shell, warm orange accent, light blue-grey page background.
TOPBAR = "#14263D"
TOPBAR_SOFT = "#1D3552"
TOPBAR_LINE = "#294563"
SIDEBAR = "#F8FAFC"
PAGE = "#F2F5F9"
CARD = "#FFFFFF"
SUBTLE = "#F8FAFC"
BORDER = "#DCE3EB"
BORDER_STRONG = "#C7D2DE"
TEXT = "#1D2B3A"
MUTED = "#6F7F91"
FAINT = "#94A3B8"
ORANGE = "#F5821F"
ORANGE_DARK = "#D96A0B"
ORANGE_SOFT = "#FFF1E2"
ORANGE_BORDER = "#F6D5B4"
GREEN = "#1B9A68"
GREEN_SOFT = "#E7F7F0"
RED = "#D64545"
RED_SOFT = "#FDECEC"
AMBER = "#B87916"
AMBER_SOFT = "#FFF6DF"
BLUE = "#2F6FED"
BLUE_SOFT = "#EAF1FF"
VIOLET = "#6C5CE7"
VIOLET_SOFT = "#F0EDFF"

# ---------------------------------------------------------------- fonts
FAMILY = "Segoe UI"
SEMI = "Segoe UI Semibold"


def font(size: int = 10, bold: bool = False):
    return (SEMI if bold else FAMILY, size)


def label(
    parent,
    text: str = "",
    size: int = 10,
    color: str = TEXT,
    bold: bool = False,
    bg: str | None = None,
    wrap: int = 0,
    anchor: str = "w",
    justify: str = "left",
    padx: int = 0,
    pady: int = 0,
):
    widget = tk.Label(
        parent,
        text=text,
        font=font(size, bold),
        bg=bg if bg is not None else parent.cget("bg"),
        fg=color,
        anchor=anchor,
        justify=justify,
        wraplength=wrap,
        padx=padx,
        pady=pady,
    )
    return widget


def badge(parent, text: str, fg: str, bg: str, size: int = 9, padx: int = 8, pady: int = 2):
    return tk.Label(
        parent,
        text=text,
        font=font(size, True),
        bg=bg,
        fg=fg,
        padx=padx,
        pady=pady,
        bd=0,
    )


def button(parent, text: str, command, kind: str = "secondary", size: int = 10, width: int | None = None):
    if kind == "primary":
        bg, fg, hover, border = ORANGE, "#ffffff", "#ea580c", ORANGE
    elif kind == "danger":
        bg, fg, hover, border = CARD, RED, RED_SOFT, "#fecaca"
    elif kind == "ghost":
        bg, fg, hover, border = parent.cget("bg"), MUTED, SUBTLE, parent.cget("bg")
    else:
        bg, fg, hover, border = CARD, TEXT, SUBTLE, BORDER_STRONG
    btn = tk.Button(
        parent,
        text=text,
        command=command,
        font=font(size, kind == "primary"),
        bg=bg,
        fg=fg,
        activebackground=hover,
        activeforeground=fg,
        disabledforeground=FAINT,
        bd=0,
        relief="flat",
        padx=12,
        pady=6,
        cursor="hand2",
        highlightthickness=1 if kind != "primary" else 0,
        highlightbackground=border,
        highlightcolor=border,
    )
    if width:
        btn.configure(width=width)
    return btn


def link_button(parent, text: str, command, color: str = ORANGE_DARK, size: int = 9):
    return tk.Button(
        parent,
        text=text,
        command=command,
        font=font(size),
        bg=parent.cget("bg"),
        fg=color,
        activebackground=parent.cget("bg"),
        activeforeground=ORANGE,
        bd=0,
        relief="flat",
        cursor="hand2",
        padx=0,
        pady=0,
        highlightthickness=0,
    )


class Card(tk.Frame):
    def __init__(self, parent, padx: int = 16, pady: int = 14, bg: str = CARD):
        super().__init__(
            parent,
            bg=bg,
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
        )
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=padx, pady=pady)


def progress(parent, frac: float, color: str, width: int = 150, height: int = 6, bg: str | None = None):
    canvas = tk.Canvas(
        parent,
        width=width,
        height=height,
        bg=bg if bg is not None else parent.cget("bg"),
        highlightthickness=0,
        bd=0,
    )
    frac = max(0.0, min(1.0, frac))
    canvas.create_line(0, height / 2, width, height / 2, width=height, fill="#eef2f7", capstyle="round")
    if frac > 0:
        canvas.create_line(
            0,
            height / 2,
            max(height, width * frac),
            height / 2,
            width=height,
            fill=color,
            capstyle="round",
        )
    return canvas


def hsep(parent, color: str = BORDER):
    return tk.Frame(parent, bg=color, height=1, bd=0)


def vspace(parent, height: int = 8):
    return tk.Frame(parent, bg=parent.cget("bg"), height=height, bd=0)


def truncate(text: str, limit: int = 60) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def apply_ttk(root):
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", font=font(10), background=PAGE, foreground=TEXT)
    style.configure(
        "App.TCombobox",
        fieldbackground=CARD,
        background=CARD,
        foreground=TEXT,
        arrowcolor=MUTED,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        borderwidth=1,
        relief="flat",
        padding=5,
    )
    style.map(
        "App.TCombobox",
        fieldbackground=[("readonly", CARD), ("disabled", SUBTLE)],
        foreground=[("readonly", TEXT), ("disabled", FAINT)],
        selectbackground=[("readonly", CARD)],
        selectforeground=[("readonly", TEXT)],
        bordercolor=[("focus", ORANGE)],
    )
    style.configure(
        "App.TCheckbutton",
        background=PAGE,
        foreground=TEXT,
        focuscolor=PAGE,
        font=font(9),
    )
    style.map("App.TCheckbutton", background=[("active", PAGE)], foreground=[("active", TEXT)])
    style.configure(
        "App.Vertical.TScrollbar",
        background="#cbd5e1",
        troughcolor=PAGE,
        bordercolor=PAGE,
        arrowcolor=MUTED,
        lightcolor="#cbd5e1",
        darkcolor="#cbd5e1",
        width=10,
    )
    style.map("App.Vertical.TScrollbar", background=[("active", "#94a3b8")])
    style.configure("App.Horizontal.TScrollbar", background="#cbd5e1", troughcolor=PAGE, width=10)


class Tooltip:
    """Very small hover tooltip used on the dark icon buttons."""

    def __init__(self, widget, text: str, delay: int = 500):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.after_id = None
        self.tip = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")

    def _enter(self, _event=None):
        self.after_id = self.widget.after(self.delay, self._show)

    def _leave(self, _event=None):
        if self.after_id:
            self.widget.after_cancel(self.after_id)
            self.after_id = None
        self._hide()

    def _show(self):
        if self.tip is not None:
            return
        x = self.widget.winfo_rootx()
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(
            self.tip,
            text=self.text,
            bg=TEXT,
            fg="#ffffff",
            font=font(9),
            padx=8,
            pady=4,
            bd=0,
        ).pack()

    def _hide(self):
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None
