# -*- coding: utf-8 -*-
"""Assistant — questions en langage naturel sur le dossier.

L'assistant répond localement, sans service externe et sans SQL Server : il
lit les documents deja valides du dossier et les agrege. Aucune donnée ne
quitte l'ordinateur.

La réponse est un dictionnaire stable, utilisee par le bureau (ui.py), par le
navigateur (webapp.py + web/app.js) et par les auto-tests :

    {
      "version": 1,
      "intent": "revenue",
      "title": "Chiffre d'affaires",
      "answer": "Sur l'exercice 2026, ...",
      "cards": [{"label", "value", "hint", "tone"}],
      "rows": [{"label", "value", "detail"}],
      "actions": [{"label", "screen", "web_view"}],
      "suggestions": ["...", "..."],
      "facts": {...},
      "basis": "Calculé sur ...",
    }

Les questions sont reconnues par mots-cles francais (accents et casse
ignores). Les montants restent en euros : le dossier ne gère qu'une devise.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

import model

VERSION = 1

SUGGESTIONS = [
    "Quel est mon chiffre d'affaires de l'exercice ?",
    "Quels sont mes 5 meilleurs clients ?",
    "Quelles factures sont échues ?",
    "Quels articles sont sous le seuil de réapprovisionnement ?",
    "Quel est le montant de TVA collectée ?",
    "Quels clients n'ont pas commande depuis un an ?",
    "Quels devis sont encore ouverts ?",
    "Combien d'articles et de clients ai-je ?",
]

QUESTION_HELP = (
    "Je reponds a partir des pièces validées du dossier : ventes, achats, "
    "échéances, règlements, stocks et tiers. Demandez par exemple le chiffre "
    "d'affaires, la marge, les meilleurs clients ou articles, les impayes, la "
    "TVA, les devis ouverts, les articles sous seuil ou les clients dormants. "
    "Une période peut etre précisée : ce mois, ce trimestre, cette année, "
    "l'année dernière, ou une année comme 2025."
)

BASIS_DOCUMENTS = (
    "Calculé sur les factures et avoirs validés du dossier (devis, commandes "
    "et bons de livraison exclus), sans service externe."
)
BASIS_COMMITMENTS = (
    "Calculé sur les échéances ouvertes du dossier : une échéance est échue "
    "quand sa date est passée et que son restant dû est positif."
)

_INTENTS = (
    "help", "top_clients", "top_items", "dormant", "overdue", "exceed",
    "stock", "quotes", "orders", "vat", "payments", "counts", "margin",
    "revenue",
)

_ACTION_SCREENS = {
    "sales_docs": ("Documents de vente", "documents-sale"),
    "commitments_clients": ("Échéancier clients", "commitments"),
    "customers": ("Clients | Prospects", "clients"),
    "items": ("Articles", "items"),
    "stock": ("Stocks & mouvements", "stock"),
    "replenish": ("Réapprovisionnement", "items"),
    "reminders": ("Relances", "commitments"),
    "inventory": ("Inventaire", "stock"),
    "settlements": ("Règlements", "commitments"),
    "fec": ("Export FEC", "settings"),
}


# ---------------------------------------------------------------------------
# petits utilitaires
# ---------------------------------------------------------------------------
def normalise(text):
    """Minuscules sans accents, espaces compactes, apostrophe droite."""
    value = unicodedata.normalize("NFKD", str(text or ""))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.replace("\u2019", "'").replace("\u2018", "'")
    return re.sub(r"\s+", " ", value).strip().lower()


def _amount(value):
    return model.money(value)


def _pct(value):
    return model.number_fr(value, 1) + " %"


def _card(label, value, hint="", tone="blue"):
    return {"label": label, "value": value, "hint": hint, "tone": tone}


def _row(label, value, detail=""):
    return {"label": label, "value": value, "detail": detail}


def _n(count, singular, plural=None):
    """Nombre et nom accordés : « 1 client », « 2 clients »."""
    word = singular if count <= 1 else (plural or singular + "s")
    return f"{count} {word}"


def _actions(*keys):
    out = []
    for key in keys:
        if key in _ACTION_SCREENS:
            label, web = _ACTION_SCREENS[key]
            out.append({"label": label, "screen": key, "web_view": web})
    return out


def _reply(intent, title, answer, cards=None, rows=None, actions=None,
           facts=None, basis=BASIS_DOCUMENTS):
    return {
        "version": VERSION,
        "intent": intent,
        "title": title,
        "answer": answer,
        "cards": cards or [],
        "rows": rows or [],
        "actions": actions or [],
        "suggestions": list(SUGGESTIONS),
        "facts": facts or {},
        "basis": basis,
    }


# ---------------------------------------------------------------------------
# periode
# ---------------------------------------------------------------------------
def _month_bounds(day):
    start = day.replace(day=1)
    if start.month == 12:
        end = dt.date(start.year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        end = dt.date(start.year, start.month + 1, 1) - dt.timedelta(days=1)
    return start, end


def _quarter_bounds(day):
    first_month = ((day.month - 1) // 3) * 3 + 1
    start = dt.date(day.year, first_month, 1)
    if first_month == 10:
        end = dt.date(day.year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        end = dt.date(day.year, first_month + 3, 1) - dt.timedelta(days=1)
    return start, end


def period_of(dossier, text):
    """Période demandee dans la question, sinon l'exercice du dossier."""
    n = normalise(text)
    today = model.today()
    year = dossier.exercise_year()
    start = dt.date(year, 1, 1)
    end = dt.date(year, 12, 31)
    label = f"l'exercice {year}"
    annual = True
    if "mois dernier" in n:
        prev = today.replace(day=1) - dt.timedelta(days=1)
        start, end = _month_bounds(prev)
        label = start.strftime("%B %Y")
        annual = False
    elif "ce mois" in n or "mois en cours" in n:
        start, end = _month_bounds(today)
        label = "le mois en cours"
        annual = False
    elif "trimestre dernier" in n:
        prev = _quarter_bounds(today)[0] - dt.timedelta(days=1)
        start, end = _quarter_bounds(prev)
        label = f"le {start.month}e trimestre {start.year}"
        annual = False
    elif "ce trimestre" in n or "trimestre en cours" in n:
        start, end = _quarter_bounds(today)
        label = "le trimestre en cours"
        annual = False
    elif "annee derniere" in n or "n-1" in n or "an dernier" in n:
        year -= 1
        start, end = dt.date(year, 1, 1), dt.date(year, 12, 31)
        label = f"l'exercice {year}"
        annual = True
    elif "cette annee" in n or "annee en cours" in n or "exercice" in n:
        label = f"l'exercice {year}"
        annual = True
    else:
        found = re.search(r"\b(20\d{2})\b", n)
        if found:
            year = int(found.group(1))
            start, end = dt.date(year, 1, 1), dt.date(year, 12, 31)
            label = f"l'exercice {year}"
            annual = True
    return {
        "start": start, "end": end, "label": label, "annual": annual,
        "year": year, "start_iso": start.isoformat(), "end_iso": end.isoformat(),
    }


