"""Suivi des objectifs et de la qualité — the internal-documents dashboard."""

from __future__ import annotations

import datetime as _dt
import os
import tkinter as tk

import model
import theme
import widgets
from theme import (
    AMBER,
    AMBER_SOFT,
    BLUE,
    BLUE_SOFT,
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
    SUBTLE,
    TEXT,
    VIOLET,
    VIOLET_SOFT,
    font,
)
from widgets import PageScaffold

from pages_dossiers import new_diagnostic_dialog, open_history
from pages_objectives import objective_dialog, update_objective_dialog

TONES = {
    "green": (GREEN, GREEN_SOFT),
    "red": (RED, RED_SOFT),
    "amber": (AMBER, AMBER_SOFT),
    "blue": (BLUE, BLUE_SOFT),
    "violet": (VIOLET, VIOLET_SOFT),
    "muted": (MUTED, SUBTLE),
}


def build_quality(app, parent):
    active = app.active_dossier()
    state = app.state
    quality = model.quality_index(state)
    metrics = quality["metrics"]
    objectives = quality["objectives"]
    duerp = model.compute_duerp(state)
    trend = model.entity_quality_trend(app.workspace, active.get("entity_id"))
    actions_done = sum(1 for a in state.get("actions", []) if a.get("progress") == "Réalisée")
    actions_total = metrics["actions_proposed"]

    sc = PageScaffold(
        app,
        parent,
        "Suivi objectifs & qualité",
        f"{active.get('entity_name','')} · {active.get('diagnostic_label','')} — l’état d’avancement, pas seulement la photographie du jour",
    )
    theme.button(sc.actions, "+  Objectif", lambda: objective_dialog(app), kind="primary").pack(side="right", padx=(6, 0))
    theme.button(sc.actions, "Exporter le suivi", lambda: export_tracking(app, active), kind="secondary").pack(side="right", padx=4)

    body = sc.content
    kpis = tk.Frame(body, bg=PAGE)
    kpis.pack(fill="x")
    for i in range(4):
        kpis.columnconfigure(i, weight=1, uniform="kqual")
    late_or_risk = objectives["late"] + objectives["at_risk"]
    cards = [
        ("chart", "Indice qualité", model.pct(quality["index"]), "Diagnostic, conformité, objectifs, actions", ORANGE, ORANGE_SOFT, quality["index"]),
        ("target", "Objectifs atteints", f"{objectives['achieved']}/{objectives['active']}", f"{objectives['valid']} validé(s) SMART · {objectives['drafts']} brouillon(s)", GREEN, GREEN_SOFT, (objectives["achieved"] / objectives["active"]) if objectives["active"] else None),
        ("clock", "Objectifs à risque", str(late_or_risk), f"{objectives['late']} en retard · {objectives['at_risk']} à risque", RED if late_or_risk else MUTED, RED_SOFT if late_or_risk else SUBTLE, None),
        ("checklist", "Actions qualité", f"{actions_done}/{actions_total}", f"{duerp['late_count']} action(s) DUERP en retard", BLUE, BLUE_SOFT, (actions_done / actions_total) if actions_total else None),
    ]
    for i, (icon, title, value, sub, accent, soft, frac) in enumerate(cards):
        widgets.stat_card(kpis, icon, title, value, sub, accent, soft, frac).grid(
            row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6)
        )

    columns = tk.Frame(body, bg=PAGE)
    columns.pack(fill="x", pady=(14, 0))
    left = tk.Frame(columns, bg=PAGE)
    left.pack(side="left", fill="both", expand=True)
    right = tk.Frame(columns, bg=PAGE, width=380)
    right.pack(side="right", fill="y", padx=(12, 0))
    right.pack_propagate(False)

    _objectives_tracking(app, left, objectives)
    _quality_themes(left, metrics)
    _history_card(app, left, active, trend)
    _index_card(right, quality)
    _deadlines_card(app, right, state, objectives)
    _signals_card(right, state, metrics, duerp)
    sc.finish()


