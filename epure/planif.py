"""Services de l'agenda Épure, adossés au moteur de planification de Gestion."""
import csv
import datetime as dt
import hashlib
import http.client
import io
import json
import re
import ssl
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import calendar_sync
import model
import wordcraft
import xlsx
from metier import texte, uuid


FIELDS = {
    "date", "start", "end", "client_id", "items", "colleagues", "equipment_id",
    "event_type", "mode", "location", "notes", "status", "solution_internal",
    "quantity_source", "quantity_from_duration", "achieved_hours", "hourly_cost",
    "vat_rate", "travel_billable", "travel_blocked", "travel_amount", "travel_note",
    "to_invoice", "alarm_enabled", "alarm_type", "alarm_value",
}


ECOFAC_HOST = "mon-espace.ecofac.fr"
ECOFAC_CALENDAR_PATH = re.compile(r"/netypareo(?:/index\.php)?/planning/ical/[A-Za-z0-9_-]{1,180}(?:\.ics)?/?")
CALENDAR_LIMIT = 2_000_000


def lire_agenda_ecofac(payload):
    """Lit le flux publié NetYParéo sans cookies ni transmission du lien aux journaux."""
    address = texte(payload, "url", maximum=1024)
    url = urlsplit(address)
    if (url.scheme not in ("https", "webcal") or url.netloc.lower() != ECOFAC_HOST
            or not ECOFAC_CALENDAR_PATH.fullmatch(url.path) or url.query or url.fragment):
        raise ValueError("Collez l’adresse iCalendar publiée par NetYParéo Ecofac.")

    context = ssl.create_default_context()
    for cafile in model.Dossier._calendar_cafiles():
        try:
            context.load_verify_locations(cafile=cafile)
        except (OSError, ssl.SSLError):
            continue
    connection = http.client.HTTPSConnection(ECOFAC_HOST, timeout=12, context=context)
    try:
        # http.client ne suit pas les redirections vers la page de connexion
        # ou vers un autre service.
        connection.request("GET", url.path, headers={
            "Accept": "text/calendar, text/plain;q=0.9",
            "User-Agent": "Solution Plus/1.0",
        })
        with connection.getresponse() as response:
            if response.status in (401, 403, 404, 410) or 300 <= response.status < 400:
                raise ValueError("Ecofac demande une connexion ou le lien iCalendar n’est plus valide. Copiez le lien publié depuis NetYParéo.")
            if response.status != 200:
                raise ValueError("Ecofac ne répond pas avec un agenda. Réessayez dans quelques instants.")
            content = response.read(CALENDAR_LIMIT + 1)
            encoding = response.headers.get_content_charset() or "utf-8-sig"
    except (OSError, http.client.HTTPException):
        raise ValueError("Solution Plus n’a pas pu établir la connexion sécurisée avec Ecofac. Réessayez ou importez le fichier iCalendar.") from None
    finally:
        connection.close()

    if len(content) > CALENDAR_LIMIT:
        raise ValueError("L’agenda Ecofac est trop volumineux. Exportez une période plus courte.")
    try:
        calendar = content.decode(encoding).lstrip("\ufeff")
    except (LookupError, UnicodeError):
        raise ValueError("L’encodage du calendrier Ecofac est illisible. Importez un fichier iCalendar encodé en UTF-8.") from None
    if not calendar.lstrip().upper().startswith("BEGIN:VCALENDAR") or not calendar.rstrip().upper().endswith("END:VCALENDAR"):
        raise ValueError("Ecofac a renvoyé une page au lieu d’un agenda. Vérifiez le lien iCalendar publié dans NetYParéo.")
    return {"text": calendar, "source": "Agenda Ecofac"}


