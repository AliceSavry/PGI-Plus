import csv
import io
import unittest
from urllib.error import HTTPError

import test_heritage_echeances as fixture
from import_csv_compta import COLONNES


class ImportBrouillardCsvTest(unittest.TestCase):
    setUp=fixture.HeritageAndDates.setUp
    stop=fixture.HeritageAndDates.stop
    ask=fixture.HeritageAndDates.ask

    def init(self):
        day=self.server.ouvrir(self.key).settings["exercise_start"]
        book=self.cp("initialiser-plan",{"modele":"standard","revision":0})["dossier"]
        self.cp("enregistrer-auxiliaire",dict(dossier=book,revision=1,compte="C-DEMO",
                libelle="Client fictif",type="client",general="411000",actif=True))
        return day

    def cp(self, action, payload=None):
        return self.ask("/api/compta/travail/"+action,payload)

    def csv(self,*rows):
        f=io.StringIO()
        out=csv.writer(f,delimiter=";")
        out.writerow(COLONNES)
        out.writerows(rows)
        return f.getvalue()

    def line(self,day,j,ref,account,d=0,c=0,t=""):
        return (day,j,ref,"Démo "+ref,account,t,"",d,c)

    def bank(self,day,ref="DEMO-BQ-1"):
        return [self.line(day,"BQ",ref,"512000","32,91"),
            self.line(day,"BQ",ref,"411000",0,20,"C-DEMO"),
            self.line(day,"BQ",ref,"411000",0,"12.91","C-DEMO")]

    def error(self,route,value,needle):
        with self.assertRaises(HTTPError) as err:
            self.cp(route,value)
        self.assertIn(needle,err.exception.read().decode())

    def test_controle_groupement_ouverture_banque_reessai(self):
        day=self.init()
        value=self.csv(self.line(day,"AN","DEMO-AN","512000","115.35"),
                       self.line(day,"AN","DEMO-AN","101",0,"115.35"),*self.bank(day))
        preview=self.cp("apercu-csv",{"csv":value})
        self.assertEqual((preview["ecritures"],preview["lignes"],preview["debit"],preview["credit"]),(2,5,14826,14826))
        self.assertEqual(self.cp("espace")["ecritures"],[])
        payload={"csv":value,"empreinte":preview["empreinte"]}
        self.error("importer-csv",payload,"Confirmez")
        self.assertEqual(self.cp("importer-csv",payload|{"confirm":True})["nombre"],2)
        drafts=self.cp("espace")
        self.assertTrue(all(d["import_csv"] for d in drafts["ecritures"]))
        from compta_snapshot import journaux_existants
        _, snapshot=self.server.store.lire(self.key,"compta")
        self.assertEqual(journaux_existants(snapshot)[0]["ecritures"],[])
        self.error("importer-csv",payload|{"confirm":True},"Référence déjà")
        self.assertEqual(len(self.cp("espace")["ecritures"]),2)
        self.cp("valider-lot",{"auteur":"Démo","revision":drafts["revision"],
               "revision_livre":drafts["revision_livre"],"confirm":True,
               "ecritures":[{"id":e["id"],"date_piece":day,"reference":"Ne remplace pas"} for e in drafts["ecritures"]]})
        self.assertEqual(self.cp("espace")["ecritures"],[])
        self.error("apercu-csv",{"csv":value},"Référence déjà")
        _, snapshot=self.server.store.lire(self.key,"compta")
        entries=journaux_existants(snapshot)[0]["ecritures"]
        self.assertEqual([(e["reference"],e["origine"]) for e in entries],
                         [("DEMO-AN","import_csv"),("DEMO-BQ-1","import_csv")])

    def test_rejet_tout_le_lot(self):
        day=self.init()
        deb,cr=self.line(day,"OD","DEMO-OD","606000",10), self.line(day,"OD","DEMO-OD","512000",0,5)
        self.error("apercu-csv",{"csv":self.csv(*self.bank(day),deb,cr)},"équilibrée")
        self.error("apercu-csv",{"csv":self.csv(*self.bank(day),deb,self.line(day,"OD","DEMO-OD","999000",0,10))},"999000")
        self.error("apercu-csv",{"csv":self.csv(*self.bank(day),self.line(day,"OD","DEMO-OD","606000","0,100"),cr)},"deux décimales")
        missing=self.bank(day)
        missing[1]=self.line(day,"BQ","DEMO-BQ-1","411000",0,20,"AUTRE")
        self.error("apercu-csv",{"csv":self.csv(*missing)},"doit être actif")
        self.error("apercu-csv",{"csv":self.csv(*self.bank("2010-01-01"))},"hors de l’exercice")
        self.error("apercu-csv",{"csv":self.csv(*self.bank(day),*self.bank(day))},"bloc sont répétées")
        self.assertEqual(self.cp("espace")["ecritures"],[])

    def test_apercu_perime_et_bancaire_par_gestion(self):
        day=self.init()
        a=self.csv(*self.bank(day,"DEMO-A"))
        b=self.csv(*self.bank(day,"DEMO-B"))
        pa,pb=[self.cp("apercu-csv",{"csv":c}) for c in (a,b)]
        self.cp("importer-csv",{"csv":b,"empreinte":pb["empreinte"],"confirm":True})
        self.error("importer-csv",{"csv":a,"empreinte":pa["empreinte"],"confirm":True},"Refaites l’aperçu")
        self.assertEqual([d["reference"] for d in self.cp("espace")["ecritures"]],["DEMO-B"])


if __name__=="__main__":
    unittest.main()
