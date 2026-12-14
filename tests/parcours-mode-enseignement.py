"""Recette visuelle sur l'instance temporaire de test, depuis les réglages partagés."""
import os
import unittest
from playwright.sync_api import sync_playwright, expect
from test_mode_enseignement import ModeEnseignement


class BoutonModeEnseignement(ModeEnseignement):
    def test_depuis_interface(self):
        eleve = self.dossier("Exercice interface")
        bureau = self.dossier("Bureau interface")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROME"), args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
            failures = []
            page.on("pageerror", lambda exc: failures.append(str(exc)))
            page.goto(self.origin+eleve+"/#gestion/parametres")
            bouton = page.get_by_role("button",name="Configurer le mode Enseignement")
            expect(page.get_by_text("Inactif · contrôles standard",exact=True)).to_be_visible()
            bouton.click()
            modal = page.get_by_role("dialog",name="Activer le mode Enseignement")
            expect(modal).to_be_visible()
            modal.get_by_role("textbox",name="Tapez ENSEIGNEMENT pour confirmer").fill("OUI")
            modal.get_by_role("button",name="Activer pour ce dossier").click()
            expect(modal.get_by_role("alert")).to_contain_text("Tapez ENSEIGNEMENT")
            modal.get_by_role("textbox",name="Tapez ENSEIGNEMENT pour confirmer").fill("ENSEIGNEMENT")
            modal.get_by_role("button",name="Activer pour ce dossier").click()
            expect(modal).not_to_be_visible()
            expect(page.get_by_text("Actif · dossier de formation",exact=True)).to_be_visible()
            expect(page.get_by_text("Exercice interface · Enseignement",exact=True)).to_be_visible()
            page.goto(self.origin+bureau+"/#compta/parametres")
            expect(page.get_by_text("Inactif · contrôles standard",exact=True)).to_be_visible()
            page.goto(self.origin+"/")
            page.get_by_role("button",name="Nouveau dossier").click()
            modal = page.get_by_role("dialog",name="Nouveau dossier")
            modal.get_by_label("Nom de l’entreprise").fill("Dossier cours neuf")
            mode = modal.get_by_role("checkbox",name="Créer un dossier d’enseignement (données fictives uniquement)")
            expect(mode).not_to_be_checked()
            mode.check()
            modal.get_by_role("button",name="Créer le dossier").click()
            expect(page.get_by_text("Dossier cours neuf · Enseignement",exact=True)).to_be_visible()
            self.assertEqual(failures,[])
            browser.close()


if __name__ == "__main__":
    unittest.main()
