"""Turn the filled forms into a formatted document.

Two outputs are produced for each document:

* a Word file (``.docx``) built with the standard library only, so the person can
  reopen it, correct a sentence and print it;
* a printable HTML page, for an immediate preview and for "Print to PDF".

The content of the two documents follows the course pages linked by the person
(see ``docdata.py`` and ``MECHANICS.md``). Nothing here depends on a third-party
package.
"""

from __future__ import annotations

import html
import io
import os
import re
import zipfile
from xml.sax.saxutils import escape as _xml_escape

import docdata

# --------------------------------------------------------------------------
# Writing helpers
# --------------------------------------------------------------------------


def words(text: str) -> int:
    return len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9'’-]+", str(text or "")))


def _text(value) -> str:
    return str(value or "").strip()


def _filled(value, minimum: int = 1) -> bool:
    return len(_text(value)) >= minimum


def _join_sentences(parts) -> str:
    clean = [p.strip().rstrip(".") for p in parts if p and p.strip()]
    if not clean:
        return ""
    return ". ".join(clean) + "."


# --------------------------------------------------------------------------
# Completeness grids (mapped to the official evaluation grids)
# --------------------------------------------------------------------------


def eatonnement_progress(doc: dict) -> list[dict]:
    positives = [p for p in doc.get("positifs", []) if _filled(p.get("texte"), 30)]
    surprises = doc.get("surprises", [])
    argued = [s for s in surprises if _filled(s.get("fait"), 30) and _filled(s.get("analyse"), 20)]
    impacts = [s for s in surprises if _filled(s.get("impact"), 20)]
    observations = [o for o in doc.get("observations", []) if _filled(o.get("fait"), 15)]
    length = document_word_count(doc, "eatonnement")
    rows = [
        {
            "id": "entete",
            "label": "Présentation et identification du document",
            "done": all(_filled(doc.get(k)) for k in ("objet", "emetteur", "destinataire", "date")),
            "hint": "Titre, émetteur, destinataire, date et objet.",
        },
        {
            "id": "contexte",
            "label": "Contextualisation et objectif du rapport",
            "done": all(_filled(doc.get(k)) for k in ("lieu", "periode", "entourage", "finalite")),
            "hint": "Qui, où, quand, avec qui et pourquoi ce rapport.",
        },
        {
            "id": "environnement",
            "label": "Présentation de l'environnement professionnel",
            "done": _filled(doc.get("environnement"), 120),
            "hint": "Activité, effectif, organisation, rythmes observés.",
        },
        {
            "id": "positifs",
            "label": "Identification et analyse des points positifs",
            "done": len(positives) >= 1,
            "hint": "Au moins un point positif expliqué et relié à la qualité.",
        },
        {
            "id": "surprises",
            "label": "Identification et pertinence des points d'étonnement",
            "done": len(argued) >= 2,
            "hint": "Au moins deux points d'étonnement argumentés.",
        },
        {
            "id": "fait",
            "label": "Précision et objectivité des observations",
            "done": bool(surprises) and all(
                _filled(s.get("fait"), 20) and _filled(s.get("analyse"), 10) and _filled(s.get("tendance"), 5)
                for s in surprises
                if _filled(s.get("titre")) or _filled(s.get("fait"))
            ),
            "hint": "Chaque point suit F.A.I.T : fait, analyse, impact, tendance.",
        },
        {
            "id": "impacts",
            "label": "Identification des conséquences et enjeux",
            "done": len(impacts) >= 2,
            "hint": "Décrivez le risque ou le coût pour l'entreprise.",
        },
        {
            "id": "hypotheses",
            "label": "Hypothèses de risque ou de qualité distinguées des faits",
            "done": len([o for o in observations if _filled(o.get("hypothese"), 10)]) >= 3,
            "hint": "La grille d'observation relie chaque fait à une hypothèse.",
        },
        {
            "id": "structure",
            "label": "Structure, synthèse et qualité professionnelle",
            "done": _filled(doc.get("conclusion"), 60) and 180 <= length <= 950,
            "hint": f"Conclusion rédigée et 1 à 2 pages (environ 180 à 950 mots, ici {length}).",
        },
        {
            "id": "relecture",
            "label": "Relecture, orthographe et typographie",
            "done": doc.get("statut") in ("À relire", "Finalisé"),
            "hint": "Passez le document en « À relire » après relecture.",
        },
    ]
    return rows