def _in_period(value, period):
    day = model.parse_date(value)
    return bool(day and period["start"] <= day <= period["end"])


def _limit(text, default=5):
    n = normalise(text)
    found = re.search(r"\btop\s*(\d{1,3})\b", n)
    if not found:
        found = re.search(r"\b(\d{1,3})\s+(?:meilleurs?|premiers?|plus gros)\b", n)
    if not found:
        found = re.search(r"\b(\d{1,2})\b", n)
    value = int(found.group(1)) if found else default
    return max(1, min(50, value))


# ---------------------------------------------------------------------------
# agregats
# ---------------------------------------------------------------------------
def sale_documents(dossier, period):
    """Factures et avoirs valides de la période."""
    out = []
    for doc in dossier.documents:
        if doc.get("flow") != "sale" or not doc.get("validation_state"):
            continue
        typ = int(doc.get("type", 0) or 0)
        if typ not in (2, 9):
            continue
        if not _in_period(doc.get("date"), period):
            continue
        sign = -1 if typ == 9 else 1
        totals = doc.get("totals") or {}
        out.append({
            "doc": doc, "sign": sign,
            "ht": sign * model.parse_number(totals.get("amount_ht")),
            "vat": sign * model.parse_number(totals.get("vat")),
            "ttc": sign * model.parse_number(totals.get("amount_ttc")),
            "margin": sign * model.parse_number(totals.get("margin")),
            "cost": sign * model.parse_number(totals.get("cost")),
            "day": model.parse_date(doc.get("date")),
        })
    return out


def sales_summary(dossier, period):
    rows = sale_documents(dossier, period)
    ht = sum(r["ht"] for r in rows)
    vat = sum(r["vat"] for r in rows)
    ttc = sum(r["ttc"] for r in rows)
    margin = sum(r["margin"] for r in rows)
    return {
        "rows": rows, "ht": ht, "vat": vat, "ttc": ttc, "margin": margin,
        "count": len(rows),
        "invoice_count": sum(1 for r in rows if int(r["doc"].get("type")) == 2),
        "credit_count": sum(1 for r in rows if int(r["doc"].get("type")) == 9),
        "rate": (margin / ht * 100) if ht else 0.0,
        "average": (ht / len(rows)) if rows else 0.0,
    }


def client_totals(dossier, period):
    values = {}
    for row in sale_documents(dossier, period):
        pid = row["doc"].get("partner_id") or ""
        item = values.setdefault(pid, {"ht": 0.0, "margin": 0.0, "count": 0})
        item["ht"] += row["ht"]
        item["margin"] += row["margin"]
        item["count"] += 1
    out = []
    for pid, value in values.items():
        partner = dossier.partner(pid)
        if not partner:
            continue
        value["partner"] = partner
        value["name"] = partner.get("name") or pid
        out.append(value)
    return out


def item_totals(dossier, period):
    values = {}
    for row in sale_documents(dossier, period):
        sign = row["sign"]
        for line in row["doc"].get("lines", []):
            item_id = line.get("item_id")
            if not item_id:
                continue
            qty = sign * model.parse_number(line.get("qty"))
            ht = sign * model.parse_number(line.get("net_ht"))
            cost = sign * (model.parse_number(line.get("cost"))
                           * model.parse_number(line.get("qty")))
            value = values.setdefault(
                item_id, {"qty": 0.0, "ht": 0.0, "margin": 0.0})
            value["qty"] += qty
            value["ht"] += ht
            value["margin"] += ht - cost
    out = []
    for item_id, value in values.items():
        item = dossier.item(item_id)
        value["item"] = item
        value["name"] = (item or {}).get("caption") or item_id
        out.append(value)
    return out


