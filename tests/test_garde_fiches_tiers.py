import unittest
from urllib.error import HTTPError

import test_heritage_echeances


class TestFichesTiers(unittest.TestCase):
    setUp = test_heritage_echeances.HeritageAndDates.setUp
    stop = test_heritage_echeances.HeritageAndDates.stop
    ask = test_heritage_echeances.HeritageAndDates.ask

    def fiche(self, id, name, kind="customer", **opts):
        return self.ask("/api/gestion/tiers",dict(id=id,name=name,kind=kind,**opts))

    def test_code_existant_ne_modifie_pas_la_fiche(self):
        self.fiche("C-TEST","Érise Démo")
        for kind in ("customer","supplier"):
            with self.assertRaises(HTTPError) as error:
                self.fiche(" c-test ","Écrasement",kind)
            self.assertIn("déjà utilisé",error.exception.read().decode())
        actual=self.ask("/api/gestion/fiche-tiers?id=C-TEST")
        self.assertEqual((actual["name"],actual["kind"]),("Érise Démo","customer"))
        self.fiche("C-TEST","Érise Formations Démo",partner_id="C-TEST")
        self.assertEqual(self.ask("/api/gestion/fiche-tiers?id=C-TEST")["name"],"Érise Formations Démo")

    def test_homonyme_demande_un_choix_explicite(self):
        self.fiche("C-TEST","Érise Démo")
        warning=self.fiche("C-TEST2","  erise   DÉMO ")
        self.assertEqual(warning["homonymes"],[dict(id="C-TEST",name="Érise Démo")])
        with self.assertRaises(HTTPError):
            self.ask("/api/gestion/fiche-tiers?id=C-TEST2")
        self.assertIn("homonymes",self.fiche("C-TEST2","Erise démo",confirmer_homonymes=["Mauvaise fiche"]))
        self.assertEqual(self.fiche("C-TEST2","Erise démo",confirmer_homonymes=["C-TEST"])["id"],"C-TEST2")


if __name__ == "__main__":
    unittest.main()