def opportunite_progress(doc: dict) -> list[dict]:
    levels = [level for level, value in doc.get("enjeux", {}).items() if _filled(value, 30)]
    causes = [c for c in doc.get("causes", []) if _filled(c.get("cause"), 10)]
    preco = [p for p in doc.get("preconisations", []) if _filled(p.get("action"), 10) and _filled(p.get("causes"), 5)]
    return [
        {
            "id": "entete",
            "label": "En-tête professionnel",
            "done": all(_filled(doc.get(k)) for k in ("objet", "emetteur", "destinataire", "date")),
            "hint": "Destinataire, émetteur, date et objet.",
        },
        {
            "id": "constat",
            "label": "Constat et priorité appuyés sur le diagnostic",
            "done": _filled(doc.get("constat"), 80) and _filled(doc.get("priorite"), 40),
            "hint": "Faits, criticité, maîtrise, non-conformités.",
        },
        {
            "id": "lien",
            "label": "Lien explicite avec un risque du diagnostic",
            "done": doc.get("risk_id") is not None,
            "hint": "Choisissez le risque dans la liste « Risque du diagnostic ».",
        },
        {
            "id": "enjeux",
            "label": "Enjeux et conséquences pour la PME",
            "done": len(levels) >= 3,
            "hint": "Au moins trois niveaux : financier, commercial, humain…",
        },
        {
            "id": "causes",
            "label": "Causes principales identifiées",
            "done": len(causes) >= 2,
            "hint": "Deux causes au minimum, issues du diagnostic.",
        },
        {
            "id": "inaction",
            "label": "Coût et conséquences de l'inaction",
            "done": _filled(doc.get("inaction"), 60),
            "hint": "Ce qui se passe si l'entreprise ne fait rien.",
        },
        {
            "id": "preco",
            "label": "Préconisations reliées aux causes",
            "done": len(preco) >= 2,
            "hint": "Deux préconisations au minimum, chacune reliée à une cause.",
        },
        {
            "id": "recommandation",
            "label": "Recommandation argumentée",
            "done": _filled(doc.get("recommandation"), 60),
            "hint": "Ce que vous conseillez, et pourquoi.",
        },
        {
            "id": "arbitrage",
            "label": "Demande d'arbitrage adressée au responsable",
            "done": _filled(doc.get("arbitrage_note"), 30),
            "hint": "GO, à modifier ou pas de suite : ce que vous attendez.",
        },
    ]


def progress(rows: list[dict]) -> float:
    return (sum(1 for r in rows if r["done"]) / len(rows)) if rows else 0.0


def document_word_count(doc: dict, kind: str) -> int:
    values = []

    def walk(value, key=""):
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ("date", "risk_id", "statut", "arbitrage", "include_grid"):
                    continue
                walk(v, k)
        elif isinstance(value, list):
            for item in value:
                walk(item, key)
        elif isinstance(value, str):
            if kind == "eatonnement" and key == "observations" and not doc.get("include_grid"):
                return
            values.append(value)

    skip_key = "observations" if (kind == "eatonnement" and not doc.get("include_grid")) else None
    if skip_key:
        for key, value in list(doc.items()):
            if key != skip_key:
                walk(value, key)
    else:
        walk(doc)
    return words(" ".join(values))


# --------------------------------------------------------------------------
# Document specifications (shared by HTML, DOCX and the in-app preview)
# --------------------------------------------------------------------------


def estimate_pages(blocks: list[dict]) -> int:
    """A deliberately simple print estimate (A4, 10.5 pt, 95 characters per line)."""
    import math

    px = 210  # title block and identification table
    for block in blocks:
        kind = block.get("type")
        if kind == "h":
            px += 44 if block.get("level") != 2 else 30
        elif kind == "p":
            px += max(1, math.ceil(len(_text(block.get("text"))) / 100)) * 18 + 6
        elif kind == "bullets":
            for item in block.get("items", []):
                px += max(1, math.ceil(len(_text(item)) / 96)) * 18 + 2
        elif kind == "table":
            columns = len(block.get("columns", []) or [])
            per_line = 84 if columns <= 2 else (68 if columns == 3 else 56)
            for row in block.get("rows", []):
                chars = sum(len(_text(cell)) for cell in row)
                px += 10 + max(1, math.ceil(chars / per_line)) * 14
            px += 10
    return max(1, math.ceil(px / 1000))


def _meta_rows(pairs) -> list[list[str]]:
    rows = []
    for label, value in pairs:
        rows.append([label, _text(value) or "À compléter"])
    return rows


def _document_suffix(state: dict, kind: str, doc: dict) -> str:
    """A stable short suffix per document, so two reports cannot overwrite."""
    doc_id = str(state.get(f"{kind}_id") or "").replace("doc-", "")[-6:]
    title = docdata.slug(doc.get("objet"), "")[:30].strip("-")
    parts = [part for part in (title, doc_id) if part]
    return ("-" + "-".join(parts)) if parts else ""