def open_quotes(dossier):
    return sorted(
        [d for d in dossier.documents
         if d.get("flow") == "sale" and int(d.get("type", 0) or 0) == 1
         and not d.get("validation_state")],
        key=lambda d: d.get("date", ""))


def open_orders(dossier):
    return sorted(
        [d for d in dossier.documents
         if d.get("flow") == "sale" and int(d.get("type", 0) or 0) == 4
         and model.parse_number(d.get("remaining_to_deliver")) > 0],
        key=lambda d: d.get("date", ""))


def dormant_clients(dossier, days=365):
    """Clients actifs dont la dernière facture remonte a plus de `days` jours."""
    horizon = model.today() - dt.timedelta(days=days)
    last = {}
    for doc in dossier.documents:
        if doc.get("flow") != "sale" or not doc.get("validation_state"):
            continue
        if int(doc.get("type", 0) or 0) not in (2, 9):
            continue
        day = model.parse_date(doc.get("date"))
        pid = doc.get("partner_id") or ""
        if day and (pid not in last or day > last[pid][0]):
            last[pid] = (day, doc)
    out = []
    for partner in dossier.partners:
        if partner.get("kind") != "customer":
            continue
        if int(partner.get("active_state", 0) or 0) != 0:
            continue
        if partner.get("is_prospect"):
            continue
        history = last.get(partner.get("id"))
        if not history:
            continue
        day, doc = history
        if day < horizon:
            out.append({
                "partner": partner,
                "name": partner.get("name") or partner.get("id"),
                "last_date": day,
                "days": (model.today() - day).days,
                "doc_number": doc.get("number", ""),
                "pending": dossier.partner_current_amount(partner.get("id")),
            })
    return sorted(out, key=lambda row: row["days"], reverse=True)


def vat_totals(dossier, period):
    groups = {}
    for row in sale_documents(dossier, period):
        totals = row["doc"].get("totals") or {}
        for group in totals.get("vat_groups") or []:
            rate = model.parse_number(group.get("rate"))
            entry = groups.setdefault(rate, {"base": 0.0, "vat": 0.0})
            entry["base"] += row["sign"] * model.parse_number(group.get("base"))
            entry["vat"] += row["sign"] * model.parse_number(group.get("vat"))
    return groups


def payment_totals(dossier, period):
    incoming = outgoing = 0.0
    by_mode = {}
    count = 0
    for settlement in dossier.data.get("settlements") or []:
        if not _in_period(settlement.get("date"), period):
            continue
        amount = model.parse_number(settlement.get("amount"))
        kind = settlement.get("kind")
        if kind == "supplier":
            outgoing += amount
        else:
            incoming += amount
        mode = settlement.get("mode") or "Autre"
        by_mode[mode] = by_mode.get(mode, 0.0) + amount
        count += 1
    return {
        "incoming": incoming, "outgoing": outgoing, "net": incoming - outgoing,
        "count": count, "by_mode": by_mode,
    }


# ---------------------------------------------------------------------------
# reponses
# ---------------------------------------------------------------------------
def _help(question=""):
    return _reply(
        "help", "Assistant du dossier",
        "Je peux repondre sur l'activité commerciale du dossier, sans connexion "
        "externe. Posez une question en francais ; je calcule la réponse dans "
        "les données deja enregistrees.", rows=[
            _row("Chiffre d'affaires et marge", "ventes", "CA net HT, marge, panier moyen"),
            _row("Classements", "clients / articles", "meilleurs clients, meilleures ventes"),
            _row("Trésorerie", "impayes / règlements", "échéances échues, encaissements"),
            _row("Stocks", "seuils / ruptures", "articles a réapprovisionner"),
            _row("Portefeuille", "devis / commandes", "devis ouverts, commandes à livrer"),
            _row("Fiscalite", "TVA", "TVA collectée par taux"),
        ], actions=_actions("sales_docs", "commitments_clients", "items"),
        facts={"intent": "help"}, basis="Aucune donnée n'est envoyee a l'exterieur.")


def _revenue(dossier, period):
    summary = sales_summary(dossier, period)
    kpis = dossier.kpis()
    delta = kpis.get("delta", 0.0) if period["annual"] else 0.0
    trend = ""
    if period["annual"] and kpis.get("ca_prev"):
        sense = "une hausse" if delta >= 0 else "une baisse"
        trend = (f" Cela représente {sense} de {_pct(abs(delta))} par rapport "
                 f"à l'exercice {period['year'] - 1}.")
    answer = (
        f"Sur {period['label']}, le chiffre d'affaires net HT atteint "
        f"{_amount(summary['ht'])} avec {summary['count']} pièce(s) validée(s) "
        f"({summary['invoice_count']} facture(s) et {summary['credit_count']} avoir(s)). "
        f"La marge brute est de {_amount(summary['margin'])}, soit "
        f"{_pct(summary['rate'])} du CA.{trend}")
    cards = [
        _card("CA net HT", _amount(summary["ht"]),
              f"{summary['count']} pièce(s) validée(s)", "orange"),
        _card("Marge brute", _amount(summary["margin"]),
              f"{_pct(summary['rate'])} du CA", "green"),
        _card("TVA collectée", _amount(summary["vat"]),
              f"TTC {_amount(summary['ttc'])}", "blue"),
        _card("Panier moyen", _amount(summary["average"]),
              "par facture ou avoir", "purple"),
    ]
    clients = sorted(client_totals(dossier, period), key=lambda r: -r["ht"])[:5]
    rows = [_row(row["name"], _amount(row["ht"]),
                 f"{_pct(row['ht'] / summary['ht'] * 100) if summary['ht'] else '0 %'} du CA")
            for row in clients]
    if not rows:
        rows = [_row("Aucune pièce validée sur la période", "0 €",
                     "Les devis, commandes et bons de livraison ne comptent pas.")]
    return _reply(
        "revenue", "Chiffre d'affaires",
        answer, cards=cards, rows=rows,
        actions=_actions("sales_docs", "commitments_clients"),
        facts={"ht": round(summary["ht"], 3), "margin": round(summary["margin"], 3),
               "vat": round(summary["vat"], 3), "count": summary["count"],
               "period": period["start_iso"], "end": period["end_iso"],
               "delta": delta})


