"""Brouillards proposés dans l'espace commun. Aucune validation comptable implicite."""
from collections import defaultdict
import csv
import io
import re

import model
from metier import ACOMPTES, AVOIRS, FACTURES, centimes


def propositions(dossier, start, end):
    analytical = defaultdict(list)
    for row in dossier.analytical_entries(start, end):
        analytical[row["doc_id"]].append(row)
    result = []
    for doc in dossier.documents:
        if (doc.get("type") not in FACTURES or not doc.get("validation_state")
                or not start <= doc.get("date", "") <= end):
            continue
        sale = doc.get("flow") == "sale"
        result.append(proposition(doc, "VE" if sale else "AC", doc.get("number"),
                                  lambda: facture(dossier, doc, analytical[doc["id"]], sale)))
    for payment in dossier.data.get("settlements", []):
        if start <= payment.get("date", "") <= end and centimes(payment.get("amount", 0)):
            result.append(proposition(payment, "BQ", payment.get("reference"),
                                      lambda: reglement(dossier, payment)))
    return sorted(result, key=lambda row: (row["date"], row["source"]), reverse=True)


def proposition(record, journal, reference, calculate):
    result = {"source": record["id"], "date": record["date"], "journal": journal,
              "reference": reference or record["id"], "lignes": [], "blocage": "",
              "type": record.get("type"), "echeance": record.get("due_date", "")}
    try:
        lines = calculate()
        if not lines or sum(row["debit"] - row["credit"] for row in lines):
            raise ValueError("Écriture sans montant ou déséquilibrée.")
        result["lignes"] = lines
    except ValueError as exc:
        result["blocage"] = str(exc)
    return result


def line(account, signed, label, section="", partner=""):
    return {"compte": account, "debit": max(signed, 0), "credit": max(-signed, 0),
            "libelle": label, "section": section, "tiers": partner}


def ligne_tiers(partner, signed, default):
    general = str(partner.get("account") or "").strip() or default
    row = line(general,signed,partner["name"],partner=partner["id"])
    row["auxiliaire"] = str(partner.get("subsidiary") or "").strip()
    return row


def comptes_tva_groupes(doc,sale,groups):
    """Le taux et le montant restent ceux de la facture ; seule l’imputation change."""
    default="445710" if sale else "445660"
    prefix="44571" if sale else "44566"
    lignes=doc.get("lines") or []
    if not any(l.get("vat_profile_snapshot") for l in lignes):
        return {centimes(g["rate"]):default for g in groups}
    choices=defaultdict(set)
    rates=defaultdict(set)
    for l in lignes:
        if not centimes(l.get("net_financial_ht",l.get("amount_ht",0)) or 0) and not centimes(l.get("ecotax_ht",0) or 0):
            continue
        rate=centimes(l.get("vat_rate",0))
        if not rate: continue
        snap=l.get("vat_profile_snapshot") or {}
        if snap and (snap.get("taux")!=str(rate) or snap.get("sens")!=("sale" if sale else "purchase") or not snap.get("tva")):
            raise ValueError(f"Pas de compte TVA figé à {rate/100:g} % pour « {l.get('caption') or 'article'} ». "
                             "Vérifiez la fiche et rechoisissez le taux sur le brouillon, ou ventilez manuellement une pièce émise.")
        if not sale and model.line_purchase_nature(l)=="Immobilisation":
            if snap:
                raise ValueError("Une immobilisation nécessite une imputation de TVA dédiée, distincte du profil d’achat courant de l’article.")
        account=snap.get("tva") or default
        if not isinstance(account,str) or not re.fullmatch(prefix+r"[0-9A-Z]{0,10}",account):
            raise ValueError("Le compte de TVA de l’article ne correspond pas au sens de la pièce.")
        k=f"{rate/100:.1f}"
        choices[k].add(account)
        rates[k].add(rate)
    for amount,champ in (("shipping_ht","shipping_vat_rate"),("ecotax_ht","ecotax_vat_rate")):
        if centimes(doc.get(amount,0) or 0):
            rate=centimes(doc.get(champ,20))
            if rate:
                k=f"{rate/100:.1f}"
                choices[k].add(default)
                rates[k].add(rate)
    result={}
    for g in groups:
        rate=centimes(g["rate"])
        k=f"{rate/100:.1f}"
        if len(choices[k])>1 or rates[k] and rates[k]!={rate}:
            raise ValueError(f"Taux {rate/100:g} % : plusieurs imputations TVA ou taux voisins sur cette pièce. Saisissez une ventilation dans Compta Plus sans doubler l’import.")
        result[rate]=next(iter(choices[k]),default)
    return result


