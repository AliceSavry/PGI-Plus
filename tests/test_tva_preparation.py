"""Recette sans dossier réel et sans dépôt fiscal."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import test_heritage_echeances as fixture
from declarations_compta import utilisateur_configuration
from tva_declaration import TvaDeclaration

JOUR="2026-03-16"

class PreparationTVA(unittest.TestCase):
    def test_config_explicite(self):
        base={"rubriques":["tva"],"tva_format":"ca12"}
        self.assertEqual(utilisateur_configuration(base)["tva_exigibilite"],"indetermine")
        with self.assertRaisesRegex(ValueError,"date réelle"):
            utilisateur_configuration({**base,"tva_exigibilite":"debits"})
        result=utilisateur_configuration({**base,"tva_exigibilite":"debits","debits_confirmes_depuis":"2026-01-01"})
        self.assertEqual(result["debits_confirmes_depuis"],"2026-01-01")
        result=utilisateur_configuration({**result,"tva_exigibilite":"encaissements"})
        self.assertEqual(result["debits_confirmes_depuis"],"")

    def test_ventilation_mouvements_pas_solde(self):
        def doc(src,sale,category,taux,ht,tva):
            return {"id":src,"validation_state":True,"type":2 if sale else 23,
                    "flow":"sale" if sale else "purchase","date":JOUR,
                    "delivery_date":JOUR,"payment_received_date":JOUR,
                    "operation_category":category,"partner_id":"tiers","vat_regime":"Normal",
                    "vat_payment_mode":"Débits","totals":{"amount_ht":ht,"vat":tva,
                      "vat_groups":[{"rate":taux,"base":ht,"vat":tva}]}}
        def entry(e,source,journal):
            return [e,e,journal,"2026","",JOUR,JOUR,"","","REF-"+e,"validee","","",source,"","","","",""]
        def line(e,idx,compte,base,tva,taux,nature):
            return [e+"-"+idx,e,1,compte,"","",tva if nature=="deductible" else "0",
                    tva if nature=="collectee" else "0",nature,taux,base]
        valeurs=[("A","vente1",True,2,2000,10000,2000,"445710"),
                 ("B","vente2",True,1,1000,30000,3000,"445710"),
                 ("C","achat1",False,1,2000,10000,2000,"445620"),
                 ("D","achat2",False,2,1000,4000,400,"445660"),
                 ("E","vente3",True,1,500,70000,3500,"445710")]
        docs={src:doc(src,vente,categorie,taux/100,base/100,tva/100)
              for _,src,vente,categorie,taux,base,tva,_ in valeurs}
        docs["en-retard"]=doc("en-retard",True,1,20,19,3.8)
        ent=[entry(e,src,"VE" if v else "AC") for e,src,v,*_ in valeurs]
        raw=[line(e,"0",code,base,tva,taux,"collectee" if v else "deductible")
             for e,src,v,_,taux,base,tva,code in valeurs]
        raw.append(["RA-0","RA",1,"445660","","",0,900,"",0,0])
        ent.append(entry("RA","","OD"))
        other=entry("AV","autre-mois","AC")
        other[5]=other[6]="2026-02-28"
        ent.append(other)
        raw.append(["AV-0","AV",1,"445660","","",48000,0,"deductible",2000,240000])
        raw.append(["RA-1","RA",2,"445510","","",47000,0,"",0,0])
        co={"country":"FR","zip":"44000"}
        rows={"exercices":[["2026","2026-01-01","2026-12-31","ouvert"]],"ecritures":ent,"lignes":raw}
        dossier=SimpleNamespace(company=co,
               settings={"exercise_start":"2026-01-01","exercise_end":"2026-12-31"},
               doc=docs.get,partner=lambda x:co,data={"documents":list(docs.values())})
        tv=TvaDeclaration(SimpleNamespace(lire=lambda *_:(1,{})),"test",SimpleNamespace(dossier=dossier))
        with patch("tva_declaration.ouvrir_livre",return_value=SimpleNamespace(rows=lambda k:rows.get(k,[]))):
            r=tv.lire({"format":"ca3","exigibilite":"debits","debut":"2026-03-01","fin":"2026-03-31",
                       "debits_confirmes_depuis":"2026-01-01"})
            caisse=tv.lire({"format":"ca3","exigibilite":"encaissements","debut":"2026-03-01","fin":"2026-03-31"})
        self.assertEqual(r["totaux"],{"collectee_centimes":8500,"deductible_centimes":2000,"solde_centimes":6500})
        self.assertEqual(caisse["totaux"]["collectee_centimes"],6500)
        self.assertEqual(r["base_ventes_classees_centimes"],110000)
        self.assertEqual([(x["taux_centiemes"],x["case"]) for x in r["ventes_par_taux"]],
                         [(2000,"08"),(1000,"9B"),(550,"09"),(210,"T6"),(500,None)])
        self.assertEqual(r["mouvements_4456"][1],
                         {"compte":"445660","debit_centimes":400,"credit_centimes":900,"variation_centimes":-500})
        self.assertEqual(len(r["mouvements_4456"]),2)
        self.assertEqual(r["tva_immobilisations_classee_centimes"],2000)
        self.assertEqual(len(r["achats_service_a_verifier"]),1)
        self.assertEqual(r["ventes_a_rapprocher"][0]["reference"],"en-retard")
        self.assertFalse(r["pret_au_depot"])


class FormulaireHTTP(unittest.TestCase):
    def setUp(self):
        fixture.HeritageAndDates.setUp(self)
    stop=fixture.HeritageAndDates.stop
    ask=fixture.HeritageAndDates.ask

    def test_configuration_et_periode_ca12(self):
        base="/api/compta/travail/"
        settings="/api/dossier/"
        ledger=self.server.store.lire(self.key,"compta")
        self.ask(settings+"exercice",{"start":"2025-01-01","end":"2025-12-31"})
        r=self.ask(base+"declarations")
        self.assertEqual(r["config"]["tva_exigibilite"],"indetermine")
        payload={"revision":r["revision"],"rubriques":["tva"],"tva_format":"ca12"}
        with self.assertRaises(HTTPError):
            self.ask(settings+"declarations-compta",{**payload,"tva_exigibilite":"debits"})
        self.ask(settings+"declarations-compta",{**payload,"tva_exigibilite":"encaissements"})
        t=self.ask(base+"preparer-tva?format=ca3&exigibilite=debits&debits_confirmes_depuis=2020-01-01")
        self.assertEqual((t["format"],t["exigibilite"],t["debut"],t["fin"]),
                         ("ca12","encaissements","2025-01-01","2025-12-31"))
        self.assertEqual(t["modele"]["intra"]["services_ventes"],"03")
        self.assertIsNone(t["modele"]["intra"]["acquisitions"])
        self.assertEqual(t["modele"]["taux"]["210"],"09")
        self.assertTrue(t["alertes"])
        self.assertFalse(t["pret_au_depot"])
        self.assertEqual(ledger,self.server.store.lire(self.key,"compta"))