def _margin(dossier, period):
    summary = sales_summary(dossier, period)
    best = sorted(client_totals(dossier, period), key=lambda r: -r["margin"])[:5]
    rows = [_row(row["name"], _amount(row["margin"]),
                 f"CA {_amount(row['ht'])}")
            for row in best]
    if not rows:
        rows = [_row("Aucune marge calculée sur la période", "0 €", "")]
    answer = (
        f"Sur {period['label']}, la marge brute s'élève à "
        f"{_amount(summary['margin'])} pour {_amount(summary['ht'])} de CA net HT, "
        f"soit un taux de marge de {_pct(summary['rate'])}. Le coût des articles "
        f"vendus est de {_amount(summary['ht'] - summary['margin'])}.")
    cards = [
        _card("Marge brute", _amount(summary["margin"]), "HT", "green"),
        _card("Taux de marge", _pct(summary["rate"]), "marge / CA", "blue"),
        _card("CA net HT", _amount(summary["ht"]), "ventes validées", "orange"),
        _card("Coût des ventes", _amount(summary["ht"] - summary["margin"]),
              "prix d'achat ou PUMP", "purple"),
    ]
    return _reply(
        "margin", "Marge brute", answer, cards=cards, rows=rows,
        actions=_actions("sales_docs", "items"),
        facts={"margin": round(summary["margin"], 3),
               "rate": round(summary["rate"], 3),
               "cost": round(summary["ht"] - summary["margin"], 3),
               "period": period["start_iso"]})


def _top_clients(dossier, period, limit, by_margin):
    summary = sales_summary(dossier, period)
    clients = sorted(client_totals(dossier, period),
                     key=lambda r: -(r["margin"] if by_margin else r["ht"]))
    clients = [row for row in clients if (row["margin"] if by_margin else row["ht"]) > 0]
    top = clients[:limit]
    metric = "la marge" if by_margin else "le CA"
    total_top = sum(row["margin"] if by_margin else row["ht"] for row in top)
    base = summary["margin"] if by_margin else summary["ht"]
    share = (total_top / base * 100) if base else 0.0
    if by_margin:
        answer = (
            f"Vos {len(top)} premiers clients en marge nette sur {period['label']} "
            f"totalisent {_amount(total_top)} de marge, soit {_pct(share)} de la "
            f"marge de la période ({_amount(base)}).")
    else:
        answer = (
            f"Vos {len(top)} premiers clients sur {period['label']} totalisent "
            f"{_amount(total_top)} de CA net HT, soit {_pct(share)} du CA de la "
            f"période ({_amount(base)}).")
    if not top:
        answer = (f"Aucune facture validée sur {period['label']} : aucun classement "
                  f"client ne peut etre calcule.")
    rows = []
    for index, row in enumerate(top, 1):
        value = row["margin"] if by_margin else row["ht"]
        rows.append(_row(f"{index}. {row['name']}", _amount(value),
                         f"{row['count']} pièce(s) · CA {_amount(row['ht'])}"))
    cards = [
        _card(f"Top {len(top)} clients", _amount(total_top),
              "marge" if by_margin else "CA net HT", "orange"),
        _card("Part du total", _pct(share), "de la période", "blue"),
        _card("Clients facturés", str(len(clients)), "sur la période", "purple"),
        _card("Marge totale", _amount(summary["margin"]),
              f"{_pct(summary['rate'])} du CA", "green"),
    ]
    return _reply(
        "top_clients", "Meilleurs clients" if not by_margin else "Meilleurs clients en marge",
        answer, cards=cards, rows=rows,
        actions=_actions("customers", "sales_docs"),
        facts={"count": len(top), "total": round(total_top, 3),
               "share": round(share, 3), "metric": "margin" if by_margin else "ht",
               "limit": limit, "period": period["start_iso"]})