def build_eatonnement(state: dict) -> dict:
    doc = state["eatonnement"]
    meta = state.get("meta", {})
    entreprise = _text(meta.get("entreprise")) or "l'entreprise"
    site = _text(meta.get("site"))
    blocks: list[dict] = []

    intro = []
    if _filled(doc.get("lieu")) or _filled(doc.get("periode")):
        place = _text(doc.get("lieu")) or entreprise
        when = _text(doc.get("periode"))
        sentence = f"Dans le cadre de ma mission au sein de {entreprise}, j'ai observé l'activité de {place}"
        if when:
            sentence += f", {when}"
        intro.append(sentence)
    if _filled(doc.get("entourage")):
        intro.append(f"Cette observation a été menée avec {_text(doc.get('entourage'))}")
    blocks.append({"type": "h", "level": 1, "text": "1. Introduction et environnement"})
    if intro:
        blocks.append({"type": "p", "text": _join_sentences(intro)})
    blocks.append({"type": "p", "text": _text(doc.get("finalite")) or "À compléter : finalité du rapport.", "muted": not _filled(doc.get("finalite"))})
    if _filled(doc.get("environnement")):
        blocks.append({"type": "h", "level": 2, "text": "L'environnement observé"})
        blocks.append({"type": "p", "text": _text(doc.get("environnement"))})
    else:
        blocks.append({"type": "p", "text": "À compléter : présentation de l'environnement professionnel.", "muted": True})

    blocks.append({"type": "h", "level": 1, "text": "2. Les points positifs"})
    positives = [p for p in doc.get("positifs", []) if _filled(p.get("titre")) or _filled(p.get("texte"))]
    if not positives:
        blocks.append({"type": "p", "text": "À compléter : ce qui vous a agréablement surpris.", "muted": True})
    for index, item in enumerate(positives, 1):
        blocks.append({"type": "h", "level": 2, "text": f"2.{index} {_text(item.get('titre')) or 'Point positif'}"})
        blocks.append({"type": "p", "text": _text(item.get("texte")) or "À compléter."})
        if _filled(item.get("lien")):
            blocks.append({"type": "p", "text": f"Ce que cela apporte : {_text(item.get('lien'))}", "italic": True})

    blocks.append({"type": "h", "level": 1, "text": "3. Les points d'étonnement"})
    surprises = [s for s in doc.get("surprises", []) if _filled(s.get("titre")) or _filled(s.get("fait"))]
    if not surprises:
        blocks.append({"type": "p", "text": "À compléter : les dysfonctionnements observés, avec la méthode F.A.I.T.", "muted": True})
    for index, item in enumerate(surprises, 1):
        blocks.append({"type": "h", "level": 2, "text": f"3.{index} {_text(item.get('titre')) or 'Point d’étonnement'}"})
        rows = [
            ["F — Fait observé", _text(item.get("fait")) or "À compléter."],
            ["A — Analyse", _text(item.get("analyse")) or "À compléter."],
            ["I — Impact", _text(item.get("impact")) or "À compléter."],
            ["T — Tendance", _text(item.get("tendance")) or "À compléter."],
        ]
        blocks.append({"type": "table", "columns": ["Méthode F.A.I.T", "Votre observation"], "rows": rows, "widths": [30, 70], "label_col": True})
        blocks.append({"type": "p", "text": f"Facteur identifié : {_text(item.get('facteur')) or 'Risque'}", "italic": True, "small": True})

    blocks.append({"type": "h", "level": 1, "text": "4. Conclusion et ouverture"})
    blocks.append({"type": "p", "text": _text(doc.get("conclusion")) or "À compléter : ce que ces observations annoncent pour la suite du diagnostic.", "muted": not _filled(doc.get("conclusion"))})

    observations = [
        o for o in doc.get("observations", [])
        if _filled(o.get("fait")) or _filled(o.get("etonnement")) or _filled(o.get("hypothese"))
    ]
    if observations and doc.get("include_grid"):
        blocks.append({"type": "h", "level": 1, "text": "Annexe 1 — Grille d'observation terrain"})
        rows = [
            [
                _text(o.get("theme")),
                _text(o.get("fait")) or "—",
                _text(o.get("etonnement")) or "—",
                _text(o.get("hypothese")) or "—",
            ]
            for o in observations
        ]
        blocks.append(
            {
                "type": "table",
                "columns": ["Thème", "Ce que je vois (fait brut)", "Mon étonnement", "Hypothèse de risque ou qualité"],
                "rows": rows,
                "widths": [18, 27, 27, 28],
            }
        )
    if _filled(doc.get("annexe")):
        label = "Annexe 2 — Preuve visuelle" if doc.get("include_grid") else "Annexe — Preuve visuelle"
        blocks.append({"type": "h", "level": 2, "text": label})
        blocks.append({"type": "p", "text": _text(doc.get("annexe"))})

    suffix = _document_suffix(state, "eatonnement", doc)
    filename = f"rapport-etonnement-{docdata.slug(meta.get('entreprise'), 'dossier')}-{docdata.today_fr().replace('/', '-')}{suffix}"
    return {
        "kind": "eatonnement",
        "title": "Rapport d'étonnement",
        "kicker": "Documents internes · Risques / Qualité",
        "subtitle": _text(doc.get("objet")) or "Rapport d'étonnement",
        "entreprise": entreprise,
        "site": site,
        "meta": _meta_rows(
            [
                ("Émetteur", doc.get("emetteur")),
                ("Destinataire", doc.get("destinataire")),
                ("Date", doc.get("date")),
                ("Objet", doc.get("objet")),
                ("Lieu", doc.get("lieu")),
                ("Période", doc.get("periode")),
                ("Avec", doc.get("entourage")),
            ]
        ),
        "blocks": blocks,
        "filename": filename,
        "footer": f"Risk Plus · Rapport d'étonnement · {entreprise}",
        "target_pages": docdata.max_pages("eatonnement"),
        "words": document_word_count(doc, "eatonnement"),
        "pages": estimate_pages(blocks),
        "compact": False,
    }


