from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from solution_plus import Handler
from base_commune import BaseCommune
from declarations_compta import parametres_tva, utilisateur_configuration
from livre_comptable import creer_livre, ouvrir_livre
from tva_declaration import TvaDeclaration

KEY = "alice-va-test"
DAY = "2026-03-15"
PERIOD = {"debut": "2026-03-01", "fin": "2026-03-31"}


class FakeDossier:
    def __init__(self):
        self.data = {"documents": [], "settlements": [], "commitments": []}
        self.company = {"name":"Société test", "country":"FR", "zip":"44360"}
        self.settings = {"exercise_start":"2026-01-01","exercise_end":"2026-12-31"}
        self.partners = {"T": {"country":"FR","zip":"44000","territoriality":"France"}}

    def partner(self, ref):
        return self.partners.get(ref)

    def doc(self, ref):
        return next((d for d in self.data["documents"] if d["id"]==ref), None)


class TestTVAPreparation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = BaseCommune(Path(self.tmp.name)/"test.sqlite")
        self.store.nouveau(KEY, {})
        self.dossier = FakeDossier()
        self.dossier.revision = 1
        self.service = TvaDeclaration(self.store, KEY, SimpleNamespace(dossier=self.dossier))
        self.files = {}
        creer_livre(self.files, KEY, self.dossier.company,
                    {"debut":"2026-01-01","fin":"2026-12-31"}, "standard")
        self.book = ouvrir_livre(self.files,"epure-"+KEY)

    def refresh(self):
        self.book.save()
        rev,_ = self.store.lire(KEY,"compta")
        self.store.ecrire(KEY,"compta","",rev,{"format":"compta-plus/1","dossiers":list(self.files.items())})

    def add(self, ident, day=DAY, sale=True, category=1, mode="Débits", rate=20, base=1000,
            tagged=True, reverse="", status="validee", no_ligne=False, source=None):
        source=ident if source is None else source
        tax=base*rate/100
        doc = {"id":source,"number":"P-"+ident,"flow":"sale" if sale else "purchase","type":2 if sale else 23,
               "partner_id":"T","validation_state":1,"date":day,"delivery_date":day,"payment_received_date":day,
               "vat_regime":"Normal","operation_category":category,"vat_payment_mode":mode,
               "totals":{"vat":tax,"vat_groups":[{"rate":rate,"base":base,"vat":tax}]}}
        if source and not self.dossier.doc(source):
            self.dossier.data["documents"].append(doc)
        row = [ident, "2026-"+ident, "VE" if sale else "AC", "2026",day,day,day,day, ident,
               "P-"+ident,status,"gestion_plus","facture",source,"",source,1,reverse,"","","", "Alice","",""]
        self.book.insert("ecritures",[row])
        if not no_ligne:
            self.book.insert("lignes",[(
                "ligne-"+ident,ident,1,"445710" if sale else "445660","","TVA",
                0 if sale else int(tax*100), int(tax*100) if sale else 0,
                ("collectee" if sale else "deductible") if tagged else "aucune",
                int(rate*100),int(base*100),"","",
            )])
        return doc

    def vente_complete(self, ident, day=DAY, category=2, base=1000, rate=20):
        doc = self.add(ident,day=day,category=category,base=base,rate=rate)
        ttc = int(round(base*(100+rate)))
        doc["totals"].update(amount_ht=base,amount_ttc=ttc/100)
        self.book.insert("lignes",[
            ("ht-"+ident, ident, 2, "706100", "", "Prestation", 0, int(base*100), ""),
            ("tiers-"+ident, ident, 3, "411000", "T", "Client", ttc, 0, ""),
        ])
        return doc

    def reglement(self, ident, montant, *, day=DAY, journal="BQ", facture="", statut="validee", compte="411000"):
        self.book.insert("ecritures",[
            (ident,ident.upper(),journal,"2026",day,day,day,day,ident,ident,statut,
             "gestion_plus" if facture else "saisie","reglement",ident if facture else ""),
        ])
        self.book.insert("lignes",[
            ("tre-"+ident,ident,1,"530" if journal=="CA" else "512000","","Trésorerie",montant,0,""),
            ("tiers-"+ident,ident,2,compte,"T","Règlement",0,montant,""),
        ])
        if facture:
            ech = "ech-"+facture
            if not any(r["id"]==ech for r in self.dossier.data["commitments"]):
                self.dossier.data["commitments"].append({"id":ech,"kind":"customer","doc_id":facture})
            self.dossier.data["settlements"].append({"id":ident,"kind":"customer","date":day,"amount":montant/100,
                "allocations":[{"commitment_id":ech,"amount":montant/100}]})

    def test_domestic_amounts_and_sources(self):
        self.add("01",sale=True,base=1000)
        self.add("02",sale=False,base=300)
        self.add("03",sale=True,base=80,rate=5.5)
        self.refresh()
        before=self.store.lire(KEY,"compta")
        result=self.service.lire(PERIOD)
        self.assertEqual(self.store.lire(KEY,"compta"),before)
        self.assertEqual(result["totaux"],{
            "collectee_centimes":20440,"deductible_centimes":6000,"solde_centimes":14440})
        self.assertEqual([x["taux_centiemes"] for x in result["par_taux"]],[550,2000])
        self.assertEqual([x["source"] for x in result["lignes"]],["01","02","03"])
        self.assertFalse(result["pret_au_depot"])
        self.assertEqual(result["statut"],"a-verifier")

    def test_services_are_not_added_implicitly_and_bank_event_stays_warning(self):
        self.add("old",day="2026-02-15",category=2,mode="Encaissements")
        self.add("current",category=2,mode="Débits")
        self.dossier.data["commitments"]=[{"id":"ECH","doc_id":"old"}]
        self.dossier.data["settlements"]=[{"id":"REG","date":"2026-03-04",
            "allocations":[{"commitment_id":"ECH","amount":640}]}]
        self.book.insert("ecritures",[("bp","2026-bp","BQ","2026","2026-03-04","2026-03-04","2026-03-04","2026-03-19",
                                      "Règlement","REG","validee","gestion_plus","reglement","REG")])
        self.refresh()
        result = self.service.lire(PERIOD)
        self.assertEqual(result["totaux"]["collectee_centimes"],0)
        self.assertEqual(result["statut"],"a-completer")
        self.assertTrue(any("facture hors période" in x["motif"] for x in result["lignes"]))
        opted=self.service.lire({**PERIOD,"debits_confirmes_depuis":"2026-03-01"})
        self.assertEqual(opted["totaux"]["collectee_centimes"],20000)
        self.assertEqual(opted["statut"],"a-completer")
        after=self.service.lire({**PERIOD,"debits_confirmes_depuis":"2026-03-20"})
        self.assertEqual(after["totaux"]["collectee_centimes"],0)

    def test_ambiguities_do_not_enter_sums(self):
        self.add("manual",source="",tagged=False)
        foreign=self.add("foreign")
        foreign["partner_id"]="X"
        self.dossier.partners["X"]={"country":"DE","territoriality":"Union Européenne"}
        self.add("service_achat",sale=False,category=2)
        special=self.add("special",no_ligne=True)
        special["vat_regime"]="Autoliquidation BTP"
        self.add("reversal",reverse="autre")
        self.add("duplicate",source="zz")
        self.add("duplicatebis",source="zz")
        self.add("draft",status="brouillon")
        self.dossier.doc("draft")["validation_state"]=0
        self.refresh()
        out=self.service.lire(PERIOD)
        self.assertEqual(out["par_taux"],[])
        self.assertEqual(len([r for r in out["lignes"] if r["statut"]=="a-verifier"]),7)
        self.assertEqual(out["statut"],"a-completer")

    def test_payment_before_invoice_and_partial_coverage(self):
        self.add("a",category=2)
        self.dossier.data["commitments"]=[{"id":"ECH","doc_id":"a"}]
        self.dossier.data["settlements"]=[{"id":"REG","date":"2026-02-15",
            "allocations":[{"commitment_id":"ECH","amount":20}]}]
        self.add("b")
        self.refresh()
        opted=self.service.lire({**PERIOD,"debits_confirmes_depuis":"2026-03-01"})
        self.assertEqual(opted["totaux"]["collectee_centimes"],20000)
        self.assertTrue(any("avant l’écriture" in r["motif"] for r in opted["lignes"]))
        gap=self.service.lire({"debut":"2025-12-01","fin":"2026-03-31"})
        self.assertEqual(gap["par_taux"],[])
        self.assertTrue(any("exercices" in r for r in gap["alertes"]))
        with self.assertRaises(ValueError):
            self.service.lire({"debut":"2026-03-01","fin":"2027-03-31"})

    def test_without_book_not_a_zero_declaration(self):
        out=self.service.lire(PERIOD)
        self.assertFalse(out["pret_au_depot"])
        self.assertTrue(any("Aucun journal" in a for a in out["alertes"]))
        self.assertTrue(any("néant" in a for a in out["alertes"]))

    def test_pure_legacy_services_require_effective_option_and_matching_ledger(self):
        for ident, account, ht, category in (
            ("service", "706100", 100000, ""), ("goods", "707000", 100000, ""),
            ("different-ht", "706100", 90000, ""), ("mixed", "706100", 100000, 3),
        ):
            doc = self.add(ident, category=category)
            doc["totals"]["amount_ht"] = 1000
            self.book.insert("lignes",[
                ("ht-"+ident, ident, 2, account, "", "HT", 0, ht, "", "", "", "", ""),
                ("ttc-"+ident, ident, 3, "411000", "", "TTC", ht+20000, 0, "", "", "", "", ""),
            ])
        self.refresh()
        self.assertEqual(self.service.lire(PERIOD)["totaux"]["collectee_centimes"], 0)
        self.assertEqual(self.service.lire({**PERIOD, "debits_confirmes_depuis":"2026-03-16"})
                         ["totaux"]["collectee_centimes"], 0)
        result = self.service.lire({**PERIOD, "format":"ca3", "debits_confirmes_depuis":"2025-01-01"})
        self.assertEqual(result["totaux"]["collectee_centimes"], 20000)
        self.assertEqual(result["base_ventes_classees_centimes"], 100000)
        self.assertEqual([x["source"] for x in result["lignes"] if x["statut"]=="retenu"], ["service"])

    def test_purchase_review_persists_in_one_period_and_keeps_journal(self):
        self.add("service", sale=False, category="")
        self.dossier.partners["T"].update(id="T",name="Fournisseur de test",kind="supplier")
        self.refresh()
        before = self.store.lire(KEY,"compta"), self.store.lire(KEY,"gestion")
        initial = self.service.lire(PERIOD)
        line = initial["lignes"][0]
        controle_service, = initial["achats_service_a_verifier"]
        self.assertEqual(controle_service["libelle"],"service")
        self.assertEqual(controle_service["fournisseur"],{"id":"T","nom":"Fournisseur de test"})
        payload = {"ligne_id":line["ligne_id"], "revision":initial["revision_controles"],
                   "empreinte":line["controle_achat"]["empreinte"], "date":"2026-04-04",
                   "preuve":"Facture fournisseur et règlement", "confirme":True}
        with self.assertRaises(ValueError):
            self.service.controler_achat(PERIOD,{**payload,"confirme":False})
        self.service.controler_achat(PERIOD,payload)
        with self.assertRaises(ValueError):
            self.service.controler_achat(PERIOD,payload)
        self.assertEqual(self.service.lire(PERIOD)["totaux"]["deductible_centimes"],0)
        avril = {"debut":"2026-04-01","fin":"2026-04-30"}
        reloaded = TvaDeclaration(self.store, KEY, self.service.service).lire(avril)
        self.assertEqual(reloaded["totaux"]["deductible_centimes"],20000)
        self.assertEqual(reloaded["lignes"][0]["confirmation_achat"]["preuve"],payload["preuve"])
        self.assertIsNone(next(r for r in reloaded["ventes_par_taux"] if r["taux_centiemes"]==2000)["tva_centimes"])
        self.service.controler_achat(avril,{**payload,"revision":reloaded["revision_controles"],"retirer":True})
        self.assertEqual(self.service.lire(avril)["totaux"]["deductible_centimes"],0)
        self.assertEqual((self.store.lire(KEY,"compta"), self.store.lire(KEY,"gestion")), before)

    def test_purchase_review_rejects_mismatched_tax_and_stale_document(self):
        new = self.add("service", sale=False, category=2)
        self.add("mismatch", sale=False, category=2)["totals"]["vat_groups"][0]["vat"]=42
        self.refresh()
        initial = self.service.lire(PERIOD)
        line, = [l for l in initial["lignes"] if l.get("controle_achat")]
        self.assertEqual(line["source"],"service")
        payload = {"ligne_id":line["ligne_id"],"revision":initial["revision_controles"],
                   "empreinte":line["controle_achat"]["empreinte"],"date":DAY,
                   "preuve":"Facture et vérification de l’exigibilité","confirme":True}
        self.service.controler_achat(PERIOD,payload)
        self.assertEqual(self.service.lire(PERIOD)["totaux"]["deductible_centimes"],20000)
        new["payment_received_date"]="2026-03-16"
        self.assertEqual(self.service.lire(PERIOD)["totaux"]["deductible_centimes"],0)

    def test_api_routes_load_and_save_review_for_the_configured_dossier(self):
        self.add("service",sale=False,category=2)
        self.refresh()
        self.dossier.settings["compta_declarations"] = {"tva_format":"ca3","rubriques":["tva"]}
        handler = Handler.__new__(Handler)
        handler.server = SimpleNamespace(store=self.store)
        handler._json = lambda status, result: (status,result)
        service = self.service.service
        url = "/api/compta/travail/"
        query = "debut=2026-03-01&fin=2026-03-31"
        status, result = handler.api(KEY,service,url+"preparer-tva",query,"GET")
        self.assertEqual(status,200)
        line, = result["lignes"]
        payload = {**PERIOD,"ligne_id":line["ligne_id"],"revision":result["revision_controles"],
                   "empreinte":line["controle_achat"]["empreinte"],"date":DAY,
                   "preuve":"Facture fournisseur","confirme":True}
        handler._read_json = lambda max_body: payload
        self.assertEqual(handler.api(KEY,service,url+"controler-tva-achat","","POST")[0],200)
        self.assertEqual(handler.api(KEY,service,url+"preparer-tva",query,"GET")[1]
                         ["totaux"]["deductible_centimes"],20000)

    def test_partial_bank_and_cash_payments_follow_their_date_and_tie_to_balance(self):
        self.vente_complete("client",day="2026-02-20",category="")
        self.reglement("bank",40001,day=DAY,facture="client")
        self.reglement("cash",79999,day="2026-04-04",journal="CA",facture="client")
        self.reglement("draft",9000,facture="client",statut="brouillon")
        self.reglement("internal",500,compte="580000")
        self.refresh()
        def period(debut,fin,**extra):
            return self.service.lire({"debut":debut,"fin":fin,"format":"ca3","exigibilite":"encaissements",**extra})
        feb = period("2026-02-01","2026-02-28")
        self.assertEqual(feb["totaux"]["collectee_centimes"],0)
        self.assertEqual(feb["controle_balance"]["rapprochements"][0]["ecart"],20000)
        mar = period("2026-03-01","2026-03-31")
        self.assertEqual(mar["totaux"]["collectee_centimes"],6667)
        self.assertEqual(mar["encaissements"][0]["retenu_centimes"],40001)
        self.assertEqual(len(mar["encaissements"]),1)
        solde, = [l for l in mar["controle_balance"]["lignes"] if l["compte"]=="512000"]
        self.assertEqual(solde["debit"],40501)
        avr = period("2026-04-01","2026-04-30")
        self.assertEqual(avr["totaux"]["collectee_centimes"],13333)
        self.assertEqual(avr["encaissements"][0]["journal"],"CA")
        self.assertEqual(avr["base_ventes_classees_centimes"]+mar["base_ventes_classees_centimes"],100000)
        debits = period("2026-02-01","2026-04-30",exigibilite="debits",debits_confirmes_depuis="2025-01-01")
        self.assertEqual(debits["totaux"]["collectee_centimes"],20000)
        self.assertFalse(debits["encaissements"])
        self.assertEqual(debits["controle_balance"]["rapprochements"][0]["ecart"],0)

    def test_ledger_lettering_supplies_cash_receipt_once(self):
        self.vente_complete("client")
        self.reglement("cash",120000,journal="CA")
        self.reglement("unlinked",10000)
        self.refresh()
        state = {"groupes":[{"mode":"complet","compte":"411000","tiers":"T","annulation":None,"allocations":[
            {"id":"tiers-client","montant":120000},{"id":"tiers-cash","montant":120000}]}]}
        self.store.ecrire(KEY,"compta-lettrage","epure-"+KEY,0,state)
        result = self.service.lire({**PERIOD,"exigibilite":"encaissements"})
        self.assertEqual(result["totaux"]["collectee_centimes"],20000)
        cash = next(r for r in result["encaissements"] if r["id"]=="cash")
        self.assertEqual((cash["origine"],cash["retenu_centimes"]),("Lettrage client",120000))
        unmatched = next(r for r in result["encaissements"] if r["id"]=="unlinked")
        self.assertEqual(unmatched["reste_centimes"],10000)
        self.assertIn("affecter",unmatched["motif"])

    def test_multi_rate_partial_and_possible_duplicate_do_not_feed_totals(self):
        doc = self.vente_complete("multi",base=1000)
        doc["totals"].update(amount_ht=1500,amount_ttc=1750,vat=250)
        doc["totals"]["vat_groups"].append({"rate":10,"base":500,"vat":50})
        multi = next(i for i,row in self.book.indexed("lignes") if row[0]=="tiers-multi")
        self.book.lines[multi] = self.book.lines[multi].replace("120000","175000")
        self.book.insert("lignes",[("tvamulti","multi",4,"445710","","TVA 10 %",0,5000,"collectee",1000,50000)])
        self.reglement("partial",85000,facture="multi")
        self.vente_complete("duplicate")
        self.reglement("repeat1",120000,facture="duplicate")
        self.reglement("repeat2",120000,facture="duplicate")
        self.refresh()
        result = self.service.lire({**PERIOD,"exigibilite":"encaissements"})
        self.assertEqual(result["totaux"]["collectee_centimes"],0)
        self.assertEqual([x["document_id"] for x in result["encaissements_a_ventiler"]],["multi"])
        self.assertTrue(any("dépassent" in d["motif"] for l in result["encaissements"] for d in l["details"]))

    def test_return_to_cash_basis_keeps_previous_option_dates(self):
        self.vente_complete("before",day="2026-02-15")
        self.vente_complete("new")
        self.reglement("already",120000,facture="before")
        self.reglement("paid",120000,facture="new")
        self.refresh()
        self.dossier.settings["compta_declarations"] = utilisateur_configuration({
            "rubriques":["tva"],"tva_format":"ca3","tva_exigibilite":"encaissements",
            "debits_confirmes_depuis":"2025-01-01","encaissements_depuis":"2026-03-01"})
        res = self.service.lire(parametres_tva(self.dossier,PERIOD))
        self.assertEqual(res["totaux"]["collectee_centimes"],20000)
        self.assertEqual([l["source"] for l in res["lignes"] if l.get("origine")=="encaissement"],["new"])
        self.assertIn("débits",next(l for l in res["encaissements"] if l["id"]=="already")["details"][0]["motif"])
        feb = {"debut":"2026-02-01","fin":"2026-02-28"}
        self.assertEqual(self.service.lire(parametres_tva(self.dossier,feb))["totaux"]["collectee_centimes"],20000)
