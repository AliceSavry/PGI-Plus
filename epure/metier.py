"""Services communs. Les pièces et les créneaux restent gérés par Gestion Plus."""
import copy
import datetime as dt
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import UUID

import model

AXE = "SOLUTION-PROJETS"
FACTURES = {2, 7, 9, 10, 11, 23, 24, 25, 26}
ACOMPTES = {10, 11, 25, 26}
AVOIRS = {9, 11, 24, 26}


def texte(data, key, required=True, maximum=180):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError(f"Vérifiez le champ « {key} ».")
    return value.strip()


def uuid(value):
    try:
        return UUID(str(value)).hex
    except (ValueError, TypeError):
        raise ValueError("Identifiant invalide.")


def centimes(value):
    try:
        result = Decimal(str(value).replace(",", "."))
        if not result.is_finite() or abs(result) > 10**12:
            raise ValueError
        return int((result * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        raise ValueError("Montant invalide.")


class Services:
    def __init__(self, dossier):
        self.dossier = dossier

    @property
    def projects(self):
        return self.dossier.data.setdefault("solution_projects", {})

    @property
    def slots(self):
        return self.dossier.data.setdefault("solution_slots", {})

    @contextmanager
    def transaction(self):
        previous = copy.deepcopy(self.dossier.data)
        autosave = self.dossier.autosave
        self.dossier.autosave = False
        try:
            yield
            self.dossier.autosave = autosave
            self.dossier.save()
        except BaseException:
            self.dossier.data = previous
            raise
        finally:
            self.dossier.autosave = autosave

    def project(self, payload):
        key = uuid(payload.get("id"))
        label = texte(payload, "nom")
        if key in self.projects:
            return self.projects[key]
        dossier = self.dossier
        axis = dossier.analytical_axis(AXE)
        if axis is None:
            if any(row["code"] == AXE for row in dossier.analytical_axes):
                raise ValueError("Le code de l’axe des projets est déjà utilisé.")
            dossier.analytical_axes.append({
                "id": AXE, "code": AXE, "label": "Projets Solution Plus",
                "kind": "Projet", "active": True,
            })
        code = f"PROJ-{key.upper()}"
        ok, message, section = dossier.save_analytical_section({
            "code": code, "label": label, "axis_id": AXE,
        })
        if not ok:
            raise ValueError(message)
        project = {"id": key, "nom": label, "section": section, "code": code, "tranches": {}}
        self.projects[key] = project
        return project

    def affecter(self, payload):
        dossier = self.dossier
        project = self.trouver_projet(payload)
        doc = dossier.doc(texte(payload, "piece"))
        if not doc:
            raise ValueError("Pièce Gestion Plus introuvable.")
        if doc.get("analytical_section_id") == project["section"]:
            return self.piece(doc)
        if doc.get("sealed") or doc.get("transfer_sealed") or doc.get("validation_state"):
            raise ValueError("Affectez le projet au brouillon avant sa validation.")
        for line in doc.get("lines", []):
            sections = {row["section_id"] for row in dossier.line_analytical_allocations(doc, line)}
            if sections - {project["section"]}:
                raise ValueError("Cette pièce est déjà ventilée. Vérifiez les sections dans Gestion Plus.")
        ok, message = dossier.assign_analytical_section(doc["id"], project["section"])
        if not ok:
            raise ValueError(message)
        return self.piece(doc)

    def trouver_projet(self, payload):
        project = self.projects.get(uuid(payload.get("projet")))
        if not project or not self.dossier.analytical_section(project["section"]):
            raise ValueError("Projet ou section analytique introuvable.")
        return project

    def tranche(self, payload):
        project = self.trouver_projet(payload)
        key = uuid(payload.get("id"))
        if key in project["tranches"]:
            return project["tranches"][key]
        dossier = self.dossier
        client = dossier.partner(texte(payload, "client"))
        if not client or client.get("kind") != "customer" or int(client.get("active_state", 0)) == 2:
            raise ValueError("Sélectionnez un client actif.")
        article = dossier.item(texte(payload, "article"))
        if not article or not model.item_is_service(article) or not model.item_allowed_in_flow(article, "sale"):
            raise ValueError("Sélectionnez un article de service autorisé à la vente.")
        label = texte(payload, "libelle")
        amount = centimes(payload.get("montant"))
        if amount <= 0:
            raise ValueError("Renseignez un montant HT positif.")
        doc_id = dossier.new_document(2, client["id"], save=False)
        doc = dossier.doc(doc_id)
        doc["reference"] = f"{project['nom']} · {label}"
        doc["analytical_section_id"] = project["section"]
        dossier.add_line_to_doc(doc_id, article["id"], qty=1, pu=amount / 100,
                                discount=0, caption=label, save=False)
        # Le montant saisi est le montant convenu pour la tranche.
        doc["discount_rate"] = doc["financial_discount_rate"] = 0
        dossier.recalc(doc)
        dossier.log("Tranche Projet Plus", doc["reference"], doc_id)
        result = self.piece(doc)
        project["tranches"][key] = result
        return result

    def planifier(self, payload):
        key = uuid(payload.get("id"))
        if key in self.slots:
            return self.slots[key]
        kind = texte(payload, "type")
        if kind not in ("rdv", "interne", "formation"):
            raise ValueError("Type de créneau inconnu.")
        date = dt.date.fromisoformat(texte(payload, "date")).isoformat()
        start = dt.time.fromisoformat(texte(payload, "debut")).strftime("%H:%M")
        end = dt.time.fromisoformat(texte(payload, "fin")).strftime("%H:%M")
        if end <= start:
            raise ValueError("La fin doit être postérieure au début.")
        slot = {"id": key, "type": kind, "date": date, "debut": start, "fin": end,
                "nom": texte(payload, "nom"), "gestion": ""}
        if kind != "interne":
            article = self.dossier.item(texte(payload, "article"))
            if not article or not model.item_is_service(article) or not model.item_allowed_in_flow(article, "sale"):
                raise ValueError("Choisissez une prestation vendable dans Gestion Plus.")
            price = centimes(payload.get("montant"))
            if price <= 0:
                raise ValueError("Renseignez le tarif HT de la prestation.")
            ok, message, slot_id = self.dossier.save_planning_slot({
                "date": date, "start": start, "end": end,
                "client_id": texte(payload, "client"), "item_id": article["id"],
                "unit_price": price / 100, "quantity": 1, "vat_rate": article.get("vat_rate", 0),
                "event_type": ("Formation" if kind == "formation" else
                               "Rendez-vous" if "Rendez-vous" in self.dossier.choice_values("planning_event_types")
                               else "Autre"),
                "notes": slot["nom"], "to_invoice": True,
            })
            if not ok:
                raise ValueError(message)
            slot["gestion"] = slot_id
        self.slots[key] = slot
        return slot

    def transferer_creneau(self, payload):
        dossier = self.dossier
        key = texte(payload, "id")
        slot = self.slots.get(key)
        native = dossier.planning_slot(slot["gestion"] if slot else key)
        if not native:
            raise ValueError("Ce créneau ne peut pas être facturé.")
        kind = texte(payload, "destination")
        if kind not in ("quote", "invoice"):
            raise ValueError("Choisissez devis ou facture.")
        links = self.pieces_creneau(native)
        if links[kind]:
            return self.piece(dossier.doc(links[kind]))
        if (links["invoice"] or not native.get("to_invoice", True)
                or not dossier.planning_invoice_selection([native["id"]])["eligible"]):
            raise ValueError("Vérifiez que le créneau est actif, facturable et lié à un article.")
        if kind == "invoice" and links["quote"]:
            raise ValueError("Un devis existe. Transformez-le dans Gestion Plus pour garder le lien.")
        operation = dossier.planning_quote_slots if kind == "quote" else dossier.invoice_planning_slots
        ids, messages = operation([native["id"]])
        if len(ids) != 1:
            raise ValueError(" ".join(messages))
        return self.piece(dossier.doc(ids[0]))

    def pieces_creneau(self, native):
        dossier = self.dossier
        existing = {key: native.get(f"{key}_id") for key in ("quote", "invoice")}
        quote = dossier.doc(existing["quote"])
        invoice = dossier.doc(existing["invoice"])
        if not invoice and quote:
            targets = quote.get("transformed_to_ids", []) or [quote.get("transformed_to_id")]
            invoice = next((doc for key in targets if (doc := dossier.doc(key))
                            and doc["type"] in (2, 7)), None)
        return {"quote": quote["id"] if quote else "", "invoice": invoice["id"] if invoice else ""}

    @staticmethod
    def piece(doc):
        return {"id": doc["id"], "nom": doc.get("number") or model.doc_type_label(doc["type"]),
                "tiers": doc.get("partner_name", ""), "date": doc.get("date", ""),
                "type": doc["type"], "section": doc.get("analytical_section_id", ""),
                "validee": bool(doc.get("validation_state")),
                "ttc": centimes(doc.get("totals", {}).get("amount_ttc", 0))}

    def bilan(self, start=None, end=None):
        d = self.dossier
        start = dt.date.fromisoformat(start or d.settings["exercise_start"])
        end = dt.date.fromisoformat(end or d.settings["exercise_end"])
        if end < start:
            raise ValueError("La fin de période doit suivre le début.")
        groups = {p["section"]: {**p, "charges": 0, "produits": 0, "marge": 0, "lignes": []}
                  for p in self.projects.values()}
        for entry in d.analytical_entries(start, end):
            group = groups.get(entry["section_id"])
            if group is None or entry["type"] in ACOMPTES:
                continue
            field = "charges" if entry["flow"] == "purchase" else "produits"
            value = centimes(entry["ht"])
            group[field] += value
            group["lignes"].append({"date": entry["date"], "piece": entry["number"],
                                    "id": entry["doc_id"], "nom": entry["caption"],
                                    "nature": field, "montant": value})
        for group in groups.values():
            group["marge"] = group["produits"] - group["charges"]
        return {"debut": start.isoformat(), "fin": end.isoformat(), "projets": list(groups.values())}

    def workspace(self):
        d = self.dossier
        slots = [dict(s) for s in self.slots.values()]
        attached = {s["gestion"]: s for s in slots if s["gestion"]}
        for native in d.planning_slots:
            slot = attached.get(native["id"])
            if slot is None:
                slot = {"id": native["id"], "type": "gestion", "gestion": native["id"],
                        "nom": native.get("title") or native.get("number", "Créneau"),
                        "date": native.get("date"), "debut": native.get("start"), "fin": native.get("end")}
                slots.append(slot)
            links = self.pieces_creneau(native)
            if native.get("solution_internal"):
                slot["type"] = "interne"
            slot.update({"nom": native.get("solution_title") or slot["nom"],
                         "date":native.get("date"),"debut":native.get("start"),"fin":native.get("end"),
                         "statut": native.get("status", ""), "client": native.get("client_name", ""),
                         "devis": links["quote"], "facture": links["invoice"],
                         "facturable": bool(native.get("to_invoice", True)) and native.get("status") != "Annulé"})
        return {"entreprise": d.company.get("name", ""), "enseignement":model.education_enabled(d),
                "analytique": self.bilan(),
                "pieces": [self.piece(doc) for doc in reversed(d.documents)],
                "clients": [{"id": p["id"], "nom": p["name"]} for p in d.partners
                            if p.get("kind") == "customer" and int(p.get("active_state", 0)) != 2],
                "services": [{"id": a["id"], "nom": a.get("caption") or a["id"]} for a in d.items
                             if model.item_is_service(a) and model.item_allowed_in_flow(a, "sale")],
                "creneaux": sorted(slots, key=lambda s: (s.get("date") or "", s.get("debut") or "")),
                "indicateurs": d.kpis()}
