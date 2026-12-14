"""Recette du mode Éducation de Solution Plus : aucun dossier réel ni service externe."""
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

import solution_plus


class ModeEnseignement(unittest.TestCase):
    def setUp(self):
        stack = tempfile.TemporaryDirectory()
        self.addCleanup(stack.cleanup)
        root = Path(stack.name)
        env = patch.dict(os.environ, {"GESTION_PLUS_DATA": str(root / "gestion")})
        env.start()
        self.addCleanup(env.stop)
        self.server = solution_plus.Server(("127.0.0.1", 0), root)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.stop)
        self.opener = build_opener(ProxyHandler({}))

    def stop(self):
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()

    def request(self, path, value=None, binary=False):
        data = None if value is None else json.dumps(value).encode()
        with self.opener.open(Request(self.origin + path, data=data,
             headers={"Content-Type": "application/json", "Origin": self.origin}), timeout=10) as response:
            return response.read() if binary else json.load(response)

    def dossier(self, name, enseignement=None):
        data = {"nom": name}
        if enseignement is not None:
            data["enseignement"] = enseignement
        return "/d/" + self.request("/api/dossiers",data)["id"]

    def mode(self, dossier):
        return self.request(dossier + "/api/dossier/parametres")

    def modification(self, dossier, **payload):
        return self.request(dossier + "/api/dossier/enseignement", {
            "revision": self.mode(dossier)["revision"], **payload})

    def test_isolation_validation_pdf_et_persistance(self):
        eleve = self.dossier("Exercice vierge")
        bureau = self.dossier("Bureau fictif avec contrôles standard")
        self.assertFalse(self.mode(eleve)["enseignement"]["actif"])
        self.assertTrue(self.mode(eleve)["enseignement"]["modifiable"])
        with self.assertRaises(HTTPError):
            self.modification(eleve,actif=True,confirmation="oui")
        with self.assertRaises(HTTPError):
            self.modification(eleve,actif="true",confirmation="ENSEIGNEMENT")
        with self.assertRaises(HTTPError):
            self.modification(eleve,actif=True,confirmation="ENSEIGNEMENT",revision=-1)
        self.modification(eleve,actif=True,confirmation="ENSEIGNEMENT")
        self.assertTrue(self.request(eleve+"/api/espace")["enseignement"])
        self.modification(eleve,actif=False)
        self.assertFalse(self.mode(eleve)["enseignement"]["actif"])
        self.modification(eleve,actif=True,confirmation="ENSEIGNEMENT")
        # Le même SIRET de pure démonstration est accepté uniquement dans l’exercice.
        tiers = dict(id="DEMO1",name="Client fictif",kind="customer",siret="123")
        self.request(eleve+"/api/gestion/tiers",tiers)
        with self.assertRaises(HTTPError):
            self.request(bureau+"/api/gestion/tiers",tiers)
        self.request(bureau+"/api/gestion/tiers",{**tiers,"siret":""})
        self.assertFalse(self.mode(bureau)["enseignement"]["modifiable"])
        with self.assertRaises(HTTPError):
            self.modification(bureau,actif=True,confirmation="ENSEIGNEMENT")
        for espace in (eleve,bureau):
            route = espace + "/gestion/api/documents"
            day = self.mode(espace)["exercise"]["start"]
            facture = self.request(route,dict(type=2,partner_id="DEMO1",date=day,
                lines=[dict(caption="Prestation fictive",qty=1,pu_ht=120,vat_rate=20)]))["data"]["document"]
            route = route + "/" + facture["id"]
            pdf = self.request(route+"/pdf",binary=True)
            self.assertEqual("ÉDUCATION".encode("cp1252") in pdf,espace == eleve)
            if espace == eleve:
                self.assertTrue(self.request(route+"/validate",{})["ok"])
                self.assertIn("ÉDUCATION".encode("cp1252"),self.request(route+"/pdf",binary=True))
            else:
                result = self.request(route+"/validate",{})
                self.assertFalse(result["ok"])
                self.assertIn("Mentions obligatoires",result["message"])
        self.assertFalse(self.mode(eleve)["enseignement"]["modifiable"])
        with self.assertRaises(HTTPError):
            self.modification(eleve,actif=False)
        self.server.dossiers.clear()
        self.assertTrue(self.mode(eleve)["enseignement"]["actif"])
        self.assertFalse(self.mode(bureau)["enseignement"]["actif"])
        self.assertTrue(self.dossier("Exercice créé en mode enseignement",True))

    def test_dossier_deja_identifie_education_par_compta(self):
        dossier = self.dossier("Ancien exercice pédagogique", True)
        self.request(dossier+"/api/compta/travail/initialiser-plan",{"revision":0,"modele":"simplifie"})
        # Reproduit exclusivement en fixture un import : livre déjà pédagogique,
        # mais réglage de Gestion non repris.
        d = self.server.ouvrir(dossier.removeprefix("/d/"))
        d.settings["education"]["enabled"] = False
        d.save()
        self.assertTrue(self.mode(dossier)["enseignement"]["modifiable"])
        self.modification(dossier,actif=True,confirmation="ENSEIGNEMENT")
        self.assertTrue(self.mode(dossier)["enseignement"]["actif"])
        self.assertFalse(self.mode(dossier)["enseignement"]["modifiable"])