def _card(parent, title, subtitle="", icon="chart"):
    card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
    card.pack(fill="x", pady=(0, 12))
    head = tk.Frame(card, bg=CARD)
    head.pack(fill="x", padx=14, pady=(12, 0))
    widgets.icon_canvas(head, icon, 17, ORANGE_DARK, CARD).pack(side="left", padx=(0, 7))
    title_box = tk.Frame(head, bg=CARD)
    title_box.pack(side="left", fill="x", expand=True)
    tk.Label(title_box, text=title, font=(theme.SEMI, 11), bg=CARD, fg=TEXT, anchor="w").pack(fill="x")
    if subtitle:
        tk.Label(title_box, text=subtitle, font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
    return card


def _objectives_tracking(app, parent, objectives):
    card = _card(parent, "Suivi des objectifs", "Les objectifs du diagnostic ouvert, avec leur avancement et leur santé.", "target")
    if not objectives["rows"]:
        widgets.empty_state(
            card,
            "target",
            "Aucun objectif à suivre",
            "Définissez un objectif SMART : il apparaîtra ici avec sa mesure et son échéance.",
            "Définir un objectif",
            lambda: objective_dialog(app),
        ).pack(fill="x", padx=12, pady=8)
        return
    for row in objectives["rows"]:
        obj = row["objective"]
        health = row["health"]
        hfg, hbg = TONES.get(health.get("tone", "muted"), (MUTED, SUBTLE))
        line = tk.Frame(card, bg=SUBTLE, highlightthickness=1, highlightbackground=BORDER, cursor="hand2")
        line.pack(fill="x", padx=12, pady=(0, 7))
        inner = tk.Frame(line, bg=SUBTLE)
        inner.pack(fill="x", padx=10, pady=8)
        top = tk.Frame(inner, bg=SUBTLE)
        top.pack(fill="x")
        tk.Label(
            top,
            text=obj.get("title") or "Objectif",
            font=(theme.SEMI, 9),
            bg=SUBTLE,
            fg=TEXT,
            anchor="w",
            justify="left",
            wraplength=520,
        ).pack(side="left", fill="x", expand=True)
        theme.badge(top, health["label"], hfg, hbg, size=7).pack(side="right")
        theme.badge(top, obj.get("status", "Brouillon"), MUTED, "#eef2f7", size=7).pack(side="right", padx=4)
        letters = tk.Frame(inner, bg=SUBTLE)
        letters.pack(fill="x", pady=(3, 0))
        for key, letter, name in model.SMART_LETTERS:
            ok = row["checks"][key]["valid"]
            fg, bg = (GREEN, GREEN_SOFT) if ok else (AMBER, AMBER_SOFT)
            tk.Label(letters, text=letter, font=(theme.SEMI, 6), bg=bg, fg=fg, width=2).pack(side="left", padx=(0, 2))
        tk.Label(
            letters,
            text=f"Échéance {obj['t'].get('deadline') or '—'} · {obj.get('owner') or 'responsable à définir'}",
            font=font(7),
            bg=SUBTLE,
            fg=MUTED,
        ).pack(side="left", padx=6)
        measure = tk.Frame(inner, bg=SUBTLE)
        measure.pack(fill="x", pady=(4, 0))
        tk.Label(
            measure,
            text=f"{obj['m'].get('baseline') or '—'} → {obj['m'].get('target') or '—'} {obj['m'].get('unit','')} · {model.pct(row['progress'])}",
            font=font(7),
            bg=SUBTLE,
            fg=TEXT,
            anchor="w",
        ).pack(side="left")
        theme.button(measure, "Mettre à jour", lambda o=obj: update_objective_dialog(app, o), kind="secondary", size=7).pack(side="right")
        widgets.progress_bar(inner, row["progress"], ORANGE if health["key"] != "late" else RED, bg=SUBTLE, height=6).pack(fill="x", pady=(3, 0))
        widgets.make_clickable(top, lambda o=obj: objective_dialog(app, o))


def _quality_themes(parent, metrics):
    card = _card(parent, "Qualité par thème", "Avancement des questions évaluées, tous périmètres confondus.", "clipboard")
    for stat in metrics["themes"]:
        progress = stat["progress"] or 0
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=14, pady=3)
        tk.Label(row, text=stat["theme"], font=font(8), bg=CARD, fg=TEXT, width=18, anchor="w").pack(side="left")
        bar_host = tk.Frame(row, bg=CARD)
        bar_host.pack(side="left", fill="x", expand=True, padx=6)
        widgets.progress_bar(bar_host, progress, GREEN if progress >= 0.8 else (ORANGE if progress >= 0.3 else RED), bg=CARD, height=6).pack(fill="x")
        tk.Label(row, text=model.pct(progress), font=font(7, True), bg=CARD, fg=MUTED, width=6, anchor="e").pack(side="right")
        tk.Label(row, text=f"{stat['conform']} conf. · {stat['nc_major'] + stat['nc_minor']} NC", font=font(6), bg=CARD, fg=FAINT, width=16, anchor="e").pack(side="right")
    tk.Frame(card, bg=CARD, height=10).pack()