def _top_items(dossier, period, limit):
    summary = sales_summary(dossier, period)
    items = sorted([row for row in item_totals(dossier, period) if row["ht"] > 0],
                   key=lambda r: -r["ht"])
    top = items[:limit]
    total = sum(row["ht"] for row in top)
    share = (total / summary["ht"] * 100) if summary["ht"] else 0.0
    answer = (
        f"Sur {period['label']}, les {len(top)} articles les plus vendus "
        f"représentent {_amount(total)} de CA HT, soit {_pct(share)} du total. "
        f"Le premier est {top[0]['name']} avec {_amount(top[0]['ht'])}."
        if top else
        f"Aucune vente d'article validée sur {period['label']}.")
    rows = []
    for index, row in enumerate(top, 1):
        rows.append(_row(
            f"{index}. {row['name']}", _amount(row["ht"]),
            f"{model.number_fr(row['qty'], 2)} vendu(s) · marge {_amount(row['margin'])}"))
    cards = [
        _card("Top articles", _amount(total), f"les {len(top)} premiers", "orange"),
        _card("Part du CA", _pct(share), "de la période", "blue"),
        _card("Articles vendus", str(len(items)), "références distinctes", "purple"),
        _card("Quantité totale", model.number_fr(sum(row["qty"] for row in items), 2),
              "toutes références", "green"),
    ]
    return _reply(
        "top_items", "Meilleures ventes", answer, cards=cards, rows=rows,
        actions=_actions("items", "sales_docs"),
        facts={"count": len(top), "total": round(total, 3),
               "share": round(share, 3), "limit": limit,
               "period": period["start_iso"]})


def _overdue(dossier):
    late = dossier.open_commitments("customer", late_only=True)
    total = sum(model.parse_number(c.get("remaining")) for c in late)
    clients = {c.get("partner_id") for c in late}
    oldest = 0
    rows = []
    for commitment in sorted(late, key=lambda c: c.get("due_date", "")):
        day = model.parse_date(commitment.get("due_date"))
        delay = (model.today() - day).days if day else 0
        oldest = max(oldest, delay)
        rows.append(_row(
            commitment.get("doc_number") or commitment.get("document_number") or "Échéance",
            _amount(commitment.get("remaining")),
            f"{commitment.get('partner_name', '')} · échue depuis {delay} j"))
    if late:
        count = len(late)
        n_clients = len(clients)
        answer = (
            f"{_n(count, 'échéance')} "
            f"{'sont échues' if count > 1 else 'est échue'} pour {_amount(total)}, "
            f"{'concernent' if n_clients > 1 else 'concerne'} "
            f"{_n(n_clients, 'client')} ; "
            f"{'la plus ancienne a' if count > 1 else 'elle a'} {oldest} jours "
            f"de retard.")
    else:
        answer = "Aucune échéance client échue : tous les règlements sont à jour."
    cards = [
        _card("Total échu", _amount(total), f"{len(late)} échéance(s)", "red"),
        _card("Clients concernés", str(len(clients)), "avec au moins une échéance", "orange"),
        _card("Plus ancien retard", f"{oldest} j", "depuis la date d'échéance", "purple"),
        _card("Encours client", _amount(dossier.kpis().get("unpaid", 0.0)),
              "toutes échéances confondues", "blue"),
    ]
    return _reply(
        "overdue", "Factures échues", answer, cards=cards,
        rows=rows[:10] or [_row("Aucune échéance échue", "0 €", "Tout est réglé.")],
        actions=_actions("commitments_clients", "reminders"),
        facts={"total": round(total, 3), "count": len(late),
               "clients": len(clients), "oldest_days": oldest},
        basis=BASIS_COMMITMENTS)


def _exceed(dossier):
    rows = []
    total = 0.0
    for partner in dossier.clients(True, True):
        exceed = dossier.partner_exceed_amount(partner.get("id"))
        if exceed > 0:
            total += exceed
            rows.append(_row(
                partner.get("name") or partner.get("id"), _amount(exceed),
                f"encours {_amount(dossier.partner_current_amount(partner.get('id')))} "
                f"· plafond {_amount(partner.get('allowed_amount'))}"))
    if rows:
        answer = (
            f"{_n(len(rows), 'client')} "
            f"{'dépassent' if len(rows) > 1 else 'dépasse'} leur encours "
            f"autorisé, pour {_amount(total)} au total. Les factures peuvent "
            f"être bloquées à la validation selon le réglage du dossier.")
    else:
        answer = "Aucun client ne dépasse son encours autorisé."
    cards = [
        _card("Clients en dépassement", str(len(rows)), "encours > plafond", "red"),
        _card("Cumul du dépassement", _amount(total), "au-delà des plafonds", "orange"),
        _card("Encours client", _amount(dossier.kpis().get("unpaid", 0.0)),
              "toutes échéances", "blue"),
        _card("Plafonds définis", str(sum(1 for p in dossier.clients(True, True)
                                          if model.parse_number(p.get("allowed_amount")) > 0)),
              "clients avec un encours autorisé", "purple"),
    ]
    return _reply(
        "exceed", "Encours dépassés", answer, cards=cards,
        rows=rows or [_row("Aucun dépassement", "0 €", "Les plafonds sont respectés.")],
        actions=_actions("customers", "sales_docs"),
        facts={"count": len(rows), "total": round(total, 3)},
        basis="Encours = encours initial reporté + solde des échéances client ouvertes.")


