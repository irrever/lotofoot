"""Lecture des grilles (scripts/grilles.py) : lignes de navigation et noms des clubs, sur des extraits fictifs."""
import datetime as dt
import os
import pathlib
import sys
import tempfile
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
    'Pau': 'Pau FC',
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


class GrillesSaisies(unittest.TestCase):
    MAINTENANT = dt.datetime(2027, 1, 2, 12, 0, tzinfo=dt.timezone.utc)

    @staticmethod
    def grille(numero=1, cloture='2027-01-02T16:55:00+01:00', format_=8):
        matchs = [{'domicile': 'Pau', 'exterieur': 'Brest'}]
        matchs += [{'domicile': 'Equipe %d' % i, 'exterieur': 'Autre %d' % i} for i in range(format_ - 1)]
        return {'format': format_, 'numero': numero, 'cloture': cloture, 'source': 'test', 'matchs': matchs}

    def test_grille_saisie_ouverte_est_ajoutee(self):
        sortie, messages = grilles.ajouter_manuelles(8, [], [self.grille()], self.MAINTENANT)
        self.assertEqual([g['numero'] for g in sortie], [1])
        self.assertEqual(sortie[0]['validite'], 'samedi 2 janvier 2027 à 16 h 55')
        self.assertEqual(sortie[0]['matchs'][0]['domicile'], 'Pau FC')
        self.assertEqual(messages, [])

    def test_grille_saisie_close_est_ignoree(self):
        sortie, _ = grilles.ajouter_manuelles(8, [], [self.grille(cloture='2027-01-01T16:55:00+01:00')], self.MAINTENANT)
        self.assertEqual(sortie, [])

    def test_grille_listee_par_le_site_n_est_pas_doublee(self):
        site = [{'numero': 1, 'cloture': '2027-01-02T16:55:00+01:00', 'matchs': []}]
        sortie, messages = grilles.ajouter_manuelles(8, site, [self.grille()], self.MAINTENANT)
        self.assertEqual(len(sortie), 1)
        self.assertEqual(len(messages), 1)

    def test_grille_d_un_autre_format_est_ignoree(self):
        sortie, _ = grilles.ajouter_manuelles(12, [], [self.grille()], self.MAINTENANT)
        self.assertEqual(sortie, [])

    def test_traiter_ajoute_la_grille_saisie(self):
        _, entree = grilles.traiter(8, [], {}, set(), ajoutees=[self.grille()], maintenant=self.MAINTENANT)
        self.assertEqual(entree['grilles_ouvertes'], [1])

    def test_lecture_des_lignes_saisies(self):
        texte = 'Pronostic Alpha – Beta\n\nGamma - Delta\nEpsilon;Zêta\nSaint-Étienne – Lyon\n'
        self.assertEqual(grilles.lire_matchs_texte(texte),
                         [('Alpha', 'Beta'), ('Gamma', 'Delta'), ('Epsilon', 'Zêta'), ('Saint-Étienne', 'Lyon')])

    def test_ligne_illisible_refusee(self):
        with self.assertRaises(ValueError):
            grilles.lire_matchs_texte('Alpha Beta')

    def test_enregistrement_remplacement_et_retrait(self):
        matchs = [('A%d' % i, 'B%d' % i) for i in range(8)]
        connues = {n for paire in matchs for n in paire}
        with tempfile.TemporaryDirectory() as d:
            chemin = os.path.join(d, 'grilles_ajoutees.json')
            with self.assertRaises(ValueError):
                grilles.enregistrer_grille(8, 1, '2027-01-02 16:55', matchs[:7], connues, chemin=chemin)
            self.assertEqual(grilles.enregistrer_grille(8, 1, '2027-01-02 16:55', matchs, connues, chemin=chemin), (False, []))
            self.assertEqual(grilles.enregistrer_grille(8, 1, '2027-01-02 16:55', matchs, connues, chemin=chemin), (True, []))
            self.assertEqual(len(grilles.charger_ajoutees(chemin)), 1)
            self.assertTrue(grilles.retirer_grille(8, 1, 2027, chemin=chemin))
            self.assertEqual(grilles.charger_ajoutees(chemin), [])


if __name__ == '__main__':
    unittest.main()
