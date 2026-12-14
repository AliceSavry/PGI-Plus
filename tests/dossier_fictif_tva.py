"""Branche le parcours d’interface sur un journal synthétique ; aucun dossier utilisateur."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import solution_plus as app
import tva_declaration as tva

TEST_DAY="2026-03-16"
def fx_lire(self,params):
    settings={**self.service.dossier.settings,"exercise_start":"2026-01-01","exercise_end":"2026-12-31"}
    tiers={"country":"FR","zip":"44000"}
    vente={"id":"TEST-MIXTE","number":"FAC-DÉMO-MIXTE","validation_state":True,"type":2,"flow":"sale",
           "date":"2026-02-20","operation_category":3,"partner_id":"C-DEMO","vat_regime":"Normal",
           "totals":{"amount_ttc":230,"amount_ht":200,"vat":30,
                     "vat_groups":[{"rate":20,"base":100,"vat":20},{"rate":10,"base":100,"vat":10}]}}
    achat={**vente,"id":"TEST-ACHAT","number":"ACH-DÉMO-01","type":23,"flow":"purchase",
           "date":TEST_DAY,"operation_category":2}
    records={"documents":[vente,achat],
             "commitments":[{"id":"EC-DEMO","doc_id":vente["id"],"kind":"customer"}],
             "settlements":[{"id":"R-DEMO","kind":"customer","date":TEST_DAY,"amount":115,
                             "allocations":[{"commitment_id":"EC-DEMO","amount":115}]}]}
    def ecriture(key,journal,source):
        return [key,key,journal,"2026","",TEST_DAY,TEST_DAY,"","","REF-"+key,"validee","","",source,"","","","",""]
    lignes=[["B-1","BQ-DÉMO","1","512000","","","11500","0","","0","0"],
            ["B-2","BQ-DÉMO","2","411000","","","0","11500","","0","0"],
            ["AC-1","AC-DÉMO","1","445660","","","2000","0","deductible","2000","10000"]]
    livres={"ecritures":[ecriture("BQ-DÉMO","BQ","R-DEMO"),ecriture("AC-DÉMO","AC","TEST-ACHAT")],
            "lignes":lignes,"exercices":[["2026","2026-01-01","2026-12-31","ouvert"]]}
    original=self.service
    self.service=SimpleNamespace(dossier=SimpleNamespace(settings=settings,company=tiers,data=records,
                         partner=lambda k:tiers,doc={d["id"]:d for d in records["documents"]}.get))
    try:
        with patch.object(tva,"ouvrir_livre",return_value=SimpleNamespace(rows=lambda k:livres.get(k,[]))):
            return original_lire(self,params)
    finally:
        self.service=original

original_lire=tva.TvaDeclaration.lire
with tempfile.TemporaryDirectory() as working:
    root=Path(working)
    os.environ["GESTION_PLUS_DATA"]=str(root/"gestion")
    with app.Server(("127.0.0.1",0),root/"data") as server:
        server.ajouter("TVA · entreprise fictive")
        print(f"http://127.0.0.1:{server.server_port}/",flush=True)
        with patch.object(tva.TvaDeclaration,"lire",fx_lire):
            server.serve_forever()
