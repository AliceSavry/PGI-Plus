"""Recette HTTP Solution Plus sur un dossier fictif, sans données réelles."""
from urllib.error import HTTPError
from uuid import uuid4

import test_heritage_echeances as fixture
from compta_snapshot import journaux_existants
from livre_comptable import ouvrir_livre


class Numerotation(fixture.HeritageAndDates):
    test_inheritance_and_local_exceptions = None
    test_validity_due_date_and_validation = None

    def cp(self, action, payload=None):
        return self.ask("/api/compta/travail/" + action, payload)

    def ecriture(self, journal, reference, date):
        key = uuid4().hex
        state = self.cp("espace")
        self.cp("enregistrer", {"id":key,"revision":state["revision"],"journal":journal,
            "date":date,"libelle":"Opération fictive","reference":reference,
            "lignes":[{"compte":"625","debit":3.50},{"compte":"512000","credit":3.50}]})
        state = self.cp("espace")
        draft = next(e for e in state["ecritures"] if e["id"] == key)
        payload = {"id":key,"revision":state["revision"],"revision_livre":state["revision_livre"],
            "confirm":True,"date_piece":date,"reference":reference,"auteur":"Alice fictive"}
        return draft, self.cp("valider", payload)

    def test_journaux_et_reference_achat(self):
        self.cp("initialiser-plan", {"modele":"simplifie","revision":0})
        day = self.cp("espace")["debut"]
        __, ac1 = self.ecriture("AC","TICKET-PAP-1",day)
        __, ve1 = self.ecriture("VE","FACT-001",day)
        vente, ve2 = self.ecriture("VE","FACT-004",day)
        __, ac2 = self.ecriture("AC","TICKET-PAP-2",day)
        self.assertRegex(ac1["numeros"][0],r"^AC[0-9]+-000001$")
        self.assertRegex(ve1["numeros"][0],r"^VE[0-9]+-000001$")
        self.assertTrue(ac2["numeros"][0].endswith("-000002"))
        self.assertTrue(ve2["numeros"][0].endswith("-000002"))
        self.assertIn("FACT-001 → FACT-004", vente["avertissement_reference"])
        self.assertEqual(ve2["avertissements"],[vente["avertissement_reference"]])
        pieces = journaux_existants(self.server.store.lire(self.key,"compta")[1])[0]["ecritures"]
        month = day[2:7]
        self.assertEqual([(x["reference"],x.get("numero_piece_achat")) for x in pieces],
            [("TICKET-PAP-1",month+"-001"),("FACT-001",None),("FACT-004",None),("TICKET-PAP-2",month+"-002")])
        if self.cp("espace")["fin"][0:7]!=day[0:7]:
            year, month = map(int,day[:7].split("-"))
            next_day = f"{year+(month==12):04d}-{month%12+1:02d}-01"
            self.ecriture("AC","TICKET-MOIS",next_day)
            last = journaux_existants(self.server.store.lire(self.key,"compta")[1])[0]["ecritures"][-1]
            self.assertEqual(last["numero_piece_achat"],next_day[2:7]+"-001")

    def test_legacy_inchange_et_rupture_reelle_bloquee(self):
        self.cp("initialiser-plan", {"modele":"simplifie","revision":0})
        store = self.server.store
        def modification(fn):
            version, data = store.lire(self.key,"compta")
            files = dict(data["dossiers"])
            book = ouvrir_livre(files,"epure-"+self.key)
            fn(book)
            book.save()
            store.ecrire(self.key,"compta","",version,{**data,"dossiers":list(files.items())})
        def legacy(book):
            for i,_ in reversed(book.indexed("numerotation_journaux")):
                del book.lines[i]
        modification(legacy)
        day = self.cp("espace")["debut"]
        _, original = self.ecriture("AC","TICKET-ORIGINAL",day)
        self.assertRegex(original["numeros"][0],r"^[0-9]+-000001$")
        def missing(book):
            for i,_ in reversed(book.indexed("ecritures")):
                del book.lines[i]
        modification(missing)
        with self.assertRaises(HTTPError) as err:
            self.ecriture("AC","TICKET-BLOQUE",day)
        self.assertIn("a été validé mais manque au journal",err.exception.read().decode())
        self.assertEqual(len(self.cp("espace")["ecritures"]),1)


if __name__ == "__main__":
    import unittest
    unittest.main()