def build_opportunite(state: dict, context: dict | None = None) -> dict:
    doc = state["opportunite"]
    meta = state.get("meta", {})
    entreprise = _text(meta.get("entreprise")) or "l'entreprise"
    context = context or {}
    risk = context.get("risk") or {}
    blocks: list[dict] = []

    if risk:
        rows = [
            ["Risque retenu", _text(risk.get("title"))],
            ["Criticité", f"{risk.get('criticality')} / 25" if risk.get("criticality") is not None else "—"],
            ["Maîtrise existante", f"{risk.get('control')} / 5" if risk.get("control") is not None else "—"],
            ["Fréquence × gravité", f"{risk.get('frequency')} × {risk.get('gravity')}"],
            ["Rang dans les risques prioritaires", f"n° {risk.get('rank')}" if risk.get("rank") else "hors sélection"],
            ["Non-conformités liées", _text(context.get("nc_summary")) or "—"],
        ]
        blocks.append({"type": "h", "level": 1, "text": "Repères issus du diagnostic"})
        blocks.append({"type": "table", "columns": ["Indicateur", "Valeur"], "rows": rows, "widths": [38, 62], "label_col": True})

    blocks.append({"type": "h", "level": 1, "text": "1. Constat et priorité"})
    blocks.append({"type": "p", "text": _text(doc.get("constat")) or "À compléter : le problème identifié et les faits qui le démontrent.", "muted": not _filled(doc.get("constat"))})
    blocks.append({"type": "p", "text": _text(doc.get("priorite")) or "À compléter : pourquoi ce sujet doit être traité en priorité.", "muted": not _filled(doc.get("priorite"))})

    blocks.append({"type": "h", "level": 1, "text": "2. Enjeux et conséquences"})
    levels = doc.get("enjeux", {})
    filled_levels = [(level, value) for level, value in levels.items() if _filled(value)]
    if not filled_levels:
        blocks.append({"type": "p", "text": "À compléter : conséquences financières, commerciales, organisationnelles, humaines ou juridiques.", "muted": True})
    for level, value in filled_levels:
        blocks.append({"type": "h", "level": 2, "text": level})
        blocks.append({"type": "p", "text": _text(value)})

    blocks.append({"type": "h", "level": 1, "text": "3. Causes principales"})
    causes = [c.get("cause") for c in doc.get("causes", []) if _filled(c.get("cause"))]
    if causes:
        blocks.append({"type": "bullets", "items": [_text(c) for c in causes]})
    else:
        blocks.append({"type": "p", "text": "À compléter : les causes identifiées (Ishikawa, 5 pourquoi, Pareto, observations).", "muted": True})

    blocks.append({"type": "h", "level": 1, "text": "4. Coût et conséquences de l'inaction"})
    blocks.append({"type": "p", "text": _text(doc.get("inaction")) or "À compléter : ce qui se passe si l'entreprise ne fait rien.", "muted": not _filled(doc.get("inaction"))})
    if _filled(doc.get("inaction_cost")):
        blocks.append({"type": "p", "text": _text(doc.get("inaction_cost")), "italic": True})

    blocks.append({"type": "h", "level": 1, "text": "5. Préconisations"})
    preco = [p for p in doc.get("preconisations", []) if _filled(p.get("action"))]
    if preco:
        rows = [
            [
                _text(p.get("action")),
                _text(p.get("causes")) or "—",
                _text(p.get("benefices")) or "—",
                _text(p.get("contraintes")) or "—",
                _text(p.get("cout")) or "—",
            ]
            for p in preco
        ]
        blocks.append(
            {
                "type": "table",
                "columns": ["Préconisation", "Cause(s) traitée(s)", "Bénéfices attendus", "Contraintes / limites", "Coût / délai estimatif"],
                "rows": rows,
                "widths": [26, 20, 20, 18, 16],
            }
        )
    else:
        blocks.append({"type": "p", "text": "À compléter : plusieurs actions possibles, chacune reliée à une cause.", "muted": True})

    blocks.append({"type": "h", "level": 1, "text": "6. Recommandation"})
    blocks.append({"type": "p", "text": _text(doc.get("recommandation")) or "À compléter : la ou les préconisations que vous conseillez, et pourquoi.", "muted": not _filled(doc.get("recommandation"))})

    blocks.append({"type": "h", "level": 1, "text": "7. Demande d'arbitrage"})
    blocks.append({"type": "p", "text": _text(doc.get("arbitrage_note")) or "À compléter : la décision attendue du responsable.", "muted": not _filled(doc.get("arbitrage_note"))})
    blocks.append(
        {
            "type": "table",
            "columns": ["Décision du responsable", "Date et signature"],
            "rows": [[_text(doc.get("arbitrage")) or "En attente de décision", ""]],
            "widths": [60, 40],
            "label_col": True,
        }
    )

    suffix = _document_suffix(state, "opportunite", doc)
    filename = f"note-opportunite-{docdata.slug(meta.get('entreprise'), 'dossier')}-{docdata.today_fr().replace('/', '-')}{suffix}"
    return {
        "kind": "opportunite",
        "title": "Note d'opportunité",
        "kicker": "Documents internes · Risques / Qualité",
        "subtitle": _text(doc.get("objet")) or "Note d'opportunité",
        "entreprise": entreprise,
        "site": _text(meta.get("site")),
        "meta": _meta_rows(
            [
                ("Destinataire", doc.get("destinataire")),
                ("Émetteur", doc.get("emetteur")),
                ("Date", doc.get("date")),
                ("Objet", doc.get("objet")),
            ]
        ),
        "blocks": blocks,
        "filename": filename,
        "footer": f"Risk Plus · Note d'opportunité · {entreprise}",
        "target_pages": docdata.max_pages("opportunite"),
        "words": document_word_count(doc, "opportunite"),
        "pages": max(1, round(estimate_pages(blocks) * 0.8)),
        "compact": True,
    }