def _dormant(dossier, period):
    rows_data = dormant_clients(dossier)
    total = sum(row["pending"] for row in rows_data)
    if rows_data:
        count = len(rows_data)
        negative = "n'ont" if count > 1 else "n'a"
        billed = "facturés" if count > 1 else "facturé"
        answer = (
            f"{_n(count, 'client')} {'actifs' if count > 1 else 'actif'} "
            f"{negative} pas été {billed} depuis plus d'un an. Le plus ancien "
            f"est {rows_data[0]['name']} ({rows_data[0]['days']} jours).")
    else:
        answer = ("Tous les clients actifs ont été facturés dans les douze "
                  "derniers mois.")
    cards = [
        _card("Clients dormants", str(len(rows_data)), "sans facture depuis 12 mois", "orange"),
        _card("Encours résiduel", _amount(total), "sur ces clients", "red"),
        _card("Clients actifs", str(len([p for p in dossier.clients(True, False)
                                         if not p.get("is_prospect")])),
              "hors prospects", "blue"),
        _card("Plus ancien", f"{rows_data[0]['days']} j" if rows_data else "0 j",
              rows_data[0]["name"] if rows_data else "aucun", "purple"),
    ]
    rows = [_row(row["name"], _amount(row["pending"]),
                 f"dernière facture {model.fr_date(row['last_date'])} "
                 f"({row['days']} j) · doc {row['doc_number']}")
            for row in rows_data[:10]]
    if not rows:
        rows = [_row("Aucun client dormant", "0 €",
                     "Tous les clients actifs ont commande cette année.")]
    return _reply(
        "dormant", "Clients dormants", answer, cards=cards, rows=rows,
        actions=_actions("customers", "reminders"),
        facts={"count": len(rows_data), "pending": round(total, 3),
               "period": period["start_iso"]})


def _stock(dossier):
    low = sorted(dossier.low_stock(),
                 key=lambda it: model.parse_number(it.get("real_stock"))
                 - model.parse_number(it.get("reorder_level")))
    missing = sum(max(0.0, model.parse_number(it.get("reorder_level"))
                      - model.parse_number(it.get("real_stock"))) for it in low)
    ruptures = [it for it in low if model.parse_number(it.get("real_stock")) <= 0]
    cost = sum(max(0.0, model.parse_number(it.get("reorder_level"))
                   - model.parse_number(it.get("real_stock")))
               * model.parse_number(it.get("purchase_price")) for it in low)
    if low:
        count = len(low)
        answer = (
            f"{_n(count, 'article')} "
            f"{'gérés' if count > 1 else 'géré'} en stock "
            f"{'sont' if count > 1 else 'est'} au seuil ou en dessous, dont "
            f"{len(ruptures)} en rupture. Il manque "
            f"{model.number_fr(missing, 2)} unité(s) pour atteindre les seuils, "
            f"pour environ {_amount(cost)} au prix d'achat.")
    else:
        answer = ("Aucun article géré en stock n'est sous son seuil de "
                  "réapprovisionnement.")
    cards = [
        _card("Articles sous seuil", str(len(low)), "stock réel <= seuil", "orange"),
        _card("En rupture", str(len(ruptures)), "stock nul ou négatif", "red"),
        _card("Unités manquantes", model.number_fr(missing, 2), "pour atteindre le seuil", "purple"),
        _card("Valeur d'achat", _amount(cost), "estimation au prix d'achat", "blue"),
    ]
    rows = [_row(
        f"{it.get('id')} · {it.get('caption')}", model.number_fr(it.get("real_stock"), 2),
        f"seuil {model.number_fr(it.get('reorder_level'), 2)} · "
        f"virtuel {model.number_fr(it.get('virtual_stock'), 2)}")
        for it in low[:15]]
    if not rows:
        rows = [_row("Aucun article sous seuil", "—", "Les stocks sont suffisants.")]
    return _reply(
        "stock", "Articles à réapprovisionner", answer, cards=cards, rows=rows,
        actions=_actions("replenish", "stock"),
        facts={"count": len(low), "ruptures": len(ruptures),
               "missing": round(missing, 3), "cost": round(cost, 3)},
        basis="Seuls les biens avec « Géré en stock » et un seuil sont contrôlés.")


def _quotes(dossier):
    quotes = open_quotes(dossier)
    total = sum(model.parse_number((q.get("totals") or {}).get("amount_ht"))
                for q in quotes)
    today = model.today()
    soon = []
    for quote in quotes:
        validity = model.parse_date(quote.get("validity_date"))
        if validity and 0 <= (validity - today).days <= 7:
            soon.append(quote)
    if quotes:
        answer = (
            f"{len(quotes)} devis "
            f"{'sont encore ouverts' if len(quotes) > 1 else 'est encore ouvert'} "
            f"pour {_amount(total)} HT ; {len(soon)} "
            f"{'arrivent' if len(soon) > 1 else 'arrive'} à échéance dans les "
            f"sept prochains jours.")
    else:
        answer = ("Aucun devis ouvert : tous les devis sont transformés ou "
                  "scellés.")
    cards = [
        _card("Devis ouverts", str(len(quotes)), "non valides", "orange"),
        _card("Montant HT", _amount(total), "portefeuille commercial", "green"),
        _card("Échéance < 7 j", str(len(soon)), "à relancer", "red"),
        _card("Plus ancien", model.fr_date(quotes[0].get("date")) if quotes else "—",
              quotes[0].get("number", "") if quotes else "", "purple"),
    ]
    rows = [_row(
        f"{q.get('number', '')} · {q.get('partner_name', '')}",
        _amount((q.get("totals") or {}).get("amount_ht")),
        f"date {model.fr_date(q.get('date'))} · validité "
        f"{model.fr_date(q.get('validity_date'))}")
        for q in quotes[:10]]
    if not rows:
        rows = [_row("Aucun devis ouvert", "0 €", "")]
    return _reply(
        "quotes", "Devis en cours", answer, cards=cards, rows=rows,
        actions=_actions("sales_docs"),
        facts={"count": len(quotes), "total": round(total, 3),
               "expiring": len(soon)})