def _history_card(app, parent, active, trend):
    card = _card(parent, "Historique des diagnostics", "Chaque diagnostic de l’entité est conservé. La barre montre la part des questions évaluées, pas une note de certification.", "folder")
    head = tk.Frame(card, bg=CARD)
    head.pack(fill="x", padx=14, pady=(4, 4))
    theme.button(head, "Nouveau diagnostic daté", lambda: new_diagnostic_dialog(app, active), kind="secondary", size=7).pack(side="right")
    theme.button(head, "Tout l’historique", lambda: open_history(app, active.get("entity_id")), kind="ghost", size=7).pack(side="right", padx=4)

    previous = None
    for item in trend:
        row = tk.Frame(card, bg=SUBTLE if item["id"] != active.get("id") else ORANGE_SOFT, highlightthickness=1, highlightbackground=BORDER, cursor="hand2")
        row.pack(fill="x", padx=12, pady=(0, 5))
        inner = tk.Frame(row, bg=row.cget("bg"))
        inner.pack(fill="x", padx=10, pady=6)
        top = tk.Frame(inner, bg=row.cget("bg"))
        top.pack(fill="x")
        tk.Label(top, text=item["date"], font=(theme.SEMI, 8), bg=row.cget("bg"), fg=TEXT, width=11, anchor="w").pack(side="left")
        tk.Label(top, text=item["label"], font=font(8), bg=row.cget("bg"), fg=TEXT, anchor="w").pack(side="left", fill="x", expand=True)
        if item["id"] == active.get("id"):
            theme.badge(top, "Ouvert", ORANGE_DARK, "#ffedd5", size=6).pack(side="right")
        delta_text = ""
        if previous is not None:
            diff = ((item["quality"] or 0) - (previous["quality"] or 0)) * 100
            delta_text = f"{diff:+.0f} pts"
        tk.Label(top, text=f"{model.pct(item['quality'])} éval.  {delta_text}", font=(theme.SEMI, 8), bg=row.cget("bg"), fg=ORANGE_DARK, width=18, anchor="e").pack(side="right", padx=4)
        widgets.progress_bar(inner, item["quality"] or 0, ORANGE, bg=row.cget("bg"), height=5).pack(fill="x", pady=(3, 1))
        tk.Label(
            inner,
            text=f"{item['evaluated']}/{item['planned']} évaluées · conformité {model.pct(item.get('conformity'))} · {item['risks']} risque(s) DUERP · {item['objectives']} objectif(s)",
            font=font(6),
            bg=row.cget("bg"),
            fg=MUTED,
            anchor="w",
        ).pack(fill="x")
        widgets.make_clickable(row, lambda did=item["id"]: app.switch_dossier(did))
        previous = item
    tk.Frame(card, bg=CARD, height=10).pack()


