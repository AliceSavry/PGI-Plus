"""Encaissements validés et affectations explicites aux factures clients."""
from collections import defaultdict

from lettrage import Lettrage, MODULE as LETTRAGE
from metier import centimes


def _affectations_gestion(paid, date, total, engagements):
    if paid.get("kind") != "customer" or paid.get("date") != date:
        return {}
    affectations = defaultdict(int)
    try:
        if centimes(paid["amount"]) != total:
            return {}
        for allocation in paid.get("allocations", []):
            engagement = engagements.get(allocation.get("commitment_id"), {})
            montant = centimes(allocation.get("amount"))
            if engagement.get("kind") != "customer" or not engagement.get("doc_id") or montant <= 0:
                return {}
            affectations[engagement["doc_id"]] += montant
    except (KeyError, ValueError):
        return {}
    return dict(affectations) if sum(affectations.values()) == total else {}


def _annulee(entry):
    return len(entry) > 18 and bool(entry[17] or entry[18])


def _lettres(book, store, key, postes, candidats):
    """Un groupe avec plusieurs débits et plusieurs crédits ne donne pas une affectation certaine."""
    _, state = store.lire(key, LETTRAGE, "epure-" + key)
    rows, _, _ = Lettrage._read_lignes(book)
    natifs, reservees, _ = Lettrage._native(book, rows)
    liens, ambigu = defaultdict(lambda: defaultdict(int)), set()
    groupes = [*(state or {}).get("groupes", []), *natifs]
    for groupe in groupes:
        if groupe.get("annulation") or not groupe["compte"].startswith("411"):
            continue
        natif = groupe["mode"] == "natif"
        debits, credits = [], []
        receipts = set()
        match = True
        for part in groupe["allocations"]:
            ident, montant = part["id"], part["montant"]
            if natif and ident not in groupe["actives"]:
                continue
            row = rows.get(ident)
            if not row:
                match = False
                continue
            entry = postes.get(row["ecriture"])
            if row["credit"] and row["ecriture"] in candidats:
                receipts.add(row["ecriture"])
            if (not entry or _annulee(entry) or row["compte"] != groupe["compte"] or row["tiers"] != groupe["tiers"]
                or not 0 < montant <= row["montant"] or (not natif and ident in reservees)):
                match = False
                continue
            if row["debit"] and entry[2] == "VE" and len(entry) > 13 and entry[13]:
                debits.append((entry[13], montant))
            elif row["credit"] and entry[0] in candidats:
                credits.append((entry[0], montant))
            else:
                match = False
        if (not match or not debits or not credits or (len(debits) > 1 and len(credits) > 1)
            or sum(v for _, v in debits) != sum(v for _, v in credits)):
            ambigu.update(receipts)
            continue
        if len(credits) == 1:
            for doc, montant in debits:
                liens[credits[0][0]][doc] += montant
        else:
            for receipt, montant in credits:
                liens[receipt][debits[0][0]] += montant
    return liens, ambigu


def encaissements(dossier, book, store, key, posted, lignes, payments):
    """Isoler les entrées de trésorerie clientes et tracer le lien, panier par panier."""
    journaux = {r[0] for r in book.rows("journaux") if len(r) >= 3 and r[2] in ("banque", "caisse")}
    journaux.update(("BQ", "CA"))
    postes = {e[0]:e for e in posted}
    engagements = {c["id"]:c for c in dossier.data.get("commitments", [])}
    candidats, result = {}, []
    for entry in posted:
        if entry[2] not in journaux:
            continue
        rows = lignes[entry[0]]
        tresorerie = [r for r in rows if r[3].startswith(("512", "53"))]
        contreparties = [r for r in rows if not r[3].startswith(("512", "53"))]
        total = sum(int(r[6])-int(r[7]) for r in tresorerie)
        if total <= 0 or not any(r[3].startswith(("411", "70", "44571")) and int(r[7]) > 0 for r in contreparties):
            continue
        candidat = {"id":entry[0], "date":entry[6], "journal":entry[2], "numero":entry[1], "reference":entry[9],
                    "comptes":sorted({r[3] for r in tresorerie}), "montant_centimes":total, "affectations":{},
                    "origine":"", "motif":""}
        result.append(candidat)
        if (_annulee(entry) or any(int(r[7]) or int(r[6]) <= 0 for r in tresorerie)
            or any(not r[3].startswith("411") or int(r[6]) or int(r[7]) <= 0 for r in contreparties)
            or sum(int(r[7]) for r in contreparties) != total):
            candidat["motif"] = "Écriture de trésorerie avec contrepartie particulière ou contrepassation à contrôler."
            continue
        candidats[entry[0]] = candidat
    if not candidats:
        return result
    lettres, ambigus = _lettres(book, store, key, postes, candidats)
    sources = defaultdict(list)
    for entry in posted:
        if len(entry) > 13 and entry[13]:
            sources[entry[13]].append(entry[0])
    for ident, recu in candidats.items():
        entry = postes[ident]
        source = entry[13] if len(entry) > 13 else ""
        explicites = {}
        if source in payments:
            if len(sources[source]) != 1:
                recu["motif"] = "Règlement de Gestion lié à plusieurs écritures validées."
                continue
            explicites = _affectations_gestion(payments[source][0], recu["date"], recu["montant_centimes"], engagements)
            if not explicites:
                recu["motif"] = "Affectations de Gestion à rapprocher du montant comptabilisé."
                continue
        lettrees = lettres.get(ident, {})
        if explicites:
            if any(montant > explicites.get(doc, 0) for doc, montant in lettres.get(ident, {}).items()):
                recu["motif"] = "Le lettrage et les affectations de Gestion diffèrent."
                continue
            recu.update(affectations=explicites, origine="Gestion Plus")
        elif ident in ambigus or sum(lettrees.values()) > recu["montant_centimes"]:
            recu["motif"] = "Lettrage à vérifier pour identifier l’affectation exacte de ce règlement."
        elif lettrees:
            recu.update(affectations=dict(lettrees), origine="Lettrage client")
        else:
            recu["motif"] = "Règlement à affecter à une facture dans Gestion ou par le lettrage client."
    return sorted(result, key=lambda r:(r["date"], r["journal"], r["numero"], r["id"]))
