
"""Rattrapage des fiches dans un dossier fictif ; aucune pièce réécrite."""
import copy
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
import json
import test_heritage_echeances as fixture


class TestDiffusion(fixture.HeritageAndDates):
    test_inheritance_and_local_exceptions=None
    test_validity_due_date_and_validation=None

    def test_application_ciblee_et_suivi(self):
        def fam(kind,id,defs,**more):
            return self.ask("/api/gestion/famille",dict(kind=kind,id=id,name=id,parametres=defs,**more))
        fam("article","PARENT",{"account_sale":"707101","manage_stock":"0"})
        fam("article","ENFANT",{"manage_stock":"1"},parent_id="PARENT")
        fam("article","AUTRE",{"account_sale":"707800"})
        fam("customer","CLIENTS",{"account":"411100","discount":0,"due_days":45})
        fam("supplier","FOURNISSEURS",{"settlement_mode":"Virement","discount":5})
        for article,family in (("ARTICLE-A","PARENT"),("ARTICLE-B","ENFANT"),("ARTICLE-Z","AUTRE")):
            self.ask("/api/gestion/article",{"id":article,"caption":article,"type":0,"family_choice":family,
              "account_sale":"707555","manage_stock":True,"sale_price_ht":100,"epure_inherited":[]})
        plan="/api/compta/travail/"
        self.ask(plan+"initialiser-plan",{"revision":0,"modele":"simplifie"})
        self.ask(plan+"enregistrer-auxiliaire",{"gestion":True,"revision":1,"compte":"CLIENT1","libelle":"Client témoin",
                 "general":"411000","type":"client","actif":True})
        self.ask("/api/gestion/tiers",{"id":"C1","name":"C1","kind":"customer","family_id":"CLIENTS","discount":8,
                       "due_days":15,"account":"411000","subsidiary":"CLIENT1","epure_inherited":[]})
        self.ask("/api/gestion/tiers",{"id":"F1","name":"F1","kind":"supplier","family_id":"FOURNISSEURS",
                       "discount":1,"epure_inherited":[]})
        d=self.server.ouvrir(self.key)
        when=d.settings["exercise_start"]
        doc=d.new_document(2,"C1",date=when,save=False)
        d.add_line_to_doc(doc,"ARTICLE-A",pu=100,qty=1,vat=0,save=False)
        d.doc(doc).update({"validation_state":1,"number":"FA-FICTIVE"})
        d.recalc(d.doc(doc))
        d.save()
        doc_before=copy.deepcopy(d.doc(doc))
        pick=[["article","PARENT"],["customer","CLIENTS"],["supplier","FOURNISSEURS"]]
        query=lambda **more: self.ask("/api/gestion/apercu-heritage?"+urlencode({"selection":json.dumps(pick),**more}))
        apply=lambda body: self.ask("/api/gestion/appliquer-heritage",body)
        change={"selection":pick,"conserver":False}
        rev=self.server.store.revision(self.key)
        self.assertEqual(query(conserver=1)["total"],0)
        preview=query()
        self.assertEqual(self.server.store.revision(self.key),rev)
        self.assertEqual(preview["total"],4)
        self.assertEqual(preview["total_alertes"],1)
        self.assertEqual(preview["alertes"][0]["id"],"C1")
        with self.assertRaises(HTTPError): apply({**change,"confirm":False,"jeton":preview["jeton"]})
        fam("article","PARENT",{"account_sale":"707102","manage_stock":"0"},family_id="PARENT")
        with self.assertRaises(HTTPError): apply({**change,"confirm":True,"jeton":preview["jeton"]})
        now=query()
        self.assertEqual(apply({**change,"confirm":True,"jeton":now["jeton"]})["total"],4)
        article=lambda id:self.ask("/api/gestion/fiche-article?id="+id)
        tier=lambda id:self.ask("/api/gestion/fiche-tiers?id="+id)
        self.assertEqual((article("ARTICLE-A")["account_sale"],article("ARTICLE-A")["manage_stock"]),("707102",False))
        self.assertEqual((article("ARTICLE-B")["account_sale"],article("ARTICLE-B")["manage_stock"]),("707102",True))
        self.assertEqual(article("ARTICLE-Z")["account_sale"],"707555")
        self.assertEqual((tier("C1")["account"],tier("C1")["discount"],tier("C1")["due_days"]),("411000",0,45))
        self.assertIn("45 jours",tier("C1")["payment_term"])
        self.assertEqual((tier("F1")["discount"],tier("F1")["settlement_mode"]),(5,"Virement"))
        self.assertEqual(self.server.ouvrir(self.key).doc(doc),doc_before)
        self.assertEqual(query()["total"],0)
        fam("article","PARENT",{"account_sale":"707999"},family_id="PARENT")
        self.assertEqual((article("ARTICLE-A")["account_sale"],article("ARTICLE-A")["manage_stock"]),("707999",True))
        self.assertEqual(article("ARTICLE-Z")["account_sale"],"707555")
        self.assertEqual(self.server.ouvrir(self.key).doc(doc),doc_before)
