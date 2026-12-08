# -*- coding: utf-8 -*-
"""Habillage des trois studios ArtCraft de Gestion Plus.

Wordcraft, Gridcraft et Deckcraft viennent de la meme famille de logiciels
libres (ArtCraft, licence MIT OR Apache-2.0). Ce module ne copie aucun fichier
du projet d'origine : il redessine, en code, une tuile d'application et une
bande de marque pour que les trois studios se reconnaissent au premier coup
d'oeil, avec la couleur et l'icone propres a chacun.
"""
from __future__ import annotations

import tkinter as tk

PALETTE = {
    "wordcraft": {
        "label": "WordCraft", "maker": "ArtCraft",
        "accent": "#2B47B5", "dark": "#1E3592", "soft": "#EAEFFC",
        "tile": "#2B47B5", "tile_dark": "#213A9B", "glyph": "#FFFFFF",
    },
    "gridcraft": {
        "label": "GridCraft", "maker": "ArtCraft",
        "accent": "#147A40", "dark": "#0E5A2E", "soft": "#E6F4EC",
        "tile": "#147A40", "tile_dark": "#0F5C30", "glyph": "#FFFFFF",
    },
    "deckcraft": {
        "label": "DeckCraft", "maker": "ArtCraft",
        "accent": "#F26B1D", "dark": "#C9540E", "soft": "#FFF1E8",
        "tile": "#F26B1D", "tile_dark": "#D4570F", "glyph": "#FFFFFF",
    },
}


def palette(kind):
    return PALETTE.get(str(kind or "").lower(), PALETTE["wordcraft"])


