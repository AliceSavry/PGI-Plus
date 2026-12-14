"""Plan de base par taux, sans migration automatique des vrais dossiers."""
from urllib.error import HTTPError

import unittest
import test_tva_profils as fixture
from livre_comptable import creer_livre, ouvrir_livre
from plans_comptables import ACHATS_STANDARD, VENTES_STANDARD, TAUX_STANDARD, comptes_modele, profils_tva_modele


class TestPlanTVA(unittest.TestCase):
    def test_codes_et_profils(self):
        plan = comptes_modele("standard")
        profils = profils_tva_modele("standard", plan)
        self.assertEqual(set(profils), {a for a in plan if a.startswith(("6","7"))})
        for codes,prefix in ((ACHATS_STANDARD,"44566"),(VENTES_STANDARD,"44571")):
            for racine in codes:
                self.assertEqual(profils[racine], (racine,"sans-taux",0,""))
                for suffixe,taux,_ in TAUX_STANDARD:
                    code = racine + "0" + suffixe
                    self.assertIn(code,plan)
                    self.assertIn(prefix+suffixe,plan)
                    self.assertEqual(profils[code], (code,"taxe",taux,prefix+suffixe))
        for compte in ("4457120","4457110","4457155","4456620","4456610","4456655","445710","445660"):
            self.assertIn(compte,plan)
        for code in ("63","64","65","66","67","68","69","641","661","6811","616"):
            self.assertEqual(profils[code],(code,"sans-tva",0,""))
        for code in ("60","61","62","70","6037","607000","706000"):
            self.assertEqual(profils[code],(code,"sans-taux",0,""))
        for m in ("association","liberal","simplifie","vierge"):
            self.assertNotIn("4457120",comptes_modele(m))
            self.assertEqual(profils_tva_modele(m,comptes_modele(m)),{})

    def test_ajout_opt_in_sans_ecrasement_ni_reprise_auto(self):
        files={}
        book_id=creer_livre(files,"test",{"name":"PME fictive"},
                            {"debut":"2026-01-01","fin":"2026-12-31"},"vierge")
        livre=ouvrir_livre(files,book_id)
        livre.ajouter_compte("706020","Intitulé personnalisé", "ancien")
        livre.insert("tva_profils_comptes",[("706020","sans-tva",0,"")])
        livre.ajouter_compte("606010","Compte ancien sans profil", "ancien")
        livre.ajouter_compte("706000","Prestations de services", "ancien")
        livre.save()
        # Relire ne transforme ni les codes ni leurs profils.
        ancien=dict(files)
        self.assertEqual(ouvrir_livre(files,book_id).table("tva_profils_comptes")["706020"][1],"sans-tva")
        self.assertEqual(files,ancien)
        nombre=livre.ajouter_modele("standard")
        self.assertGreater(nombre,80)
        self.assertEqual(livre.table("comptes")["706020"][1],"Intitulé personnalisé")
        self.assertEqual(livre.table("tva_profils_comptes")["706020"],["706020","sans-tva","0",""])
        self.assertNotIn("606010",livre.table("tva_profils_comptes"))
        self.assertEqual(livre.table("tva_profils_comptes")["706000"],["706000","sans-taux","0",""])
        self.assertEqual(livre.table("tva_profils_comptes")["706010"],["706010","taxe","1000","4457110"])
        self.assertEqual(livre.ajouter_modele("standard"),0)
        self.assertFalse(livre.rows("ecritures"))


class TestSaisiePlanStandard(unittest.TestCase):
    setUp=fixture.ProfilsTVA.setUp
    stop=fixture.ProfilsTVA.stop
    ask=fixture.ProfilsTVA.ask
    cp=fixture.ProfilsTVA.cp

    def test_ventilation_six_comptes_sur_factures_mixtes(self):
        self.ask("/api/dossier/exercice",{"start":"2026-01-01","end":"2026-12-31"})
        self.cp("initialiser-plan",{"modele":"standard","revision":0})
        base={"id":"c"*32,"date":"2026-03-16","libelle":"Facture fictive","reference":"F-001"}
        for journal,famille,dest,tiers,sens,contre in (
            ("VE","706","44571","411000","credit","debit"),("AC","607","44566","401000","debit","credit"),
        ):
            lignes=[{"compte":famille+sub,sens:100} for sub in ("020","010","055")]+[{"compte":tiers,contre:0}]
            proposition=self.cp("proposer-tva-saisie",{**base,"journal":journal,"lignes":lignes})
            self.assertEqual(proposition["ttc"],33550)
            self.assertEqual({(l["compte"],l["taux"],l[sens]) for l in proposition["lignes"] if l.get("tva")},
                {(dest+"20",2000,2000),(dest+"10",1000,1000),(dest+"55",550,550)})
            with self.assertRaises(HTTPError): self.cp("proposer-tva-saisie",{**base,"journal":journal,
                "lignes":[{"compte":famille+"000",sens:100},{"compte":tiers,contre:0}]})
        self.assertEqual(self.server.store.lire(self.key,"compta-brouillard"),(0,None))