def _orders(dossier):
    orders = open_orders(dossier)
    remaining = sum(model.parse_number(o.get("remaining_to_deliver")) for o in orders)
    clients = {o.get("partner_id") for o in orders}
    if orders:
        count = len(orders)
        answer = (
            f"{_n(count, 'commande')} client "
            f"{'restent' if count > 1 else 'reste'} à livrer, pour "
            f"{_amount(remaining)} TTC de reliquat. Le plus ancien document est "
            f"{orders[0].get('number', '')}.")
    else:
        answer = "Aucune commande client en attente de livraison."
    cards = [
        _card("Commandes à livrer", str(len(orders)), "reliquat > 0", "orange"),
        _card("Reliquat TTC", _amount(remaining), "à livrer ou facturer", "blue"),
        _card("Clients concernés", str(len(clients)), "", "purple"),
        _card("Plus ancienne", model.fr_date(orders[0].get("date")) if orders else "—",
              orders[0].get("number", "") if orders else "", "green"),
    ]
    rows = [_row(
        f"{o.get('number', '')} · {o.get('partner_name', '')}",
        _amount(o.get("remaining_to_deliver")),
        f"date {model.fr_date(o.get('date'))} · total "
        f"{_amount((o.get('totals') or {}).get('amount_ttc'))}")
        for o in orders[:10]]
    if not rows:
        rows = [_row("Aucune commande à livrer", "0 €", "")]
    return _reply(
        "orders", "Commandes à livrer", answer, cards=cards, rows=rows,
        actions=_actions("sales_docs"),
        facts={"count": len(orders), "remaining": round(remaining, 3)})


def _vat(dossier, period):
    groups = vat_totals(dossier, period)
    total_vat = sum(v["vat"] for v in groups.values())
    total_base = sum(v["base"] for v in groups.values())
    rows = [_row(f"Taux {model.pct_text(rate)} %", _amount(value["vat"]),
                 f"base HT {_amount(value['base'])}")
            for rate, value in sorted(groups.items())]
    if not rows:
        rows = [_row("Aucune TVA collectée", "0 €", "aucune facture validée")]
    answer = (
        f"Sur {period['label']}, la TVA collectée s'élève à {_amount(total_vat)} "
        f"pour une base HT de {_amount(total_base)}. Le détail par taux est "
        f"affiché ci-dessous." if groups else
        f"Aucune TVA collectée sur {period['label']}.")
    cards = [
        _card("TVA collectée", _amount(total_vat), "factures moins avoirs", "blue"),
        _card("Base HT", _amount(total_base), "assiette taxée", "orange"),
        _card("Taux utilisés", str(len(groups)), "taux distincts", "purple"),
        _card("TVA sur encaissements",
              "Oui" if (dossier.settings.get("vat") or {}).get("payment_mode")
              == "Encaissements" else "Non",
              "réglage du dossier", "green"),
    ]
    return _reply(
        "vat", "TVA collectée", answer, cards=cards, rows=rows,
        actions=_actions("sales_docs", "fec"),
        facts={"vat": round(total_vat, 3), "base": round(total_base, 3),
               "rates": sorted(groups.keys()), "period": period["start_iso"]})


def _payments(dossier, period):
    totals = payment_totals(dossier, period)
    rows = [_row(mode, _amount(amount), "règlements de la période")
            for mode, amount in sorted(totals["by_mode"].items(), key=lambda kv: -kv[1])]
    if not rows:
        rows = [_row("Aucun règlement sur la période", "0 €", "")]
    answer = (
        f"Sur {period['label']}, les encaissements atteignent "
        f"{_amount(totals['incoming'])} et les décaissements "
        f"{_amount(totals['outgoing'])}, soit un solde de {_amount(totals['net'])} "
        f"pour {_n(totals['count'], 'règlement')}.")
    cards = [
        _card("Encaissements", _amount(totals["incoming"]), "clients", "green"),
        _card("Décaissements", _amount(totals["outgoing"]), "fournisseurs", "orange"),
        _card("Solde", _amount(totals["net"]), "encaissements - décaissements", "blue"),
        _card("Règlements", str(totals["count"]), "sur la période", "purple"),
    ]
    return _reply(
        "payments", "Règlements", answer, cards=cards, rows=rows,
        actions=_actions("settlements", "commitments_clients"),
        facts={"incoming": round(totals["incoming"], 3),
               "outgoing": round(totals["outgoing"], 3),
               "net": round(totals["net"], 3), "count": totals["count"],
               "period": period["start_iso"]})


