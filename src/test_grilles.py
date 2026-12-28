"""Lecture des grilles (scripts/grilles.py) : lignes de navigation et noms des clubs, sur des extraits fictifs."""
import pathlib
import sys
import unittest
from unittest import mock

RACINE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / 'scripts'))
import grilles  # noqa: E402

# Extrait fictif d’une page de grille : deux matchs, puis une ligne de navigation vers une autre grille.
PAGE = """
<h2>Analyse des matchs, un par un</h2>
<p>Alpha – Beta</p>
<p>Prono Alpha – Beta</p>
<p>Gamma – Delta</p>
<p>n°160 – 24 déc.</p>
<p>Pour la grille Loto Foot 2 n°161 (clôture le dimanche 27 décembre 2026 à 14 h 55), exemple.</p>
<p>Quel est le prono Loto Foot 2 de la grille n°161 ?</p>
"""

# Nom sur les grilles -> nom utilisé dans l’application (clubs belges et italiens)
CORRESPONDANCES = {
    'Louvain': 'Oud-Heverlee Leuven',
    'Kv Kortrijk': 'Kortrijk',
    'Cercle Bruges': 'Cercle Brugge',
    'Standard Liège': 'Standard',
    'Kv Mechelen': 'Mechelen',
    'Zulte Waregem': 'Waregem',
    'RC Genk': 'Genk',
    'Lommel United': 'Lommel SK',
    'Royal Antwerp': 'Antwerp',
    'Hellas Vérone': 'Verona',
    'AC Pisa 1909': 'Pisa',
    'Padoue': 'Padova',
    'US Cremonese': 'Cremonese',
    'FC Sudtirol': 'Sudtirol',
    'Carrarese C.': 'Carrarese',
    'Cs Maritimo': 'Maritimo',
    'CD Nacional': 'Nacional',
    'Stoke City': 'Stoke',
    'Estoril Praia': 'Estoril',
}


class Grille(unittest.TestCase):
    def test_lien_vers_une_autre_grille_n_est_pas_un_match(self):
        with mock.patch.object(grilles, 'lire', return_value=PAGE):
            matchs, _, date = grilles.lire_grille(2, '/grille')
        self.assertEqual(matchs, [('Alpha', 'Beta'), ('Gamma', 'Delta')])
        self.assertEqual(date.isoformat(), '2026-12-27T14:55:00+01:00')


class Equipes(unittest.TestCase):
    def test_noms_des_grilles_ramenes_au_nom_de_l_application(self):
        for nom, attendu in CORRESPONDANCES.items():
            with self.subTest(nom=nom):
                self.assertEqual(grilles.canonique(nom), attendu)


if __name__ == '__main__':
    unittest.main()
