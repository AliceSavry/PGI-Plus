
import copy
from urllib.error import HTTPError
import test_heritage_echeances as fixture


class TestReglementCorrige(fixture.HeritageAndDates):
    test_inheritance_and_local_exceptions=None
    test_validity_due_date_and_validation=None
    test_conditions_partagees_brouillons_et_factures_validees=None
    test_parametres_dossier_synchronises=None
    test_releve_bancaire_pointage_et_ecriture_manquante=None

    def test_virement_ventile_repris_une_seule_fois(self):
        def cp(route,value=None):
            return self.ask("/api/compta/travail/"+route,value)
        book=cp("initialiser-plan",{"revision":0,"modele":"simplifie"})["dossier"]
        cp("enregistrer-compte",{"dossier":book,"revision":1,"compte":"512123","libelle":"Banque fictive","actif":True})
        self.ask("/api/gestion/tiers",{"id":"C1","name":"Client fictif","kind":"customer","epure_inherited":[]})
        d=self.server.ouvrir(self.key)
        when=d.settings["exercise_start"]
        d.commitments.extend([{"id":"E1","kind":"customer","partner_id":"C1","doc_number":"FA-1","due_date":when,
                               "amount":100.0,"paid":0.0,"remaining":100.0},
                              {"id":"E2","kind":"customer","partner_id":"C1","doc_number":"FA-2","due_date":when,
                               "amount":80.0,"paid":0.0,"remaining":80.0}])
        self.assertTrue(d.record_payment(["E1","E2"],120,mode="Virement",date=when,save=False)[0])
        d.save()
        row=d.data["settlements"][0]
        sid=row["id"]
        self.assertEqual([x["amount"] for x in row["allocations"]],[100,20])
        before=copy.deepcopy(row)
        before_dues=copy.deepcopy(d.commitments)
        get=lambda:self.ask("/api/gestion/fiche-reglement?id="+sid)
        current=get()
        self.assertFalse(current["verrou"])
        self.assertNotIn(sid,[r["source"] for r in cp("espace")["propositions"]])
        edit={"id":sid,"revision":current["revision"],"revision_compta":current["revision_compta"],"mode":"Virement",
              "treasury_account":"512123","bank":"","reference":"VIR-FICTIF"}
        with self.assertRaises(HTTPError): self.ask("/api/gestion/corriger-reglement",{**edit,"treasury_account":"706000"})
        self.ask("/api/gestion/corriger-reglement",edit)
        after=get()["reglement"]
        for field in ("allocations","date","amount","due_date","id","kind"):
            self.assertEqual(after[field],before[field])
        self.assertEqual(self.server.ouvrir(self.key).commitments,before_dues)
        self.assertEqual([x["remaining"] for x in before_dues],[0,60])
        self.assertEqual(after["treasury_account"],"512123")
        source=[r for r in cp("espace")["propositions"] if r["source"]==sid]
        self.assertEqual(len(source),1)
        cp("reprendre",{"sources":[sid],"revision":0})
        refreshed=cp("espace")
        self.assertEqual(len(refreshed["ecritures"]),1)
        self.assertEqual(len(cp("espace")["ecritures"]),1)
        self.assertFalse(cp("espace")["propositions"])
        draft=refreshed["ecritures"][0]
        self.assertEqual(next(l for l in draft["lignes"] if l["debit"])["compte"],"512123")
        self.assertEqual(sum(l["debit"]-l["credit"] for l in draft["lignes"]),0)
        cp("valider",{"id":draft["id"],"revision":refreshed["revision"],"revision_livre":refreshed["revision_livre"],
                       "version_gestion":draft["version_gestion"],"date_piece":when,"auteur":"Fictif","confirm":True})
        current=get()
        self.assertIn("journal comptable",current["verrou"])
        with self.assertRaises(HTTPError): self.ask("/api/gestion/corriger-reglement",{**edit,"revision":current["revision"],
                                                                                      "revision_compta":current["revision_compta"]})
        self.assertEqual(get()["reglement"],after)