def _counts(dossier):
    customers = dossier.clients(True, True)
    prospects = [p for p in customers if p.get("is_prospect")]
    active = [p for p in customers if not p.get("is_prospect")
              and int(p.get("active_state", 0) or 0) == 0]
    suppliers = dossier.suppliers(True)
    items = [it for it in dossier.items if not it.get("archived")]
    goods = [it for it in items if int(it.get("type", 0) or 0) == 0]
    services = [it for it in items if int(it.get("type", 0) or 0) == 1]
    answer = (
        f"Le dossier contient "
        f"{_n(len(customers), 'client ou prospect', 'clients et prospects')} "
        f"dont {_n(len(active), 'client actif', 'clients actifs')} et "
        f"{_n(len(prospects), 'prospect')}, "
        f"{_n(len(suppliers), 'fournisseur')} et {_n(len(items), 'article')} : "
        f"{_n(len(goods), 'bien')}, {_n(len(services), 'service')}.")
    cards = [
        _card("Clients actifs", str(len(active)), "hors sommeil et bloqués", "blue"),
        _card("Prospects", str(len(prospects)), "à convertir", "orange"),
        _card("Fournisseurs", str(len(suppliers)), "", "purple"),
        _card("Articles", str(len(items)), f"{len(goods)} biens · {len(services)} services", "green"),
    ]
    rows = [
        _row("Factures validées", str(dossier.kpis().get("invoice_count", 0)),
             f"exercice {dossier.exercise_year()}"),
        _row("Devis ouverts", str(len(open_quotes(dossier))), "non valides"),
        _row("Commandes à livrer", str(len(open_orders(dossier))), "reliquat > 0"),
        _row("Échéances ouvertes",
             str(len(dossier.open_commitments("customer"))), "clients"),
        _row("Échéances échues",
             str(len(dossier.open_commitments("customer", late_only=True))), "clients"),
        _row("Articles sous seuil", str(len(dossier.low_stock())), "biens gérés en stock"),
    ]
    return _reply(
        "counts", "Contenu du dossier", answer, cards=cards, rows=rows,
        actions=_actions("customers", "items", "stock"),
        facts={"customers": len(customers), "active": len(active),
               "prospects": len(prospects), "suppliers": len(suppliers),
               "items": len(items), "goods": len(goods),
               "services": len(services)})


# ---------------------------------------------------------------------------
# point d'entree
# ---------------------------------------------------------------------------
def detect_intent(question):
    n = normalise(question)
    if not n or n in ("bonjour", "salut", "hello", "merci", "aide", "help"):
        return "help"
    # Les classements sont testes avant les intents generiques, sinon
    # « meilleurs clients en marge » partirait dans « marge ».
    if (("client" in n or "compte" in n) and
            any(word in n for word in ("meilleur", "top", "classement",
                                       "plus gros", "premier"))):
        return "top_clients"
    if (("article" in n or "produit" in n or "vente" in n or "vendent" in n) and
            any(word in n for word in ("meilleur", "mieux", "top", "classement",
                                       "plus vendu", "plus gros", "premier"))):
        return "top_items"
    if any(word in n for word in ("dormant", "inactif", "sans commande",
                                  "pas commande", "n'ont pas commande",
                                  "pas facture", "sans facture")):
        return "dormant"
    if any(word in n for word in ("impaye", "retard", "echu", "echue",
                                  "en retard", "non regle", "non paye")):
        return "overdue"
    if any(word in n for word in ("encours", "depass", "plafond")):
        return "exceed"
    if any(word in n for word in ("stock", "reapprovision", "seuil",
                                  "rupture", "approvisionner")):
        return "stock"
    if "devis" in n or "proposition" in n:
        return "quotes"
    if any(word in n for word in ("commande", "livrer", "reliquat",
                                  "bon de livraison", "bl ")):
        return "orders"
    if any(word in n for word in ("tva", "taxe")):
        return "vat"
    if any(word in n for word in ("reglement", "encaiss", "decaiss",
                                  "tresorerie", "paiement", "recouvr")):
        return "payments"
    if (any(word in n for word in ("combien", "nombre")) or
            ("nombre de" in n)):
        return "counts"
    if "marge" in n or "rentabilite" in n:
        return "margin"
    if any(word in n for word in ("chiffre", "ca ", "ca?", "ventes",
                                  "activite", "revenu", "facturation",
                                  "facture")):
        return "revenue"
    if any(word in n for word in ("aide", "que peux", "que sais",
                                  "comment", "question")):
        return "help"
    return "help"


def ask(dossier, question=""):
    """Repond a `question` avec les donnees du dossier."""
    question = str(question or "").strip()
    intent = detect_intent(question)
    period = period_of(dossier, question)
    limit = _limit(question)
    if intent == "top_clients":
        by_margin = "marge" in normalise(question)
        return _top_clients(dossier, period, limit, by_margin)
    if intent == "top_items":
        return _top_items(dossier, period, limit)
    if intent == "margin":
        return _margin(dossier, period)
    if intent == "revenue":
        return _revenue(dossier, period)
    if intent == "overdue":
        return _overdue(dossier)
    if intent == "exceed":
        return _exceed(dossier)
    if intent == "dormant":
        return _dormant(dossier, period)
    if intent == "stock":
        return _stock(dossier)
    if intent == "quotes":
        return _quotes(dossier)
    if intent == "orders":
        return _orders(dossier)
    if intent == "vat":
        return _vat(dossier, period)
    if intent == "payments":
        return _payments(dossier, period)
    if intent == "counts":
        return _counts(dossier)
    return _help(question)


def answer_text(result):
    """Reponse complete en texte, pour les tests et le presse-papiers."""
    lines = [result.get("title", ""), "", result.get("answer", "")]
    for card in result.get("cards") or []:
        lines.append(f"{card['label']} : {card['value']}")
    for row in result.get("rows") or []:
        lines.append(f"{row['label']} — {row['value']}"
                     + (f" ({row['detail']})" if row.get("detail") else ""))
    if result.get("basis"):
        lines += ["", result["basis"]]
    return "\n".join(lines)