def facture(dossier, doc, analytical, sale):
    kind = doc["type"]
    totals = doc["totals"]
    sign = -1 if kind in AVOIRS else 1
    direction = sign if sale else -sign
    third = "411000" if sale else "401000"
    ttc = centimes(totals["amount_ttc"])
    ht = centimes(totals["amount_ht"])
    vat = centimes(totals["vat"])
    partner = dossier.partner(doc.get("partner_id"))
    if not partner:
        raise ValueError("Tiers introuvable dans Gestion Plus.")
    if doc.get("deposit_ids") or centimes(doc.get("deposit_amount", 0)):
        raise ValueError("Facture avec imputation d’acompte. Contrôlez les comptes d’attente et la TVA.")
    if centimes(totals.get("reverse_charge_vat", 0)) or (
        vat and doc.get("vat_payment_mode", "").casefold().startswith("encaissement")
    ):
        raise ValueError("Traitement de TVA à contrôler dans Compta Plus.")
    if vat:
        groups = [group for group in totals.get("vat_groups", []) if centimes(group.get("vat",0))]
        if not groups or sum(centimes(g["vat"]) for g in groups) != vat:
            raise ValueError("La TVA par taux ne correspond pas au total de la pièce.")
        compte_tva=comptes_tva_groupes(doc,sale,groups)
    rows = [ligne_tiers(partner,direction*ttc,third)]
    if kind in ACOMPTES:
        account = "419100" if sale else "409100"
        rows.append(line(account, -direction * ht, "Avance ou acompte"))
    else:
        if not analytical or sum(centimes(row["ht"]) for row in analytical) != sign * ht:
            raise ValueError("Le HT ventilé diffère du total de la pièce.")
        # L'export historique utilise un compte générique. La proposition
        # conserve le compte de l'article et demande un contrôle s'il manque.
        accounts = defaultdict(int)
        for row in analytical:
            account = row["account"]
            if not account or not account.isdigit():
                raise ValueError("Compte de produit ou de charge absent sur une ligne.")
            accounts[(account, row["section_id"])] += centimes(row["ht"])
        for (account, section), amount in accounts.items():
            if amount:
                rows.append(line(account, (-1 if sale else 1) * amount,
                                 model.doc_type_label(kind), section))
    if vat:
        for group in groups:
            row = line(compte_tva[centimes(group["rate"])], -direction * centimes(group["vat"]), "TVA")
            row.update({"taux":centimes(group["rate"]), "base":centimes(group["base"]),
                        "tva":"collectee" if sale else "deductible"})
            rows.append(row)
    return [row for row in rows if row["debit"] or row["credit"]]


def reglement(dossier, payment):
    kind = payment.get("kind")
    if kind not in ("customer", "supplier"):
        raise ValueError("Sens du règlement à vérifier.")
    rows = []
    amount = centimes(payment["amount"])
    if amount <= 0:
        raise ValueError("Vérifiez le montant positif du règlement dans Gestion Plus.")
    if payment.get("mode") != "Virement":
        raise ValueError("Ce mode de règlement n’est pas encore transféré automatiquement. Vérifiez le mode réel dans Gestion Plus.")
    bank = str(payment.get("bank") or "").strip()
    account = str(payment.get("treasury_account") or "").strip().upper() or ("512000" if bank else "")
    if not re.fullmatch(r"512[0-9A-Z]{0,12}",account):
        raise ValueError("Sélectionnez le compte bancaire de ce virement dans la fiche de règlement de Gestion Plus.")
    commitments = {row["id"]: row for row in dossier.commitments}
    direction = 1 if kind == "customer" else -1
    rows.append(line(account, direction * amount, bank or "Virement"))
    for allocation in payment.get("allocations", []):
        commitment = commitments.get(allocation["commitment_id"])
        if not commitment or commitment.get("kind") != kind or not commitment.get("partner_id"):
            raise ValueError("Échéance ou tiers introuvable pour ce règlement.")
        partner=dossier.partner(commitment["partner_id"])
        if not partner:
            raise ValueError("Tiers introuvable pour ce règlement.")
        rows.append(ligne_tiers(partner,-direction*centimes(allocation["amount"]),
                               "411000" if direction==1 else "401000"))
    return rows


def flux_import(dossier, entity, entries, projects):
    """Produit le CSV analysé par l'import Gestion Plus de Compta Plus."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream,delimiter=";")
    writer.writerow(("doc_type","doc_id","revision","doc_date","due_date","third_party_code",
                     "third_party_name","journal","reference","label","piece_file","line_account",
                     "line_third_party","line_label","debit","credit","vat_rate","vat_kind",
                     "analytic_activity","analytic_project","source","entity_id"))
    sections = {p["section"]:p["code"] for p in projects}
    siren = str(dossier.company.get("siren") or "") or str(dossier.company.get("siret") or "")[:9]
    identity = siren if len(siren)==9 and siren.isdigit() else f"solution-{entity}"
    for record in entries:
        rows = record["lignes"]
        # Le moteur d'import historique recalcule une base globale par pièce.
        if record["blocage"] or sum("tva" in row for row in rows)>1:
            continue
        typ = record["type"]
        category = ("REGLEMENT" if record["journal"]=="BQ" else "AVOIR" if typ in AVOIRS else
                    "ACOMPTE" if typ in ACOMPTES else "ACHAT" if record["journal"]=="AC" else "FACTURE")
        for row in rows:
            writer.writerow((
                category,record["source"],1,record["date"],record["echeance"],"", "",
                record["journal"],record["reference"],record["reference"],"",
                row["compte"],row.get("auxiliaire") or row["tiers"],row["libelle"],f"{row['debit']/100:.2f}",f"{row['credit']/100:.2f}",
                f"{row.get('taux',0)/100:.2f}",row.get("tva",""),"",sections.get(row["section"],""),
                "SOLUTIONPLUS",identity,
            ))
    return stream.getvalue().encode("utf-8-sig")
