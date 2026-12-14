
"""Acceptance tests against the local suite, using a fresh synthetic dossier."""
import copy
from urllib.error import HTTPError

import test_heritage_echeances as fixture
from compta_snapshot import journaux_existants


class Corrections(fixture.HeritageAndDates):
    # Le socle fournit le serveur, sans dupliquer les tests familles/échéances.
    test_inheritance_and_local_exceptions=None
    test_validity_due_date_and_validation=None

    def test_import_correction_and_confirmed_backfeed(self):
        def compta(route, payload=None):
            return self.ask("/api/compta/travail/" + route, payload)
        book=compta("initialiser-plan",{"modele":"simplifie","revision":0})["dossier"]
        compta("enregistrer-compte",{"dossier":book,"revision":1,"compte":"706123","libelle":"Formation fictive B","tva_mode":"sans-tva","actif":True})
        self.ask("/api/gestion/tiers",{"id":"C1","name":"Client fictif","kind":"customer","epure_inherited":[]})
        for item, caption in (("TEST1","Article de la pièce"),("TEST2","Article sans rapport")):
            self.ask("/api/gestion/article",{"id":item,"caption":caption,"type":1,"account_service":"706000",
                     "sale_price_ht":100,"vat_rate":0,"epure_inherited":[]})
        d=self.server.ouvrir(self.key)
        when=compta("espace")["debut"]
        source=d.new_document(2,"C1",date=when,save=False)
        doc=d.doc(source)
        d.add_line_to_doc(source,"TEST1",pu=100,qty=1,vat=0,save=False)
        doc.update({"validation_state":1,"number":"FA-TEST"})
        d.recalc(doc)
        d.save()
        stored=copy.deepcopy(doc)
        self.assertIn(source,[r["source"] for r in compta("espace")["propositions"]])
        compta("reprendre",{"revision":0,"sources":[source]})
        state=compta("espace")
        first=state["ecritures"][0]
        self.assertEqual(first["source"],source)
        payload={"id":first["id"],"revision":1,"revision_livre":2,
                 "comptes":["706123" if l["compte"]=="706000" else l["compte"] for l in first["lignes"]]}
        with self.assertRaises(HTTPError): compta("corriger-imputation",{**payload,"comptes":["706123"]*len(first["lignes"])})
        compta("corriger-imputation",payload)
        now=compta("espace")["ecritures"][0]
        self.assertEqual(now["source"],source)
        self.assertEqual(now["reference"],first["reference"])
        def other(row): return {k:v for k,v in row.items() if k!="compte"}
        self.assertEqual(list(map(other,first["lignes"])),list(map(other,now["lignes"])))
        self.assertIn("706123",[l["compte"] for l in now["lignes"]])
        request={"ancien":"706000","nouveau":"706123","ecriture":first["id"]}
        preview=compta("apercu-gestion",request)
        self.assertEqual(len(preview["reglages"]),1)
        self.assertIn("TEST1",preview["reglages"][0]["fiche"])
        global_preview=compta("apercu-gestion",{**request,"ecriture":""})
        for name in ("TEST1","TEST2"):
            self.assertTrue(any(f"Article {name} " in r["fiche"] for r in global_preview["reglages"]))
        get_item=lambda item: self.ask("/api/gestion/fiche-article?id="+item)
        self.assertEqual(get_item("TEST1")["account_service"],"706000")
        with self.assertRaises(HTTPError):
            compta("repercuter-gestion",{**request,"versions":preview["versions"],"confirm":False})
        with self.assertRaises(HTTPError):
            compta("repercuter-gestion",{**request,"versions":{**preview["versions"],"gestion":-1},"confirm":True})
        compta("repercuter-gestion",{**request,"versions":preview["versions"],"confirm":True})
        self.assertEqual(get_item("TEST1")["account_service"],"706123")
        self.assertEqual(get_item("TEST2")["account_service"],"706000")
        self.assertEqual(self.server.ouvrir(self.key).doc(source),stored)
        val={"id":first["id"],"revision":2,"revision_livre":2,"date_piece":when,"auteur":"Test fictif","confirm":True}
        compta("valider",val)
        entries=journaux_existants(self.server.store.lire(self.key,"compta")[1])[0]["ecritures"]
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]["document_source"],source)
        self.assertEqual(entries[0]["statut"],"validee")
        self.assertIn("706123",[l["compte"] for l in entries[0]["lignes"]])
        self.assertFalse(compta("espace")["propositions"])
        with self.assertRaises(HTTPError): compta("corriger-imputation",payload)
        plan_request={**request,"ecriture":""}
        preview=compta("apercu-gestion",plan_request)
        self.assertTrue(any("TEST2" in row["fiche"] for row in preview["reglages"]))
        compta("repercuter-gestion",{**plan_request,"versions":preview["versions"],"confirm":True})
        self.assertEqual(get_item("TEST2")["account_service"],"706123")
        self.assertEqual(self.server.ouvrir(self.key).doc(source),stored)
        self.assertEqual(journaux_existants(self.server.store.lire(self.key,"compta")[1])[0]["ecritures"],entries)
        self.assertFalse(compta("apercu-gestion",plan_request)["reglages"])
