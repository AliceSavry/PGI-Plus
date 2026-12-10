import base64
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
from uuid import uuid4

import solution_plus as app
import model


class HeritageAndDates(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        env=patch.dict(os.environ,{"GESTION_PLUS_DATA":str(root/"gestion")})
        env.start()
        self.addCleanup(env.stop)
        self.server=app.Server(("127.0.0.1",0),root)
        self.origin=f"http://127.0.0.1:{self.server.server_port}"
        self.key=self.server.ajouter("Test fictif des familles")
        d=self.server.ouvrir(self.key)
        d.settings["education"]["enabled"]=True
        d.save()
        self.base=f"/d/{self.key}"
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.opener=build_opener(ProxyHandler({}))

    def stop(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def ask(self,route,value=None):
        data=None if value is None else json.dumps(value).encode()
        with self.opener.open(Request(self.origin+self.base+route,data=data,
                headers={"Content-Type":"application/json","Origin":self.origin}),timeout=10) as r:
            return json.load(r)

    def test_inheritance_and_local_exceptions(self):
        fam=lambda kind, code, name, **more: self.ask("/api/gestion/famille",
             {"kind":kind,"id":code,"name":name,**more})
        fam("article","FAM100","Biens fictifs",parametres={"manage_stock":"1","margin_rate":25,"account_sale":"707101","vat_rate":0})
        fam("article","FAM101","Sous-famille fictive",parent_id="FAM100",parametres={"margin_rate":30})
        for item,inherit in (("ARTICLE-A", ["manage_stock","margin_rate","account_sale","vat_rate"]),
                             ("ARTICLE-B", ["margin_rate"])):
            self.ask("/api/gestion/article",{"id":item,"caption":"Article fictif","type":0,"family_choice":"FAM101",
                      "manage_stock":False,"account_sale":"707555","purchase_price":100,"sale_price_ht":99,
                      "epure_inherited":inherit,"epure_margin_price":True,"vat_rate":20})
        get=lambda name:self.ask("/api/gestion/fiche-article?id="+name)
        a,b=get("ARTICLE-A"),get("ARTICLE-B")
        self.assertEqual((a["account_sale"],a["sale_price_ht"],a["vat_rate"],a["manage_stock"]),("707101",130,0,True))
        self.assertEqual((b["account_sale"],b["margin_rate"],b["manage_stock"]),("707555",30,False))
        fam("article","FAM100","Biens fictifs",family_id="FAM100",
            parametres={"manage_stock":"0","margin_rate":25,"account_sale":"707333","vat_rate":0})
        self.assertEqual((get("ARTICLE-A")["account_sale"],get("ARTICLE-A")["manage_stock"]),("707333",False))
        self.assertEqual(get("ARTICLE-B")["account_sale"],"707555")
        fam("customer","FC100","Clients fictifs",parametres={"due_days":45,"discount":10,"settlement_mode":"Virement","account":"411100"})
        fam("supplier","FF100","Fournisseurs fictifs",parametres={"due_days":20,"financial_discount":3,"account":"401100"})
        inherited=["due_days","payment_term","discount","financial_discount","settlement_mode","account"]
        for code,kind,family in (("C1","customer","FC100"),("F1","supplier","FF100")):
            self.ask("/api/gestion/tiers",dict(id=code,name=code,kind=kind,family_id=family,epure_inherited=inherited))
        c=self.ask("/api/gestion/fiche-tiers?id=C1")
        f=self.ask("/api/gestion/fiche-tiers?id=F1")
        self.assertEqual((c["due_days"],c["discount"],c["account"]),(45,10,"411100"))
        self.assertEqual((f["due_days"],f["financial_discount"],f["account"]),(20,3,"401100"))
        fam("customer","FC100","Clients fictifs",family_id="FC100",parametres={"due_days":50,"discount":0,"account":"411200"})
        c=self.ask("/api/gestion/fiche-tiers?id=C1")
        self.assertEqual((c["due_days"],c["discount"],c["account"]),(50,0,"411200"))
        self.assertIn("50 jours",c["payment_term"])

    def test_validity_due_date_and_validation(self):
        self.ask("/api/gestion/tiers",dict(id="C1",name="Client fictif",kind="customer",epure_inherited=[]))
        base="/gestion/api/documents"
        values=dict(type=2,partner_id="C1",date="2026-09-30",payment_term="Le 12 du mois",
                    lines=[dict(caption="Prestation fictive",qty=1,pu_ht=100,vat_rate=0)])
        with self.assertRaises(HTTPError):
            self.ask(base,{**values,"due_date":"2026-09-12"})
        doc=self.ask(base,values)["data"]["document"]
        self.assertEqual(doc["due_date"],"2026-10-12")
        route=base+"/"+doc["id"]
        data=self.ask(route,{"date":"2026-10-13","due_date_mode":"auto"})["data"]
        self.assertEqual(data["due_date"],"2026-11-12")
        data=self.ask(route,{"date":"2026-09-30","due_date":"2026-10-20","due_date_mode":"manual"})["data"]
        self.assertEqual(data["due_date"],"2026-10-20")
        with self.assertRaises(HTTPError): self.ask(route,{"date":"2026-10-21","due_date_mode":"manual"})
        self.assertEqual(self.ask(route)["data"]["due_date"],"2026-10-20")
        # Une validation confirmée propage la date exacte à l'échéance ; une simple lecture ne valide rien.
        self.assertEqual(self.ask(route)["data"]["document"]["number"],doc["number"])
        validated=self.ask(route+"/validate",{})
        self.assertTrue(validated["ok"], validated.get("message"))
        self.assertEqual(validated["detail"]["document"]["due_date"],"2026-10-20")
        rows=self.ask("/gestion/api/commitments?status=all&kind=customer")["data"]["commitments"]
        self.assertEqual(next(r for r in rows if r["doc_id"]==doc["id"])["due_date"],"2026-10-20")
        quote=self.ask(base,{**values,"type":1})["data"]["document"]
        self.assertFalse(quote["due_date"])

    def test_conditions_partagees_brouillons_et_factures_validees(self):
        operation="/api/gestion/"
        name="Formation · réception différée"
        rule={"name":name,"kind":"net","base":"receipt","days":12}
        self.ask(operation+"enregistrer-condition",rule)
        self.ask(operation+"defauts-reglement",{"sale":name,"purchase":"Fin de mois"})
        for code,kind in (("C1","customer"),("F1","supplier")):
            self.ask(operation+"tiers",dict(id=code,name=code,kind=kind,payment_term="",due_days=""))
        base="/gestion/api/documents"
        values=dict(type=2,partner_id="C1",date="2026-09-20",payment_received_date="2026-09-23",
                    lines=[dict(caption="Prestation fictive",qty=1,pu_ht=100,vat_rate=0)])
        issued=self.ask(base,values)["data"]["document"]
        draft=self.ask(base,values)["data"]["document"]
        supplier=self.ask(base,{**values,"type":23,"partner_id":"F1"})["data"]["document"]
        self.assertEqual((issued["due_date"],supplier["due_date"]),("2026-10-05","2026-09-30"))
        self.assertEqual(self.ask(base+"/"+draft["id"])["data"]["payment_term"],name)
        self.assertTrue(self.ask(base+"/"+issued["id"]+"/validate",{})["ok"])
        manual=self.ask(base,{**values,"due_date":"2026-10-01","due_date_mode":"manual"})["data"]["document"]
        self.ask(operation+"enregistrer-condition",{**rule,"id":name,"days":18})
        rows={r["id"]:r["due_date"] for r in self.ask(operation+"reglements")["drafts"]}
        self.assertEqual((rows[draft["id"]],rows[manual["id"]]),("2026-10-11","2026-10-01"))
        self.assertNotIn(issued["id"],rows)
        rows=self.ask("/gestion/api/commitments?status=all&kind=customer")["data"]["commitments"]
        self.assertEqual(next(r for r in rows if r["doc_id"]==issued["id"])["due_date"],"2026-10-05")
        for term,expected in (("Net","2028-01-20"),("Fin de mois","2028-01-31"),
                              ("30 jours fin de mois","2028-02-29"),("Fin de mois + 30 jours","2028-03-01")):
            preview=self.ask(operation+"calcul-echeance?"+urlencode({"type":2,"date":"2028-01-20","payment_term":term}))
            self.assertEqual(preview["date"],expected)

    def test_changement_compte_prestation_apres_validation_de_la_facture(self):
        self.ask("/api/gestion/tiers",{"id":"C1","name":"Client fictif","kind":"customer"})
        self.ask("/api/gestion/article",{"id":"PREST","caption":"Prestation fictive","type":1,"account_service":"706000"})
        documents = "/gestion/api/documents"
        issue = self.ask("/api/dossier/parametres")["exercise"]["start"]
        draft = self.ask(documents,{"type":2,"partner_id":"C1","date":issue,
            "lines":[{"item_id":"PREST","qty":1,"pu_ht":150,"vat_rate":0}]})["data"]["document"]
        invoice = documents+"/"+draft["id"]
        self.assertTrue(self.ask(invoice+"/validate",{})["ok"])
        before = self.ask(invoice)["data"]["document"]
        work = "/api/compta/travail/"
        self.ask(work+"initialiser-plan",{"revision":0,"modele":"standard"})
        self.ask(work+"reprendre",{"revision":0,"sources":[draft["id"]]})
        self.ask("/api/gestion/article",{"item_id":"PREST","account_service":"707000"})
        proposal = next(e for e in self.ask("/api/ecritures") if e["source"]==draft["id"])
        pending = self.ask(work+"espace")["ecritures"][0]
        self.assertEqual(proposal["statut_compta"],"brouillon")
        self.assertEqual(proposal["lignes"][-1]["compte"],"707000")
        self.assertEqual(pending["lignes"][-1]["compte"],"707000")
        self.assertEqual(self.ask(invoice)["data"]["document"],before)
        self.ask(work+"valider",{"id":pending["id"],"revision":1,"revision_livre":1,
            "version_gestion":pending["version_gestion"],"date_piece":issue,
            "auteur":"Valideur fictif","confirm":True})
        self.assertEqual(self.ask("/api/journaux")[0]["ecritures"][0]["lignes"][-1]["compte"],"707000")

    def test_parametres_dossier_synchronises(self):
        settings="/api/dossier/"
        compta="/api/compta/travail/"
        self.ask(compta+"initialiser-plan",{"revision":0,"modele":"standard"})
        self.ask(settings+"identite",{"name":"Atelier renommé","siren":"123 456 789","siret":"",
                                      "naf":"8559A","nda":"NDA fictif"})
        logo="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aME0AAAAASUVORK5CYII="
        self.ask(settings+"logo",{"content":logo})
        with self.opener.open(self.origin+self.base+settings+"logo") as response:
            self.assertEqual(response.read(),base64.b64decode(logo))
        self.ask(settings+"exercice",{"start":"2027-01-01","end":"2027-12-31"})
        self.ask(settings+"declaration",{"label":"TVA","period":"Janvier 2027","date":"2027-02-20"})
        project = uuid4().hex
        self.ask("/api/projets",{"id":project,"nom":"Projet d’équipe fictif"})
        project_route = "/api/etat/projet/"+project
        project_state = self.ask(project_route)
        project_state["contenu"]["members"][0]["name"] = "Utilisateur suggéré"
        self.ask(project_route,project_state)
        self.ask(settings+"utilisateur",{"name":"Utilisateur suggéré"})
        current=self.ask(settings+"parametres")
        self.assertEqual((current["company"]["siren"],current["company"]["nda"]),("123456789","NDA fictif"))
        self.assertEqual(current["declarations"][0]["date"],"2027-02-20")
        self.assertEqual(current["noms_projet"],["Utilisateur suggéré"])
        self.assertEqual(self.ask(compta+"espace")["valideur"],"Utilisateur suggéré")
        self.assertEqual(self.ask("/api/espace")["analytique"]["fin"],"2027-12-31")
        self.assertEqual(self.ask("/api/espace")["entreprise"],"Atelier renommé")
        plan=self.ask(compta+"plan-comptable")
        self.assertEqual(plan["books"][0]["nom"],"Atelier renommé · Compta Plus")
        self.assertEqual(plan["selection"]["du"],"2027-01-01")
        with self.assertRaises(HTTPError):
            self.ask(settings+"exercice",{"start":"2027-03-01","end":"2027-01-01"})
        self.assertEqual(self.ask(settings+"parametres")["exercise"],current["exercise"])

    def test_releve_bancaire_pointage_et_ecriture_manquante(self):
        compta="/api/compta/travail/"
        route="/api/compta/banque/"
        self.ask(compta+"initialiser-plan",{"revision":0,"modele":"standard"})
        today=self.ask("/api/dossier/parametres")["exercise"]["start"]
        draft_id=uuid4().hex
        self.ask(compta+"enregistrer",{"id":draft_id,"revision":0,"journal":"BQ","date":today,
                 "libelle":"Versement en comptabilité","reference":"CR-1",
                 "lignes":[{"compte":"512000","debit":1250},{"compte":"706000","credit":1250}]})
        validate=lambda ident, revision, book, ref: self.ask(compta+"valider",{
            "id":ident,"revision":revision,"revision_livre":book,"reference":ref,
            "date_piece":today,"auteur":"Valideur fictif","confirm":True})
        validate(draft_id,1,1,"CR-1")
        content=base64.b64encode((
            "Date;Libellé;Débit;Crédit;Identifiant\n"
            f"{today};Versement fictif;;1 250,00;CR-1\n"
            f"{today};Frais fictifs;25,29;;DB-1\n"
            f"{today};Ligne erronée;x;;ER-1\n"
            "2020-04-02;Hors exercice;;25,00;OLD-1\n"
        ).encode("cp1252")).decode()
        columns=self.ask(route+"colonnes",{"content":content})
        payload={"content":content,"mapping":columns["suggested"],"compte_banque":"512000"}
        preview=self.ask(route+"csv-apercu",payload)
        self.assertEqual((preview["count"],preview["invalid"],preview["outside"]),(2,1,1))
        self.assertEqual(self.ask(compta+"espace")["ecritures"],[])
        with self.assertRaises(HTTPError):
            self.ask(route+"csv-importer",{**payload,"token":"périmé","revision":0,"confirm":True})
        self.ask(route+"csv-importer",{**payload,"token":preview["token"],"revision":preview["revision"],"confirm":True})
        self.assertEqual(self.ask(compta+"espace")["ecritures"],[])
        erb=self.ask(route+"espace")
        incoming, outgoing=erb["operations"]
        self.assertEqual((incoming["suggestions"],outgoing["suggestions"]),(1,0))
        existing=erb["attente_banque"][0]["id"]
        with self.assertRaises(HTTPError):
            self.ask(route+"manquante",{"id":incoming["id"],"revision":erb["revision"],"contrepartie":"706000"})
        self.ask(route+"pointer",{"id":incoming["id"],"line_id":existing,"date":today,"revision":erb["revision"]})
        self.ask(route+"manquante",{"id":outgoing["id"],"revision":erb["revision"]+1,"contrepartie":"627"})
        drafts=self.ask(compta+"espace")
        [debit]=drafts["ecritures"]
        self.assertEqual((debit["lignes"][0]["credit"],debit["lignes"][1]["debit"]),(2529,2529))
        validate(debit["id"],drafts["revision"],drafts["revision_livre"],"DB-1")
        current=self.ask(route+"espace")
        self.ask(route+"solde",{"revision":current["revision"],"account":"512000","date":today,"amount":"1 224,71"})
        final=self.ask(route+"espace")
        self.assertTrue(all(row["journal"] for row in final["operations"]))
        self.assertEqual(final["solde_banque_ajuste"],final["solde_compta_ajuste"])
        repeat=self.ask(route+"csv-apercu",payload)
        self.assertEqual((repeat["count"],repeat["duplicates"]),(0,2))

    def test_releve_multiligne_avec_preambule(self):
        compta="/api/compta/travail/"
        route="/api/compta/banque/"
        self.ask(compta+"initialiser-plan",{"revision":0,"modele":"standard"})
        year=self.ask("/api/dossier/parametres")["exercise"]["start"][:4]
        content=base64.b64encode((
            "\nExport fictif du compte;\n\nSolde communiqué : 234,56 €\n\n"
            "Date d'opération;Libellé;Débit euros;Crédit euros;\n"
            f"09/01/{year};\"Versement de test\nComplément; référence contrôlée\n\";;234,56;\n"
            f"10/01/{year};\"Frais « compte »\nInformation supplémentaire\";14,30;;\n"
            "Date d'opération;Libellé;Débit euros;Crédit euros;\n"
            f"11/01/{year};Libellé erroné;ABC;;\n"
            "Total; ;14,30;234,56;\n"
        ).encode("cp1252")).decode()
        info=self.ask(route+"colonnes",{"content":content})
        self.assertEqual(info["format"],{"separator":"semicolon","header_line":6,"data_line":7})
        self.assertEqual(info["columns"],["Date d'opération","Libellé","Débit euros","Crédit euros"])
        self.assertEqual(info["count"],3)
        payload={"content":content,"format":info["format"],"mapping":info["suggested"],"compte_banque":"512000"}
        preview=self.ask(route+"csv-apercu",payload)
        self.assertEqual([row["amount"] for row in preview["rows"]],[23456,-1430])
        self.assertEqual(preview["rows"][0]["label"],"Versement de test Complément; référence contrôlée")
        self.assertEqual([row["ligne"] for row in preview["errors"]],[13])
        self.assertEqual(self.ask(compta+"espace")["ecritures"],[])

    def test_autres_formats_csv_et_correction_du_format(self):
        from releve_csv import csv_operations, inspect_csv

        content=base64.b64encode(('Transaction Date,Description,Amount,Debit/Credit,Currency\r\n'
            '12/13/2026,"Libellé, précis","1,250.25",DR,EUR\r\n'
            '12/14/2026,Autre devise,12.00,CR,USD\r\n').encode("utf-16")).decode()
        info=inspect_csv(content)
        self.assertEqual((info["format"]["separator"],info["date_order"]),("comma","mdy"))
        rows, errors=csv_operations(content,info["suggested"],info["format"]|{"date_order":"mdy"})
        self.assertEqual((rows[0]["date"],rows[0]["amount"]),("2026-12-13",-125025))
        self.assertIn("devise",errors[0]["motif"])

        content=base64.b64encode("Note avant les opérations\n15.02.2026|Premier mouvement|20,12-\n"
                                 "2026-02-16T13:15:00Z|Deuxième mouvement|25,00\n".encode()).decode()
        info=inspect_csv(content,{"separator":"pipe","header_line":"0","data_line":"2"})
        rows, errors=csv_operations(content,info["suggested"],info["format"])
        self.assertEqual(info["format"]["header_line"],0)
        self.assertEqual([(r["date"],r["amount"]) for r in rows],[("2026-02-15",-2012),("2026-02-16",2500)])
        self.assertEqual(errors,[])
