import base64
import hashlib
from urllib.parse import urlencode
from pathlib import Path
from urllib.error import HTTPError
from uuid import uuid4

import test_heritage_echeances as fixture


class TestCoffreGedon(fixture.HeritageAndDates):
    test_inheritance_and_local_exceptions=None
    test_validity_due_date_and_validation=None
    test_conditions_partagees_brouillons_et_factures_validees=None
    test_parametres_dossier_synchronises=None
    test_releve_bancaire_pointage_et_ecriture_manquante=None
    test_autres_formats_csv_et_correction_du_format=None
    test_changement_compte_prestation_apres_validation_de_la_facture=None
    test_releve_multiligne_avec_preambule=None

    def facture(self, date, tail=""):
        day,month,year=date.split("-")[::-1]
        lignes=["BUREAU FICTIF","Facture N ABC-2026-001",f"Date facture {day}/{month}/{year}",
                "Total HT 100,00","Total TVA 20,00","Total TTC 120,00",tail]
        flux="\n".join(f"BT ({l}) Tj ET" for l in lignes if l)
        return ("%%PDF-1.4\n6 0 obj\n<< /Length %d >>\nstream\n%s\nendstream\nendobj\n%%%%EOF\n"%(len(flux)+1,flux)).encode()

    def test_import_compta_review_validate_same_original(self):
        gardez=lambda route,body=None:self.ask("/api/gedon/"+route,body)
        cp=lambda route,body=None:self.ask("/api/compta/travail/"+route,body)
        cp("initialiser-plan",{"revision":0,"modele":"simplifie"})
        form={"revision":1,"dossier":"epure-"+self.key,"type":"fournisseur","compte":"FICTIF1",
              "libelle":"Bureau fictif","general":"401000","actif":True}
        aux=cp("enregistrer-auxiliaire",form)["compte"]
        original=self.facture(cp("espace")["debut"])
        original_sha=hashlib.sha256(original).hexdigest()
        payload=dict(nom="fictive.pdf",nature="facture",content=base64.b64encode(original).decode())
        self.assertEqual(gardez("deposer",payload)["piece"]["id"],original_sha)
        self.assertTrue(gardez("deposer",{**payload,"nom":"autre-nom.pdf"})["reprise"])
        self.assertEqual(len(gardez("pieces")),1)
        analyse=gardez("analyser",{"id":original_sha})
        self.assertEqual(analyse["mode"],"Texte du PDF")
        self.assertEqual([analyse[name] for name in ("amount_ht","vat_amount","amount_ttc")],[100.0,20.0,120.0])
        self.assertEqual(analyse["invoice_number"],"ABC-2026-001")
        self.assertEqual(cp("espace")["ecritures"],[])
        self.assertEqual(self.ask("/api/journaux")[0]["ecritures"],[])
        second=self.server.ajouter("Isolation fictive")
        with self.assertRaises(HTTPError) as e:
            self.opener.open(self.origin+"/d/"+second+"/api/gedon/original?id="+original_sha,timeout=10)
        self.assertEqual(e.exception.code,404)
        with self.assertRaises(HTTPError) as e:
            gardez("deposer",dict(nom="facture.pdf",nature="facture",path="/tmp/ref.pdf"))
        self.assertEqual(e.exception.code,400)
        id=uuid4().hex
        cp("enregistrer",{"id":id,"revision":0,"journal":"AC","date":analyse["date"],"libelle":"Test fictif GED",
           "reference":analyse["invoice_number"],"gedon_import":original_sha,"lignes":[{"compte":"606000","debit":100},
           {"compte":"445660","debit":20},{"compte":"401000","credit":120,"tiers":aux}]})
        self.assertEqual(gardez("liaison?id="+original_sha),{"brouillard":id})
        self.assertEqual(self.ask("/api/journaux")[0]["ecritures"],[])
        other=self.facture(analyse["date"],"Autre numérisation")
        duplicate=gardez("deposer",{**payload,"content":base64.b64encode(other).decode()})["piece"]["id"]
        self.assertNotEqual(duplicate,original_sha)
        self.assertTrue(any("Doublon possible" in v for v in gardez("analyser",{"id":duplicate})["warnings"]))
        annex=gardez("deposer",{**payload,"nature":"declaration","nom":"declaration.pdf",
             "content":base64.b64encode(b"%PDF-1.4\n% synthetic declaration only\n%%EOF\n").decode()})["piece"]["id"]
        self.assertEqual(gardez("analyser",{"id":annex})["mode"],"pièce seule")
        cp("joindre-gedon",{"id":id,"revision":1,"gedon_version":annex})
        self.assertEqual(cp("espace")["ecritures"][0]["gedon_pieces"],[original_sha,annex])
        val={"id":id,"revision":2,"revision_livre":2,"date_piece":analyse["date"],
             "reference":analyse["invoice_number"],"auteur":"Valideur fictif"}
        with self.assertRaises(HTTPError):
            cp("valider",{**val,"confirm":False})
        try:
            cp("valider",{**val,"confirm":True})
        except HTTPError as exc:
            self.fail(exc.read().decode())
        row=self.ask("/api/journaux")[0]["ecritures"][0]
        self.assertEqual(row["gedon_pieces"],[original_sha,annex])
        self.assertEqual(gardez("liaison?id="+original_sha)["validee"],["epure-"+self.key,row["id"]])
        self.assertEqual(cp("espace")["ecritures"],[])
        with self.opener.open(self.origin+self.base+"/api/gedon/original?id="+original_sha,timeout=10) as r:
            self.assertEqual(r.headers["Cache-Control"],"no-store")
            self.assertEqual(r.read(),original)
        with self.server.store.connexion() as db:
            pins={row[0]:row[1:] for row in db.execute("SELECT version, racine, format FROM gedon_originaux WHERE dossier=?",(self.key,))}
            self.assertEqual(len(pins),3)
            self.assertNotIn("original",[column[1] for column in db.execute("PRAGMA table_info(gedon_originaux)")])
        root,ext=pins[original_sha]
        path=Path(root)/"originaux-solution-plus"/self.key/(original_sha+ext)
        self.assertEqual(path.read_bytes(),original)
        self.assertNotIn(payload["content"],str(self.server.store.lire(self.key,"compta")[1]))



    def test_memoire_imputation_validation_achat_fournisseur(self):
        gardez=lambda route,body=None:self.ask("/api/gedon/"+route,body)
        cp=lambda route,body=None:self.ask("/api/compta/travail/"+route,body)
        cp("initialiser-plan",{"revision":0,"modele":"simplifie"})
        aux=cp("enregistrer-auxiliaire",{"revision":1,"dossier":"epure-"+self.key,"type":"fournisseur",
             "compte":"AMZ1","libelle":"AMAZON FICTIF","general":"401000","actif":True})["compte"]
        day=cp("espace")["debut"]
        fr="/".join(day.split("-")[::-1])
        def ingest(number,description):
            rows=["AMAZON FICTIF",f"Facture N {number}",f"Date facture {fr}","Designation Quantite Prix Total",
                  f"{description} 2 50,00 100,00","Total HT 100,00","Total TVA 20,00","Total TTC 120,00"]
            flux="\n".join(f"BT ({l}) Tj ET" for l in rows)
            raw=("%%PDF-1.4\n6 0 obj\n<< /Length %d >>\nstream\n%s\nendstream\nendobj\n%%%%EOF\n"%(len(flux)+1,flux)).encode()
            piece=gardez("deposer",{"nom":number+".pdf","content":base64.b64encode(raw).decode()})["piece"]["id"]
            return piece,gardez("analyser",{"id":piece}),raw
        def askmemo(ref,category="Crayons tableau blanc", vendor=aux):
            return cp("suggestion-gedon",{"piece":ref,"nature":category,"tiers":vendor})
        def brouillard(piece,name,code):
            s=cp("espace")
            id=uuid4().hex
            cp("enregistrer",{"id":id,"revision":s["revision"],"journal":"AC","date":day,"libelle":"Test fictif mémoire",
               "reference":name,"gedon_import":piece,"gedon_nature":"Crayons tableau blanc","gedon_memoriser":True,
               "lignes":[{"compte":code,"debit":100},{"compte":"445660","debit":20},{"compte":"401000","credit":120,"tiers":aux}]})
            return id
        def valider(id,name):
            s=cp("espace")
            vp={"id":id,"revision":s["revision"],"revision_livre":s["revision_livre"],"date_piece":day,
                "reference":name,"auteur":"Valideur fictif","confirm":True}
            result=cp("valider",vp)
            with self.assertRaises(HTTPError): cp("valider",vp)
            return result["numeros"][0]
        first,one,_=ingest("AMZ-0001","Crayons tableau blanc")
        self.assertEqual(one["nature_lue"],"Crayons tableau blanc")
        self.assertEqual(one["tiers_propose"],aux)
        self.assertEqual(one["imputation"],{})
        first_id=brouillard(first,"AMZ-0001","606000")
        second,two,raw=ingest("AMZ-0002","CRAYONS TABLEAU BLANC")
        self.assertEqual(two["imputation"],{})
        self.assertEqual(askmemo(second),{})
        numero=valider(first_id,"AMZ-0001")
        second_read=gardez("analyser",{"id":second})
        self.assertEqual(second_read["imputation"]["compte"],"606000")
        self.assertEqual(second_read["imputation"]["numero"],numero)
        self.assertEqual(second_read["imputation"]["reference"],"AMZ-0001")
        self.assertEqual(second_read["imputation"]["precedents"],1)
        pin=gardez("deposer",{"nom":"amazon-siret-autre.pdf","nature":"facture","content":base64.b64encode(
             b"%PDF-1.4\n6 0 obj\n<< /Length 200 >>\nstream\nBT (AMAZON FICTIF) Tj ET\n"
             b"BT (SIRET 123 456 789 00012) Tj ET\nBT (Facture N AMZ-9999) Tj ET\n"
             b"BT (Designation Quantite Prix Total) Tj ET\nBT (Crayons tableau blanc 2 50,00 100,00) Tj ET\n"
             b"BT (Total HT 100,00) Tj ET\nBT (Total TVA 20,00) Tj ET\nBT (Total TTC 120,00) Tj ET\nendstream\nendobj\n%%EOF\n"
             ).decode()})["piece"]["id"]
        unconfirmed=gardez("analyser",{"id":pin})
        self.assertEqual(unconfirmed["supplier_siret"],"12345678900012")
        self.assertNotIn("tiers_propose",unconfirmed)
        self.assertEqual(unconfirmed["imputation"],{})
        self.assertEqual(askmemo(second,"Crayons tableau-blanc")["compte"],"606000")
        self.assertEqual(askmemo(second,""),{})
        self.assertEqual(askmemo(second,"Crayons tableau blanc","PAS-UN-FOURNISSEUR"),{})
        machine,computer,_=ingest("AMZ-0003","Ordinateur portable")
        self.assertEqual(computer["imputation"],{})
        other=self.server.ajouter("Dossier fictif sans historique")
        previous_base=self.base
        try:
            self.base="/d/"+other
            p=gardez("deposer",{"nom":"AUTRE.pdf","content":base64.b64encode(raw).decode()})["piece"]["id"]
            isolated=gardez("analyser",{"id":p})
            self.assertEqual(isolated["imputation"],{})
        finally:
            self.base=previous_base
        # Une autre réservation de compte dans un brouillard ne change pas encore la suggestion.
        x=brouillard(second,"AMZ-0002","611000")
        self.assertEqual(askmemo(second)["compte"],"606000")
        n2=valider(x,"AMZ-0002")
        third,unresolved,_=ingest("AMZ-0004","Crayons tableau blanc, lot de 8")
        self.assertEqual(askmemo(third)["etat"],"conflit")
        self.assertNotIn("compte",unresolved["imputation"])
        self.assertEqual(unresolved["imputation"]["etat"],"conflit")
        # Une extourne validée n'est pas une nouvelle leçon et retire le précédent neutralisé.
        s=cp("espace")
        original=next(r for r in self.ask("/api/journaux")[0]["ecritures"] if r["numero"]==n2)
        cp("extourner",{"revision":s["revision"],"id":original["id"],"date":day,"motif":"Test d'annulation fictif"})
        valider("extourne:"+original["id"],"EXT-AMZ-0002")
        self.assertEqual(askmemo(third)["compte"],"606000")

    def test_auto_word_excel_racine_persistante(self):
        gardez=lambda route,body=None:self.ask("/api/gedon/"+route,body)
        root=Path(self.server.store.path).parent
        target=(root/"GED fictive").resolve()
        target.mkdir()
        state=gardez("parametres")
        self.assertEqual(state["mode"],"solution")
        with self.assertRaises(HTTPError):
            gardez("parametres",dict(revision=state["revision"],mode="gedon",racine="dossier relatif"))
        with self.assertRaises(HTTPError):
            gardez("parametres",dict(revision=state["revision"],mode="gedon",racine="/etc"))
        config=gardez("parametres",dict(revision=state["revision"],mode="gedon",racine=str(target)))
        self.assertEqual(config["racine_active"],str(target))
        facts=Path(__file__).parent/"fixtures-gedon"
        docs={}
        for ext,storage in (("docx","gedon"),("xlsx","solution")):
            raw=(facts/("fictive."+ext)).read_bytes()
            p=gardez("deposer",dict(nom="Facture."+ext,content=base64.b64encode(raw).decode(),nature="auto",stockage=storage))["piece"]
            self.assertEqual(p["stockage"],storage)
            sha=hashlib.sha256(raw).hexdigest()
            self.assertEqual(p["id"],sha)
            dest=(target if storage=="gedon" else root.resolve()/"gedon-coffre")/"originaux-solution-plus"/self.key/(sha+"."+ext)
            self.assertEqual(dest.read_bytes(),raw)
            r=gardez("analyser",{"id":sha})
            self.assertEqual([r[k] for k in ("mode","invoice_number","date","amount_ht","vat_amount","amount_ttc")],
                ["Texte du document Office","TEST-042","2026-12-10",100.0,20.0,120.0])
            self.assertEqual(r["piece"]["nature"],"facture")
            docs[ext]=(sha,raw)
        # Reconfigurer le dépôt n'altère ni l'original ni sa référence.
        other=(root/"Nouveau coffre fictif").resolve()
        other.mkdir()
        gardez("parametres",dict(revision=config["revision"],mode="gedon",racine=str(other)))
        sha,raw=docs["docx"]
        with self.opener.open(self.origin+self.base+"/api/gedon/original?"+urlencode({"id":sha}),timeout=10) as r:
            self.assertIn("attachment",r.headers["Content-Disposition"])
            self.assertEqual(r.read(),raw)
        identical=gardez("deposer",dict(nom="Copie.docx",content=base64.b64encode(raw).decode(),nature="autre"))
        self.assertTrue(identical["reprise"])
        self.assertFalse((other/"originaux-solution-plus").exists())
        self.assertEqual(self.ask("/api/compta/travail/espace")["ecritures"],[])
        moved=target.with_name("GED fictive débranchée")
        target.rename(moved)
        with self.assertRaises(HTTPError) as exc:
            self.opener.open(self.origin+self.base+"/api/gedon/original?id="+sha,timeout=10)
        self.assertEqual(exc.exception.code,404)
        self.assertFalse((other/"originaux-solution-plus").exists())
