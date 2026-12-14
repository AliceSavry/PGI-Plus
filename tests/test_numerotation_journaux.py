"""Recette HTTP Solution Plus sur un dossier fictif, sans données réelles."""
import json
from pathlib import Path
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

    def test_retrait_migre_confirme_sans_reutilisation_ni_saut_inconnu(self):
        self.cp("initialiser-plan", {"modele":"simplifie","revision":0})
        store=self.server.store
        def modification(fn):
            version,data=store.lire(self.key,"compta")
            files=dict(data["dossiers"])
            book=ouvrir_livre(files,"epure-"+self.key)
            result=fn(book)
            book.save()
            store.ecrire(self.key,"compta","",version,{**data,"dossiers":list(files.items())})
            return result
        def legacy(book):
            for i,_ in reversed(book.indexed("numerotation_journaux")):
                del book.lines[i]
        modification(legacy)
        day=self.cp("espace")["debut"]
        _, test=self.ecriture("VE","FACT-TEST",day)
        _, keep=self.ecriture("VE","FACT-ORIGINALE",day)
        missing=test["numeros"][0]
        def retirer(book, missing=missing):
            orig=next(row for row in book.rows("ecritures") if row[1]==missing)
            idx=[i for i,row in book.indexed("lignes") if row[1]==orig[0]]
            idx.extend(i for i,row in book.indexed("ecritures") if row[0]==orig[0])
            for i in sorted(idx,reverse=True):del book.lines[i]
            book.audit("retrait_facture_test",missing,"FACT-TEST · CLIENT-FICTIF · bac à sable uniquement · empreinte "+"a"*64,"Test")
            return book.rows("audit")[-1][8]
        signature=modification(retirer)
        marker=Path(store.path).parent/"sequence-test-locale.json"
        marker.write_text(json.dumps({"base_bac_a_sable":str(marker.parent/"bac-a-sable"/"solution-plus.sqlite3"),"dossier":self.key,"signatures":{missing:signature}}))
        state=self.cp("espace")
        self.assertIn(missing,state["controle_sequence"][0]["retraits_migres"])
        self.assertTrue(state["controle_sequence"][0]["confirmation_requise"])
        id=uuid4().hex
        self.cp("enregistrer",{"id":id,"revision":state["revision"],"journal":"AC","date":day,"libelle":"Parking fictif",
            "reference":"TICKET-3","lignes":[{"compte":"625","debit":3.50},{"compte":"512000","credit":3.50}]})
        state=self.cp("espace")
        payload={"id":id,"revision":state["revision"],"revision_livre":state["revision_livre"],
                 "date_piece":day,"reference":"TICKET-3","confirm":True,"auteur":"Valideur fictif"}
        with self.assertRaises(HTTPError) as err:self.cp("valider",payload)
        self.assertIn("Confirmez l’avertissement",err.exception.read().decode())
        self.assertEqual(self.cp("espace")["revision_livre"],state["revision_livre"])
        # Une empreinte incorrecte ne devient pas confirmable.
        saved=marker.read_text()
        marker.write_text(saved.replace(signature,"b"*64))
        with self.assertRaises(HTTPError) as err:self.cp("valider",{**payload,"confirm_retraits_migres":True})
        self.assertIn("manque au journal",err.exception.read().decode())
        marker.write_text(saved)
        actual=self.cp("valider",{**payload,"confirm_retraits_migres":True})
        self.assertTrue(actual["numeros"][0].endswith("-000003"))
        _,data=store.lire(self.key,"compta")
        book=ouvrir_livre(dict(data["dossiers"]),"epure-"+self.key)
        rows=book.rows("ecritures")
        self.assertEqual([r[1] for r in rows],[keep["numeros"][0],actual["numeros"][0]])
        self.assertEqual(rows[-1][9],"TICKET-3")
        self.assertEqual(len([r for r in book.rows("audit") if r[4]=="confirmation_retraits_migres"]),1)
        self.assertFalse(self.cp("espace")["controle_sequence"][0]["confirmation_requise"])
        _, suivante=self.ecriture("AC","TICKET-4",day)
        self.assertTrue(suivante["numeros"][0].endswith("-000004"))
        _,data=store.lire(self.key,"compta")
        book=ouvrir_livre(dict(data["dossiers"]),"epure-"+self.key)
        self.assertEqual(len([r for r in book.rows("audit") if r[4]=="confirmation_retraits_migres"]),1)
        marker.write_text(saved.replace(signature,"b"*64))
        with self.assertRaises(HTTPError) as err:
            self.ecriture("AC","TICKET-5",day)
        self.assertIn("manque au journal",err.exception.read().decode())
        marker.write_text(saved)
        nouvelle_rupture = suivante["numeros"][0]
        autre_signature = modification(lambda book: retirer(book, nouvelle_rupture))
        manifeste = json.loads(saved)
        manifeste["signatures"][nouvelle_rupture] = autre_signature
        marker.write_text(json.dumps(manifeste))
        sequence = self.cp("espace")["controle_sequence"][0]
        self.assertCountEqual(sequence["retraits_migres"], [missing, nouvelle_rupture])
        self.assertTrue(sequence["confirmation_requise"])
        with self.assertRaises(HTTPError) as err:
            self.ecriture("AC","TICKET-6",day)
        self.assertIn("Confirmez l’avertissement",err.exception.read().decode())


if __name__ == "__main__":
    import unittest
    unittest.main()
