
"""Projections et actions de Gestion Plus pour les écrans Épure."""
import tva_saisie
from livre_comptable import ouvrir_livre
import base64
import csv
import io
import json
import math
import re
import tempfile
import unicodedata
from uuid import uuid4
from pathlib import Path

import expense_ocr
import familles
import model
import webapp
import wordcraft


class Gestion:
    def __init__(self, dossier):
        self.dossier = dossier

    @staticmethod
    def result(ok, message, **fields):
        if not ok:
            raise ValueError(message)
        return {"message": message, **fields}

    def reglement_fiche(self, key):
        d=self.dossier
        row=next((x for x in d.data.get("settlements",[]) if x.get("id")==key),None)
        if not row:
            raise FileNotFoundError("Règlement introuvable.")
        lock=""
        if any(key in r.get("settlement_ids",[]) for r in d.data.get("remittances",[])):
            lock="Ce règlement figure déjà dans une remise en banque. La remise doit être traitée avant toute correction."
        banks=[]
        revision_compta=0
        if hasattr(d,"store"):
            from compta_travail import ComptaTravail
            from compta_snapshot import journaux_existants
            from metier import Services
            work=ComptaTravail(d.store,d.key,Services(d))
            revision_compta, state=d.store.lire(d.key,"compta")
            if work.sources_livre(journaux_existants(state or {})).get(key) in ("validee","copie"):
                lock="Ce règlement est déjà repris dans un journal comptable. Il ne peut pas être modifié ici."
            banks=[{"compte":c["compte"],"libelle":c["libelle"]} for c in work.references_plan()["comptes"]
                   if c["actif"] and c["compte"].startswith("512")]
        return {"reglement":row,"verrou":lock,"comptes_banque":banks,"modes":webapp._settlement_modes(d),
                "revision":getattr(d,"revision",None),"revision_compta":revision_compta}

    def corriger_reglement(self, key, payload):
        from metier import texte
        d=self.dossier
        state=self.reglement_fiche(key)
        if state["verrou"]:
            raise ValueError(state["verrou"])
        if payload.get("revision")!=state["revision"] or payload.get("revision_compta")!=state["revision_compta"]:
            raise ValueError("Le dossier a changé depuis l’ouverture de la fiche. Rouvrez ce règlement.")
        row=state["reglement"]
        mode=texte(payload,"mode")
        if mode not in {*state["modes"],row.get("mode")}:
            raise ValueError("Sélectionnez un mode de règlement du dossier.")
        code=texte(payload,"treasury_account",required=False).upper()
        bank=texte(payload,"bank",required=False)
        if mode=="Virement":
            match=next((c for c in state["comptes_banque"] if c["compte"]==code),None)
            if not match:
                raise ValueError("Sélectionnez un compte bancaire 512 actif dans le plan comptable.")
            bank=bank or match["libelle"]
        elif code:
            raise ValueError("Le compte bancaire ne doit être indiqué ici que pour un virement.")
        ref=texte(payload,"reference",required=False)
        row.update(mode=mode,bank=bank,treasury_account=code,reference=ref)
        d.log("Règlement corrigé",f"{mode} ; compte {code or 'non renseigné'}",key)
        return {"id":key,"message":"Règlement corrigé. Son montant et les échéances affectées restent inchangés."}

    def lire(self, view, query):
        d = self.dossier
        key = query.get("id", "")
        if view == "calcul-echeance":
            params={k:query[k] for k in ("payment_term","payment_received_date","validity_days") if k in query}
            doc={"type":int(query.get("type") or 0),"date":query.get("date"),"partner_id":query.get("tiers")}
            result=d.commercial_dates(doc,params|{"due_date_mode":"auto"},creating=True)
            rule = result["payment_condition"]
            on_receipt = (rule["base"] == "receipt" if rule else "réception" in result["payment_term"].casefold())
            return {"date":result.get("due_date") or result.get("validity_date"),
                    "condition":result["payment_term"], "on_receipt":on_receipt}
        if view == "conditions-reglement":
            return {"conditions":webapp._payment_terms(d), "rules":d.configured_payment_terms(),
                    "kinds":list(model.COMMERCIAL_DUE_RULES.items()),
                    "defaults":{flow:d.commercial_payment_default(flow) for flow in ("sale","purchase")}}
        if view == "parcours":
            group = query.get("liste")
            if group in ("clients", "fournisseurs"):
                kind = "customer" if group == "clients" else "supplier"
                rows = sorted((p for p in d.partners if p.get("kind") == kind),
                              key=lambda p: (p.get("name") or "").lower())
            elif group == "catalogue":
                rows = sorted(d.items, key=lambda i: (i.get("caption") or "").lower())
            elif group in ("atelier", "achats", "depenses"):
                flow = "sale" if group == "atelier" else "purchase"
                types = {23, 24, 25, 26} if group == "depenses" else {
                    int(code) for code in query.get("types", "").split(",") if code.isdecimal()
                }
                rows = sorted((p for p in d.documents if p.get("flow") == flow
                               and (not types or int(p.get("type", 0) or 0) in types)),
                              key=lambda p: (p.get("date", ""), p.get("id", "")), reverse=True)
            else:
                raise ValueError("Liste de Gestion Plus inconnue.")
            return {"ids": [row["id"] for row in rows if row.get("id")]}
        if view == "reperes":
            return {
                "types": webapp._type_options(),
                "purchase_natures": list(model.PURCHASE_LINE_NATURES),
                "item_families": [[f["id"], f["name"]] for f in d.item_families],
                "partner_families": [[f["id"],f["name"],f.get("kind","customer")] for f in d.partner_families],
                "article_family_options": [[f["id"], f["name"], f.get("parent_id","")] for f in d.item_families if f.get("active",True)],
                "family_fields": {"article":familles.ARTICLE,"tiers":familles.TIERS},
                "guarantees": [f["caption"] for f in d.guarantee_types()],
            }
        if view == "pieces-jointes":
            pieces=[]
            for p in d.partners:
                for a in d.partner_attachments(p["id"]):
                    pieces.append({**{k:a.get(k) for k in ("id","name","size","added","note","doc_number")},
                                   "tiers":p["id"],"nom_tiers":p["name"],"portee":d.attachment_scope(a),
                                   "libelle_portee":d.attachment_scope_label(a)})
            return {"pieces":pieces,"portees":list(model.ATTACHMENT_SCOPES.items())}
        if view == "fiche-tiers":
            p = d.partner(key)
            if not p:
                raise FileNotFoundError("Tiers introuvable.")
            return {
                **webapp._partner_row(d,p), **{k:p.get(k) for k in familles.TIERS}, "epure_inherited":p.get("epure_inherited",[]), "contacts": model.partner_contacts(p,ensure_ids=False),
                "delivery_addresses": p.get("delivery_addresses",[]),
                "documents": [webapp._doc_summary(d,doc) for doc in reversed(d.documents)
                              if doc.get("partner_id")==key],
            }
        if view == "fiche-article":
            it = d.item(key)
            if not it:
                raise FileNotFoundError("Article introuvable.")
            return {**webapp._item_row(d,it), **{k:it.get(k) for k in (
                "family_id","subfamily_id","epure_inherited","epure_margin_price","supplier_id","account_sale","account_purchase","account_service",
                "account_purchase_service","components","suppliers","labor_mode","labor_hours","labor_rate","labor_forfait","charge_rate")}, **{k:it.get(k) for k in familles.ARTICLE}}
        if view == "fiche-piece":
            doc = d.doc(key)
            if not doc:
                raise FileNotFoundError("Pièce introuvable.")
            return {"children":[webapp._doc_summary(d,c) for c in d.document_children(key)],
                    "origin_id":doc.get("origin_id",""),"ocr":doc.get("ocr_warnings",[]), "deposits":[webapp._doc_summary(d,dep) for dep in d.documents
                        if dep.get("id") in (doc.get("deposit_ids") or [])],
                    "available_deposits":[webapp._doc_summary(d,dep) for dep in d.documents
                        if int(dep.get("type",0)) == (25 if doc.get("flow")=="purchase" else 10)
                        and dep.get("validation_state") and dep.get("partner_id")==doc.get("partner_id")
                        and dep["id"] not in (doc.get("deposit_ids") or [])]}
        if view == "controle-piece":
            return d.verify_document(key)
        if view == "stocks":
            stock = webapp.api_stock(d)
            stock["inventories"] = d.inventories
            return stock
        if view == "mouvements":
            ledger = d.stock_ledger(item_id=query.get("article"),date_from=query.get("du"),
                                    date_to=query.get("au"),direction=query.get("sens","all"),
                                    movement_type=query.get("type","all"))
            return {"rows":ledger,"totaux":d.stock_ledger_totals(ledger),
                    "types":model.MOVEMENT_TYPES}
        if view == "reapprovisionnement":
            return [{"id":i["id"],"caption":i.get("caption"),"stock":i.get("real_stock",0),
                     "threshold":i.get("reorder_level",0), "supplier":model.item_main_supplier_id(i),
                     "purchase_price":i.get("purchase_price",0)}
                    for i in d.replenishable_items()]
        if view == "equipements":
            return [{**e,"client":(d.partner(e.get("client_id")) or {}).get("name",""),
                     "coverage":d.equipment_coverage_label(e)}
                    for e in d.data.get("equipments",[])]
        if view == "equipement":
            e = d.equipment(key)
            if not e:
                raise FileNotFoundError("Équipement introuvable.")
            return {**e,"client":(d.partner(e.get("client_id")) or {}).get("name",""),
                    "coverage":d.equipment_coverage_label(e),
                    "interventions":[{k:s.get(k) for k in ("number","date","start","status","notes")}
                                     for s in d.equipment_interventions(key)]}
        if view == "apercu-heritage":
            return familles.diffusion(d,json.loads(query.get("selection","[]")),query.get("conserver")=="1")
        if view == "familles":
            def export(f,kind):
                local=f.get("epure_defaults")
                if local is None: local={} if f.get("parent_id") else familles.parameters(d,f,kind)
                return {**f,"parametres":local,"effectifs":familles.parameters(d,f,kind)}
            return {"articles":[export(f,"article") for f in d.item_families],
                    "tiers":[export(f,f.get("kind","customer")) for f in d.partner_families]}
        if view == "gammes":
            return [{**r,"variants":[[code,(d.item(code) or {}).get("caption",code)]
                                    for code in r.get("variant_ids",[])]} for r in d.ranges]
        if view == "journal":
            return list(d.data.get("events",[]))
        if view == "relances":
            return [{"id":r["commitment"]["id"],"client":r["partner"].get("name"),
                     "email":r["partner"].get("email"),"document":r["commitment"].get("doc_number"),
                     "due":r["commitment"].get("due_date"),"remaining":r["commitment"].get("remaining"),
                     "day_count":r["days"],"level":r["level"],"last":r["last_reminder_date"],
                     "mode":r["sending_mode_label"]} for r in d.reminder_candidates()]
        if view == "fiche-reglement":
            return self.reglement_fiche(key)
        if view == "reglements":
            drafts = []
            for doc in d.documents:
                if not d.doc_is_editable(doc) or not model.is_invoice(doc.get("type")):
                    continue
                row = webapp._doc_summary(d,doc)
                row["condition"] = model.payment_term_for_document(doc, d.partner(doc.get("partner_id")))
                row["due_date_mode"] = d.commercial_due_mode(doc)
                if model.is_credit(doc["type"]):
                    row["net_to_pay"] = -row["net_to_pay"]
                drafts.append(row)
            return {"reglements":d.data.get("settlements",[]), "remises":d.data.get("remittances",[]),
                    "drafts":sorted(drafts, key=lambda row: (not row["due_date"], row["due_date"]))}
        if view == "rapports":
            return {"kpis":d.kpis(),"clients":[[row["partner"].get("name"),row["value"]] for row in d.top_clients(20)],
                    "articles":[[row["item"].get("caption"),row["value"]] for row in d.top_items(20)]}
        if view == "courriers":
            return {"modeles":[[m["id"],m["name"]] for m in wordcraft.TEMPLATES],
                    "documents":[{k:f.get(k) for k in ("id","title","status","kind","updated")}
                                 for f in wordcraft.all_documents(d)]}
        if view == "courrier":
            document = wordcraft.get(d,key)
            if not document:
                raise FileNotFoundError("Document introuvable.")
            return {**{k:document.get(k) for k in ("id","title","status","kind","updated")},
                    "version":document.get("version",0),"statuses":list(wordcraft.STATUSES),
                    "paragraphs":[wordcraft.paragraph_text(p) for p in document.get("paragraphs",[])]}
        raise FileNotFoundError("Rubrique Gestion introuvable.")

    def apercu_clients(self, payload):
        result, error = webapp.api_import_partners_preview(self.dossier,payload)
        if error:
            raise ValueError(error)
        return result

    def modifier_conditions(self, view, payload):
        d = self.dossier
        setup = d.settings.setdefault("commercial_payment", {})
        conditions = webapp._payment_terms(d)
        if view == "defauts-reglement":
            defaults = {flow: payload.get(flow) for flow in ("sale", "purchase")}
            if any(value not in conditions for value in defaults.values()):
                raise ValueError("Choisissez une condition existante pour les ventes et les achats.")
            setup["defaults"] = defaults
            d.log("Conditions de règlement par défaut", f"Ventes · {defaults['sale']} / Achats · {defaults['purchase']}")
            return {"message":"Conditions par défaut enregistrées."}

        rules = setup.setdefault("rules", {})
        previous = payload.get("id")
        name = " ".join(str(payload.get("name") or "").split())
        if not name or len(name) > 80:
            raise ValueError("Renseignez un nom de condition de 1 à 80 caractères.")
        if previous and (previous not in rules or previous != name):
            raise ValueError("Le nom d’une condition enregistrée sert de référence aux pièces.")
        if not previous:
            equivalent = model.normalise_payment_term(name)
            if name.casefold() in {term.casefold() for term in conditions} or name.casefold() == equivalent.casefold():
                raise ValueError("Ce nom est déjà utilisé. Choisissez un autre nom pour cette condition.")
        kind, base = payload.get("kind"), payload.get("base")
        if kind not in model.COMMERCIAL_DUE_RULES or base not in ("issue", "receipt"):
            raise ValueError("Sélectionnez un calcul et une date de référence.")
        rule = {"kind":kind, "base":base}
        for field, needed, minimum, maximum, error in (
            ("days", kind in model.DUE_RULES_WITH_DAYS, 0, 3650, "Saisissez un délai entier entre 0 et 3 650 jours."),
            ("day", kind == "fixed_day", 1, 31, "Saisissez un jour du mois compris entre 1 et 31."),
        ):
            if needed:
                raw = str(payload.get(field) or ("0" if payload.get(field) == 0 else "")).strip()
                if not raw.isascii() or not raw.isdecimal() or len(raw)>4 or not minimum <= int(raw) <= maximum:
                    raise ValueError(error)
                rule[field] = int(raw)
        rules[name] = rule
        if previous:
            for doc in d.documents:
                if (doc.get("payment_term") == name and d.doc_is_editable(doc)
                        and not doc.get("transfer_sealed") and d.commercial_due_mode(doc) != "manual"):
                    origin = doc.get("payment_term_origin", "tiers")
                    doc.update(d.commercial_dates(doc, {"payment_term":name, "due_date_mode":"auto"}))
                    doc["payment_term_origin"] = origin
        d.log("Condition de règlement enregistrée",name)
        return {"message":"Condition de règlement enregistrée."}

    def homonymes_creation(self, payload):
        """Proposer la fiche existante sans écrire ni interdire les vrais homonymes."""
        if payload.get("partner_id") or payload.get("kind") not in ("customer","supplier"):
            return []
        code=str(payload.get("id","")).strip().upper()
        if not code or self.dossier.partner(code):
            # La création avec code déjà pris reste interdite dans modifier().
            return []
        def normalise_nom(value):
            text=unicodedata.normalize("NFKD",str(value or "").casefold())
            return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())
        nom=normalise_nom(payload.get("name"))
        if not nom:
            return []
        semblables=[{"id":p["id"],"name":p["name"]} for p in self.dossier.partners
                    if p.get("kind")==payload["kind"] and normalise_nom(p.get("name"))==nom]
        if payload.get("confirmer_homonymes")==[p["id"] for p in semblables]:
            return []
        return semblables

    def modifier(self, view, payload):
        d = self.dossier
        key = payload.get("id")
        if view in ("enregistrer-condition", "defauts-reglement"):
            return self.modifier_conditions(view, payload)
        if view == "joindre":
            p=d.partner(payload.get("tiers"))
            if not p:
                raise ValueError("Choisissez une fiche tiers.")
            name=str(payload.get("nom","")).strip()
            if (not name or name in (".","..") or len(name)>180 or Path(name).name!=name
                    or any(ord(c)<32 or c==chr(92) for c in name)):
                raise ValueError("Nom de fichier invalide.")
            try:
                content=base64.b64decode(payload.get("contenu",""),validate=True)
            except (ValueError,TypeError):
                raise ValueError("Le fichier transmis est illisible.") from None
            if not 0<len(content)<=10*1024*1024:
                raise ValueError("Le fichier doit peser au plus 10 Mo.")
            root=Path(d.attachments_root()).resolve()
            folder=Path(d.partner_attachments_folder(p["id"])).resolve()
            if not folder.is_relative_to(root):
                raise ValueError("Le dossier des pièces jointes est indisponible.")
            with tempfile.TemporaryDirectory() as temp:
                path=Path(temp)/name
                path.write_bytes(content)
                result=d.attach_partner_files(p["id"],[path],note=str(payload.get("note","")),
                                              scope=payload.get("portee"))
            return self.result(bool(result),"Fichier ajouté." if result else "Impossible d’ajouter le fichier.")
        if view == "portee-piece":
            return self.result(*d.set_attachment_scope(payload.get("tiers"),key,payload.get("portee")))
        if view == "entreprise":
            result, error = webapp.api_save_company(d,payload)
            if error:
                raise ValueError(error)
            return result
        if view == "importer-clients":
            result, error = webapp.api_import_partners_apply(d,payload)
            if error:
                raise ValueError(error)
            return result
        if view == "archive-tiers":
            return self.result(*d.archive_partner(key,payload.get("archived") is True))
        if view == "contact":
            p = d.partner(key)
            if not p:
                raise FileNotFoundError("Tiers introuvable.")
            contacts=model.partner_contacts(p,ensure_ids=False)
            values={k:str(payload["fields"].get(k,"")).strip() for k in ("name","function","phone","mobile","email")}
            if not values["name"]:
                raise ValueError("Le nom du contact est obligatoire.")
            index=payload.get("index")
            if index is None:
                contacts.append({**values,"id":"CT-"+uuid4().hex[:12]})
            elif isinstance(index,int) and 0<=index<len(contacts) and contacts[index].get("id")==payload.get("contact_id"):
                contacts[index].update(values)
            else:
                raise ValueError("Ce contact a changé. Rechargez la fiche.")
            p["contacts"]=contacts
            d.log("Contact enregistré",values["name"],key)
            return {"message":"Contact enregistré."}
        if view == "article-lie":
            p = d.partner(key)
            if not p or p.get("kind")!="customer":
                raise ValueError("Sélectionnez un client.")
            fields=payload.get("fields") or {}
            previous=payload.get("previous")
            links=[i for i in d.partner_linked_items(key) if i["item_id"]!=previous]
            if not payload.get("remove"):
                links.append({k:fields.get(k) for k in ("item_id","reference","price","discount")})
            clean, error = d.validated_linked_items(links)
            if error:
                raise ValueError(error)
            p["linked_items"]=clean
            d.log("Articles liés modifiés",p["name"],key)
            return {"message":"Liaisons mises à jour."}
        if view == "tiers":
            current=d.partner(payload.get("partner_id")) if payload.get("partner_id") else None
            if payload.get("partner_id") and not current: raise FileNotFoundError("Tiers introuvable.")
            kind=payload.get("kind")
            if kind not in ("customer","supplier"): raise ValueError("Type de tiers inconnu.")
            if not current:
                code=str(payload.get("id","")).strip().upper()
                collision=d.partner(code)
                if collision:
                    raise ValueError(f"Le code {code} est déjà utilisé par « {collision['name']} ». "
                                     "Ouvrez cette fiche pour la modifier ou choisissez un autre code.")
            family=d.partner_family(payload.get("family_id")) if payload.get("family_id") else None
            if payload.get("family_id") and (not family or family.get("kind")!=kind):
                raise ValueError("Cette famille ne correspond pas au type de tiers.")
            allowed={"id","partner_id","name","kind","legal_form","civility","contact","email","phone","mobile","address1",
                     "address2","zip","city","country","siret","vat_number","active_state","allowed_amount","subsidiary",
                     "is_prospect","is_private_individual","notes","family_id"} | familles.TIERS.keys()
            values={k:v for k,v in payload.items() if k in allowed}
            values.update(familles.normalize({k:values[k] for k in familles.TIERS if k in values},familles.TIERS))
            values.update(familles.configure(d,current,values|{"epure_inherited":payload.get("epure_inherited",[])},kind))
            values["family"]=family["name"] if family else ""
            values["skip_family_apply"]=True
            familles.effective(d,values,kind,family)
            result,error=webapp.api_save_partner(d,values)
            if error: raise ValueError(error)
            d.partner(result["id"]).pop("skip_family_apply",None)
            return result
        if view == "article":
            current=d.item(payload.get("item_id")) if payload.get("item_id") else None
            if payload.get("item_id") and not current:
                raise FileNotFoundError("Article introuvable.")
            if not current and d.item(str(payload.get("id","")).strip().upper()):
                raise ValueError("Ce code article existe déjà.")
            allowed = {"id","item_id","caption","type","usage","family","unit","barcode","purchase_price","sale_price_ht",
                       "vat_rate","manage_stock","allow_negative","storehouse","location","min_stock","reorder_level",
                       "account_sale","account_purchase","account_service","account_purchase_service","ecotax","description",
                       "vat_accounts_by_rate"}
            values = {k:v for k,v in payload.items() if k in allowed}
            if "vat_accounts_by_rate" in values:
                modifications=values["vat_accounts_by_rate"]
                old=(current or {}).get("vat_accounts_by_rate") or {}
                profils={k:dict(v) for k,v in old.items()}
                if not isinstance(modifications,dict) or set(modifications)-{"550","1000","2000"}:
                    raise ValueError("Taux acceptés pour l’imputation par article : 5,50 %, 10 % et 20 %.")
                livre=None
                for taux,sens in modifications.items():
                    if not isinstance(sens,dict) or set(sens)-{"sale","purchase"}:
                        raise ValueError("Sens du compte TVA d’article invalide.")
                    for flow,mapping in sens.items():
                        if values.get("usage",(current or {}).get("usage","both")) not in (flow,"both"):
                            raise ValueError("Cette imputation ne correspond pas au sens d’utilisation de l’article.")
                        choix=profils.setdefault(taux,{})
                        if mapping is None:
                            choix.pop(flow,None)
                            continue
                        if not isinstance(mapping,dict) or set(mapping)!={"base","tva"}:
                            raise ValueError("Sélectionnez le compte HT et le compte de TVA du taux.")
                        if mapping==choix.get(flow):
                            continue
                        if not hasattr(d,"store"):
                            raise ValueError("Initialisez le plan comptable pour choisir les comptes d’un article.")
                        if livre is None:
                            _,state=d.store.lire(d.key,"compta")
                            livre=ouvrir_livre(dict((state or {}).get("dossiers",[])),"epure-"+d.key)
                        classe="7" if flow=="sale" else "6"
                        base,dest=mapping["base"],mapping["tva"]
                        comptes=livre.table("comptes")
                        if (not isinstance(base,str) or not re.fullmatch(classe+r"[0-9]{2,14}",base)
                                or len(comptes.get(base,[]))<7 or comptes[base][6]!="1"):
                            raise ValueError(f"Sélectionnez un compte HT actif de classe {classe}.")
                        if not isinstance(dest,str):
                            raise ValueError("Compte de TVA invalide.")
                        tva_saisie.verifier_compte_tva(livre,classe,dest)
                        choix[flow]={"base":base,"tva":dest}
                values["vat_accounts_by_rate"]={k:v for k,v in profils.items() if v}
            values.update(familles.normalize({k:payload[k] for k in familles.ARTICLE if k in payload},familles.ARTICLE))
            for k in familles.ARTICLE:
                if k in values and values[k]=="": values.pop(k)
            if "family_choice" in payload:
                requested=d.item_family(payload.get("family_choice"))
                if not requested: raise ValueError("Famille d’article introuvable.")
                parent=d.item_family(requested.get("parent_id")) if requested.get("parent_id") else None
                values.update(family=(parent or requested)["name"],subfamily=requested["name"] if parent else "")
            merged={**(current or {}),**values}
            if "epure_inherited" in payload:
                merged.update(familles.configure(d,current,values|{"epure_inherited":payload["epure_inherited"]},"article"))
                merged["epure_margin_price"]=bool(payload.get("epure_margin_price"))
                merged["skip_family_apply"]=True
                familles.effective(d,merged,"article",familles.item_family(d,merged))
            result, error = webapp.api_save_item(d,merged)
            if not error: d.item(result["id"]).pop("skip_family_apply",None)
            if error:
                raise ValueError(error)
            return result
        if view == "fournisseur-article":
            item=d.item(key)
            supplier=d.partner(payload.get("supplier_id"))
            if not item or not supplier or supplier.get("kind")!="supplier":
                raise ValueError("Choisissez un article et un fournisseur.")
            rows=item.setdefault("suppliers",[])
            link=next((x for x in rows if x.get("supplier_id")==supplier["id"]),None)
            if payload.get("remove"):
                if link is not None:
                    rows.remove(link)
            else:
                if link is None:
                    link={"supplier_id":supplier["id"]}
                    rows.append(link)
                if payload.get("main"):
                    for row in rows:
                        row["main"]=False
                link.update(reference=str(payload.get("reference") or ""),price=model.parse_number(payload.get("price")),
                            main=bool(payload.get("main")))
            d.log("Tarif fournisseur modifié",supplier["name"],key)
            return {"message":"Fournisseur de l’article mis à jour."}
        if view == "composant":
            item=d.item(key)
            component=d.item(payload.get("item_id"))
            if not item or not component or not model.item_is_assembly(item):
                raise ValueError("Choisissez un composant d’un article de fabrication.")
            if model.item_is_assembly(component) or component["id"]==key:
                raise ValueError("Choisissez un article de base comme composant.")
            components=model.normalise_components(item.get("components"))
            components=[c for c in components if c["item_id"]!=component["id"]]
            if not payload.get("remove"):
                if model.parse_number(payload.get("qty"))<=0:
                    raise ValueError("Renseignez une quantité supérieure à zéro.")
                components.extend(model.normalise_components([payload]))
            ok,msg,_=d.save_item({**item,"components":components},key)
            return self.result(ok,msg)
        if view == "gamme":
            raw=payload.get("options") or []
            if not isinstance(raw,list):
                raise ValueError("Vérifiez les axes de la gamme.")
            options=d._normalise_range_options(raw)
            if math.prod(len(row["values"]) for row in options)>500:
                raise ValueError("La gamme dépasse 500 combinaisons.")
            ok,msg,ref=d.save_range({**payload,"options":options},key)
            return self.result(ok,msg,id=ref)
        if view == "supprimer-gamme":
            return self.result(*d.delete_range(key,delete_variants=False))
        if view == "relance":
            selected=next((r for r in d.reminder_candidates() if r["commitment"]["id"]==key),None)
            if not selected:
                raise ValueError("Cette échéance n’est plus à relancer. Actualisez la liste.")
            doc=wordcraft.create_reminder(d,selected,level=selected["level"])
            commitment=selected["commitment"]
            commitment["last_reminder_level"]=selected["level"]
            commitment["last_reminder_date"]=model.today().isoformat()
            commitment["reminder_count"]=int(model.parse_number(commitment.get("reminder_count")))+1
            d.log("Relance générée",doc["title"],key)
            return {"message":"Courrier de relance généré et journalisé.","id":doc["id"]}
        if view == "acompte":
            parent=d.doc(key)
            if not parent or parent.get("validation_state") or parent["type"] not in (1,2,3,4,7,21,23):
                raise ValueError("Ouvrez un devis, une commande ou une facture en brouillon.")
            ref,msg=d.create_deposit_invoice(key,percent=payload.get("percent"),amount=payload.get("amount"),
                base=payload.get("base","TTC"),vat_rate=payload.get("vat_rate"),due_days=payload.get("due_days"),
                label=str(payload.get("label","")),attach=True,validate=False)
            return self.result(bool(ref),msg,id=ref)
        if view == "affecter-acompte":
            inv=d.doc(key)
            dep=d.doc(payload.get("deposit_id"))
            if (not inv or not dep or inv.get("validation_state") or inv.get("sealed") or inv.get("transfer_sealed")
                    or inv["type"] not in (2,7,23) or inv.get("flow")!=dep.get("flow")):
                raise ValueError("Sélectionnez un acompte du même circuit et une facture modifiable.")
            return self.result(*d.add_deposit_to_invoice(key,dep["id"]))
        if view == "equipement":
            allowed = {"client_id","name","serial","category","site","contract","contract_start","contract_end",
                       "warranty_end","guarantee_type","extension_guarantee_type","notes","active"}
            allowed.update(f"{w}_{edge}" for w,_ in model.GUARANTEE_COVERAGES for edge in ("start","end"))
            values = {k:v for k,v in payload.items() if k in allowed}
            if key and not d.equipment(key):
                raise FileNotFoundError("Équipement introuvable.")
            ok,message,equipment = d.save_equipment(values,key)
            return self.result(ok,message,id=equipment)
        if view == "retirer-equipement":
            return self.result(*d.delete_equipment(key))
        if view == "supprimer-piece":
            return self.result(*d.delete_document(key))
        if view == "reapprovisionner-piece":
            ids,message = d.create_replenishment_for_order(key)
            return self.result(bool(ids),message,ids=ids)
        if view == "reapprovisionner":
            rows = payload.get("lines") or []
            if not isinstance(rows,list) or not rows:
                raise ValueError("Sélectionnez des lignes à commander.")
            supplier = d.partner(payload.get("supplier"))
            if not supplier or supplier.get("kind")!="supplier" or supplier.get("archived"):
                raise ValueError("Sélectionnez un fournisseur disponible.")
            eligible = {i["id"]:i for i in d.replenishable_items()}
            doc_id = d.new_document(21,supplier["id"],save=False)
            doc = d.doc(doc_id)
            doc["reference"] = "Réappro. stock"
            for row in rows:
                quantity = model.parse_number(row["qty"])
                item = eligible.get(row["id"])
                if not item or quantity<=0:
                    raise ValueError("Vérifiez les articles sous le seuil et les quantités.")
                if not d.add_line_to_doc(doc_id,item["id"],qty=quantity,pu=item.get("purchase_price"),save=False):
                    raise ValueError("Impossible d’ajouter cet article à la commande.")
            d.recalc(doc)
            return {"message":"Commande fournisseur créée en brouillon.","id":doc_id}
        if view == "ajuster-stock":
            article = d.item(key)
            if not article or not article.get("manage_stock") or article.get("archived"):
                raise ValueError("Sélectionnez un article géré en stock.")
            return self.result(*d.adjust_stock(key,payload.get("qty"),payload.get("cost"),
                                               str(payload.get("reason") or "Ajustement manuel"),
                                               payload.get("stock_charge_amount",0)))
        if view == "appliquer-heritage":
            return familles.diffusion(d,payload.get("selection"),payload.get("conserver") is True,
                confirm=payload.get("confirm"),jeton=payload.get("jeton"),appliquer=True)
        if view == "famille":
            return familles.change(d,payload.get("kind"),payload)
        if view == "retirer-famille":
            kind=payload.get("kind")
            if kind not in ("article","customer","supplier"):
                raise ValueError("Type de famille inconnu.")
            operation=d.delete_item_family if kind=="article" else d.delete_partner_family
            return self.result(*operation(key))
        if view == "brouillon-facture":
            values = {**payload,"type":23}
            detail,error = webapp.api_create_document(d,values)
            if error:
                raise ValueError(error)
            doc=d.doc(detail["document"]["id"])
            ocr=payload.get("ocr") or {}
            warnings=[str(line) for line in (ocr.get("warnings") or [])][:10]
            if ocr.get("amount_ht") is not None:
                received=model.parse_number(ocr["amount_ht"])
                calculated=model.parse_number(detail["totals"]["amount_ht"])
                if abs(received-calculated)>max(.05,abs(received)*.005):
                    warnings.append("Le total HT du brouillon diffère du montant lu. Vérifiez les lignes, la TVA et les frais.")
            doc.update(ocr_status="À traiter",ocr_invoice_number=str(ocr.get("invoice_number","")),
                       ocr_kind=str(ocr.get("kind","")),ocr_confidence=model.parse_number(ocr.get("confidence")),
                       ocr_warnings=warnings or ["Vérifiez les lignes et les taux de TVA avant de valider la pièce."])
            return {"data":detail,"message":"Brouillon d’achat créé."}
        if view == "corriger-reglement":
            return self.corriger_reglement(key,payload)
        if view == "reglement":
            ids = payload.get("commitment_ids") or []
            if not isinstance(ids,list) or not ids or any(not isinstance(i,str) for i in ids):
                raise ValueError("Sélectionnez des échéances ouvertes.")
            chosen = [c for c in d.open_commitments() if c["id"] in ids]
            if len(chosen)!=len(set(ids)) or len({(c.get("kind"),c.get("partner_id")) for c in chosen})!=1:
                raise ValueError("Vérifiez les échéances ouvertes de ce tiers.")
            return self.result(*d.record_payment(ids,payload.get("amount"),
                mode=str(payload.get("mode") or "Virement"),date=model.parse_date(payload.get("date"),model.today()),
                bank=str(payload.get("bank","")),reference=str(payload.get("reference","")),
                remittance_mode=str(payload.get("remittance_mode","")),due_date=model.parse_date(payload.get("due_date"))))
        if view == "remise":
            ids = payload.get("ids") or []
            used = {sid for rem in d.data.get("remittances",[]) for sid in rem.get("settlement_ids",[])}
            if any(sid in used for sid in ids):
                raise ValueError("Un règlement sélectionné figure déjà dans une remise.")
            record,message = d.create_remittance(ids,payload.get("bank",""),payload.get("reference",""))
            return self.result(bool(record),message)
        if view == "courrier":
            template = payload.get("template")
            if template not in wordcraft.TEMPLATE_BY_ID:
                raise ValueError("Choisissez un modèle de document.")
            client = d.partner(payload.get("partner"))
            if payload.get("partner") and not client:
                raise ValueError("Tiers introuvable.")
            doc = wordcraft.create_from_template(d,template,partner_id=payload.get("partner",""),
                                                 no_partner=not client,title=payload.get("title",""))
            return {"message":"Document créé.","id":doc["id"]}
        if view == "modifier-courrier":
            document = wordcraft.get(d,key)
            name = str(payload.get("title","")).strip()
            if not document or not name:
                raise ValueError("Choisissez un document et un titre.")
            if payload.get("version")!=document.get("version",0):
                raise ValueError("Le document a changé. Rechargez-le avant de le modifier.")
            paragraphs=document.get("paragraphs",[])
            edits=payload.get("paragraphs")
            if not isinstance(edits,list) or len(edits)!=len(paragraphs):
                raise ValueError("Vérifiez les paragraphes du document.")
            for para,text in zip(paragraphs,edits):
                if not isinstance(text,str):
                    raise ValueError("Texte de paragraphe invalide.")
                if text!=wordcraft.paragraph_text(para) and para.get("runs"):
                    para["runs"]=[{**para["runs"][0],"text":text}]
            wordcraft.save_document(d,key,title=name,paragraphs=paragraphs,status=payload.get("status"))
            return {"message":"Document enregistré."}
        raise FileNotFoundError("Action Gestion introuvable.")

    @staticmethod
    def lire_facture(payload):
        extension = str(payload.get("format","")).lower()
        if extension not in (".pdf",".xml",".jpg",".jpeg",".png",".tif",".tiff"):
            raise ValueError("Utilisez une facture PDF, Factur-X, XML ou une image.")
        try:
            content=base64.b64decode(payload.get("content",""),validate=True)
        except (ValueError,TypeError):
            raise ValueError("Le fichier de facture est illisible.") from None
        if not 0<len(content)<=10*1024*1024:
            raise ValueError("La facture doit peser au plus 10 Mo.")
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/("facture"+extension)
            path.write_bytes(content)
            preview=expense_ocr.extract(path)
        # Le chemin temporaire n'a pas d'utilité dans la prévisualisation.
        preview.pop("source",None)
        return preview

    def exporter(self, view, query):
        d = self.dossier
        if view == "piece-jointe":
            p=d.partner(query.get("tiers"))
            a=next((x for x in d.partner_attachments(p["id"]) if x.get("id")==query.get("id")),None) if p else None
            if not a:
                raise FileNotFoundError("Pièce jointe introuvable.")
            ref=d.partner_attachment_path(p["id"],a)
            path=Path(ref).resolve() if ref else None
            root=Path(d.attachments_root()).resolve()
            if not path or not path.is_relative_to(root) or not path.is_file():
                raise FileNotFoundError("Le fichier de cette pièce jointe est absent.")
            return path.read_bytes(),"application/octet-stream",a.get("name") or "piece-jointe"
        if view == "courrier":
            doc = wordcraft.get(d,query.get("id"))
            if not doc:
                raise FileNotFoundError("Document introuvable.")
            with tempfile.TemporaryDirectory() as temp:
                path=Path(temp)/"Document.docx"
                wordcraft.export_docx(doc,d,path)
                return path.read_bytes(),"application/vnd.openxmlformats-officedocument.wordprocessingml.document","Document.docx"
        if view == "mouvements":
            rows=self.lire(view,query)["rows"]
            stream=io.StringIO()
            writer=csv.writer(stream,delimiter=";")
            writer.writerow(("Date","Pièce","Article","Dépôt","Type","Quantité","Solde après","Coût unitaire"))
            for r in rows:
                writer.writerow((r["date"],r["document"],r["item_code"],r["storehouse"],r["movement_type_label"],
                                 r["qty"],r["stock_after"],r["unit_cost"]))
            return stream.getvalue().encode("utf-8-sig"),"text/csv; charset=utf-8","Mouvements-de-stock.csv"
        raise FileNotFoundError("Export introuvable.")

