"""Tri des listes de comptes du rapprochement bancaire."""
import unittest
from unittest.mock import Mock

import solution_plus  # configure les chemins des modules Épure
from banque import ImportBancaire


class TriComptesBancaires(unittest.TestCase):
    def test_tri_par_code_comme_le_plan_comptable(self):
        def compte(code, nom, collectif="0", actif="1"):
            return [code, nom, "", collectif, "", "", actif]
        book = Mock()
        book.rows.return_value = [
            compte("627100", "A - frais bancaires"),
            compte("512200", "B - deuxième banque"),
            compte("411000", "Collectif", collectif="1"),
            compte("512000", "Z - première banque"),
            compte("512500", "Banque inactive", actif="0"),
            compte("512", "Banques"),
            compte("512AZ", "Banque annexe"),
            compte("580000", "Transferts"),
        ]
        compte = ImportBancaire.__new__(ImportBancaire)
        self.assertEqual(
            [code for code, _ in compte.comptes(book)],
            ["512", "512000", "512200", "512AZ", "580000", "627100"],
        )
        self.assertEqual(compte.comptes(None), [])
        book.rows.assert_called_once_with("comptes")


if __name__ == "__main__":
    unittest.main()
