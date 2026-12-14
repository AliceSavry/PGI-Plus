"""Contrôles des profils de TVA par compte, dans une entreprise fictive."""
import unittest
from urllib.error import HTTPError

import test_heritage_echeances as fixture
from livre_comptable import ouvrir_livre


class ProfilsTVA(unittest.TestCase):
    def setUp(self):
        fixture.HeritageAndDates.setUp(self)
    stop=fixture.HeritageAndDates.stop
    ask=fixture.HeritageAndDates.ask

    def cp(self, action, payload=None):
        return self.ask("/api/compta/travail/"+action,payload)

    def test_proposition_controlee_et_separee_du_journal(self):
        self.ask("/api/dossier/exercice",{"start":"2026-01-01","end":"2026-12-31"})
        book=self.cp("initialiser-plan",{"modele":"standard","revision":0})["dossier"]
        rv=lambda:self.server.store.lire(self.key,"compta")[0]
        crea=lambda code,mode,**extra:self.cp("enregistrer-compte",{"dossier":book,"revision":rv(),"compte":code,
                      "libelle":"Test fictif","actif":True,"tva_mode":mode,**extra})
        with self.assertRaises(HTTPError): crea("606999","")
        with self.assertRaises(HTTPError): crea("606999","taxe",tva_taux="20",tva_compte="445710")
        crea("606999","taxe",tva_taux="20",tva_compte="445660")
        crea("606998","taxe",tva_taux="10")
        crea("606997","non-deductible")
        def ligne(c,d=0,a=0):
            return {"compte":c,"debit":d,"credit":a}
        self.ask("/api/gestion/tiers",{"id":"F1","name":"Fournisseur fictif","kind":"supplier","epure_inherited":[]})
        fournisseur=next(a["id"] for a in self.server.ouvrir(self.key).partners if a["name"]=="Fournisseur fictif")
        payload={"id":"b"*32,"journal":"AC","date":"2026-03-16","libelle":"Facture fictive","reference":"F-001",
                 "lignes":[ligne("606999",100),ligne("606998",50),ligne("606997",30),{**ligne("401000"),"tiers":fournisseur}]}
        calc=self.cp("proposer-tva-saisie",payload)
        self.assertEqual(calc["ttc"],20500)
        self.assertEqual([(r["taux"],r["debit"],r["base"]) for r in calc["lignes"] if r.get("tva")],
                         [(1000,500,5000),(2000,2000,10000)])
        self.assertEqual(self.server.store.lire(self.key,"compta-brouillard"),(0,None))
        self.assertEqual(rv(),4)
        with self.assertRaises(HTTPError):
            self.cp("proposer-tva-saisie",{**payload,"journal":"BQ"})
        with self.assertRaises(HTTPError):
            self.cp("proposer-tva-saisie",{**payload,"gedon_import":"f"*64})
        with self.assertRaises(HTTPError):
            self.cp("proposer-tva-saisie",{**payload,"lignes":[*payload["lignes"],ligne("445660",10)]})
        confirmed={"confirme":True,"revision_livre":calc["revision_livre"],"empreinte":calc["empreinte"]}
        with self.assertRaises(HTTPError):
            self.cp("enregistrer",{**payload,"revision":0,"reference":"F-002","tva_confirmee":confirmed})
        draft=self.cp("enregistrer",{**payload,"revision":0,"tva_confirmee":confirmed})
        self.assertIn("brouillard",draft["message"])
        state=self.server.store.lire(self.key,"compta-brouillard")[1]["ecritures"][payload["id"]]
        self.assertEqual(state["lignes"],calc["lignes"])
        self.assertEqual(state["tva_saisie"]["ventilation"][2]["mode"],"non-deductible")
        ledger=ouvrir_livre(dict(self.server.store.lire(self.key,"compta")[1]["dossiers"]),book)
        self.assertFalse(ledger.rows("ecritures"))
        self.cp("valider",{"id":payload["id"],"revision":1,"revision_livre":rv(),"date_piece":"2026-03-16",
                           "auteur":"Valideur fictif","reference":"F-001","confirm":True})
        review=self.cp("preparer-tva?debut=2026-03-01&fin=2026-03-31")
        self.assertEqual(review["totaux"]["deductible_centimes"],0)
        self.assertFalse(any(c["compte"]=="706000" for c in review["comptes_sans_profil"]))
        self.assertEqual(sorted((r["taux_centiemes"],r["base_centimes"],r["statut"]) for r in review["lignes"] if r["compte"]=="445660"),
                         [(1000,5000,"a-verifier"),(2000,10000,"a-verifier")])

    def test_vente_override_attestee(self):
        self.ask("/api/dossier/exercice",{"start":"2026-01-01","end":"2026-12-31"})
        book=self.cp("initialiser-plan",{"modele":"standard","revision":0})["dossier"]
        payload={"id":"a"*32,"journal":"VE","date":"2026-03-16","libelle":"Vente fictive","reference":"V-1",
                 "lignes":[{"compte":"706000","credit":200},{"compte":"411000","debit":0}]}
        with self.assertRaises(HTTPError):
            self.cp("proposer-tva-saisie",payload)  # Compte générique : pas de TVA supposée.
        calc=self.cp("proposer-tva-saisie",{**payload,"tva_derogations":{"0":{"tva_mode":"taxe","tva_taux":"5,5"}}})
        self.assertEqual(calc["ttc"],21100)
        self.assertEqual((calc["lignes"][2]["compte"],calc["lignes"][2]["credit"]),("445710",1100))
        self.assertIn("dérogation",calc["ventilation"][0]["origine"])
        read=self.cp("plan-comptable")
        plan=next(c for c in read["rows"] if c["compte"]=="706000")
        self.assertEqual(plan["profil_tva"]["mode"],"sans-taux")  # Pas de modification du profil depuis la saisie.
