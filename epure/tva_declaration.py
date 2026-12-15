"""Préparation interne TVA, en lecture seule : ni liquidation officielle ni dépôt."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import re

import model
import tva_reglements
import tva_saisie
from compta_snapshot import journaux_existants
from compta_travail import ComptaTravail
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
CONTROLES = "compta-tva-controles"
ACHAT_EXIGIBILITE = "Nature ou exigibilité de l’achat à vérifier chez le fournisseur."
ACHAT_DATES = "Dates de livraison et de réception de facture non établies pour cette période de déduction."
ATTENTE_ENCAISSEMENT = "Facture de services sur les encaissements : suivre les règlements validés."

LIMITES = [
   "Totaux indicatifs des seules lignes rattachées à une pièce et répondant aux contrôles. "
   "Comparer avec les justificatifs et compléter les lignes du formulaire officiel avant dépôt.",
   "Aucun report de crédit, acompte, autoliquidation, régularisation, opération internationale ni "
   "contrepassation n’est calculé automatiquement.",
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


def _prestation_journalisee(doc, rows):
   """Une facture de services pure se reconnaît dans son écriture validée."""
   if not rows or any(not r[3].startswith(("411", "44571", "706")) for r in rows):
       return False
   produits = [r for r in rows if r[3].startswith("706")]
   ht = _c((doc.get("totals") or {}).get("amount_ht"))
   return (bool(produits) and bool(ht and ht > 0)
           and all(_integer(r[6]) == 0 and (_integer(r[7]) or 0) > 0 for r in produits)
           and sum(_integer(r[7]) for r in produits) == ht)


def _sur_debits(day, debut, fin):
   return bool(debut and debut.isoformat() <= day and (not fin or day < fin.isoformat()))


def _nature_operation(doc, rows):
   category = model.operation_category_code(doc.get("operation_category"))
   if category == 0 and not doc.get("operation_category") and _prestation_journalisee(doc, rows):
       return 2
   return category


def _motif_facture(dossier, doc, nature, entry):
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
   return ""


def _event(dossier, doc, nature, entry, opt_debits, fin_debits, advanced, rows, exigibilite):
   motif = _motif_facture(dossier, doc, nature, entry)
   if motif:
       return motif
   day = entry[6]
   if advanced:
       return "Un paiement est daté avant l’écriture de facture : vérifier l’exigibilité des acomptes."
   category = _nature_operation(doc, rows)
   mode = str(doc.get("vat_payment_mode") or "").casefold()
   if nature == "collectee":
       if category == 1 and doc.get("delivery_date") == day:
           return ""
       if category == 2:
           if exigibilite == "encaissements" and not _sur_debits(day, opt_debits, fin_debits):
               return ATTENTE_ENCAISSEMENT
           if mode not in ("débits", "debits"):
               return "Prestations de services : rapprocher les encaissements validés pour établir l’exigibilité."
           if not _sur_debits(day, opt_debits, fin_debits):
               return "Prestations sur les débits : option effective à confirmer ; la mention par défaut ne suffit pas."
           return ""
       return "Nature mixte, non renseignée, ou date de livraison différente ou manquante."
   if category != 1:
       return ACHAT_EXIGIBILITE
   if doc.get("delivery_date") != day or doc.get("payment_received_date") != day:
       return ACHAT_DATES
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


def _facture_encaissements(dossier, doc, written, rows, opt_debits, fin_debits):
   if not written:
       return None, "Facture sans écriture de vente validée unique."
   motif = _motif_facture(dossier, doc, "collectee", written)
   if motif:
       return None, motif
   if _sur_debits(written[6], opt_debits, fin_debits):
       return None, "Facture relevant de l’option sur les débits à sa date."
   category = _nature_operation(doc, rows)
   if category == 1:
       return None, "Livraison de biens : contrôler la TVA à la livraison ou à l’acompte."
   if category not in (2,3):
       return None, "Nature de la facture à renseigner avant de retenir le règlement."
   totals = doc.get("totals") or {}
   ttc = _c(totals.get("amount_ttc"))
   groupes = []
   for raw in rows:
       if not raw[3].startswith("445"):
           continue
       if (len(raw) < 11 or not raw[3].startswith("44571") or raw[8] != "collectee"
           or _integer(raw[6]) != 0):
           return None, "Nature ou sens de la ligne fiscale à rapprocher de la facture."
       rate, base, taxe = map(_integer, (raw[9], raw[10], raw[7]))
       if not all(n and n > 0 for n in (rate, base, taxe)) or not _group_source(doc, rate, base, taxe):
           return None, "Taux, base ou TVA à rapprocher de la facture."
       groupes.append({"compte":raw[3], "taux":rate, "base_max_centimes":base, "tva_max_centimes":taxe})
   if not ttc or ttc < 0 or not groupes or len({g["taux"] for g in groupes}) != len(groupes):
       return None, "Ventilation par taux ou montant TTC de la facture à vérifier."
   total_tiers = sum(int(r[6])-int(r[7]) for r in rows if r[3].startswith("411"))
   if total_tiers != ttc or sum(g["tva_max_centimes"] for g in groupes) != _c(totals.get("vat")):
       return None, "La créance ou la TVA du journal ne concorde pas avec la facture."
   total_taxable = sum(g["base_max_centimes"] + g["tva_max_centimes"] for g in groupes)
   return {"piece":str(doc.get("number") or doc["id"]), "date":written[6], "ttc":ttc, "groupes":groupes,
           "taxable":category == 2 and total_taxable == ttc}, ""


def _tva_encaissee(dossier, recettes, facture_par_id, exercice_dates, opt_debits, fin_debits, start, end):
   """Affecter la TVA une fois, par règlement, avec un arrondi cumulé par facture."""
   totals = defaultdict(int)
   premiers = {}
   for recu in recettes:
       for ident, montant in recu["affectations"].items():
           premiers.setdefault(ident, recu["date"])
           totals[ident] += montant
   factures, cumuls = {}, defaultdict(int)
   preparees, fiscales, a_ventiler = [], [], []
   for recu in recettes:
       date_recu = recu["date"]
       visible = start<=date_recu<=end
       details, ttc_retenu = [], 0
       for ident, montant in sorted(recu["affectations"].items()):
           if ident not in factures:
               written, rows = facture_par_id.get(ident, (None, []))
               factures[ident] = _facture_encaissements(dossier,dossier.doc(ident),written,rows,opt_debits,fin_debits)
           facture, motif = factures[ident]
           if facture and premiers[ident] < facture["date"]:
               motif = "Versement repéré avant la facture : traiter l’acompte séparément."
           if facture and totals[ident] > facture["ttc"]:
               motif = "Les règlements cumulés dépassent le TTC de cette facture."
           if facture and _sur_debits(date_recu, opt_debits, fin_debits):
               motif = "Règlement à vérifier pendant l’ancienne option sur les débits."
           if not any(lo<=date_recu<=hi for lo,hi in exercice_dates):
               motif = "Date du règlement hors des exercices comptables."
           piece = (dossier.doc(ident) or {}).get("number") or ident
           if motif:
               details.append({"piece":piece, "montant_centimes":montant, "motif":motif})
               continue
           full = montant == facture["ttc"]
           groupes = facture["groupes"]
           if not facture["taxable"] or (not full and len(groupes) != 1):
               details.append({"piece":piece, "montant_centimes":montant,
                               "motif":"Ventilation du règlement à confirmer par taux et nature."})
               if visible:
                   a_ventiler.append({"id":recu["id"]+":"+ident,"document_id":ident,"date":date_recu,
                                      "reglement":recu["numero"],"piece":piece,"montant_centimes":montant,"groupes":groupes})
               continue
           prev = cumuls[ident]
           cumul = prev + montant
           cumuls[ident] = cumul
           if not visible:
               continue
           ttc_retenu += montant
           details.append({"piece":piece, "montant_centimes":montant, "motif":"Retenu sur encaissement."})
           for g in groupes:
               taxe = g["tva_max_centimes"]
               if full:
                   base = g["base_max_centimes"]
               else:
                   total = facture["ttc"]
                   taxe_cumulee = (2*cumul*taxe + total) // (2*total)
                   taxe_precedente = (2*prev*taxe + total) // (2*total)
                   taxe = taxe_cumulee - taxe_precedente
                   base = montant-taxe
               fiscales.append({"date":date_recu,"journal":recu["journal"],"numero":recu["numero"],"reference":piece,
                                "source":ident,"ecriture_id":recu["id"],"ligne_id":f'{recu["id"]}:{ident}:{g["taux"]}',
                                "compte":g["compte"],"statut":"retenu","nature":"collectee","origine":"encaissement",
                                "taux_centiemes":g["taux"],"base_centimes":base,"montant_centimes":taxe,
                                "motif":"Encaissement affecté · "+recu["origine"]})
       if visible:
           preparees.append({k:v for k,v in recu.items() if k != "affectations"} |
                            {"details":details,"retenu_centimes":ttc_retenu,
                             "reste_centimes":recu["montant_centimes"]-ttc_retenu})
   return preparees, fiscales, a_ventiler


def _balance_tva(state, key, start, end, fiscal):
   ident = "epure-" + key
   book = next((b for b in journaux_existants(state) if b["id"] == ident), None)
   rows, filtres = {}, []
   if book:
       for exo in book["exercices"]:
           du, au = max(start,exo["debut"]), min(end,exo["fin"])
           if du > au:
               continue
           filtre = {"dossier":ident,"exercice":exo["nom"],"du":du,"au":au}
           filtres.append(filtre)
           for solde in ComptaTravail.report([book],"balance-comptable",filtre):
               compte = solde["compte"]
               if not compte.startswith(("445","411","512","53","70")) or not (solde["debit"] or solde["credit"]):
                   continue
               row = rows.setdefault(compte, {"compte":compte,"libelle":solde["libelle"],"debit":0,"credit":0})
               row["debit"] += solde["debit"]
               row["credit"] += solde["credit"]
   rapprochements = []
   for prefix, libelle, nature in (("44571","TVA collectée","collectee"),("44562","TVA sur immobilisations","deductible"),
                                   ("44566","TVA sur autres biens et services","deductible")):
       mouvements = [r for c,r in rows.items() if c.startswith(prefix)]
       sens = 1 if nature == "deductible" else -1
       balance = sum((r["debit"]-r["credit"])*sens for r in mouvements)
       retenu = sum(r["montant_centimes"] for r in fiscal if r["compte"].startswith(prefix)
                    and r["nature"] == nature and r["statut"] in ("retenu","confirme"))
       rapprochements.append({"compte":prefix,"libelle":libelle,"balance":balance,"preparation":retenu,
                               "ecart":balance-retenu})
   return {"lignes":[row for _,row in sorted(rows.items())], "rapprochements":rapprochements, "filtres":filtres}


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
       fin_debits = _date(params.get("encaissements_depuis"))
       if params.get("encaissements_depuis") and (not opt_debits or not fin_debits or fin_debits<=opt_debits):
           raise ValueError("Les dates de l’ancienne option sur les débits sont incohérentes.")
       exigibilite = params.get("exigibilite","indetermine")
       revision_livre, etat_livre = self.store.lire(self.key, "compta")
       revision_controles, controles = self.store.lire(self.key, CONTROLES)
       controles = controles or {}
       lines, alerts, verification, allocations_vente, encaissements = [], [], [], [], []
       mouvements = defaultdict(lambda: {"debit_centimes":0, "credit_centimes":0})
       by_rate = defaultdict(lambda: {
           "collectee_centimes": 0, "deductible_centimes": 0,
           "base_collectee_centimes": 0, "base_deductible_centimes": 0,
       })
       try:
           book = ouvrir_livre(dict((etat_livre or {}).get("dossiers", [])), "epure-"+self.key)
       except FileNotFoundError:
           book = None
           alerts.append("Aucun journal comptable tenu dans ce dossier. Aucun montant ne peut être préparé.")
       validated, covered = 0, False
       exercises = []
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
           if exigibilite=="encaissements":
               all_receipts = tva_reglements.encaissements(dossier, book, self.store, self.key,
                                                          posted, paiement_lignes, payments)
               facture_par_id = {src:(r,paiement_lignes[r[0]]) for src,r in posted_by_source.items() if source_freq[src]==1}
               dates = [(lo.isoformat(),hi.isoformat()) for lo,hi in exercises if lo and hi]
               encaissements, fiscales, allocations_vente = _tva_encaissee(
                   dossier, all_receipts, facture_par_id, dates, opt_debits, fin_debits, s, e)
               if covered:
                   lines.extend(fiscales)
                   for row in fiscales:
                       rate = row["taux_centiemes"]
                       by_rate[rate]["collectee_centimes"] += row["montant_centimes"]
                       by_rate[rate]["base_collectee_centimes"] += row["base_centimes"]
               else:
                   for recu in encaissements:
                       recu.update(retenu_centimes=0, reste_centimes=recu["montant_centimes"],
                                   motif="Exercices incomplets pour la période choisie.")
                   allocations_vente=[]
               if any(r["reste_centimes"] for r in encaissements):
                   alerts.append("Des recettes de banque ou de caisse restent à rapprocher ou relèvent d’un autre traitement fiscal.")
           for entry in posted:
               day = entry[6]
               dans_periode = s<=day<=e
               sources_in_entry = supported[entry[0]]
               if not dans_periode and not any(r[0] in controles for r in sources_in_entry):
                   continue
               src = entry[13] if len(entry)>13 else ""
               doc = dossier.doc(src) if src else None
               if dans_periode and src in payments and entry[2] in ("BQ", "CA"):
                   p, targets = payments[src]
                   if exigibilite=="encaissements" and p.get("kind")=="customer":
                       targets = ()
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
               for raw in sources_in_entry:
                   if not dans_periode and raw[0] not in controles:
                       continue
                   amount_d, amount_c = _integer(raw[6]), _integer(raw[7])
                   tag = raw[8] if len(raw)>8 else ""
                   rate, base = (_integer(raw[i]) if len(raw)>i else None for i in (9,10))
                   nature = tag if tag in ("collectee","deductible","autoliquidee") else "non-classee"
                   account = raw[3]
                   amount = None if amount_d is None or amount_c is None else (
                       amount_d-amount_c if nature=="deductible" else amount_c-amount_d)
                   if dans_periode and account.startswith("4456") and amount_d is not None and amount_c is not None:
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
                   elif doc and not _group_source(doc, rate, base, amount):
                       reason = "Écart entre la pièce source et le journal : rapprocher la ventilation de TVA."
                   else:
                       reason = _event(dossier, doc, nature, entry, opt_debits, fin_debits,
                                       any(p<day for p in received[src]), paiement_lignes[entry[0]], exigibilite)
                   if not covered and not reason:
                       reason = "Exercices incomplets pour la période choisie."
                   row = _row(entry, compte=account, nature=nature, taux=rate, base=base, montant=amount,
                              motif=reason, line_id=raw[0])
                   if reason == ATTENTE_ENCAISSEMENT:
                       row["statut"] = "suivi-encaissement"
                   if not reason and nature == "collectee" and not doc.get("operation_category"):
                       row["motif"] = "Prestation identifiée par l’écriture au 706. Option sur les débits confirmée."
                   reception = _date(doc.get("payment_received_date")) if doc else None
                   if covered and nature == "deductible" and reason in (ACHAT_EXIGIBILITE, ACHAT_DATES):
                       signature = [entry, raw, doc["date"], doc.get("delivery_date"),
                                    doc.get("payment_received_date"), doc.get("operation_category"),
                                    doc.get("vat_payment_mode"), received[src], reason]
                       empreinte = hashlib.sha256(json.dumps(signature).encode()).hexdigest()
                       row["controle_achat"] = {"empreinte": empreinte,
                                                 "reception": reception.isoformat() if reception else None}
                       existing = controles.get(raw[0])
                       if existing and existing["empreinte"] == empreinte:
                           confirmation = existing
                           row["confirmation_achat"] = confirmation
                           if s<=confirmation["date"]<=e:
                               row.update(statut="confirme", motif="Déduction confirmée sur justificatif.")
                           else:
                               row.update(statut="autre-periode", motif="Déduction affectée à une autre période.")
                   if not dans_periode and row["statut"] != "confirme":
                       continue
                   lines.append(row)
                   if (dans_periode and row["statut"]=="a-verifier" and doc and doc.get("flow")=="purchase"
                           and nature=="deductible" and account.startswith("4456")):
                       category=model.operation_category_code(doc.get("operation_category"))
                       if category != 1 and amount and amount>0:
                           dates=sorted(set(d for d in received.get(src,[]) if d<=e))
                           fournisseur = dossier.partner(doc.get("partner_id"))
                           fiche = ({"id":fournisseur["id"], "nom":fournisseur.get("name") or fournisseur["id"]}
                                    if fournisseur and fournisseur.get("kind")=="supplier" and fournisseur.get("id") else None)
                           verification.append({**lines[-1], "piece":str(doc.get("number") or doc.get("number_draft") or ""),
                                                "libelle":entry[8], "fournisseur":fiche,
                                                "reglements_dates":dates,
                                                "paiement_partiel_ou_total_a_verifier":bool(dates)})
                   if row["statut"] in ("retenu", "confirme"):
                       by_rate[rate][nature+"_centimes"] += amount
                       by_rate[rate]["base_"+nature+"_centimes"] += base
               if dans_periode and not sources_in_entry and entry[2] in ("VE","AC"):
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
       if not validated and not any(row["statut"]=="confirme" for row in lines):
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
           has_sales = bool(values.get("base_collectee_centimes") or values.get("collectee_centimes"))
           vente_par_taux.append({"taux_centiemes":rate, "case":modele["taux"].get(rate) if modele else None,
                                 "base_centimes":values["base_collectee_centimes"] if has_sales else None,
                                 "tva_centimes":values["collectee_centimes"] if has_sales else None})
       immos=sum(row["montant_centimes"] for row in lines if row["statut"] in ("retenu", "confirme")
                 and row["nature"]=="deductible" and row["compte"].startswith("44562"))
       return {
           "dossier_id":self.key, "modele":modele, "format":format_tva, "exigibilite":exigibilite,
           "transition":TRANSITION, "ventes_par_taux":vente_par_taux,
           "mouvements_4456":[{"compte":k,**v,"variation_centimes":v["debit_centimes"]-v["credit_centimes"]}
                              for k,v in sorted(mouvements.items())],
           "achats_service_a_verifier":verification, "ventes_a_rapprocher":ventes_a_rapprocher,
           "encaissements_a_ventiler":allocations_vente,"comptes_sans_profil":comptes_sans_profil,
           "encaissements":encaissements, "controle_balance":_balance_tva(etat_livre or {}, self.key, s, e, lines),
           "base_ventes_classees_centimes":sum(x["base_collectee_centimes"] for x in par_taux),
           "tva_immobilisations_classee_centimes":immos,
           "tva_autres_biens_services_classee_centimes":deductible-immos,
           "debut": s, "fin": e, "statut": state, "libelle_statut": label,
           "totaux": {"collectee_centimes":collected, "deductible_centimes":deductible,
                      "solde_centimes":collected-deductible},
           "par_taux": par_taux, "lignes": sorted(lines, key=lambda x:(x["date"],x["numero"],x["ligne_id"])),
           "alertes": alerts, "limites": LIMITES, "sources": {"notice":NOTICE,"exigibilite":EXIGIBILITE,"deduction":DEDUCTION},
           "pret_au_depot": False, "nombre_ecritures_validees":validated,
           "revision_livre": revision_livre, "revision_controles": revision_controles,
           "exercices_journal": [[lo.isoformat(), hi.isoformat()] for lo,hi in exercises if lo and hi],
       }

   def controler_achat(self, params, payload):
       result = self.lire(params)
       if payload.get("revision") != result["revision_controles"]:
           raise ValueError("Le contrôle TVA a changé. Actualisez la préparation.")
       row = next((row for row in result["lignes"] if row["ligne_id"] == payload.get("ligne_id")
                   and row.get("controle_achat")), None)
       if row is None or payload.get("empreinte") != row["controle_achat"]["empreinte"]:
           raise ValueError("La pièce ou l’écriture a changé. Actualisez la préparation.")
       revision, controles = self.store.lire(self.key, CONTROLES)
       if revision != result["revision_controles"]:
           raise ValueError("Le contrôle TVA a changé. Actualisez la préparation.")
       controles = controles or {}
       if payload.get("retirer") is True:
           if row.get("confirmation_achat"):
               del controles[row["ligne_id"]]
       else:
           day = _date(payload.get("date"))
           preuve = payload.get("preuve")
           if (not day or day > date.today()
                   or not any(lo<=day.isoformat()<=hi for lo,hi in result["exercices_journal"])):
               raise ValueError("Choisissez la date fiscale vérifiée dans un exercice couvert par le journal.")
           if not isinstance(preuve, str) or not 1 <= len(preuve.strip()) <= 180 or payload.get("confirme") is not True:
               raise ValueError("Indiquez le justificatif et confirmez le contrôle de l’intégralité de cette ligne.")
           controles[row["ligne_id"]] = {"date":day.isoformat(), "preuve":preuve.strip(),
                                         "empreinte":row["controle_achat"]["empreinte"]}
       self.store.ecrire(self.key, CONTROLES, "", revision, controles,
                         revision_gestion=self.service.dossier.revision, revision_livre=result["revision_livre"])
       return {"message":"Contrôle de déduction enregistré dans la préparation TVA."}
