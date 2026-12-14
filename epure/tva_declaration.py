"""Préparation interne TVA, en lecture seule : ni liquidation officielle ni dépôt."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import re

import model
import tva_saisie
from livre_comptable import ouvrir_livre
from metier import centimes, FACTURES

NOTICE = "https://www.impots.gouv.fr/sites/default/files/formulaires/3310-ca3-sd/2026/3310-ca3-sd_5426.pdf"
EXIGIBILITE = "https://bofip.impots.gouv.fr/bofip/13901-PGP.html/identifiant%3DBOI-TVA-DECLA-20-30-60-20260930"
DEDUCTION = "https://bofip.impots.gouv.fr/bofip/1133-PGP.html/identifiant%3DBOI-TVA-DED-40-20-20250108"
FORMULAIRES = {
   "ca3": {
       "nom": "3310-CA3", "millesime": 2026,
       "url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3310-ca3-sd/2026/3310-ca3-sd_5377.pdf",
       "taux": {2000:"08", 1000:"9B", 550:"09", 210:"T6"},
       "autres_taux": "Taux particuliers : vérifier la case selon l’opération et le territoire",
       "net": {"brute":"16","immobilisations":"19","autres_biens_services":"20","credit_precedent":"22","deductible":"23",
               "due":"TD","credit":"25","remboursement":"26","report":"27","nette":"28","taxes":"29","payer":"32"},
       "assimil": "https://www.impots.gouv.fr/formulaire/3310-a-sd/tva-et-taxes-assimilees",
       "intra": {"livraisons": "F2", "services_ventes": "E2", "acquisitions": "B2", "services_achats": "A3", "dont_acquisitions": "17"},
   },
   "ca12": {
       "nom": "3517-S · CA12 / CA12E", "millesime": 2026,
       "url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3517-s-sd/2026/3517-s-sd_5291.pdf",
       "taux": {2000:"5A", 1000:"6C", 550:"06", 210:"09"},
       "autres_taux": "Taux particuliers : vérifier la case selon l’opération et le territoire",
       "net": {"brute":"19","immobilisations":"23","autres_biens_services":"20","credit_precedent":"24","deductible":"26",
               "due":"28","credit":"29","acomptes":"30","solde":"33","excedent":"34","excedentaire":"35","nette":"54","taxes":"55","payer":"56"},
       "assimil": "https://www.impots.gouv.fr/formulaire/3517-s-sd/tva-et-taxes-assimilees-et-regime-simplifie",
       "intra": {"livraisons": "04", "services_ventes": "03", "acquisitions": None, "services_achats": "AC", "dont_acquisitions": None},
   },
}
TRANSITION = "https://www.impots.gouv.fr/actualite/le-regime-simplifie-dimposition-a-la-tva-est-supprime-compter-du-1er-janvier-2027"
STANDARD = (2000, 1000, 550, 210)

LIMITES = [
   "Totaux indicatifs des seules lignes rattachées à une pièce et répondant aux contrôles. "
   "Comparer avec les justificatifs et compléter les lignes du formulaire officiel avant dépôt.",
   "Aucun report de crédit, acompte, autoliquidation, régularisation, opération internationale, "
   "contrepassation ni service à l’encaissement n’est calculé automatiquement.",
   "Date comptable utilisée uniquement si cohérente avec l’émission et l’événement exigible connu. "
   "Un règlement ou la mention « Débits » d’une pièce ne suffit pas à prouver le régime applicable.",
   "Codes des formulaires 2026 donnés comme repères, sans présumer du millésime applicable. Pas de dépôt, paiement ni arrondi déclaratif.",
]


def _date(value):
   if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
       return None
   try:
       return date.fromisoformat(value)
   except ValueError:
       return None


def _integer(value):
   try:
       return int(value) if re.fullmatch(r"[+-]?\d+", str(value)) else None
   except (ValueError, TypeError):
       return None


def _c(value):
   try:
       return centimes(value)
   except ValueError:
       return None


def _territoire(partner):
   if not partner:
       return False
   terrain = str(partner.get("territoriality") or "").strip().casefold()
   country = str(partner.get("country") or "").strip().casefold()
   postal = str(partner.get("zip") or "")
   if postal.startswith(("20", "97", "98")):
       return False
   return (terrain in ("", "france", "métropole", "metropole")
           and country in ("", "fr", "france")
           and bool(terrain or country))


def _event(dossier, doc, nature, entry, opt_debits, advanced):
   if not doc or not doc.get("validation_state"):
       if len(entry)>11 and entry[11]=="saisie":
           return "TVA comptabilisée en saisie manuelle : contrôler le justificatif, la période et le droit à déduction. Hors du total automatique."
       return "Pièce source validée introuvable ; vérifier la nature, la période et le justificatif."
   if doc.get("flow") != ("sale" if nature == "collectee" else "purchase"):
       return "Sens de la pièce source incompatible avec le compte de TVA."
   if doc.get("vat_regime") != "Normal":
       return "Régime de la pièce non standard ou non renseigné (exonération, franchise ou autoliquidation à contrôler)."
   if not (_territoire(dossier.partner(doc.get("partner_id"))) and _territoire(dossier.company)):
       return "Territorialité métropolitaine non établie : vérifier le régime et les éventuelles cases spécifiques."
   if doc.get("type") not in (2, 23) or doc.get("deposit_ids") or _c(doc.get("deposit_amount") or 0) != 0:
       return "Avoir, acompte, situation ou opération liée : contrôler le traitement et la période."
   if (doc.get("totals") or {}).get("reverse_charge_vat"):
       return "Autoliquidation à traiter séparément."
   if entry[2] != ("VE" if nature == "collectee" else "AC"):
       return "Journal inhabituel pour cette TVA : vérifier la période et la qualification."
   if len(entry) > 18 and any(entry[i] for i in (17, 18)):
       return "Écriture contrepassée ou de contrepassation : vérifier ensemble les deux écritures."
   day = entry[6]
   if doc.get("date") != day or entry[5] != day:
       return "Date comptable, date de pièce ou date de facture différentes : contrôler l’exigibilité."
   if advanced:
       return "Un paiement est daté avant l’écriture de facture : vérifier l’exigibilité des acomptes."
   category = model.operation_category_code(doc.get("operation_category"))
   mode = str(doc.get("vat_payment_mode") or "").casefold()
   if nature == "collectee":
       if category == 1 and doc.get("delivery_date") == day:
           return ""
       if category == 2:
           if mode not in ("débits", "debits"):
               return "Prestations de services : rapprocher les encaissements validés pour établir l’exigibilité."
           if not opt_debits or opt_debits.isoformat() > day:
               return "Prestations sur les débits : option effective à confirmer ; la mention par défaut ne suffit pas."
           return ""
       return "Nature mixte, non renseignée, ou date de livraison différente ou manquante."
   if category != 1:
       return "Déduction sur services ou opération mixte : vérifier facture reçue et exigibilité chez le fournisseur."
   if doc.get("delivery_date") != day or doc.get("payment_received_date") != day:
       return "Dates de livraison et de réception de facture non établies pour cette période de déduction."
   return ""


def _group_source(doc, rate, base, amount):
   """Le détail validé doit concorder avec les totaux de la pièce Gestion."""
   groups = (doc.get("totals") or {}).get("vat_groups") or []
   same = [g for g in groups if _c(g.get("rate")) == rate and g.get("vat")]
   if len(same) != 1:
       return False
   return _c(same[0].get("base")) == base and _c(same[0].get("vat")) == amount


def _row(entry, *, compte="", nature="non-classee", taux=None, base=None, montant=None, motif="", line_id=""):
   return {
       "date": entry[6], "journal": entry[2], "numero": entry[1], "reference": entry[9],
       "source": entry[13] if len(entry)>13 else "", "ecriture_id": entry[0], "ligne_id": line_id,
       "compte": compte, "statut": "a-verifier" if motif else "retenu",
       "nature": nature, "taux_centiemes": taux, "base_centimes": base,
       "montant_centimes": montant, "motif": motif,
   }


def _payments(dossier):
   data = dossier.data
   commitments = {row["id"]: row for row in data.get("commitments", [])}
   by_id, by_source = {}, defaultdict(list)
   for p in data.get("settlements", []):
       day = _date(p.get("date"))
       if not day:
           continue
       targets = {commitments[a.get("commitment_id")].get("doc_id")
                  for a in p.get("allocations", []) if a.get("commitment_id") in commitments}
       targets.discard(None)
       targets.discard("")
       by_id[p["id"]] = (p, targets)
       for target in targets:
           by_source[target].append(day.isoformat())
   return by_id, by_source


def _allocations_vente(dossier, paid, entry, all_lines):
   """Sources d’une ventilation humaine, jamais une liquidation automatique."""
   if (paid.get("kind") != "customer" or paid.get("date") != entry[6]
       or len(entry)>18 and any(entry[i] for i in (17,18))):
       return []
   commitments = {row["id"]: row for row in dossier.data.get("commitments", [])}
   allocations = paid.get("allocations") or []
   valid = [(commitments.get(x.get("commitment_id")), _c(x.get("amount"))) for x in allocations]
   amount=_c(paid.get("amount"))
   if not amount or not valid or any(not c or c.get("kind")!="customer" or not m or m<0 for c,m in valid):
       return []
   def net_debit(row):
       d,c=_integer(row[6]),_integer(row[7])
       return (d or 0)-(c or 0)
   if (sum(m for _,m in valid)!=amount or
       sum(net_debit(r) for r in all_lines if r[3].startswith(("512","53")) )!=amount or
       sum(net_debit(r) for r in all_lines if r[3].startswith("411"))!=-amount or
       any(not r[3].startswith(("512","53","411")) for r in all_lines)):
       return []
   grouped=defaultdict(int)
   for c,n in valid:
       grouped[c.get("doc_id")] += n
   out=[]
   for doc_id, alloc in grouped.items():
       if not doc_id:
           continue
       d=dossier.doc(doc_id)
       if (not d or not d.get("validation_state") or d.get("flow")!="sale" or d.get("type")!=2
           or d.get("vat_regime")!="Normal" or d.get("deposit_ids") or _c(d.get("deposit_amount") or 0)
           or not _date(d.get("date")) or d["date"]>entry[6]
           or model.operation_category_code(d.get("operation_category")) not in (2,3)
           or not (_territoire(dossier.partner(d.get("partner_id"))) and _territoire(dossier.company))):
           continue
       totals=d.get("totals") or {}
       if _c(totals.get("reverse_charge_vat") or 0) or not (0 < alloc <= (_c(totals.get("amount_ttc")) or 0)):
           continue
       groups=[]
       for g in totals.get("vat_groups") or []:
           rate,base,vat=_c(g.get("rate")),_c(g.get("base")),_c(g.get("vat"))
           if rate and rate>0 and base and base>0 and vat and vat>0:
               groups.append({"taux":rate,"base_max_centimes":base,"tva_max_centimes":vat})
       if groups and len({g["taux"] for g in groups})==len(groups):
           out.append({"id":entry[0]+":"+doc_id,"document_id":doc_id,"date":entry[6],"reglement":entry[1],
                       "piece":str(d.get("number") or doc_id),"montant_centimes":alloc,"groupes":groups})
   return out


def _scope(dossier, params):
   if not isinstance(params, dict):
       raise ValueError("Période TVA invalide.")
   if not params.get("debut") and not params.get("fin"):
       fiscal_start = _date(dossier.settings.get("exercise_start"))
       fiscal_end = _date(dossier.settings.get("exercise_end"))
       if not fiscal_start or not fiscal_end or fiscal_end < fiscal_start:
           raise ValueError("Définissez l’exercice comptable ou sélectionnez une période.")
       if params.get("format") == "ca12":
           return fiscal_start, fiscal_end
       pivot = min(max(date.today(), fiscal_start), fiscal_end)
       first = pivot.replace(day=1)
       next_month = (first+timedelta(days=32)).replace(day=1)
       return max(first,fiscal_start), min(next_month-timedelta(days=1),fiscal_end)
   start, end = _date(params.get("debut")), _date(params.get("fin"))
   if not start or not end or end < start or (end-start).days > 365:
       raise ValueError("Choisissez une période TVA valide, de 366 jours maximum.")
   return start, end


class TvaDeclaration:
   def __init__(self, store, key, service):
       self.store, self.key, self.service = store, key, service

   def lire(self, params):
       dossier = self.service.dossier
       start, end = _scope(dossier, params)
       s, e = start.isoformat(), end.isoformat()
       opt_debits = _date(params.get("debits_confirmes_depuis"))
       if params.get("debits_confirmes_depuis") and not opt_debits:
           raise ValueError("La date de prise d’effet de l’option sur les débits est invalide.")
       _, state = self.store.lire(self.key, "compta")
       lines, alerts, verification, allocations_vente = [], [], [], []
       mouvements = defaultdict(lambda: {"debit_centimes":0, "credit_centimes":0})
       by_rate = defaultdict(lambda: {
           "collectee_centimes": 0, "deductible_centimes": 0,
           "base_collectee_centimes": 0, "base_deductible_centimes": 0,
       })
       try:
           book = ouvrir_livre(dict((state or {}).get("dossiers", [])), "epure-"+self.key)
       except FileNotFoundError:
           book = None
           alerts.append("Aucun journal comptable tenu dans ce dossier. Aucun montant ne peut être préparé.")
       validated, covered = 0, False
       known_source_ids=set()
       comptes_sans_profil=[]
       format_tva=params.get("format")
       modele=FORMULAIRES.get(format_tva)
       if modele and (e[:4] != "2026" if format_tva=="ca3" else e[:4] != "2025"):
           alerts.append("Le millésime présenté est un repère de mise en page. Vérifiez le formulaire de la période avant de reporter les montants.")
       if format_tva=="ca12" and s >= "2027-01-01":
           alerts.append("Ne présumez pas de l’application de la CA12 : le régime simplifié de déclaration est supprimé à compter du 1er janvier 2027, sous réserve de la transition des exercices à cheval.")
       if format_tva=="ca12" and (s,e)!=(dossier.settings.get("exercise_start"),dossier.settings.get("exercise_end")):
           alerts.append("La CA12/CA12E est un récapitulatif d’exercice ; cette période ne correspond pas à l’exercice courant.")
       if book is not None:
           exercises = [(_date(x[1]), _date(x[2])) for x in book.rows("exercices") if len(x)>=4]
           covered = all(any(lo and hi and lo<=start+timedelta(days=i)<=hi for lo,hi in exercises)
                         for i in range((end-start).days+1))
           if not covered:
               alerts.append("La période demandée n’est pas entièrement couverte par les exercices du journal.")
           posted = [r for r in book.rows("ecritures") if len(r)>=11 and r[10]=="validee" and _date(r[6])]
           validated = sum(s<=r[6]<=e for r in posted)
           periode_ids={r[0] for r in posted if s<=r[6]<=e}
           actifs={r[0]:r[1] for r in book.rows("comptes") if len(r)>=7 and r[6]=="1" and r[0].startswith(("6","7"))}
           profils={r[0]:r for r in book.rows(tva_saisie.SECTION) if len(r)==4}
           actifs_periode={r[3] for r in book.rows("lignes") if len(r)>=4 and r[1] in periode_ids}
           comptes_sans_profil=[{"compte":k,"libelle":v,"mouvement":k in actifs_periode} for k,v in sorted(actifs.items())
                               if not tva_saisie.profil(book,k,profils)]
           known_source_ids = {row[13] for row in posted if len(row)>13 and row[13]}
           source_freq = Counter(r[13] for r in posted if len(r)>13 and r[13])
           posted_by_source = {r[13]:r for r in posted if len(r)>13 and r[13]}
           # Relier un paiement à une pièce produit une alerte, pas une assiette fiscale.
           payments, received = _payments(dossier)
           supported = defaultdict(list)
           paiement_lignes=defaultdict(list)
           for raw in book.rows("lignes"):
               if len(raw)<8:
                   continue
               paiement_lignes[raw[1]].append(raw)
               tag = raw[8] if len(raw)>8 else ""
               if raw[3].startswith("445") or tag in ("collectee","deductible","autoliquidee"):
                   supported[raw[1]].append(raw)
           for entry in posted:
               day = entry[6]
               if not s<=day<=e:
                   continue
               src = entry[13] if len(entry)>13 else ""
               doc = dossier.doc(src) if src else None
               if src in payments and entry[2] in ("BQ", "CA"):
                   p, targets = payments[src]
                   if params.get("exigibilite")=="encaissements" and source_freq[src]==1:
                       allocations_vente.extend(_allocations_vente(dossier,p,entry,paiement_lignes[entry[0]]))
                   for ident in sorted(targets):
                       linked = dossier.doc(ident)
                       if (not linked or model.operation_category_code(linked.get("operation_category"))!=1):
                           written = posted_by_source.get(ident)
                           if (not linked or _c((linked.get("totals") or {}).get("vat") or 0)
                               or linked.get("vat_regime") not in (model.VAT_REGIME_FORMATION,"Franchise en base 293 B")):
                               lines.append(_row(entry, nature="reglement", motif=
                                   "Règlement à rapprocher de la pièce " +
                                   (str(linked.get("number") or ident) if linked else ident) +
                                   (" (facture hors période)." if written and not s<=written[6]<=e else ".") +
                                   " Ne pas ajouter la TVA une seconde fois : vérifier exigibilité et ventilation."))
               sources_in_entry = supported[entry[0]]
               for raw in sources_in_entry:
                   amount_d, amount_c = _integer(raw[6]), _integer(raw[7])
                   tag = raw[8] if len(raw)>8 else ""
                   rate, base = (_integer(raw[i]) if len(raw)>i else None for i in (9,10))
                   nature = tag if tag in ("collectee","deductible","autoliquidee") else "non-classee"
                   account = raw[3]
                   amount = None if amount_d is None or amount_c is None else (
                       amount_d-amount_c if nature=="deductible" else amount_c-amount_d)
                   if account.startswith("4456") and amount_d is not None and amount_c is not None:
                       mouvements[account]["debit_centimes"] += amount_d
                       mouvements[account]["credit_centimes"] += amount_c
                   reason = ""
                   if not (nature=="collectee" and account.startswith("44571") or
                           nature=="deductible" and account.startswith(("44562","44566"))):
                       reason = "Compte ou nature de TVA non classé automatiquement : vérifier ajustement, autoliquidation ou taxe à payer."
                   elif amount is None or not amount or not rate or rate<0 or not base or base<0:
                       reason = "Base, taux ou montant comptable manquant ou incohérent."
                   elif amount<0 or (amount_d>0)==(amount_c>0):
                       reason = "Écriture de sens inverse : vérifier avoir ou régularisation avant toute déclaration."
                   elif source_freq[src]>1:
                       reason = "Plusieurs écritures validées portent la même pièce source ; contrôler les doublons."
                   elif sum(len(r)>9 and _integer(r[9])==rate and r[8]==tag for r in sources_in_entry)>1:
                       reason = "Plusieurs lignes de TVA de même nature et taux : vérifier la ventilation."
                   elif abs(amount - int((Decimal(base)*rate/10000).quantize(Decimal(1), rounding=ROUND_HALF_UP))) > 1:
                       reason = "Montant différent de la base multipliée par le taux : contrôler le calcul."
                   else:
                       reason = _event(dossier, doc, nature, entry, opt_debits, any(p<day for p in received[src]))
                       if not reason and not _group_source(doc, rate, base, amount):
                           reason = "Écart entre la pièce source et le journal : rapprocher la ventilation de TVA."
                   if not covered and not reason:
                       reason = "Exercices incomplets pour la période choisie."
                   lines.append(_row(entry, compte=account, nature=nature, taux=rate, base=base, montant=amount,
                                     motif=reason, line_id=raw[0]))
                   if doc and doc.get("flow")=="purchase" and account.startswith("4456"):
                       category=model.operation_category_code(doc.get("operation_category"))
                       if category != 1 and amount and amount>0:
                           dates=sorted(set(d for d in received.get(src,[]) if d<=e))
                           verification.append({**lines[-1], "piece":str(doc.get("number") or doc.get("number_draft") or ""),
                                                "reglements_dates":dates,
                                                "paiement_partiel_ou_total_a_verifier":bool(dates)})
                   if not reason:
                       by_rate[rate][nature+"_centimes"] += amount
                       by_rate[rate]["base_"+nature+"_centimes"] += base
               if not sources_in_entry and entry[2] in ("VE","AC"):
                   if not doc:
                       reason = "Vente ou achat validé sans ligne fiscale ni pièce source exploitable."
                   elif doc.get("vat_regime") in (model.VAT_REGIME_FORMATION,"Franchise en base 293 B") and (
                       _c((doc.get("totals") or {}).get("vat") or 0)==0):
                       reason = "Pièce sans TVA (franchise ou exonération de formation) : vérifier le traitement et, si nécessaire, la rubrique d’opérations non imposables."
                   else:
                       reason = "Vente ou achat validé sans ligne fiscale : vérifier exonération, autoliquidation ou écriture manquante."
                   lines.append(_row(entry, motif=reason))
       hors_journal=[doc for doc in dossier.data.get("documents",[])
                      if doc.get("validation_state") and doc.get("type") in FACTURES
                      and s<=str(doc.get("date") or "")<=e and doc["id"] not in known_source_ids]
       ventes_a_rapprocher=[{"date":doc["date"],"reference":str(doc.get("number") or doc["id"]),
                            "base_facture_centimes":_c((doc.get("totals") or {}).get("amount_ht")),
                            "tva_facture_centimes":_c((doc.get("totals") or {}).get("vat"))}
                            for doc in hors_journal if doc.get("flow")=="sale"]
       if hors_journal:
           alerts.append(f"{len(hors_journal)} pièce(s) validée(s) côté Gestion ne sont pas retrouvées dans le journal tenu. "
                         "Elles sont exclues des calculs ; rapprocher le journal et Gestion.")
       if not validated:
           alerts.append("Aucune écriture comptable validée dans la période. Cela ne vaut pas déclaration à néant.")
       if any(row["statut"]=="a-verifier" for row in lines):
           alerts.append("Des lignes ou opérations sont à vérifier et ne sont pas comprises dans les montants proposés.")
       par_taux = [{"taux_centiemes": rate, **value} for rate,value in sorted(by_rate.items())]
       collected = sum(x["collectee_centimes"] for x in par_taux)
       deductible = sum(x["deductible_centimes"] for x in par_taux)
       state = "a-completer" if alerts else "a-verifier" if lines else "aucune-ligne"
       label = {"a-completer":"Préparation incomplète", "a-verifier":"Préparation à vérifier",
                "aucune-ligne":"Aucune ligne identifiable"}[state]
       vente_par_taux=[]
       for rate in (*STANDARD, *sorted(r for r in by_rate if r not in STANDARD)):
           values=by_rate.get(rate,{})
           vente_par_taux.append({"taux_centiemes":rate, "case":modele["taux"].get(rate) if modele else None,
                                 "base_centimes":values.get("base_collectee_centimes"),
                                 "tva_centimes":values.get("collectee_centimes")})
       immos=sum(row["montant_centimes"] for row in lines if row["statut"]=="retenu"
                 and row["nature"]=="deductible" and row["compte"].startswith("44562"))
       return {
           "dossier_id":self.key, "modele":modele, "format":format_tva, "exigibilite":params.get("exigibilite","indetermine"),
           "transition":TRANSITION, "ventes_par_taux":vente_par_taux,
           "mouvements_4456":[{"compte":k,**v,"variation_centimes":v["debit_centimes"]-v["credit_centimes"]}
                              for k,v in sorted(mouvements.items())],
           "achats_service_a_verifier":verification, "ventes_a_rapprocher":ventes_a_rapprocher,
           "encaissements_a_ventiler":allocations_vente,"comptes_sans_profil":comptes_sans_profil,
           "base_ventes_classees_centimes":sum(x["base_collectee_centimes"] for x in par_taux),
           "tva_immobilisations_classee_centimes":immos,
           "tva_autres_biens_services_classee_centimes":deductible-immos,
           "debut": s, "fin": e, "statut": state, "libelle_statut": label,
           "totaux": {"collectee_centimes":collected, "deductible_centimes":deductible,
                      "solde_centimes":collected-deductible},
           "par_taux": par_taux, "lignes": sorted(lines, key=lambda x:(x["date"],x["numero"],x["ligne_id"])),
           "alertes": alerts, "limites": LIMITES, "sources": {"notice":NOTICE,"exigibilite":EXIGIBILITE,"deduction":DEDUCTION},
           "pret_au_depot": False, "nombre_ecritures_validees":validated,
       }
