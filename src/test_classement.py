"""Contrôles de la saison seule : les matchs des saisons passées ne servent ni au calcul, ni aux profils."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from features2 import SAISON_MODELE, donnees_saison  # noqa: E402


class Saison(unittest.TestCase):
    def test_seule_la_saison_du_modele_est_gardee(self):
        rows = [{'season': '2526', 'league': 'F1', 'home': 'Ancien', 'away': 'B'},
                {'season': SAISON_MODELE, 'league': 'F1', 'home': 'Actuel', 'away': 'D'}]
        self.assertEqual([r['home'] for r in donnees_saison(rows)], ['Actuel'])


if __name__ == '__main__':
    unittest.main()