# --------------------------------------------------------------------------
# Printable HTML
# --------------------------------------------------------------------------


def _html_paragraph(text: str, muted: bool = False, italic: bool = False, small: bool = False) -> str:
    cls = " ".join(c for c in ["muted" if muted else "", "italic" if italic else "", "small" if small else ""] if c)
    body = html.escape(_text(text)).replace("\n", "<br>")
    return f'<p class="{cls}">{body}</p>' if cls else f"<p>{body}</p>"


def spec_to_html(spec: dict) -> str:
    esc = html.escape
    parts = []
    for block in spec["blocks"]:
        kind = block.get("type")
        if kind == "h":
            level = 2 if block.get("level") == 2 else 1
            parts.append(f"<h{level}>{esc(_text(block.get('text')))}</h{level}>")
        elif kind == "p":
            parts.append(
                _html_paragraph(
                    block.get("text", ""),
                    muted=bool(block.get("muted")),
                    italic=bool(block.get("italic")),
                    small=bool(block.get("small")),
                )
            )
        elif kind == "bullets":
            items = "".join(f"<li>{esc(_text(item))}</li>" for item in block.get("items", []))
            parts.append(f"<ul>{items}</ul>")
        elif kind == "table":
            columns = block.get("columns", [])
            widths = block.get("widths", [])
            colgroup = ""
            if widths:
                colgroup = "<colgroup>" + "".join(f'<col style="width:{w}%">' for w in widths) + "</colgroup>"
            head = "<thead><tr>" + "".join(f"<th>{esc(_text(c))}</th>" for c in columns) + "</tr></thead>"
            rows = []
            for row in block.get("rows", []):
                cells = []
                for index, cell in enumerate(row):
                    body = esc(_text(cell)).replace("\n", "<br>")
                    tag = "th" if (block.get("label_col") and index == 0) else "td"
                    cells.append(f"<{tag}>{body}</{tag}>")
                rows.append("<tr>" + "".join(cells) + "</tr>")
            table_class = " class='labels'" if block.get("label_col") else ""
            parts.append(f"<table{table_class}>{colgroup}{head}<tbody>{''.join(rows)}</tbody></table>")

    meta_rows = []
    for index in range(0, len(spec["meta"]), 2):
        pair = spec["meta"][index : index + 2]
        cells = "".join(f"<th>{esc(label)}</th><td>{esc(value)}</td>" for label, value in pair)
        if len(pair) == 1:
            cells += "<th></th><td></td>"
        meta_rows.append(f"<tr>{cells}</tr>")

    page = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(spec['title'])} — {esc(spec['entreprise'])}</title>