class Agenda:
    def __init__(self, service):
        self.service = service
        self.dossier = service.dossier

    def rows(self):
        d = self.dossier
        aliases = {v["gestion"]: v for v in self.service.slots.values() if v["gestion"]}
        rows = [self.present(s, aliases.get(s["id"])) for s in d.planning_slots]
        rows.extend(self.legacy(s) for s in self.service.slots.values() if not s["gestion"])
        return sorted(rows, key=lambda s: (s["date"], s["start"], s["number"]))

    def legacy(self, slot):
        return {
            "id": slot["id"], "date": slot["date"], "start": slot["debut"], "end": slot["fin"],
            "number": "", "title": slot["nom"], "solution_internal": True, "status": "Réservé",
            "client_name": "", "item_names": [], "colleagues": [], "items": [],
            "duration": self.dossier.planning_duration_hours({"start":slot["debut"], "end":slot["fin"]}),
            "net_amount": 0, "to_invoice": False, "event_type": "Autre",
            "revision": self.revision(slot),
        }

    @staticmethod
    def revision(slot):
        return hashlib.sha256(json.dumps(slot, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def present(self, slot, alias=None):
        d = self.dossier
        links = self.service.pieces_creneau(slot)
        items = d.planning_items_for(slot)
        alarm = d.planning_alarm_next(slot)
        conflicts = d.planning_conflicts(slot, ignore_id=slot["id"])
        return {
            **{field: slot[field] for field in FIELDS if field in slot},
            "id": alias["id"] if alias else slot["id"], "number": slot.get("number", ""),
            "title": slot.get("solution_title", (alias or {}).get("nom") or slot.get("title") or ""),
            "client_name": (d.partner(slot.get("client_id")) or {}).get("name", ""),
            "item_names": [(d.item(i["item_id"]) or {}).get("caption", i["item_id"]) for i in items],
            "items": items, "colleagues": d.planning_colleagues_for(slot),
            "duration": d.planning_duration_hours(slot), "net_amount": d.planning_slot_net_amount(slot),
            "cost_amount": slot.get("cost_amount"), "predicted_cost": slot.get("predicted_cost"),
            "conflict_note": " ".join(c["message"] for c in conflicts), "history": slot.get("history", []),
            "alarm_next": alarm.isoformat(timespec="minutes") if alarm else "",
            "devis": links["quote"], "facture": links["invoice"], "contract": slot.get("contract_id", ""),
            "revision": self.revision(slot),
        }

    def overview(self):
        d = self.dossier
        return {
            "slots": self.rows(), "statuses": model.PLANNING_STATUSES,
            "types": d.choice_values("planning_event_types"), "modes": d.choice_values("planning_modes"),
            "alarms": list(model.PLANNING_ALARM_TYPES.items()),
            "hours": [model.PLANNING_START_HOUR, model.PLANNING_END_HOUR],
            "clients": [[p["id"], p["name"]] for p in d.partners
                        if p.get("kind") == "customer" and not p.get("archived") and p.get("active_state") != 2],
            "articles": [[i["id"], i.get("caption", i["id"]), i.get("sale_price_ht"), i.get("vat_rate")]
                         for i in d.items if not i.get("archived") and model.item_allowed_in_flow(i,"sale")],
            "people": [[c["name"], c["name"]] for c in d.active_colleagues()],
            "equipment": [[e["id"], e.get("name", e["id"]), e.get("client_id")] for e in d.data.get("equipments", [])],
        }

    def resolve(self, key):
        previous = self.service.slots.get(key)
        native = self.dossier.planning_slot(previous["gestion"] if previous else key)
        if not native and not previous:
            raise ValueError("Créneau introuvable. Actualisez l’agenda.")
        return native, previous

    @staticmethod
    def motif_derogation(payload):
        if payload.get("force") is not True:
            return ""
        motif=texte(payload,"motif_conflit",required=False,maximum=500)
        if len(motif)<8:
            raise ValueError("Indiquez le motif de la dérogation au conflit (8 caractères minimum).")
        return motif

    def save(self, payload):
        d = self.dossier
        motif = self.motif_derogation(payload)
        key = texte(payload, "id")
        editing = bool(payload.get("revision"))
        if editing:
            native, legacy = self.resolve(key)
            if self.revision(native or legacy) != payload["revision"]:
                raise ValueError("Ce créneau a changé dans une autre fenêtre. Actualisez l’agenda avant de le modifier.")
        else:
            key = uuid(key)
            native, legacy = None, None
            if key in self.service.slots:
                return {"message":"Réservation déjà enregistrée."}
        data = {field: payload[field] for field in FIELDS if field in payload}
        title = texte(payload, "title", required=False)
        dates = payload.get("dates") or [data.get("date")]
        if not isinstance(dates,list):
            raise ValueError("Vérifiez les dates de réservation.")
        reservations = payload.get("reservations") or [{"date": date} for date in dates]
        if (not isinstance(reservations,list) or not 1 <= len(reservations) <= 120
                or any(not isinstance(row,dict) for row in reservations)):
            raise ValueError("Saisissez entre 1 et 120 réservations.")
        if editing and len(reservations) != 1:
            raise ValueError("Une modification porte sur un seul créneau.")
        if native and self.service.pieces_creneau(native)["invoice"] and not native.get("invoice_id"):
            raise ValueError("Une facture est liée à ce créneau via un devis.")
        if data.get("equipment_id"):
            equipment = d.equipment(data["equipment_id"])
            if not equipment or equipment.get("client_id") != data.get("client_id"):
                raise ValueError("Choisissez un équipement rattaché à ce client.")
        items = data.get("items") or []
        if not isinstance(items,list) or len(items)>50 or any(not isinstance(row,dict) for row in items):
            raise ValueError("Vérifiez la liste des articles.")
        people = data.get("colleagues") or []
        if not isinstance(people,list) or any(not isinstance(name,str) for name in people):
            raise ValueError("Vérifiez les intervenants.")
        data["colleague"] = people[0] if people else ""
        if data.get("vat_rate") in ("", None):
            data.pop("vat_rate", None)
        existing_items = {i["item_id"]:i for i in d.planning_items_for(native or {})}
        for row in items:
            item = d.item(row["item_id"])
            if not item or (row["item_id"] not in existing_items and not model.item_allowed_in_flow(item,"sale")):
                raise ValueError("Choisissez un article vendable.")
            row.setdefault("vat_rate",item.get("vat_rate",20))
        if items:
            data["item_id"] = items[0]["item_id"]
        saved = []
        for reservation in reservations:
            fields = {k:v for k,v in reservation.items() if k in ("date","start","end","status","notes")}
            day = dt.date.fromisoformat(texte(fields,"date")).isoformat()
            values = {**data, **fields, "date":day}
            ok, msg, sid = d.save_planning_slot(values, native["id"] if native else None, force=payload.get("force") is True)
            if not ok:
                raise ValueError(f"{day} · {msg}" if len(reservations)>1 else msg)
            slot=d.planning_slot(sid)
            slot["solution_title"] = title
            if motif:
                d.log("Dérogation planning",motif,sid)
            saved.append(slot)
        if not native or legacy:
            first = saved[0]
            self.service.slots[key] = {"id":key,"type":"interne" if data.get("solution_internal") else "gestion",
                                       "gestion":first["id"],"nom":title,"date":first["date"],"debut":first["start"],"fin":first["end"]}
        return {"message": msg if len(saved)==1 else f"{len(saved)} créneaux réservés.", "id": key}

    def change(self, payload):
        d = self.dossier
        ids = self.ids(payload)
        operation = payload.get("operation")
        motif = self.motif_derogation(payload) if operation=="bulk" else ""
        supplied = payload.get("changes") or {}
        if not isinstance(supplied,dict):
            raise ValueError("Vérifiez les modifications.")
        changes = {k:v for k,v in supplied.items() if k in
                   ("status","client_id","item_id","colleague")}
        for key in ids:
            native, legacy = self.resolve(key)
            invoice = self.service.pieces_creneau(native)["invoice"] if native else ""
            if operation == "delete":
                if invoice:
                    raise ValueError("Un créneau facturé ne peut plus être supprimé.")
                if native and native.get("contract_id"):
                    raise ValueError("Un créneau lié à un contrat ne peut plus être supprimé.")
                if native:
                    ok, msg = d.delete_planning_slot(native["id"])
                    if not ok:
                        raise ValueError(msg)
                if legacy:
                    del self.service.slots[key]
            elif operation == "bulk" and changes:
                if not native:
                    row = self.legacy(legacy)
                    self.save({**row, **changes, "items":[{"item_id":changes["item_id"]}] if changes.get("item_id") else [], "force":payload.get("force"), "motif_conflit":motif,
                               "colleagues":[changes["colleague"]] if changes.get("colleague") else []})
                    continue
                new = {**native, **changes}
                if new.get("equipment_id") and new.get("client_id") != native.get("client_id"):
                    if (d.equipment(new["equipment_id"]) or {}).get("client_id") != new["client_id"]:
                        raise ValueError("Modifiez l’équipement du créneau avant de changer son client.")
                if "colleague" in changes:
                    new["colleagues"] = [changes["colleague"]] if changes["colleague"] else []
                if "item_id" in changes and native.get("item_id") != changes["item_id"]:
                    new.pop("items", None)
                    item = d.item(new["item_id"]) or {}
                    new.update(unit_price=item.get("sale_price_ht"),vat_rate=item.get("vat_rate"))
                if invoice and not native.get("invoice_id"):
                    raise ValueError("Une facture est liée à ce créneau via un devis.")
                ok, msg, _ = d.save_planning_slot(new, native["id"], force=payload.get("force") is True)
                if not ok:
                    raise ValueError(msg)
                if motif:
                    d.log("Dérogation planning",motif,native["id"])
            else:
                raise ValueError("Choisissez une modification.")
        return {"message": f"{len(ids)} créneau(x) {'supprimé(s)' if operation=='delete' else 'mis à jour'}."}

    def delete_person(self, payload):
        ok, message = self.dossier.delete_colleague(texte(payload,"id"))
        if not ok:
            raise ValueError(message)
        return {"message":message}

    @staticmethod
    def ids(payload):
        ids = payload.get("ids")
        if not isinstance(ids,list) or not ids or len(ids)>2000 or any(not isinstance(i,str) for i in ids):
            raise ValueError("Sélectionnez des créneaux.")
        return list(dict.fromkeys(ids))

    def billing(self, payload, commit=False):
        d = self.dossier
        kind = payload.get("destination")
        if kind not in ("invoice","quote","contrat_prestation","contrat_sous_traitance"):
            raise ValueError("Choisissez une destination.")
        entries, skipped = [], []
        for key in self.ids(payload):
            native, legacy = self.resolve(key)
            label = (native or {}).get("number") or (legacy or {}).get("nom") or key
            if not native or not native.get("to_invoice",True) or native.get("solution_internal"):
                skipped.append(f"{label} est hors facturation.")
                continue
            if payload.get("only_done") and native.get("status") != "Réalisé":
                continue
            links = self.service.pieces_creneau(native)
            if links["invoice"] or (links["quote"] and kind in ("invoice","quote")):
                skipped.append(f"{label} est déjà lié à une facture ou à un devis. Ouvrez la pièce liée.")
                continue
            if kind.startswith("contrat_") and native.get("contract_id"):
                skipped.append(f"{label} est déjà lié à un contrat.")
                continue
            entries.append(native["id"])
        report = d.planning_invoice_selection(entries)
        result = {k: report[k] for k in ("clients","hours","total","line_count")}
        result.update(count=len(report["eligible"]), not_done=len(report["not_done"]), skipped=skipped+report["skipped"])
        result["revision"] = self.revision({"eligible":report["eligible"],"lignes":report["line_groups"]})
        if not commit:
            return result
        if payload.get("revision") != result["revision"]:
            raise ValueError("La sélection a changé. Recalculez l’aperçu du transfert.")
        ids = [s["id"] for s in report["eligible"]]
        if not ids:
            raise ValueError("Aucun créneau transférable. " + " ".join(result["skipped"][:4]))
        if kind.startswith("contrat_"):
            result["contracts"] = self.contracts(kind, report, payload)
        else:
            operation = d.invoice_planning_slots if kind=="invoice" else d.planning_quote_slots
            pieces, result["messages"] = operation(ids)
            result["pieces"] = [self.service.piece(d.doc(i)) for i in pieces]
        return result

    def contracts(self, kind, report, payload):
        d = self.dossier
        role = wordcraft.normalise_subcontract_role(payload.get("role"))
        result = []
        for client, slots in report["groups"].items():
            partner = d.partner(client)
            lines = [l for l in report["line_groups"] if l["client_id"]==client]
            ht = model.round2(sum(l["amount_ht"] for l in lines))
            vat = model.round2(sum(l["amount_ht"]*l.get("vat_rate",20)/100 for l in lines))
            dates = ", ".join(model.fr_date(s["date"]) for s in slots)
            details = " ; ".join(f"{l['caption']} × {l['quantity']:g}" for l in lines)
            extra = {"document.objet":f"Prestations du {dates} — {details}.",
                     "document.ht":model.money(ht),"document.tva":model.money(vat),
                     "document.ttc":model.money(ht+vat),"document.echeance":"à réception de la facture"}
            if kind == "contrat_sous_traitance":
                extra.update(wordcraft.subcontract_role_values(d, partner, role))
                if payload.get("remember_role"):
                    partner["subcontract_role"] = role
            doc = wordcraft.create_from_template(d,kind,partner_id=client,extra=extra)
            for slot in slots:
                slot["contract_id"] = doc["id"]
                slot["contract_template"] = kind
                if kind == "contrat_sous_traitance":
                    slot["subcontract_role"] = role
                slot.setdefault("history", []).append({"date":dt.datetime.now().isoformat(timespec="seconds"),
                    "user":"Administrateur","action":"Transfert en contrat","detail":doc["title"]})
            result.append({"id":doc["id"],"title":doc["title"]})
        return result

    def export(self, format, ids=None):
        d = self.dossier
        if format == "docx":
            contract = next((doc for doc in wordcraft.all_documents(d)
                             if doc["id"] == ids[0] and doc.get("kind") == "contrat"), None) if ids else None
            if not contract:
                raise ValueError("Contrat introuvable.")
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp)/"contrat.docx"
                wordcraft.export_docx(contract,d,path)
                return path.read_bytes(),"application/vnd.openxmlformats-officedocument.wordprocessingml.document","Contrat.docx"
        rows = [s for s in self.rows() if ids is None or s["id"] in ids]
        slots = []
        for row in rows:
            native, _ = self.resolve(row["id"])
            slots.append(native or {**row,"solution_title":row["title"],"to_invoice":False})
        if format=="ics":
            return d.planning_export_ics(slots).encode(),"text/calendar; charset=utf-8","Planification.ics"
        if format=="google":
            return d.planning_export_google_csv(slots).encode("utf-8-sig"),"text/csv; charset=utf-8","Google-Agenda.csv"
        if format=="html":
            return d.planning_export_google_html(slots).encode(),"text/html; charset=utf-8","Google-Agenda.html"
        headers = ["Numéro","Date","Début","Fin","Intitulé","Durée (h)","Client","Produits / services",
                   "Intervenants","Statut","Type","Mode","Lieu","Montant HT","À facturer","Facture"]
        values = [[s["number"],s["date"],s["start"],s["end"],s["title"],s["duration"],s["client_name"],
                   ", ".join(s["item_names"]),", ".join(s["colleagues"]), s["status"],s["event_type"],
                   s.get("mode",""),s.get("location",""),s["net_amount"],"Oui" if s.get("to_invoice") else "Non",
                   slot.get("invoice_number","")] for s,slot in zip(rows,slots)]
        if format=="csv":
            stream=io.StringIO()
            writer=csv.writer(stream,delimiter=";")
            writer.writerow(headers)
            writer.writerows(values)
            return stream.getvalue().encode("utf-8-sig"),"text/csv; charset=utf-8","Planification.csv"
        if format=="xlsx":
            with tempfile.TemporaryDirectory() as temp:
                path=Path(temp)/"planification.xlsx"
                xlsx.write_table(path,headers,values,name="Planification",title="Planification")
                return path.read_bytes(),"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","Planification.xlsx"
        raise ValueError("Format d’export inconnu.")

    def calendar_link(self, key):
        native, legacy = self.resolve(key)
        slot = native or self.legacy(legacy)
        return {"url":calendar_sync.google_template_url(self.dossier.planning_external_event(
            slot if native else {**slot,"solution_title":slot["title"]}))}

    def import_calendar(self, payload, commit=False):
        d = self.dossier
        text = texte(payload,"text",maximum=CALENDAR_LIMIT)
        preview = d.planning_import_candidates(text, texte(payload,"source",required=False))
        candidates = preview["candidates"]
        if len(candidates)>500:
            raise ValueError("L’agenda contient plus de 500 événements. Importez une période plus courte.")
        for c in candidates:
            native = d.planning_slot(c["slot_id"]) if c.get("slot_id") else None
            if native and self.service.pieces_creneau(native)["invoice"]:
                c.update(locked=True, action="locked", reason="Ce créneau est lié à une facture.")
            if native and native.get("solution_internal"):
                c["internal"] = True
        if not commit:
            return preview
        choices = payload.get("choices")
        if not isinstance(choices,dict):
            raise ValueError("Choisissez les événements à importer.")
        commercial, selections, internals = [], [], []
        for c in candidates:
            choice = choices.get(c["uid"]) or {}
            if not isinstance(choice,dict) or choice.get("include") is not True or c["action"] not in ("create","update"):
                continue
            if choice.get("internal") is True or c.get("internal"):
                internals.append(c)
            else:
                commercial.append(c)
                selections.append(choice)
        report = d.planning_apply_import(commercial,selections)
        for c in internals:
            native = d.planning_slot(c["slot_id"]) if c["slot_id"] else None
            if native and not native.get("solution_internal"):
                report["errors"].append(f"{c['summary']} : le type de réservation existant est conservé.")
                continue
            data = {**(native or {}), **{k:c[k] for k in ("date","start","end","status","alarm_enabled","alarm_type","alarm_value")},
                    "solution_internal":True,"to_invoice":False,"ical_uid":c["uid"],
                    "ical_calendar":preview["calendar_name"],"sync_source":"Agenda"}
            if not native:
                data.update(notes=c["description"], location=c["location"])
            if native and all(native.get(k)==data[k] for k in ("date","start","end","status","alarm_enabled","alarm_type","alarm_value","ical_uid")):
                report["unchanged"] += 1
                continue
            ok, msg, sid = d.save_planning_slot(data,native["id"] if native else None,force=True)
            if ok:
                d.planning_slot(sid).setdefault("solution_title",c["summary"])
                report["updated" if native else "created"] += 1
            else:
                report["errors"].append(msg)
        return report
