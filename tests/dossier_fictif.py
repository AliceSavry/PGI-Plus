"""Serveur temporaire réservé au parcours navigateur de Solution Plus."""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import solution_plus as app


class ServeurDeTest(app.Server):
    def ajouter(self, name, *args, **kwargs):
        key = super().ajouter(name, *args, **kwargs)
        dossier = self.ouvrir(key)
        dossier.settings["education"]["enabled"] = True
        dossier.save()
        return key

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        os.environ["GESTION_PLUS_DATA"] = str(root / "gestion")
        with ServeurDeTest(("127.0.0.1", 0), root / "data") as server:
            key = server.ajouter("Atelier fictif")
            d = server.ouvrir(key)
            d.partners.append({"id":"C1","name":"Client fictif","kind":"customer"})
            d.items.append({"id":"SV","type":1,"caption":"Forfait", "vat_rate":0,"account_service":"706000"})
            if os.environ.get("TEST_COMPTA_CORRECTIONS"):
                doc_id=d.new_document(2,"C1",date=d.settings["exercise_start"],save=False)
                d.add_line_to_doc(doc_id,"SV",pu=100,qty=1,vat=0,save=False)
                d.doc(doc_id).update({"validation_state":1,"number":"FA-FICTIVE"})
                d.recalc(d.doc(doc_id))
            d.save()
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            with patch("planif.http.client.HTTPSConnection") as ecofac:
                remote = ecofac.return_value.getresponse.return_value.__enter__.return_value
                remote.status = 200
                remote.headers.get_content_charset.return_value = "utf-8"
                remote.read.return_value = "\r\n".join((
                    "BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VEVENT", "UID:ecofac-test@solution",
                    "DTSTART:20261214T100000", "DTEND:20261214T110000", "SUMMARY:Cours Ecofac fictif",
                    "END:VEVENT", "END:VCALENDAR", "",
                )).encode()
                server.serve_forever()