def _round_rect(canvas, x0, y0, x1, y1, radius, **kwargs):
    radius = max(1, min(float(radius), (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    points = [
        x0 + radius, y0, x1 - radius, y0, x1, y0, x1, y0 + radius,
        x1, y1 - radius, x1, y1, x1 - radius, y1, x0 + radius, y1,
        x0, y1, x0, y1 - radius, x0, y0 + radius, x0, y0,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


def draw_tile(canvas, kind, x=0, y=0, size=30, bg=None):
    """Dessine la tuile de l'application (page, feuille ou ecran)."""
    pal = palette(kind)
    kind = str(kind or "").lower()
    s = float(size)
    canvas.delete("brand-tile")
    try:
        canvas.configure(bg=bg or pal["tile"])
    except tk.TclError:
        pass
    pad = max(1.0, s * 0.06)
    # Tuile arrondie, avec un liseré plus sombre en bas pour le relief.
    _round_rect(canvas, x + pad, y + pad, x + s - pad, y + s - pad, s * 0.22,
                fill=pal["tile"], outline=pal["tile_dark"], tags="brand-tile")
    _round_rect(canvas, x + pad + 1, y + pad + 1, x + s - pad - 1,
                y + s - pad - 4, s * 0.20, fill=pal["tile"], outline="",
                tags="brand-tile")
    glyph = pal["glyph"]
    if kind == "gridcraft":
        # Feuille de calcul blanche, en-tete vert et quadrillage.
        left, top = x + s * 0.22, y + s * 0.20
        right, bottom = x + s * 0.78, y + s * 0.80
        canvas.create_rectangle(left, top, right, bottom, fill=glyph,
                                outline="", tags="brand-tile")
        canvas.create_rectangle(left, top, right, top + s * 0.13,
                                fill=pal["dark"], outline="", tags="brand-tile")
        for step in (0.36, 0.52, 0.68):
            canvas.create_line(left, y + s * step, right, y + s * step,
                               fill="#B9D8C6", width=max(1, int(s * 0.03)),
                               tags="brand-tile")
        for step in (0.40, 0.58):
            canvas.create_line(x + s * step, top + s * 0.13,
                               x + s * step, bottom, fill="#B9D8C6",
                               width=max(1, int(s * 0.03)), tags="brand-tile")
        # Petites barres de donnees dans deux cellules.
        canvas.create_rectangle(x + s * 0.26, y + s * 0.43, x + s * 0.37,
                                y + s * 0.50, fill=pal["accent"], outline="",
                                tags="brand-tile")
    elif kind == "deckcraft":
        # Ecran de presentation et histogramme.
        left, top = x + s * 0.18, y + s * 0.22
        right, bottom = x + s * 0.82, y + s * 0.72
        canvas.create_rectangle(left, top, right, bottom, fill=glyph,
                                outline="", tags="brand-tile")
        canvas.create_rectangle(left, top, right, top + s * 0.05,
                                fill=pal["dark"], outline="", tags="brand-tile")
        base = bottom - s * 0.08
        bars = ((0.10, 0.16), (0.24, 0.26), (0.38, 0.20), (0.52, 0.32))
        for offset, height in bars:
            bx = left + s * offset
            canvas.create_rectangle(bx, base - s * height, bx + s * 0.09,
                                    base, fill=pal["accent"], outline="",
                                    tags="brand-tile")
        canvas.create_line(left - s * 0.02, base, right + s * 0.02, base,
                           fill=pal["dark"], width=max(1, int(s * 0.035)),
                           tags="brand-tile")
        canvas.create_line(x + s * 0.5, bottom, x + s * 0.5, y + s * 0.86,
                           fill=glyph, width=max(1, int(s * 0.04)),
                           tags="brand-tile")
        canvas.create_line(x + s * 0.34, y + s * 0.86, x + s * 0.66,
                           y + s * 0.86, fill=glyph, width=max(1, int(s * 0.04)),
                           tags="brand-tile")
    else:
        # Page de document et stylo.
        left, top = x + s * 0.25, y + s * 0.16
        right, bottom = x + s * 0.68, y + s * 0.84
        canvas.create_rectangle(left, top, right, bottom, fill=glyph,
                                outline="", tags="brand-tile")
        canvas.create_polygon(right, top, right - s * 0.13, top,
                              right, top + s * 0.13, fill="#D9E1FA",
                              outline="", tags="brand-tile")
        for step in (0.34, 0.46, 0.58, 0.70):
            canvas.create_line(left + s * 0.05, y + s * step,
                               right - s * 0.05, y + s * step,
                               fill="#98A8D8", width=max(1, int(s * 0.028)),
                               tags="brand-tile")
        # Stylo diagonal.
        canvas.create_line(x + s * 0.52, y + s * 0.82, x + s * 0.80,
                           y + s * 0.36, fill=pal["dark"],
                           width=max(2, int(s * 0.10)), tags="brand-tile")
        canvas.create_line(x + s * 0.545, y + s * 0.785, x + s * 0.775,
                           y + s * 0.40, fill=glyph,
                           width=max(1, int(s * 0.04)), tags="brand-tile")
        canvas.create_polygon(x + s * 0.78, y + s * 0.36, x + s * 0.82,
                              y + s * 0.28, x + s * 0.86, y + s * 0.36,
                              fill=pal["dark"], outline="", tags="brand-tile")
    return canvas


def brand_strip(parent, kind, title, subtitle, font, bg="#FFFFFF",
                border="#E2E2E6", accent=None):
    """Bande de marque : tuile, nom du studio, signature ArtCraft, actions.

    Renvoie (bande, zone_droite) : l'appelant remplit la zone droite avec ses
    boutons, ce qui garde ce module sans dependance a l'interface de Gestion
    Plus.
    """
    pal = palette(kind)
    accent = accent or pal["accent"]
    bar = tk.Frame(parent, bg=bg)
    icon = tk.Canvas(bar, width=34, height=34, bg=bg, highlightthickness=0,
                     bd=0)
    icon.pack(side="left", padx=(3, 8), pady=4)
    draw_tile(icon, kind, 2, 2, 30, bg=bg)
    text = tk.Frame(bar, bg=bg)
    text.pack(side="left", fill="y", pady=3)
    line = tk.Frame(text, bg=bg)
    line.pack(anchor="w")
    tk.Label(line, text=title, bg=bg, fg="#22252B", font=font(13, True)).pack(
        side="left")
    tk.Label(line, text="  par " + pal["maker"], bg=bg, fg=pal["accent"],
             font=font(7, True)).pack(side="left", pady=(3, 0))
    tk.Label(text, text=subtitle, bg=bg, fg="#7A808C",
             font=font(7)).pack(anchor="w")
    right = tk.Frame(bar, bg=bg)
    right.pack(side="right", fill="y", padx=(4, 4))
    return bar, right, accent
