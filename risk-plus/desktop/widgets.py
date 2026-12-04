"""Reusable Tk widgets and small vector drawings."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from theme import (
    Card,
    truncate,
    AMBER,
    AMBER_SOFT,
    BLUE,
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
    SEMI,
    SUBTLE,
    TEXT,
    TOPBAR_SOFT,
    VIOLET,
    font,
    label,
    progress,
)
from theme import Tooltip


def progress_bar(parent, frac: float, color: str, bg: str = CARD, height: int = 7):
    """A thin bar that follows the width of its container."""
    canvas = tk.Canvas(parent, height=height, bg=bg, highlightthickness=0, bd=0)
    frac = max(0.0, min(1.0, float(frac or 0)))

    def draw(_event=None):
        width = max(20, canvas.winfo_width())
        canvas.delete("all")
        canvas.create_rectangle(0, 1, width, height - 1, fill="#eef2f7", outline="")
        if frac > 0:
            canvas.create_rectangle(0, 1, max(4, width * frac), height - 1, fill=color, outline="")

    canvas.bind("<Configure>", draw)
    canvas.after(0, draw)
    return canvas


def _pt(canvas: tk.Canvas, x: float, y: float) -> tuple[float, float]:
    w = float(canvas.cget("width"))
    h = float(canvas.cget("height"))
    return x * w, y * h


def draw_icon(canvas: tk.Canvas, name: str, color: str, width: float = 1.6):
    canvas.delete("icon")
    w = float(canvas.cget("width"))
    h = float(canvas.cget("height"))
    s = min(w, h)
    ox = (w - s) / 2
    oy = (h - s) / 2

    def p(x, y):
        return ox + x * s, oy + y * s

    def line(points, wd=width, fill=color):
        flat = []
        for x, y in points:
            flat.extend(p(x, y))
        canvas.create_line(*flat, fill=fill, width=wd, capstyle="round", joinstyle="round", tags="icon")

    def rect(x1, y1, x2, y2, wd=width, fill=None):
        a = p(x1, y1)
        b = p(x2, y2)
        canvas.create_rectangle(
            a[0], a[1], b[0], b[1],
            outline=color if fill is None else fill,
            fill=fill if fill is not None else "",
            width=wd,
            tags="icon",
        )

    def dot(x, y, r, fill=color):
        a = p(x - r, y - r)
        b = p(x + r, y + r)
        canvas.create_oval(a[0], a[1], b[0], b[1], fill=fill, outline="", tags="icon")

    if name == "dashboard":
        for x, y in [(0.12, 0.12), (0.56, 0.12), (0.12, 0.56), (0.56, 0.56)]:
            rect(x, y, x + 0.32, y + 0.32)
    elif name == "home":
        line([(0.12, 0.5), (0.5, 0.15), (0.88, 0.5)])
        line([(0.22, 0.47), (0.22, 0.85), (0.78, 0.85), (0.78, 0.47)])
    elif name == "grid":
        for x in (0.18, 0.5, 0.82):
            for y in (0.18, 0.5, 0.82):
                dot(x, y, 0.045)
    elif name == "clipboard":
        rect(0.2, 0.2, 0.8, 0.9)
        rect(0.36, 0.12, 0.64, 0.25, fill=color)
        line([(0.32, 0.45), (0.68, 0.45)])
        line([(0.32, 0.59), (0.68, 0.59)])
        line([(0.32, 0.73), (0.58, 0.73)])
    elif name == "warning":
        line([(0.5, 0.1), (0.92, 0.86), (0.08, 0.86), (0.5, 0.1)])
        line([(0.5, 0.36), (0.5, 0.62)])
        dot(0.5, 0.74, 0.045)
    elif name == "matrix":
        rect(0.12, 0.12, 0.88, 0.88)
        line([(0.37, 0.12), (0.37, 0.88)])
        line([(0.63, 0.12), (0.63, 0.88)])
        line([(0.12, 0.37), (0.88, 0.37)])
        line([(0.12, 0.63), (0.88, 0.63)])
    elif name == "checklist":
        for y in (0.22, 0.5, 0.78):
            line([(0.18, y), (0.3, y + 0.1), (0.44, y - 0.12)])
            line([(0.55, y), (0.88, y)])
    elif name == "book":
        line([(0.5, 0.2), (0.5, 0.85), (0.12, 0.78), (0.12, 0.18), (0.5, 0.24)])
        line([(0.5, 0.2), (0.88, 0.18), (0.88, 0.78), (0.5, 0.85)])
    elif name == "document":
        line([(0.24, 0.1), (0.62, 0.1), (0.8, 0.28), (0.8, 0.9), (0.24, 0.9), (0.24, 0.1)])
        line([(0.62, 0.1), (0.62, 0.28), (0.8, 0.28)])
        line([(0.36, 0.45), (0.68, 0.45)])
        line([(0.36, 0.6), (0.68, 0.6)])
        line([(0.36, 0.75), (0.58, 0.75)])
    elif name == "user":
        a = p(0.5 - 0.15, 0.33 - 0.15)
        b = p(0.5 + 0.15, 0.33 + 0.15)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        line([(0.2, 0.88), (0.24, 0.7), (0.36, 0.6), (0.64, 0.6), (0.76, 0.7), (0.8, 0.88)])
    elif name == "search":
        a = p(0.43 - 0.24, 0.43 - 0.24)
        b = p(0.43 + 0.24, 0.43 + 0.24)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        line([(0.62, 0.62), (0.86, 0.86)])
    elif name == "save":
        rect(0.16, 0.14, 0.84, 0.86)
        rect(0.32, 0.14, 0.68, 0.4)
        rect(0.3, 0.58, 0.7, 0.86)
    elif name == "download":
        line([(0.5, 0.12), (0.5, 0.62)])
        line([(0.32, 0.45), (0.5, 0.64), (0.68, 0.45)])
        line([(0.14, 0.78), (0.14, 0.88), (0.86, 0.88), (0.86, 0.78)])
    elif name == "help":
        a = p(0.14, 0.14)
        b = p(0.86, 0.86)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        canvas.create_text(
            *p(0.5, 0.5),
            text="?",
            fill=color,
            font=(SEMI, max(7, int(s * 0.5))),
            tags="icon",
        )
    elif name == "plus":
        line([(0.5, 0.16), (0.5, 0.84)])
        line([(0.16, 0.5), (0.84, 0.5)])
    elif name == "close":
        line([(0.22, 0.22), (0.78, 0.78)])
        line([(0.78, 0.22), (0.22, 0.78)])
    elif name == "chevron_left":
        line([(0.62, 0.2), (0.36, 0.5), (0.62, 0.8)])
    elif name == "chevron_right":
        line([(0.38, 0.2), (0.64, 0.5), (0.38, 0.8)])
    elif name == "chevron_down":
        line([(0.22, 0.38), (0.5, 0.66), (0.78, 0.38)])
    elif name == "chevron_up":
        line([(0.22, 0.62), (0.5, 0.34), (0.78, 0.62)])
    elif name == "arrow_left":
        line([(0.82, 0.5), (0.18, 0.5)])
        line([(0.18, 0.5), (0.38, 0.3)])
        line([(0.18, 0.5), (0.38, 0.7)])
    elif name == "arrow_right":
        line([(0.18, 0.5), (0.82, 0.5)])
        line([(0.82, 0.5), (0.62, 0.3)])
        line([(0.82, 0.5), (0.62, 0.7)])
    elif name == "star":
        points = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.pi / 5
            radius = 0.38 if i % 2 == 0 else 0.17
            points.append((0.5 + radius * math.cos(angle), 0.5 + radius * math.sin(angle)))
        points.append(points[0])
        line(points)
    elif name == "calendar":
        rect(0.14, 0.22, 0.86, 0.88)
        line([(0.14, 0.38), (0.86, 0.38)])
        line([(0.32, 0.1), (0.32, 0.28)])
        line([(0.68, 0.1), (0.68, 0.28)])
        for x in (0.32, 0.5, 0.68):
            dot(x, 0.56, 0.04)
            dot(x, 0.72, 0.04)
    elif name == "trash":
        line([(0.2, 0.28), (0.8, 0.28)])
        line([(0.38, 0.14), (0.62, 0.14)])
        line([(0.28, 0.32), (0.34, 0.88), (0.66, 0.88), (0.72, 0.32)])
        line([(0.44, 0.44), (0.46, 0.76)])
        line([(0.56, 0.44), (0.54, 0.76)])
    elif name == "check":
        line([(0.18, 0.52), (0.4, 0.74), (0.82, 0.26)])
    elif name == "filter":
        line([(0.12, 0.16), (0.88, 0.16), (0.58, 0.5), (0.58, 0.86), (0.42, 0.76), (0.42, 0.5), (0.12, 0.16)])
    elif name == "sparkle":
        line([(0.5, 0.1), (0.5, 0.9)])
        line([(0.1, 0.5), (0.9, 0.5)])
        line([(0.24, 0.24), (0.76, 0.76)])
        line([(0.76, 0.24), (0.24, 0.76)])
    elif name == "folder":
        line([(0.12, 0.26), (0.44, 0.26), (0.52, 0.36), (0.88, 0.36), (0.88, 0.82), (0.12, 0.82), (0.12, 0.26)])
    elif name == "building":
        rect(0.16, 0.12, 0.84, 0.88)
        line([(0.16, 0.88), (0.84, 0.88)])
        for x in (0.30, 0.48, 0.66):
            for y in (0.26, 0.42, 0.58):
                rect(x, y, x + 0.10, y + 0.09)
        rect(0.43, 0.72, 0.57, 0.88)
    elif name == "branch":
        rect(0.39, 0.10, 0.61, 0.28)
        for x in (0.16, 0.72):
            rect(x, 0.62, x + 0.16, 0.84)
        line([(0.5, 0.28), (0.5, 0.46)])
        line([(0.24, 0.62), (0.24, 0.46), (0.76, 0.46), (0.76, 0.62)])
    elif name == "briefcase":
        rect(0.12, 0.32, 0.88, 0.86)
        line([(0.12, 0.48), (0.88, 0.48)])
        line([(0.36, 0.32), (0.36, 0.18), (0.64, 0.18), (0.64, 0.32)])
        rect(0.42, 0.56, 0.58, 0.66, fill=color)
    elif name == "graduation":
        line([(0.08, 0.40), (0.50, 0.18), (0.92, 0.40), (0.50, 0.62), (0.08, 0.40)])
        line([(0.24, 0.48), (0.24, 0.72), (0.5, 0.84), (0.76, 0.72), (0.76, 0.48)])
        line([(0.9, 0.42), (0.9, 0.68)])
    elif name == "shield":
        line([(0.5, 0.08), (0.86, 0.22), (0.82, 0.58), (0.5, 0.9), (0.18, 0.58), (0.14, 0.22), (0.5, 0.08)])
        line([(0.32, 0.5), (0.45, 0.63), (0.7, 0.35)])
    elif name == "users":
        a = p(0.32 - 0.13, 0.36 - 0.13)
        b = p(0.32 + 0.13, 0.36 + 0.13)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        a = p(0.68 - 0.10, 0.40 - 0.10)
        b = p(0.68 + 0.10, 0.40 + 0.10)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        line([(0.08, 0.84), (0.12, 0.62), (0.32, 0.54), (0.52, 0.62), (0.56, 0.84)])
        line([(0.56, 0.68), (0.68, 0.58), (0.88, 0.66), (0.92, 0.84)])
    elif name == "archive":
        rect(0.12, 0.18, 0.88, 0.34)
        rect(0.18, 0.34, 0.82, 0.88)
        line([(0.18, 0.48), (0.82, 0.48)])
        rect(0.40, 0.60, 0.60, 0.68)
    elif name == "copy":
        rect(0.14, 0.20, 0.64, 0.72)
        rect(0.34, 0.34, 0.86, 0.88)
    elif name == "scale":
        line([(0.5, 0.12), (0.5, 0.84)])
        line([(0.18, 0.28), (0.82, 0.28)])
        line([(0.26, 0.84), (0.74, 0.84)])
        line([(0.18, 0.28), (0.08, 0.56), (0.28, 0.56), (0.18, 0.28)])
        line([(0.82, 0.28), (0.72, 0.56), (0.92, 0.56), (0.82, 0.28)])
        dot(0.5, 0.12, 0.05)
    elif name == "clock":
        a = p(0.12, 0.12)
        b = p(0.88, 0.88)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        line([(0.5, 0.5), (0.5, 0.26)])
        line([(0.5, 0.5), (0.68, 0.58)])
    elif name == "external":
        line([(0.38, 0.22), (0.18, 0.22), (0.18, 0.82), (0.78, 0.82), (0.78, 0.62)])
        line([(0.52, 0.12), (0.88, 0.12), (0.88, 0.48)])
        line([(0.88, 0.12), (0.48, 0.52)])
    elif name == "send":
        line([(0.1, 0.5), (0.9, 0.14), (0.62, 0.86), (0.48, 0.56), (0.1, 0.5)])
        line([(0.48, 0.56), (0.9, 0.14)])
    elif name == "file_check":
        line([(0.22, 0.1), (0.6, 0.1), (0.8, 0.3), (0.8, 0.9), (0.22, 0.9), (0.22, 0.1)])
        line([(0.6, 0.1), (0.6, 0.3), (0.8, 0.3)])
        line([(0.34, 0.6), (0.44, 0.7), (0.66, 0.46)])
    elif name == "link":
        line([(0.3, 0.62), (0.7, 0.38)])
        a = p(0.26 - 0.14, 0.66 - 0.14)
        b = p(0.26 + 0.14, 0.66 + 0.14)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        a = p(0.74 - 0.14, 0.34 - 0.14)
        b = p(0.74 + 0.14, 0.34 + 0.14)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
    elif name == "paperclip":
        line(
            [
                (0.66, 0.20),
                (0.30, 0.56),
                (0.30, 0.76),
                (0.38, 0.86),
                (0.52, 0.86),
                (0.62, 0.76),
                (0.62, 0.34),
                (0.54, 0.22),
                (0.44, 0.22),
                (0.38, 0.32),
                (0.38, 0.66),
                (0.43, 0.73),
                (0.50, 0.73),
                (0.55, 0.66),
                (0.55, 0.42),
            ]
        )
    elif name == "target":
        for radius in (0.40, 0.25):
            a = p(0.5 - radius, 0.5 - radius)
            b = p(0.5 + radius, 0.5 + radius)
            canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        dot(0.5, 0.5, 0.07)
    elif name == "chart":
        line([(0.12, 0.88), (0.12, 0.16)])
        line([(0.12, 0.88), (0.9, 0.88)])
        rect(0.24, 0.60, 0.38, 0.88)
        rect(0.44, 0.42, 0.58, 0.88)
        rect(0.64, 0.24, 0.78, 0.88)
    elif name == "settings":
        a = p(0.3, 0.3)
        b = p(0.7, 0.7)
        canvas.create_oval(a[0], a[1], b[0], b[1], outline=color, width=width, tags="icon")
        for i in range(8):
            angle = i * math.pi / 4
            line(
                [
                    (0.5 + 0.28 * math.cos(angle), 0.5 + 0.28 * math.sin(angle)),
                    (0.5 + 0.4 * math.cos(angle), 0.5 + 0.4 * math.sin(angle)),
                ]
            )
    else:
        rect(0.2, 0.2, 0.8, 0.8)


class PlaceholderEntry(tk.Entry):
    """Entry that shows a light prompt until the user types."""

    def __init__(self, parent, placeholder: str, **kwargs):
        super().__init__(parent, **kwargs)
        self.placeholder = placeholder
        self.placeholder_color = "#94A3B8"
        self.normal_color = kwargs.get("fg", TEXT)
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

    def set_value(self, text: str):
        self.delete(0, "end")
        self._showing = False
        self.configure(fg=self.normal_color)
        if text:
            self.insert(0, text)
        else:
            self._show_placeholder()


def check_row(parent, text: str, variable, command=None, bg: str = CARD, fg: str = TEXT, size: int = 9):
    """A checkbox drawn with a small canvas, for a lighter desktop look.

    The row is keyboard-reachable: Tab stops on it, Space or Return toggles it,
    and a thin orange frame shows the focus.
    """
    row = tk.Frame(parent, bg=bg, cursor="hand2", takefocus=True, highlightthickness=0, highlightbackground=ORANGE)
    row._folio_input = True
    box = tk.Canvas(row, width=16, height=16, bg=bg, highlightthickness=0, cursor="hand2")
    box.pack(side="left", padx=(0, 7))
    lbl = tk.Label(row, text=text, font=font(size), bg=bg, fg=fg, anchor="w", cursor="hand2")
    lbl.pack(side="left", fill="x", expand=True)

    def draw():
        box.delete("all")
        if variable.get():
            box.create_rectangle(1, 1, 15, 15, fill=ORANGE, outline=ORANGE)
            box.create_line(4, 8, 7, 11, 12, 5, fill="#ffffff", width=1.8, capstyle="round", joinstyle="round")
        else:
            box.create_rectangle(1, 1, 15, 15, fill=bg, outline="#cbd5e1")

    def toggle(_event=None):
        variable.set(not variable.get())
        draw()
        if command:
            command()
        return "break"

    draw()
    for widget in (row, box, lbl):
        widget.bind("<Button-1>", toggle, add="+")
    row.bind("<space>", toggle, add="+")
    row.bind("<Return>", toggle, add="+")
    row.bind("<FocusIn>", lambda e: row.configure(highlightthickness=1), add="+")
    row.bind("<FocusOut>", lambda e: row.configure(highlightthickness=0), add="+")
    return row


def icon_canvas(parent, name: str, size: int = 18, color: str = MUTED, bg: str | None = None, width: float = 1.6):
    canvas = tk.Canvas(
        parent,
        width=size,
        height=size,
        bg=bg if bg is not None else parent.cget("bg"),
        highlightthickness=0,
        bd=0,
    )
    draw_icon(canvas, name, color, width)
    return canvas


def icon_tile(parent, name: str, size: int = 34, fg: str = ORANGE, bg: str = ORANGE_SOFT):
    canvas = tk.Canvas(
        parent,
        width=size,
        height=size,
        bg=bg,
        highlightthickness=0,
        bd=0,
    )
    margin = size * 0.28
    tmp = tk.Canvas(canvas, width=int(size - 2 * margin), height=int(size - 2 * margin))
    # draw directly on the tile with an inset by using a sub-canvas placed over it
    tmp.place(x=int(margin), y=int(margin))
    tmp.configure(bg=bg, highlightthickness=0)
    draw_icon(tmp, name, fg, 1.7)
    return canvas


def icon_button(
    parent,
    name: str,
    command,
    bg: str = TOPBAR_SOFT,
    hover: str = "#1e293b",
    color: str = "#cbd5e1",
    size: int = 30,
    tooltip: str | None = None,
):
    canvas = tk.Canvas(
        parent,
        width=size,
        height=size,
        bg=parent.cget("bg"),
        highlightthickness=0,
        bd=0,
        cursor="hand2",
    )
    inner = tk.Canvas(canvas, width=size - 8, height=size - 8, bg=bg, highlightthickness=0, bd=0)
    inner.place(x=4, y=4)
    draw_icon(inner, name, color, 1.6)

    def enter(_event=None):
        canvas.configure(bg=hover)
        inner.configure(bg=hover)

    def leave(_event=None):
        canvas.configure(bg=parent.cget("bg"))
        inner.configure(bg=bg)

    for w in (canvas, inner):
        w.bind("<Enter>", enter, add="+")
        w.bind("<Leave>", leave, add="+")
        w.bind("<Button-1>", lambda e: command(), add="+")
    if tooltip:
        Tooltip(canvas, tooltip)
    return canvas


class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg: str = PAGE):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview,
            style="App.Vertical.TScrollbar",
        )
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.vbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        self._wheel_bound = False
        self.canvas.bind("<Enter>", lambda e: self._bind_tree(self.inner), add="+")

    def _on_inner(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        return "break"

    def _bind_tree(self, widget):
        if isinstance(widget, (tk.Text, ttk.Combobox, tk.Listbox)):
            return
        if not widget.bind("<MouseWheel>"):
            widget.bind("<MouseWheel>", self._on_wheel, add="+")
        for child in widget.winfo_children():
            self._bind_tree(child)
        self._wheel_bound = True

    def bind_all_wheels(self):
        self._bind_tree(self.inner)
        self.canvas.bind("<MouseWheel>", self._on_wheel, add="+")

    def scroll_top(self):
        self.canvas.yview_moveto(0)


class PageScaffold:
    def __init__(self, app, parent, title: str, subtitle: str):
        self.app = app
        self.header = tk.Frame(parent, bg=PAGE)
        self.header.pack(fill="x", padx=26, pady=(17, 9))
        self.actions = tk.Frame(self.header, bg=PAGE)
        self.actions.pack(side="right", anchor="n")
        left = tk.Frame(self.header, bg=PAGE)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        tk.Label(left, text=title, font=(SEMI, 22), bg=PAGE, fg=TEXT, anchor="w").pack(fill="x")
        subtitle_label = tk.Label(
            left,
            text=subtitle,
            font=font(10),
            bg=PAGE,
            fg=MUTED,
            anchor="w",
            justify="left",
        )
        subtitle_label.pack(fill="x", pady=(2, 0))
        auto_wrap(subtitle_label, left, margin=4)
        self.scroll = ScrollFrame(parent, bg=PAGE)
        self.scroll.pack(fill="both", expand=True)
        app.current_scroll = self.scroll
        self.content = tk.Frame(self.scroll.inner, bg=PAGE)
        self.content.pack(fill="x", padx=26, pady=(0, 26))

    def finish(self):
        self.scroll.bind_all_wheels()


def stat_card(
    parent,
    icon: str,
    title: str,
    value: str,
    sub: str,
    accent: str = ORANGE,
    soft: str = ORANGE_SOFT,
    fraction: float | None = None,
):
    card = tk.Frame(
        parent,
        bg=CARD,
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=BORDER,
    )
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="both", expand=True, padx=16, pady=14)
    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    icon_tile(top, icon, 34, accent, soft).pack(side="left", padx=(0, 10))
    labels = tk.Frame(top, bg=CARD)
    labels.pack(side="left", fill="x", expand=True)
    tk.Label(labels, text=title, font=font(9), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
    tk.Label(labels, text=value, font=(SEMI, 20), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    tk.Label(body, text=sub, font=font(8), bg=CARD, fg=MUTED, anchor="w", justify="left").pack(
        fill="x", pady=(8, 0)
    )
    if fraction is not None:
        progress(body, fraction, accent, width=180, height=5, bg=CARD).pack(fill="x", pady=(7, 0))
    return card


def section_header(parent, title: str, subtitle: str | None = None):
    header = tk.Frame(parent, bg=parent.cget("bg"))
    header.pack(fill="x")
    text = tk.Frame(header, bg=parent.cget("bg"))
    text.pack(side="left", fill="x", expand=True)
    tk.Label(text, text=title, font=(SEMI, 11), bg=parent.cget("bg"), fg=TEXT, anchor="w").pack(fill="x")
    if subtitle:
        tk.Label(
            text,
            text=subtitle,
            font=font(8),
            bg=parent.cget("bg"),
            fg=FAINT,
            anchor="w",
            justify="left",
        ).pack(fill="x", pady=(1, 0))
    actions = tk.Frame(header, bg=parent.cget("bg"))
    actions.pack(side="right", anchor="n")
    return header, actions


def auto_wrap(widget: tk.Label, container: tk.Widget, margin: int = 8):
    def _resize(event):
        width = event.width - margin
        if width > 120:
            widget.configure(wraplength=width)

    container.bind("<Configure>", _resize, add="+")


def set_bg_tree(widget, color: str):
    try:
        widget.configure(bg=color)
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        set_bg_tree(child, color)


def make_clickable(widget, command, normal_bg: str | None = None, hover_bg: str | None = None, cursor: str = "hand2"):
    def on_click(_event=None):
        command()
        return "break"

    def on_enter(_event=None):
        if hover_bg:
            set_bg_tree(widget, hover_bg)

    def on_leave(_event=None):
        if normal_bg:
            set_bg_tree(widget, normal_bg)

    def bind_tree(w):
        w.configure(cursor=cursor) if "cursor" in w.keys() else None
        w.bind("<Button-1>", on_click, add="+")
        if hover_bg:
            w.bind("<Enter>", on_enter, add="+")
            w.bind("<Leave>", on_leave, add="+")
        for child in w.winfo_children():
            bind_tree(child)

    bind_tree(widget)


def field_label(parent, text: str, bg: str = CARD):
    return tk.Label(parent, text=text, font=(SEMI, 8), bg=bg, fg=MUTED, anchor="w")


def entry(parent, textvariable=None, width: int = 28, bg: str = CARD):
    return tk.Entry(
        parent,
        textvariable=textvariable,
        width=width,
        font=font(10),
        bg=bg,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ORANGE,
    )


def textbox(parent, height: int = 3, bg: str = SUBTLE):
    return tk.Text(
        parent,
        height=height,
        font=font(10),
        bg=bg,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ORANGE,
        padx=8,
        pady=6,
        wrap="word",
    )


def combobox(parent, variable, values, width: int = 18):
    return ttk.Combobox(
        parent,
        textvariable=variable,
        values=values,
        state="readonly",
        width=width,
        style="App.TCombobox",
        font=font(9),
    )


def donut(canvas: tk.Canvas, counts: dict[str, int], total: int, pct: float):
    canvas.delete("all")
    width = float(canvas.cget("width"))
    height = float(canvas.cget("height"))
    size = min(width, height)
    pad = 14
    x0 = (width - size) / 2 + pad
    y0 = (height - size) / 2 + pad
    x1 = x0 + size - 2 * pad
    y1 = y0 + size - 2 * pad
    thick = max(10, int(size * 0.09))
    canvas.create_oval(x0, y0, x1, y1, outline="#eef2f7", width=thick)
    if total > 0:
        start = 90.0
        for key, color in STATUS_ORDER:
            count = counts.get(key, 0)
            if count <= 0:
                continue
            extent = -360.0 * count / total
            canvas.create_arc(
                x0,
                y0,
                x1,
                y1,
                start=start,
                extent=extent,
                style="arc",
                outline=color,
                width=thick,
            )
            start += extent
    canvas.create_text(
        width / 2,
        height / 2 - 8,
        text=f"{pct * 100:.0f} %",
        font=(SEMI, 20),
        fill=TEXT,
    )
    canvas.create_text(width / 2, height / 2 + 12, text="avancement", font=font(8), fill=MUTED)


STATUS_ORDER = [
    ("Conforme", "#16a34a"),
    ("NC mineure", "#f97316"),
    ("NC majeure", "#dc2626"),
    ("Amélioration", "#0ea5e9"),
    ("Non évalué", "#e2e8f0"),
    ("Non applicable", "#94a3b8"),
]


def empty_state(parent, icon: str, title: str, body: str, action: str | None = None, command=None):
    frame = tk.Frame(parent, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    inner = tk.Frame(frame, bg=SUBTLE)
    inner.pack(padx=26, pady=24, fill="x")
    icon_tile(inner, icon, 44, MUTED, "#eef2f7").pack()
    tk.Label(inner, text=title, font=(SEMI, 11), bg=SUBTLE, fg=TEXT).pack(pady=(8, 2))
    tk.Label(inner, text=body, font=font(9), bg=SUBTLE, fg=MUTED, wraplength=460, justify="center").pack()
    if action and command:
        from theme import button as theme_button

        theme_button(inner, action, command, kind="primary").pack(pady=(10, 0))
    return frame
