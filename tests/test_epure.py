import base64
import io
import zipfile
import concurrent.futures
import json
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import solution_plus as app
import doc_design
import webapp
from metier import Services
from gestion import Gestion
from planif import Agenda, lire_agenda_ecofac
from comptabilite import propositions
from compta_snapshot import snapshot, journaux_existants
from compta_travail import ComptaTravail
from base_commune import BaseCommune, Conflit


class EpureTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        env = patch.dict(os.environ, {"GESTION_PLUS_DATA": str(self.root / "gestion")})
        env.start()
        self.addCleanup(env.stop)
        self.d = app.Dossier.create_blank(str(self.root / "dossier.json"), company={"name":"Test Épure"})
        self.s = Services(self.d)
        self.client = {"id":"C1","name":"Client fictif","kind":"customer"}
        self.fournisseur = {"id":"F1","name":"Fournisseur fictif","kind":"supplier"}
        self.d.partners.extend((self.client,self.fournisseur))
        self.d.items.append({"id":"SV","type":1,"caption":"Forfait", "vat_rate":0,
                             "account_service":"706000","account_purchase_service":"604000"})
        self.date = self.d.settings["exercise_start"]
        self.end = self.d.settings["exercise_end"]
        self.key = uuid4().hex

    def piece(self, kind, partner, amount, label):
        doc_id = self.d.new_document(kind, partner, date=self.date, save=False)
        doc = self.d.doc(doc_id)
        self.d.add_line_to_doc(doc_id, "SV", pu=amount, qty=1, vat=0, save=False)
        doc.update({"validation_state":1,"number":label})
        self.d.recalc(doc)
        return doc_id

    def test_gestion_catalogue_et_acompte(self):
        gestion = Gestion(self.d)
        with self.s.transaction():
            gestion.modifier("article",{"id":"M1","caption":"Matière","type":0,"purchase_price":8,
                                        "sale_price_ht":12,"vat_rate":20,"manage_stock":True})
            gestion.modifier("fournisseur-article",{"id":"M1","supplier_id":"F1","price":8,"main":True})
            gamme=gestion.modifier("gamme",{"name":"Coloris","base_item_id":"M1",
                                          "options":[{"name":"Couleur","values":["Vert","Sable"]}]})
            commande=self.d.new_document(4,"C1",date=self.date,save=False)
            self.d.add_line_to_doc(commande,"M1",qty=1,pu=100,vat=20,save=False)
            acompte=gestion.modifier("acompte",{"id":commande,"percent":30,"base":"TTC","vat_rate":20})["id"]
        self.assertEqual(len(gestion.lire("gammes",{})[0]["variants"]),2)
        self.assertEqual(gestion.lire("fiche-article",{"id":"M1"})["suppliers"][0]["supplier_id"],"F1")
        self.assertEqual(self.d.doc(acompte)["type"],10)
        self.assertEqual(self.d.doc(acompte)["totals"]["amount_ttc"],36)
        self.assertEqual(gestion.lire("fiche-piece",{"id":commande})["deposits"][0]["id"],acompte)

    def test_gestion_equipement_et_word(self):
        gestion = Gestion(self.d)
        with self.s.transaction():
            equip=gestion.modifier("equipement",{"client_id":"C1","name":"Presse","active":True})["id"]
            gestion.modifier("contact",{"id":"C1","fields":{"name":"Contact fictif","email":"a@example.test"}})
            courrier=gestion.modifier("courrier",{"template":"lettre","partner":"C1","title":"Lettre fictive"})["id"]
        self.assertEqual(gestion.lire("equipement",{"id":equip})["client"],self.client["name"])
        self.assertEqual(gestion.lire("fiche-tiers",{"id":"C1"})["contacts"][0]["name"],"Contact fictif")
        lettre=gestion.lire("courrier",{"id":courrier})
        with self.s.transaction():
            gestion.modifier("modifier-courrier",{"id":courrier,"title":"Lettre mise à jour","version":lettre["version"],
                                                  "paragraphs":lettre["paragraphs"]})
        with zipfile.ZipFile(io.BytesIO(gestion.exporter("courrier",{"id":courrier})[0])) as archive:
            self.assertIn("word/document.xml",archive.namelist())

    def test_suivi_et_brouillard(self):
        p = self.s.project({"id":self.key,"nom":"Création d’un atelier"})
        self.assertEqual(self.s.project({"id":self.key,"nom":"Encore"}),p)
        self.assertEqual(len(self.d.analytical_sections),1)
        for t, partner, amount, name in [(2,"C1",1000,"FA1"),(23,"F1",350,"FF1"),
                                        (9,"C1",100,"AV1"),(10,"C1",200,"FD1"),(25,"F1",50,"FFD1")]:
            doc = self.piece(t,partner,amount,name)
            self.d.assign_analytical_section(doc,p["section"])
        report = self.s.bilan()
        totals = report["projets"][0]
        self.assertEqual((totals["produits"],totals["charges"],totals["marge"]),(90000,35000,55000))
        self.assertEqual(len(totals["lignes"]),3)
        drafts = propositions(self.d,self.date,self.end)
        self.assertEqual(len(drafts),5)
        for row in drafts:
            self.assertFalse(row["blocage"],row)
            self.assertEqual(sum(l["debit"]-l["credit"] for l in row["lignes"]),0)
        self.assertTrue(any(l["compte"]=="419100" for e in drafts for l in e["lignes"]))
        self.assertTrue(any(l["compte"]=="409100" for e in drafts for l in e["lignes"]))
        files = snapshot(self.key,self.d,report,drafts)["dossiers"]
        self.assertEqual(len(files),2)
        books = journaux_existants({"dossiers":files})
        self.assertEqual(len(books),1)
        self.assertEqual(len(books[0]["ecritures"]),len(drafts))
        for entry in books[0]["ecritures"]:
            self.assertTrue(entry["lignes"])
            self.assertEqual(sum(l["debit"]-l["credit"] for l in entry["lignes"]),0)
        binary = base64.b64decode(files[1][1]).decode()
        self.assertIn(f"{p['code']}\tCréation d’un atelier",binary)
        self.assertIn(f"SOLUTION-PROJETS={p['code']}=35000",binary)
        self.assertNotIn("\tvalidee\t",binary)

    def test_brouillard_partage_et_copie_compta(self):
        source = self.piece(2,"C1",50,"FA-TEST")
        saisie = {"revision":0,"id":uuid4().hex,"journal":"OD","date":self.date,"libelle":"Test",
                  "lignes":[{"compte":"512000","debit":"50"},{"compte":"706000","credit":"50"}]}
        store = BaseCommune(self.root / "compta.sqlite3")
        store.nouveau(self.key,self.d.data)
        first = ComptaTravail(store,self.key,self.s)
        other = ComptaTravail(store,self.key,self.s)
        first.change("enregistrer",saisie)
        with self.assertRaises(Conflit):
            other.change("enregistrer",{**saisie,"id":uuid4().hex})
        work = ComptaTravail(store,self.key,self.s)
        work.change("reprendre",{"revision":1,"sources":[source]})
        work = ComptaTravail(store,self.key,self.s)
        self.assertEqual(len(work.workspace()["ecritures"]),2)
        self.assertFalse(work.workspace()["propositions"])
        self.assertIn(b"50.00",work.export_drafts())
        with self.assertRaisesRegex(ValueError,"figure déjà"):
            work.change("reprendre",{"revision":2,"sources":[source]})
        work.change("supprimer",{"revision":2,"id":"gestion:"+source})

        report = self.s.bilan()
        backup = snapshot(self.key,self.d,report,propositions(self.d,self.date,self.end))
        db_file = next(pair for pair in backup["dossiers"] if pair[0].endswith("/dossier.db"))
        raw = base64.b64decode(db_file[1]).decode("utf-8")
        raw = raw.replace("\tbrouillon\tGestion Plus\t","\tvalidee\tgestion_plus\t")
        raw = raw.replace("\n"+source+"\t","\necriture-native\t").replace("\t"+source+"\t1\t","\tecriture-native\t1\t").replace("\t"+source+"\t2\t","\tecriture-native\t2\t")
        db_file[1] = base64.b64encode(raw.encode()).decode("ascii")
        work = ComptaTravail(store,self.key,self.s)
        work.ajouter_copie(backup)
        with self.assertRaisesRegex(ValueError,"existe déjà"):
            work.ajouter_copie(backup)
        self.assertFalse(work.workspace()["propositions"])
        balance = work.lire_etat("balance-comptable",{})["rows"]
        self.assertEqual(sum(r["debit"] for r in balance),5000)
        self.assertEqual(sum(r["credit"] for r in balance),5000)
        self.assertEqual(len(work.lire_etat("plan-comptable",{})["rows"]),2)

    def test_pdf_epure_et_detail_des_lignes(self):
        self.d.company.update({"name":"Atelier de formation","legal_form":"SARL","capital":"5 000 €"})
        self.client.update({"civility":"Madame","name":"Madame Martin"})
        piece, error = webapp.api_create_document(self.d,{"type":2,"partner_id":"C1","date":self.date,
            "lines":[{"item_id":"SV","qty":1,"pu_ht":50,"description":"Support remis en atelier."}]})
        self.assertIsNone(error)
        doc = self.d.doc(piece["document"]["id"])
        doc["number"] = "FA-TÉMOIN"
        line = doc["lines"][0]
        line.update({"planning_dates":["01/09/26 08:30–12:15","07/09/26"],"planning_slot_ids":["slot-témoin"]})
        for count in (4,7,1,1):
            extra = self.d.add_line_to_doc(doc["id"], "SV", pu=30, save=False)
            extra["planning_dates"] = [f"{i+1:02d}/09/26 13:15–17:00" for i in range(count)]
        amount = self.d.recalc(doc)["net_to_pay"]
        details, error = webapp.api_update_line(self.d,doc["id"],line["id"],{
            "planning_date":{"index":0,"previous":"01/09/26 08:30–12:15","value":"02/09/26 08:30–12:15"}})
        self.assertIsNone(error)
        self.assertEqual(details["lines"][0]["planning_dates"],["02/09/26 08:30–12:15","07/09/26"])
        self.assertEqual(line["planning_slot_ids"],["slot-témoin"])
        self.assertEqual(doc["totals"]["net_to_pay"],amount)
        pages = doc_design.build_document_pages(self.d,doc,epure=True)
        self.assertEqual(len(pages),1)
        operations = [op for op in pages[0].ops if op["op"]=="text"]
        self.assertIn("Madame Martin",[op["text"] for op in operations])
        self.assertIn("SARL Atelier de formation",[op["text"] for op in operations])
        self.assertTrue(any("SARL · Capital social" in op["text"] and op["y"]>=doc_design.FOOTER_TOP
                            for op in operations))
        self.assertIn("Support remis en atelier.",[op["text"] for op in operations])
        self.assertIn("· 02/09/26 08:30–12:15",[op["text"] for op in operations])
        self.assertEqual(sum(op["text"]=="Net à payer" for op in operations),1)

        description = "\n".join(f"Commentaire numéroté {i:03d}." for i in range(175))
        _, error = webapp.api_update_line(self.d,doc["id"],line["id"],{"description":description})
        self.assertIsNone(error)
        pages = doc_design.build_document_pages(self.d,doc,epure=True)
        self.assertGreater(len(pages),2)
        text = [op["text"] for page in pages for op in page.ops if op["op"]=="text"]
        for part in description.splitlines():
            self.assertEqual(text.count(part),1)
        self.assertEqual(text.count("Net à payer"),1)
        doc["validation_state"] = 1
        _, error = webapp.api_update_line(self.d,doc["id"],line["id"],{"description":"Tentative"})
        self.assertIn("brouillon",error)
        self.assertEqual(line["description"],description)

    def test_plan_comptable_et_validation_irreversible(self):
        store=BaseCommune(self.root / "plan.sqlite3")
        store.nouveau(self.key,self.d.data)
        work=ComptaTravail(store,self.key,self.s)
        book=work.modifier_plan("initialiser-plan",{"revision":0,"modele":"simplifie"})["dossier"]
        work.modifier_plan("enregistrer-compte",{"revision":1,"dossier":book,"actuel":"706000",
            "libelle":"Formation professionnelle","tva_mode":"sans-tva","actif":True,"analytique":True})
        work.modifier_plan("appliquer-modele",{"revision":2,"dossier":book,"modele":"association"})
        work.modifier_plan("appliquer-modele",{"revision":3,"dossier":book,"modele":"liberal"})
        plan={c["compte"]:c for c in work.lire_etat("plan-comptable",{})["rows"]}
        self.assertIn("756",plan)
        self.assertIn("108",plan)
        self.assertEqual(plan["706000"]["libelle"],"Formation professionnelle")
        key=uuid4().hex
        work.change("enregistrer",{"revision":0,"id":key,"journal":"OD","date":self.date,"libelle":"Formation",
                    "lignes":[{"compte":"512000","debit":"50"},{"compte":"706000","credit":"50"}]})
        val={"revision":1,"revision_livre":4,"id":key,"reference":"PJ-1","date_piece":self.date,"auteur":"Valideur test","confirm":True}
        with self.assertRaises(Conflit):
            ComptaTravail(store,self.key,self.s).change("valider",{**val,"revision":0})
        self.assertEqual(store.lire(self.key,"compta")[0],4)
        work=ComptaTravail(store,self.key,self.s)
        work.change("valider",val)
        state=store.lire(self.key,"compta")[1]
        original=journaux_existants(state)[0]["ecritures"][0]
        self.assertEqual(original["statut"],"validee")
        self.assertEqual(original["reference"],"PJ-1")
        self.assertFalse(ComptaTravail(store,self.key,self.s).workspace()["ecritures"])
        with self.assertRaises(ValueError):
            app.preserver_ecritures(self.key,state,{"dossiers":[]})
        work=ComptaTravail(store,self.key,self.s)
        work.change("extourner",{"revision":2,"id":original["id"],"date":self.date,"motif":"Erreur de saisie"})
        work=ComptaTravail(store,self.key,self.s)
        with self.assertRaisesRegex(ValueError,"existe déjà"):
            work.change("extourner",{"revision":3,"id":original["id"],"date":self.date,"motif":"Doublon"})
        pending=work.workspace()["ecritures"][0]
        work.change("valider",{**val,"revision":3,"revision_livre":5,"id":pending["id"],"reference":"PJ-2"})
        entries=journaux_existants(store.lire(self.key,"compta")[1])[0]["ecritures"]
        self.assertEqual(entries[0],original)
        self.assertEqual(entries[1]["extourne_de"],original["id"])
        self.assertEqual(entries[1]["motif"],"Erreur de saisie")
        self.assertEqual([r["solde"] for r in work.lire_etat("balance-comptable",{})["rows"]],[0,0])

    def test_echeance_jours_fin_de_mois_et_reception(self):
        created,error=webapp.api_create_document(self.d,{"type":2,"partner_id":"C1","date":"2026-01-20",
                     "payment_term":"45 jours fin de mois","due_date_mode":"auto"})
        self.assertIsNone(error)
        key=created["document"]["id"]
        self.assertEqual(created["due_date"],"2026-03-31")
        changed,error=webapp.api_update_document(self.d,key,{"payment_term":"Fin de mois + 45 jours","due_date_mode":"auto"})
        self.assertIsNone(error)
        self.assertEqual(changed["due_date"],"2026-03-17")
        changed,error=webapp.api_update_document(self.d,key,{"payment_term":"15 jours à réception","payment_received_date":"2026-01-28"})
        self.assertIsNone(error)
        self.assertEqual(changed["due_date"],"2026-02-12")
        _,error=webapp.api_update_document(self.d,key,{"payment_received_date":"2026-01-19"})
        self.assertIn("précéder",error)
        quote,error=webapp.api_create_document(self.d,{"type":1,"partner_id":"C1","date":"2026-01-20","validity_days":10})
        self.assertIsNone(error)
        self.assertEqual((quote["due_date"],quote["validity_date"]),("","2026-01-30"))

    def test_compte_auxiliaire_de_gestion_dans_le_journal(self):
        store=BaseCommune(self.root / "tiers.sqlite3")
        store.nouveau(self.key,self.d.data)
        work=ComptaTravail(store,self.key,self.s)
        work.modifier_plan("enregistrer-compte",{"gestion":True,"revision":0,"modele":"standard",
            "compte":"411100","libelle":"Clients formation","actif":True,"collectif":True})
        work.modifier_plan("enregistrer-auxiliaire",{"gestion":True,"revision":1,"compte":"CLIENT1",
            "libelle":"Client fictif","type":"client","general":"411100","actif":True})
        self.assertEqual(work.references_plan()["auxiliaires"][0]["general"],"411100")
        self.client.update({"account":"411100","subsidiary":"CLIENT1"})
        doc_id=self.piece(2,"C1",50,"FICTIF-1")
        piece=propositions(self.d,self.date,self.end)[0]
        self.assertEqual((piece["lignes"][0]["compte"],piece["lignes"][0]["auxiliaire"]),("411100","CLIENT1"))
        work.change("reprendre",{"revision":0,"sources":[doc_id]})
        work=ComptaTravail(store,self.key,self.s)
        work.change("valider",{"id":"gestion:"+doc_id,"revision":1,"revision_livre":2,
            "date_piece":self.date,"auteur":"Valideur fictif","confirm":True})
        entries=journaux_existants(store.lire(self.key,"compta")[1])[0]["ecritures"]
        self.assertEqual((entries[0]["lignes"][0]["compte"],entries[0]["lignes"][0]["tiers"]),("411100","CLIENT1"))

    def test_comptes_gestion_repris_dans_le_brouillard_avant_validation(self):
        source = self.piece(2,"C1",50,"FA-SYNC")
        store = BaseCommune(self.root/"actualisation.sqlite3")
        store.nouveau(self.key,self.d.data)
        work = lambda: ComptaTravail(store,self.key,self.s)
        work().modifier_plan("initialiser-plan",{"revision":0,"modele":"standard"})
        first = work().comptes_source(source)
        entry = first["ecriture"]
        self.assertFalse(first["au_brouillard"])
        self.assertEqual([r["compte"] for r in entry["lignes"]],["411000","706000"])
        work().change("modifier-comptes",{"revision":0,"source":source,
            "version_gestion":entry["version_gestion"],"comptes":["411000","707000"]})
        current = work().workspace()["ecritures"][0]
        self.assertEqual(current["lignes"][1]["compte"],"707000")
        self.d.item("SV")["account_service"] = "706"
        pending = work().workspace()["ecritures"][0]
        self.assertEqual(pending["lignes"][1]["compte"],"706")
        self.assertEqual(pending["comptes_a_revoir"],1)
        validation = {"id":"gestion:"+source,"revision":1,"revision_livre":1,"date_piece":self.date,
                      "auteur":"Valideur fictif","confirm":True,"version_gestion":current["version_gestion"]}
        with self.assertRaisesRegex(ValueError,"comptes de Gestion ont changé"):
            work().change("valider",validation)
        work().change("mettre-a-jour",{"revision":1,"source":source})
        work().change("valider",{**validation,"revision":2,"version_gestion":pending["version_gestion"]})
        self.d.item("SV")["account_service"] = "707000"
        archived = journaux_existants(store.lire(self.key,"compta")[1])[0]["ecritures"][0]
        self.assertEqual(archived["lignes"][1]["compte"],"706")
        status = work().marquer_propositions(propositions(self.d,self.date,self.end))
        self.assertEqual(status[0]["statut_compta"],"validee")

    def test_validation_lot_atomique_avec_utilisateur_du_dossier(self):
        self.d.settings["utilisateur_dossier"] = "Comptable du dossier"
        store = BaseCommune(self.root/"validation-lot.sqlite3")
        store.nouveau(self.key,self.d.data)
        work = lambda: ComptaTravail(store,self.key,self.s)
        work().modifier_plan("initialiser-plan",{"revision":0,"modele":"standard"})
        ids = [uuid4().hex,uuid4().hex]
        def save(key, revision, account):
            return work().change("enregistrer",{"id":key,"revision":revision,"journal":"OD","date":self.date,
                "libelle":"Écriture fictive","lignes":[{"compte":"512000","debit":50},{"compte":account,"credit":50}]})
        save(ids[0],0,"706000")
        save(ids[1],1,"999999")
        selected = [{"id":key,"reference":f"PJ-{i+1}","date_piece":self.date} for i,key in enumerate(ids)]
        payload = {"ecritures":selected,"revision":2,"revision_livre":1,"confirm":True}
        with self.assertRaisesRegex(ValueError,"utilisateur du dossier"):
            work().change("valider-lot",{**payload,"auteur":"Autre personne"})
        with self.assertRaisesRegex(ValueError,"PJ-2.*999999"):
            work().change("valider-lot",payload)
        self.assertFalse(journaux_existants(store.lire(self.key,"compta")[1])[0]["ecritures"])
        self.assertEqual(len(work().workspace()["ecritures"]),2)
        save(ids[1],2,"706000")
        result = work().change("valider-lot",{**payload,"revision":3})
        entries = journaux_existants(store.lire(self.key,"compta")[1])[0]["ecritures"]
        self.assertEqual([e["numero"] for e in entries],result["numeros"])
        self.assertEqual([e["valideur"] for e in entries],["Comptable du dossier"]*2)
        self.assertEqual([e["reference"] for e in entries],["PJ-1","PJ-2"])
        self.assertFalse(work().workspace()["ecritures"])

    def test_tranche_et_rollback(self):
        p = self.s.project({"id":self.key,"nom":"Tranches"})
        payload = {"id":uuid4().hex,"projet":p["id"],"client":"C1","article":"SV",
                   "libelle":"Première tranche","montant":"1500,50"}
        with self.s.transaction():
            result = self.s.tranche(payload)
        self.assertEqual(self.s.tranche(payload)["id"],result["id"])
        self.assertFalse(self.d.doc(result["id"])["validation_state"])
        self.assertEqual(result["ttc"],150050)
        with self.assertRaises(RuntimeError), self.s.transaction():
            self.s.project({"id":uuid4().hex,"nom":"À annuler"})
            raise RuntimeError("échec pendant la mutation")
        self.assertEqual(len(self.s.projects),1)
        self.assertEqual(len(json.loads(Path(self.d.path).read_text())["solution_projects"]),1)

    def test_planif(self):
        payload = {"id":self.key,"type":"formation","nom":"Formation bilan","date":self.date,
                   "debut":"09:00","fin":"17:00","article":"SV","client":"C1","montant":"600"}
        with self.s.transaction():
            slot = self.s.planifier(payload)
        self.assertEqual(self.s.planifier(payload),slot)
        internal = self.s.planifier({**payload,"id":uuid4().hex,"type":"interne"})
        with self.assertRaises(ValueError):
            self.s.transferer_creneau({"id":internal["id"],"destination":"invoice"})
        with self.s.transaction():
            piece = self.s.transferer_creneau({"id":slot["id"],"destination":"invoice"})
        self.assertEqual(piece,self.s.transferer_creneau({"id":slot["id"],"destination":"invoice"}))
        self.assertFalse(piece["validee"])
        self.assertEqual(piece["ttc"],60000)
        payload["id"] = uuid4().hex
        with self.assertRaises(ValueError):
            self.s.planifier(payload)

    def test_lecture_ecofac(self):
        path = "/netypareo/index.php/planning/ical/agenda-fictif"
        url = "https://mon-espace.ecofac.fr" + path
        with patch("planif.http.client.HTTPSConnection") as factory:
            connection = factory.return_value
            response = connection.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.headers.get_content_charset.return_value = None
            response.read.return_value = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"
            result = lire_agenda_ecofac({"url":url})
            self.assertIn("VERSION:2.0",result["text"])
            self.assertEqual(result["source"],"Agenda Ecofac")
            args, kwargs = factory.call_args
            self.assertEqual(args,("mon-espace.ecofac.fr",))
            self.assertTrue(kwargs["context"].check_hostname)
            self.assertEqual(connection.request.call_args.args,("GET",path))
            self.assertNotIn("Cookie",connection.request.call_args.kwargs["headers"])

            response.status = 302
            with self.assertRaisesRegex(ValueError,"connexion"):
                lire_agenda_ecofac({"url":url})
            response.status = 200
            response.read.return_value = b"<html>Connexion</html>"
            with self.assertRaisesRegex(ValueError,"page au lieu"):
                lire_agenda_ecofac({"url":url})
            factory.reset_mock()
            for address in ("https://agenda.example"+path, "https://mon-espace.ecofac.fr/login"):
                with self.assertRaisesRegex(ValueError,"adresse iCalendar"):
                    lire_agenda_ecofac({"url":address})
            factory.assert_not_called()

    def test_agenda_complet(self):
        agenda = Agenda(self.s)
        base = {"id":uuid4().hex,"title":"Atelier","date":self.date,"start":"08:00","end":"10:00",
                "status":"Réalisé","client_id":"C1","colleagues":["Alice","Camille"],
                "items":[{"item_id":"SV","quantity":2,"unit_price":80}],
                "travel_billable":True,"travel_blocked":False,"travel_amount":20,"to_invoice":True,
                "alarm_enabled":True,"alarm_value":30,"alarm_type":1}
        days = [model_day.isoformat() for model_day in
                (app.model.parse_date(self.date),app.model.parse_date(self.date)+app.dt.timedelta(days=1))]
        with self.s.transaction():
            agenda.save({**base,"dates":days})
        rows = agenda.rows()
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["net_amount"],180)
        self.assertEqual(rows[0]["alarm_next"][-5:],"07:30")
        self.assertEqual(rows[0]["items"][0]["vat_rate"],0)
        ids = [r["id"] for r in rows]
        state = {"ids":ids,"destination":"contrat_sous_traitance","role":"donneur_ordres"}
        preview = agenda.billing(state)
        with self.s.transaction():
            contract = agenda.billing({**state,"revision":preview["revision"]},commit=True)["contracts"][0]
        with zipfile.ZipFile(io.BytesIO(agenda.export("docx",[contract["id"]])[0])) as docx:
            self.assertIn(b"Client fictif",docx.read("word/document.xml"))
        state = {"ids":ids,"destination":"invoice","only_done":True}
        preview = agenda.billing(state)
        self.assertEqual((preview["count"],preview["total"],preview["clients"]),(2,360,1))
        with self.s.transaction():
            result = agenda.billing({**state,"revision":preview["revision"]},commit=True)
        self.assertEqual(len(result["pieces"]),1)
        self.assertEqual(result["pieces"][0]["ttc"],36000)
        with self.assertRaisesRegex(ValueError,"facturé"):
            with self.s.transaction():
                agenda.change({"operation":"delete","ids":ids})
        exported, _, _ = agenda.export("ics")
        self.assertIn(b"BEGIN:VALARM",exported)
        self.assertIn(b"BEGIN:VEVENT",exported)
        with zipfile.ZipFile(io.BytesIO(agenda.export("xlsx")[0])) as book:
            self.assertIn("xl/worksheets/sheet1.xml",book.namelist())

    def test_agenda_conflits_et_import(self):
        agenda = Agenda(self.s)
        base = {"id":uuid4().hex,"title":"Point interne","date":self.date,"start":"09:00","end":"10:00",
                "status":"Confirmé","colleagues":["Camille"],"items":[],"solution_internal":True,"to_invoice":False}
        with self.s.transaction():
            agenda.save(base)
        with self.assertRaisesRegex(ValueError,"Conflit de réservation"):
            with self.s.transaction():
                agenda.save({**base,"id":uuid4().hex,"reservations":[
                    {"date":self.date,"start":"08:00","end":"09:00"},{"date":self.date}]})
        self.assertEqual(len(agenda.rows()),1)
        row = agenda.rows()[0]
        with self.s.transaction():
            agenda.save({**base,"title":"Point modifié","revision":row["revision"]})
        with self.assertRaisesRegex(ValueError,"autre fenêtre"):
            agenda.save({**base,"revision":row["revision"]})
        ics = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:atelier-fictif@test\r\n"
               f"DTSTART:{self.date.replace('-', '')}T110000\r\nDTEND:{self.date.replace('-', '')}T120000\r\n"
               "SUMMARY:Préparation\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        data = {"text":ics,"source":"test.ics","choices":{"atelier-fictif@test":{"include":True,"internal":True}}}
        self.assertEqual(agenda.import_calendar(data)["events"],1)
        with self.s.transaction():
            self.assertEqual(agenda.import_calendar(data,commit=True)["created"],1)
        with self.s.transaction():
            self.assertEqual(agenda.import_calendar(data,commit=True)["unchanged"],1)
        self.assertEqual(len(agenda.rows()),2)

    def test_reglements_et_blocages(self):
        d = self.d
        self.piece(2,"C1",100,"FA")
        for kind,partner in [("customer","C1"),("supplier","F1")]:
            cm = {"id":kind,"kind":kind,"partner_id":partner}
            d.commitments.append(cm)
            d.data["settlements"].append({"id":kind,"date":self.date,"kind":kind,"amount":25,
                                         "mode":"Virement","bank":"Banque fictive",
                                         "allocations":[{"commitment_id":kind,"amount":25}]})
        self.d.documents[0]["deposit_amount"]=10
        result = {e["source"]:e for e in propositions(d,self.date,self.end)}
        self.assertEqual(result["customer"]["lignes"][0]["debit"],2500)
        self.assertEqual(result["supplier"]["lignes"][0]["credit"],2500)
        self.assertIn("imputation",result[self.d.documents[0]["id"]]["blocage"])

    def test_restauration_dossier_commun(self):
        original = self.root / "source"
        copie = self.root / "restauration"
        with app.Server(("127.0.0.1",0), original) as server:
            key = server.ajouter("Atelier sauvegardé")
            risk = {"dossiers":[{"id":"D1","state":{"risks":[{"id":7,"title":"Glissade"}]}}],"active":"D1"}
            server.store.ecrire(key,"risk","",0,risk)
            dossier = server.ouvrir(key)
            dossier.partners.append(dict(self.client))
            dossier.save()
        shutil.copytree(original,copie)
        with app.Server(("127.0.0.1",0), copie) as restored:
            self.assertEqual(restored.lister()[0]["nom"],"Atelier sauvegardé")
            self.assertEqual(restored.ouvrir(key).partner("C1")["name"],"Client fictif")
            self.assertEqual(restored.store.lire(key,"risk","")[1],risk)

    def test_http_et_doublons_concurrents(self):
        server = app.Server(("127.0.0.1",0),self.root / "suite")
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        def send(path, data=None, headers=None):
            options = headers or {}
            if data is not None:
                options["Content-Type"]="application/json"
                data=json.dumps(data).encode()
            with urlopen(Request(url+path,data=data,headers=options),timeout=10) as response:
                return response.read()
        dossier = json.loads(send("/api/dossiers",{"nom":"Atelier de test"}))["id"]
        other = json.loads(send("/api/dossiers",{"nom":"Autre dossier"}))["id"]
        base = f"/d/{dossier}"
        def create(_):
            return json.loads(send(base+"/api/projets",{"id":self.key,"nom":"Projet test"}))
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            result = list(pool.map(create,range(8)))
        self.assertEqual(len({p["section"] for p in result}),1)
        self.assertIn(b"Projet test",send(base+"/api/analytique"))
        route = f"{base}/api/etat/projet/{self.key}"
        original = json.loads(send(route))
        self.assertEqual(original["revision"], 1)
        original["contenu"]["projectName"] = "Atelier renommé"
        original["contenu"]["tasks"] = [{"id":"t1","status":"done"}]
        self.assertEqual(json.loads(send(route,original))["revision"],2)
        with self.assertRaises(HTTPError) as conflict:
            send(route,original)
        self.assertEqual(conflict.exception.code,409)
        self.assertIn("Atelier renommé",json.loads(send(base+"/api/analytique"))["projets"][0]["nom"])
        self.assertEqual(json.loads(send(base+"/api/espace"))["analytique"]["projets"][0]["terminees"],1)
        project_html = send(f"/PGI-Plus/projet-plus/tablette/espace/?projet={dossier}-{self.key}")
        self.assertIn(b'solution-state',project_html)
        risk = json.loads(send(base+"/api/etat/risk"))
        risk["contenu"]["dossiers"][0]["name"] = "Risque fictif"
        send(base+"/api/etat/risk",risk)
        compta = json.loads(send(base+"/api/etat/compta"))
        compta["contenu"]["dossiers"].append(["/compta/registry.tsv",base64.b64encode(b"test").decode()])
        send(base+"/api/etat/compta",compta)
        self.assertTrue((server.data/"solution-plus.sqlite3").is_file())
        self.assertFalse((server.data/f"{dossier}.json").is_file())
        self.assertNotIn(b"Projet test",send(f"/d/{other}/api/analytique"))
        self.assertIn(b"Atelier de test",send(base+"/gestion/api/health"))
        self.assertIn(b"./api/",send(base+"/gestion/app.js"))
        self.assertIn(b"compta-plus/1",send(base+"/api/compta-copie"))
        with self.assertRaises(HTTPError) as error:
            send(base+"/api/projets",{"id":uuid4().hex,"nom":"Refusé"},{"Origin":"https://exemple.invalid"})
        self.assertEqual(error.exception.code,403)
        server.dossiers.clear()
        self.assertIn(b"renomm",send(base+"/api/analytique"))
        self.assertIn(b"Risque fictif",send(base+"/api/etat/risk"))
        self.assertIn(b"dGVzdA==",send(base+"/api/etat/compta"))


if __name__ == "__main__":
    unittest.main()
