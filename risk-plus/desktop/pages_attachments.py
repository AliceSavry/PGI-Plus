"""Attach supporting documents to the quality & risk diagnosis.

The files are copied into ``pieces_jointes/<dossier>/`` and recorded in the
dossier's state, so they travel with the diagnosis and open from the app even
when the original is moved.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import model
import theme
from theme import (
    BLUE,
    BLUE_SOFT,
    BORDER,
    CARD,
    FAINT,
    GREEN,
    GREEN_SOFT,
    MUTED,
    ORANGE_DARK,
    ORANGE_SOFT,
    RED,
    RED_SOFT,
    SUBTLE,
    TEXT,
    VIOLET,
    VIOLET_SOFT,
    font,
)
from widgets import icon_canvas

FILE_TYPES = [
    (
        "Documents, images et tableurs",
        "*.pdf *.doc *.docx *.odt *.rtf *.txt *.xls *.xlsx *.ods *.csv "
        "*.ppt *.pptx *.odp *.jpg *.jpeg *.png *.gif *.webp *.bmp *.zip",
    ),
    ("Tous les fichiers", "*.*"),
]

KIND_STYLES = {
    "PDF": (RED, RED_SOFT),
    "DOC": (BLUE, BLUE_SOFT),
    "XLS": (GREEN, GREEN_SOFT),
    "PPT": (ORANGE_DARK, ORANGE_SOFT),
    "IMG": (VIOLET, VIOLET_SOFT),
    "ZIP": (MUTED, "#EEF2F7"),
}


def build_attachments_card(app, parent):
    """A self-refreshing card that lists the dossier's attached documents.

    The body is collapsed when the diagnosis has no attachment, so the audit
    and risk screens keep their content above the fold. A stored preference on
    ``app`` keeps the open/closed state across screen rebuilds.
    """
    from widgets import draw_icon

    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    header = tk.Frame(card, bg=CARD)
    header.pack(fill="x", padx=14, pady=(10, 10))
    zone = tk.Frame(header, bg=CARD)
    zone.pack(side="left", fill="x", expand=True)

    title_row = tk.Frame(zone, bg=CARD)
    title_row.pack(fill="x")
    chevron = tk.Canvas(title_row, width=14, height=14, bg=CARD, highlightthickness=0, cursor="hand2")
    chevron.pack(side="left", padx=(0, 5))
    icon = icon_canvas(title_row, "paperclip", 15, ORANGE_DARK, CARD)
    icon.pack(side="left", padx=(0, 6))
    title = tk.Label(
        title_row,
        text="Documents joints au diagnostic",
        font=(theme.SEMI, 11),
        bg=CARD,
        fg=TEXT,
        anchor="w",
        cursor="hand2",
    )
    title.pack(side="left")
    count = tk.Label(title_row, text="", font=font(8), bg=CARD, fg=MUTED, anchor="w", cursor="hand2")
    count.pack(side="left", padx=(8, 0))
    subtitle = tk.Label(
        zone,
        text="",
        font=font(8),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        cursor="hand2",
    )
    subtitle.pack(fill="x", pady=(2, 0), padx=(19, 0))

    body = tk.Frame(card, bg=CARD)
    state = {"open": None}

    attachments = app.state.get("attachments") or []
    wanted = getattr(app, "_attachments_open", None)
    if wanted is None:
        wanted = bool(attachments)
    set_open(app, state, body, chevron, draw_icon, bool(wanted))

    def toggle(_event=None):
        set_open(app, state, body, chevron, draw_icon, not bool(state["open"]))
        return "break"

    for widget in (zone, title_row, chevron, icon, title, count, subtitle):
        widget.configure(cursor="hand2")
        widget.bind("<Button-1>", toggle, add="+")

    def refresh():
        if not body.winfo_exists():
            return
        for child in body.winfo_children():
            child.destroy()
        items = app.state.get("attachments") or []
        total = sum(int(item.get("size") or 0) for item in items)
        if items:
            count.configure(text=f"{len(items)} document(s) · {model.human_size(total)}", fg=MUTED)
            subtitle.configure(
                text="Procédures, certificats, photos, comptes rendus… Cliquez pour afficher la liste.",
                fg=MUTED,
            )
        else:
            count.configure(text="0 document", fg=FAINT)
            subtitle.configure(
                text="Aucun document joint pour l’instant. Joignez une procédure, un certificat ou une photo.",
                fg=MUTED,
            )
        if not items:
            _empty_body(body)
            return
        for attachment in items:
            _attachment_row(app, body, attachment, refresh)

    def attach():
        before = len(app.state.get("attachments") or [])
        set_open(app, state, body, chevron, draw_icon, True)
        _attach(app, refresh)
        if len(app.state.get("attachments") or []) > before:
            refresh()

    theme.button(header, "Joindre un document", attach, kind="primary", size=9).pack(
        side="right", anchor="n", padx=(10, 0)
    )
    card.refresh = refresh
    refresh()
    return card


def set_open(app, state, body, chevron, draw_icon, value):
    """Show or hide the attachment body without rebuilding the page."""
    state["open"] = bool(value)
    app._attachments_open = bool(value)
    draw_icon(chevron, "chevron_down" if value else "chevron_right", MUTED, 1.6)
    if value:
        body.pack(fill="x", padx=14, pady=(0, 12))
    else:
        body.pack_forget()


def _empty_body(parent):
    box = tk.Frame(parent, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER)
    box.pack(fill="x")
    inner = tk.Frame(box, bg=SUBTLE)
    inner.pack(fill="x", padx=11, pady=9)
    icon_canvas(inner, "paperclip", 18, FAINT, SUBTLE).pack(side="left", padx=(0, 8))
    text = tk.Frame(inner, bg=SUBTLE)
    text.pack(side="left", fill="x", expand=True)
    tk.Label(
        text,
        text="Aucun document joint pour l'instant.",
        font=(theme.SEMI, 9),
        bg=SUBTLE,
        fg=TEXT,
        anchor="w",
    ).pack(fill="x")
    tk.Label(
        text,
        text="Joignez une procédure, un certificat, une photo ou un compte rendu pour appuyer votre diagnostic.",
        font=font(8),
        bg=SUBTLE,
        fg=MUTED,
        anchor="w",
        justify="left",
    ).pack(fill="x")


def _attachment_row(app, parent, attachment, refresh):
    name = str(attachment.get("name") or "Document")
    kind, color, soft = _file_kind(name)
    row = tk.Frame(parent, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER, cursor="hand2")
    row.pack(fill="x", pady=(0, 5))
    inner = tk.Frame(row, bg=SUBTLE)
    inner.pack(fill="x", padx=10, pady=7)

    tile = tk.Frame(inner, bg=soft, width=42, height=32)
    tile.pack(side="left", padx=(0, 9))
    tile.pack_propagate(False)
    tk.Label(tile, text=kind, font=(theme.SEMI, 7), bg=soft, fg=color).pack(expand=True)

    text = tk.Frame(inner, bg=SUBTLE)
    text.pack(side="left", fill="x", expand=True)
    label = tk.Label(
        text,
        text=theme.truncate(name, 72),
        font=(theme.SEMI, 9),
        bg=SUBTLE,
        fg=TEXT,
        anchor="w",
    )
    label.pack(fill="x")
    tk.Label(
        text,
        text=f"{model.human_size(attachment.get('size', 0))} · ajouté le {attachment.get('added', '')}",
        font=font(7),
        bg=SUBTLE,
        fg=MUTED,
        anchor="w",
    ).pack(fill="x")
    if theme.truncate(name, 72) != name:
        theme.Tooltip(label, name)

    buttons = tk.Frame(inner, bg=SUBTLE)
    buttons.pack(side="right", padx=(10, 0))
    theme.link_button(buttons, "Ouvrir", lambda: _open(app, attachment), size=8).pack(side="left", padx=(0, 12))
    theme.link_button(buttons, "Retirer", lambda: _remove(app, attachment, refresh), color=RED, size=8).pack(
        side="left"
    )

    for widget in (row, inner, tile, text, label):
        widget.bind("<Double-Button-1>", lambda _event: _open(app, attachment), add="+")


def _file_kind(name):
    ext = os.path.splitext(str(name or ""))[1].lower().lstrip(".")
    if ext in ("pdf",):
        return "PDF", KIND_STYLES["PDF"][0], KIND_STYLES["PDF"][1]
    if ext in ("doc", "docx", "odt", "rtf", "txt"):
        return "DOC", KIND_STYLES["DOC"][0], KIND_STYLES["DOC"][1]
    if ext in ("xls", "xlsx", "ods", "csv"):
        return "XLS", KIND_STYLES["XLS"][0], KIND_STYLES["XLS"][1]
    if ext in ("ppt", "pptx", "odp"):
        return "PPT", KIND_STYLES["PPT"][0], KIND_STYLES["PPT"][1]
    if ext in ("jpg", "jpeg", "png", "gif", "webp", "bmp", "tif", "tiff"):
        return "IMG", KIND_STYLES["IMG"][0], KIND_STYLES["IMG"][1]
    if ext in ("zip", "rar", "7z"):
        return "ZIP", KIND_STYLES["ZIP"][0], KIND_STYLES["ZIP"][1]
    return (ext.upper()[:4] or "DOC"), KIND_STYLES["ZIP"][0], KIND_STYLES["ZIP"][1]


def _attach(app, refresh):
    if app.shot_mode:
        return
    paths = filedialog.askopenfilenames(
        parent=app.root,
        title="Joindre un ou plusieurs documents au diagnostic",
        filetypes=FILE_TYPES,
    )
    if not paths:
        return
    dossier = app.active_dossier()
    added, errors = model.add_attachments(app.state, dossier["id"], paths)
    if added:
        app.mark_dirty()
        refresh()
        app.toast(f"{len(added)} document(s) joint(s) au diagnostic")
    if errors:
        detail = "\n".join(f"• {os.path.basename(path)} : {reason}" for path, reason in errors[:6])
        if len(errors) > 6:
            detail += f"\n… et {len(errors) - 6} autre(s)."
        messagebox.showwarning(
            "Certains documents n'ont pas pu être joints",
            detail,
            parent=app.root,
        )


def _open(app, attachment):
    path = model.attachment_path(attachment)
    if not path or not os.path.isfile(path):
        messagebox.showwarning(
            "Document introuvable",
            f"La copie de « {attachment.get('name', 'ce document')} » n'est plus présente.\n"
            "Retirez-le de la liste puis joignez-le de nouveau.",
            parent=app.root,
        )
        return
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - the person explicitly clicked "Ouvrir"
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError as exc:
        messagebox.showerror(
            "Ouverture impossible",
            f"Le fichier n'a pas pu être ouvert.\n{exc}\n\nChemin : {path}",
            parent=app.root,
        )


def _remove(app, attachment, refresh):
    if app.shot_mode:
        return
    if not messagebox.askyesno(
        "Retirer ce document ?",
        f"Retirer « {attachment.get('name', 'ce document')} » du diagnostic ?\n"
        "La copie enregistrée dans l'application sera supprimée. L'original n'est pas touché.",
        parent=app.root,
    ):
        return
    model.remove_attachment(app.state, attachment)
    app.mark_dirty()
    refresh()
    app.toast("Document retiré du diagnostic")