<style>
@page {{ size:A4; margin:16mm 16mm 18mm; }}
:root {{ --navy:#14263D; --orange:#F5821F; --ink:#1D2B3A; --muted:#6F7F91; --line:#DCE3EB; --soft:#F2F5F9; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:#E9EEF4; color:var(--ink); font:10.5pt/1.42 "Segoe UI",Calibri,Arial,sans-serif; }}
.page {{ width:210mm; min-height:297mm; margin:18px auto; padding:18mm 17mm 20mm; background:#fff; box-shadow:0 8px 30px #14263d1f; }}
.top {{ display:flex; align-items:flex-start; justify-content:space-between; border-bottom:3px solid var(--navy); padding-bottom:12px; margin-bottom:20px; }}
.brand {{ color:var(--navy); font-weight:700; font-size:12pt; letter-spacing:.02em; }}
.brand span {{ color:var(--orange); }}
.kicker {{ color:var(--orange); font-size:8pt; font-weight:700; letter-spacing:.12em; text-transform:uppercase; margin-top:4px; }}
h1 {{ font-size:19pt; color:var(--navy); margin:0 0 2px; line-height:1.15; }}
.subtitle {{ color:var(--muted); font-size:10.5pt; margin:0 0 16px; }}
table.meta {{ width:100%; border-collapse:collapse; margin:0 0 8px; font-size:9.5pt; table-layout:fixed; }}
table.meta th {{ width:13%; text-align:left; color:var(--muted); background:transparent; border:0; border-bottom:1px solid #EEF2F7; font-weight:600; padding:5px 8px 5px 0; vertical-align:top; font-size:9pt; }}
table.meta td {{ width:37%; background:transparent; border:0; border-bottom:1px solid #EEF2F7; padding:5px 10px 5px 0; vertical-align:top; }}
h2 {{ font-size:12pt; color:var(--navy); margin:15px 0 5px; padding-bottom:3px; border-bottom:1px solid var(--line); page-break-after:avoid; }}
h3 {{ font-size:10.5pt; color:var(--ink); margin:11px 0 3px; page-break-after:avoid; }}
p {{ margin:0 0 6px; text-align:justify; }}
.muted {{ color:var(--muted); font-style:italic; }}
.italic {{ font-style:italic; }} .small {{ font-size:9pt; }}
ul {{ margin:0 0 8px 0; padding-left:18px; }} li {{ margin-bottom:3px; }}
table {{ width:100%; border-collapse:collapse; margin:5px 0 9px; font-size:9pt; table-layout:fixed; }}
th {{ background:var(--navy); color:#fff; text-align:left; font-weight:600; padding:5px 6px; border:1px solid var(--navy); font-size:8pt; }}
td {{ padding:5px 6px; border:1px solid var(--line); vertical-align:top; }}
tbody tr:nth-child(even) td {{ background:#FAFCFE; }}
table.labels th {{ width:28%; background:var(--soft); color:var(--ink); border:1px solid var(--line); }}
table.labels tbody tr:nth-child(even) th {{ background:var(--soft); }}
.footer {{ display:flex; justify-content:space-between; gap:10px; color:var(--muted); font-size:8pt; border-top:1px solid var(--line); padding-top:8px; margin-top:26px; }}
.notice {{ background:#FFF8F1; border:1px solid #F6D5B4; border-left:4px solid var(--orange); padding:8px 11px; font-size:9pt; color:#7c3f0d; margin:10px 0; }}
body.compact {{ font-size:10pt; line-height:1.4; }}
body.compact h1 {{ font-size:19pt; }} body.compact h2 {{ font-size:12pt; margin:14px 0 4px; }} body.compact h3 {{ font-size:10.5pt; margin:10px 0 3px; }}
body.compact p {{ margin-bottom:5px; }} body.compact table {{ font-size:8.8pt; margin:4px 0 8px; }} body.compact th, body.compact td {{ padding:4px 5px; }}
@media print {{ body {{ background:#fff; }} .page {{ width:auto; min-height:0; margin:0; padding:0; box-shadow:none; }} }}
</style></head><body class="{ 'compact' if spec.get('compact') else '' }"><div class="page">
<div class="top"><div><div class="brand">RISK <span>PLUS</span></div><div class="kicker">{esc(spec['kicker'])}</div></div><div style="text-align:right;color:var(--muted);font-size:8.5pt">{esc(spec['entreprise'])}<br>{esc(spec.get('site',''))}</div></div>
<h1>{esc(spec['title'])}</h1>
<p class="subtitle">{esc(spec['subtitle'])}</p>
<table class="meta">{''.join(meta_rows)}</table>
{''.join(parts)}
<div class="notice">Document préparatoire rédigé avec Risk Plus. Il ne remplace ni l'évaluation sur le terrain, ni la validation de la direction ou du responsable qualité.</div>
<div class="footer"><span>{esc(spec['footer'])}</span><span>Généré le {esc(docdata.today_fr())}</span></div>
</div></body></html>"""
    return page


# --------------------------------------------------------------------------
# Word (.docx) — built directly on OOXML with the standard library
# --------------------------------------------------------------------------

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
_DC = "http://purl.org/dc/elements/1.1/"
_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_PR = "http://schemas.openxmlformats.org/package/2006/relationships"
_NAVY = "14263D"
_MUTED = "6F7F91"
_ORANGE = "F5821F"
_LINE = "DCE3EB"
_SOFT = "F2F5F9"

_CONTENT_WIDTH = 9638  # A4 11906 twips minus 2 × 1134 margins


def _rpr(bold=False, italic=False, color=None, size=None, caps=False) -> str:
    bits = []
    if bold:
        bits.append("<w:b/><w:bCs/>")
    if italic:
        bits.append("<w:i/><w:iCs/>")
    if caps:
        bits.append("<w:caps/>")
    if color:
        bits.append(f'<w:color w:val="{color}"/>')
    if size:
        bits.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    return f"<w:rPr>{''.join(bits)}</w:rPr>" if bits else ""


def _runs(text: str, **fmt) -> str:
    escaped = _xml_escape(str(text)).replace("\n", "</w:t><w:br/><w:t xml:space=\"preserve\">")
    return f"<w:r>{_rpr(**fmt)}<w:t xml:space=\"preserve\">{escaped}</w:t></w:r>"


def _p(text: str = "", style: str | None = None, align: str | None = None, before: int | None = None,
       after: int | None = None, keep_next: bool = False, page_break: bool = False, border: bool = False,
       **fmt) -> str:
    props = []
    if style:
        props.append(f'<w:pStyle w:val="{style}"/>')
    if align:
        props.append(f'<w:jc w:val="{align}"/>')
    if before is not None or after is not None:
        attrs = []
        if before is not None:
            attrs.append(f'w:before="{before}"')
        if after is not None:
            attrs.append(f'w:after="{after}"')
        props.append(f"<w:spacing {' '.join(attrs)}/>")
    if keep_next:
        props.append("<w:keepNext/>")
    if page_break:
        props.append("<w:pageBreakBefore/>")
    if border:
        props.append(
            f'<w:pBdr><w:bottom w:val="single" w:sz="12" w:space="6" w:color="{_NAVY}"/></w:pBdr>'
        )
    ppr = f"<w:pPr>{''.join(props)}</w:pPr>" if props else ""
    run = _runs(text, **fmt) if str(text) else ""
    return f"<w:p>{ppr}{run}</w:p>"


def _cell(content: str, width: int, header: bool = False, label: bool = False, span: int = 1) -> str:
    shade = _NAVY if header else (_SOFT if label else None)
    props = [f'<w:tcW w:w="{width}" w:type="dxa"/>']
    if span > 1:
        props.append(f'<w:gridSpan w:val="{span}"/>')
    if shade:
        props.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{shade}"/>')
    props.append('<w:tcMar><w:top w:w="80" w:type="dxa"/><w:left w:w="90" w:type="dxa"/><w:bottom w:w="80" w:type="dxa"/><w:right w:w="90" w:type="dxa"/></w:tcMar>')
    if header:
        para = _p(content, bold=True, color="FFFFFF", size=17, after=0)
    elif label:
        para = _p(content, bold=True, color=_NAVY, size=18, after=0)
    else:
        para = _p(content, size=19, after=0)
    return f"<w:tc><w:tcPr>{''.join(props)}</w:tcPr>{para}</w:tc>"


def _table(columns, rows, widths, header=True, label_col=False, font_size=19) -> str:
    total_weight = sum(widths) or 100
    col_widths = [int(_CONTENT_WIDTH * w / total_weight) for w in widths]
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
    borders = (
        f'<w:tblBorders><w:top w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/></w:tblBorders>'
    )
    tbl_pr = (
        f'<w:tblPr><w:tblW w:w="{_CONTENT_WIDTH}" w:type="dxa"/>'
        '<w:tblLayout w:type="fixed"/>'
        f"{borders}"
        '<w:tblCellMar><w:top w:w="60" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
        '<w:bottom w:w="60" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr>'
    )
    head_row = ""
    if header and columns:
        head_row = "<w:tr><w:trPr><w:tblHeader/></w:trPr>" + "".join(
            _cell(str(col), col_widths[i], header=True) for i, col in enumerate(columns)
        ) + "</w:tr>"
    body_rows = []
    for row in rows:
        cells = []
        for index, cell in enumerate(row):
            width = col_widths[index] if index < len(col_widths) else col_widths[-1]
            cells.append(_cell(str(cell or ""), width, label=(label_col and index == 0)))
        body_rows.append("<w:tr>" + "".join(cells) + "</w:tr>")
    return f"<w:tbl>{tbl_pr}<w:tblGrid>{grid}</w:tblGrid>{head_row}{''.join(body_rows)}</w:tbl>"


def _paragraph_for_block(block: dict) -> str:
    kind = block.get("type")
    if kind == "h":
        if block.get("level") == 2:
            return _p(_text(block.get("text")), style="Heading2", keep_next=True)
        return _p(_text(block.get("text")), style="Heading1", keep_next=True)
    if kind == "p":
        return _p(
            _text(block.get("text")),
            italic=bool(block.get("italic")),
            size=17 if block.get("small") else 19,
            color=_MUTED if (block.get("muted") or block.get("italic")) else None,
        )
    if kind == "bullets":
        items = "".join(_p(f"•  {_text(item)}", after=40) for item in block.get("items", []))
        return items
    return ""


def spec_to_docx(spec: dict) -> bytes:
    paragraphs = []
    # Title block
    paragraphs.append(_p(spec["kicker"].upper(), bold=True, color=_ORANGE, size=16, caps=True, after=40))
    paragraphs.append(_p(spec["title"], style="DocTitle", border=True, after=40))
    paragraphs.append(_p(spec["subtitle"], color=_MUTED, size=22, after=160))
    # Identification table (2 label/value pairs per row)
    meta_rows = []
    pairs = spec["meta"]
    for index in range(0, len(pairs), 2):
        row = []
        for offset in range(2):
            if index + offset < len(pairs):
                label, value = pairs[index + offset]
            else:
                label, value = "", ""
            row.append(_cell(label, int(_CONTENT_WIDTH * 0.13), label=True))
            row.append(_cell(value, int(_CONTENT_WIDTH * 0.37)))
        meta_rows.append("<w:tr>" + "".join(row) + "</w:tr>")
    borders = (
        f'<w:tblBorders><w:top w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{_LINE}"/></w:tblBorders>'
    )
    label_w = int(_CONTENT_WIDTH * 0.13)
    value_w = int(_CONTENT_WIDTH * 0.37)
    paragraphs.append(
        f'<w:tbl><w:tblPr><w:tblW w:w="{_CONTENT_WIDTH}" w:type="dxa"/><w:tblLayout w:type="fixed"/>{borders}'
        '<w:tblCellMar><w:top w:w="40" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
        '<w:bottom w:w="40" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="{label_w}"/><w:gridCol w:w="{value_w}"/><w:gridCol w:w="{label_w}"/><w:gridCol w:w="{value_w}"/></w:tblGrid>'
        + "".join(meta_rows)
        + "</w:tbl>"
    )
    paragraphs.append(_p("", after=80))

    for block in spec["blocks"]:
        if block.get("type") == "table":
            paragraphs.append(_table(
                block.get("columns", []),
                block.get("rows", []),
                block.get("widths") or [100 // max(1, len(block.get("columns", [])))] * max(1, len(block.get("columns", []))),
                label_col=bool(block.get("label_col")),
            ))
            paragraphs.append(_p("", after=40))
        else:
            rendered = _paragraph_for_block(block)
            if rendered:
                paragraphs.append(rendered)

    paragraphs.append(_p("", after=120))
    paragraphs.append(_p(
        "Document préparatoire rédigé avec Risk Plus. Il ne remplace ni l'évaluation sur le terrain, "
        "ni la validation de la direction ou du responsable qualité.",
        italic=True, color=_MUTED, size=15,
    ))

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{_W}" xmlns:r="{_R}"><w:body>'
        + "".join(paragraphs)
        + '<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="708" w:footer="708" w:gutter="0"/>'
        "</w:sectPr></w:body></w:document>"
    )

    styles = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{_W}">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"/><w:sz w:val="21"/><w:szCs w:val="21"/><w:lang w:val="fr-FR"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
<w:style w:type="paragraph" w:styleId="DocTitle"><w:name w:val="Doc Title"/><w:basedOn w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:before="40" w:after="60"/></w:pPr><w:rPr><w:b/><w:color w:val="{_NAVY}"/><w:sz w:val="42"/><w:szCs w:val="42"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="260" w:after="80"/><w:outlineLvl w:val="0"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="3" w:color="{_LINE}"/></w:pBdr></w:pPr><w:rPr><w:b/><w:color w:val="{_NAVY}"/><w:sz w:val="27"/><w:szCs w:val="27"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="180" w:after="40"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:color w:val="1D2B3A"/><w:sz w:val="23"/><w:szCs w:val="23"/></w:rPr></w:style>
<w:style w:type="table" w:styleId="DocTable"><w:name w:val="Doc Table"/><w:qFormat/></w:style>
</w:styles>"""

    footer = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="{_W}" xmlns:r="{_R}"><w:p><w:pPr><w:jc w:val="right"/><w:pBdr><w:top w:val="single" w:sz="4" w:space="4" w:color="{_LINE}"/></w:pBdr></w:pPr>
<w:r><w:rPr><w:sz w:val="15"/><w:color w:val="{_MUTED}"/></w:rPr><w:t xml:space="preserve">{_xml_escape(spec['footer'])} · page </w:t></w:r>
<w:fldSimple w:instr="PAGE"><w:r><w:rPr><w:sz w:val="15"/><w:color w:val="{_MUTED}"/></w:rPr><w:t>1</w:t></w:r></w:fldSimple>
</w:p></w:ftr>"""

    core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="{_CP}" xmlns:dc="{_DC}" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dc:title>{_xml_escape(spec['title'])}</dc:title><dc:creator>Risk Plus</dc:creator><cp:lastModifiedBy>Risk Plus</cp:lastModifiedBy>
<cp:keywords>documents internes; risques; qualité</cp:keywords><dc:description>{_xml_escape(spec['subtitle'])}</dc:description>
</cp:coreProperties>"""

    app = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
<Application>Risk Plus</Application><DocSecurity>0</DocSecurity><ScaleCrop>false</ScaleCrop><Company></Company><LinksUpToDate>false</LinksUpToDate><SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged><AppVersion>1.0</AppVersion></Properties>"""

    content_types = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="{_CT}">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>"""

    root_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{_PR}">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

    document_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{_PR}">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
</Relationships>"""

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("word/document.xml", document)
        archive.writestr("word/styles.xml", styles)
        archive.writestr("word/footer1.xml", footer)
        archive.writestr("word/_rels/document.xml.rels", document_rels)
        archive.writestr("docProps/core.xml", core)
        archive.writestr("docProps/app.xml", app)
    return buffer.getvalue()


# --------------------------------------------------------------------------
# Writing files
# --------------------------------------------------------------------------


def output_directory() -> str:
    home = os.environ.get("RISKPLUS_HOME") or os.path.dirname(os.path.abspath(__file__))
    base = os.path.join(home, "documents")
    os.makedirs(base, exist_ok=True)
    return base


def generate(spec: dict, directory: str | None = None) -> dict:
    directory = directory or output_directory()
    os.makedirs(directory, exist_ok=True)
    docx_path = os.path.join(directory, spec["filename"] + ".docx")
    html_path = os.path.join(directory, spec["filename"] + ".html")
    with open(docx_path, "wb") as handle:
        handle.write(spec_to_docx(spec))
    with open(html_path, "w", encoding="utf-8") as handle:
        handle.write(spec_to_html(spec))
    return {"docx": docx_path, "html": html_path}


def render_text(spec: dict) -> list[list[tuple[str, str]]]:
    """A simple tagged rendering used by the in-app preview."""
    lines: list[list[tuple[str, str]]] = []
    for block in spec["blocks"]:
        kind = block.get("type")
        if kind == "h":
            lines.append([("h2" if block.get("level") == 2 else "h1", _text(block.get("text")))])
        elif kind == "p":
            lines.append([("p_muted" if block.get("muted") else "p", _text(block.get("text")))])
        elif kind == "bullets":
            for item in block.get("items", []):
                lines.append([("bullet", "•  " + _text(item))])
        elif kind == "table":
            lines.append([("thead", "  |  ".join(_text(c) for c in block.get("columns", [])))])
            for row in block.get("rows", []):
                lines.append([("row", "  |  ".join(_text(c) for c in row))])
    return lines
