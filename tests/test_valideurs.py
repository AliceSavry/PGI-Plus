
from urllib.error import HTTPError
from uuid import uuid4
import test_heritage_echeances as fixture
from compta_snapshot import journaux_existants


class TestValideurs(fixture.HeritageAndDates):
    test_inheritance_and_local_exceptions=None
    test_validity_due_date_and_validation=None
    test_conditions_partagees_brouillons_et_factures_validees=None
    test_parametres_dossier_synchronises=None
    test_releve_bancaire_pointage_et_ecriture_manquante=None
    test_autres_formats_csv_et_correction_du_format=None
    test_changement_compte_prestation_apres_validation_de_la_facture=None
    test_releve_multiligne_avec_preambule=None

    def test_defaut_selection_et_trace(self):
        def cp(route,value=None):
            return self.ask("/api/compta/travail/"+route,value)
        def pd(route,value=None):
            return self.ask("/api/dossier/"+route,value)
        cp("initialiser-plan",{"revision":0,"modele":"simplifie"})
        pd("utilisateur",{"name":"Alice fictive"})
        self.assertEqual(cp("espace")["valideurs"],["Alice fictive"])
        rev=pd("parametres")["revision"]
        with self.assertRaises(HTTPError):
            pd("utilisateurs",{"revision":rev,"noms":["Alice fictive","ALICE FICTIVE"],"defaut":"Alice fictive"})
        with self.assertRaises(HTTPError):
            pd("utilisateurs",{"revision":rev,"noms":["Alice fictive"],"defaut":"Inconnu"})
        pd("utilisateurs",{"revision":rev,"noms":["Alice fictive","Comptable fictif"],"defaut":"Alice fictive"})
        self.assertEqual(cp("espace")["valideur"],"Alice fictive")
        self.assertEqual(pd("parametres")["utilisateurs"],["Alice fictive","Comptable fictif"])
        when=cp("espace")["debut"]
        id=uuid4().hex
        cp("enregistrer",{"id":id,"revision":0,"journal":"OD","date":when,"libelle":"Écriture fictive",
                          "lignes":[{"compte":"512000","debit":50},{"compte":"706000","credit":50}]})
        val={"id":id,"revision":1,"revision_livre":1,"confirm":True,"date_piece":when,"reference":"PJ-USERS"}
        with self.assertRaises(HTTPError): cp("valider",{**val,"auteur":"Inconnu"})
        cp("valider",{**val,"auteur":"Comptable fictif"})
        def book():
            return journaux_existants(self.server.store.lire(self.key,"compta")[1])[0]["ecritures"]
        self.assertEqual(book()[0]["valideur"],"Comptable fictif")
        saved=book()
        pd("utilisateurs",{"revision":pd("parametres")["revision"],"noms":["Alice fictive"],"defaut":"Alice fictive"})
        self.assertEqual(book(),saved)