def _index_card(parent, quality):
    card = _card(parent, "Indice qualité", "Une lecture unique, calculée à partir de quatre signaux.", "chart")
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="x", padx=14, pady=(4, 12))
    top = tk.Frame(body, bg=CARD)
    top.pack(fill="x")
    tk.Label(top, text=model.pct(quality["index"]), font=(theme.SEMI, 28), bg=CARD, fg=ORANGE_DARK).pack(side="left")
    state = "solide" if quality["index"] >= 0.75 else ("en progrès" if quality["index"] >= 0.45 else "à consolider")
    tk.Label(top, text=state, font=(theme.SEMI, 9), bg=CARD, fg=MUTED).pack(side="left", padx=10, pady=(12, 0))
    widgets.progress_bar(body, quality["index"], ORANGE, bg=CARD, height=8).pack(fill="x", pady=(4, 10))
    for component in quality["components"]:
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=3)
        top_line = tk.Frame(row, bg=CARD)
        top_line.pack(fill="x")
        tk.Label(top_line, text=component["label"], font=font(7), bg=CARD, fg=MUTED, anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(top_line, text=model.pct(component["value"]) if component["value"] is not None else "—", font=(theme.SEMI, 8), bg=CARD, fg=TEXT, width=6, anchor="e").pack(side="right")
        tk.Label(top_line, text=f"{component['weight']*100:.0f} %", font=font(6), bg=CARD, fg=FAINT, width=5, anchor="e").pack(side="right")
        if component["value"] is not None:
            widgets.progress_bar(row, component["value"], BLUE, bg=CARD, height=5).pack(fill="x", pady=(2, 0))
    tk.Label(
        body,
        text="35 % avancement · 20 % conformité · 25 % objectifs · 20 % actions. Les poids se répartissent sur les signaux disponibles.",
        font=font(6),
        bg=CARD,
        fg=FAINT,
        anchor="w",
        justify="left",
        wraplength=330,
    ).pack(fill="x", pady=(8, 0))


def _deadlines_card(app, parent, state, objectives):
    card = _card(parent, "Échéances proches", "Objectifs, actions qualité et actions DUERP des 120 prochains jours.", "calendar")
    today = _dt.date.today()
    items = []
    for row in objectives["rows"]:
        obj = row["objective"]
        date = model.parse_date(obj["t"].get("deadline", ""))
        if date is not None:
            items.append((date, "Objectif", obj.get("title", ""), obj))
    for action in state.get("actions", []):
        date = model.parse_date(action.get("deadline", ""))
        if date is not None and action.get("text", "").strip():
            items.append((date, "Action qualité", action.get("text", ""), None))
    for action in state.get("duerp", {}).get("actions", []):
        date = model.parse_date(action.get("deadline", ""))
        if date is not None and action.get("measure", "").strip():
            items.append((date, "Action DUERP", action.get("measure", ""), None))
    items.sort(key=lambda item: item[0])
    shown = 0
    for date, kind, label, obj in items:
        days = (date - today).days
        if days < -30 or days > 120:
            continue
        shown += 1
        if shown > 7:
            break
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=14, pady=2)
        if days < 0:
            day_text, color = f"{abs(days)} j de retard", RED
        elif days == 0:
            day_text, color = "aujourd’hui", AMBER
        else:
            day_text, color = f"dans {days} j", MUTED
        tk.Label(row, text=date.strftime("%d/%m"), font=(theme.SEMI, 7), bg=CARD, fg=TEXT, width=6, anchor="w").pack(side="left")
        tk.Label(row, text=kind, font=font(6), bg={"Objectif": ORANGE_SOFT, "Action qualité": BLUE_SOFT, "Action DUERP": VIOLET_SOFT}.get(kind, SUBTLE), fg=MUTED, padx=4).pack(side="left", padx=(0, 5))
        tk.Label(row, text=theme.truncate(label, 42), font=font(7), bg=CARD, fg=TEXT, anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(row, text=day_text, font=font(6, True), bg=CARD, fg=color).pack(side="right")
        if obj is not None:
            widgets.make_clickable(row, lambda o=obj: objective_dialog(app, o))
    if shown == 0:
        tk.Label(
            card,
            text="Aucune échéance dans les 120 jours. Ajoutez des dates aux objectifs et aux actions pour alimenter ce suivi.",
            font=font(8),
            bg=CARD,
            fg=MUTED,
            anchor="w",
            justify="left",
            wraplength=330,
        ).pack(fill="x", padx=14, pady=(4, 12))
    else:
        tk.Frame(card, bg=CARD, height=10).pack()


def _signals_card(parent, state, metrics, duerp):
    card = _card(parent, "Signaux qualité", "Ce qui appelle une décision maintenant.", "warning")
    body = tk.Frame(card, bg=CARD)
    body.pack(fill="x", padx=14, pady=(4, 12))
    signals = [
        ("Questions évaluées", f"{metrics['evaluated']}/{metrics['planned']}", BLUE),
        ("Points satisfaits", model.pct(metrics["conformity"]), GREEN),
        ("Non-conformités", str(model.nc_total(metrics)), RED if model.nc_total(metrics) else GREEN),
        ("Risques critiques", str(metrics["risks_critique"]), RED if metrics["risks_critique"] else GREEN),
        ("Conformité DUERP", model.pct(duerp["compliance"]), ORANGE),
        ("Actions DUERP en retard", str(duerp["late_count"]), RED if duerp["late_count"] else GREEN),
    ]
    for label, value, color in signals:
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label, font=font(8), bg=CARD, fg=MUTED, anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(row, text=value, font=(theme.SEMI, 9), bg=CARD, fg=color, width=9, anchor="e").pack(side="right")
    tk.Frame(body, bg=BORDER, height=1).pack(fill="x", pady=6)
    tk.Label(
        body,
        text="Le tableau de bord ne remplace pas la décision : il montre où l’écart se creuse entre l’objectif et la preuve.",
        font=font(7),
        bg=CARD,
        fg=MUTED,
        anchor="w",
        justify="left",
        wraplength=330,
    ).pack(fill="x")


def export_tracking(app, active):
    try:
        path = model.export_quality_html(app.state, app.workspace, active.get("id"))
    except Exception as exc:  # noqa: BLE001 - shown as a toast
        app.toast(f"Export impossible : {exc}")
        return
    app.toast(f"Suivi exporté : {os.path.basename(path)}")
