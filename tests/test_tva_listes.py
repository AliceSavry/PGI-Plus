"""Listes TVA en magasin fictif : chaque taux réel fige son imputation HT/TVA."""
import unittest
from urllib.error import HTTPError

import test_heritage_echeances as fixture
from comptabilite import facture


class ListesTVA(unittest.TestCase):
    def setUp(self):
        fixture.HeritageAndDates.setUp(self)
    stop=fixture.HeritageAndDates.stop
    ask=fixture.HeritageAndDates.ask

    def cp(self, action, payload=None):
        return self.ask("/api/compta/travail/"+action,payload)

    def test_comptes_articles_et_imputation_figee(self):
        self.cp("initialiser-plan",{"modele":"standard","revision":0})
        base={"id":"ARTTVA","caption":"Maintenance fictive","type":1,"usage":"both","purchase_price":70,
              "sale_price_ht":100,"vat_rate":20,"manage_stock":False}
        article="/api/gestion/article"
        profile={str(int(r*100)):{"sale":{"base":"7060"+suffix,"tva":"44571"+suffix},
                                    "purchase":{"base":"6070"+suffix,"tva":"44566"+suffix}}
                 for r,suffix in ((5.5,"55"),(10,"10"),(20,"20"))}
        for v in ("4457120","44567","44562","44566000"):
            with self.assertRaises(HTTPError):
                self.ask(article,{**base,"vat_accounts_by_rate":{"2000":{"purchase":{"base":"607020","tva":v}}}})
        with self.assertRaises(HTTPError):
            self.ask(article,{**base,"usage":"sale","vat_accounts_by_rate":profile})
        self.ask(article,{**base,"vat_accounts_by_rate":profile})
        self.ask("/api/gestion/tiers",{"id":"DEMO1","name":"Client fictif", "kind":"customer","epure_inherited":[]})
        self.ask("/api/gestion/tiers",{"id":"DEMO2","name":"Fournisseur fictif", "kind":"supplier","epure_inherited":[]})
        d=self.server.ouvrir(self.key)
        def creer(typ,tiers):
            ident=d.new_document(typ,tiers,date="2026-03-16",save=False)
            for taux in (5.5,10,20):
                d.add_line_to_doc(ident,"ARTTVA",qty=1,pu=100,vat=taux,save=False)
            return d.doc(ident)
        vente,achat=creer(2,"DEMO1"),creer(23,"DEMO2")
        # Le moteur enregistre aussi la pièce, dans le seul dossier de recette.
        for doc in (vente,achat):
            ok,msg,_=d.validate_document(doc["id"],seed=True)
            self.assertTrue(ok,msg)
        before=[l["vat_profile_snapshot"].copy() for l in vente["lines"]]
        self.assertEqual([x["base"] for x in before],["706055","706010","706020"])
        d.save()
        self.ask(article,{"item_id":"ARTTVA","usage":"sale","vat_accounts_by_rate":{"2000":{"sale":None},
                    "1000":{"sale":{"base":"706010","tva":"445710"}}}})
        d=self.server.ouvrir(self.key)
        after=d.item("ARTTVA")["vat_accounts_by_rate"]
        self.assertNotIn("sale",after["2000"])
        self.assertEqual(after["2000"]["purchase"],profile["2000"]["purchase"])
        vente,achat=d.doc(vente["id"]),d.doc(achat["id"])
        self.assertEqual([l["vat_profile_snapshot"] for l in vente["lines"]],before)
        def proposer(doc,sale):
            analytics=[row for row in d.analytical_entries("2026-03-16","2026-03-16") if row["doc_id"]==doc["id"]]
            return facture(d,doc,analytics,sale)
        # Les montants/HT/TVA reprennent les trois groupes déjà produits par Gestion.
        vent=proposer(vente,True); a=proposer(achat,False)
        self.assertEqual({(r["compte"],r["credit"]) for r in vent if r.get("tva")},
                         {("4457155",550),("4457110",1000),("4457120",2000)})
        self.assertEqual({(r["compte"],r["debit"]) for r in a if r.get("tva")},
                         {("4456655",550),("4456610",1000),("4456620",2000)})
        self.assertEqual({r["compte"] for r in vent if r["compte"].startswith("7")},{"706055","706010","706020"})
        future=creer(2,"DEMO1")
        self.assertEqual(future["lines"][1]["vat_profile_snapshot"]["tva"],"445710")
        self.assertNotIn("base",future["lines"][2]["vat_profile_snapshot"])
        with self.assertRaisesRegex(ValueError,"Pas de compte TVA figé à 20"):
            facture(d,future,[],True)
        d.update_line(future["id"],future["lines"][0]["id"],{"vat_rate":10,"reprendre_imputation_tva":True})
        self.assertEqual(future["lines"][0]["vat_profile_snapshot"]["tva"],"445710")
        self.assertEqual(vente["lines"][1]["vat_profile_snapshot"]["tva"],"4457110")
