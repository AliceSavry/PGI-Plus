"""Balance et grand livre auxiliaires. Projection en lecture seule, en centimes."""

import datetime as dt
from collections import defaultdict


AUXILIARY_REPORTS = ("balance-auxiliaire", "grand-livre-auxiliaire")
SANS_AUXILIAIRE = "__sans_auxiliaire__"


def _periode(book, selection):
    exercise = next((e for e in book["exercices"]
                     if e["nom"] == selection.get("exercice")), None)
    if not exercise:
        return None
    try:
        start = dt.date.fromisoformat(selection.get("du") or exercise["debut"]).isoformat()
        end = dt.date.fromisoformat(selection.get("au") or exercise["fin"]).isoformat()
    except (ValueError, TypeError):
        raise ValueError("Renseignez des dates valides pour la période.") from None
    if not exercise["debut"] <= start <= end <= exercise["fin"]:
        raise ValueError("Choisissez une période comprise dans l’exercice.")
    return exercise["nom"], start, end


def auxiliaires(books, mode, selection):
    """Ventile les comptes collectifs et les lignes affectées à un auxiliaire.

    L'identifiant de tiers porté par la ligne (et non son libellé ou son code
    d'affichage) participe à la clé de regroupement. Une ligne imputée à un
    collectif sans auxiliaire figure dans un groupe explicitement distinct.
    Les soldes d'ouverture incluent les mouvements validés entre le début de
    l'exercice et la veille du premier jour affiché. Les à-nouveaux validés
    dans cet exercice sont traités à leur date de comptabilisation, sans
    reprendre les mouvements d'un exercice antérieur.
    """
    if mode not in AUXILIARY_REPORTS:
        raise FileNotFoundError("Restitution auxiliaire inconnue.")
    book = next((b for b in books if b["id"] == selection.get("dossier")), None)
    if not book:
        return []
    period = _periode(book, selection)
    if not period:
        return []
    exercise, start, end = period
    plan = {row["compte"]: row for row in book["comptes"]}
    parties = {row["id"]: row for row in book.get("auxiliaires", [])}
    choose_account = (selection.get("compte") or "").strip().upper()
    choose_aux = (selection.get("tiers") or "").strip()
    folded_aux = choose_aux.casefold()
    keep_rows = mode == "grand-livre-auxiliaire"
    opening = defaultdict(int)
    totals = defaultdict(lambda: [0, 0])
    movements = defaultdict(list)

    def metadata(compte, tiers):
        party = parties.get(tiers, {})
        return {"compte": compte, "tiers": tiers,
                "compte_auxiliaire": party.get("compte") or tiers,
                "libelle_tiers": party.get("libelle") or tiers or "Sans auxiliaire",
                "libelle_compte": plan.get(compte, {}).get("libelle", "")}

    # Le dernier terme (l'index original) conserve l'ordre d'écriture même
    # pour les anciennes copies qui n'ont pas de numéro ou d'identifiant.
    ordered = sorted(enumerate(book["ecritures"]),
                     key=lambda pair: (pair[1]["date"], pair[1]["journal"],
                                       pair[1].get("numero") or "", pair[0]))
    for _, entry in ordered:
        if entry["statut"] != "validee" or entry["exercice"] != exercise:
            continue
        day = entry["date"]
        if day > end:
            break
        for line in entry["lignes"]:
            account = line["compte"]
            tiers = line.get("tiers") or ""
            if choose_account and account.upper() != choose_account:
                continue
            if (not tiers and not plan.get(account, {}).get("collectif")
                    and not account.startswith(("401", "411"))):
                continue
            if choose_aux == SANS_AUXILIAIRE:
                if tiers:
                    continue
            elif choose_aux and (not tiers or folded_aux not in (
                    tiers.casefold(), (parties.get(tiers, {}).get("compte") or "").casefold())):
                continue

            key = (account, tiers)
            debit, credit = line["debit"], line["credit"]
            if day < start:
                opening[key] += debit - credit
                continue
            if debit == 0 and credit == 0:
                continue
            totals[key][0] += debit
            totals[key][1] += credit
            if keep_rows:
                movements[key].append({
                    "nature": "mouvement", "date": day, "journal": entry["journal"],
                    "numero": entry.get("numero") or "", "reference": entry.get("reference") or "",
                    "ecriture_id": entry.get("id") or "", "dossier": book["id"], "ligne_id": line.get("id") or "",
                    "libelle": line.get("libelle") or entry.get("libelle", ""),
                    "debit": debit, "credit": credit,
                    "solde": opening[key] + totals[key][0] - totals[key][1],
                })

    keys = sorted({key for key, balance in opening.items() if balance} | totals.keys(),
                  key=lambda key: (key[0], not key[1],
                                   (parties.get(key[1], {}).get("compte") or key[1]).casefold(),
                                   key[1]))
    rows = []
    for key in keys:
        common = {**metadata(*key), "initial": opening[key]}
        if keep_rows:
            if opening[key]:
                rows.append({**common, "nature": "ouverture", "date": start,
                             "journal": "", "numero": "", "reference": "",
                             "libelle": "Solde à l’ouverture de la période",
                             "debit": 0, "credit": 0, "solde": opening[key]})
            rows.extend({**common, **line} for line in movements[key])
        else:
            debit, credit = totals[key]
            rows.append({**common, "debit": debit, "credit": credit,
                         "solde": opening[key] + debit - credit})
    return rows
